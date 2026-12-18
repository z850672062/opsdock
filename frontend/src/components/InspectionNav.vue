<template>
  <div class="insp-nav">
    <router-link v-for="it in items" :key="it.to" :to="it.to" class="insp-nav-link" :class="{ active: isActive(it.to) }">
      {{ it.label }}
    </router-link>
  </div>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router';

const route = useRoute();
const items = [
  { to: '/inspection', label: '巡检中心' },
  { to: '/inspection/targets', label: '巡检目标' },
  { to: '/inspection/credentials', label: '凭据管理' },
  { to: '/inspection/schedules', label: '定时任务' },
];
function isActive(to: string) {
  return to === '/inspection' ? route.path === '/inspection' || route.path.startsWith('/inspection/runs') : route.path.startsWith(to);
}
</script>

<style scoped>
.insp-nav { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }
.insp-nav-link {
  padding: 5px 14px; border-radius: 8px; text-decoration: none; font-size: 13.5px;
  color: var(--od-text); opacity: .8; border: 1px solid transparent;
}
.insp-nav-link:hover { background: var(--od-hover); opacity: 1; }
.insp-nav-link.active { background: rgba(47, 111, 237, .12); color: var(--od-primary); font-weight: 600; opacity: 1; }
</style>
