<template>
  <div class="page">
    <div class="back-row">
      <n-button text @click="router.push('/inspection')">← 返回巡检中心</n-button>
    </div>
    <n-spin :show="loading">
      <template v-if="run">
        <div class="page-head">
          <div>
            <h2>
              巡检运行 #{{ run.id }}
              <n-tag v-if="run.status === 'running'" size="small" type="info" :bordered="false">运行中</n-tag>
              <n-tag v-else-if="run.status === 'aborted'" size="small" type="error" :bordered="false">已中止</n-tag>
              <n-tag v-else size="small" type="success" :bordered="false">已完成</n-tag>
            </h2>
            <p class="page-sub">
              {{ triggerLabel(run.trigger_type) }} · 开始 {{ fmtDateTime(run.started_at) }} · 耗时 {{ runDuration(run) }}
              · 操作人 {{ run.operator_name || '—' }} · {{ scopeText(run.scope) }}
            </p>
          </div>
          <n-space align="center">
            <n-button :disabled="run.status === 'running'" @click="openReport('html')">
              <template #icon><n-icon :component="DocumentTextOutline" /></template>HTML 报告
            </n-button>
            <n-button :disabled="run.status === 'running'" @click="downloadReport('xlsx')">
              <template #icon><n-icon :component="DownloadOutline" /></template>Excel 报告
            </n-button>
            <n-button @click="reload()">
              <template #icon><n-icon :component="RefreshOutline" /></template>
            </n-button>
          </n-space>
        </div>

        <div v-if="run.status === 'running'" class="progress-wrap card-surface">
          <div class="progress-head">
            <n-spin size="small" />
            <span>正在巡检… {{ summary.completed_targets ?? 0 }} / {{ summary.total_targets ?? 0 }} 个目标已完成</span>
          </div>
          <n-progress type="line" :percentage="progressPct" :show-indicator="false" />
        </div>

        <div class="cards">
          <div class="card card-surface"><div class="num ok">{{ summary.targets?.ok ?? 0 }}</div><div class="lbl">通过（目标）</div></div>
          <div class="card card-surface"><div class="num warn">{{ summary.targets?.warn ?? 0 }}</div><div class="lbl">警告（目标）</div></div>
          <div class="card card-surface"><div class="num fail">{{ summary.targets?.fail ?? 0 }}</div><div class="lbl">失败（目标）</div></div>
          <div class="card card-surface"><div class="num fail">{{ summary.targets?.error ?? 0 }}</div><div class="lbl">错误（目标）</div></div>
          <div class="card card-surface wide">
            <div class="checks-line">
              检查项：<span class="st ok">通过 {{ summary.checks?.ok ?? 0 }}</span> ·
              <span class="st warn">警告 {{ summary.checks?.warn ?? 0 }}</span> ·
              <span class="st fail">失败 {{ summary.checks?.fail ?? 0 }}</span> ·
              <span class="st fail">错误 {{ summary.checks?.error ?? 0 }}</span>
            </div>
          </div>
        </div>

        <div class="filter-row">
          <n-checkbox v-model:checked="onlyAbnormal">仅显示异常项</n-checkbox>
          <span class="muted">共 {{ results.length }} 条检查结果<span v-if="onlyAbnormal">（异常 {{ abnormalCount }} 条）</span></span>
        </div>

        <div v-if="groups.length">
          <section v-for="g in groups" :key="g.key" class="card-surface tgt-card">
            <div class="tgt-head">
              <n-tag size="small" :type="checkStatusMeta(g.status).tag" :bordered="false">{{ checkStatusMeta(g.status).label }}</n-tag>
              <span class="tgt-name">{{ g.target_name }}</span>
              <n-tag v-if="g.target_type" size="tiny" :bordered="false">{{ targetTypeLabel(g.target_type) }}</n-tag>
              <span class="muted tgt-count">{{ g.results.length }} 项检查</span>
            </div>
            <div class="chk-table">
              <div class="chk-row head"><span>检查项</span><span>状态</span><span>说明</span><span class="dur">耗时</span></div>
              <div v-for="(r, i) in g.results" :key="i" class="chk-row">
                <span class="chk-label">{{ r.check_label }}</span>
                <span><n-tag size="small" :type="checkStatusMeta(r.status).tag" :bordered="false">{{ checkStatusMeta(r.status).label }}</n-tag></span>
                <span class="chk-msg">{{ r.message }}</span>
                <span class="dur muted">{{ r.duration_ms }} ms</span>
              </div>
            </div>
          </section>
        </div>
        <div v-else class="card-surface pad-empty">
          <n-empty :description="run.status === 'running' ? '等待第一个目标完成…' : onlyAbnormal ? '没有异常项' : '没有检查结果'" />
        </div>
      </template>

      <div v-else-if="!loading" class="card-surface pad-empty">
        <n-empty description="巡检记录不存在">
          <template #extra><n-button @click="router.push('/inspection')">返回巡检中心</n-button></template>
        </n-empty>
      </div>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { DocumentTextOutline, DownloadOutline, RefreshOutline } from '@vicons/ionicons5';
