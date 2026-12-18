<template>
  <n-modal :show="show" preset="card" :title="title" :style="{ width: '640px', maxWidth: '94vw' }" @update:show="onShowChange">
    <n-form label-placement="top" size="medium">
      <div class="form-grid">
        <n-form-item label="名称" required>
          <n-input v-model:value="form.name" placeholder="如：Zabbix 监控" maxlength="128" />
        </n-form-item>
        <n-form-item :label="kind === 'tool' ? '工具地址' : '默认 URL'" required>
          <n-input v-model:value="form.url" placeholder="http://10.0.0.10:8000" />
        </n-form-item>
      </div>

      <template v-if="kind === 'portal'">
        <div class="form-grid">
          <n-form-item label="内网 URL（可选）">
            <n-input v-model:value="form.url_internal" placeholder="内网地址，不填则回退到默认 URL" />
          </n-form-item>
          <n-form-item label="外网 URL（可选）">
            <n-input v-model:value="form.url_external" placeholder="外网地址，不填则回退到默认 URL" />
          </n-form-item>
        </div>
      </template>

      <n-form-item label="描述">
        <n-input v-model:value="form.description" placeholder="一句话说明这个链接是做什么的" maxlength="512" />
      </n-form-item>

      <template v-if="kind === 'portal'">
        <div class="form-grid">
          <n-form-item label="分类">
            <n-select v-model:value="form.category_id" :options="categoryOptions" />
          </n-form-item>
          <n-form-item label="标签（逗号分隔）">
            <n-input v-model:value="form.tags" placeholder="监控, 基础设施" />
          </n-form-item>
        </div>
      </template>

      <div class="form-grid">
        <n-form-item label="图标来源">
          <n-radio-group v-model:value="form.icon_type">
            <n-radio-button value="auto">自动获取</n-radio-button>
            <n-radio-button value="custom">自定义</n-radio-button>
            <n-radio-button value="none">字母</n-radio-button>
          </n-radio-group>
        </n-form-item>
        <n-form-item v-if="form.icon_type === 'custom'" label="图标地址 / 上传">
          <div class="icon-row">
            <n-input v-model:value="form.icon_url" placeholder="https://…/icon.png 或上传" />
            <input ref="fileInput" type="file" accept="image/*" style="display: none" @change="onFileChange" />
            <n-button :loading="uploading" @click="fileInput?.click()">上传</n-button>
          </div>
        </n-form-item>
      </div>

      <n-form-item v-if="kind === 'portal'" label=" " label-placement="left">
        <n-checkbox v-model:checked="form.is_pinned">置顶显示</n-checkbox>
      </n-form-item>
    </n-form>

    <template #footer>
      <div class="modal-footer">
        <n-button @click="onShowChange(false)">取消</n-button>
        <n-button type="primary" :loading="saving" @click="submit">保存</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import type { Category, LinkItem } from '../api';
import { linksApi } from '../api';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const props = defineProps<{
  show: boolean;
  link: LinkItem | null;
  kind: 'portal' | 'tool';
  categories: Category[];
}>();

const emit = defineEmits<{
  (e: 'update:show', v: boolean): void;
  (e: 'saved', link: LinkItem): void;
}>();

const fileInput = ref<HTMLInputElement | null>(null);
const uploading = ref(false);
const saving = ref(false);

const form = reactive({
  name: '',
  url: '',
  url_internal: '',
  url_external: '',
  description: '',
  tags: '',
  category_id: 0,
  icon_type: 'auto' as 'auto' | 'custom' | 'none',
  icon_url: '',
  is_pinned: false,
});

const title = computed(() => {
  const prefix = props.link ? '编辑' : '新增';
  return props.kind === 'tool' ? `${prefix}外链工具` : `${prefix}链接`;
});

const categoryOptions = computed(() => {
  const roots = props.categories.filter((c) => c.parent_id === null);
  const out: Array<{ label: string; value: number }> = [{ label: '未分类', value: 0 }];
  for (const r of roots) {
    out.push({ label: r.name, value: r.id });
    for (const c of props.categories.filter((x) => x.parent_id === r.id)) {
      out.push({ label: `　└ ${c.name}`, value: c.id });
    }
  }
  return out;
});

function reset() {
  const l = props.link;
  form.name = l?.name || '';
  form.url = l?.url || '';
  form.url_internal = l?.url_internal || '';
  form.url_external = l?.url_external || '';
  form.description = l?.description || '';
  form.tags = l?.tags?.join(', ') || '';
  form.category_id = l?.category_id || 0;
  form.icon_type = (l?.icon_type as typeof form.icon_type) || 'auto';
  form.icon_url = l?.icon_url || '';
  form.is_pinned = !!l?.is_pinned;
}

watch(
  () => props.show,
  (v) => {
    if (v) reset();
  },
);

function onShowChange(v: boolean) {
  emit('update:show', v);
}

async function onFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  uploading.value = true;
  try {
    const res = await linksApi.uploadIcon(file);
    form.icon_type = 'custom';
    form.icon_url = res.url;
    message.success('图标已上传');
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    uploading.value = false;
    input.value = '';
  }
}

async function submit() {
  const name = form.name.trim();
  const url = form.url.trim();
  if (!name) return message.warning('请填写名称');
  if (!/^https?:\/\//i.test(url)) return message.warning('URL 需以 http:// 或 https:// 开头');
  for (const [label, val] of [['内网 URL', form.url_internal], ['外网 URL', form.url_external]] as const) {
    if (val.trim() && !/^https?:\/\//i.test(val.trim())) return message.warning(`${label} 需以 http:// 或 https:// 开头`);
  }

  const payload: Record<string, unknown> = {
    name,
    url,
    description: form.description.trim(),
    icon_type: form.icon_type,
    icon_url: form.icon_type === 'custom' ? form.icon_url.trim() || null : null,
  };
  if (props.kind === 'portal') {
    payload.kind = 'portal';
    payload.url_internal = form.url_internal.trim() || null;
    payload.url_external = form.url_external.trim() || null;
    payload.tags = form.tags
      .split(/[,，]/)
      .map((s) => s.trim())
      .filter(Boolean);
    payload.category_id = form.category_id || null;
    payload.is_pinned = form.is_pinned;
  } else {
    payload.kind = 'tool';
  }

  saving.value = true;
  try {
    const saved = props.link ? await linksApi.update(props.link.id, payload) : await linksApi.create(payload);
    message.success(props.link ? '已保存' : '已创建');
    emit('saved', saved);
    emit('update:show', false);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
.icon-row { display: flex; gap: 8px; width: 100%; }
.modal-footer { display: flex; justify-content: flex-end; gap: 8px; }
@media (max-width: 640px) { .form-grid { grid-template-columns: 1fr; } }
</style>
