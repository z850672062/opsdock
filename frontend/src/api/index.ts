import { api } from './http';

export interface AuthStatus {
  initialized: boolean;
  site_name: string;
  version: string;
}

export interface User {
  id: number;
  username: string;
  display_name: string;
  role: string;
}

export interface SettingsInfo {
  site_name: string;
  timezone: string;
  theme: string;
  version: string;
}

export interface Category {
  id: number;
  scope: 'link' | 'tool';
  name: string;
  parent_id: number | null;
  sort_order: number;
}

export interface LinkItem {
  id: number;
  kind: 'portal' | 'tool';
  category_id: number | null;
  name: string;
  url: string;
  url_internal: string | null;
  url_external: string | null;
  description: string;
  tags: string[];
  icon_type: 'auto' | 'custom' | 'none';
  icon_url: string | null;
  sort_order: number;
  is_pinned: boolean;
  click_count: number;
  last_accessed_at: string | null;
  status: string;
  status_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuditItem {
  id: number;
  ts: string;
  username: string | null;
  source: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  summary: string;
  result: string;
}

export interface AuditPage {
  items: AuditItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface SystemInfo {
  version: string;
  links: number;
  tools: number;
  categories: number;
  audits: number;
}

export interface ImportResult {
  categories_created: number;
  links_created: number;
  links_skipped: number;
}

export interface BookmarkPreviewItem {
  index: number;
  title: string;
  url: string;
  folder: string;
  exists: boolean;
}

export interface BookmarkPreview {
  items: BookmarkPreviewItem[];
  total: number;
  skipped: number;
}

export interface DnsResult {
  records: string[];
  elapsed_ms: number;
}

export interface TcpResult {
  ok: boolean;
  latency_ms: number | null;
  error: string | null;
}

export interface SslResult {
  subject: Record<string, string>;
  issuer: Record<string, string>;
  not_before: string;
  not_after: string;
  days_remaining: number;
  san: string[];
  serial: string;
}

export interface HttpResult {
  status_code: number;
  final_url: string;
  redirects: number;
  elapsed_ms: number;
  headers: Record<string, string>;
}

export const authApi = {
  status: () => api<AuthStatus>('/auth/status', { timeoutMs: 8000 }),
  init: (passcode: string) => api<User>('/auth/init', { body: { passcode } }),
  login: (passcode: string) => api<User>('/auth/login', { body: { passcode } }),
  logout: () => api<{ ok: boolean }>('/auth/logout', { method: 'POST', body: {} }),
  me: () => api<User>('/auth/me', { timeoutMs: 8000 }),
  changePasscode: (old_passcode: string, new_passcode: string) =>
    api<User>('/auth/change-passcode', { body: { old_passcode, new_passcode } }),
};

export const settingsApi = {
  get: () => api<SettingsInfo>('/settings'),
  patch: (payload: Partial<Pick<SettingsInfo, 'site_name' | 'timezone' | 'theme'>>) =>
    api<SettingsInfo>('/settings', { method: 'PATCH', body: payload }),
};

export const categoriesApi = {
  list: (scope?: 'link' | 'tool') => api<Category[]>('/categories', { query: { scope } }),
  create: (payload: { scope: 'link' | 'tool'; name: string; parent_id?: number | null }) =>
    api<Category>('/categories', { body: payload }),
  update: (id: number, payload: { name?: string; parent_id?: number | null; sort_order?: number }) =>
    api<Category>(`/categories/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/categories/${id}`, { method: 'DELETE' }),
};

export const linksApi = {
  list: (params: Record<string, unknown> = {}) => api<LinkItem[]>('/links', { query: params }),
  create: (payload: Record<string, unknown>) => api<LinkItem>('/links', { body: payload }),
  update: (id: number, payload: Record<string, unknown>) =>
    api<LinkItem>(`/links/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/links/${id}`, { method: 'DELETE' }),
  click: (id: number) => api<{ ok: boolean }>(`/links/${id}/click`, { method: 'POST', body: {} }),
  reorder: (items: Array<{ id: number; sort_order: number; category_id?: number | null }>) =>
    api<{ ok: boolean; updated: number }>('/links/reorder', { body: { items } }),
  uploadIcon: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api<{ url: string }>('/links/upload-icon', { form });
  },
  importJson: (data: unknown, mode: 'merge' | 'replace') =>
    api<ImportResult>('/links/import/json', { body: { data, mode } }),
  exportUrl: '/api/v1/links/export',
  previewBookmarks: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api<BookmarkPreview>('/links/import/bookmarks/preview', { form });
  },
  importBookmarks: (file: File, opts: { selected: string; mode: 'folders' | 'category'; categoryId?: number | null }) => {
    const form = new FormData();
    form.append('file', file);
    form.append('selected', opts.selected);
    form.append('mode', opts.mode);
    if (opts.categoryId != null) form.append('category_id', String(opts.categoryId));
    return api<ImportResult>('/links/import/bookmarks', { form });
  },
};

