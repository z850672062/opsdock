<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>工具箱</h2>
        <p class="page-sub">内置离线小工具 + 自定义外链工具 · 本地计算类不上传数据</p>
      </div>
      <n-input v-model:value="filter" placeholder="筛选工具…" clearable style="width: 220px">
        <template #prefix><n-icon :component="SearchOutline" /></template>
      </n-input>
    </div>

    <div class="tools-layout">
      <aside class="tool-nav card-surface">
        <div class="tool-nav-group">
          <div class="tool-nav-title">自定义</div>
          <button class="tool-nav-item" :class="{ active: selected === '__custom__' }" @click="selected = '__custom__'">外链工具</button>
        </div>
        <div v-for="g in filteredGroups" :key="g.label" class="tool-nav-group">
          <div class="tool-nav-title">{{ g.label }}</div>
          <button v-for="t in g.items" :key="t.key" class="tool-nav-item" :class="{ active: selected === t.key }" @click="selected = t.key">
            {{ t.label }}
          </button>
        </div>
        <div v-if="!filteredGroups.length" class="muted" style="padding: 8px; font-size: 12px">没有匹配的内置工具</div>
      </aside>

      <section class="tool-panel card-surface">
        <template v-if="selected === '__custom__'">
          <div class="tool-head-row">
            <div>
              <h3>外链工具</h3>
              <p class="muted">收藏常用的在线工具网站（子网计算、格式转换、在线查询…）</p>
            </div>
            <n-button type="primary" @click="openToolCreate">
              <template #icon><n-icon :component="AddOutline" /></template>新增外链工具
            </n-button>
          </div>
          <div v-if="toolLinks.length" class="link-grid">
            <div v-for="l in toolLinks" :key="l.id" class="tool-link-card" @click="openTool(l)">
              <div class="lc-icon">
                <img v-if="l.icon_type === 'custom' && l.icon_url" :src="l.icon_url" alt="" />
                <span v-else>{{ (l.name || '?').charAt(0).toUpperCase() }}</span>
              </div>
              <div class="lc-main">
                <div class="lc-name">{{ l.name }}</div>
                <div v-if="l.description" class="lc-desc">{{ l.description }}</div>
                <div class="lc-url muted">{{ l.url }}</div>
              </div>
              <div class="tool-link-actions">
                <n-button size="tiny" quaternary @click.stop="openToolEdit(l)">编辑</n-button>
                <n-button size="tiny" quaternary type="error" @click.stop="removeTool(l)">删除</n-button>
              </div>
            </div>
          </div>
          <n-empty v-else description="还没有自定义外链工具" size="small" style="padding: 32px 0" />
        </template>

        <template v-else-if="selectedTool">
          <div class="tool-head">
            <h3>{{ selectedTool.label }}</h3>
            <p class="muted">{{ selectedTool.desc }}</p>
          </div>
          <keep-alive>
            <component :is="selectedTool.component" />
          </keep-alive>
        </template>
      </section>
    </div>

    <LinkFormModal v-model:show="showToolModal" :link="editingTool" kind="tool" :categories="[]" @saved="loadToolLinks" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { AddOutline, SearchOutline } from '@vicons/ionicons5';
import type { LinkItem } from '../api';
import { linksApi } from '../api';
import LinkFormModal from '../components/LinkFormModal.vue';
import { allTools, toolGroups } from '../tools/registry';
import { dialog, message } from '../ui';
import { errorMessage } from '../utils/format';

const filter = ref('');
const selected = ref('subnet');
const toolLinks = ref<LinkItem[]>([]);
const showToolModal = ref(false);
const editingTool = ref<LinkItem | null>(null);

const filteredGroups = computed(() => {
  const needle = filter.value.trim().toLowerCase();
  if (!needle) return toolGroups;
  return toolGroups
    .map((g) => ({
      ...g,
      items: g.items.filter((t) => `${t.label} ${t.desc}`.toLowerCase().includes(needle)),
    }))
    .filter((g) => g.items.length);
});

const selectedTool = computed(() => allTools.find((t) => t.key === selected.value) || null);

async function loadToolLinks() {
  try {
    toolLinks.value = await linksApi.list({ kind: 'tool' });
  } catch (err) {
    message.error(errorMessage(err));
  }
}

onMounted(loadToolLinks);

function openTool(link: LinkItem) {
  window.open(link.url, '_blank', 'noopener');
  linksApi.click(link.id).catch(() => undefined);
}
function openToolCreate() {
  editingTool.value = null;
  showToolModal.value = true;
}
function openToolEdit(link: LinkItem) {
  editingTool.value = link;
  showToolModal.value = true;
}
function removeTool(link: LinkItem) {
  dialog.warning({
    title: '删除外链工具',
    content: `确定删除「${link.name}」吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await linksApi.remove(link.id);
        toolLinks.value = toolLinks.value.filter((l) => l.id !== link.id);
        message.success('已删除');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}
</script>

<style scoped>
.tools-layout { display: grid; grid-template-columns: 230px 1fr; gap: 14px; align-items: start; }
.tool-nav { padding: 10px; position: sticky; top: 70px; }
.tool-nav-group { margin-bottom: 8px; }
.tool-nav-title { font-size: 11px; letter-spacing: .5px; opacity: .55; padding: 4px 8px; }
.tool-nav-item { display: block; width: 100%; text-align: left; border: none; background: transparent; color: var(--od-text); padding: 6px 10px; border-radius: 8px; font-size: 13px; cursor: pointer; }
.tool-nav-item:hover { background: var(--od-hover); }
.tool-nav-item.active { background: rgba(47, 111, 237, .12); color: var(--od-primary); font-weight: 600; }
.tool-panel { padding: 18px 20px; min-height: 440px; min-width: 0; }
.tool-head { margin-bottom: 14px; }
.tool-head h3, .tool-head-row h3 { margin: 0 0 4px; font-size: 16px; }
.tool-head-row { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
.link-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
.tool-link-card { display: flex; gap: 10px; padding: 12px; border: 1px solid var(--od-border); border-radius: 10px; cursor: pointer; align-items: flex-start; }
.tool-link-card:hover { border-color: var(--od-primary); }
.lc-icon { width: 32px; height: 32px; border-radius: 8px; background: rgba(47, 111, 237, .1); display: flex; align-items: center; justify-content: center; overflow: hidden; flex-shrink: 0; font-weight: 700; color: var(--od-primary); }
.lc-icon img { width: 100%; height: 100%; object-fit: contain; }
.lc-main { flex: 1; min-width: 0; }
.lc-name { font-weight: 600; font-size: 14px; }
.lc-desc { font-size: 12px; opacity: .65; }
.lc-url { font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tool-link-actions { display: flex; flex-direction: column; gap: 2px; }
@media (max-width: 820px) {
  .tools-layout { grid-template-columns: 1fr; }
  .tool-nav { position: static; display: flex; flex-wrap: wrap; gap: 4px; }
  .tool-nav-group { margin: 0; }
  .tool-nav-title { display: none; }
  .tool-nav-item { width: auto; }
}
</style>
