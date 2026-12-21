<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>系统设置</h2>
        <p class="page-sub">基础设置、管理员口令与数据备份</p>
      </div>
    </div>

    <div class="settings-grid">
      <section class="card-surface pad">
        <h3>基础设置</h3>
        <n-form label-placement="top">
          <n-form-item label="站点名称">
            <n-input v-model:value="base.site_name" maxlength="64" placeholder="OpsDock" />
          </n-form-item>
          <n-form-item label="时区">
            <n-select v-model:value="base.timezone" :options="tzOptions" filterable tag />
          </n-form-item>
          <n-form-item label="默认主题">
            <n-select v-model:value="base.theme" :options="themeOptions" />
          </n-form-item>
          <n-button type="primary" :loading="savingBase" @click="saveBase">保存设置</n-button>
        </n-form>
      </section>

      <section class="card-surface pad">
        <h3>修改管理员口令</h3>
        <n-form label-placement="top">
          <n-form-item label="原口令">
            <n-input v-model:value="pwd.old" type="password" show-password-on="click" />
          </n-form-item>
          <n-form-item label="新口令（至少 6 位）">
            <n-input v-model:value="pwd.new1" type="password" show-password-on="click" />
          </n-form-item>
          <n-form-item label="确认新口令">
            <n-input v-model:value="pwd.new2" type="password" show-password-on="click" />
          </n-form-item>
          <n-button type="primary" :loading="savingPwd" @click="savePwd">修改口令</n-button>
        </n-form>
      </section>

      <section class="card-surface pad">
        <h3>数据备份</h3>
        <p class="muted">导出 SQLite 数据库与已上传的图标文件（zip）。备份中的凭据为密文；加密主密钥不包含在内，请单独保存 <code>secret.key</code>。</p>
        <div class="info-row"><span class="muted">当前数据</span> 链接 {{ info?.links ?? '—' }} · 工具 {{ info?.tools ?? '—' }} · 分类 {{ info?.categories ?? '—' }} · 审计 {{ info?.audits ?? '—' }}</div>
        <n-button @click="downloadBackup">
          <template #icon><n-icon :component="DownloadOutline" /></template>下载备份（zip）
        </n-button>
        <p class="muted" style="font-size: 12px; margin-top: 10px">
          恢复：停止容器后将备份 zip 解压覆盖 data/ 目录再启动（保留原 secret.key），详见部署文档。
        </p>
      </section>

      <section class="card-surface pad">
        <h3>关于</h3>
        <p>OpsDock（运维码头）v{{ settings?.version || '1.0.0' }} · MIT License</p>
        <p class="muted">把散落的运维平台、工具和设备，停靠到一个工作台。</p>
        <div class="about-links">
          <a href="https://github.com/z850672062/opsdock" target="_blank" rel="noopener">GitHub 仓库</a>
          <a href="https://github.com/z850672062/opsdock/blob/main/docs/DEPLOYMENT.md" target="_blank" rel="noopener">部署与运维指南</a>
          <a href="https://github.com/z850672062/opsdock/blob/main/docs/ACCEPTANCE.md" target="_blank" rel="noopener">V1 验收对照</a>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { DownloadOutline } from '@vicons/ionicons5';
import type { SettingsInfo, SystemInfo } from '../api';
import { authApi, settingsApi, systemApi } from '../api';
import { useAppStore, type ThemeMode } from '../stores/app';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const app = useAppStore();
const settings = ref<SettingsInfo | null>(null);
const info = ref<SystemInfo | null>(null);
const savingBase = ref(false);
const savingPwd = ref(false);
const base = reactive({ site_name: 'OpsDock', timezone: 'Asia/Shanghai', theme: 'system' });
const pwd = reactive({ old: '', new1: '', new2: '' });

const tzOptions = [
  'Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Taipei', 'Asia/Tokyo', 'Asia/Singapore', 'UTC',
  'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Los_Angeles',
].map((v) => ({ label: v, value: v }));

const themeOptions = [
  { label: '跟随系统', value: 'system' },
  { label: '浅色', value: 'light' },
  { label: '深色', value: 'dark' },
];

onMounted(async () => {
  try {
    settings.value = await settingsApi.get();
    base.site_name = settings.value.site_name;
    base.timezone = settings.value.timezone;
    base.theme = settings.value.theme;
  } catch (err) {
    message.error(errorMessage(err));
  }
  try {
    info.value = await systemApi.info();
  } catch {
    /* ignore */
  }
});

async function saveBase() {
  if (!base.site_name.trim()) return message.warning('站点名称不能为空');
  savingBase.value = true;
  try {
    const res = await settingsApi.patch({ ...base, site_name: base.site_name.trim() });
    settings.value = res;
    app.siteName = res.site_name;
    app.setTheme(res.theme as ThemeMode, true);
    message.success('设置已保存');
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    savingBase.value = false;
  }
}

async function savePwd() {
  if (pwd.new1.length < 6) return message.warning('新口令至少 6 位');
  if (pwd.new1 !== pwd.new2) return message.warning('两次输入的新口令不一致');
  savingPwd.value = true;
  try {
    await authApi.changePasscode(pwd.old, pwd.new1);
    pwd.old = pwd.new1 = pwd.new2 = '';
    message.success('口令已修改');
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    savingPwd.value = false;
  }
}

function downloadBackup() {
  window.location.href = systemApi.backupUrl;
}
</script>

<style scoped>
.settings-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 14px; align-items: start; }
.pad { padding: 18px 20px; }
.pad h3 { margin: 0 0 12px; font-size: 15px; font-weight: 600; }
.info-row { font-size: 13px; margin: 8px 0 14px; display: flex; gap: 8px; flex-wrap: wrap; }
code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.about-links { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; margin-top: 8px; }
.about-links a { color: var(--od-primary); text-decoration: none; }
.about-links a:hover { text-decoration: underline; }
</style>
