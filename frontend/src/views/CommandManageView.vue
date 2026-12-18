<template>
  <div class="page">
    <div class="back-row">
      <n-button text @click="router.push('/commands')">← 返回命令生成器</n-button>
    </div>
    <div class="page-head">
      <div>
        <h2>模板管理</h2>
        <p class="page-sub">内置模板不可修改，可“克隆”后编辑；支持自定义模板与 JSON / YAML 导入导出</p>
      </div>
      <n-space align="center">
        <n-button @click="exportScope('all')">
          <template #icon><n-icon :component="DownloadOutline" /></template>导出全部
        </n-button>
        <n-button @click="exportScope('custom')">导出自定义</n-button>
        <n-button @click="openImport">
          <template #icon><n-icon :component="CloudUploadOutline" /></template>导入
        </n-button>
        <n-button type="primary" @click="openCreate">
          <template #icon><n-icon :component="AddOutline" /></template>新建模板
        </n-button>
      </n-space>
    </div>

    <div class="card-surface list-wrap">
      <div class="row head-row">
        <span class="col-name">模板</span>
        <span class="col-vendor">厂商</span>
        <span class="col-cat">分类</span>
        <span class="col-risk">风险</span>
        <span class="col-enabled">启用</span>
        <span class="col-actions">操作</span>
      </div>
      <div v-for="t in items" :key="t.id" class="row" :class="{ dim: !t.enabled }">
        <div class="col-name">
          <div class="name-line">
            <span class="name">{{ t.name }}</span>
            <n-tag size="tiny" :type="t.is_builtin ? 'default' : 'info'" :bordered="false">{{ t.is_builtin ? '内置' : '自定义' }}</n-tag>
          </div>
          <div class="slug muted">{{ t.slug }} · {{ t.platform || '—' }}</div>
        </div>
        <span class="col-vendor"><n-tag size="small" :type="vendorTagType(t.vendor)" :bordered="false">{{ vendorLabel(t.vendor) }}</n-tag></span>
        <span class="col-cat">{{ categoryLabel(t.category) }}</span>
        <span class="col-risk"><n-tag size="small" :type="riskTagType(t.risk_level)" :bordered="false">{{ riskLabel(t.risk_level) }}</n-tag></span>
        <span class="col-enabled">
          <n-switch :value="t.enabled" size="small" @update:value="(v: boolean) => toggleEnabled(t, v)" />
        </span>
        <span class="col-actions">
          <n-button size="tiny" @click="goGenerate(t)">生成</n-button>
          <n-button size="tiny" @click="cloneTpl(t)">克隆</n-button>
          <n-button v-if="!t.is_builtin" size="tiny" @click="openEdit(t)">编辑</n-button>
          <n-button v-if="!t.is_builtin" size="tiny" type="error" quaternary @click="remove(t)">删除</n-button>
        </span>
      </div>
      <n-empty v-if="!loading && !items.length" description="暂无模板" style="padding: 36px 0" />
    </div>

    <TemplateEditorModal v-model:show="showEditor" :template="editing" @saved="load" />

    <n-modal v-model:show="showImport" preset="card" title="导入模板（JSON / YAML）" :style="{ width: '560px', maxWidth: '94vw' }">
      <div class="tool-form">
        <input ref="importInput" type="file" accept=".json,.yaml,.yml,application/json" @change="onImportFile" />
        <n-alert type="info" :bordered="false">
          支持 OpsDock 导出的 JSON，或包含 templates 数组的 YAML / JSON 文件；slug 与内置模板相同的条目会被跳过。
        </n-alert>
        <n-radio-group v-model:value="importMode">
          <n-radio value="skip">slug 已存在则跳过</n-radio>
          <n-radio value="overwrite">slug 已存在则覆盖（仅自定义模板）</n-radio>
        </n-radio-group>
      </div>
      <template #footer>
        <div class="footer">
          <n-button @click="showImport = false">取消</n-button>
          <n-button type="primary" :disabled="!importFile" :loading="importing" @click="doImport">开始导入</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { AddOutline, CloudUploadOutline, DownloadOutline } from '@vicons/ionicons5';
import type { CommandTemplate } from '../api';
import { commandApi } from '../api';
import TemplateEditorModal from '../components/TemplateEditorModal.vue';
import { categoryLabel, riskLabel, riskTagType, vendorLabel, vendorTagType } from '../utils/commandMeta';
import { dialog, message } from '../ui';
import { errorMessage } from '../utils/format';

const router = useRouter();
const items = ref<CommandTemplate[]>([]);
const loading = ref(true);
const showEditor = ref(false);
const editing = ref<CommandTemplate | null>(null);
const showImport = ref(false);
const importMode = ref<'skip' | 'overwrite'>('skip');
const importFile = ref<File | null>(null);
const importing = ref(false);
const importInput = ref<HTMLInputElement | null>(null);

async function load() {
  loading.value = true;
  try {
    items.value = await commandApi.list({ include_disabled: true });
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

onMounted(load);

function goGenerate(t: CommandTemplate) {
  router.push({ name: 'command-generate', params: { id: t.id } });
}

function openCreate() {
  editing.value = null;
  showEditor.value = true;
}
function openEdit(t: CommandTemplate) {
  editing.value = t;
  showEditor.value = true;
}

async function toggleEnabled(t: CommandTemplate, v: boolean) {
  try {
    const updated = await commandApi.update(t.id, { enabled: v });
    t.enabled = updated.enabled;
    message.success(updated.enabled ? '已启用' : '已停用');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function cloneTpl(t: CommandTemplate) {
  try {
    const copy = await commandApi.clone(t.id);
    message.success('已创建副本，可点“编辑”修改');
    await load();
    openEdit(items.value.find((x) => x.id === copy.id) || copy);
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function remove(t: CommandTemplate) {
  dialog.warning({
    title: '删除自定义模板',
    content: `确定删除「${t.name}」吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await commandApi.remove(t.id);
        message.success('已删除');
        await load();
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

function exportScope(scope: 'custom' | 'all') {
  window.location.href = commandApi.exportUrl(scope);
}

function openImport() {
  importFile.value = null;
  importMode.value = 'skip';
  if (importInput.value) importInput.value.value = '';
  showImport.value = true;
}

function onImportFile(ev: Event) {
  const input = ev.target as HTMLInputElement;
  importFile.value = input.files?.[0] || null;
}

async function doImport() {
  if (!importFile.value) return;
  importing.value = true;
  try {
    const res = await commandApi.importFile(importFile.value, importMode.value);
    message.success(`导入完成：新增 ${res.created}，更新 ${res.updated}，跳过 ${res.skipped}`);
    showImport.value = false;
    await load();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    importing.value = false;
  }
}
</script>

<style scoped>
.back-row { margin-bottom: 8px; }
.list-wrap { overflow-x: auto; padding: 4px 0; }
.row {
  display: grid;
  grid-template-columns: minmax(240px, 1fr) 70px 84px 76px 52px 232px;
  gap: 10px; align-items: center; min-width: 860px;
  padding: 10px 16px; border-bottom: 1px solid var(--od-border);
}
.row:last-child { border-bottom: none; }
.head-row { font-size: 12px; opacity: .6; padding-top: 8px; padding-bottom: 8px; }
.row.dim { opacity: .55; }
.name-line { display: flex; align-items: center; gap: 6px; min-width: 0; }
.name { font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.slug { font-size: 11.5px; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.col-cat { font-size: 13px; }
.col-actions { display: flex; gap: 5px; justify-content: flex-start; flex-wrap: wrap; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
</style>
