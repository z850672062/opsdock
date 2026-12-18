<template>
  <n-modal
    :show="show"
    preset="card"
    :title="template ? '编辑自定义模板' : '新建自定义模板'"
    :style="{ width: '800px', maxWidth: '96vw' }"
    @update:show="(v: boolean) => emit('update:show', v)"
  >
    <n-form label-placement="top" size="small">
      <div class="grid2">
        <n-form-item label="名称" required>
          <n-input v-model:value="form.name" maxlength="128" placeholder="如：创建 VLAN（测试）" />
        </n-form-item>
        <n-form-item label="slug（可选，留空自动生成）">
          <n-input v-model:value="form.slug" placeholder="custom-my-template（小写字母 / 数字 / 连字符）" />
        </n-form-item>
        <n-form-item label="厂商" required>
          <n-select v-model:value="form.vendor" :options="vendorOptions" />
        </n-form-item>
        <n-form-item label="平台">
          <n-input v-model:value="form.platform" placeholder="如 VRP / Comware V7 / IOS-XE / RGOS" />
        </n-form-item>
        <n-form-item label="分类">
          <n-select v-model:value="form.category" :options="categoryOptions" />
        </n-form-item>
        <n-form-item label="风险等级">
          <n-select v-model:value="form.risk_level" :options="riskOptions" />
        </n-form-item>
        <n-form-item label="版本">
          <n-input v-model:value="form.version" placeholder="1.0" />
        </n-form-item>
        <n-form-item label="启用">
          <n-switch v-model:value="form.enabled" />
        </n-form-item>
      </div>

      <n-form-item label="关键词（逗号分隔，用于搜索）">
        <n-input v-model:value="form.keywords" placeholder="vlan, 创建vlan, 划分" />
      </n-form-item>
      <n-form-item label="描述">
        <n-input v-model:value="form.description" type="textarea" :autosize="{ minRows: 1, maxRows: 3 }" />
      </n-form-item>
      <n-form-item label="风险说明（中 / 高风险时展示）">
        <n-input v-model:value="form.risk_note" />
      </n-form-item>

      <n-form-item label="参数定义（JSON 数组）">
        <n-input
          v-model:value="form.paramsText"
          class="mono-input"
          type="textarea"
          :autosize="{ minRows: 4, maxRows: 10 }"
          placeholder='[{"key":"vlan_id","label":"VLAN ID","type":"number","required":true,"default":10,"min":1,"max":4094}]'
        />
        <div class="hint muted">
          type 可选：text / number / select / switch / port_list / vlan_list / ipv4；select 的 options 为 [{ "label": "...", "value": "..." }]；text 可加 pattern 正则校验
        </div>
      </n-form-item>

      <n-form-item label="模板正文（Jinja2；以 # 开头的注释行会自动从“纯命令版”去掉）" required>
        <n-input
          v-model:value="form.body"
          class="mono-input"
          type="textarea"
          :autosize="{ minRows: 6, maxRows: 16 }"
          placeholder="# 注释&#10;{% for p in ports | expand_ports %}&#10;interface {{ p }}&#10; quit&#10;{% endfor %}"
        />
        <div class="hint muted">
          可用过滤器：expand_ports（展开端口范围）、expand_vlans（展开 VLAN 列表）、vlan_space（10 20 30 to 32）、vlan_csv（10,20,30-32）、netmask（24 → 255.255.255.0）
        </div>
      </n-form-item>

      <n-form-item label="纯命令正文（可选，留空时由正文自动去掉 # 注释行）">
        <n-input v-model:value="form.clean_body" class="mono-input" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" />
      </n-form-item>

      <n-form-item label="示例（JSON 数组，可选）">
        <n-input
          v-model:value="form.examplesText"
          class="mono-input"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 5 }"
          placeholder='[{"params":{"ports":"GE0/0/1"},"expected":["interface GE0/0/1"]}]'
        />
      </n-form-item>
    </n-form>

    <template #footer>
      <div class="footer">
        <n-button @click="emit('update:show', false)">取消</n-button>
        <n-button type="primary" :loading="saving" @click="submit">保存</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue';
