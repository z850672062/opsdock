<template>
  <div class="tool-form">
    <div class="tool-row">
      <n-button type="primary" @click="format(2)">格式化</n-button>
      <n-button @click="format(0)">压缩</n-button>
      <n-button @click="validate">校验</n-button>
      <n-button :disabled="!output" @click="copyOut">复制结果</n-button>
    </div>
    <div class="tool-label">原始 JSON</div>
    <n-input v-model:value="input" type="textarea" :autosize="{ minRows: 6, maxRows: 16 }" placeholder='{"name":"opsdock","tags":["监控","网络"]}' />
    <n-alert v-if="error" type="error" :bordered="false">{{ error }}</n-alert>
    <n-alert v-else-if="okMsg" type="success" :bordered="false">{{ okMsg }}</n-alert>
    <template v-if="output">
      <div class="tool-label">结果</div>
      <pre class="result-block">{{ output }}</pre>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { copyText } from '../utils/format';
import { message } from '../ui';

const input = ref('{"site":"OpsDock","modules":["links","topology","commands","inspection","ai"],"ok":true}');
const output = ref('');
const error = ref('');
const okMsg = ref('');

function format(indent: number) {
  error.value = '';
  okMsg.value = '';
  try {
    output.value = JSON.stringify(JSON.parse(input.value), null, indent || 0);
  } catch (e) {
    output.value = '';
    error.value = `JSON 解析失败：${(e as Error).message}`;
  }
}
function validate() {
  error.value = '';
  okMsg.value = '';
  try {
    JSON.parse(input.value);
    okMsg.value = 'JSON 语法正确';
  } catch (e) {
    error.value = `JSON 解析失败：${(e as Error).message}`;
  }
}
async function copyOut() {
  const ok = await copyText(output.value);
  if (ok) message.success('已复制');
}
</script>
