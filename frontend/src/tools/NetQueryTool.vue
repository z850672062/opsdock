<template>
  <div class="tool-form">
    <n-tabs v-model:value="tab" type="line" size="small">
      <n-tab-pane key="dns" name="dns" tab="DNS 查询">
        <div class="tool-form">
          <div class="tool-row">
            <n-input v-model:value="dns.host" placeholder="域名，如 example.com" style="max-width: 300px" @keyup.enter="runDns" />
            <n-select v-model:value="dns.type" :options="dnsTypes" style="width: 120px" />
            <n-button type="primary" :loading="dns.loading" @click="runDns">查询</n-button>
          </div>
          <n-alert v-if="dns.error" type="error" :bordered="false">{{ dns.error }}</n-alert>
          <template v-else-if="dns.done">
            <div class="muted">耗时 {{ dns.elapsed }} ms</div>
            <div v-if="dns.records.length" class="result-block">{{ dns.records.join('\n') }}</div>
            <n-alert v-else type="info" :bordered="false">没有查询到 {{ dns.type }} 记录</n-alert>
          </template>
        </div>
      </n-tab-pane>

      <n-tab-pane key="tcp" name="tcp" tab="TCP 端口检测">
        <div class="tool-form">
          <div class="tool-row">
            <n-input v-model:value="tcp.host" placeholder="主机名或 IP，如 10.0.0.10" style="max-width: 300px" @keyup.enter="runTcp" />
            <n-input-number v-model:value="tcp.port" :min="1" :max="65535" placeholder="端口" style="width: 140px" />
            <n-button type="primary" :loading="tcp.loading" @click="runTcp">检测</n-button>
          </div>
          <n-alert v-if="tcp.error" type="error" :bordered="false">{{ tcp.error }}</n-alert>
          <template v-else-if="tcp.done">
            <n-alert v-if="tcp.result?.ok" type="success" :bordered="false">端口连通，耗时 {{ tcp.result?.latency_ms }} ms</n-alert>
            <n-alert v-else type="error" :bordered="false">连接失败：{{ tcp.result?.error || '未知错误' }}</n-alert>
          </template>
          <div class="muted" style="font-size: 12px">由 OpsDock 服务端发起 TCP 连接测试（部署主机需能访问目标）。</div>
        </div>
      </n-tab-pane>

      <n-tab-pane key="ssl" name="ssl" tab="SSL 证书查看">
        <div class="tool-form">
          <div class="tool-row">
            <n-input v-model:value="ssl.host" placeholder="域名，如 example.com" style="max-width: 300px" @keyup.enter="runSsl" />
            <n-input-number v-model:value="ssl.port" :min="1" :max="65535" style="width: 120px" />
            <n-button type="primary" :loading="ssl.loading" @click="runSsl">查看</n-button>
          </div>
          <n-alert v-if="ssl.error" type="error" :bordered="false">{{ ssl.error }}</n-alert>
          <template v-else-if="ssl.result">
            <div class="result-grid">
              <div class="kv"><span class="k">主体 CN</span><span class="v mono">{{ ssl.result.subject.commonName || '—' }}</span></div>
              <div class="kv"><span class="k">颁发者</span><span class="v mono">{{ ssl.result.issuer.commonName || ssl.result.issuer.organizationName || '—' }}</span></div>
              <div class="kv"><span class="k">生效时间</span><span class="v mono">{{ fmtIso(ssl.result.not_before) }}</span></div>
              <div class="kv"><span class="k">到期时间</span><span class="v mono">{{ fmtIso(ssl.result.not_after) }}</span></div>
              <div class="kv">
                <span class="k">剩余天数</span>
                <span class="v"><n-tag size="small" :type="ssl.result.days_remaining < 7 ? 'error' : ssl.result.days_remaining < 30 ? 'warning' : 'success'" :bordered="false">{{ ssl.result.days_remaining }} 天</n-tag></span>
              </div>
              <div class="kv"><span class="k">序列号</span><span class="v mono" style="word-break: break-all">{{ ssl.result.serial || '—' }}</span></div>
            </div>
            <div v-if="ssl.result.san.length">
              <div class="tool-label">SAN（备用名称）</div>
              <div class="result-block">{{ ssl.result.san.join('\n') }}</div>
            </div>
          </template>
        </div>
      </n-tab-pane>

      <n-tab-pane key="http" name="http" tab="HTTP 头检查">
        <div class="tool-form">
          <div class="tool-row">
            <n-input v-model:value="http.url" placeholder="URL，如 https://example.com" style="max-width: 380px" @keyup.enter="runHttp" />
            <n-select v-model:value="http.method" :options="httpMethods" style="width: 100px" />
            <n-button type="primary" :loading="http.loading" @click="runHttp">请求</n-button>
          </div>
          <n-alert v-if="http.error" type="error" :bordered="false">{{ http.error }}</n-alert>
          <template v-else-if="http.result">
            <div class="result-grid">
              <div class="kv"><span class="k">状态码</span><span class="v"><n-tag size="small" :type="statusType(http.result.status_code)" :bordered="false">{{ http.result.status_code }}</n-tag></span></div>
              <div class="kv"><span class="k">最终 URL</span><span class="v mono">{{ http.result.final_url }}</span></div>
              <div class="kv"><span class="k">重定向次数</span><span class="v">{{ http.result.redirects }}</span></div>
              <div class="kv"><span class="k">耗时</span><span class="v">{{ http.result.elapsed_ms }} ms</span></div>
            </div>
            <div>
              <div class="tool-label">响应头</div>
              <div class="result-block">{{ headerText }}</div>
            </div>
          </template>
        </div>
      </n-tab-pane>
    </n-tabs>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import type { DnsResult, HttpResult, SslResult, TcpResult } from '../api';
