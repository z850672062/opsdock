<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>一键巡检</h2>
        <p class="page-sub">对链接、端口、服务器与网络设备做只读巡检 · 生成报告并回写链接状态灯</p>
      </div>
      <n-space align="center">
        <n-button @click="reload">
          <template #icon><n-icon :component="RefreshOutline" /></template>刷新
        </n-button>
        <n-button type="primary" size="large" @click="openRunModal">
          <template #icon><n-icon :component="PlayOutline" /></template>一键巡检
        </n-button>
      </n-space>
    </div>

    <InspectionNav />

    <div class="ov-grid">
      <div class="ov-card card-surface" @click="router.push('/inspection/targets')">
        <div class="ov-num">{{ ov?.targets_enabled ?? '—' }}<span class="ov-sub"> / {{ ov?.targets_total ?? '—' }}</span></div>
        <div class="ov-lbl">巡检目标（启用 / 总数）</div>
      </div>
      <div class="ov-card card-surface" @click="router.push('/inspection/credentials')">
        <div class="ov-num">{{ ov?.credentials_total ?? '—' }}</div>
        <div class="ov-lbl">凭据</div>
      </div>
      <div class="ov-card card-surface" @click="router.push('/inspection/schedules')">
        <div class="ov-num">{{ ov?.schedules_enabled ?? '—' }}<span class="ov-sub"> / {{ ov?.schedules_total ?? '—' }}</span></div>
        <div class="ov-lbl">定时任务（启用 / 总数）</div>
      </div>
      <div class="ov-card card-surface" @click="lastRun && openRun(lastRun)">
        <template v-if="lastRun">
          <div class="ov-num small">
            <span class="st ok">{{ lastRun.summary?.targets?.ok ?? 0 }}</span> /
            <span class="st warn">{{ lastRun.summary?.targets?.warn ?? 0 }}</span> /
            <span class="st fail">{{ lastRun.summary?.targets?.fail ?? 0 }}</span> /
            <span class="st fail">{{ lastRun.summary?.targets?.error ?? 0 }}</span>
          </div>
          <div class="ov-lbl">上次巡检 · 通过 / 警告 / 失败 / 错误 · {{ fmtDateTime(lastRun.started_at) }}</div>
        </template>
        <template v-else>
          <div class="ov-num small muted">暂无巡检记录</div>
          <div class="ov-lbl">上次巡检</div>
        </template>
      </div>
    </div>

    <div v-if="runningCount > 0" class="running-tip">
      <n-spin size="small" /> <span>有 {{ runningCount }} 个巡检正在进行，结果会自动刷新…</span>
    </div>

    <section class="card-surface list-wrap">
      <div class="list-title">巡检历史</div>
      <div v-if="runs.length" class="run-table">
        <div class="run-row head">
          <span>编号</span><span>开始时间</span><span>触发方式</span><span>范围</span>
          <span class="c">通过</span><span class="c">警告</span><span class="c">失败</span><span class="c">错误</span>
          <span>耗时</span><span>操作人</span><span>操作</span>
        </div>
        <div v-for="r in runs" :key="r.id" class="run-row" @click="openRun(r)">
          <span class="mono">
            #{{ r.id }}
            <n-tag v-if="r.status === 'running'" size="tiny" type="info" :bordered="false" style="margin-left: 4px">运行中</n-tag>
            <n-tag v-else-if="r.status === 'aborted'" size="tiny" type="error" :bordered="false" style="margin-left: 4px">已中止</n-tag>
          </span>
          <span>{{ fmtDateTime(r.started_at) }}</span>
          <span>{{ triggerLabel(r.trigger_type) }}</span>
          <span class="ellipsis" :title="scopeText(r.scope)">{{ scopeText(r.scope) }}</span>
          <span class="c st ok">{{ r.summary?.targets?.ok ?? 0 }}</span>
          <span class="c st warn">{{ r.summary?.targets?.warn ?? 0 }}</span>
          <span class="c st fail">{{ r.summary?.targets?.fail ?? 0 }}</span>
          <span class="c st fail">{{ r.summary?.targets?.error ?? 0 }}</span>
          <span>{{ runDuration(r) }}</span>
          <span class="ellipsis">{{ r.operator_name || '—' }}</span>
          <span><n-button size="tiny" @click.stop="openRun(r)">查看 / 报告</n-button></span>
        </div>
      </div>
      <n-empty v-else-if="!loading" description="还没有巡检记录，点击右上角「一键巡检」开始" style="padding: 40px 0">
        <template #extra>
          <div class="empty-actions">
            <n-button @click="router.push('/inspection/targets')">去添加巡检目标</n-button>
          </div>
        </template>
      </n-empty>
    </section>

    <n-modal v-model:show="showRunModal" preset="card" title="一键巡检" :style="{ width: '620px', maxWidth: '95vw' }">
      <div class="tool-form">
        <n-radio-group v-model:value="scopeType">
          <n-radio-button value="links">导航台全部链接</n-radio-button>
          <n-radio-button value="all">全部启用目标</n-radio-button>
          <n-radio-button value="tag">按标签</n-radio-button>
          <n-radio-button value="targets">选择目标</n-radio-button>
        </n-radio-group>
        <n-alert v-if="scopeType === 'links'" type="info" :bordered="false">
          巡检导航台里所有平台链接的可用性（状态码 / 响应耗时 / 证书 / 关键词），结果会回写首页的状态灯。
        </n-alert>
        <template v-if="scopeType === 'tag'">
          <n-select v-model:value="tagValue" :options="tagOptions" filterable tag placeholder="选择或输入标签" />
        </template>
        <template v-else-if="scopeType === 'targets'">
          <div v-if="enabledTargets.length" class="pick-list">
            <label v-for="t in enabledTargets" :key="t.id" class="pick-row">
              <n-checkbox :checked="pickedIds.includes(t.id)" @update:checked="(v) => togglePick(t.id, v)" />
              <span class="pick-name">{{ t.name }}</span>
              <n-tag size="tiny" :bordered="false">{{ targetTypeLabel(t.type) }}</n-tag>
            </label>
          </div>
          <n-empty v-else description="没有启用的巡检目标" size="small" />
        </template>
        <n-alert v-if="!enabledTargets.length && scopeType === 'all'" type="warning" :bordered="false">
          还没有启用的巡检目标，请先到「巡检目标」页面添加。
          <n-button text type="primary" size="tiny" @click="goTargets">去添加</n-button>
        </n-alert>
        <div class="muted" style="font-size: 12px">
          巡检为只读操作：URL / 端口做连通性检查，SSH / SNMP 只采集信息，不会修改设备配置。
        </div>
      </div>
      <template #footer>
        <div class="footer">
          <n-button @click="showRunModal = false">取消</n-button>
          <n-button type="primary" :loading="starting" :disabled="!canStart" @click="startRun">开始巡检</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { PlayOutline, RefreshOutline } from '@vicons/ionicons5';
