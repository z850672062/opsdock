<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>命令生成器</h2>
        <p class="page-sub">搜索场景 → 选模板 → 填参数 → 生成带注释配置并复制（只生成文本，不会下发到设备）</p>
      </div>
      <n-space align="center">
        <n-button @click="showAiModal = true">
          <template #icon><n-icon :component="SparklesOutline" /></template>AI 兜底生成
        </n-button>
        <n-button @click="showHistory = true">
          <template #icon><n-icon :component="TimeOutline" /></template>生成历史
        </n-button>
        <n-button type="primary" @click="router.push('/commands/manage')">
          <template #icon><n-icon :component="ConstructOutline" /></template>模板管理
        </n-button>
      </n-space>
    </div>

    <div class="search-row">
      <n-input v-model:value="q" size="large" clearable placeholder="搜索场景 / 命令，如 vlan 划分、trunk、聚合、静态路由、save">
        <template #prefix><n-icon :component="SearchOutline" /></template>
      </n-input>
    </div>

    <div class="filter-row">
      <div class="chips">
        <button class="chip" :class="{ active: vendor === 'all' }" @click="vendor = 'all'">全部厂商</button>
        <button v-for="v in VENDORS" :key="v.value" class="chip" :class="{ active: vendor === v.value }" @click="vendor = v.value">{{ v.label }}</button>
      </div>
      <n-select v-model:value="category" :options="categoryOptions" clearable placeholder="全部分类" style="width: 170px" />
    </div>

    <n-spin :show="loading">
      <div v-if="visible.length" class="tpl-grid">
        <div v-for="t in visible" :key="t.id" class="tpl-card card-surface" @click="goGenerate(t)">
          <div class="tpl-top">
            <n-tag size="small" :type="vendorTagType(t.vendor)" :bordered="false">{{ vendorLabel(t.vendor) }}</n-tag>
            <n-tag size="small" :bordered="false">{{ categoryLabel(t.category) }}</n-tag>
            <n-tag v-if="!t.is_builtin" size="small" type="info" :bordered="false">自定义</n-tag>
            <n-tag v-if="t.risk_level === 'high'" size="small" type="error" :bordered="false">高风险</n-tag>
            <span class="tpl-platform muted">{{ t.platform }}</span>
          </div>
          <div class="tpl-name">{{ t.name }}</div>
          <div class="tpl-desc muted">{{ t.description }}</div>
          <div class="tpl-foot">
            <span class="muted">{{ t.params.length ? t.params.length + ' 个参数' : '无参数，直接生成' }}</span>
            <span class="go-link">去生成 →</span>
          </div>
        </div>
      </div>
      <div v-else-if="!loading" class="empty card-surface">
        <n-empty :description="emptyText">
          <template #extra>
            <div class="empty-extra">
              <n-button v-if="hasFilter" @click="clearFilter">清空搜索 / 筛选</n-button>
              <n-button @click="router.push('/commands/manage')">管理 / 自定义模板</n-button>
              <n-button type="primary" secondary @click="showAiModal = true">
                <template #icon><n-icon :component="SparklesOutline" /></template>用 AI 生成
              </n-button>
            </div>
          </template>
        </n-empty>
      </div>
    </n-spin>

    <n-drawer v-model:show="showHistory" :width="500" :style="{ maxWidth: '94vw' }">
      <n-drawer-content closable>
        <template #header>生成历史</template>
        <div v-if="history.length" class="hist-toolbar">
          <span class="muted">最近 {{ history.length }} 条</span>
          <n-button size="tiny" quaternary type="error" @click="clearHistory">清空历史</n-button>
        </div>
        <div v-if="history.length" class="hist-list">
          <div v-for="h in history" :key="h.id" class="hist-item">
            <div class="hist-top">
              <n-tag size="tiny" :type="vendorTagType(h.vendor)" :bordered="false">{{ vendorLabel(h.vendor) }}</n-tag>
              <span class="hist-name">{{ h.template_name }}</span>
              <span class="hist-meta muted">{{ fmtDateTime(h.created_at) }}</span>
            </div>
            <pre class="hist-code">{{ h.output }}</pre>
            <div class="hist-actions">
              <n-button size="tiny" :disabled="!h.template_id" @click="refill(h)">回填参数再生成</n-button>
              <n-button size="tiny" @click="copyHistory(h)">复制命令</n-button>
            </div>
          </div>
        </div>
        <n-empty v-else description="还没有生成记录" size="small" style="margin-top: 60px" />
      </n-drawer-content>
    </n-drawer>

    <AiCommandModal v-model:show="showAiModal" @saved="load" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { ConstructOutline, SearchOutline, SparklesOutline, TimeOutline } from '@vicons/ionicons5';