import { toolsApi } from '../api';
import { errorMessage } from '../utils/format';

const tab = ref('dns');

const dnsTypes = ['A', 'AAAA', 'CNAME', 'MX', 'TXT', 'NS'].map((v) => ({ label: v, value: v }));
const httpMethods = [
  { label: 'GET', value: 'GET' },
  { label: 'HEAD', value: 'HEAD' },
];

const dns = reactive({ host: '', type: 'A', loading: false, done: false, error: '', records: [] as string[], elapsed: 0 });
const tcp = reactive<{ host: string; port: number | null; loading: boolean; done: boolean; error: string; result: TcpResult | null }>({
  host: '', port: 443, loading: false, done: false, error: '', result: null,
});
const ssl = reactive<{ host: string; port: number | null; loading: boolean; done: boolean; error: string; result: SslResult | null }>({
  host: '', port: 443, loading: false, done: false, error: '', result: null,
});
const http = reactive<{ url: string; method: 'GET' | 'HEAD'; loading: boolean; done: boolean; error: string; result: HttpResult | null }>({
  url: '', method: 'GET', loading: false, done: false, error: '', result: null,
});

async function runDns() {
  if (!dns.host.trim()) return (dns.error = '请输入域名');
  dns.loading = true;
  dns.error = '';
  dns.done = false;
  try {
    const res: DnsResult = await toolsApi.dns(dns.host.trim(), dns.type);
    dns.records = res.records;
    dns.elapsed = res.elapsed_ms;
    dns.done = true;
  } catch (e) {
    dns.error = errorMessage(e);
  } finally {
    dns.loading = false;
  }
}

async function runTcp() {
  if (!tcp.host.trim() || !tcp.port) return (tcp.error = '请输入主机与端口');
  tcp.loading = true;
  tcp.error = '';
  tcp.done = false;
  tcp.result = null;
  try {
    tcp.result = await toolsApi.tcp(tcp.host.trim(), tcp.port);
    tcp.done = true;
  } catch (e) {
    tcp.error = errorMessage(e);
  } finally {
    tcp.loading = false;
  }
}

async function runSsl() {
  if (!ssl.host.trim()) return (ssl.error = '请输入域名');
  ssl.loading = true;
  ssl.error = '';
  ssl.result = null;
  try {
    ssl.result = await toolsApi.ssl(ssl.host.trim(), ssl.port || 443);
  } catch (e) {
    ssl.error = errorMessage(e);
  } finally {
    ssl.loading = false;
  }
}

async function runHttp() {
  if (!/^https?:\/\//i.test(http.url.trim())) return (http.error = 'URL 需以 http:// 或 https:// 开头');
  http.loading = true;
  http.error = '';
  http.result = null;
  try {
    http.result = await toolsApi.httpHead(http.url.trim(), http.method);
  } catch (e) {
    http.error = errorMessage(e);
  } finally {
    http.loading = false;
  }
}

const headerText = computed(() => {
  if (!http.result) return '';
  return Object.entries(http.result.headers)
    .map(([k, v]) => `${k}: ${v}`)
    .join('\n');
});

function fmtIso(v: string) {
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString('zh-CN', { hour12: false });
}
function statusType(code: number) {
  if (code < 300) return 'success';
  if (code < 400) return 'info';
  if (code < 500) return 'warning';
  return 'error';
}
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 80px; }
.v { word-break: break-all; }
</style>
