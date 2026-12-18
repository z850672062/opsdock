export interface VendorMeta {
  value: string;
  label: string;
  tag: 'error' | 'warning' | 'info' | 'success' | 'default';
}

export const VENDORS: VendorMeta[] = [
  { value: 'huawei', label: '华为', tag: 'error' },
  { value: 'h3c', label: 'H3C', tag: 'warning' },
  { value: 'cisco', label: 'Cisco', tag: 'info' },
  { value: 'ruijie', label: '锐捷', tag: 'success' },
];

export const VENDOR_LABELS: Record<string, string> = {
  huawei: '华为',
  h3c: 'H3C',
  cisco: 'Cisco',
  ruijie: '锐捷',
};

export function vendorLabel(v: string): string {
  return VENDOR_LABELS[v] || v;
}

export function vendorTagType(v: string): 'error' | 'warning' | 'info' | 'success' | 'default' {
  return VENDORS.find((x) => x.value === v)?.tag || 'default';
}

export const CATEGORIES = [
  { value: 'vlan', label: 'VLAN' },
  { value: 'interface', label: '接口' },
  { value: 'aggregation', label: '链路聚合' },
  { value: 'routing', label: '路由' },
  { value: 'ops', label: '查看与保存' },
  { value: 'security', label: '安全' },
  { value: 'other', label: '其他' },
];

export function categoryLabel(c: string): string {
  return CATEGORIES.find((x) => x.value === c)?.label || c || '其他';
}

export function riskLabel(r: string): string {
  return r === 'high' ? '高风险' : r === 'medium' ? '中风险' : '低风险';
}

export function riskTagType(r: string): 'success' | 'warning' | 'error' | 'default' {
  return r === 'high' ? 'error' : r === 'medium' ? 'warning' : 'success';
}
