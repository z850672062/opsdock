<template>
  <div class="tool-form">
    <div class="tool-row">
      <n-input v-model:value="value" placeholder="输入数值" style="max-width: 280px" />
      <n-select v-model:value="base" :options="bases" style="width: 160px" />
      <n-button :disabled="!!error" @click="copyDec">复制十进制</n-button>
    </div>
    <div v-if="error" class="muted">{{ error }}</div>
    <div v-else-if="out" class="result-grid">
      <div class="kv"><span class="k">二进制</span><span class="v mono">{{ out.bin }}</span></div>
      <div class="kv"><span class="k">十进制</span><span class="v mono">{{ out.dec }}</span></div>
      <div class="kv"><span class="k">十六进制</span><span class="v mono">{{ out.hex }}</span></div>
    </div>

    <n-divider />

    <div class="tool-label">掩码长度 ↔ 点分十进制</div>
    <div class="tool-row">
      <n-input-number v-model:value="prefix" :min="0" :max="32" style="width: 120px" />
      <span class="mono">/{{ prefix }} → {{ maskPreview }}</span>
    </div>
    <div class="tool-row">
      <n-input v-model:value="maskInput" placeholder="255.255.255.0" style="max-width: 220px" />
      <span class="mono" v-if="maskPrefix !== undefined">{{ maskPrefix === null ? '无效的掩码' : `→ /${maskPrefix}` }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { maskToPrefix, prefixToMask } from '../utils/net';
import { copyText } from '../utils/format';
import { message } from '../ui';

const value = ref('255');
const base = ref(10);
const bases = [
  { label: '二进制', value: 2 },
  { label: '十进制', value: 10 },
  { label: '十六进制', value: 16 },
];

const out = computed<{ bin: string; dec: string; hex: string } | null>(() => {
  let s = value.value.trim().toLowerCase().replace(/[\s_]/g, '');
  if (!s) return null;
  if (s.startsWith('0x')) s = s.slice(2);
  try {
    const valid = base.value === 2 ? /^[01]+$/ : base.value === 10 ? /^\d+$/ : /^[0-9a-f]+$/;
    if (!valid.test(s)) return null;
    const n = BigInt(parseInt(s, base.value));
    return { bin: n.toString(2), dec: n.toString(10), hex: n.toString(16).toUpperCase() };
  } catch {
    return null;
  }
});
const error = computed(() => (out.value ? '' : '输入与所选进制不匹配'));

async function copyDec() {
  if (!out.value) return;
  const ok = await copyText(out.value.dec);
  if (ok) message.success('已复制');
}

const prefix = ref(24);
const maskPreview = computed(() => prefixToMask(prefix.value || 0));
const maskInput = ref('255.255.255.0');
const maskPrefix = computed(() => (maskInput.value.trim() ? maskToPrefix(maskInput.value) : undefined));
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 70px; }
.v { word-break: break-all; }
</style>
