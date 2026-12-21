<template>
  <div class="page home-page">
    <div class="page-head">
      <div>
        <h2>导航台</h2>
        <p class="page-sub">一个入口，快速跳转到所有运维平台 · 共 {{ links.length }} 个链接</p>
      </div>
      <div class="head-actions">
        <n-input ref="searchInputRef" v-model:value="q" placeholder="搜索链接 / 标签 / 描述（按 / 聚焦）" clearable size="large" class="search-input">
          <template #prefix><n-icon :component="SearchOutline" /></template>
        </n-input>
        <n-button size="large" :loading="inspecting" @click="inspectAllPlatforms">
          <template #icon><n-icon :component="PulseOutline" /></template>巡检全部平台
        </n-button>
        <n-button type="primary" size="large" @click="openCreate">
          <template #icon><n-icon :component="AddOutline" /></template>新增链接
        </n-button>
        <n-dropdown :options="moreOptions" trigger="click" @select="onMore">
          <n-button size="large" quaternary>
            <template #icon><n-icon :component="EllipsisHorizontal" /></template>
          </n-button>
        </n-dropdown>
      </div>
    </div>

    <div class="cat-chips">
      <button class="chip" :class="{ active: activeCat === 'all' }" @click="activeCat = 'all'">全部</button>
      <button v-for="r in roots" :key="r.id" class="chip" :class="{ active: activeCat === r.id }" @click="activeCat = r.id">{{ r.name }}</button>
      <n-button size="tiny" quaternary @click="showCatModal = true">
        <template #icon><n-icon :component="SettingsOutline" /></template>管理分类
      </n-button>
    </div>

    <n-spin :show="loading">
      <template v-if="isFiltering">
        <div class="section-head"><h3>{{ filterTitle }}</h3><span class="muted">{{ visibleLinks.length }} 条</span></div>
        <div v-if="visibleLinks.length" class="link-grid" :class="{ list: viewMode === 'list' }">
          <div v-for="l in visibleLinks" :key="l.id" class="card-wrap" @dragover.prevent @drop.stop="dropOnLink(l)">
            <LinkCard :link="l" @open="open" @edit="openEdit" @delete="removeLink" @pin="togglePin" @copy="copyLink" @dragstart="onDragStart" />
          </div>
        </div>
        <n-empty v-else description="没有匹配的链接" style="padding: 48px 0" />
      </template>

      <template v-else>
        <section v-if="pinnedLinks.length" class="cat-section">
          <div class="section-head"><h3>置顶</h3><span class="muted">{{ pinnedLinks.length }} 条</span></div>
          <div class="link-grid" :class="{ list: viewMode === 'list' }">
            <div v-for="l in pinnedLinks" :key="l.id" class="card-wrap" @dragover.prevent @drop.stop="dropOnLink(l)">
              <LinkCard :link="l" @open="open" @edit="openEdit" @delete="removeLink" @pin="togglePin" @copy="copyLink" @dragstart="onDragStart" />
            </div>
          </div>
        </section>

        <section v-if="recentLinks.length" class="cat-section">
          <div class="section-head"><h3>最近访问</h3><span class="muted">按最近点击排序</span></div>
          <div class="link-grid" :class="{ list: viewMode === 'list' }">
            <div v-for="l in recentLinks" :key="l.id" class="card-wrap" @dragover.prevent @drop.stop="dropOnLink(l)">
              <LinkCard :link="l" @open="open" @edit="openEdit" @delete="removeLink" @pin="togglePin" @copy="copyLink" @dragstart="onDragStart" />
            </div>
          </div>
        </section>

        <section v-for="g in groups" :key="g.id ?? 'none'" class="cat-section" @dragover.prevent @drop="onSectionDrop(g.id)">
          <div class="section-head"><h3>{{ g.name }}</h3><span class="muted">{{ countGroup(g) }} 条</span></div>
          <div v-if="g.links.length" class="link-grid" :class="{ list: viewMode === 'list' }">
            <div v-for="l in g.links" :key="l.id" class="card-wrap" @dragover.prevent @drop.stop="dropOnLink(l)">
              <LinkCard :link="l" @open="open" @edit="openEdit" @delete="removeLink" @pin="togglePin" @copy="copyLink" @dragstart="onDragStart" />
            </div>
          </div>
          <div v-for="c in g.children" :key="c.id" class="subcat-block" @dragover.prevent @drop.stop="onSectionDrop(c.id)">
            <div class="subcat-head"><span>{{ c.name }}</span><span class="muted">{{ c.links.length }} 条</span></div>
            <div class="link-grid" :class="{ list: viewMode === 'list' }">
              <div v-for="l in c.links" :key="l.id" class="card-wrap" @dragover.prevent @drop.stop="dropOnLink(l)">
                <LinkCard :link="l" @open="open" @edit="openEdit" @delete="removeLink" @pin="togglePin" @copy="copyLink" @dragstart="onDragStart" />
              </div>
            </div>
          </div>
        </section>

        <div v-if="!links.length && !loading" class="empty-wrap card-surface">
          <n-empty description="还没有任何链接" size="large">
            <template #extra>
              <div class="empty-actions">
                <n-button type="primary" @click="openCreate">新增链接</n-button>
                <n-button @click="showBookmarkModal = true">导入浏览器书签</n-button>
                <n-button @click="showJsonModal = true">导入 JSON</n-button>
              </div>
            </template>
          </n-empty>
        </div>
      </template>
    </n-spin>

    <LinkFormModal v-model:show="showLinkModal" :link="editingLink" kind="portal" :categories="categories" @saved="onLinkSaved" />
    <CategoryManagerModal v-model:show="showCatModal" scope="link" @changed="onCategoryChanged" />
    <BookmarkImportModal v-model:show="showBookmarkModal" :categories="categories" @saved="reload" />
    <JsonImportModal v-model:show="showJsonModal" @saved="reload" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { AddOutline, EllipsisHorizontal, PulseOutline, SearchOutline, SettingsOutline } from '@vicons/ionicons5';