import type { InspectionOverview, RunItem, TargetItem } from '../api';
import { inspectionApi } from '../api';
import InspectionNav from '../components/InspectionNav.vue';
import { runDuration, scopeText, targetTypeLabel, triggerLabel } from '../utils/inspectionMeta';
import { message } from '../ui';
import { errorMessage, fmtDateTime } from '../utils/format';

const router = useRouter();
const ov = ref<InspectionOverview | null>(null);
const runs = ref<RunItem[]>([]);
const loading = ref(true);
const showRunModal = ref(false);
const targets = ref<TargetItem[]>([]);
const scopeType = ref<'links' | 'all' | 'tag' | 'targets'>('links');
const tagValue = ref<string | null>(null);
const pickedIds = ref<number[]>([]);
const starting = ref(false);
let timer: number | undefined;

const lastRun = computed(() => ov.value?.last_run || null);
const enabledTargets = computed(() => targets.value.filter((t) => t.enabled));
const runningCount = computed(() => (ov.value?.running_runs || 0) + runs.value.filter((r) => r.status === 'running').length);
const tagOptions = computed(() => {
  const set = new Set<string>();
  targets.value.forEach((t) => (t.tags || []).forEach((x) => set.add(x)));
  return [...set].map((t) => ({ label: t, value: t }));
});
const canStart = computed(() => {
  if (scopeType.value === 'links') return true;
  if (scopeType.value === 'all') return enabledTargets.value.length > 0;
  if (scopeType.value === 'tag') return !!tagValue.value;
  return pickedIds.value.length > 0;
});