export const auditApi = {
  list: (params: Record<string, unknown> = {}) => api<AuditPage>('/audit-logs', { query: params }),
};

export const systemApi = {
  info: () => api<SystemInfo>('/system/info'),
  backupUrl: '/api/v1/system/backup',
};

export const toolsApi = {
  dns: (host: string, record_type: string) => api<DnsResult>('/tools/dns', { body: { host, record_type } }),
  tcp: (host: string, port: number) => api<TcpResult>('/tools/tcp-check', { body: { host, port } }),
  ssl: (host: string, port = 443) => api<SslResult>('/tools/ssl-cert', { body: { host, port } }),
  httpHead: (url: string, method: 'GET' | 'HEAD' = 'GET') =>
    api<HttpResult>('/tools/http-head', { body: { url, method } }),
};

// ---------- command templates ----------

export interface TemplateParamDef {
  key: string;
  label: string;
  type: 'text' | 'number' | 'select' | 'switch' | 'port_list' | 'vlan_list' | 'ipv4';
  required?: boolean;
  default?: any;
  placeholder?: string;
  pattern?: string;
  pattern_message?: string;
  min?: number;
  max?: number;
  options?: Array<{ label: string; value: string }>;
  help?: string;
}

export interface CommandTemplate {
  id: number;
  slug: string;
  name: string;
  vendor: string;
  platform: string;
  category: string;
  keywords: string[];
  description: string;
  params: TemplateParamDef[];
  body: string;
  clean_body: string | null;
  risk_level: 'low' | 'medium' | 'high' | string;
  risk_note: string;
  examples: Array<Record<string, any>>;
  is_builtin: boolean;
  enabled: boolean;
  version: string;
  author: string;
  created_at: string;
  updated_at: string;
}

export interface CommandHistoryItem {
  id: number;
  template_id: number | null;
  template_name: string;
  vendor: string;
  params: Record<string, any>;
  output: string;
  source: string;
  created_at: string;
}

export interface CommandRenderResult {
  annotated: string;
  clean: string;
  template_id: number;
  template_name: string;
  vendor: string;
  risk_level: string;
  risk_note: string;
}

export const commandApi = {
  list: (params: Record<string, unknown> = {}) => api<CommandTemplate[]>('/command-templates', { query: params }),
  get: (id: number) => api<CommandTemplate>(`/command-templates/${id}`),
  create: (payload: Record<string, unknown>) => api<CommandTemplate>('/command-templates', { body: payload }),
  update: (id: number, payload: Record<string, unknown>) =>
    api<CommandTemplate>(`/command-templates/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/command-templates/${id}`, { method: 'DELETE' }),
  clone: (id: number) => api<CommandTemplate>(`/command-templates/${id}/clone`, { method: 'POST', body: {} }),
  render: (id: number, params: Record<string, unknown>) =>
    api<CommandRenderResult>(`/command-templates/${id}/render`, { body: { params } }),
  history: (limit = 20) => api<CommandHistoryItem[]>('/command-history', { query: { limit } }),
  clearHistory: () => api<{ ok: boolean }>('/command-history', { method: 'DELETE' }),
  importTemplates: (data: unknown, mode: 'skip' | 'overwrite' = 'skip') =>
    api<{ created: number; updated: number; skipped: number }>('/command-templates/import', { body: { data, mode } }),
  importFile: (file: File, mode: 'skip' | 'overwrite' = 'skip') => {
    const form = new FormData();
    form.append('file', file);
    form.append('mode', mode);
    return api<{ created: number; updated: number; skipped: number }>('/command-templates/import-file', { form });
  },
  exportUrl: (scope: 'custom' | 'all' = 'custom') => `/api/v1/command-templates/export?scope=${scope}`,
};

