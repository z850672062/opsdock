import { createRouter, createWebHistory } from 'vue-router';
import { useAuthStore } from './stores/auth';

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('./views/LoginView.vue'), meta: { public: true } },
    {
      path: '/',
      component: () => import('./layouts/AppLayout.vue'),
      children: [
        { path: '', name: 'home', component: () => import('./views/HomeView.vue') },
        { path: 'tools', name: 'tools', component: () => import('./views/ToolsView.vue') },
        { path: 'launchpad', name: 'launchpad', component: () => import('./views/LaunchpadView.vue') },
        { path: 'topology', name: 'topology', component: () => import('./views/TopologyListView.vue') },
        { path: 'topology/:id', name: 'topology-editor', component: () => import('./views/TopologyEditorView.vue') },
        { path: 'commands', name: 'commands', component: () => import('./views/CommandsView.vue') },
        { path: 'commands/manage', name: 'command-manage', component: () => import('./views/CommandManageView.vue') },
        { path: 'commands/templates/:id', name: 'command-generate', component: () => import('./views/CommandGenerateView.vue') },
        { path: 'inspection', name: 'inspection', component: () => import('./views/InspectionView.vue') },
        { path: 'inspection/targets', name: 'inspection-targets', component: () => import('./views/InspectionTargetsView.vue') },
        { path: 'inspection/credentials', name: 'inspection-credentials', component: () => import('./views/InspectionCredentialsView.vue') },
        { path: 'inspection/schedules', name: 'inspection-schedules', component: () => import('./views/InspectionSchedulesView.vue') },
        { path: 'inspection/runs/:id', name: 'inspection-run', component: () => import('./views/InspectionRunDetailView.vue') },
        { path: 'config-backups', name: 'config-backups', component: () => import('./views/ConfigBackupView.vue') },
        { path: 'ai', name: 'ai', component: () => import('./views/AiView.vue') },
        { path: 'settings', name: 'settings', component: () => import('./views/SettingsView.vue') },
        { path: 'audit', name: 'audit', component: () => import('./views/AuditView.vue') },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  if (!auth.loaded) {
    await auth.refresh();
  }
  if (!to.meta.public && !auth.user) {
    return { name: 'login', query: to.fullPath && to.fullPath !== '/' ? { redirect: to.fullPath } : undefined };
  }
  if (to.name === 'login' && auth.user) {
    return { name: 'home' };
  }
  return true;
});

export default router;
