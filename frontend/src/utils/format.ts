import type { LinkItem } from '../api';

export function parseServerDate(value?: string | null): Date | null {
  if (!value) return null;
  const hasZone = /[zZ]$|[+-]\d\d:?\d\d$/.test(value);
  const d = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function fmtDateTime(value?: string | null): string {
  const d = parseServerDate(value);
  if (!d) return '—';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export const STATUS_META: Record<string, { label: string; color: string }> = {
  ok: { label: '正常', color: '#18a058' },
  warn: { label: '警告', color: '#f0a020' },
  fail: { label: '失败', color: '#d03050' },
  unknown: { label: '未巡检', color: '#9ca3af' },
};

export function statusMeta(status: string | null | undefined) {
  return STATUS_META[status || 'unknown'] || STATUS_META.unknown;
}

/** Resolve which URL to open for a link given the current network mode. */
export function resolveHref(link: Pick<LinkItem, 'url' | 'url_internal' | 'url_external'>, netMode: 'internal' | 'external'): string {
  if (netMode === 'internal') return link.url_internal || link.url_external || link.url;
  return link.url_external || link.url_internal || link.url;
}

export function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(text).then(() => true).catch(() => fallbackCopy(text));
  }
  return Promise.resolve(fallbackCopy(text));
}

function fallbackCopy(text: string): boolean {
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

export function errorMessage(err: unknown): string {
  if (err && typeof err === 'object' && 'message' in err) return String((err as { message: unknown }).message);
  return String(err);
}
