<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>网络拓扑</h2>
        <p class="page-sub">拖拽绘制拓扑、节点联动巡检状态与管理入口、基于拓扑生成设备配置</p>
      </div>
      <n-space align="center">
        <n-button @click="triggerImport">
          <template #icon><n-icon :component="CloudUploadOutline" /></template>导入 JSON
        </n-button>
        <input ref="fileInput" type="file" accept=".json,application/json" style="display: none" @change="onImportFile" />
        <n-dropdown :options="createOptions" trigger="click" @select="onCreateSelect">
          <n-button type="primary">
            <template #icon><n-icon :component="AddOutline" /></template>新建拓扑
          </n-button>
        </n-dropdown>
      </n-space>
    </div>

    <n-spin :show="loading">
      <div v-if="items.length" class="topo-grid">
        <div v-for="t in items" :key="t.id" class="topo-card card-surface" @click="openEditor(t)">
          <div class="tc-head">
            <div class="tc-name" :title="t.name">{{ t.name }}</div>
            <n-dropdown trigger="click" :options="cardMenu" @select="(k: string) => onCardMenu(k, t)">
              <n-button quaternary circle size="tiny" @click.stop>
                <template #icon><n-icon :component="EllipsisHorizontal" /></template>
              </n-button>
            </n-dropdown>
          </div>
          <div class="tc-desc muted">{{ t.description || '暂无描述' }}</div>
          <svg class="tc-preview" viewBox="0 0 300 150" preserveAspectRatio="xMidYMid meet">
            <line
              v-for="(ed, i) in preview(t).edges"
              :key="'e' + i"
              :x1="ed.x1" :y1="ed.y1" :x2="ed.x2" :y2="ed.y2"
              stroke="rgba(127,127,127,.45)" stroke-width="1.3"
            />
            <circle v-for="(nd, i) in preview(t).nodes" :key="'n' + i" :cx="nd.x" :cy="nd.y" r="6.5" :fill="nd.color" fill-opacity="0.9" />
          </svg>
          <div class="tc-foot">
            <span class="muted">{{ t.data.nodes.length }} 个节点 · {{ t.data.edges.length }} 条连线</span>
            <span class="muted">v{{ t.version }} · {{ fmtDateTime(t.updated_at) }}</span>
          </div>
        </div>
      </div>
      <div v-else-if="!loading" class="card-surface pad empty">
        <n-empty description="还没有拓扑图">
          <template #extra>
            <div class="empty-actions">
              <n-button type="primary" @click="createNew('blank')">新建空白拓扑</n-button>
              <n-button @click="createNew('campus')">从园区网示例创建</n-button>
              <n-button @click="createNew('dc')">从数据中心示例创建</n-button>
            </div>
          </template>
        </n-empty>
      </div>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { AddOutline, CloudUploadOutline, EllipsisHorizontal } from '@vicons/ionicons5';
import type { TopologyItem } from '../api';
import { topologyApi } from '../api';
import { nodeTypeMeta } from '../utils/topoMeta';
import { sampleCampus, sampleDc } from '../utils/topoSamples';
import { dialog, message } from '../ui';
import { errorMessage, fmtDateTime } from '../utils/format';

const router = useRouter();
const items = ref<TopologyItem[]>([]);
const loading = ref(true);
const fileInput = ref<HTMLInputElement | null>(null);

const createOptions = [
  { label: '空白拓扑', key: 'blank' },
  { label: '园区网示例', key: 'campus' },
  { label: '数据中心示例', key: 'dc' },
];
const cardMenu = [
  { label: '打开编辑', key: 'open' },
  { label: '复制一份', key: 'duplicate' },
  { label: '导出 JSON', key: 'export' },
  { type: 'divider', key: 'd' },
  { label: '删除', key: 'delete' },
];

