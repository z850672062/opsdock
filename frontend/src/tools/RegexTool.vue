<template>
  <div class="tool-form">
    <div class="tool-row">
      <n-input v-model:value="pattern" placeholder="正则表达式，如 (\\d+)\\.(\\d+)" style="max-width: 420px" />
      <n-checkbox-group v-model:value="flags">
        <n-checkbox value="g">g 全局</n-checkbox>
        <n-checkbox value="i">i 忽略大小写</n-checkbox>
        <n-checkbox value="m">m 多行</n-checkbox>
        <n-checkbox value="s">s 点匹配换行</n-checkbox>
      </n-checkbox-group>
    </div>
    <div class="tool-label">测试文本</div>
    <n-input v-model:value="text" type="textarea" :autosize="{ minRows: 4, maxRows: 12 }" placeholder="输入要匹配的文本" />
    <n-alert v-if="error" type="error" :bordered="false">{{ error }}</n-alert>
    <template v-else-if="pattern">
      <div class="muted">共 {{ matches.length }} 个匹配<span v-if="truncated">（仅显示前 200 个）</span></div>
      <div v-if="matches.length" class="match-list">
        <div v-for="(m, i) in matches" :key="i" class="match-row">
          <span class="idx">#{{ i + 1 }}</span>
          <span class="pos">位置 {{ m.index }}</span>
          <span class="mono val">{{ m.value }}</span>
          <span v-if="m.groups.length" class="groups mono">分组：{{ m.groups.join(' | ') }}</span>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';

const pattern = ref('(\\d+)\\.(\\d+)');
const flags = ref<string[]>(['g']);
const text = ref('OpsDock 0.1.0 · 版本 1.23 · 端口 10.0.0.1');

interface MatchItem {
  index: number;
  value: string;
  groups: string[];
}

const result = computed<{ error: string; matches: MatchItem[]; truncated: boolean }>(() => {
  const src = pattern.value;
  if (!src) return { error: '', matches: [], truncated: false };
  let re: RegExp;
  try {
    re = new RegExp(src, flags.value.join(''));
  } catch (e) {
    return { error: `正则表达式无效：${(e as Error).message}`, matches: [], truncated: false };
  }
  const matches: MatchItem[] = [];
  let truncated = false;
  try {
    if (re.global) {
      let m: RegExpExecArray | null;
      let guard = 0;
      while ((m = re.exec(text.value)) !== null) {
        matches.push({ index: m.index, value: m[0], groups: m.slice(1).map((g) => (g === undefined ? '' : g)) });
        if (m[0] === '') re.lastIndex++;
        if (++guard >= 200) {
          truncated = true;
          break;
        }
        if (guard > 100000) break;
      }
    } else {
      const m = re.exec(text.value);
      if (m) matches.push({ index: m.index, value: m[0], groups: m.slice(1).map((g) => (g === undefined ? '' : g)) });
    }
  } catch (e) {
    return { error: `匹配出错：${(e as Error).message}`, matches: [], truncated: false };
  }
  return { error: '', matches, truncated };
});

const error = computed(() => result.value.error);
const matches = computed(() => result.value.matches);
const truncated = computed(() => result.value.truncated);
</script>

<style scoped>
.match-list { border: 1px solid var(--od-border); border-radius: 8px; max-height: 360px; overflow: auto; }
.match-row { display: flex; gap: 10px; align-items: baseline; padding: 6px 10px; border-bottom: 1px solid var(--od-border); font-size: 13px; flex-wrap: wrap; }
.match-row:last-child { border-bottom: none; }
.idx { opacity: .55; min-width: 30px; }
.pos { opacity: .55; font-size: 12px; }
.val { word-break: break-all; }
.groups { opacity: .75; font-size: 12px; }
</style>
