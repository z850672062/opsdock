<template>
  <n-modal :show="show" preset="card" title="导入浏览器书签" :style="{ width: '760px', maxWidth: '95vw' }" @update:show="onShowChange">
    <div class="steps">
      <div class="step-row">
        <input ref="fileInput" type="file" accept=".html,.htm" @change="onFileChange" />
        <n-button type="primary" :disabled="!file" :loading="parsing" @click="doPreview">解析预览</n-button>
        <span v-if="preview" class="muted">共 {{ preview.total }} 条可导入<span v-if="existsCount">，其中 {{ existsCount }} 条已存在</span></span>
      </div>

      <template v-if="preview">
        <div class="toolbar">
          <n-button size="small" @click="selectAll(true)">全选</n-button>
          <n-button size="small" @click="selectAll(false)">全不选</n-button>
          <n-radio-group v-model:value="mode" size="small">
            <n-radio-button value="folders">按书签文件夹建分类</n-radio-button>
            <n-radio-button value="category">导入到指定分类</n-radio-button>
          </n-radio-group>
          <n-select v-if="mode === 'category'" v-model:value="targetCategory" :options="catOptions" size="small" style="width: 190px" />
        </div>
        <div class="preview-list">
          <div v-for="item in preview.items" :key="item.index" class="pv-row" :class="{ dim: item.exists }">
            <n-checkbox :checked="checked[item.index]" :disabled="item.exists" @update:checked="(v: boolean) => (checked[item.index] = v)" />
            <div class="pv-main">
              <div class="pv-title">{{ item.title }}</div>
              <div class="pv-url muted">{{ item.url }}</div>
            </div>
            <n-tag v-if="item.folder" size="small" :bordered="false">{{ item.folder }}</n-tag>
            <n-tag v-if="item.exists" size="small" type="warning" :bordered="false">已存在</n-tag>
          </div>
        </div>
      </template>
      <n-alert v-else type="info" :bordered="false" style="margin-top: 12px">
        在浏览器书签管理器中导出 HTML 书签文件（Chrome / Edge：书签 → 导出书签），再上传到这里。
      </n-alert>
    </div>
    <template #footer>
      <div class="modal-footer">
        <n-button @click="onShowChange(false)">取消</n-button>
        <n-button type="primary" :disabled="!preview || checkedCount === 0" :loading="importing" @click="doImport">
          导入选中的 {{ checkedCount }} 条
        </n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import type { BookmarkPreview, Category } from '../api';
import { linksApi } from '../api';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const props = defineProps<{ show: boolean; categories: Category[] }>();
const emit = defineEmits<{ (e: 'update:show', v: boolean): void; (e: 'saved'): void }>();

const fileInput = ref<HTMLInputElement | null>(null);
const file = ref<File | null>(null);
const preview = ref<BookmarkPreview | null>(null);
const checked = reactive<Record<number, boolean>>({});
const mode = ref<'folders' | 'category'>('folders');
const targetCategory = ref<number>(0);
const parsing = ref(false);
const importing = ref(false);

const existsCount = computed(() => preview.value?.items.filter((i) => i.exists).length || 0);
const checkedCount = computed(() => preview.value?.items.filter((i) => checked[i.index]).length || 0);
const catOptions = computed(() => [
  { label: '未分类', value: 0 },
  ...props.categories.filter((c) => c.parent_id === null).map((c) => ({ label: c.name, value: c.id })),
]);

watch(
  () => props.show,
  (v) => {
    if (v) {
      file.value = null;
      preview.value = null;
      if (fileInput.value) fileInput.value.value = '';
      for (const k of Object.keys(checked)) delete Number(k);
    }
  },
);

function onShowChange(v: boolean) {
  emit('update:show', v);
}

function onFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement;
  file.value = input.files?.[0] || null;
  preview.value = null;
}

async function doPreview() {
  if (!file.value) return;
  parsing.value = true;
  try {
    preview.value = await linksApi.previewBookmarks(file.value);
    for (const item of preview.value.items) {
      checked[item.index] = !item.exists;
    }
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    parsing.value = false;
  }
}

function selectAll(value: boolean) {
  if (!preview.value) return;
  for (const item of preview.value.items) {
    if (!item.exists) checked[item.index] = value;
  }
}

async function doImport() {
  if (!file.value || !preview.value) return;
  const indexes = preview.value.items.filter((i) => checked[i.index]).map((i) => i.index);
  importing.value = true;
  try {
    const res = await linksApi.importBookmarks(file.value, {
      selected: indexes.join(','),
      mode: mode.value,
      categoryId: mode.value === 'category' ? targetCategory.value || null : null,
    });
    message.success(`导入完成：新增 ${res.links_created} 条链接，新建 ${res.categories_created} 个分类，跳过 ${res.links_skipped} 条`);
    emit('saved');
    emit('update:show', false);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    importing.value = false;
  }
}
</script>

<style scoped>
.steps { display: flex; flex-direction: column; gap: 12px; }
.step-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.preview-list { max-height: 46vh; overflow: auto; border: 1px solid var(--od-border, #e5e7eb); border-radius: 8px; padding: 6px; }
.pv-row { display: flex; align-items: center; gap: 8px; padding: 6px 4px; border-bottom: 1px solid var(--od-border, #eef0f3); }
.pv-row:last-child { border-bottom: none; }
.pv-row.dim { opacity: .55; }
.pv-main { flex: 1; min-width: 0; }
.pv-title { font-size: 13px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pv-url { font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.modal-footer { display: flex; justify-content: flex-end; gap: 8px; }
</style>
