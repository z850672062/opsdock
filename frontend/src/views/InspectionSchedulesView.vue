<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>定时任务</h2>
        <p class="page-sub">按 Cron 表达式自动执行巡检（5 字段：分 时 日 月 周），结果与手动巡检一样可导出报告</p>
      </div>
      <n-button type="primary" @click="openCreate">
        <template #icon><n-icon :component="AddOutline" /></template>新增定时任务
      </n-button>
    </div>

    <InspectionNav />

    <div class="card-surface list-wrap">
      <div v-if="items.length" class="tbl">
        <div class="tr head"><span>名称</span><span>Cron</span><span>巡检范围</span><span class="c">启用</span><span>上次运行</span><span>下次运行</span><span>操作</span></div>
        <div v-for="s in items" :key="s.id" class="tr" :class="{ dim: !s.enabled }">
          <span class="name">{{ s.name }}</span>
          <span class="mono">{{ s.cron }}</span>
          <span class="ellipsis" :title="scopeText(s.scope, targetName)">{{ scopeText(s.scope, targetName) }}</span>
          <span class="c"><n-switch :value="s.enabled" size="small" @update:value="(v) => toggleEnabled(s, v)" /></span>
          <span>{{ fmtDateTime(s.last_run_at) }}</span>
          <span>{{ fmtDateTime(s.next_run_at) }}</span>
          <span class="td-actions">
            <n-button size="tiny" @click="openEdit(s)">编辑</n-button>
            <n-button size="tiny" type="error" quaternary @click="remove(s)">删除</n-button>
          </span>
        </div>
      </div>
      <n-empty v-else-if="!loading" description="还没有定时任务" style="padding: 40px 0">
        <template #extra><n-button type="primary" @click="openCreate">新增定时任务</n-button></template>
      </n-empty>
    </div>

    <n-modal v-model:show="showEditor" preset="card" :title="editing ? '编辑定时任务' : '新增定时任务'" :style="{ width: '640px', maxWidth: '95vw' }">
      <n-form label-placement="top" size="small" @submit.prevent>
        <div class="grid2">
          <n-form-item label="名称" required>
            <n-input v-model:value="form.name" maxlength="128" placeholder="如：每日凌晨全量巡检" />
          </n-form-item>
          <n-form-item label="启用">
            <n-switch v-model:value="form.enabled" />
          </n-form-item>
        </div>
        <n-form-item label="Cron 表达式（分 时 日 月 周）" required>
          <n-input v-model:value="form.cron" class="mono-input" placeholder="0 3 * * *" />
          <div class="preset-row">
            <n-button v-for="p in cronPresets" :key="p.cron" size="tiny" secondary @click="form.cron = p.cron">{{ p.label }}</n-button>
          </div>
        </n-form-item>

        <n-form-item label="巡检范围">
          <n-radio-group v-model:value="form.scopeType">
            <n-radio-button value="links">导航台全部链接</n-radio-button>
            <n-radio-button value="all">全部启用目标</n-radio-button>
            <n-radio-button value="tag">按标签</n-radio-button>
            <n-radio-button value="targets">选择目标</n-radio-button>
          </n-radio-group>
          <div style="margin-top: 10px; width: 100%">
            <n-select v-if="form.scopeType === 'tag'" v-model:value="form.tag" :options="tagOptions" filterable tag placeholder="选择或输入标签" />
            <div v-else-if="form.scopeType === 'targets'" class="pick-list">
              <label v-for="t in enabledTargets" :key="t.id" class="pick-row">
                <n-checkbox :checked="form.targetIds.includes(t.id)" @update:checked="(v) => togglePick(t.id, v)" />
                <span class="pick-name">{{ t.name }}</span>
                <n-tag size="tiny" :bordered="false">{{ targetTypeLabel(t.type) }}</n-tag>
              </label>
              <div v-if="!enabledTargets.length" class="muted" style="padding: 6px 2px; font-size: 12px">没有启用的巡检目标</div>
            </div>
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
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { AddOutline } from '@vicons/ionicons5';
import type { ScheduleItem, TargetItem } from '../api';
import { inspectionApi } from '../api';
import InspectionNav from '../components/InspectionNav.vue';
import { scopeText, targetTypeLabel } from '../utils/inspectionMeta';
import { dialog, message } from '../ui';
import { errorMessage, fmtDateTime } from '../utils/format';

const items = ref<ScheduleItem[]>([]);
const targets = ref<TargetItem[]>([]);
const loading = ref(true);
const showEditor = ref(false);
const editing = ref<ScheduleItem | null>(null);
const saving = ref(false);

