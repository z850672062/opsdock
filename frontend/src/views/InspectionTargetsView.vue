<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>巡检目标</h2>
        <p class="page-sub">URL 站点、TCP 端口、服务器（SSH）、网络设备（SNMP / SSH）；关联平台链接后可回写首页状态灯</p>
      </div>
      <n-button type="primary" @click="openCreate">
        <template #icon><n-icon :component="AddOutline" /></template>新增目标
      </n-button>
    </div>

    <InspectionNav />

    <div class="filter-row">
      <n-input v-model:value="q" placeholder="搜索名称 / 地址 / 标签" clearable style="width: 260px">
        <template #prefix><n-icon :component="SearchOutline" /></template>
      </n-input>
      <div class="chips">
        <button class="chip" :class="{ active: typeFilter === 'all' }" @click="typeFilter = 'all'">全部类型</button>
        <button v-for="t in TARGET_TYPES" :key="t.value" class="chip" :class="{ active: typeFilter === t.value }" @click="typeFilter = t.value">
          {{ t.label }}
        </button>
      </div>
    </div>

    <div class="card-surface list-wrap">
      <div v-if="visible.length" class="tbl">
        <div class="tr head">
          <span>名称</span><span>类型</span><span>地址</span><span>凭据 / 关联链接</span><span class="c">启用</span><span>操作</span>
        </div>
        <div v-for="t in visible" :key="t.id" class="tr" :class="{ dim: !t.enabled }">
          <div class="td-name">
            <div class="name">{{ t.name }}</div>
            <div v-if="t.tags && t.tags.length" class="tags">
              <n-tag v-for="tg in t.tags" :key="tg" size="tiny" :bordered="false">{{ tg }}</n-tag>
            </div>
          </div>
          <span><n-tag size="small" :bordered="false">{{ targetTypeLabel(t.type) }}</n-tag></span>
          <span class="mono addr" :title="addrText(t)">{{ addrText(t) }}</span>
          <div class="td-sub">
            <div class="ellipsis">{{ credName(t.credential_id) }}</div>
            <div class="ellipsis muted">{{ linkName(t.link_id) }}</div>
          </div>
          <span class="c"><n-switch :value="t.enabled" size="small" @update:value="(v) => toggleEnabled(t, v)" /></span>
          <span class="td-actions">
            <n-button size="tiny" :loading="testingId === t.id" @click="runTest(t)">测试</n-button>
            <n-button size="tiny" @click="openEdit(t)">编辑</n-button>
            <n-button size="tiny" type="error" quaternary @click="remove(t)">删除</n-button>
          </span>
        </div>
      </div>
      <n-empty v-else-if="!loading" :description="targets.length ? '没有匹配的目标' : '还没有巡检目标'" style="padding: 40px 0">
        <template #extra>
          <n-button v-if="!targets.length" type="primary" @click="openCreate">新增目标</n-button>
        </template>
      </n-empty>
    </div>

    <!-- 目标编辑 -->
    <n-modal v-model:show="showEditor" preset="card" :title="editing ? '编辑巡检目标' : '新增巡检目标'" :style="{ width: '680px', maxWidth: '95vw' }">
      <n-form label-placement="top" size="small" @submit.prevent>
        <div class="grid2">
          <n-form-item label="名称" required>
            <n-input v-model:value="form.name" maxlength="128" placeholder="如：核心交换机 SW1" />
          </n-form-item>
          <n-form-item label="类型" required>
            <n-select :value="form.type" :options="targetTypeOptions" @update:value="onTypeChange" />
          </n-form-item>
        </div>
        <div class="grid2">
          <n-form-item :label="form.type === 'url' ? 'URL' : '主机 / IP'" required>
            <n-input v-model:value="form.host" :placeholder="hostPlaceholder" />
          </n-form-item>
          <n-form-item v-if="form.type !== 'url'" label="端口">
            <n-input-number v-model:value="form.port" :min="1" :max="65535" :placeholder="portPlaceholder" style="width: 100%" />
          </n-form-item>
        </div>
        <div class="grid2">
          <n-form-item v-if="credTypesForTarget(form.type).length" label="凭据" required>
            <div class="w-full">
              <n-select v-model:value="form.credential_id" :options="credOptions" placeholder="选择凭据" />
              <div v-if="!credOptions.length" class="hint muted">还没有对应类型的凭据，请先到「凭据管理」新增。</div>
            </div>
          </n-form-item>
          <n-form-item label="关联平台链接（可选）">
            <div class="w-full">
              <n-select :value="form.link_id" :options="linkOptions" filterable placeholder="不关联" @update:value="onLinkChange" />
              <div class="hint muted">选择链接后自动填充名称与地址：URL 类型填完整 URL；SNMP / SSH / 端口类型从 URL 中提取主机 / IP（优先用内网地址）。巡检结果会回写该链接的状态灯。</div>
            </div>
          </n-form-item>
        </div>
        <div class="grid2">
          <n-form-item label="标签（逗号分隔）">
            <n-input v-model:value="form.tags" placeholder="如：核心, 机房A" />
          </n-form-item>
          <n-form-item label="启用">
            <n-switch v-model:value="form.enabled" />
          </n-form-item>
        </div>
        <n-form-item label="高级配置（JSON，可留空使用默认阈值）">
          <div class="w-full">
            <n-input v-model:value="form.configText" class="mono-input" type="textarea" :autosize="{ minRows: 3, maxRows: 8 }" :placeholder="TARGET_CONFIG_HINTS[form.type]" />
            <div class="hint muted">可用字段示例：{{ TARGET_CONFIG_HINTS[form.type] }}</div>
          </div>
        </n-form-item>
      </n-form>
      <template #footer>
        <div class="footer">
          <n-button @click="showEditor = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="save">保存</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 测试结果 -->
    <n-modal v-model:show="showTestResult" preset="card" :title="`测试结果：${testResult?.target?.name || ''}`" :style="{ width: '640px', maxWidth: '95vw' }">
      <div v-if="testResult" class="test-list">
        <div v-for="(r, i) in testResult.results" :key="i" class="test-row">
          <n-tag size="small" :type="checkStatusMeta(r.status).tag" :bordered="false">{{ checkStatusMeta(r.status).label }}</n-tag>
          <span class="t-label">{{ r.check_label }}</span>
          <span class="t-msg">{{ r.message }}</span>
          <span class="t-dur muted">{{ r.duration_ms }} ms</span>
        </div>
      </div>
      <template #footer>
        <div class="footer"><n-button @click="showTestResult = false">关闭</n-button></div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { AddOutline, SearchOutline } from '@vicons/ionicons5';
