<template>
  <div class="editor-page">
    <div v-if="loading" class="loading-wrap"><n-spin size="large" /></div>

    <div v-else-if="!topo" class="page">
      <div class="card-surface pad">
        <n-empty description="拓扑不存在或已被删除">
          <template #extra><n-button @click="router.push('/topology')">返回拓扑列表</n-button></template>
        </n-empty>
      </div>
    </div>

    <template v-else>
      <div class="toolbar card-surface">
        <div class="tb-left">
          <n-button size="small" @click="router.push('/topology')">← 返回</n-button>
          <n-input v-model:value="doc.name" size="small" class="name-input" placeholder="拓扑名称" maxlength="128" @blur="commitHistory" />
          <span class="save-status" :class="saveState">{{ saveText }}</span>
        </div>
        <div class="tb-right">
          <n-button size="small" :disabled="histIndex <= 0" title="撤销 (Ctrl+Z)" @click="undo">撤销</n-button>
          <n-button size="small" :disabled="histIndex >= history.length - 1" title="重做 (Ctrl+Y)" @click="redo">重做</n-button>
          <n-button size="small" @click="fitView">适应画布</n-button>
          <div class="overlay-switch" title="按关联链接的巡检状态给节点着色">
            <span class="muted">状态叠加</span>
            <n-switch v-model:value="statusOverlay" size="small" />
          </div>
          <n-button size="small" title="从本拓扑导入设备到配置备份" @click="goConfigBackup">备份配置</n-button>
          <n-button size="small" :loading="saving" @click="save(true)">保存</n-button>
          <n-dropdown :options="exportMenu" trigger="click" @select="onExport">
            <n-button size="small">导出</n-button>
          </n-dropdown>
        </div>
      </div>

      <n-alert v-if="conflict" type="error" :bordered="false" class="conflict-bar">
        <template #header>版本冲突</template>
        拓扑已被其他页面或用户修改，自动保存已暂停。
        <template #action>
          <n-space :size="8">
            <n-button size="small" @click="reloadFromServer">重新加载（丢弃本地修改）</n-button>
            <n-button size="small" type="warning" @click="forceOverwrite">覆盖远端保存</n-button>
          </n-space>
        </template>
      </n-alert>
      <n-alert v-else-if="saveError" type="warning" :bordered="false" class="conflict-bar">
        保存失败：{{ saveError }}
        <n-button size="tiny" text style="margin-left: 8px" @click="save(true)">重试</n-button>
      </n-alert>

      <div class="editor-body">
        <aside class="side-panel card-surface">
          <div class="panel-title">添加节点</div>
          <div class="palette">
            <button v-for="t in NODE_TYPES" :key="t.value" class="palette-btn" @click="addNode(t.value)">
              <span class="pal-dot" :style="{ background: t.color }" v-html="iconHtml(t.value)"></span>{{ t.label }}
            </button>
          </div>
          <div class="panel-tip muted">点击类型添加到画布中央；拖动节点调整位置；拖动节点边缘圆点可连线。</div>
          <div class="panel-title" style="margin-top: 14px">快捷键</div>
          <ul class="tips muted">
            <li>滚轮缩放 · 空白处拖动平移</li>
            <li>双击节点：重命名设备</li>
            <li>Shift + 拖动：框选多个节点</li>
            <li>Ctrl+C / Ctrl+V 复制粘贴</li>
            <li>Delete 删除选中 · Ctrl+Z / Ctrl+Y 撤销重做</li>
          </ul>
        </aside>

        <div class="canvas-wrap card-surface">
          <svg
            ref="svgEl"
            class="canvas"
            :class="{ panning: isPanning }"
            @wheel.prevent="onWheel"
            @pointerdown="onCanvasPointerDown"
            @contextmenu.prevent
          >
            <defs>
              <pattern id="topo-dots" width="24" height="24" patternUnits="userSpaceOnUse">
                <circle cx="1" cy="1" r="1" fill="rgba(127,127,127,.28)" />
              </pattern>
            </defs>
            <rect x="0" y="0" width="100%" height="100%" fill="url(#topo-dots)" />
            <g :transform="`translate(${pan.x}, ${pan.y}) scale(${zoom})`">
              <g v-for="eg in renderedEdges" :key="eg.id">
                <line :x1="eg.x1" :y1="eg.y1" :x2="eg.x2" :y2="eg.y2" class="edge-hit" @pointerdown.stop="selectEdge(eg.id)" />
                <line
                  :x1="eg.x1" :y1="eg.y1" :x2="eg.x2" :y2="eg.y2"
                  :stroke="selectedEdgeId === eg.id ? 'var(--od-primary)' : (eg.color || '#8492a6')"
                  :stroke-width="selectedEdgeId === eg.id ? Math.max(eg.width + 1.2, 2.4) : eg.width"
                  :stroke-dasharray="eg.dashed ? '7 5' : undefined"
                  stroke-linecap="round"
                  class="edge-line"
                  @pointerdown.stop="selectEdge(eg.id)"
                />
                <g v-if="eg.label" :transform="`translate(${eg.mx}, ${eg.my})`" class="edge-label" pointer-events="none">
                  <rect :x="-(eg.label.length * 6.4 + 12) / 2" y="-10" :width="eg.label.length * 6.4 + 12" height="20" rx="6" />
                  <text text-anchor="middle" dominant-baseline="central">{{ eg.label }}</text>
                </g>
              </g>

              <line v-if="tempEdge" :x1="tempEdge.x1" :y1="tempEdge.y1" :x2="tempEdge.x2" :y2="tempEdge.y2" class="temp-edge" />

              <g
                v-for="node in doc.nodes"
                :key="node.id"
                :data-node-id="node.id"
                class="node"
                :class="{ selected: isSelected(node.id) }"
                :transform="`translate(${node.x}, ${node.y})`"
                @pointerdown="onNodePointerDown($event, node)"
                @dblclick.stop="startRename(node)"
              >
                <rect x="-70" y="-30" width="140" height="60" rx="10" class="node-box" :class="{ selected: isSelected(node.id) }" />
                <circle cx="-48" cy="0" r="16" :fill="nodeTypeMeta(node.type).color" />
                <g
                  class="node-ico"
                  :style="{ color: '#fff' }"
                  transform="translate(-48 0) scale(0.06) translate(-256 -256)"
                  v-html="iconHtml(node.type)"
                ></g>
                <text v-if="renamingNodeId !== node.id" x="-26" y="-4" class="node-name">{{ truncate(node.name || '未命名', 9) }}</text>
                <text x="-26" y="13" class="node-sub">{{ truncate(nodeSub(node), 15) }}</text>
                <circle v-if="statusOverlay" cx="60" cy="-20" r="6" :fill="nodeStatusColor(node)" stroke="#fff" stroke-width="1.5" />
                <g class="handles" @dblclick.stop>
                  <circle cx="0" cy="-30" r="5" class="handle" @pointerdown.stop="startEdgeDraw($event, node)" />
                  <circle cx="70" cy="0" r="5" class="handle" @pointerdown.stop="startEdgeDraw($event, node)" />
                  <circle cx="0" cy="30" r="5" class="handle" @pointerdown.stop="startEdgeDraw($event, node)" />
                  <circle cx="-70" cy="0" r="5" class="handle" @pointerdown.stop="startEdgeDraw($event, node)" />
                </g>
              </g>

              <rect v-if="marquee" :x="marquee.x" :y="marquee.y" :width="marquee.w" :height="marquee.h" class="marquee" />
            </g>
          </svg>
          <input
            v-if="renamingNode"
            ref="renameInputEl"
            v-model="renameValue"
            class="node-rename-input"
            :style="renameInputStyle"
            type="text"
            maxlength="128"
            placeholder="设备名称"
            aria-label="设备名称"
            autocomplete="off"
            spellcheck="false"
            @keydown="onRenameKeydown"
            @blur="finishRename(true)"
            @pointerdown.stop
            @dblclick.stop
          />
          <div class="zoom-indicator muted">{{ Math.round(zoom * 100) }}%</div>
          <div v-if="usedTypes.length" class="legend">
            <span v-for="t in usedTypes" :key="t.value" class="legend-item">
              <i :style="{ background: t.color }"></i>{{ t.label }}
            </span>
          </div>
        </div>

        <aside class="side-panel card-surface props">
          <template v-if="selectedNode">
            <div class="panel-title">节点属性</div>
            <div class="prop-field"><label>名称</label><n-input size="small" v-model:value="selectedNode.name" maxlength="128" @blur="commitHistory" /></div>
            <div class="prop-field">
              <label>类型</label>
              <n-select size="small" :value="selectedNode.type" :options="nodeTypeOptions" @update:value="(v) => setNodeField('type', v)" />
            </div>
            <div class="prop-grid">
              <div class="prop-field">
                <label>厂商</label>
                <n-select size="small" :value="selectedNode.vendor" :options="vendorOptions" @update:value="(v) => setNodeField('vendor', v)" />
              </div>
              <div class="prop-field"><label>型号</label><n-input size="small" v-model:value="selectedNode.model" maxlength="64" @blur="commitHistory" /></div>
            </div>
            <div class="prop-field"><label>管理 IP</label><n-input size="small" v-model:value="selectedNode.mgmt_ip" placeholder="如 10.0.0.1" @blur="commitHistory" /></div>
            <div class="prop-field">
              <label>关联平台链接（跳转 / 状态叠加）</label>
              <n-select size="small" :value="selectedNode.link_id || 0" :options="linkOptions" filterable @update:value="(v) => setNodeField('link_id', v ? v : null)" />
            </div>
            <div class="prop-field">
              <label>标签（逗号分隔）</label>
              <n-input size="small" :value="(selectedNode.tags || []).join(', ')" @update:value="setNodeTags" @blur="commitHistory" />
            </div>
            <div class="prop-field"><label>备注</label><n-input v-model:value="selectedNode.notes" size="small" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" @blur="commitHistory" /></div>
            <div class="prop-actions">
              <n-button size="small" type="primary" @click="openTemplateChooser">生成配置…</n-button>
              <n-button size="small" :disabled="!linkedPortal(selectedNode)" @click="openLinkedPortal(selectedNode)">打开关联链接</n-button>
              <n-button size="small" :disabled="!selectedNode.mgmt_ip" @click="copyMgmtIp(selectedNode)">复制 IP</n-button>
              <n-button size="small" type="error" quaternary @click="deleteSelected">删除节点</n-button>
            </div>
            <div v-if="!selectedNode.vendor" class="panel-tip muted">提示：选择厂商后，“生成配置”会按厂商筛选模板并预填管理 IP / 接口。</div>
          </template>

          <template v-else-if="selectedEdge">
            <div class="panel-title">连线属性</div>
            <div class="prop-grid">
              <div class="prop-field"><label>本端接口</label><n-input size="small" v-model:value="selectedEdge.source_port" placeholder="如 GE0/0/1" @blur="commitHistory" /></div>
              <div class="prop-field"><label>对端接口</label><n-input size="small" v-model:value="selectedEdge.target_port" placeholder="如 GE0/0/24" @blur="commitHistory" /></div>
            </div>
            <div class="prop-grid">
              <div class="prop-field"><label>带宽</label><n-input size="small" v-model:value="selectedEdge.bandwidth" placeholder="如 1G / 10G" @blur="commitHistory" /></div>
              <div class="prop-field"><label>聚合组</label><n-input size="small" v-model:value="selectedEdge.agg_group" placeholder="可选" @blur="commitHistory" /></div>
            </div>
            <div class="prop-field"><label>连线标签（显示在连线上）</label><n-input size="small" v-model:value="selectedEdge.label" maxlength="64" @blur="commitHistory" /></div>
            <div class="prop-field"><label>描述</label><n-input size="small" v-model:value="selectedEdge.description" maxlength="256" @blur="commitHistory" /></div>
            <div class="prop-grid">
              <div class="prop-field">
                <label>颜色</label>
                <n-select size="small" :value="selectedEdge.color" :options="edgeColorOptions" @update:value="(v) => setEdgeField('color', v)" />
              </div>
              <div class="prop-field">
                <label>粗细</label>
                <n-select size="small" :value="selectedEdge.width" :options="edgeWidthOptions" @update:value="(v) => setEdgeField('width', v)" />
              </div>
            </div>
            <div class="prop-field">
              <n-checkbox :checked="selectedEdge.dashed" @update:checked="(v) => setEdgeField('dashed', v)">虚线</n-checkbox>
            </div>
            <div class="prop-actions">
              <n-button size="small" type="error" quaternary @click="deleteSelected">删除连线</n-button>
            </div>
            <div class="panel-tip muted">连接：{{ nodeName(selectedEdge.source) }} → {{ nodeName(selectedEdge.target) }}</div>
          </template>

          <template v-else>
            <div class="panel-title">拓扑信息</div>
            <div class="prop-field"><label>描述</label><n-input v-model:value="doc.description" size="small" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" @blur="commitHistory" /></div>
            <div class="stat-row"><span>节点</span><b>{{ doc.nodes.length }}</b></div>
            <div class="stat-row"><span>连线</span><b>{{ doc.edges.length }}</b></div>
            <div class="stat-row"><span>已选节点</span><b>{{ selectedIds.length }}</b></div>
            <div class="panel-tip muted">点击节点或连线查看 / 编辑属性；双击节点可直接重命名；Shift + 拖动框选多个节点；空白处拖动平移画布，滚轮缩放。</div>
            <div v-if="statusOverlay" class="panel-tip muted">状态叠加已开启：节点右上角圆点显示关联链接的巡检状态（巡检模块在 M4 接入前均为“未巡检”）。</div>
          </template>
        </aside>
      </div>
    </template>

    <n-modal v-model:show="showTplModal" preset="card" :title="`为「${chooserNode?.name || ''}」生成配置`" :style="{ width: '680px', maxWidth: '95vw' }">
      <div class="tool-form">
        <div v-if="chooserNode" class="muted" style="font-size: 13px">
          厂商：{{ chooserNode.vendor && chooserNode.vendor !== 'other' ? vendorLabel(chooserNode.vendor) : '未指定' }}
          <span v-if="chooserNode.mgmt_ip"> · 管理 IP：{{ chooserNode.mgmt_ip }}</span>
          · 已从连线收集接口：{{ chooserPorts || '无' }}
        </div>
        <n-radio-group v-if="chooserNode && (!chooserNode.vendor || chooserNode.vendor === 'other')" v-model:value="chooserVendor" size="small">
          <n-radio-button value="">全部厂商</n-radio-button>
          <n-radio-button v-for="v in VENDORS" :key="v.value" :value="v.value">{{ v.label }}</n-radio-button>
        </n-radio-group>
        <div v-if="chooserTemplates.length" class="tpl-pick-list">
          <button v-for="t in chooserTemplates" :key="t.id" class="tpl-pick" @click="applyTemplate(t)">
            <span class="tp-name">{{ t.name }}</span>
            <span class="tp-meta muted">{{ vendorLabel(t.vendor) }} · {{ categoryLabel(t.category) }}</span>
          </button>
        </div>
        <n-empty v-else description="没有匹配的模板" size="small" style="padding: 24px 0" />
      </div>
      <template #footer>
        <div class="footer"><n-button @click="showTplModal = false">取消</n-button></div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router';
