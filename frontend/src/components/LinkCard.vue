<template>
  <div class="link-card" draggable="true" @dragstart="$emit('dragstart', $event, link)">
    <div class="lc-icon">
      <img v-if="showImg" :src="iconSrc" alt="" loading="lazy" decoding="async" @error="onImgError" />
      <span v-else class="lc-letter">{{ letter }}</span>
    </div>
    <div class="lc-main" @click="$emit('open', link)">
      <div class="lc-title-row">
        <span class="lc-name" :title="link.name">{{ link.name }}</span>
        <span class="status-dot" :style="{ background: meta.color }" :title="`巡检状态：${meta.label}`" />
      </div>
      <div v-if="link.description" class="lc-desc">{{ link.description }}</div>
      <div v-if="link.tags && link.tags.length" class="lc-tags">
        <span v-for="t in link.tags" :key="t" class="lc-tag">#{{ t }}</span>
      </div>
    </div>
    <div class="lc-actions">
      <n-tooltip trigger="hover">
        <template #trigger>
          <n-button quaternary circle size="tiny" @click.stop="$emit('pin', link)">
            <template #icon><n-icon :component="link.is_pinned ? Star : StarOutline" /></template>
          </n-button>
        </template>
        {{ link.is_pinned ? '取消置顶' : '置顶' }}
      </n-tooltip>
      <n-dropdown trigger="click" :options="menuOptions" @select="onMenu">
        <n-button quaternary circle size="tiny">
          <template #icon><n-icon :component="EllipsisHorizontal" /></template>
        </n-button>
      </n-dropdown>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { EllipsisHorizontal, Star, StarOutline } from '@vicons/ionicons5';
import type { LinkItem } from '../api';
import { statusMeta } from '../utils/format';

const props = defineProps<{ link: LinkItem }>();
const emit = defineEmits<{
  (e: 'open', link: LinkItem): void;
  (e: 'edit', link: LinkItem): void;
  (e: 'delete', link: LinkItem): void;
  (e: 'pin', link: LinkItem): void;
  (e: 'copy', link: LinkItem): void;
  (e: 'dragstart', ev: DragEvent, link: LinkItem): void;
}>();

const iconError = ref(false);
watch(
  () => [props.link.icon_url, props.link.icon_type, props.link.url],
  () => {
    iconError.value = false;
  },
);

const iconSrc = computed(() => {
  if (props.link.icon_type === 'custom' && props.link.icon_url) return props.link.icon_url;
  if (props.link.icon_type === 'auto') return `/api/v1/links/favicon?url=${encodeURIComponent(props.link.url)}`;
  return '';
});
const showImg = computed(() => !!iconSrc.value && !iconError.value);
const letter = computed(() => (props.link.name || '?').trim().charAt(0).toUpperCase());
const meta = computed(() => statusMeta(props.link.status));

const menuOptions = [
  { label: '编辑', key: 'edit' },
  { label: '复制链接', key: 'copy' },
  { type: 'divider', key: 'd' },
  { label: '删除', key: 'delete' },
];

function onImgError() {
  iconError.value = true;
}
function onMenu(key: string) {
  if (key === 'edit') emit('edit', props.link);
  else if (key === 'copy') emit('copy', props.link);
  else if (key === 'delete') emit('delete', props.link);
}
</script>

<style scoped>
.link-card {
  display: flex; align-items: flex-start; gap: 10px; padding: 12px;
  border-radius: 10px; border: 1px solid var(--od-border); background: var(--od-card);
  transition: box-shadow .15s, border-color .15s; cursor: grab;
}
.link-card:hover { border-color: var(--od-primary); box-shadow: 0 4px 14px rgba(0, 0, 0, .08); }
.lc-icon {
  width: 34px; height: 34px; border-radius: 8px; overflow: hidden; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center; background: rgba(47, 111, 237, .10);
}
.lc-icon img { width: 100%; height: 100%; object-fit: contain; }
.lc-letter { font-weight: 700; color: var(--od-primary); font-size: 15px; }
.lc-main { flex: 1; min-width: 0; cursor: pointer; }
.lc-title-row { display: flex; align-items: center; gap: 6px; }
.lc-name { font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.status-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; display: inline-block; }
.lc-desc { font-size: 12px; opacity: .62; margin-top: 2px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.lc-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
.lc-tag { font-size: 11px; color: var(--od-primary); background: rgba(47, 111, 237, .08); border-radius: 4px; padding: 1px 5px; }
.lc-actions { display: flex; align-items: center; flex-shrink: 0; opacity: .75; }
.link-card:hover .lc-actions { opacity: 1; }
</style>