// ---------- topology ----------

export interface TopologyNodeItem {
  id: string;
  type: string;
  name: string;
  vendor: string;
  model: string;
  mgmt_ip: string;
  link_id: number | null;
  tags: string[];
  notes: string;
  x: number;
  y: number;
}

export interface TopologyEdgeItem {
  id: string;
  source: string;
  target: string;
  source_port: string;
  target_port: string;
  bandwidth: string;
  description: string;
  label: string;
  agg_group: string;
  color: string;
  dashed: boolean;
  width: number;
}

export interface TopologyDataPayload {
  version: number;
  nodes: TopologyNodeItem[];
  edges: TopologyEdgeItem[];
}

export interface TopologyItem {
  id: number;
  name: string;
  description: string;
  data: TopologyDataPayload;
  version: number;
  created_at: string;
  updated_at: string;
  updated_by: string | null;
}

export const topologyApi = {
  list: () => api<TopologyItem[]>('/topologies'),
  get: (id: number) => api<TopologyItem>(`/topologies/${id}`),
  create: (payload: { name: string; description?: string; data?: TopologyDataPayload }) =>
    api<TopologyItem>('/topologies', { body: payload }),
  update: (id: number, payload: Record<string, unknown>) =>
    api<TopologyItem>(`/topologies/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/topologies/${id}`, { method: 'DELETE' }),
  duplicate: (id: number) => api<TopologyItem>(`/topologies/${id}/duplicate`, { method: 'POST', body: {} }),
  importTopology: (data: unknown) => api<TopologyItem>('/topologies/import', { body: { data } }),
  exportUrl: (id: number) => `/api/v1/topologies/${id}/export`,
};

// ---------- inspection ----------

export type CredentialType = 'ssh_password' | 'ssh_key' | 'snmp_v2c' | 'snmp_v3';
export type TargetType = 'url' | 'port' | 'server_ssh' | 'netdev_snmp' | 'netdev_ssh';

