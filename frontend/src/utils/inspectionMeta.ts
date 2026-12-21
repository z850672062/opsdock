export interface CheckStatusMeta {
  label: string;
  tag: 'success' | 'warning' | 'error' | 'default';
  color: string;
}

export const CHECK_STATUS_META: Record<string, CheckStatusMeta> = {
  OK: { label: '通过', tag: 'success', color: '#18a058' },
  WARN: { label: '警告', tag: 'warning', color: '#f0a020' },
  FAIL: { label: '失败', tag: 'error', color: '#d03050' },
  ERROR: { label: '错误', tag: 'error', color: '#d03050' },
};

export function checkStatusMeta(s: string | null | undefined): CheckStatusMeta {
  return CHECK_STATUS_META[s || ''] || { label: s || '未知', tag: 'default', color: '#9ca3af' };
}

export const TARGET_TYPES = [
  { value: 'url', label: 'URL 站点' },
  { value: 'port', label: 'TCP 端口' },
  { value: 'server_ssh', label: '服务器（SSH）' },
  { value: 'netdev_snmp', label: '网络设备（SNMP）' },
  { value: 'netdev_ssh', label: '网络设备（SSH）' },
];

export function targetTypeLabel(t: string): string {
  return TARGET_TYPES.find((x) => x.value === t)?.label || t;
}

export const CRED_TYPES = [
  { value: 'ssh_password', label: 'SSH 用户名 + 密码' },
  { value: 'ssh_key', label: 'SSH 用户名 + 私钥' },
  { value: 'snmp_v2c', label: 'SNMP v1 / v2c（Community）' },
  { value: 'snmp_v3', label: 'SNMPv3（用户名 + 认证 / 加密）' },
];

export function credTypeLabel(t: string): string {
  return CRED_TYPES.find((x) => x.value === t)?.label || t;
}

export function credTypesForTarget(t: string): string[] {
  if (t === 'server_ssh' || t === 'netdev_ssh') return ['ssh_password', 'ssh_key'];
  if (t === 'netdev_snmp') return ['snmp_v2c', 'snmp_v3'];
  return [];
}

export function triggerLabel(t: string): string {
  return ({ manual: '手动触发', schedule: '定时任务', ai: 'AI 触发', api: 'API 触发' } as Record<string, string>)[t] || t;
}

export function scopeText(scope: Record<string, any> | null | undefined, targetName?: (id: number) => string): string {
  const s = scope || {};
  if (s.type === 'links') return '导航台全部平台链接';
  if (s.type === 'all') return '全部启用目标';
  if (s.type === 'tag') return `标签：${s.tag || ''}`;
  if (s.type === 'targets') {
    const ids: number[] = Array.isArray(s.ids) ? s.ids : [];
    const names = ids.slice(0, 3).map((id) => (targetName ? targetName(id) : `#${id}`));
    return `指定目标（${ids.length} 个）${names.length ? '：' + names.join('、') + (ids.length > 3 ? '…' : '') : ''}`;
  }
  return '—';
}

export function runDuration(run: { started_at?: string | null; finished_at?: string | null }): string {
  if (!run.started_at || !run.finished_at) return '—';
  const a = new Date(run.started_at + 'Z').getTime();
  const b = new Date(run.finished_at + 'Z').getTime();
  if (Number.isNaN(a) || Number.isNaN(b)) return '—';
  const sec = Math.max(0, Math.round((b - a) / 1000));
  return sec >= 60 ? `${Math.floor(sec / 60)} 分 ${sec % 60} 秒` : `${sec} 秒`;
}

export const TARGET_CONFIG_HINTS: Record<string, string> = {
  url: '{"timeout": 10, "verify_ssl": true, "keyword": "关键字", "keyword_mode": "contains|not_contains", "latency_warn_ms": 2000, "latency_fail_ms": 5000, "cert_warn_days": 30, "cert_fail_days": 7}',
  port: '{"timeout": 5, "latency_warn_ms": 1000}',
  server_ssh: '{"timeout": 10, "services": "sshd,nginx", "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90, "disk_warn": 80, "disk_fail": 90}',
  netdev_snmp: '{"timeout": 3, "retries": 1, "sample_seconds": 3, "interfaces_monitored": "", "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90, "temp_warn": 65, "temp_fail": 75, "util_warn": 80, "util_fail": 95, "err_delta_warn": 100}',
  netdev_ssh: '{"timeout": 10, "vendor": "auto", "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90}',
};
