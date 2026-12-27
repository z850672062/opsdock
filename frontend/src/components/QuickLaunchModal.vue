<template>
  <teleport to="body">
    <div v-if="open" class="ql-overlay" @mousedown.self="close">
      <div class="ql-panel" role="dialog" aria-label="快速启动">
        <div class="ql-input-row">
          <n-icon :component="SearchOutline" class="ql-search-icon" />
          <input
            ref="inputEl"
            v-model="query"
            class="ql-input"
            placeholder="搜索本地工具 / 导航台链接…（↑↓ 选择，Enter 打开，Esc 关闭）"
            @keydown="onKeydown"
          />
          <span v-if="loading" class="ql-loading"><n-spin size="small" /></span>
          <kbd class="ql-kbd">Esc</kbd>
        </div>
        <div class="ql-results">
          <template v-for="row in rows" :key="row.key">
            <div v-if="row.type === 'group'" class="ql-group-title">{{ row.title }}</div>
            <div
              v-else
              class="ql-item"
              :class="{ active: row.index === activeIndex }"
              @mouseenter="activeIndex = row.index"
              @mousedown.prevent="choose(row.item)"
            >
              <span class="ql-icon">{{ row.item.icon }}</span>
              <span class="ql-main">
                <span class="ql-title">{{ row.item.title }} <span v-if="row.item.badge" class="ql-badge">{{ row.item.badge }}</span></span>
                <span class="ql-sub">{{ row.item.subtitle }}</span>
              </span>
              <span class="ql-kind">{{ row.item.kind === 'tool' ? '本地工具' : '链接' }}</span>
            </div>
          </template>
          <div v-if="!loading && !flatItems.length" class="ql-empty">
            {{ query.trim() ? '没有匹配的本地工具或链接' : '还没有可启动的本地工具和链接' }}
          </div>
        </div>
        <div class="ql-foot">
          <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
          <span><kbd>Enter</kbd> 打开</span>
          <span><kbd>Esc</kbd> 关闭</span>
          <span class="ql-foot-right">Ctrl + K 随时唤醒</span>
        </div>
      </div>
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { SearchOutline } from '@vicons/ionicons5';
import { launchpadApi, linksApi, type LinkItem, type LocalToolItem } from '../api';
import { launchLocalTool } from '../utils/launcher';
import { errorMessage, resolveHref } from '../utils/format';
import { useAppStore } from '../stores/app';
import { message } from '../ui';

interface QItem {
  key: string;
  kind: 'tool' | 'link';
  title: string;
  subtitle: string;
  icon: string;
  badge?: string;
  tool?: LocalToolItem;
  link?: LinkItem;
}

const router = useRouter();
const app = useAppStore();
const open = ref(false);
const query = ref('');
const loading = ref(false);
const tools = ref<LocalToolItem[]>([]);
const links = ref<LinkItem[]>([]);
const activeIndex = ref(0);
const inputEl = ref<HTMLInputElement | null>(null);
let launching = false;

function nameScore(name: string, q: string): number {
  const t = (name || '').toLowerCase();
  if (t === q) return 5;
  if (t.startsWith(q)) return 4;
  if (t.includes(q)) return 3;
  return 0;
}

const toolItems = computed<QItem[]>(() => {
  const q = query.value.trim().toLowerCase();
  const scored = tools.value
    .map((t) => {
      const hay = [t.name, t.description, t.category, t.args, t.path].join(' ').toLowerCase();
      let s = 0;
      if (!q) s = 1;
      else s = Math.max(nameScore(t.name, q), hay.includes(q) ? 1 : 0);
      if (s > 0) s += (t.pinned ? 0.5 : 0) + (t.enabled ? 0.2 : 0);
      return { t, s };
    })
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || a.t.sort_order - b.t.sort_order)
    .slice(0, 8);
  return scored.map(({ t }) => ({
    key: 't' + t.id,
    kind: 'tool' as const,
    title: t.name,
    subtitle: t.description || t.path,
    icon: t.icon || '🧰',
    badge: !t.enabled ? '已停用' : t.run_as_admin ? '管理员' : undefined,
    tool: t,
  }));
});

const linkItems = computed<QItem[]>(() => {
  const q = query.value.trim().toLowerCase();
  const scored = links.value
    .map((l) => {
      const hay = [l.name, l.description, (l.tags || []).join(' '), l.url].join(' ').toLowerCase();
      let s = 0;
      if (!q) s = 1;
      else s = Math.max(nameScore(l.name, q), hay.includes(q) ? 1 : 0);
      if (s > 0) s += l.is_pinned ? 0.5 : 0;
      return { l, s };
    })
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || a.l.sort_order - b.l.sort_order)
    .slice(0, 8);
  return scored.map(({ l }) => ({
    key: 'l' + l.id,
    kind: 'link' as const,
    title: l.name,
    subtitle: l.description || resolveHref(l, app.netMode),
    icon: '🔗',
    link: l,
  }));
});

const flatItems = computed<QItem[]>(() => [...toolItems.value, ...linkItems.value]);

type Row = { type: 'group'; key: string; title: string } | { type: 'item'; key: string; item: QItem; index: number };
const rows = computed<Row[]>(() => {
  const out: Row[] = [];
  let idx = 0;
  if (toolItems.value.length) {
    out.push({ type: 'group', key: 'g-tool', title: '本地工具' });
    for (const it of toolItems.value) out.push({ type: 'item', key: it.key, item: it, index: idx++ });
  }
  if (linkItems.value.length) {
    out.push({ type: 'group', key: 'g-link', title: '导航台链接' });
    for (const it of linkItems.value) out.push({ type: 'item', key: it.key, item: it, index: idx++ });
  }
  return out;
});