import type { CommandTemplate, LinkItem, TopologyEdgeItem, TopologyItem, TopologyNodeItem } from '../api';
import { commandApi, linksApi, topologyApi } from '../api';
import {
  EDGE_COLOR_OPTIONS,
  EDGE_WIDTH_OPTIONS,
  NODE_TYPES,
  NODE_VENDOR_OPTIONS,
  STATUS_OVERLAY_COLORS,
  nodeTypeMeta,
} from '../utils/topoMeta';
import { TOPO_ICON_SVG } from '../utils/topoIcons';
import { VENDORS, categoryLabel, vendorLabel } from '../utils/commandMeta';
import { dialog, message } from '../ui';
import { copyText, errorMessage, resolveHref } from '../utils/format';
import { useAppStore } from '../stores/app';

const route = useRoute();
const router = useRouter();
const app = useAppStore();

const topo = ref<TopologyItem | null>(null);
const loading = ref(true);
const doc = reactive<{ name: string; description: string; nodes: TopologyNodeItem[]; edges: TopologyEdgeItem[] }>({
  name: '',
  description: '',
  nodes: [],
  edges: [],
});
const templates = ref<CommandTemplate[]>([]);
const portalLinks = ref<LinkItem[]>([]);
const statusOverlay = ref(false);
let suppress = false;

