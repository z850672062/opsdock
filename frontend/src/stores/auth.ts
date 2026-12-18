import { defineStore } from 'pinia';
import { ref } from 'vue';
import { authApi, type AuthStatus, type User } from '../api';

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null);
  const status = ref<AuthStatus | null>(null);
  const loaded = ref(false);

  async function refresh() {
    try {
      status.value = await authApi.status();
    } catch {
      status.value = null;
    }
    try {
      user.value = await authApi.me();
    } catch {
      user.value = null;
    }
    loaded.value = true;
  }

  async function init(passcode: string) {
    user.value = await authApi.init(passcode);
    status.value = {
      initialized: true,
      site_name: status.value?.site_name || 'OpsDock',
      version: status.value?.version || '',
    };
    loaded.value = true;
  }

  async function login(passcode: string) {
    user.value = await authApi.login(passcode);
    loaded.value = true;
  }

  async function logout() {
    try {
      await authApi.logout();
    } finally {
      user.value = null;
    }
  }

  return { user, status, loaded, refresh, init, login, logout };
});