import type { CheckResultItem, RunDetail } from '../api';
import { inspectionApi } from '../api';
import { checkStatusMeta, runDuration, scopeText, targetTypeLabel, triggerLabel } from '../utils/inspectionMeta';
import { fmtDateTime } from '../utils/format';

const route = useRoute();
const router = useRouter();
const run = ref<RunDetail | null>(null);
const loading = ref(true);
const onlyAbnormal = ref(false);
let timer: number | undefined;

const summary = computed(() => run.value?.summary || {});
const results = computed(() => run.value?.results || []);
const abnormalCount = computed(() => results.value.filter((r) => r.status !== 'OK').length);
const progressPct = computed(() => {
  const total = summary.value.total_targets || 0;
  const done = summary.value.completed_targets || 0;
  if (!total) return 0;
  return Math.min(100, Math.round((done / total) * 100));
});

interface Group {
  key: string;
  target_name: string;
  target_type: string;
  status: string;
  results: CheckResultItem[];
}

function prio(s: string) {
  return ({ OK: 0, WARN: 1, FAIL: 2, ERROR: 3 } as Record<string, number>)[s] ?? 0;
}

const groups = computed<Group[]>(() => {
  const list = onlyAbnormal.value ? results.value.filter((r) => r.status !== 'OK') : results.value;
  const map = new Map<string, Group>();
  for (const r of list) {
    const key = r.target_id != null ? String(r.target_id) : String(r.target_name || '—');
    if (!map.has(key)) {
      map.set(key, { key, target_name: r.target_name || '—', target_type: r.target_type || '', status: 'OK', results: [] });
    }
    const g = map.get(key)!;
    g.results.push(r);
    if (prio(r.status) > prio(g.status)) g.status = r.status;
  }
  return [...map.values()];
});

async function reload(silent = false) {
  if (!silent) loading.value = true;
  try {
    run.value = await inspectionApi.run(Number(route.params.id));
  } catch {
    run.value = null;
  } finally {
    loading.value = false;
  }
  if (run.value?.status === 'running') schedulePoll();
}

function schedulePoll() {
  if (timer) window.clearInterval(timer);
  timer = window.setInterval(async () => {
    try {
      run.value = await inspectionApi.run(Number(route.params.id));
    } catch {
      /* ignore */
    }
    if (run.value?.status !== 'running' && timer) {
      window.clearInterval(timer);
      timer = undefined;
    }
  }, 1500);
}

function openReport(fmt: 'html') {
  window.open(inspectionApi.reportUrl(Number(route.params.id), fmt), '_blank');
}
function downloadReport(fmt: 'xlsx') {
  window.location.href = inspectionApi.reportUrl(Number(route.params.id), fmt);
}

onMounted(() => reload());
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>

<style scoped>
.back-row { margin-bottom: 6px; }
.page-head h2 { display: flex; align-items: center; gap: 8px; }
.progress-wrap { padding: 12px 16px; margin-bottom: 12px; }
.progress-head { display: flex; align-items: center; gap: 8px; font-size: 13px; margin-bottom: 8px; color: var(--od-primary); }
.cards { display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 10px; margin-bottom: 14px; }
.card { padding: 12px 14px; }
.card.wide { grid-column: 1 / -1; display: flex; align-items: center; }
.num { font-size: 26px; font-weight: 700; line-height: 1.2; }
.num.ok { color: #18a058; } .num.warn { color: #f0a020; } .num.fail { color: #d03050; }
.lbl { font-size: 12px; opacity: .62; margin-top: 2px; }
.checks-line { font-size: 13px; }
.st.ok { color: #18a058; } .st.warn { color: #f0a020; } .st.fail { color: #d03050; }
.filter-row { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; font-size: 13px; }
.tgt-card { margin-bottom: 12px; overflow: hidden; }
.tgt-head { display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--od-border); flex-wrap: wrap; }
.tgt-name { font-weight: 600; font-size: 14.5px; }
.tgt-count { font-size: 12px; margin-left: auto; }
.chk-table { padding: 2px 0; overflow-x: auto; }
.chk-row {
  display: grid; grid-template-columns: 170px 72px minmax(0, 1fr) 76px; gap: 10px; align-items: baseline;
  padding: 7px 14px; font-size: 13px; border-bottom: 1px solid var(--od-border); min-width: 640px;
}
.chk-row:last-child { border-bottom: none; }
.chk-row.head { font-size: 12px; opacity: .6; font-weight: 600; }
.chk-label { font-weight: 600; }
.chk-msg { word-break: break-all; white-space: pre-wrap; }
.dur { text-align: right; font-size: 12px; }
.pad-empty { padding: 40px 16px; }
@media (max-width: 760px) { .cards { grid-template-columns: repeat(2, 1fr); } }
</style>