import type { CheckResultItem, CredentialItem, LinkItem, TargetItem } from '../api';
import { credentialApi, inspectionApi, linksApi } from '../api';
import InspectionNav from '../components/InspectionNav.vue';
import {
  CRED_TYPES,
  TARGET_CONFIG_HINTS,
  TARGET_TYPES,
  checkStatusMeta,
  credTypesForTarget,
  targetTypeLabel,
} from '../utils/inspectionMeta';
import { dialog, message } from '../ui';
import { errorMessage } from '../utils/format';

const targets = ref<TargetItem[]>([]);
const creds = ref<CredentialItem[]>([]);
const links = ref<LinkItem[]>([]);
const loading = ref(true);
const q = ref('');
const typeFilter = ref('all');
const showEditor = ref(false);
const editing = ref<TargetItem | null>(null);
const saving = ref(false);
const testingId = ref<number | null>(null);
const showTestResult = ref(false);
const testResult = ref<{ target: TargetItem; results: CheckResultItem[] } | null>(null);

const targetTypeOptions = TARGET_TYPES.map((t) => ({ label: t.label, value: t.value }));

const form = reactive({
  name: '',
  type: 'url' as string,
  host: '',
  port: null as number | null,
  credential_id: null as number | null,
  link_id: 0,
  tags: '',
  enabled: true,
  configText: '',
});

let autoName = '';
let autoHost = '';

function extractHost(url: string): string {
  try {
    const host = new URL(url).hostname || '';
    return host.replace(/^\[|\]$/g, '');
  } catch {
    return '';
  }
}

