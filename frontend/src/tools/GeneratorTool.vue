<template>
  <div class="tool-form">
    <div>
      <div class="tool-label">UUID（v4）</div>
      <div class="tool-row">
        <n-input :value="uuid" readonly style="max-width: 420px" />
        <n-button type="primary" @click="genUuid">生成</n-button>
        <n-button @click="copy(uuid)">复制</n-button>
      </div>
    </div>
    <n-divider />
    <div>
      <div class="tool-label">随机密码</div>
      <div class="tool-row">
        <span>长度</span>
        <n-input-number v-model:value="length" :min="4" :max="128" style="width: 110px" />
        <n-checkbox v-model:checked="sets.lower">小写字母</n-checkbox>
        <n-checkbox v-model:checked="sets.upper">大写字母</n-checkbox>
        <n-checkbox v-model:checked="sets.digits">数字</n-checkbox>
        <n-checkbox v-model:checked="sets.symbols">符号</n-checkbox>
        <n-button type="primary" @click="genPassword">生成</n-button>
        <n-button @click="copy(password)">复制</n-button>
      </div>
      <n-alert v-if="pwdError" type="warning" :bordered="false" style="margin-top: 8px">{{ pwdError }}</n-alert>
      <div v-if="password" class="result-block" style="margin-top: 8px; font-size: 16px">{{ password }}</div>
      <div class="muted" style="font-size: 12px; margin-top: 6px">使用浏览器 crypto.getRandomValues 生成，不经过网络。</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue';
import { copyText } from '../utils/format';
import { message } from '../ui';

const uuid = ref('');
const length = ref(16);
const sets = reactive({ lower: true, upper: true, digits: true, symbols: true });
const password = ref('');
const pwdError = ref('');

function genUuid() {
  if (crypto.randomUUID) uuid.value = crypto.randomUUID();
  else {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    const hex = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
    uuid.value = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
}

function genPassword() {
  pwdError.value = '';
  const groups: string[] = [];
  if (sets.lower) groups.push('abcdefghijkmnopqrstuvwxyz');
  if (sets.upper) groups.push('ABCDEFGHJKLMNPQRSTUVWXYZ');
  if (sets.digits) groups.push('23456789');
  if (sets.symbols) groups.push('!@#$%^&*()-_=+[]{};:,.?');
  if (!groups.length) {
    pwdError.value = '请至少选择一种字符类型';
    password.value = '';
    return;
  }
  const all = groups.join('');
  const n = length.value || 16;
  const out: string[] = [];
  // ensure at least one char from each selected set
  for (const g of groups) {
    const r = crypto.getRandomValues(new Uint32Array(1))[0] % g.length;
    out.push(g[r]);
  }
  while (out.length < n) {
    const r = crypto.getRandomValues(new Uint32Array(1))[0] % all.length;
    out.push(all[r]);
  }
  // shuffle
  for (let i = out.length - 1; i > 0; i--) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [out[i], out[j]] = [out[j], out[i]];
  }
  password.value = out.slice(0, n).join('');
}

async function copy(text: string) {
  if (!text) return;
  const ok = await copyText(text);
  if (ok) message.success('已复制');
}

genUuid();
genPassword();
</script>