// ---------------- viewport ----------------
const svgEl = ref<SVGSVGElement | null>(null);
const pan = reactive({ x: 60, y: 60 });
const zoom = ref(1);
const isPanning = ref(false);

// ---------------- selection ----------------
const selectedIds = ref<string[]>([]);
const selectedEdgeId = ref<string | null>(null);
const selectedNode = computed(() => (selectedIds.value.length === 1 ? nodeById(selectedIds.value[0]) || null : null));
const selectedEdge = computed(() => (selectedEdgeId.value ? doc.edges.find((e) => e.id === selectedEdgeId.value) || null : null));

function isSelected(id: string) {
  return selectedIds.value.includes(id);
}
function nodeById(id: string) {
  return doc.nodes.find((n) => n.id === id) || null;
}
function nodeName(id: string) {
  return nodeById(id)?.name || id;
}
function selectEdge(id: string) {
  selectedEdgeId.value = id;
  selectedIds.value = [];
}
function clearSelection() {
  selectedIds.value = [];
  selectedEdgeId.value = null;
}

// ---------------- inline rename ----------------
const renamingNodeId = ref<string | null>(null);
const renameValue = ref('');
const renameInputEl = ref<HTMLInputElement | null>(null);
const renamingNode = computed(() => (renamingNodeId.value ? nodeById(renamingNodeId.value) : null));
const renameInputStyle = computed(() => {
  const node = renamingNode.value;
  if (!node) return {};
  return {
    left: `${pan.x + (node.x + 20) * zoom.value}px`,
    top: `${pan.y + (node.y - 7) * zoom.value}px`,
    transform: `translate(-50%, -50%) scale(${zoom.value})`,
  };
});

function startRename(node: TopologyNodeItem) {
  if (renamingNodeId.value === node.id) return;
  if (renamingNodeId.value) finishRename(true);
  selectedIds.value = [node.id];
  selectedEdgeId.value = null;
  renamingNodeId.value = node.id;
  renameValue.value = node.name || '';
  nextTick(() => {
    renameInputEl.value?.focus();
    renameInputEl.value?.select();
  });
}

