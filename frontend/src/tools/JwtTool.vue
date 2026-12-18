<template>
  <div class="tool-form">
    <div class="tool-label">JWT（Header.Payload.Signature）</div>
    <n-input v-model:value="token" type="textarea" :autosize="{ minRows: 3, maxRows: 8 }" placeholder="粘贴 JWT，例如 eyJhbGciOi..." />
    <n-alert v-if="error" type="warning" :bordered="false">{{ error }}</n-alert>
    <n-alert v-else type="info" :bordered="false">仅解码显示内容，不验证签名，也不会向任何服务器发送。</n-alert>
    <template v-if="parsed">
      <div>
        <div class="tool-label">Header</div>
        <pre class="result-block">{{ parsed.header }}</pre>
      </div>
      <div>
        <div class="tool-label">Payload</div>
        <pre class="result-block">{{ parsed.payload }}</pre>
      </div>
      <div v-if="parsed.claims.length" class="result-grid">
        <div v-for="c in parsed.claims" :key="c[0]" class="kv"><span class="k">{{ c[0] }}</span><span class="v mono">{{ c[1] }}</span></div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';

const token = ref('');

function b64UrlDecode(part: string): string {
  const s = part.replace(/-/g, '+').replace(/_/g, '/');
  const bin = atob(s + '='.repeat((4 - (s.length % 4)) % 4));
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

const parsed = computed<{ header: string; payload: string; claims: Array<[string, string]> } | null>(() => {
  const t = token.value.trim();
  if (!t) return null;
  try {
    const parts = t.split('.');
    if (parts.length < 2) throw new Error('不是有效的 JWT（应包含 . 分隔的三段）');
    const header = JSON.stringify(JSON.parse(b64UrlDecode(parts[0])), null, 2);
    const payloadObj = JSON.parse(b64UrlDecode(parts[1]));
    const claims: Array<[string, string]> = [];
    for (const key of ['exp', 'iat', 'nbf', 'iss', 'aud', 'sub']) {
      if (payloadObj[key] !== undefined) {
        let text = String(payloadObj[key]);
        if (['exp', 'iat', 'nbf'].includes(key) && typeof payloadObj[key] === 'number') {
          text += ` → ${new Date(payloadObj[key] * 1000).toLocaleString('zh-CN', { hour12: false })}`;
        }
        claims.push([key, text]);
      }
    }
    return { header, payload: JSON.stringify(payloadObj, null, 2), claims };
  } catch {
    return null;
  }
});

const error = computed(() => {
  if (!token.value.trim()) return '';
  return parsed.value ? '' : '无法解析：请检查 JWT 内容（Header / Payload 需为 Base64URL 编码的 JSON）';
});
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 44px; }
.v { word-break: break-all; }
</style>
