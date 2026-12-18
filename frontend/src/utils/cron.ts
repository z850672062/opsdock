export interface CronFields {
  minute: Set<number>;
  hour: Set<number>;
  dom: Set<number>;
  month: Set<number>;
  dow: Set<number>;
}

function parseField(expr: string, min: number, max: number): Set<number> | null {
  const out = new Set<number>();
  for (const raw of expr.split(',')) {
    const p = raw.trim();
    if (!p) return null;
    let step = 1;
    let range = p;
    const slash = p.indexOf('/');
    if (slash >= 0) {
      range = p.slice(0, slash);
      step = Number(p.slice(slash + 1));
      if (!Number.isInteger(step) || step < 1) return null;
    }
    let start: number;
    let end: number;
    if (range === '*') {
      start = min;
      end = max;
    } else if (range.includes('-')) {
      const parts = range.split('-');
      if (parts.length !== 2) return null;
      start = Number(parts[0]);
      end = Number(parts[1]);
      if (!Number.isInteger(start) || !Number.isInteger(end)) return null;
    } else {
      const v = Number(range);
      if (!Number.isInteger(v)) return null;
      start = v;
      end = slash >= 0 ? max : v;
    }
    if (start < min || end > max || start > end) return null;
    for (let v = start; v <= end; v += step) out.add(v);
  }
  return out.size ? out : null;
}

export function parseCron(expr: string): { fields: CronFields | null; error: string | null } {
  const parts = (expr || '').trim().split(/\s+/).filter(Boolean);
  if (parts.length !== 5) return { fields: null, error: '需要 5 个字段：分 时 日 月 周（例如 */5 * * * *）' };
  const minute = parseField(parts[0], 0, 59);
  const hour = parseField(parts[1], 0, 23);
  const dom = parseField(parts[2], 1, 31);
  const month = parseField(parts[3], 1, 12);
  const dow = parseField(parts[4], 0, 7);
  if (!minute || !hour || !dom || !month || !dow) {
    return { fields: null, error: '格式无效。范围：分 0-59 · 时 0-23 · 日 1-31 · 月 1-12 · 周 0-7（0 和 7 均表示周日）' };
  }
  if (dow.has(7)) {
    dow.delete(7);
    dow.add(0);
  }
  return { fields: { minute, hour, dom, month, dow }, error: null };
}

const DOW = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

export function describeCron(f: CronFields): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  const all = (s: Set<number>, min: number, max: number) => s.size === max - min + 1;
  const list = (s: Set<number>) => [...s].sort((a, b) => a - b).join(',');
  const allMin = all(f.minute, 0, 59);
  const allHour = all(f.hour, 0, 23);
  const allDom = all(f.dom, 1, 31);
  const allMonth = all(f.month, 1, 12);
  const allDow = all(f.dow, 0, 6);
  let time: string;
  if (allMin && allHour) time = '每分钟';
  else if (allMin) time = `每小时的第 ${list(f.minute)} 分`;
  else if (allHour) time = `每小时的 ${list(f.minute)} 分`;
  else if (f.minute.size === 1 && f.hour.size === 1) time = `${pad([...f.hour][0])}:${pad([...f.minute][0])}`;
  else time = `时 ${list(f.hour)} 分的 ${list(f.minute)} 分`;
  const when: string[] = [];
  if (!allMonth) when.push(`${list(f.month)} 月`);
  if (!allDom) when.push(`${list(f.dom)} 日`);
  if (!allDow) when.push([...f.dow].sort((a, b) => a - b).map((d) => DOW[d]).join('、'));
  if (!when.length) return allMin && allHour ? '每分钟执行' : `每天 ${time}`;
  return `${when.join(' ')} ${time}`;
}

export function nextRuns(f: CronFields, count = 5, from = new Date()): Date[] {
  const out: Date[] = [];
  const d = new Date(from.getTime());
  d.setSeconds(0, 0);
  d.setMinutes(d.getMinutes() + 1);
  const limit = 600000; // ~ 416 天（分钟粒度上限）
  for (let i = 0; i < limit && out.length < count; i++) {
    if (
      f.month.has(d.getMonth() + 1) &&
      f.dom.has(d.getDate()) &&
      f.dow.has(d.getDay()) &&
      f.hour.has(d.getHours()) &&
      f.minute.has(d.getMinutes())
    ) {
      out.push(new Date(d.getTime()));
    }
    d.setMinutes(d.getMinutes() + 1);
  }
  return out;
}