import type { Category, LinkItem } from '../api';
import { categoriesApi, inspectionApi, linksApi } from '../api';
import LinkCard from '../components/LinkCard.vue';
import LinkFormModal from '../components/LinkFormModal.vue';
import CategoryManagerModal from '../components/CategoryManagerModal.vue';
import BookmarkImportModal from '../components/BookmarkImportModal.vue';
import JsonImportModal from '../components/JsonImportModal.vue';
import { useAppStore } from '../stores/app';
import { dialog, message } from '../ui';
import { copyText, errorMessage, resolveHref } from '../utils/format';

interface Group {
  id: number | null;
  name: string;
  links: LinkItem[];
  children: Group[];
}

const app = useAppStore();
const router = useRouter();
const inspecting = ref(false);
const categories = ref<Category[]>([]);
const links = ref<LinkItem[]>([]);
const loading = ref(true);
const q = ref('');
const activeCat = ref<'all' | number>('all');
const viewMode = ref<'card' | 'list'>((localStorage.getItem('opsdock.viewMode') as 'card' | 'list') || 'card');
const showLinkModal = ref(false);
const editingLink = ref<LinkItem | null>(null);
const showCatModal = ref(false);
const showBookmarkModal = ref(false);
const showJsonModal = ref(false);
const searchInputRef = ref<any>(null);
const dragState = ref<{ id: number; categoryId: number | null } | null>(null);

const roots = computed(() =>
  categories.value.filter((c) => c.parent_id === null).sort((a, b) => a.sort_order - b.sort_order || a.id - b.id),
);

function childIdsOf(id: number) {
  return categories.value.filter((c) => c.parent_id === id).map((c) => c.id);
}
function catName(id: number | null) {
  return categories.value.find((c) => c.id === id)?.name || '未分类';
}

async function loadMeta() {
  categories.value = await categoriesApi.list('link');
}

