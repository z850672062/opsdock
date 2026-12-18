<template>
  <div class="tool-form">
    <div class="result-grid">
      <div class="kv"><span class="k">当前 Unix 秒</span><span class="v mono">{{ nowSec }}</span></div>
      <div class="kv"><span class="k">当前 Unix 毫秒</span><span class="v mono">{{ nowMs }}</span></div>
      <div class="kv"><span class="k">当前本地时间</span><span class="v mono">{{ nowLocal }}</span></div>
    </div>
    <n-divider />
    <div>
      <div class="tool-label">Unix 时间戳 → 日期时间（自动识别秒 / 毫秒）</div>
      <div class="tool-row">
        <n-input v-model:value="tsInput" placeholder="1700000000 或 1700000000000" style="max-width: 260px" />
        <n-button size="small" @click="fillNow">填入当前</n-button>
      </div>
      <div v-if="tsResult" class="result-block">{{ tsResult }}</div>
    </div>
    <div>
      <div class="tool-label">日期时间（本地）→ Unix 时间戳</div>
      <div class="tool-row">
        <input v-model="dtInput" type="datetime-local" step="1" class="native-input" />
      </div>
      <div v-if="dtResult" class="result-block">{{ dtResult }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';

const now = ref(Date.now());
let timer: number | undefined;
onMounted(() => {
  timer = window.setInterval(() => (now.value = Date.now()), 1000);
});
onUnmounted(() => window.clearInterval(timer));

const nowSec = computed(() => Math.floor(now.value / 1000));
const nowMs = computed(() => now.value);
const nowLocal = computed(() => new Date(now.value).toLocaleString('zh-CN', { hour12: false }));

const tsInput = ref(String(Math.floor(Date.now() / 1000)));
const tsResult = computed(() => {
  const s = tsInput.value.trim();
  if (!/^\d+$/.test(s)) return '';
  const ms = s.length >= 12 ? Number(s) : Number(s) * 1000;
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return '时间戳超出可表示范围';
  return [
    `本地时间：${d.toLocaleString('zh-CN', { hour12: false })}`,
    `UTC 时间：${d.toISOString().replace('T', ' ').replace(/\.\d+Z$/, ' UTC')}`,
    `ISO 8601：${d.toISOString()}`,
  ].join('\n');
});

function pad(n: number) {
  return String(n).padStart(2, '0');
}
function toLocalInput(d: Date) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}
const dtInput = ref(toLocalInput(new Date()));
const dtResult = computed(() => {
  if (!dtInput.value) return '';
  const d = new Date(dtInput.value);
  if (Number.isNaN(d.getTime())) return '';
  return [`Unix 秒：${Math.floor(d.getTime() / 1000)}`, `Unix 毫秒：${d.getTime()}`, `ISO 8601：${d.toISOString()}`].join('\n');
});

function fillNow() {
  tsInput.value = String(Math.floor(Date.now() / 1000));
  dtInput.value = toLocalInput(new Date());
}
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 110px; }
.v { word-break: break-all; }
.native-input { padding: 7px 10px; border-radius: 8px; border: 1px solid var(--od-border); background: transparent; color: inherit; font-size: 14px; }
</style>