function applyLinkAutofill() {
  if (!form.link_id) return;
  const link = links.value.find((l) => l.id === form.link_id);
  if (!link) return;
  const primaryUrl = link.url_internal || link.url || '';
  if (form.type === 'url') {
    if (!form.host.trim() || form.host === autoHost) {
      form.host = primaryUrl;
      autoHost = primaryUrl;
    }
  } else {
    // SNMP / SSH / 端口等类型：从链接 URL 中提取主机名或 IP
    const h = extractHost(primaryUrl);
    if (h && (!form.host.trim() || form.host === autoHost)) {
      form.host = h;
      autoHost = h;
    }
  }
  if (!form.name.trim() || form.name === autoName) {
    form.name = link.name;
    autoName = link.name;
  }
}

function onLinkChange(v: number) {
  form.link_id = v || 0;
  applyLinkAutofill();
}

const hostPlaceholder = computed(() => {
  if (form.type === 'url') return '如 https://example.com 或 http://10.0.0.10:3000';
  if (form.type === 'port') return '如 10.0.0.10 或 db.example.com';
  return '如 10.0.0.1';
});
const portPlaceholder = computed(() => {
  if (form.type === 'port') return '如 443';
  if (form.type === 'netdev_snmp') return '默认 161';
  return '默认 22';
});
const credOptions = computed(() => {
  const allowed = credTypesForTarget(form.type);
  return creds.value
    .filter((c) => allowed.includes(c.type))
    .map((c) => ({ label: `${c.name}（${CRED_TYPES.find((x) => x.value === c.type)?.label || c.type}）`, value: c.id }));
});
const linkOptions = computed(() => [
  { label: '不关联', value: 0 },
  ...links.value.map((l) => ({ label: l.name, value: l.id })),
]);