watch(query, () => {
  activeIndex.value = 0;
});
watch(flatItems, (items) => {
  if (activeIndex.value >= items.length) activeIndex.value = 0;
});

async function loadData() {
  loading.value = true;
  try {
    const [tRes, lRes] = await Promise.allSettled([launchpadApi.tools(), linksApi.list()]);
    if (tRes.status === 'fulfilled') tools.value = tRes.value;
    if (lRes.status === 'fulfilled') links.value = lRes.value;
  } finally {
    loading.value = false;
  }
}

async function openNow() {
  if (open.value) return;
  open.value = true;
  query.value = '';
  activeIndex.value = 0;
  nextTick(() => inputEl.value?.focus());
  await loadData();
}

function close() {
  open.value = false;
}

function toggle() {
  if (open.value) close();
  else openNow();
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault();
    close();
    return;
  }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    const n = flatItems.value.length;
    if (!n) return;
    activeIndex.value = e.key === 'ArrowDown' ? (activeIndex.value + 1) % n : (activeIndex.value - 1 + n) % n;
    return;
  }
  if (e.key === 'Enter') {
    e.preventDefault();
    const item = flatItems.value[activeIndex.value];
    if (item) choose(item);
  }
}

async function choose(item: QItem) {
  if (launching) return;
  if (item.kind === 'link' && item.link) {
    close();
    const href = resolveHref(item.link, app.netMode);
    window.open(href, '_blank', 'noopener');
    linksApi.click(item.link.id).catch(() => undefined);
    return;
  }
  if (item.kind === 'tool' && item.tool) {
    const tool = item.tool;
    if (!tool.enabled) {
      message.warning(`「${tool.name}」已停用，可在「本地工具」页启用`);
      return;
    }
    close();
    launching = true;
    try {
      const res = await launchLocalTool(tool);
      if (res.ok) {
        message.success(res.message || `已启动 ${tool.name}`);
      } else if (res.needInstall) {
        message.warning(res.message + '，请先安装 / 更新本机启动助手');
        router.push({ path: '/launchpad', query: { agent: '1' } });
      } else {
        message.error(res.message || '启动失败');
      }
    } catch (err) {
      message.error(errorMessage(err));
    } finally {
      launching = false;
    }
  }
}

function onGlobalKey(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    toggle();
    return;
  }
  if (open.value && e.key === 'Escape') close();
}
function onOpenEvent() {
  openNow();
}

onMounted(() => {
  window.addEventListener('keydown', onGlobalKey);
  window.addEventListener('opsdock:quick-launch', onOpenEvent as EventListener);
});
onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalKey);
  window.removeEventListener('opsdock:quick-launch', onOpenEvent as EventListener);
});
</script>

<style scoped>
.ql-overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(0, 0, 0, .35); backdrop-filter: blur(2px); display: flex; justify-content: center; align-items: flex-start; padding-top: 12vh; }
.ql-panel { width: min(680px, calc(100vw - 32px)); background: var(--od-card, #fff); color: var(--od-text, #333); border: 1px solid var(--od-border, #e5e7eb); border-radius: 14px; box-shadow: 0 24px 64px rgba(0, 0, 0, .28); overflow: hidden; display: flex; flex-direction: column; }
.ql-input-row { display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid var(--od-border, #e5e7eb); }
.ql-search-icon { opacity: .55; font-size: 18px; flex-shrink: 0; }
.ql-input { flex: 1; border: none; outline: none; background: transparent; color: inherit; font-size: 15px; line-height: 1.5; }
.ql-loading { flex-shrink: 0; }
.ql-kbd { font-size: 11px; border: 1px solid var(--od-border, #e5e7eb); border-radius: 5px; padding: 1px 6px; opacity: .7; }
.ql-results { max-height: 56vh; overflow-y: auto; padding: 6px; }
.ql-group-title { font-size: 11.5px; opacity: .6; padding: 8px 10px 4px; letter-spacing: .02em; }
.ql-item { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 9px; cursor: pointer; }
.ql-item.active { background: rgba(47, 111, 237, .12); }
.ql-icon { width: 32px; height: 32px; border-radius: 8px; background: rgba(127, 127, 127, .12); display: flex; align-items: center; justify-content: center; font-size: 17px; flex-shrink: 0; }
.ql-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.ql-title { font-size: 13.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ql-badge { font-size: 11px; font-weight: 400; color: #d03050; margin-left: 4px; }
.ql-sub { font-size: 11.5px; opacity: .62; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ql-kind { font-size: 11px; opacity: .5; flex-shrink: 0; }
.ql-empty { padding: 28px 10px; text-align: center; font-size: 13px; opacity: .65; }
.ql-foot { display: flex; align-items: center; gap: 14px; padding: 8px 14px; border-top: 1px solid var(--od-border, #e5e7eb); font-size: 11.5px; opacity: .75; flex-wrap: wrap; }
.ql-foot kbd { font-size: 10.5px; border: 1px solid var(--od-border, #e5e7eb); border-radius: 4px; padding: 0 4px; margin-right: 2px; }
.ql-foot-right { margin-left: auto; }
</style>
