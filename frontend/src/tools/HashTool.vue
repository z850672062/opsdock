<template>
  <div class="tool-form">
    <div class="tool-label">输入文本（UTF-8）</div>
    <n-input v-model:value="input" type="textarea" :autosize="{ minRows: 4, maxRows: 10 }" placeholder="输入要计算 Hash 的文本" />
    <div class="tool-row">
      <n-select v-model:value="algo" :options="algos" style="width: 150px" />
      <n-button type="primary" :loading="loading" @click="compute">计算</n-button>
      <n-button :disabled="!result" @click="copy">复制结果</n-button>
      <span class="muted" style="font-size: 12px">纯浏览器本地计算</span>
    </div>
    <n-alert v-if="error" type="error" :bordered="false">{{ error }}</n-alert>
    <template v-if="result">
      <div class="result-block">{{ result }}</div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { md5Hex, shaHex } from '../utils/hash';
import { copyText } from '../utils/format';
import { message } from '../ui';

const input = ref('OpsDock');
const algo = ref<'MD5' | 'SHA-1' | 'SHA-256'>('MD5');
const algos = [
  { label: 'MD5', value: 'MD5' },
  { label: 'SHA-1', value: 'SHA-1' },
  { label: 'SHA-256', value: 'SHA-256' },
];
const result = ref('');
const error = ref('');
const loading = ref(false);

async function compute() {
  error.value = '';
  result.value = '';
  loading.value = true;
  try {
    if (algo.value === 'MD5') result.value = md5Hex(input.value);
    else result.value = await shaHex(algo.value, input.value);
  } catch (e) {
    error.value = (e as Error).message || '计算失败';
  } finally {
    loading.value = false;
  }
}
async function copy() {
  const ok = await copyText(result.value);
  if (ok) message.success('已复制');
}
</script>