async function reload() {
  try {
    const [o, r] = await Promise.all([inspectionApi.overview(), inspectionApi.runs(50)]);
    ov.value = o;
    runs.value = r;
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
  if (runningCount.value > 0) schedulePoll();
}

function schedulePoll() {
  if (timer) window.clearInterval(timer);
  timer = window.setInterval(() => {
    if (runningCount.value > 0 || runs.value.some((r) => r.status === 'running')) {
      reload();
    } else if (timer) {
      window.clearInterval(timer);
      timer = undefined;
    }
  }, 2500);
}

async function openRunModal() {
  showRunModal.value = true;
  pickedIds.value = [];
  scopeType.value = 'links';
  tagValue.value = null;
  try {
    targets.value = await inspectionApi.targets();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function togglePick(id: number, v: boolean) {
  if (v) pickedIds.value = [...pickedIds.value, id];
  else pickedIds.value = pickedIds.value.filter((x) => x !== id);
}

function goTargets() {
  showRunModal.value = false;
  router.push('/inspection/targets');
}

function openRun(r: RunItem) {
  router.push({ name: 'inspection-run', params: { id: r.id } });
}

async function startRun() {
  let scope: Record<string, unknown>;
  if (scopeType.value === 'links') scope = { type: 'links' };
  else if (scopeType.value === 'all') scope = { type: 'all' };
  else if (scopeType.value === 'tag') scope = { type: 'tag', tag: tagValue.value };
  else scope = { type: 'targets', ids: pickedIds.value };
  starting.value = true;
  try {
    const run = await inspectionApi.createRun(scope);
    showRunModal.value = false;
    message.success('巡检已开始');
    router.push({ name: 'inspection-run', params: { id: run.id } });
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    starting.value = false;
  }
}

onMounted(reload);
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>

<style scoped>
.ov-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 14px; }
.ov-card { padding: 14px 16px; cursor: pointer; transition: border-color .15s, box-shadow .15s; }
.ov-card:hover { border-color: var(--od-primary); box-shadow: 0 4px 14px rgba(0, 0, 0, .06); }
.ov-num { font-size: 28px; font-weight: 700; line-height: 1.2; }
.ov-num.small { font-size: 18px; }
.ov-sub { font-size: 14px; opacity: .55; font-weight: 500; }
.ov-lbl { font-size: 12px; opacity: .62; margin-top: 4px; }
.st.ok { color: #18a058; } .st.warn { color: #f0a020; } .st.fail { color: #d03050; }
.running-tip { display: flex; align-items: center; gap: 8px; font-size: 13px; margin-bottom: 12px; color: var(--od-primary); }
.list-wrap { padding: 10px 14px 6px; }
.list-title { font-size: 15px; font-weight: 600; margin: 6px 2px 10px; }
.run-table { overflow-x: auto; }
.run-row {
  display: grid;
  grid-template-columns: 90px 140px 90px minmax(160px, 1fr) 52px 52px 52px 52px 80px 110px 110px;
  gap: 8px; align-items: center; min-width: 1020px;
  padding: 9px 6px; border-bottom: 1px solid var(--od-border); font-size: 13px; cursor: pointer;
}
.run-row:last-child { border-bottom: none; }
.run-row:hover { background: var(--od-hover); }
.run-row.head { cursor: default; font-size: 12px; opacity: .6; font-weight: 600; }
.run-row.head:hover { background: transparent; }
.run-row .c { text-align: center; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pick-list { max-height: 300px; overflow: auto; border: 1px solid var(--od-border); border-radius: 8px; padding: 4px 8px; }
.pick-row { display: flex; align-items: center; gap: 8px; padding: 6px 2px; border-bottom: 1px solid var(--od-border); cursor: pointer; font-size: 13px; }
.pick-row:last-child { border-bottom: none; }
.pick-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
.empty-actions { display: flex; gap: 8px; }
</style>