export interface CredentialItem {
  id: number;
  name: string;
  type: CredentialType;
  username: string;
  secret_set: boolean;
  passphrase_set: boolean;
  extra: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface TargetItem {
  id: number;
  name: string;
  type: TargetType;
  host: string;
  port: number | null;
  link_id: number | null;
  tags: string[];
  credential_id: number | null;
  enabled: boolean;
  config: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface ScheduleItem {
  id: number;
  name: string;
  cron: string;
  scope: Record<string, any>;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RunSummary {
  total_targets?: number;
  completed_targets?: number;
  targets?: { ok: number; warn: number; fail: number; error: number };
  checks?: { ok: number; warn: number; fail: number; error: number };
  [key: string]: any;
}

export interface RunItem {
  id: number;
  trigger_type: string;
  trigger_ref: string;
  scope: Record<string, any>;
  status: string;
  started_at: string;
  finished_at: string | null;
  summary: RunSummary;
  operator_name: string;
}

export interface CheckResultItem {
  id?: number;
  target_id?: number | null;
  target_name?: string;
  target_type?: string;
  check_key: string;
  check_label: string;
  status: 'OK' | 'WARN' | 'FAIL' | 'ERROR' | string;
  value: any;
  message: string;
  duration_ms: number;
  target_host?: string | null;
  target_port?: number | null;
  link_id?: number | null;
}

export interface RunDetail extends RunItem {
  results: CheckResultItem[];
}

export interface InspectionOverview {
  targets_total: number;
  targets_enabled: number;
  credentials_total: number;
  schedules_total: number;
  schedules_enabled: number;
  running_runs: number;
  last_run: RunItem | null;
}

export const credentialApi = {
  list: () => api<CredentialItem[]>('/credentials'),
  create: (payload: Record<string, unknown>) => api<CredentialItem>('/credentials', { body: payload }),
  update: (id: number, payload: Record<string, unknown>) =>
    api<CredentialItem>(`/credentials/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/credentials/${id}`, { method: 'DELETE' }),
  test: (id: number) => api<{ ok: boolean; message: string }>(`/credentials/${id}/test`, { method: 'POST', body: {} }),
};

export const inspectionApi = {
  overview: () => api<InspectionOverview>('/inspection/overview'),
  targets: (params: Record<string, unknown> = {}) => api<TargetItem[]>('/inspection/targets', { query: params }),
  createTarget: (payload: Record<string, unknown>) => api<TargetItem>('/inspection/targets', { body: payload }),
  updateTarget: (id: number, payload: Record<string, unknown>) =>
    api<TargetItem>(`/inspection/targets/${id}`, { method: 'PATCH', body: payload }),
  removeTarget: (id: number) => api<{ ok: boolean }>(`/inspection/targets/${id}`, { method: 'DELETE' }),
  testTarget: (id: number) => api<{ results: CheckResultItem[] }>(`/inspection/targets/${id}/test`, { method: 'POST', body: {} }),
  runs: (limit = 50) => api<RunItem[]>('/inspection/runs', { query: { limit } }),
  run: (id: number) => api<RunDetail>(`/inspection/runs/${id}`),
  createRun: (scope: Record<string, unknown>) => api<RunDetail>('/inspection/runs', { body: { scope } }),
  reportUrl: (id: number, format: 'html' | 'xlsx') => `/api/v1/inspection/runs/${id}/report?format=${format}`,
  schedules: () => api<ScheduleItem[]>('/inspection/schedules'),
  createSchedule: (payload: Record<string, unknown>) => api<ScheduleItem>('/inspection/schedules', { body: payload }),
  updateSchedule: (id: number, payload: Record<string, unknown>) =>
    api<ScheduleItem>(`/inspection/schedules/${id}`, { method: 'PATCH', body: payload }),
  removeSchedule: (id: number) => api<{ ok: boolean }>(`/inspection/schedules/${id}`, { method: 'DELETE' }),
};

// ---------- 本地工具快速启动 (Launchpad) ----------

export interface LocalToolItem {
  id: number;
  name: string;
  category: string;
  icon: string;
  description: string;
  target_type: 'exe' | 'folder' | 'url';
  path: string;
  args: string;
  workdir: string;
  run_as_admin: boolean;
  pinned: boolean;
  enabled: boolean;
  sort_order: number;
  launch_count: number;
  last_launched_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LauncherAgentConfig {
  token: string;
  port: number;
  helper_base: string;
  download_url: string;
  platform: string;
}

export const launchpadApi = {
  tools: () => api<LocalToolItem[]>('/launchpad/tools'),
  create: (payload: Record<string, unknown>) => api<LocalToolItem>('/launchpad/tools', { body: payload }),
  update: (id: number, payload: Record<string, unknown>) =>
    api<LocalToolItem>(`/launchpad/tools/${id}`, { method: 'PATCH', body: payload }),
  remove: (id: number) => api<{ ok: boolean }>(`/launchpad/tools/${id}`, { method: 'DELETE' }),
  reportLaunched: (id: number, payload: { ok: boolean; message?: string }) =>
    api<{ ok: boolean; launch_count: number }>(`/launchpad/tools/${id}/launched`, { body: payload }),
  seedPresets: () => api<{ ok: boolean; added: number }>('/launchpad/tools/seed-presets', { body: {} }),
  agentConfig: () => api<LauncherAgentConfig>('/launchpad/agent-config'),
  rotateAgentToken: () => api<LauncherAgentConfig>('/launchpad/agent-config/rotate', { body: {} }),
  agentDownloadUrl: '/api/v1/launchpad/agent/download',
};

// ---------- AI assistant ----------

export interface AiProviderItem {
  id: number;
  name: string;
  base_url: string;
  model: string;
  timeout: number;
  is_default: boolean;
  api_key_set: boolean;
  created_at: string;
  updated_at: string;
}

export interface AiProviderTest {
  ok: boolean;
  message: string;
  models: string[];
}

export interface AiConversationItem {
  id: number;
  title: string;
  provider_id: number | null;
  model: string;
  created_at: string;
  updated_at: string;
}

export interface AiMessageItem {
  id: number;
  conversation_id: number;
  role: string;
  content: string;
  tool_calls: any[] | null;
  tool_call_id: string | null;
  refs?: { id: number; title: string }[] | null;
  usage?: Record<string, any> | null;
  created_at: string;
}

export interface AiActionItem {
  id: number;
  conversation_id: number;
  message_id: number | null;
  tool_call_id: string | null;
  tool_name: string;
  args: Record<string, any>;
  summary: string;
  risk: string;
  status: string;
  created_at: string;
  decided_at?: string | null;
  decided_by?: string | null;
  result?: any;
}

export interface AiConversationDetail extends AiConversationItem {
  messages: AiMessageItem[];
  pending_actions: AiActionItem[];
  context_tokens: number;
  total_tokens: number;
}

export interface AiCommandResult {
  content: string;
  vendor: string;
  provider_name: string;
  model: string;
  history_id: number;
}

export const aiApi = {
  providers: () => api<AiProviderItem[]>('/ai/providers'),
  createProvider: (payload: Record<string, unknown>) => api<AiProviderItem>('/ai/providers', { body: payload }),
  updateProvider: (id: number, payload: Record<string, unknown>) =>
    api<AiProviderItem>(`/ai/providers/${id}`, { method: 'PATCH', body: payload }),
  removeProvider: (id: number) => api<{ ok: boolean }>(`/ai/providers/${id}`, { method: 'DELETE' }),
  testProvider: (id: number) => api<AiProviderTest>(`/ai/providers/${id}/test`, { method: 'POST', body: {} }),
  testProviderPayload: (payload: { base_url: string; api_key?: string; provider_id?: number | null }) =>
    api<AiProviderTest>('/ai/providers/test', { body: payload }),
  conversations: (q?: string) => api<AiConversationItem[]>('/ai/conversations' + (q ? `?q=${encodeURIComponent(q)}` : '')),
  createConversation: (payload: { title?: string } = {}) => api<AiConversationItem>('/ai/conversations', { body: payload }),
  conversation: (id: number) => api<AiConversationDetail>(`/ai/conversations/${id}`),
  updateConversation: (id: number, payload: Record<string, unknown>) =>
    api<AiConversationItem>(`/ai/conversations/${id}`, { method: 'PATCH', body: payload }),
  removeConversation: (id: number) => api<{ ok: boolean }>(`/ai/conversations/${id}`, { method: 'DELETE' }),
  forkConversation: (id: number, payload: { up_to_message_id?: number | null; title?: string }) =>
    api<AiConversationItem>(`/ai/conversations/${id}/fork`, { body: payload }),
  compactConversation: (id: number) => api<AiConversationDetail>(`/ai/conversations/${id}/compact`, { method: 'POST', body: {} }),
  exportUrl: (id: number, format: 'md' | 'json' = 'md') =>
    `/api/v1/ai/conversations/${id}/export${format === 'json' ? '?format=json' : ''}`,
  commandGenerate: (payload: Record<string, unknown>) =>
    api<AiCommandResult>('/ai/command-generate', { body: payload }),
};
