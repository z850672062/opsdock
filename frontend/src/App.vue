<template>
  <n-config-provider :theme="app.isDark ? darkTheme : null" :locale="zhCN" :date-locale="dateZhCN" :theme-overrides="themeOverrides">
    <n-global-style />
    <router-view />
  </n-config-provider>
</template>

<script setup lang="ts">
import { darkTheme, zhCN, dateZhCN, type GlobalThemeOverrides } from 'naive-ui';
import { useAppStore } from './stores/app';

const app = useAppStore();
const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#2f6fed',
    primaryColorHover: '#4b83f2',
    primaryColorPressed: '#1f58d6',
    primaryColorSuppl: '#4b83f2',
    borderRadius: '8px',
  },
};
</script>