const visible = computed(() => {
  const needle = q.value.trim().toLowerCase();
  return targets.value.filter((t) => {
    if (typeFilter.value !== 'all' && t.type !== typeFilter.value) return false;
    if (needle) {
      const hay = [t.name, t.host, ...(t.tags || [])].join(' ').toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  });
});

function addrText(t: TargetItem) {
  if (t.type === 'url') return t.host;
  return t.port ? `${t.host}:${t.port}` : t.host;
}
function credName(id: number | null) {
  if (!id) return '无凭据';
  return creds.value.find((c) => c.id === id)?.name || `凭据 #${id}`;
}
function linkName(id: number | null) {
  if (!id) return '未关联链接';
  return `链接：${links.value.find((l) => l.id === id)?.name || '#' + id}`;
}

async function load() {
  loading.value = true;
  try {
    const [t, c, l] = await Promise.all([
      inspectionApi.targets(),
      credentialApi.list(),
      linksApi.list({ kind: 'portal' }),
    ]);
    targets.value = t;
    creds.value = c;
    links.value = l;
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}
onMounted(load);

function resetForm() {
  form.name = '';
  form.type = 'url';
  form.host = '';
  form.port = null;
  form.credential_id = null;
  form.link_id = 0;
  form.tags = '';
  form.enabled = true;
  form.configText = '';
  autoName = '';
  autoHost = '';
}

function openCreate() {
  editing.value = null;
  resetForm();
  showEditor.value = true;
}

function openEdit(t: TargetItem) {
  editing.value = t;
  form.name = t.name;
  form.type = t.type;
  form.host = t.host;
  form.port = t.port;
  form.credential_id = t.credential_id || null;
  form.link_id = t.link_id || 0;
  form.tags = (t.tags || []).join(', ');
  form.enabled = t.enabled;
  form.configText = t.config && Object.keys(t.config).length ? JSON.stringify(t.config, null, 2) : '';
  const linked = links.value.find((l) => l.id === t.link_id);
  autoName = linked?.name || '';
  autoHost = linked ? linked.url_internal || linked.url : '';
  showEditor.value = true;
}

function onTypeChange(v: string) {
  form.type = v;
  if (v === 'url') {
    form.port = null;
    form.credential_id = null;
  } else if (!credTypesForTarget(v).includes(creds.value.find((c) => c.id === form.credential_id)?.type || '')) {
    form.credential_id = null;
  }
  if (v === 'server_ssh' || v === 'netdev_ssh') form.port = form.port || 22;
  else if (v === 'netdev_snmp') form.port = form.port || 161;
  form.configText = '';
  applyLinkAutofill();
}

async function save() {
  if (!form.name.trim()) return message.warning('请填写名称');
  if (!form.host.trim()) return message.warning('请填写地址');
  if (form.type === 'url' && !/^https?:\/\//i.test(form.host.trim())) return message.warning('URL 需以 http:// 或 https:// 开头');
  if (form.type === 'port' && !form.port) return message.warning('请填写端口');
  if (credTypesForTarget(form.type).length && !form.credential_id) return message.warning('请选择凭据');
  let config: Record<string, any> = {};
  if (form.configText.trim()) {
    try {
      const parsed = JSON.parse(form.configText);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('需为 JSON 对象');
      config = parsed;
    } catch (e) {
      return message.error(`高级配置不是合法的 JSON 对象：${(e as Error).message}`);
    }
  }
  const payload: Record<string, unknown> = {
    name: form.name.trim(),
    type: form.type,
    host: form.host.trim(),
    port: form.type === 'url' ? null : form.port || null,
    credential_id: credTypesForTarget(form.type).length ? form.credential_id || null : null,
    link_id: form.link_id || null,
    tags: form.tags.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
    enabled: form.enabled,
    config,
  };
  saving.value = true;
  try {
    if (editing.value) await inspectionApi.updateTarget(editing.value.id, payload);
    else await inspectionApi.createTarget(payload);
    message.success('已保存');
    showEditor.value = false;
    await load();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    saving.value = false;
  }
}

async function toggleEnabled(t: TargetItem, v: boolean) {
  try {
    const updated = await inspectionApi.updateTarget(t.id, { enabled: v });
    t.enabled = updated.enabled;
    message.success(updated.enabled ? '已启用' : '已停用');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function runTest(t: TargetItem) {
  testingId.value = t.id;
  try {
    const res = await inspectionApi.testTarget(t.id);
    testResult.value = { target: t, results: res.results };
    showTestResult.value = true;
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    testingId.value = null;
  }
}

function remove(t: TargetItem) {
  dialog.warning({
    title: '删除巡检目标',
    content: `确定删除「${t.name}」吗？历史巡检记录会保留。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await inspectionApi.removeTarget(t.id);
        message.success('已删除');
        await load();
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}
</script>

<style scoped>
.filter-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chip {
  border: 1px solid var(--od-border); background: var(--od-card); color: var(--od-text);
  border-radius: 999px; padding: 4px 12px; font-size: 12.5px; cursor: pointer;
}
.chip:hover { border-color: var(--od-primary); }
.chip.active { background: var(--od-primary); border-color: var(--od-primary); color: #fff; }
.list-wrap { padding: 4px 0; overflow-x: auto; }
.tbl { min-width: 980px; }
.tr {
  display: grid; grid-template-columns: minmax(180px, 1.2fr) 128px minmax(170px, 1fr) minmax(150px, 0.9fr) 56px 236px;
  gap: 10px; align-items: center; padding: 10px 14px; border-bottom: 1px solid var(--od-border); font-size: 13px;
}
.tr:last-child { border-bottom: none; }
.tr.head { font-size: 12px; opacity: .6; font-weight: 600; }
.tr.dim { opacity: .55; }
.tr .c { text-align: center; }
.name { font-weight: 600; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tags { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 3px; }
.addr { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td-sub { min-width: 0; font-size: 12px; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td-actions { display: flex; gap: 5px; flex-wrap: wrap; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.w-full { width: 100%; }
.hint { font-size: 12px; margin-top: 4px; width: 100%; line-height: 1.5; word-break: break-all; }
.mono-input :deep(textarea) { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
.test-list { display: flex; flex-direction: column; }
.test-row { display: flex; align-items: baseline; gap: 8px; padding: 8px 2px; border-bottom: 1px solid var(--od-border); font-size: 13px; }
.test-row:last-child { border-bottom: none; }
.t-label { font-weight: 600; flex-shrink: 0; }
.t-msg { flex: 1; min-width: 0; word-break: break-all; }
.t-dur { font-size: 11px; flex-shrink: 0; }
@media (max-width: 640px) { .grid2 { grid-template-columns: 1fr; } }
</style>