import type { CommandHistoryItem, CommandTemplate } from '../api';
import { commandApi } from '../api';
import AiCommandModal from '../components/AiCommandModal.vue';
import { CATEGORIES, VENDORS, categoryLabel, vendorLabel, vendorTagType } from '../utils/commandMeta';
import { dialog, message } from '../ui';
import { copyText, errorMessage, fmtDateTime } from '../utils/format';

const router = useRouter();
const templates = ref<CommandTemplate[]>([]);
const loading = ref(true);
const q = ref('');
const vendor = ref('all');
const category = ref<string | null>(null);
const showHistory = ref(false);
const showAiModal = ref(false);
const history = ref<CommandHistoryItem[]>([]);

const categoryOptions = CATEGORIES.map((c) => ({ label: c.label, value: c.value }));

const hasFilter = computed(() => !!q.value.trim() || vendor.value !== 'all' || !!category.value);
const emptyText = computed(() =>
  hasFilter.value ? '没有找到匹配的模板' : '还没有可用的模板（可到“模板管理”新建或导入）',
);

const visible = computed(() => {
  const needle = q.value.trim().toLowerCase();
  return templates.value.filter((t) => {
    if (vendor.value !== 'all' && t.vendor !== vendor.value) return false;
    if (category.value && t.category !== category.value) return false;
    if (needle) {
      const hay = [t.name, t.description, t.slug, t.platform, ...(t.keywords || [])].join(' ').toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  });
});

async function load() {
  loading.value = true;
  try {
    templates.value = await commandApi.list();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

function clearFilter() {
  q.value = '';
  vendor.value = 'all';
  category.value = null;
}

function goGenerate(t: CommandTemplate) {
  router.push({ name: 'command-generate', params: { id: t.id } });
}

async function loadHistory() {
  try {
    history.value = await commandApi.history(30);
  } catch (err) {
    message.error(errorMessage(err));
  }
}

watch(showHistory, (v) => {
  if (v) loadHistory();
});

function refill(h: CommandHistoryItem) {
  if (!h.template_id) return;
  router.push({ name: 'command-generate', params: { id: h.template_id }, query: { history: String(h.id) } });
}

async function copyHistory(h: CommandHistoryItem) {
  const ok = await copyText(h.output);
  if (ok) message.success('已复制（含注释；粘贴前请自行去掉 # 注释行）');
}

function clearHistory() {
  dialog.warning({
    title: '清空生成历史',
    content: '确定清空全部命令生成历史吗？',
    positiveText: '清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await commandApi.clearHistory();
        history.value = [];
        message.success('已清空');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

onMounted(load);
</script>

<style scoped>
.search-row { margin-bottom: 12px; max-width: 720px; }
.filter-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chip {
  border: 1px solid var(--od-border); background: var(--od-card); color: var(--od-text);
  border-radius: 999px; padding: 4px 14px; font-size: 13px; cursor: pointer;
}
.chip:hover { border-color: var(--od-primary); }
.chip.active { background: var(--od-primary); border-color: var(--od-primary); color: #fff; }
.tpl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.tpl-card { padding: 14px 16px; cursor: pointer; display: flex; flex-direction: column; gap: 8px; transition: border-color .15s, box-shadow .15s; }
.tpl-card:hover { border-color: var(--od-primary); box-shadow: 0 4px 14px rgba(0, 0, 0, .07); }
.tpl-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.tpl-platform { font-size: 11px; margin-left: auto; }
.tpl-name { font-size: 15px; font-weight: 600; }
.tpl-desc { font-size: 12.5px; line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 38px; }
.tpl-foot { display: flex; align-items: center; justify-content: space-between; font-size: 12px; margin-top: 2px; }
.go-link { color: var(--od-primary); font-weight: 600; }
.empty { padding: 48px 16px; }
.empty-extra { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
.hist-toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.hist-list { display: flex; flex-direction: column; gap: 10px; }
.hist-item { border: 1px solid var(--od-border); border-radius: 10px; padding: 10px 12px; }
.hist-top { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.hist-name { font-size: 13px; font-weight: 600; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hist-meta { font-size: 11px; flex-shrink: 0; }
.hist-code { margin: 0 0 8px; padding: 8px 10px; border-radius: 8px; background: rgba(127, 127, 127, .08); font-family: ui-monospace, Consolas, monospace; font-size: 12px; line-height: 1.55; max-height: 180px; overflow: auto; white-space: pre-wrap; word-break: break-all; }
.hist-actions { display: flex; gap: 6px; }
</style>
