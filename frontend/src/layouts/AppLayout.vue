<template>
  <div class="app-shell" :style="cssVars">
    <header class="topbar">
      <router-link to="/" class="brand">
        <span class="brand-mark">OD</span>
        <span class="brand-name">{{ app.siteName }}</span>
        <span class="brand-sub">运维码头</span>
      </router-link>
      <nav class="nav">
        <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="nav-link" :class="{ active: isActive(item.to) }">
          {{ item.label }}
        </router-link>
      </nav>
      <div class="top-actions">
        <n-button quaternary size="small" class="ql-trigger" title="快速启动：搜索本地工具与链接（Ctrl + K）" @click="openQuickLaunch">
          <template #icon><n-icon :component="SearchOutline" /></template>
          <span class="ql-trigger-text">搜索</span>
          <kbd class="ql-trigger-kbd">Ctrl K</kbd>
        </n-button>
        <n-radio-group :value="app.netMode" size="small" @update:value="app.setNetMode">
          <n-radio-button value="internal">内网</n-radio-button>
          <n-radio-button value="external">外网</n-radio-button>
        </n-radio-group>
        <n-tooltip trigger="hover">
          <template #trigger>
            <n-button quaternary circle size="small" @click="app.toggleDark()">
              <template #icon><n-icon :component="app.isDark ? SunnyOutline : MoonOutline" /></template>
            </n-button>
          </template>
          {{ app.isDark ? '切换到浅色' : '切换到深色' }}
        </n-tooltip>
        <n-dropdown :options="userMenu" trigger="click" @select="onUserMenu">
          <n-button quaternary size="small">{{ auth.user?.display_name || '管理员' }}</n-button>
        </n-dropdown>
      </div>
    </header>
    <main class="main">
      <router-view />
    </main>
    <QuickLaunchModal />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useThemeVars } from 'naive-ui';
import { MoonOutline, SearchOutline, SunnyOutline } from '@vicons/ionicons5';
import QuickLaunchModal from '../components/QuickLaunchModal.vue';
import { useAppStore, type ThemeMode } from '../stores/app';
import { useAuthStore } from '../stores/auth';
import { settingsApi } from '../api';
import { message } from '../ui';

const route = useRoute();
const router = useRouter();
const app = useAppStore();
const auth = useAuthStore();
const themeVars = useThemeVars();

const cssVars = computed(() => ({
  '--od-bg': themeVars.value.bodyColor,
  '--od-card': themeVars.value.cardColor,
  '--od-border': themeVars.value.borderColor,
  '--od-text': themeVars.value.textColor2,
  '--od-text-3': themeVars.value.textColor3,
  '--od-primary': themeVars.value.primaryColor,
  '--od-hover': themeVars.value.hoverColor,
}));

const navItems = [
  { to: '/', label: '导航台' },
  { to: '/tools', label: '工具箱' },
  { to: '/launchpad', label: '本地工具' },
  { to: '/topology', label: '拓扑' },
  { to: '/commands', label: '命令生成器' },
  { to: '/inspection', label: '一键巡检' },
  { to: '/config-backups', label: '配置备份' },
  { to: '/ai', label: 'AI 助手' },
];

function openQuickLaunch() {
  window.dispatchEvent(new CustomEvent('opsdock:quick-launch'));
}

function isActive(to: string) {
  return to === '/' ? route.path === '/' : route.path.startsWith(to);
}

const userMenu = [
  { label: '系统设置', key: 'settings' },
  { label: '审计日志', key: 'audit' },
  { type: 'divider', key: 'd1' },
  { label: '退出登录', key: 'logout' },
];

async function onUserMenu(key: string) {
  if (key === 'settings') router.push('/settings');
  else if (key === 'audit') router.push('/audit');
  else if (key === 'logout') {
    await auth.logout();
    message.success('已退出登录');
    router.replace({ name: 'login' });
  }
}

function onUnauthorized() {
  auth.user = null;
  router.replace({ name: 'login' });
}

onMounted(async () => {
  window.addEventListener('opsdock:unauthorized', onUnauthorized);
  try {
    const s = await settingsApi.get();
    app.siteName = s.site_name || 'OpsDock';
    if (!localStorage.getItem('opsdock.theme') && s.theme) {
      app.setTheme(s.theme as ThemeMode, false);
    }
  } catch {
    /* ignore */
  }
});

onUnmounted(() => {
  window.removeEventListener('opsdock:unauthorized', onUnauthorized);
});
</script>

<style scoped>
.app-shell { min-height: 100%; background: var(--od-bg); color: var(--od-text); }
.topbar {
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; gap: 20px;
  height: 56px; padding: 0 24px;
  background: var(--od-card); border-bottom: 1px solid var(--od-border);
}
.brand { display: flex; align-items: center; gap: 8px; text-decoration: none; color: inherit; flex-shrink: 0; }
.brand-mark {
  display: inline-flex; align-items: center; justify-content: center;
  width: 30px; height: 30px; border-radius: 8px;
  background: linear-gradient(135deg, #2f6fed, #1aa7ec);
  color: #fff; font-weight: 700; font-size: 13px; letter-spacing: .5px;
}
.brand-name { font-weight: 700; font-size: 16px; }
.brand-sub { font-size: 12px; opacity: .6; }
.nav { display: flex; align-items: center; gap: 4px; flex: 1; min-width: 0; overflow-x: auto; }
.nav-link {
  padding: 6px 12px; border-radius: 8px; text-decoration: none;
  color: var(--od-text); font-size: 14px; white-space: nowrap; opacity: .82;
}
.nav-link:hover { background: var(--od-hover); opacity: 1; }
.nav-link.active { background: rgba(47, 111, 237, .12); color: var(--od-primary); opacity: 1; font-weight: 600; }
.top-actions { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.main { min-height: calc(100vh - 56px); }
@media (max-width: 900px) {
  .topbar { flex-wrap: wrap; height: auto; padding: 8px 12px; gap: 8px; }
  .brand-sub { display: none; }
  .nav { order: 3; width: 100%; flex: none; }
}
.ql-trigger { gap: 4px; }
.ql-trigger-text { margin: 0 4px; }
.ql-trigger-kbd { font-size: 10.5px; line-height: 1.4; padding: 0 5px; border: 1px solid var(--od-border); border-radius: 4px; opacity: .7; }
@media (max-width: 720px) { .ql-trigger-text, .ql-trigger-kbd { display: none; } }
</style>