import type { CommandTemplate } from '../api';
import { commandApi } from '../api';
import { CATEGORIES, VENDORS } from '../utils/commandMeta';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const props = defineProps<{ show: boolean; template: CommandTemplate | null }>();
const emit = defineEmits<{ (e: 'update:show', v: boolean): void; (e: 'saved', tpl: CommandTemplate): void }>();

const vendorOptions = VENDORS.map((v) => ({ label: v.label, value: v.value }));
const categoryOptions = CATEGORIES.map((c) => ({ label: c.label, value: c.value }));
const riskOptions = [
  { label: '低风险', value: 'low' },
  { label: '中风险', value: 'medium' },
  { label: '高风险', value: 'high' },
];

const saving = ref(false);
const form = reactive({
  name: '',
  slug: '',
  vendor: 'huawei',
  platform: '',
  category: 'other',
  keywords: '',
  description: '',
  risk_level: 'low',
  risk_note: '',
  version: '1.0',
  enabled: true,
  paramsText: '[]',
  body: '',
  clean_body: '',
  examplesText: '[]',
});

function reset() {
  const t = props.template;
  form.name = t?.name || '';
  form.slug = t?.slug || '';
  form.vendor = t?.vendor || 'huawei';
  form.platform = t?.platform || '';
  form.category = t?.category || 'other';
  form.keywords = (t?.keywords || []).join(', ');
  form.description = t?.description || '';
  form.risk_level = t?.risk_level || 'low';
  form.risk_note = t?.risk_note || '';
  form.version = t?.version || '1.0';
  form.enabled = t ? t.enabled : true;
  form.paramsText = JSON.stringify(t?.params || [], null, 2);
  form.body = t?.body || '';
  form.clean_body = t?.clean_body || '';
  form.examplesText = JSON.stringify(t?.examples || [], null, 2);
}

watch(
  () => props.show,
  (v) => {
    if (v) reset();
  },
);

function parseJsonArray(text: string, label: string): any[] | null {
  const raw = (text || '').trim();
  if (!raw) return [];
  try {
    const data = JSON.parse(raw);
    if (!Array.isArray(data)) {
      message.error(`${label} 必须是 JSON 数组`);
      return null;
    }
    return data;
  } catch (e) {
    message.error(`${label} 不是合法的 JSON：${(e as Error).message}`);
    return null;
  }
}

async function submit() {
  if (!form.name.trim()) return message.warning('请填写名称');
  if (!form.body.trim()) return message.warning('请填写模板正文');
  const params = parseJsonArray(form.paramsText, '参数定义');
  if (params === null) return;
  const examples = parseJsonArray(form.examplesText, '示例');
  if (examples === null) return;

  const payload: Record<string, unknown> = {
    name: form.name.trim(),
    vendor: form.vendor,
    platform: form.platform.trim(),
    category: form.category || 'other',
    keywords: form.keywords
      .split(/[,，]/)
      .map((s) => s.trim())
      .filter(Boolean),
    description: form.description.trim(),
    params,
    body: form.body,
    clean_body: form.clean_body.trim() ? form.clean_body : null,
    risk_level: form.risk_level,
    risk_note: form.risk_note.trim(),
    examples,
    version: form.version.trim() || '1.0',
    enabled: form.enabled,
  };
  const slug = form.slug.trim();
  if (slug) payload.slug = slug;

  saving.value = true;
  try {
    const saved = props.template
      ? await commandApi.update(props.template.id, payload)
      : await commandApi.create(payload);
    message.success('模板已保存');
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
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.hint { font-size: 12px; margin-top: 4px; line-height: 1.5; width: 100%; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
.mono-input :deep(textarea) { font-family: ui-monospace, "Cascadia Code", Consolas, Menlo, monospace; font-size: 12.5px; line-height: 1.55; }
@media (max-width: 640px) { .grid2 { grid-template-columns: 1fr; } }
</style>