function onRenameKeydown(e: KeyboardEvent) {
  // 输入法组字过程中按回车 / Esc 交给 IME 处理，不提交重命名
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === 'Enter') {
    e.preventDefault();
    e.stopPropagation();
    finishRename(true);
  } else if (e.key === 'Escape') {
    e.preventDefault();
    e.stopPropagation();
    finishRename(false);
  }
}

function finishRename(save: boolean) {
  const id = renamingNodeId.value;
  if (!id) return;
  const node = nodeById(id);
  const next = renameValue.value.trim();
  renamingNodeId.value = null;
  renameValue.value = '';
  if (!save || !node || !next || next === node.name) return;
  node.name = next;
  commitHistory();
}

// ---------------- undo / redo ----------------
const history = ref<string[]>([]);
const histIndex = ref(-1);

function snapshot() {
  return JSON.stringify({ nodes: doc.nodes, edges: doc.edges });
}
function commitHistory() {
  const snap = snapshot();
  if (history.value[histIndex.value] === snap) return;
  history.value = history.value.slice(0, histIndex.value + 1);
  history.value.push(snap);
  if (history.value.length > 40) history.value.shift();
  histIndex.value = history.value.length - 1;
}
function applySnapshot(snap: string) {
  const data = JSON.parse(snap);
  doc.nodes.splice(0, doc.nodes.length, ...data.nodes);
  doc.edges.splice(0, doc.edges.length, ...data.edges);
  selectedIds.value = selectedIds.value.filter((id) => doc.nodes.some((n) => n.id === id));
  if (selectedEdgeId.value && !doc.edges.some((e) => e.id === selectedEdgeId.value)) selectedEdgeId.value = null;
  if (renamingNodeId.value && !doc.nodes.some((n) => n.id === renamingNodeId.value)) {
    renamingNodeId.value = null;
    renameValue.value = '';
  }
}
function undo() {
  if (histIndex.value > 0) {
    histIndex.value -= 1;
    applySnapshot(history.value[histIndex.value]);
  }
}
function redo() {
  if (histIndex.value < history.value.length - 1) {
    histIndex.value += 1;
    applySnapshot(history.value[histIndex.value]);
  }
}

// ---------------- saving ----------------
const saving = ref(false);
const dirty = ref(false);
const conflict = ref(false);
const saveError = ref('');
const lastSavedAt = ref<Date | null>(null);
let saveTimer: number | undefined;
let pendingSave = false;

