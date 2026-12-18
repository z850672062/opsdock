<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>凭据管理</h2>
        <p class="page-sub">SSH 密码 / 私钥、SNMP v1 / v2c / v3，全部加密存储、界面不显示明文；建议使用只读账号</p>
      </div>
      <n-button type="primary" @click="openCreate">
        <template #icon><n-icon :component="AddOutline" /></template>新增凭据
      </n-button>
    </div>

    <InspectionNav />

    <div class="card-surface list-wrap">
      <div v-if="items.length" class="tbl">
        <div class="tr head"><span>名称</span><span>类型</span><span>用户名 / 协议</span><span>密钥状态</span><span>操作</span></div>
        <div v-for="c in items" :key="c.id" class="tr">
          <span class="name">{{ c.name }}</span>
          <span><n-tag size="small" :bordered="false">{{ credTypeLabel(c.type) }}</n-tag></span>
          <span class="ellipsis">{{ userProtocol(c) }}</span>
          <span>
            <n-tag size="small" :type="c.secret_set ? 'success' : 'warning'" :bordered="false">{{ c.secret_set ? '已设置' : '未设置' }}</n-tag>
            <n-tag v-if="c.type !== 'ssh_password' && c.type !== 'snmp_v2c'" size="small" style="margin-left: 6px" :type="c.passphrase_set ? 'success' : 'default'" :bordered="false">
              {{ c.type === 'ssh_key' ? (c.passphrase_set ? '私钥口令已设置' : '无私钥口令') : (c.passphrase_set ? '加密密码已设置' : '无加密密码') }}
            </n-tag>
          </span>
          <span class="td-actions">
            <n-button size="tiny" :loading="testingId === c.id" @click="runTest(c)">格式检查</n-button>
            <n-button size="tiny" @click="openEdit(c)">编辑</n-button>
            <n-button size="tiny" type="error" quaternary @click="remove(c)">删除</n-button>
          </span>
        </div>
      </div>
      <n-empty v-else-if="!loading" description="还没有凭据" style="padding: 40px 0">
        <template #extra><n-button type="primary" @click="openCreate">新增凭据</n-button></template>
      </n-empty>
    </div>

    <n-alert type="info" :bordered="false" style="margin-top: 12px">
      凭据以 AES-256-GCM 加密保存在本地数据库（主密钥来自 <code>OPSDOCK_SECRET_KEY</code> 或 <code>data/secret.key</code>，请妥善备份）。
      “格式检查”只校验凭据格式（如私钥能否解析），真实连通性请到「巡检目标」页面点击目标的“测试”。
    </n-alert>

    <n-modal v-model:show="showEditor" preset="card" :title="editing ? '编辑凭据' : '新增凭据'" :style="{ width: '620px', maxWidth: '95vw' }">
      <n-form label-placement="top" size="small" @submit.prevent>
        <div class="grid2">
          <n-form-item label="名称" required>
            <n-input v-model:value="form.name" maxlength="128" placeholder="如：Linux 只读巡检账号" />
          </n-form-item>
          <n-form-item label="类型" required>
            <n-select :value="form.type" :options="typeOptions" :disabled="!!editing" @update:value="(v) => (form.type = v)" />
          </n-form-item>
        </div>

        <template v-if="form.type === 'ssh_password' || form.type === 'ssh_key' || form.type === 'snmp_v3'">
          <n-form-item :label="form.type === 'snmp_v3' ? 'SNMPv3 用户名' : 'SSH 用户名'" required>
            <n-input v-model:value="form.username" maxlength="64" placeholder="只读账号" />
          </n-form-item>
        </template>

        <template v-if="form.type === 'snmp_v2c'">
          <n-form-item label="SNMP 版本">
            <n-radio-group v-model:value="form.snmpVersion">
              <n-radio-button value="v2c">v2c（推荐）</n-radio-button>
              <n-radio-button value="v1">v1</n-radio-button>
            </n-radio-group>
          </n-form-item>
        </template>

        <template v-if="form.type === 'snmp_v3'">
          <div class="grid2">
            <n-form-item label="认证协议">
              <n-select v-model:value="form.authProtocol" :options="authOptions" />
            </n-form-item>
            <n-form-item label="加密协议">
              <n-select v-model:value="form.privProtocol" :options="privOptions" />
            </n-form-item>
          </div>
        </template>

        <n-form-item :label="secretLabel" :required="!editing">
          <n-input
            v-if="form.type === 'ssh_key'"
            v-model:value="form.secret"
            type="textarea"
            class="mono-input"
            :autosize="{ minRows: 4, maxRows: 10 }"
            :placeholder="editing ? '留空表示不修改私钥' : '粘贴私钥内容（PEM / OpenSSH 格式）'"
          />
          <n-input
            v-else-if="showSecret"
            v-model:value="form.secret"
            type="password"
            show-password-on="click"
            :placeholder="editing ? '留空表示不修改' : ''"
          />
        </n-form-item>

        <template v-if="form.type === 'ssh_key'">
          <n-form-item label="私钥口令（如私钥有加密口令则填写）">
            <n-input v-model:value="form.passphrase" type="password" show-password-on="click" :placeholder="editing ? '留空表示不修改' : '可选'" />
          </n-form-item>
        </template>
        <template v-if="form.type === 'snmp_v3' && form.privProtocol !== 'NONE'">
          <n-form-item label="加密密码（Priv Key）">
            <n-input v-model:value="form.passphrase" type="password" show-password-on="click" :placeholder="editing ? '留空表示不修改' : ''" />
          </n-form-item>
        </template>
      </n-form>
      <template #footer>
        <div class="footer">
          <n-button @click="showEditor = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="save">保存</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { AddOutline } from '@vicons/ionicons5';