const cronPresets = [
  { label: '每 10 分钟', cron: '*/10 * * * *' },
  { label: '每小时', cron: '0 * * * *' },
  { label: '每天 03:00', cron: '0 3 * * *' },
  { label: '工作日 09:00', cron: '0 9 * * 1-5' },
  { label: '每周一 08:30', cron: '30 8 * * 1' },
];

const form = reactive({
  name: '',
  cron: '',
  enabled: true,
  scopeType: 'all' as 'links' | 'all' | 'tag' | 'targets',
  tag: null as string | null,
  targetIds: [] as number[],
});

const enabledTargets = computed(() => targets.value.filter((t) => t.enabled));
const tagOptions = computed(() => {
  const set = new Set<string>();
  targets.value.forEach((t) => (t.tags || []).forEach((x) => set.add(x)));
  return [...set].map((t) => ({ label: t, value: t }));
});

function targetName(id: number) {
  return targets.value.find((t) => t.id === id)?.name || `#${id}`;
}

async function load() {
  loading.value = true;
  try {
    const [s, t] = await Promise.all([inspectionApi.schedules(), inspectionApi.targets()]);
    items.value = s;
    targets.value = t;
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
  form.cron = '0 3 * * *';
  form.enabled = true;
  form.scopeType = 'all';
  form.tag = null;
  form.targetIds = [];
  showEditor.value = true;
}

function openEdit(s: ScheduleItem) {
  editing.value = s;
  form.name = s.name;
  form.cron = s.cron;
  form.enabled = s.enabled;
  const sc = s.scope || {};
  form.scopeType = sc.type === 'tag' ? 'tag' : sc.type === 'targets' ? 'targets' : sc.type === 'links' ? 'links' : 'all';
  form.tag = sc.tag || null;
  form.targetIds = Array.isArray(sc.ids) ? sc.ids.map(Number) : [];
  showEditor.value = true;
}

function togglePick(id: number, v: boolean) {
  if (v) form.targetIds = [...form.targetIds, id];
  else form.targetIds = form.targetIds.filter((x) => x !== id);
}

async function save() {
  if (!form.name.trim()) return message.warning('请填写名称');
  if (!form.cron.trim()) return message.warning('请填写 Cron 表达式');
  let scope: Record<string, unknown>;
  if (form.scopeType === 'links') scope = { type: 'links' };
  else if (form.scopeType === 'all') scope = { type: 'all' };
  else if (form.scopeType === 'tag') {
    if (!form.tag) return message.warning('请选择或输入标签');
    scope = { type: 'tag', tag: form.tag };
  } else {
    if (!form.targetIds.length) return message.warning('请至少选择一个目标');
    scope = { type: 'targets', ids: form.targetIds };
  }
  const payload = { name: form.name.trim(), cron: form.cron.trim(), scope, enabled: form.enabled };
  saving.value = true;
  try {
    if (editing.value) await inspectionApi.updateSchedule(editing.value.id, payload);
    else await inspectionApi.createSchedule(payload);
    message.success('已保存');
    showEditor.value = false;
    await load();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    saving.value = false;
  }
}

async function toggleEnabled(s: ScheduleItem, v: boolean) {
  try {
    const updated = await inspectionApi.updateSchedule(s.id, { enabled: v });
    Object.assign(s, updated);
    message.success(updated.enabled ? '已启用' : '已停用');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function remove(s: ScheduleItem) {
  dialog.warning({
    title: '删除定时任务',
    content: `确定删除定时巡检「${s.name}」吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await inspectionApi.removeSchedule(s.id);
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
.tbl { min-width: 960px; }
.tr {
  display: grid; grid-template-columns: minmax(140px, 1fr) 120px minmax(180px, 1.3fr) 56px 140px 140px 130px;
  gap: 10px; align-items: center; padding: 10px 14px; border-bottom: 1px solid var(--od-border); font-size: 13px;
}
.tr:last-child { border-bottom: none; }
.tr.head { font-size: 12px; opacity: .6; font-weight: 600; }
.tr.dim { opacity: .55; }
.tr .c { text-align: center; }
.name { font-weight: 600; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td-actions { display: flex; gap: 5px; }
.grid2 { display: grid; grid-template-columns: 1fr 160px; gap: 0 14px; }
.preset-row { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
.pick-list { max-height: 220px; overflow: auto; border: 1px solid var(--od-border); border-radius: 8px; padding: 4px 8px; }
.pick-row { display: flex; align-items: center; gap: 8px; padding: 5px 2px; cursor: pointer; font-size: 13px; }
.pick-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mono-input :deep(input) { font-family: ui-monospace, Consolas, monospace; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
</style>