async function reload() {
  loading.value = true;
  try {
    await loadMeta();
    links.value = await linksApi.list({ kind: 'portal' });
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function onCategoryChanged() {
  await loadMeta();
}

function onLinkSaved() {
  reload();
}

onMounted(() => {
  reload();
  window.addEventListener('keydown', onKey);
});
onUnmounted(() => window.removeEventListener('keydown', onKey));

function onKey(e: KeyboardEvent) {
  const tag = (e.target as HTMLElement | null)?.tagName;
  if (e.key === '/' && tag !== 'INPUT' && tag !== 'TEXTAREA') {
    e.preventDefault();
    searchInputRef.value?.focus?.();
  }
}

const isFiltering = computed(() => q.value.trim() !== '' || activeCat.value !== 'all');
const filterTitle = computed(() => {
  const base = q.value.trim() ? `搜索 “${q.value.trim()}”` : '';
  const cat = activeCat.value !== 'all' ? `分类：${catName(activeCat.value as number)}` : '';
  return [base, cat].filter(Boolean).join(' · ');
});

const visibleLinks = computed(() => {
  const needle = q.value.trim().toLowerCase();
  let list = links.value;
  if (activeCat.value !== 'all') {
    const ids = new Set<number>([activeCat.value as number, ...childIdsOf(activeCat.value as number)]);
    list = list.filter((l) => l.category_id !== null && ids.has(l.category_id));
  }
  if (needle) {
    list = list.filter((l) =>
      [l.name, l.url, l.url_internal || '', l.url_external || '', l.description, ...(l.tags || [])]
        .join(' ')
        .toLowerCase()
        .includes(needle),
    );
  }
  return [...list].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
});

const pinnedLinks = computed(() => links.value.filter((l) => l.is_pinned));

const recentLinks = computed(() =>
  links.value
    .filter((l) => l.last_accessed_at)
    .sort((a, b) => String(b.last_accessed_at).localeCompare(String(a.last_accessed_at)))
    .slice(0, 8),
);

const groups = computed<Group[]>(() => {
  const sorted = [...links.value].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
  const byCat = new Map<number | null, LinkItem[]>();
  for (const l of sorted) {
    const key = l.category_id ?? null;
    if (!byCat.has(key)) byCat.set(key, []);
    byCat.get(key)!.push(l);
  }
  const result: Group[] = [];
  for (const r of roots.value) {
    const children = categories.value
      .filter((c) => c.parent_id === r.id)
      .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
      .map((c) => ({ id: c.id, name: c.name, links: byCat.get(c.id) || [], children: [] }));
    const own = byCat.get(r.id) || [];
    if (own.length || children.length) {
      result.push({ id: r.id, name: r.name, links: own, children });
    }
  }
  const known = new Set<number>([
    ...roots.value.map((r) => r.id),
    ...categories.value.filter((c) => c.parent_id !== null).map((c) => c.id),
  ]);
  const orphan: LinkItem[] = [...(byCat.get(null) || [])];
  for (const [key, value] of byCat.entries()) {
    if (key !== null && !known.has(key)) orphan.push(...value);
  }
  if (orphan.length) result.push({ id: null, name: '未分类', links: orphan, children: [] });
  return result;
});

function countGroup(g: Group): number {
  return g.links.length + g.children.reduce((sum, c) => sum + c.links.length, 0);
}

function openCreate() {
  editingLink.value = null;
  showLinkModal.value = true;
}
function openEdit(link: LinkItem) {
  editingLink.value = link;
  showLinkModal.value = true;
}

async function open(link: LinkItem) {
  window.open(resolveHref(link, app.netMode), '_blank', 'noopener');
  link.click_count += 1;
  link.last_accessed_at = new Date().toISOString();
  try {
    await linksApi.click(link.id);
  } catch {
    /* ignore */
  }
}

async function inspectAllPlatforms() {
  inspecting.value = true;
  try {
    const run = await inspectionApi.createRun({ type: 'links' });
    message.success('已开始巡检导航台全部平台');
    router.push({ name: 'inspection-run', params: { id: run.id } });
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    inspecting.value = false;
  }
}

async function togglePin(link: LinkItem) {
  try {
    const updated = await linksApi.update(link.id, { is_pinned: !link.is_pinned });
    Object.assign(link, updated);
    message.success(updated.is_pinned ? '已置顶' : '已取消置顶');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function removeLink(link: LinkItem) {
  dialog.warning({
    title: '删除链接',
    content: `确定删除「${link.name}」吗？此操作不可撤销。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await linksApi.remove(link.id);
        links.value = links.value.filter((l) => l.id !== link.id);
        message.success('已删除');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

async function copyLink(link: LinkItem) {
  const ok = await copyText(resolveHref(link, app.netMode));
  if (ok) message.success('链接已复制');
  else message.error('复制失败');
}

const moreOptions = [
  { label: '管理分类', key: 'cats' },
  { type: 'divider', key: 'd1' },
  { label: '导入浏览器书签', key: 'bookmarks' },
  { label: '导入 JSON', key: 'importJson' },
  { label: '导出 JSON', key: 'exportJson' },
  { type: 'divider', key: 'd2' },
  { label: '切换卡片 / 列表视图', key: 'view' },
];

function onMore(key: string) {
  if (key === 'cats') showCatModal.value = true;
  else if (key === 'bookmarks') showBookmarkModal.value = true;
  else if (key === 'importJson') showJsonModal.value = true;
  else if (key === 'exportJson') window.location.href = linksApi.exportUrl;
  else if (key === 'view') {
    viewMode.value = viewMode.value === 'card' ? 'list' : 'card';
    localStorage.setItem('opsdock.viewMode', viewMode.value);
  }
}

function onDragStart(ev: DragEvent, link: LinkItem) {
  dragState.value = { id: link.id, categoryId: link.category_id ?? null };
  ev.dataTransfer?.setData('text/plain', String(link.id));
  if (ev.dataTransfer) ev.dataTransfer.effectAllowed = 'move';
}

async function dropOnLink(target: LinkItem) {
  const drag = dragState.value;
  dragState.value = null;
  if (!drag || drag.id === target.id) return;
  if ((drag.categoryId ?? null) !== (target.category_id ?? null)) return;
  const catId = target.category_id ?? null;
  const siblings = links.value
    .filter((l) => (l.category_id ?? null) === catId)
    .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
    .map((l) => l.id);
  const from = siblings.indexOf(drag.id);
  const to = siblings.indexOf(target.id);
  if (from < 0 || to < 0) return;
  siblings.splice(to, 0, siblings.splice(from, 1)[0]);
  const order = new Map(siblings.map((id, i) => [id, i] as const));
  for (const l of links.value) {
    if (order.has(l.id)) l.sort_order = order.get(l.id)!;
  }
  try {
    await linksApi.reorder([...order.entries()].map(([id, sort_order]) => ({ id, sort_order })));
  } catch (err) {
    message.error(errorMessage(err));
    reload();
  }
}

async function onSectionDrop(catId: number | null) {
  const drag = dragState.value;
  dragState.value = null;
  if (!drag) return;
  if ((drag.categoryId ?? null) === catId) return;
  const targetLinks = links.value.filter((l) => (l.category_id ?? null) === catId);
  const next = targetLinks.reduce((m, l) => Math.max(m, l.sort_order), -1) + 1;
  try {
    await linksApi.reorder([{ id: drag.id, sort_order: next, category_id: catId }]);
    const moved = links.value.find((l) => l.id === drag.id);
    if (moved) {
      moved.category_id = catId;
      moved.sort_order = next;
    }
    message.success(`已移动到「${catName(catId)}」`);
  } catch (err) {
    message.error(errorMessage(err));
    reload();
  }
}
</script>

<style scoped>
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.search-input { width: 300px; }
.cat-chips { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.chip {
  border: 1px solid var(--od-border); background: var(--od-card); color: var(--od-text);
  border-radius: 999px; padding: 4px 14px; font-size: 13px; cursor: pointer;
}
.chip:hover { border-color: var(--od-primary); }
.chip.active { background: var(--od-primary); border-color: var(--od-primary); color: #fff; }
.cat-section { margin-bottom: 22px; }
.section-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 10px; }
.section-head h3 { margin: 0; font-size: 15px; font-weight: 600; }
.subcat-block { margin-top: 12px; }
.subcat-head { display: flex; align-items: baseline; gap: 8px; font-size: 13px; font-weight: 600; margin-bottom: 8px; opacity: .85; }
.link-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 10px; }
.link-grid.list { grid-template-columns: 1fr; }
.card-wrap { min-width: 0; }
.empty-wrap { padding: 48px 16px; }
.empty-actions { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
@media (max-width: 720px) {
  .search-input { width: 100%; }
  .head-actions { width: 100%; }
}
</style>
