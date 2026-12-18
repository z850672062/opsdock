<template>
  <n-modal :show="show" preset="card" title="导入 JSON（链接数据）" :style="{ width: '560px', maxWidth: '94vw' }" @update:show="onShowChange">
    <div class="tool-form">
      <input ref="fileInput" type="file" accept=".json,application/json" @change="onFileChange" />
      <n-alert v-if="errorText" type="error" :bordered="false">{{ errorText }}</n-alert>
      <template v-if="parsed">
        <div class="muted">文件包含：{{ parsed.categories?.length || 0 }} 个分类，{{ parsed.links?.length || 0 }} 条链接</div>
        <n-radio-group v-model:value="mode">
          <n-radio value="merge">合并导入（已存在的链接跳过）</n-radio>
          <n-radio value="replace">覆盖导入（先清空现有全部链接与分类）</n-radio>
        </n-radio-group>
        <n-alert v-if="mode === 'replace'" type="warning" :bordered="false">覆盖模式会删除当前所有链接和分类，且不可恢复，请先导出备份。</n-alert>
      </template>
    </div>
    <template #footer>
      <div class="modal-footer">
        <n-button @click="onShowChange(false)">取消</n-button>
        <n-button type="primary" :disabled="!parsed" :loading="importing" @click="doImport">开始导入</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue';
import { linksApi } from '../api';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const props = defineProps<{ show: boolean }>();
const emit = defineEmits<{ (e: 'update:show', v: boolean): void; (e: 'saved'): void }>();

const fileInput = ref<HTMLInputElement | null>(null);
const parsed = ref<any | null>(null);
const errorText = ref('');
const mode = ref<'merge' | 'replace'>('merge');
const importing = ref(false);

watch(
  () => props.show,
  (v) => {
    if (v) {
      parsed.value = null;
      errorText.value = '';
      mode.value = 'merge';
      if (fileInput.value) fileInput.value.value = '';
    }
  },
);

function onShowChange(v: boolean) {
  emit('update:show', v);
}

async function onFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  parsed.value = null;
  errorText.value = '';
  if (!file) return;
  try {
    const text = await file.text();
    const data = JSON.parse(text);
    if (!data || typeof data !== 'object' || !Array.isArray(data.links)) {
      throw new Error('文件格式不正确：缺少 links 数组（请使用 OpsDock 导出的 JSON）');
    }
    parsed.value = data;
  } catch (err) {
    errorText.value = err instanceof SyntaxError ? 'JSON 解析失败，请检查文件内容' : errorMessage(err);
  }
}

async function doImport() {
  if (!parsed.value) return;
  importing.value = true;
  try {
    const res = await linksApi.importJson(parsed.value, mode.value);
    message.success(`导入完成：新增 ${res.links_created} 条链接、${res.categories_created} 个分类，跳过 ${res.links_skipped} 条`);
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
.modal-footer { display: flex; justify-content: flex-end; gap: 8px; }
</style>