const saveState = computed(() => (conflict.value ? 'err' : saving.value ? 'saving' : dirty.value ? 'dirty' : 'saved'));
const saveText = computed(() => {
  if (conflict.value) return '版本冲突';
  if (saving.value) return '保存中…';
  if (dirty.value) return '有未保存修改';
  if (lastSavedAt.value) {
    const d = lastSavedAt.value;
    const p = (n: number) => String(n).padStart(2, '0');
    return `已保存 v${topo.value?.version ?? ''} · ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }
  return '已保存';
});

function scheduleSave() {
  if (saveTimer) window.clearTimeout(saveTimer);
  saveTimer = window.setTimeout(() => save(false), 1200);
}

function currentSnapshot() {
  return JSON.stringify({ nodes: doc.nodes, edges: doc.edges, name: doc.name, description: doc.description });
}

async function save(manual = false) {
  if (!topo.value) return;
  if (saving.value) {
    pendingSave = true;
    return;
  }
  if (!dirty.value && !manual) return;
  if (conflict.value && !manual) return;
  const before = currentSnapshot();
  saving.value = true;
  saveError.value = '';
  try {
    const res = await topologyApi.update(topo.value.id, {
      name: doc.name.trim() || '未命名拓扑',
      description: doc.description || '',
      data: { version: 1, nodes: JSON.parse(JSON.stringify(doc.nodes)), edges: JSON.parse(JSON.stringify(doc.edges)) },
      version: topo.value.version,
    });
    topo.value.version = res.version;
    topo.value.updated_at = res.updated_at;
    topo.value.updated_by = res.updated_by;
    lastSavedAt.value = new Date();
    conflict.value = false;
    dirty.value = currentSnapshot() !== before;
    if (manual) message.success('已保存');
    if (dirty.value) scheduleSave();
  } catch (err: any) {
    if (err?.code === 'VERSION_CONFLICT') {
      conflict.value = true;
    } else {
      saveError.value = errorMessage(err);
      if (manual) message.error(saveError.value);
    }
  } finally {
    saving.value = false;
    if (pendingSave) {
      pendingSave = false;
      if (!conflict.value) scheduleSave();
    }
  }
}

async function reloadFromServer() {
  try {
    await load(false);
    message.success('已重新加载最新版本');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function forceOverwrite() {
  if (!topo.value) return;
  try {
    const latest = await topologyApi.get(topo.value.id);
    const res = await topologyApi.update(topo.value.id, {
      name: doc.name.trim() || '未命名拓扑',
      description: doc.description || '',
      data: { version: 1, nodes: JSON.parse(JSON.stringify(doc.nodes)), edges: JSON.parse(JSON.stringify(doc.edges)) },
      version: latest.version,
    });
    topo.value.version = res.version;
    topo.value.updated_at = res.updated_at;
    lastSavedAt.value = new Date();
    conflict.value = false;
    dirty.value = false;
    message.success('已覆盖保存');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

// ---------------- geometry & rendering ----------------
function truncate(text: string, max: number) {
  return text.length > max ? text.slice(0, Math.max(1, max - 1)) + '…' : text;
}
const usedTypes = computed(() => {
  const seen = new Set<string>();
  const out = [] as ReturnType<typeof nodeTypeMeta>[];
  for (const n of doc.nodes) {
    const meta = nodeTypeMeta(n.type);
    if (!seen.has(meta.value)) {
      seen.add(meta.value);
      out.push(meta);
    }
  }
  return out;
});

function iconHtml(type: string) {
  return TOPO_ICON_SVG[type] || TOPO_ICON_SVG.custom || '';
}
function nodeSub(node: TopologyNodeItem) {
  if (node.mgmt_ip) return node.mgmt_ip;
  if (node.model) return node.model;
  if (node.vendor && node.vendor !== 'other') return vendorLabel(node.vendor);
  return nodeTypeMeta(node.type).label;
}
function linkedPortal(node: TopologyNodeItem) {
  return portalLinks.value.find((l) => l.id === node.link_id) || null;
}
function nodeStatusColor(node: TopologyNodeItem) {
  const link = linkedPortal(node);
  const status = link?.status || 'unknown';
  return STATUS_OVERLAY_COLORS[status] || STATUS_OVERLAY_COLORS.unknown;
}

interface RenderedEdge {
  id: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  mx: number;
  my: number;
  label: string;
  color: string;
  width: number;
  dashed: boolean;
}

function trimToRect(px: number, py: number, dx: number, dy: number, hw: number, hh: number) {
  const tx = dx !== 0 ? hw / Math.abs(dx) : Infinity;
  const ty = dy !== 0 ? hh / Math.abs(dy) : Infinity;
  const t = Math.min(tx, ty);
  return { x: px + dx * t, y: py + dy * t };
}

const renderedEdges = computed<RenderedEdge[]>(() => {
  const out: RenderedEdge[] = [];
  const pairKey = (e: TopologyEdgeItem) => [e.source, e.target].sort().join('|');
  const groups = new Map<string, string[]>();
  for (const e of doc.edges) {
    const k = pairKey(e);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k)!.push(e.id);
  }
  for (const e of doc.edges) {
    const s = nodeById(e.source);
    const t = nodeById(e.target);
    if (!s || !t) continue;
    const ids = groups.get(pairKey(e)) || [e.id];
    const idx = Math.max(0, ids.indexOf(e.id));
    const offset = (idx - (ids.length - 1) / 2) * 18;
    const dx = t.x - s.x;
    const dy = t.y - s.y;
    const len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len;
    const ny = dx / len;
    const scx = s.x + nx * offset;
    const scy = s.y + ny * offset;
    const tcx = t.x + nx * offset;
    const tcy = t.y + ny * offset;
    const vx = tcx - scx;
    const vy = tcy - scy;
    const a = trimToRect(scx, scy, vx, vy, 70, 30);
    const b = trimToRect(tcx, tcy, -vx, -vy, 70, 30);
    out.push({
      id: e.id,
      x1: a.x,
      y1: a.y,
      x2: b.x,
      y2: b.y,
      mx: (a.x + b.x) / 2,
      my: (a.y + b.y) / 2,
      label: e.label || '',
      color: e.color || '',
      width: e.width || 1.6,
      dashed: !!e.dashed,
    });
  }
  return out;
});

// ---------------- coordinate helpers ----------------
function screenToWorld(clientX: number, clientY: number) {
  const rect = svgEl.value?.getBoundingClientRect();
  const left = rect?.left || 0;
  const top = rect?.top || 0;
  return { x: (clientX - left - pan.x) / zoom.value, y: (clientY - top - pan.y) / zoom.value };
}

function onWheel(e: WheelEvent) {
  const rect = svgEl.value?.getBoundingClientRect();
  if (!rect) return;
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
  const next = Math.min(2.5, Math.max(0.3, zoom.value * factor));
  const wx = (mx - pan.x) / zoom.value;
  const wy = (my - pan.y) / zoom.value;
  zoom.value = next;
  pan.x = mx - wx * next;
  pan.y = my - wy * next;
}

function fitView() {
  const rect = svgEl.value?.getBoundingClientRect();
  const w = rect?.width || 900;
  const h = rect?.height || 600;
  if (!doc.nodes.length) {
    zoom.value = 1;
    pan.x = 60;
    pan.y = 60;
    return;
  }
  const xs = doc.nodes.map((n) => n.x);
  const ys = doc.nodes.map((n) => n.y);
  const minX = Math.min(...xs) - 90;
  const maxX = Math.max(...xs) + 90;
  const minY = Math.min(...ys) - 60;
  const maxY = Math.max(...ys) + 60;
  const bw = Math.max(maxX - minX, 1);
  const bh = Math.max(maxY - minY, 1);
  const z = Math.min(1.25, Math.max(0.3, Math.min((w - 40) / bw, (h - 40) / bh)));
  zoom.value = z;
  pan.x = (w - bw * z) / 2 - minX * z;
  pan.y = (h - bh * z) / 2 - minY * z;
}

// ---------------- interactions ----------------
const tempEdge = ref<{ x1: number; y1: number; x2: number; y2: number } | null>(null);
const marquee = ref<{ x: number; y: number; w: number; h: number } | null>(null);

function onCanvasPointerDown(e: PointerEvent) {
  if (e.button !== 0) return;
  if (e.shiftKey) {
    // marquee selection
    const start = screenToWorld(e.clientX, e.clientY);
    marquee.value = { x: start.x, y: start.y, w: 0, h: 0 };
    const onMove = (ev: PointerEvent) => {
      const cur = screenToWorld(ev.clientX, ev.clientY);
      marquee.value = {
        x: Math.min(start.x, cur.x),
        y: Math.min(start.y, cur.y),
        w: Math.abs(cur.x - start.x),
        h: Math.abs(cur.y - start.y),
      };
    };
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      const r = marquee.value;
      marquee.value = null;
      if (r) {
        const hits = doc.nodes.filter((n) => n.x >= r.x && n.x <= r.x + r.w && n.y >= r.y && n.y <= r.y + r.h).map((n) => n.id);
        if (hits.length) {
          selectedIds.value = hits;
          selectedEdgeId.value = null;
        }
      }
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    return;
  }
  // pan (also clears selection)
  clearSelection();
  const sx = e.clientX;
  const sy = e.clientY;
  const px = pan.x;
  const py = pan.y;
  let moved = false;
  const onMove = (ev: PointerEvent) => {
    if (Math.abs(ev.clientX - sx) + Math.abs(ev.clientY - sy) > 3) moved = true;
    if (moved) {
      isPanning.value = true;
      pan.x = px + (ev.clientX - sx);
      pan.y = py + (ev.clientY - sy);
    }
  };
  const onUp = () => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    isPanning.value = false;
  };
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
}

function onNodePointerDown(e: PointerEvent, node: TopologyNodeItem) {
  if (e.button !== 0) return;
  e.stopPropagation();
  selectedEdgeId.value = null;
  if (e.shiftKey) {
    if (selectedIds.value.includes(node.id)) {
      selectedIds.value = selectedIds.value.filter((id) => id !== node.id);
      return;
    }
    selectedIds.value = [...selectedIds.value, node.id];
  } else if (!selectedIds.value.includes(node.id)) {
    selectedIds.value = [node.id];
  }
  const start = screenToWorld(e.clientX, e.clientY);
  const moving = selectedIds.value.slice();
  const starts = new Map(moving.map((id) => {
    const n = nodeById(id);
    return [id, { x: n?.x ?? 0, y: n?.y ?? 0 }] as const;
  }));
  let moved = false;
  const onMove = (ev: PointerEvent) => {
    const cur = screenToWorld(ev.clientX, ev.clientY);
    const dx = cur.x - start.x;
    const dy = cur.y - start.y;
    if (Math.abs(dx) + Math.abs(dy) > 1) moved = true;
    for (const id of moving) {
      const n = nodeById(id);
      const s0 = starts.get(id);
      if (n && s0) {
        n.x = Math.round(s0.x + dx);
        n.y = Math.round(s0.y + dy);
      }
    }
  };
  const onUp = () => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    if (moved) commitHistory();
  };
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
}

function startEdgeDraw(e: PointerEvent, node: TopologyNodeItem) {
  if (e.button !== 0) return;
  e.stopPropagation();
  const w0 = screenToWorld(e.clientX, e.clientY);
  tempEdge.value = { x1: node.x, y1: node.y, x2: w0.x, y2: w0.y };
  const onMove = (ev: PointerEvent) => {
    const w = screenToWorld(ev.clientX, ev.clientY);
    tempEdge.value = { x1: node.x, y1: node.y, x2: w.x, y2: w.y };
  };
  const onUp = (ev: PointerEvent) => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    tempEdge.value = null;
    const el = document.elementFromPoint(ev.clientX, ev.clientY) as Element | null;
    const targetId = el?.closest('[data-node-id]')?.getAttribute('data-node-id');
    if (targetId && targetId !== node.id) addEdge(node.id, targetId);
  };
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
}

function uid(prefix: string) {
  return `${prefix}_${Math.random().toString(36).slice(2, 9)}`;
}

function addEdge(source: string, target: string) {
  const edge: TopologyEdgeItem = {
    id: uid('e'),
    source,
    target,
    source_port: '',
    target_port: '',
    bandwidth: '',
    description: '',
    label: '',
    agg_group: '',
    color: '',
    dashed: false,
    width: 1.6,
  };
  doc.edges.push(edge);
  selectedEdgeId.value = edge.id;
  selectedIds.value = [];
  commitHistory();
}

function addNode(type: string) {
  const rect = svgEl.value?.getBoundingClientRect();
  const w = rect?.width || 900;
  const h = rect?.height || 600;
  const cx = Math.round((w / 2 - pan.x) / zoom.value) + ((doc.nodes.length % 5) - 2) * 24;
  const cy = Math.round((h / 2 - pan.y) / zoom.value) + ((doc.nodes.length % 3) - 1) * 16;
  const meta = nodeTypeMeta(type);
  const node: TopologyNodeItem = {
    id: uid('n'),
    type,
    name: `${meta.label}${doc.nodes.length + 1}`,
    vendor: '',
    model: '',
    mgmt_ip: '',
    link_id: null,
    tags: [],
    notes: '',
    x: cx,
    y: cy,
  };
  doc.nodes.push(node);
  selectedIds.value = [node.id];
  selectedEdgeId.value = null;
  commitHistory();
}

function setNodeField(field: string, value: any) {
  if (!selectedNode.value) return;
  (selectedNode.value as any)[field] = value;
  commitHistory();
}
function setEdgeField(field: string, value: any) {
  if (!selectedEdge.value) return;
  (selectedEdge.value as any)[field] = value;
  commitHistory();
}
function setNodeTags(v: string) {
  if (!selectedNode.value) return;
  selectedNode.value.tags = v
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 10);
}

function deleteSelected() {
  if (selectedEdgeId.value) {
    doc.edges = doc.edges.filter((e) => e.id !== selectedEdgeId.value);
    selectedEdgeId.value = null;
    commitHistory();
    return;
  }
  if (!selectedIds.value.length) return;
  const ids = new Set(selectedIds.value);
  doc.nodes = doc.nodes.filter((n) => !ids.has(n.id));
  doc.edges = doc.edges.filter((e) => !ids.has(e.source) && !ids.has(e.target));
  selectedIds.value = [];
  commitHistory();
}

// ---------------- clipboard ----------------
let clipboard: { nodes: TopologyNodeItem[]; edges: TopologyEdgeItem[] } | null = null;

function copySelection() {
  if (!selectedIds.value.length) return;
  const ids = new Set(selectedIds.value);
  const nodes = doc.nodes.filter((n) => ids.has(n.id)).map((n) => JSON.parse(JSON.stringify(n)));
  const edges = doc.edges.filter((e) => ids.has(e.source) && ids.has(e.target)).map((e) => JSON.parse(JSON.stringify(e)));
  clipboard = { nodes, edges };
}

function pasteClipboard() {
  if (!clipboard || !clipboard.nodes.length) return;
  const map = new Map<string, string>();
  const newNodes = clipboard.nodes.map((n) => {
    const id = uid('n');
    map.set(n.id, id);
    return { ...n, id, x: n.x + 30, y: n.y + 30 };
  });
  const newEdges = clipboard.edges
    .filter((e) => map.has(e.source) && map.has(e.target))
    .map((e) => ({ ...e, id: uid('e'), source: map.get(e.source)!, target: map.get(e.target)! }));
  doc.nodes.push(...newNodes);
  doc.edges.push(...newEdges);
  selectedIds.value = newNodes.map((n) => n.id);
  selectedEdgeId.value = null;
  clipboard = { nodes: newNodes.map((n) => ({ ...n })), edges: newEdges.map((e) => ({ ...e })) };
  commitHistory();
}

// ---------------- keyboard ----------------
function onKey(e: KeyboardEvent) {
  const target = e.target as HTMLElement | null;
  const tag = target?.tagName || '';
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable) return;
  const ctrl = e.ctrlKey || e.metaKey;
  const key = e.key.toLowerCase();
  if (ctrl && key === 'z' && !e.shiftKey) {
    e.preventDefault();
    undo();
  } else if (ctrl && (key === 'y' || (key === 'z' && e.shiftKey))) {
    e.preventDefault();
    redo();
  } else if (e.key === 'Delete' || e.key === 'Backspace') {
    e.preventDefault();
    deleteSelected();
  } else if (ctrl && key === 'c') {
    copySelection();
  } else if (ctrl && key === 'v') {
    pasteClipboard();
  } else if (e.key === 'Escape') {
    clearSelection();
    showTplModal.value = false;
  }
}

// ---------------- linked portal / templates ----------------
const nodeTypeOptions = NODE_TYPES.map((t) => ({ label: t.label, value: t.value }));
const vendorOptions = NODE_VENDOR_OPTIONS;
const edgeColorOptions = EDGE_COLOR_OPTIONS;
const edgeWidthOptions = EDGE_WIDTH_OPTIONS;
const linkOptions = computed(() => [
  { label: '无（不关联）', value: 0 },
  ...portalLinks.value.map((l) => ({ label: l.name, value: l.id })),
]);

async function openLinkedPortal(node: TopologyNodeItem) {
  const link = linkedPortal(node);
  if (!link) return;
  window.open(resolveHref(link, app.netMode), '_blank', 'noopener');
  linksApi.click(link.id).catch(() => undefined);
}

async function copyMgmtIp(node: TopologyNodeItem) {
  const ok = await copyText(node.mgmt_ip);
  if (ok) message.success('已复制管理 IP');
}

const showTplModal = ref(false);
const chooserNode = ref<TopologyNodeItem | null>(null);
const chooserVendor = ref('');

const chooserPorts = computed(() => {
  const node = chooserNode.value;
  if (!node) return '';
  const ports: string[] = [];
  for (const e of doc.edges) {
    if (e.source === node.id && e.source_port) ports.push(e.source_port);
    if (e.target === node.id && e.target_port) ports.push(e.target_port);
  }
  return [...new Set(ports)].join(',');
});

const chooserTemplates = computed(() => {
  const node = chooserNode.value;
  if (!node) return [];
  const vendor = node.vendor && node.vendor !== 'other' ? node.vendor : chooserVendor.value;
  return templates.value.filter((t) => !vendor || t.vendor === vendor);
});

function openTemplateChooser() {
  if (!selectedNode.value) return;
  chooserNode.value = selectedNode.value;
  chooserVendor.value = '';
  showTplModal.value = true;
}

function applyTemplate(tpl: CommandTemplate) {
  const node = chooserNode.value;
  if (!node) return;
  const ports = chooserPorts.value;
  const prefill: Record<string, any> = {};
  for (const p of tpl.params || []) {
    if (p.key === 'ports' && ports) prefill[p.key] = ports;
    else if (p.key === 'ip' && node.mgmt_ip) prefill[p.key] = node.mgmt_ip;
    else if (p.key === 'description' && node.name) prefill[p.key] = node.name;
  }
  showTplModal.value = false;
  const query = Object.keys(prefill).length ? { prefill: JSON.stringify(prefill) } : {};
  router.push({ name: 'command-generate', params: { id: tpl.id }, query });
}

// ---------------- export ----------------
const exportMenu = [
  { label: '导出 JSON', key: 'json' },
  { label: '导出 SVG 图片', key: 'svg' },
];

function onExport(key: string) {
  if (!topo.value) return;
  if (key === 'json') {
    window.location.href = topologyApi.exportUrl(topo.value.id);
  } else if (key === 'svg') {
    exportSvg();
  }
}

function goConfigBackup() {
  if (!topo.value) return;
  router.push({ name: 'config-backups', query: { import: '1', topology_id: String(topo.value.id) } });
}

function exportSvg() {
  const svg = svgEl.value;
  if (!svg) return;
  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.querySelectorAll('.handle, .edge-hit, .edge-label').forEach((el) => el.remove());
  clone.querySelectorAll('.edge-line').forEach((el) => {
    const stroke = el.getAttribute('stroke') || '#8492a6';
    (el as SVGElement).setAttribute('stroke', stroke.startsWith('var(') ? '#2f6fed' : stroke);
  });
  clone.querySelectorAll('.node-box').forEach((el) => {
    (el as SVGElement).setAttribute('fill', '#ffffff');
    (el as SVGElement).setAttribute('stroke', '#9aa7b8');
  });
  clone.querySelectorAll('.node-name').forEach((el) => (el as SVGElement).setAttribute('fill', '#1f2937'));
  clone.querySelectorAll('.node-sub').forEach((el) => (el as SVGElement).setAttribute('fill', '#6b7280'));
  clone.querySelectorAll('.edge-label rect').forEach((el) => (el as SVGElement).setAttribute('fill', '#ffffff'));
  clone.querySelectorAll('.edge-label text').forEach((el) => (el as SVGElement).setAttribute('fill', '#1f2937'));
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  const html = new XMLSerializer().serializeToString(clone);
  const blob = new Blob([html], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${(doc.name || 'topology').replace(/[\\/:*?"<>|]/g, '_')}.svg`;
  a.click();
  URL.revokeObjectURL(url);
}

// ---------------- watchers & lifecycle ----------------
watch(
  () => [doc.nodes, doc.edges, doc.name, doc.description],
  () => {
    if (suppress) return;
    dirty.value = true;
    if (!conflict.value) scheduleSave();
  },
  { deep: true },
);

async function load(showSpinner = true) {
  if (showSpinner) loading.value = true;
  try {
    const [t, tpls, links] = await Promise.all([
      topologyApi.get(Number(route.params.id)),
      commandApi.list(),
      linksApi.list({ kind: 'portal' }),
    ]);
    topo.value = t;
    templates.value = tpls;
    portalLinks.value = links;
    suppress = true;
    doc.name = t.name;
    doc.description = t.description || '';
    doc.nodes.splice(0, doc.nodes.length, ...(t.data?.nodes || []).map((n) => ({ ...n, tags: [...(n.tags || [])] })));
    doc.edges.splice(0, doc.edges.length, ...(t.data?.edges || []).map((e) => ({ ...e })));
    await nextTick();
    suppress = false;
    dirty.value = false;
    conflict.value = false;
    saveError.value = '';
    lastSavedAt.value = null;
    renamingNodeId.value = null;
    renameValue.value = '';
    clearSelection();
    history.value = [];
    histIndex.value = -1;
    commitHistory();
    await nextTick();
    fitView();
  } catch (err) {
    topo.value = null;
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKey);
  load(true);
});

onUnmounted(() => {
  window.removeEventListener('keydown', onKey);
  if (saveTimer) window.clearTimeout(saveTimer);
});

onBeforeRouteLeave(async () => {
  if (dirty.value && !conflict.value) {
    try {
      await save(false);
    } catch {
      /* ignore */
    }
  }
  return true;
});
</script>

<style scoped>
.editor-page {
  display: flex; flex-direction: column; gap: 8px;
  height: calc(100vh - 56px); max-width: 1900px; margin: 0 auto; padding: 10px 16px 14px;
}
.loading-wrap { display: flex; align-items: center; justify-content: center; height: 60vh; }
.pad { padding: 40px 20px; }
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 12px; flex-wrap: wrap; }
.tb-left, .tb-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.name-input { width: 220px; }
.save-status { font-size: 12px; padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
.save-status.saved { color: #18a058; background: rgba(24, 160, 88, .1); }
.save-status.saving, .save-status.dirty { color: #b7791f; background: rgba(240, 160, 32, .14); }
.save-status.err { color: #d03050; background: rgba(208, 48, 80, .12); }
.overlay-switch { display: flex; align-items: center; gap: 6px; font-size: 12px; }
.conflict-bar { padding: 8px 14px; }
.editor-body { flex: 1; min-height: 0; display: grid; grid-template-columns: 238px minmax(0, 1fr) 296px; gap: 10px; }
.side-panel { padding: 12px; overflow: auto; min-height: 0; }
.panel-title { font-size: 12.5px; font-weight: 700; margin-bottom: 8px; letter-spacing: .3px; }
.panel-tip { font-size: 12px; line-height: 1.6; margin-top: 8px; }
.palette { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.palette-btn {
  display: flex; align-items: center; gap: 6px; padding: 6px 6px; border-radius: 8px;
  border: 1px solid var(--od-border); background: var(--od-card); color: var(--od-text);
  font-size: 12px; cursor: pointer; text-align: left; white-space: nowrap; min-width: 0;
}
.palette-btn:hover { border-color: var(--od-primary); }
.pal-dot {
  width: 22px; height: 22px; border-radius: 50%; color: #fff;
  display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
}
.pal-dot :deep(svg) { width: 13px; height: 13px; display: block; }
.node-ico { pointer-events: none; }
.tips { margin: 0; padding-left: 16px; font-size: 12px; line-height: 1.8; }
.canvas-wrap { position: relative; overflow: hidden; min-height: 0; }
.canvas { display: block; width: 100%; height: 100%; touch-action: none; user-select: none; cursor: grab; }
.canvas.panning { cursor: grabbing; }
.zoom-indicator { position: absolute; right: 10px; bottom: 8px; font-size: 11px; pointer-events: none; }
.legend {
  position: absolute; left: 10px; bottom: 8px; max-width: 72%; display: flex; flex-wrap: wrap; gap: 3px 10px;
  padding: 4px 10px; border-radius: 8px; border: 1px solid var(--od-border); background: var(--od-card);
  font-size: 11px; opacity: .95; pointer-events: none;
}
.legend-item { display: inline-flex; align-items: center; gap: 4px; }
.legend-item i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.node { cursor: move; }
.node-box { fill: var(--od-card); stroke: var(--od-border); stroke-width: 1.2; }
.node:hover .node-box { stroke: var(--od-primary); stroke-width: 1.8; }
.node-box.selected { stroke: var(--od-primary); stroke-width: 2.4; }
.node-name { font-size: 12.5px; font-weight: 600; fill: var(--od-text); pointer-events: none; }
.node-sub { font-size: 10px; fill: var(--od-text-3, #8a94a6); pointer-events: none; }
.node-rename-input {
  position: absolute; z-index: 5; box-sizing: border-box;
  width: 96px; height: 26px; padding: 0 4px;
  font-family: inherit; font-size: 12.5px; font-weight: 600; text-align: left;
  color: var(--od-text); background: var(--od-card);
  border: 1.5px solid var(--od-primary); border-radius: 6px;
  box-shadow: 0 0 0 2px rgba(47, 111, 237, .14);
  outline: none; cursor: text; user-select: text; transform-origin: center center;
}
.node-rename-input::placeholder { color: var(--od-text-3, #8a94a6); font-weight: 400; }
.node-icon-text { font-size: 13px; fill: #fff; font-weight: 600; pointer-events: none; }
.handle { fill: var(--od-card); stroke: var(--od-primary); stroke-width: 1.5; opacity: 0; transition: opacity .12s; cursor: crosshair; }
.node:hover .handle, .node.selected .handle { opacity: 1; }
.edge-hit { stroke: transparent; stroke-width: 14; cursor: pointer; }
.edge-line { pointer-events: none; }
.edge-label rect { fill: var(--od-card); stroke: var(--od-border); stroke-width: 1; }
.edge-label text { font-size: 10.5px; fill: var(--od-text); }
.temp-edge { stroke: var(--od-primary); stroke-width: 1.6; stroke-dasharray: 6 4; pointer-events: none; }
.marquee { fill: rgba(47, 111, 237, .08); stroke: var(--od-primary); stroke-width: 1; stroke-dasharray: 4 3; pointer-events: none; }
.props .prop-field { margin-bottom: 9px; }
.props .prop-field label { display: block; font-size: 12px; opacity: .65; margin-bottom: 3px; }
.prop-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 8px; }
.prop-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.stat-row { display: flex; justify-content: space-between; padding: 6px 2px; font-size: 13px; border-bottom: 1px dashed var(--od-border); }
.tpl-pick-list { display: flex; flex-direction: column; gap: 6px; max-height: 46vh; overflow: auto; }
.tpl-pick {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; text-align: left;
  padding: 9px 12px; border-radius: 8px; border: 1px solid var(--od-border); background: var(--od-card);
  color: var(--od-text); cursor: pointer;
}
.tpl-pick:hover { border-color: var(--od-primary); }
.tp-name { font-size: 13.5px; font-weight: 600; }
.tp-meta { font-size: 12px; flex-shrink: 0; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
@media (max-width: 1100px) {
  .editor-page { height: auto; }
  .editor-body { grid-template-columns: 1fr; }
  .canvas-wrap { height: 62vh; }
}
</style>