import type { CredentialItem } from '../api';
import { credentialApi } from '../api';
import InspectionNav from '../components/InspectionNav.vue';
import { CRED_TYPES, credTypeLabel } from '../utils/inspectionMeta';
import { dialog, message } from '../ui';
import { errorMessage } from '../utils/format';

const items = ref<CredentialItem[]>([]);
const loading = ref(true);
const showEditor = ref(false);
const editing = ref<CredentialItem | null>(null);
const saving = ref(false);
const testingId = ref<number | null>(null);

const typeOptions = CRED_TYPES.map((c) => ({ label: c.label, value: c.value }));
const authOptions = [
  { label: 'SHA（推荐）', value: 'SHA' },
  { label: 'MD5', value: 'MD5' },
  { label: '不认证（noAuth）', value: 'NONE' },
];
const privOptions = [
  { label: 'AES（推荐）', value: 'AES' },
  { label: 'DES', value: 'DES' },
  { label: '不加密（noPriv）', value: 'NONE' },
];

const form = reactive({
  name: '',
  type: 'ssh_password' as string,
  username: '',
  secret: '',
  passphrase: '',
  snmpVersion: 'v2c',
  authProtocol: 'SHA',
  privProtocol: 'AES',
});

const showSecret = computed(() => {
  if (form.type === 'snmp_v3') return form.authProtocol !== 'NONE';
  return true;
});
const secretLabel = computed(() => {
  if (form.type === 'ssh_password') return '密码';
  if (form.type === 'ssh_key') return '私钥内容';
  if (form.type === 'snmp_v2c') return 'Community（只读团体名）';
  return '认证密码（Auth Key）';
});

function userProtocol(c: CredentialItem) {
  if (c.type === 'snmp_v2c') {
    const v = (c.extra && c.extra.version) || 'v2c';
    return `版本 ${v} · Community 已加密存储`;
  }
  if (c.type === 'snmp_v3') {
    const a = (c.extra && c.extra.auth_protocol) || 'SHA';
    const p = (c.extra && c.extra.priv_protocol) || 'AES';
    return `${c.username || '—'} · 认证 ${a} / 加密 ${p}`;
  }
  return c.username || '—';
}

async function load() {
  loading.value = true;
  try {
    items.value = await credentialApi.list();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}
onMounted(load);

function openCreate() {
  editing.value = null;
  form.name = '';
  form.type = 'ssh_password';
  form.username = '';
  form.secret = '';
  form.passphrase = '';
  form.snmpVersion = 'v2c';
  form.authProtocol = 'SHA';
  form.privProtocol = 'AES';
  showEditor.value = true;
}

function openEdit(c: CredentialItem) {
  editing.value = c;
  form.name = c.name;
  form.type = c.type;
  form.username = c.username || '';
  form.secret = '';
  form.passphrase = '';
  form.snmpVersion = (c.extra && c.extra.version) || 'v2c';
  form.authProtocol = (c.extra && c.extra.auth_protocol) || 'SHA';
  form.privProtocol = (c.extra && c.extra.priv_protocol) || 'AES';
  showEditor.value = true;
}

async function save() {
  if (!form.name.trim()) return message.warning('请填写名称');
  if (!editing.value) {
    if ((form.type === 'ssh_password' || form.type === 'ssh_key' || form.type === 'snmp_v3') && !form.username.trim())
      return message.warning('请填写用户名');
    if (showSecret.value && !form.secret.trim()) return message.warning(`请填写${secretLabel.value}`);
  }
  const payload: Record<string, unknown> = { name: form.name.trim() };
  if (!editing.value) payload.type = form.type;
  if (form.type === 'ssh_password' || form.type === 'ssh_key' || form.type === 'snmp_v3') payload.username = form.username.trim();
  if (form.secret.trim()) payload.secret = form.secret;
  if (form.passphrase.trim()) payload.passphrase = form.passphrase;
  if (form.type === 'snmp_v2c') payload.extra = { version: form.snmpVersion };
  if (form.type === 'snmp_v3') payload.extra = { auth_protocol: form.authProtocol, priv_protocol: form.privProtocol };
  saving.value = true;
  try {
    if (editing.value) await credentialApi.update(editing.value.id, payload);
    else await credentialApi.create(payload);
    message.success('已保存');
    showEditor.value = false;
    await load();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    saving.value = false;
  }
}

async function runTest(c: CredentialItem) {
  testingId.value = c.id;
  try {
    const res = await credentialApi.test(c.id);
    if (res.ok) message.success(res.message);
    else message.error(res.message);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    testingId.value = null;
  }
}

function remove(c: CredentialItem) {
  dialog.warning({
    title: '删除凭据',
    content: `确定删除凭据「${c.name}」吗？正在被巡检目标使用的凭据无法删除。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await credentialApi.remove(c.id);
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
.list-wrap { padding: 4px 0; overflow-x: auto; }
.tbl { min-width: 780px; }
.tr {
  display: grid; grid-template-columns: minmax(150px, 1fr) 210px minmax(160px, 1.2fr) minmax(190px, 1.2fr) 210px;
  gap: 10px; align-items: center; padding: 10px 14px; border-bottom: 1px solid var(--od-border); font-size: 13px;
}
.tr:last-child { border-bottom: none; }
.tr.head { font-size: 12px; opacity: .6; font-weight: 600; }
.name { font-weight: 600; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td-actions { display: flex; gap: 5px; flex-wrap: wrap; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.mono-input :deep(textarea) { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
@media (max-width: 640px) { .grid2 { grid-template-columns: 1fr; } }
</style>
