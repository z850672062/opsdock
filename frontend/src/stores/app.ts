import { defineStore } from 'pinia';
import { computed, ref } from 'vue';

export type ThemeMode = 'light' | 'dark' | 'system';

export const useAppStore = defineStore('app', () => {
  const storedTheme = (localStorage.getItem('opsdock.theme') as ThemeMode | null) || 'system';
  const theme = ref<ThemeMode>(storedTheme);
  const netMode = ref<'internal' | 'external'>(
    (localStorage.getItem('opsdock.netMode') as 'internal' | 'external' | null) || 'internal',
  );
  const siteName = ref('OpsDock');
  const media = window.matchMedia('(prefers-color-scheme: dark)');
  const systemDark = ref(media.matches);
  media.addEventListener('change', (e) => {
    systemDark.value = e.matches;
  });

  const isDark = computed(() => theme.value === 'dark' || (theme.value === 'system' && systemDark.value));

  function setTheme(value: ThemeMode, persist = true) {
    theme.value = value;
    if (persist) localStorage.setItem('opsdock.theme', value);
  }

  function setNetMode(value: 'internal' | 'external') {
    netMode.value = value;
    localStorage.setItem('opsdock.netMode', value);
  }

  function toggleDark() {
    setTheme(isDark.value ? 'light' : 'dark');
  }

  return { theme, netMode, siteName, isDark, setTheme, setNetMode, toggleDark };
});
