<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>审计日志</h2>
        <p class="page-sub">记录登录、写操作、设置变更与备份等关键动作（AI 触发与定时任务在后续里程碑写入同一张表）</p>
      </div>
      <n-space align="center">
        <n-select v-model:value="action" :options="actionOptions" style="width: 240px" @update:value="onFilter" />
        <n-button @click="load">
          <template #icon><n-icon :component="RefreshOutline" /></template>刷新
        </n-button>
      </n-space>
    </div>

    <div class="card-surface table-wrap">
      <n-data-table
        remote
        :columns="columns"
        :data="items"
        :loading="loading"
        :pagination="pagination"
        :bordered="false"
        @update:page="onPage"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue';
import { NTag } from 'naive-ui';
import { RefreshOutline } from '@vicons/ionicons5';
import type { AuditItem } from '../api';
import { auditApi } from '../api';
import { message } from '../ui';
import { errorMessage, fmtDateTime } from '../utils/format';

const items = ref<AuditItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const action = ref('');

const actionOptions = [
  { label: '全部动作', value: '' },
  { label: '登录（含失败）', value: 'auth.login' },
  { label: '初始化', value: 'auth.init' },
  { label: '修改口令', value: 'auth.change_passcode' },
  { label: '链接操作', value: 'link.' },
  { label: '分类操作', value: 'category.' },
  { label: '导入 / 导出', value: 'links.' },
  { label: '设置变更', value: 'settings.update' },
  { label: '数据备份', value: 'system.backup' },
];

const columns = [
  { title: '时间', key: 'ts', width: 150, render: (row: AuditItem) => fmtDateTime(row.ts) },
  { title: '操作人', key: 'username', width: 90, render: (row: AuditItem) => row.username || '—' },
  { title: '来源', key: 'source', width: 80 },
  { title: '动作', key: 'action', width: 170 },
  { title: '摘要', key: 'summary', ellipsis: { tooltip: true } },
  {
    title: '结果',
    key: 'result',
    width: 80,
    render: (row: AuditItem) =>
      h(NTag, { type: row.result === 'success' ? 'success' : 'error', size: 'small', bordered: false }, { default: () => (row.result === 'success' ? '成功' : '失败') }),
  },
];

const pagination = computed(() => ({ page: page.value, pageSize: pageSize.value, itemCount: total.value }));

async function load() {
  loading.value = true;
  try {
    const res = await auditApi.list({ action: action.value || undefined, page: page.value, page_size: pageSize.value });
    items.value = res.items;
    total.value = res.total;
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

function onFilter() {
  page.value = 1;
  load();
}
function onPage(p: number) {
  page.value = p;
  load();
}

onMounted(load);
</script>

<style scoped>
.table-wrap { padding: 8px 12px; }
</style>
