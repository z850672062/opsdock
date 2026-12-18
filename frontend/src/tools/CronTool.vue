<template>
  <div class="tool-form">
    <div class="tool-row">
      <n-button v-for="p in presets" :key="p.expr" size="small" secondary @click="expr = p.expr">{{ p.label }}</n-button>
    </div>
    <div>
      <div class="tool-label">Cron 表达式（分 时 日 月 周）</div>
      <n-input v-model:value="expr" placeholder="*/5 * * * *" />
    </div>
    <n-alert v-if="parsed.error" type="warning" :bordered="false">{{ parsed.error }}</n-alert>
    <template v-else-if="parsed.fields">
      <div class="result-grid">
        <div class="kv"><span class="k">含义</span><span class="v">{{ desc }}</span></div>
        <div class="kv"><span class="k">说明</span><span class="v muted" style="font-size: 12px">按本地时区计算；日与周同时指定时需同时满足（简化解析）</span></div>
      </div>
      <div>
        <div class="tool-label">接下来 {{ runs.length }} 次执行时间</div>
        <div v-if="runs.length" class="result-block">{{ runs.map((d) => fmt(d)).join('\n') }}</div>
        <div v-else class="muted">在可预测范围内（约 416 天内）没有匹配的执行时间</div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { describeCron, nextRuns, parseCron } from '../utils/cron';

const expr = ref('*/5 * * * *');
const presets = [
  { label: '每 5 分钟', expr: '*/5 * * * *' },
  { label: '每小时整点', expr: '0 * * * *' },
  { label: '每天 02:30', expr: '30 2 * * *' },
  { label: '工作日 09:00', expr: '0 9 * * 1-5' },
  { label: '每月 1 日 00:00', expr: '0 0 1 * *' },
  { label: '每周日 03:00', expr: '0 3 * * 0' },
];

const parsed = computed(() => parseCron(expr.value));
const desc = computed(() => (parsed.value.fields ? describeCron(parsed.value.fields) : ''));
const runs = computed(() => (parsed.value.fields ? nextRuns(parsed.value.fields, 5) : []));

function fmt(d: Date) {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}（周${'日一二三四五六'[d.getDay()]}）`;
}
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: 1fr; gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 44px; }
</style>
