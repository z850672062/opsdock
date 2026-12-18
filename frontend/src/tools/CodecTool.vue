<template>
  <div class="tool-form">
    <template v-for="sec in sections" :key="sec.key">
      <div>
        <div class="tool-label">{{ sec.title }}</div>
        <n-input v-model:value="state[sec.key]" type="textarea" :autosize="{ minRows: 3, maxRows: 8 }" :placeholder="sec.placeholder" />
        <div class="tool-row" style="margin-top: 8px">
          <n-button type="primary" @click="run(sec.key, true)">{{ sec.encodeLabel }}</n-button>
          <n-button @click="run(sec.key, false)">{{ sec.decodeLabel }}</n-button>
          <n-button quaternary @click="copyOut(sec.key)">复制结果</n-button>
          <span v-if="errors[sec.key]" class="err">{{ errors[sec.key] }}</span>
        </div>
        <pre v-if="outputs[sec.key]" class="result-block" style="margin-top: 8px">{{ outputs[sec.key] }}</pre>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { reactive } from 'vue';
import { copyText } from '../utils/format';
import { message } from '../ui';

const sections = [
  { key: 'b64', title: 'Base64 编解码（UTF-8）', placeholder: '输入文本或 Base64 字符串', encodeLabel: '编码', decodeLabel: '解码' },
  { key: 'url', title: 'URL 编解码', placeholder: '输入文本或 %E4%BD%A0%E5%A5%BD 形式的编码串', encodeLabel: '编码', decodeLabel: '解码' },
] as const;

type Key = 'b64' | 'url';
const state = reactive<Record<Key, string>>({ b64: '', url: '' });
const outputs = reactive<Record<Key, string>>({ b64: '', url: '' });
const errors = reactive<Record<Key, string>>({ b64: '', url: '' });

function b64Encode(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let bin = '';
  bytes.forEach((b) => (bin += String.fromCharCode(b)));
  return btoa(bin);
}
function b64Decode(text: string): string {
  const bin = atob(text.replace(/\s+/g, ''));
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function run(key: Key, encode: boolean) {
  errors[key] = '';
  outputs[key] = '';
  const input = state[key];
  if (!input) return;
  try {
    if (key === 'b64') outputs[key] = encode ? b64Encode(input) : b64Decode(input);
    else outputs[key] = encode ? encodeURIComponent(input) : decodeURIComponent(input);
  } catch (e) {
    errors[key] = `${encode ? '编码' : '解码'}失败：${(e as Error).message || '输入格式不正确'}`;
  }
}

async function copyOut(key: Key) {
  if (!outputs[key]) return;
  const ok = await copyText(outputs[key]);
  if (ok) message.success('已复制');
}
</script>

<style scoped>
.err { color: #d03050; font-size: 12px; }
</style>
