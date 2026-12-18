<template>
  <div class="tool-form">
    <div class="two-col">
      <div>
        <div class="tool-label">原文本</div>
        <n-input v-model:value="left" type="textarea" :autosize="{ minRows: 6, maxRows: 14 }" placeholder="粘贴修改前的文本" />
      </div>
      <div>
        <div class="tool-label">新文本</div>
        <n-input v-model:value="right" type="textarea" :autosize="{ minRows: 6, maxRows: 14 }" placeholder="粘贴修改后的文本" />
      </div>
    </div>
    <div class="tool-row">
      <n-tag type="success" :bordered="false" size="small">+ {{ stats.add }} 行</n-tag>
      <n-tag type="error" :bordered="false" size="small">- {{ stats.del }} 行</n-tag>
      <n-tag :bordered="false" size="small">= {{ stats.same }} 行未变</n-tag>
    </div>
    <div v-if="lines.length" class="diff-box">
      <div v-for="(l, i) in visible" :key="i" class="diff-line" :class="`diff-${l.type}`">
        <span class="sign">{{ l.type === 'add' ? '+' : l.type === 'del' ? '-' : ' ' }}</span>{{ l.text }}
      </div>
      <div v-if="lines.length > visible.length" class="muted" style="padding: 6px 8px">仅显示前 {{ visible.length }} 行（共 {{ lines.length }} 行）</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { diffLines } from '../utils/diff';

const left = ref('');
const right = ref('');
const lines = computed(() => diffLines(left.value, right.value));
const stats = computed(() => {
  const s = { add: 0, del: 0, same: 0 };
  for (const l of lines.value) s[l.type]++;
  return s;
});
const visible = computed(() => lines.value.slice(0, 1500));
</script>

<style scoped>
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.diff-box { border: 1px solid var(--od-border); border-radius: 8px; padding: 6px 0; max-height: 460px; overflow: auto; }
.sign { display: inline-block; width: 18px; opacity: .6; user-select: none; }
@media (max-width: 720px) { .two-col { grid-template-columns: 1fr; } }
</style>
