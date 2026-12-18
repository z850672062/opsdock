<template>
  <div class="tool-form">
    <n-tabs v-model:value="mode" type="line" size="small">
      <n-tab-pane name="single" tab="CIDR 计算" />
      <n-tab-pane name="vlsm" tab="VLSM 子网划分" />
    </n-tabs>

    <template v-if="mode === 'single'">
      <div>
        <div class="tool-label">输入 IP / CIDR（如 192.168.10.0/26，或 192.168.10.0 255.255.255.192）</div>
        <n-input v-model:value="singleInput" placeholder="192.168.10.0/26" />
      </div>
      <n-alert v-if="singleError" type="warning" :bordered="false">{{ singleError }}</n-alert>
      <div v-else-if="single" class="result-grid">
        <div v-for="row in singleRows" :key="row[0]" class="kv">
          <span class="k">{{ row[0] }}</span><span class="v mono">{{ row[1] }}</span>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="two-col">
        <div>
          <div class="tool-label">基础网段</div>
          <n-input v-model:value="vlsmBase" placeholder="192.168.10.0/24" />
        </div>
        <div>
          <div class="tool-label">子网主机数需求（每行一个，或逗号分隔）</div>
          <n-input v-model:value="vlsmNeeds" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" placeholder="60&#10;30&#10;20&#10;10" />
        </div>
      </div>
      <n-alert v-if="vlsm.error" type="warning" :bordered="false">{{ vlsm.error }}</n-alert>
      <div v-if="vlsm.rows.length" class="overflow-x">
        <table class="mini-table">
          <thead>
            <tr><th>#</th><th>需求主机</th><th>子网</th><th>掩码</th><th>可用范围</th><th>广播地址</th><th>说明</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in vlsm.rows" :key="r.index" :class="{ bad: !r.ok }">
              <td>{{ r.index + 1 }}</td>
              <td>{{ r.need }}</td>
              <td class="mono">{{ r.cidr }}</td>
              <td class="mono">{{ r.ok ? maskOf(r.prefix) : '—' }}</td>
              <td class="mono">{{ r.ok ? `${r.firstUsable} ~ ${r.lastUsable}` : '—' }}</td>
              <td class="mono">{{ r.broadcast }}</td>
              <td>{{ r.ok ? `可用 ${r.need} 台` : r.message }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="vlsm.remaining" class="muted" style="margin-top: 8px">
          剩余地址：<span class="mono">{{ vlsm.remaining.range }}</span>（{{ vlsm.remaining.addresses }} 个地址）
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { intToIp, parseCidrInput, prefixToMask, subnetInfo, vlsmSplit } from '../utils/net';

const mode = ref<'single' | 'vlsm'>('single');

const singleInput = ref('192.168.10.0/26');
const single = computed(() => {
  const p = parseCidrInput(singleInput.value);
  return p ? subnetInfo(p.ip, p.prefix) : null;
});
const singleError = computed(() => (single.value ? '' : '格式无效。示例：192.168.10.0/26 或 192.168.10.0 255.255.255.192'));
const singleRows = computed<Array<[string, string]>>(() => {
  const s = single.value;
  if (!s) return [];
  return [
    ['输入地址', intToIp(s.inputIp)],
    ['CIDR', `${intToIp(s.inputIp)}/${s.prefix}`],
    ['子网掩码', s.mask],
    ['网络地址', intToIp(s.network)],
    ['广播地址', intToIp(s.broadcast)],
    ['可用主机范围', s.firstUsable !== null && s.lastUsable !== null ? `${intToIp(s.firstUsable)} ~ ${intToIp(s.lastUsable)}` : '—'],
    ['可用主机数', String(s.hostCount)],
    ['总地址数', String(s.totalAddresses)],
    ['通配符掩码', s.wildcard],
    ['网络地址二进制', s.binary],
  ];
});

const vlsmBase = ref('192.168.10.0/24');
const vlsmNeeds = ref('60\n30\n20\n10');
const vlsm = computed(() => {
  const needs = vlsmNeeds.value
    .split(/[\s,，]+/)
    .map((x) => x.trim())
    .filter(Boolean)
    .map(Number);
  if (!needs.length) return { rows: [], error: null, remaining: null };
  return vlsmSplit(vlsmBase.value, needs);
});
function maskOf(prefix: number) {
  return prefixToMask(prefix);
}
</script>

<style scoped>
.result-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 8px; }
.kv { display: flex; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; font-size: 13px; }
.k { opacity: .6; min-width: 96px; flex-shrink: 0; }
.v { word-break: break-all; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.overflow-x { overflow-x: auto; }
.mini-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.mini-table th, .mini-table td { border-bottom: 1px solid var(--od-border); padding: 6px 8px; text-align: left; white-space: nowrap; }
.bad { opacity: .6; }
@media (max-width: 720px) { .two-col { grid-template-columns: 1fr; } }
</style>
