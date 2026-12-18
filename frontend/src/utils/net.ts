export function ipToInt(ip: string): number | null {
  const parts = ip.trim().split('.');
  if (parts.length !== 4) return null;
  let n = 0;
  for (const p of parts) {
    if (!/^\d{1,3}$/.test(p)) return null;
    const v = Number(p);
    if (v > 255) return null;
    n = ((n << 8) | v) >>> 0;
  }
  return n >>> 0;
}

export function intToIp(n: number): string {
  n = n >>> 0;
  return [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255].join('.');
}

export function maskFromPrefix(prefix: number): number {
  if (prefix <= 0) return 0;
  if (prefix >= 32) return 0xffffffff;
  return (0xffffffff << (32 - prefix)) >>> 0;
}

export function prefixToMask(prefix: number): string {
  return intToIp(maskFromPrefix(prefix));
}

export function maskToPrefix(mask: string): number | null {
  const n = ipToInt(mask);
  if (n === null) return null;
  let prefix = 0;
  let seenZero = false;
  for (let i = 31; i >= 0; i--) {
    const bit = (n >>> i) & 1;
    if (bit === 1) {
      if (seenZero) return null;
      prefix++;
    } else {
      seenZero = true;
    }
  }
  return prefix;
}

export function toBinary(n: number): string {
  n = n >>> 0;
  return [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255]
    .map((oct) => oct.toString(2).padStart(8, '0'))
    .join('.');
}

export interface ParsedCidr {
  ip: number;
  prefix: number;
}

export function parseCidrInput(input: string): ParsedCidr | null {
  const s = (input || '').trim();
  if (!s) return null;
  const m = s.match(/^(\d{1,3}(?:\.\d{1,3}){3})\s*(?:\/| )\s*(\d{1,3}|\d{1,3}(?:\.\d{1,3}){3})$/);
  if (!m) return null;
  const ip = ipToInt(m[1]);
  if (ip === null) return null;
  let prefix: number | null;
  if (/^\d+$/.test(m[2])) {
    prefix = Number(m[2]);
    if (prefix < 0 || prefix > 32) return null;
  } else {
    prefix = maskToPrefix(m[2]);
  }
  if (prefix === null) return null;
  return { ip, prefix };
}

export interface SubnetInfo {
  inputIp: number;
  prefix: number;
  mask: string;
  wildcard: string;
  network: number;
  broadcast: number;
  firstUsable: number | null;
  lastUsable: number | null;
  hostCount: number;
  totalAddresses: number;
  networkCidr: string;
  binary: string;
}

export function subnetInfo(ip: number, prefix: number): SubnetInfo {
  const mask = maskFromPrefix(prefix);
  const wildcard = ~mask >>> 0;
  const network = (ip & mask) >>> 0;
  const broadcast = (network | wildcard) >>> 0;
  const totalAddresses = 2 ** (32 - prefix);
  let hostCount: number;
  let firstUsable: number | null;
  let lastUsable: number | null;
  if (prefix === 32) {
    hostCount = 1;
    firstUsable = network;
    lastUsable = network;
  } else if (prefix === 31) {
    hostCount = 2;
    firstUsable = network;
    lastUsable = broadcast;
  } else {
    hostCount = totalAddresses - 2;
    firstUsable = (network + 1) >>> 0;
    lastUsable = (broadcast - 1) >>> 0;
  }
  return {
    inputIp: ip,
    prefix,
    mask: intToIp(mask),
    wildcard: intToIp(wildcard),
    network,
    broadcast,
    firstUsable,
    lastUsable,
    hostCount,
    totalAddresses,
    networkCidr: `${intToIp(network)}/${prefix}`,
    binary: toBinary(network),
  };
}

export interface VlsmRow {
  index: number;
  need: number;
  prefix: number;
  network: string;
  cidr: string;
  firstUsable: string;
  lastUsable: string;
  broadcast: string;
  ok: boolean;
  message?: string;
}

function failedRow(index: number, need: number, message: string): VlsmRow {
  return { index, need, prefix: 0, network: '—', cidr: '—', firstUsable: '—', lastUsable: '—', broadcast: '—', ok: false, message };
}

export function vlsmSplit(
  baseInput: string,
  needs: number[],
): { rows: VlsmRow[]; error: string | null; remaining: { range: string; addresses: number } | null } {
  const base = parseCidrInput(baseInput);
  if (!base) return { rows: [], error: '基础网段格式无效，示例：192.168.10.0/24', remaining: null };
  const baseMask = maskFromPrefix(base.prefix);
  const baseNet = (base.ip & baseMask) >>> 0;
  const baseBroadcast = (baseNet | (~baseMask >>> 0)) >>> 0;
  const rows: VlsmRow[] = new Array(needs.length);
  let cursor = baseNet;
  let error: string | null = null;
  const order = needs.map((need, index) => ({ need, index })).sort((a, b) => b.need - a.need);

  for (const { need, index } of order) {
    if (error) {
      rows[index] = failedRow(index, need, '前面已分配失败');
      continue;
    }
    if (!Number.isFinite(need) || need < 1) {
      rows[index] = failedRow(index, need, '主机数必须 ≥ 1');
      error = '存在无效的主机数需求';
      continue;
    }
    let hostBits: number;
    if (need <= 2) {
      hostBits = 1;
    } else {
      hostBits = Math.ceil(Math.log2(need + 2));
    }
    const prefix = 32 - hostBits;
    if (prefix < base.prefix) {
      rows[index] = failedRow(index, need, '超过基础网段大小');
      error = '地址空间不足';
      continue;
    }
    const size = 2 ** hostBits;
    const rem = cursor % size;
    if (rem !== 0) cursor = cursor + (size - rem);
    const broadcast = cursor + size - 1;
    if (broadcast > baseBroadcast || broadcast > 0xffffffff) {
      rows[index] = failedRow(index, need, '地址空间不足');
      error = '地址空间不足';
      continue;
    }
    const info = subnetInfo(cursor, prefix);
    rows[index] = {
      index,
      need,
      prefix,
      network: intToIp(info.network),
      cidr: info.networkCidr,
      firstUsable: info.firstUsable !== null ? intToIp(info.firstUsable) : '—',
      lastUsable: info.lastUsable !== null ? intToIp(info.lastUsable) : '—',
      broadcast: intToIp(info.broadcast),
      ok: true,
    };
    cursor = (broadcast + 1) >>> 0;
  }

  let remaining: { range: string; addresses: number } | null = null;
  if (cursor <= baseBroadcast) {
    remaining = { range: `${intToIp(cursor)} ~ ${intToIp(baseBroadcast)}`, addresses: baseBroadcast - cursor + 1 };
  }
  return { rows, error, remaining };
}
