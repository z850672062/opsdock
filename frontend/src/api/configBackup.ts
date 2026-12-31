import { ApiError, api } from './http';

export type BackupProtocol = 'ssh' | 'upload';
export type BackupKeyType = 'ed25519' | 'rsa';
export type BackupRunStatus = 'queued' | 'running' | 'success' | 'partial' | 'failed';
export type BackupItemStatus = 'queued' | 'running' | 'success' | 'unchanged' | 'failed';

export interface BackupGroup {
  id: number;
  name: string;
  description: string;
  device_count: number;
  created_at: string;
}

export interface BackupDevice {
  id: number;
  name: string;
  protocol: BackupProtocol;
  vendor: string;
  device_type: string;
  model: string;
  host: string;
  port: number;
  credential_id: number | null;
  credential_name: string;
  credential_type: string;
  group_id: number | null;
  group_name: string;
  enabled: boolean;
  notes: string;
  source_topology_id: number | null;
  last_checked_at: string | null;
  last_success_at: string | null;
  last_status: string;
  last_error: string;
  snapshot_count: number;
  latest_snapshot_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackupSnapshot {
  id: number;
  device_id: number;
  device_name: string;
  original_name: string;
  sha256: string;
  size_bytes: number;
  source: string;
  run_id: number | null;
  created_at: string;
}

export interface BackupRunItem {
  id: number;
  run_id: number;
  device_id: number | null;
  device_name: string;
  protocol: string;
  status: BackupItemStatus;
  snapshot_id: number | null;
  message: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface BackupRun {
  id: number;
  trigger_type: string;
  status: BackupRunStatus;
  total: number;
  success_count: number;
  unchanged_count: number;
  failure_count: number;
  operator_id: number | null;
  operator_name: string;
  started_at: string;
  finished_at: string | null;
  items: BackupRunItem[];
}

export interface BackupUploadResult {
  run_id: number;
  item: BackupRunItem;
  snapshot: BackupSnapshot | null;
  changed: boolean;
}

export interface BackupImportSkipped {
  node_id: string;
  name: string;
  reason: string;
}

export interface BackupImportResult {
  created: BackupDevice[];
  skipped: BackupImportSkipped[];
  total: number;
}

export interface BackupSshKey {
  credential_id: number;
  name: string;
  username: string;
  key_type: string;
  public_key: string;
  fingerprint: string;
  created_at: string;
}

export interface BackupOverview {
  devices_total: number;
  devices_enabled: number;
  ssh_total: number;
  upload_total: number;
  groups_total: number;
  snapshots_total: number;
  storage_bytes: number;
  last_run: BackupRun | null;
}

export interface BackupDevicePayload {
  name: string;
  protocol: BackupProtocol;
  vendor: string;
  device_type: string;
  model: string;
  host: string;
  port: number;
  credential_id: number | null;
  group_id: number | null;
  enabled: boolean;
  notes: string;
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const star = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(header);
  if (star && star[1]) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ''));
    } catch {
      /* ignore */
    }
  }
  const plain = /filename\s*=\s*"([^"]+)"/i.exec(header) || /filename\s*=\s*([^;]+)/i.exec(header);
  return plain && plain[1] ? plain[1].trim() : fallback;
}

async function downloadFile(path: string, fallbackName: string): Promise<void> {
  let resp: Response;
  try {
    resp = await fetch('/api/v1' + path, { credentials: 'include' });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', '网络错误，无法连接服务');
  }
  if (!resp.ok) {
    let code = `HTTP_${resp.status}`;
    let msg = `下载失败（${resp.status}）`;
    try {
      const data = await resp.json();
      if (data?.error?.code) code = data.error.code;
      if (data?.error?.message) msg = data.error.message;
    } catch {
      /* not json */
    }
    throw new ApiError(resp.status, code, msg);
  }
  const blob = await resp.blob();
  const filename = filenameFromDisposition(resp.headers.get('content-disposition'), fallbackName);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

export const configBackupApi = {
  overview: () => api<BackupOverview>('/config-backups/overview'),

  groups: () => api<BackupGroup[]>('/config-backups/groups'),
  createGroup: (payload: { name: string; description: string }) =>
    api<BackupGroup>('/config-backups/groups', { body: payload }),
  updateGroup: (id: number, payload: { name?: string; description?: string }) =>
    api<BackupGroup>(`/config-backups/groups/${id}`, { method: 'PATCH', body: payload }),
  removeGroup: (id: number) => api<{ ok: boolean }>(`/config-backups/groups/${id}`, { method: 'DELETE' }),

  devices: () => api<BackupDevice[]>('/config-backups/devices'),
  createDevice: (payload: BackupDevicePayload) =>
    api<BackupDevice>('/config-backups/devices', { body: payload }),
  updateDevice: (id: number, payload: Partial<BackupDevicePayload>) =>
    api<BackupDevice>(`/config-backups/devices/${id}`, { method: 'PATCH', body: payload }),
  removeDevice: (id: number) => api<{ ok: boolean }>(`/config-backups/devices/${id}`, { method: 'DELETE' }),

  sshKeys: () => api<BackupSshKey[]>('/config-backups/ssh-keys'),
  generateSshKey: (payload: { name: string; username: string; key_type: BackupKeyType }) =>
    api<BackupSshKey>('/config-backups/ssh-keys', { body: payload }),

  importTopology: (payload: { topology_id: number; node_ids: string[]; group_id: number | null }) =>
    api<BackupImportResult>('/config-backups/import-topology', { body: payload }),

  startRun: (payload: { device_ids?: number[]; group_ids?: number[] }) =>
    api<BackupRun>('/config-backups/runs', { body: payload }),
  runs: (limit = 50) => api<BackupRun[]>('/config-backups/runs', { query: { limit } }),
  run: (id: number) => api<BackupRun>(`/config-backups/runs/${id}`),

  snapshots: (deviceId: number) => api<BackupSnapshot[]>(`/config-backups/devices/${deviceId}/snapshots`),
  uploadConfig: (deviceId: number, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api<BackupUploadResult>(`/config-backups/devices/${deviceId}/upload`, { form });
  },

  downloadSnapshot: (snapshot: BackupSnapshot) => {
    const when = (snapshot.created_at || '').replace(/[-:T]/g, '').slice(0, 14) || 'snapshot';
    const name = `${snapshot.device_name || 'device'}-${when}.cfg`;
    return downloadFile(`/config-backups/snapshots/${snapshot.id}/download`, name);
  },
  exportZip: () => downloadFile('/config-backups/export', 'opsdock-config-backups.zip'),
};
