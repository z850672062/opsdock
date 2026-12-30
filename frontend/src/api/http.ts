export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  form?: FormData;
  query?: Record<string, unknown>;
  /** 可选超时（毫秒）；超时抛出 ApiError(NETWORK_ERROR) */
  timeoutMs?: number;
}

export function buildQuery(query?: Record<string, unknown>): string {
  if (!query) return '';
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue;
    qs.set(key, String(value));
  }
  const s = qs.toString();
  return s ? `?${s}` : '';
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const url = '/api/v1' + path + buildQuery(opts.query);
  const method = opts.method ?? (opts.body !== undefined || opts.form ? 'POST' : 'GET');
  const init: RequestInit = { method, credentials: 'include', headers: {} };
  if (opts.form) {
    init.body = opts.form;
  } else if (opts.body !== undefined) {
    (init.headers as Record<string, string>)['Content-Type'] = 'application/json';
    init.body = JSON.stringify(opts.body);
  }

  let resp: Response;
  let timer: ReturnType<typeof setTimeout> | null = null;
  if (opts.timeoutMs && opts.timeoutMs > 0) {
    const ctrl = new AbortController();
    init.signal = ctrl.signal;
    timer = setTimeout(() => ctrl.abort(), opts.timeoutMs);
  }
  try {
    resp = await fetch(url, init);
  } catch (e: any) {
    if (e?.name === 'AbortError') {
      throw new ApiError(0, 'TIMEOUT', '请求超时，请稍后重试');
    }
    throw new ApiError(0, 'NETWORK_ERROR', '网络错误，无法连接服务');
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (resp.status === 401 && !path.startsWith('/auth/')) {
    window.dispatchEvent(new CustomEvent('opsdock:unauthorized'));
  }

  const contentType = resp.headers.get('content-type') || '';
  let data: any = null;
  if (contentType.includes('application/json')) {
    data = await resp.json().catch(() => null);
  }

  if (!resp.ok) {
    const err = data?.error;
    throw new ApiError(resp.status, err?.code || `HTTP_${resp.status}`, err?.message || `请求失败（${resp.status}）`);
  }
  return data as T;
}