async function load() {
  loading.value = true;
  try {
    items.value = await topologyApi.list();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

onMounted(load);

function preview(t: TopologyItem) {
  const nodes = t.data?.nodes || [];
  const edges = t.data?.edges || [];
  if (!nodes.length) return { nodes: [], edges: [] as Array<{ x1: number; y1: number; x2: number; y2: number }> };
  const xs = nodes.map((n) => n.x);
  const ys = nodes.map((n) => n.y);
  const minX = Math.min(...xs) - 80;
  const maxX = Math.max(...xs) + 80;
  const minY = Math.min(...ys) - 40;
  const maxY = Math.max(...ys) + 40;
  const w = Math.max(maxX - minX, 1);
  const h = Math.max(maxY - minY, 1);
  const scale = Math.min(280 / w, 130 / h);
  const ox = 150 - ((minX + maxX) / 2) * scale;
  const oy = 75 - ((minY + maxY) / 2) * scale;
  const pos = new Map(nodes.map((n) => [n.id, { x: n.x * scale + ox, y: n.y * scale + oy, color: nodeTypeMeta(n.type).color }]));
  const outEdges = edges
    .map((e) => {
      const a = pos.get(e.source);
      const b = pos.get(e.target);
      return a && b ? { x1: a.x, y1: a.y, x2: b.x, y2: b.y } : null;
    })
    .filter(Boolean) as Array<{ x1: number; y1: number; x2: number; y2: number }>;
  return { nodes: [...pos.values()], edges: outEdges };
}

function openEditor(t: TopologyItem) {
  router.push({ name: 'topology-editor', params: { id: t.id } });
}

function onCreateSelect(key: string) {
  createNew(key as 'blank' | 'campus' | 'dc');
}

async function createNew(kind: 'blank' | 'campus' | 'dc') {
  try {
    let name = '未命名拓扑';
    let data: any = undefined;
    let description = '';
    if (kind === 'campus') {
      name = '园区网示例';
      description = '三层架构示例：出口防火墙、核心、汇聚、接入与服务器区';
      data = sampleCampus();
    } else if (kind === 'dc') {
      name = '数据中心示例';
      description = '小型数据中心示例拓扑';
      data = sampleDc();
    }
    const created = await topologyApi.create({ name, description, data });
    message.success('已创建');
    router.push({ name: 'topology-editor', params: { id: created.id } });
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function onCardMenu(key: string, t: TopologyItem) {
  if (key === 'open') openEditor(t);
  else if (key === 'duplicate') duplicate(t);
  else if (key === 'export') window.location.href = topologyApi.exportUrl(t.id);
  else if (key === 'delete') remove(t);
}

async function duplicate(t: TopologyItem) {
  try {
    await topologyApi.duplicate(t.id);
    message.success('已复制');
    await load();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function remove(t: TopologyItem) {
  dialog.warning({
    title: '删除拓扑',
    content: `确定删除「${t.name}」吗？此操作不可撤销。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await topologyApi.remove(t.id);
        message.success('已删除');
        await load();
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

function triggerImport() {
  fileInput.value?.click();
}

async function onImportFile(ev: Event) {
  const input = ev.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file) return;
  try {
    const text = await file.text();
    const data = JSON.parse(text);
    const created = await topologyApi.importTopology(data);
    message.success(`已导入「${created.name}」`);
    await load();
  } catch (err) {
    message.error(err instanceof SyntaxError ? 'JSON 解析失败，请检查文件内容' : errorMessage(err));
  }
}
</script>

<style scoped>
.pad { padding: 18px 20px; }
.empty { padding: 48px 16px; }
.empty-actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
.topo-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
.topo-card { padding: 14px 16px 12px; cursor: pointer; display: flex; flex-direction: column; gap: 6px; transition: border-color .15s, box-shadow .15s; }
.topo-card:hover { border-color: var(--od-primary); box-shadow: 0 4px 14px rgba(0, 0, 0, .07); }
.tc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.tc-name { font-size: 15px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tc-desc { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tc-preview { width: 100%; height: 150px; border-radius: 8px; background: rgba(127, 127, 127, .06); border: 1px solid var(--od-border); }
.tc-foot { display: flex; align-items: center; justify-content: space-between; font-size: 12px; gap: 8px; flex-wrap: wrap; }
</style>
