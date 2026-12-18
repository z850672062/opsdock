export interface NodeTypeMeta {
  value: string;
  label: string;
  short: string;
  color: string;
}

export const NODE_TYPES: NodeTypeMeta[] = [
  { value: 'router', label: '路由器', short: '路', color: '#e0533d' },
  { value: 'switch', label: '交换机', short: '交', color: '#2f6fed' },
  { value: 'firewall', label: '防火墙', short: '防', color: '#d97706' },
  { value: 'server', label: '服务器', short: '服', color: '#7c3aed' },
  { value: 'storage', label: '存储/NAS', short: '存', color: '#0d9488' },
  { value: 'terminal', label: '终端', short: '端', color: '#0891b2' },
  { value: 'ap', label: '无线 AP', short: 'AP', color: '#16a34a' },
  { value: 'phone', label: 'IP 电话', short: '话', color: '#db2777' },
  { value: 'camera', label: '摄像头', short: '摄', color: '#334155' },
  { value: 'printer', label: '打印机', short: '印', color: '#6b7280' },
  { value: 'ups', label: 'UPS 电源', short: '电', color: '#ca8a04' },
  { value: 'cloud', label: '云/互联网', short: '云', color: '#64748b' },
  { value: 'custom', label: '自定义', short: '设', color: '#475569' },
];

export function nodeTypeMeta(type: string): NodeTypeMeta {
  return NODE_TYPES.find((t) => t.value === type) || NODE_TYPES[NODE_TYPES.length - 1];
}

export const NODE_VENDOR_OPTIONS = [
  { label: '未指定', value: '' },
  { label: '华为', value: 'huawei' },
  { label: 'H3C', value: 'h3c' },
  { label: 'Cisco', value: 'cisco' },
  { label: '锐捷', value: 'ruijie' },
  { label: '其他', value: 'other' },
];

export const EDGE_COLOR_OPTIONS = [
  { label: '默认', value: '' },
  { label: '蓝', value: '#2f6fed' },
  { label: '绿', value: '#18a058' },
  { label: '橙', value: '#f0a020' },
  { label: '红', value: '#d03050' },
  { label: '紫', value: '#7c3aed' },
];

export const EDGE_WIDTH_OPTIONS = [
  { label: '细', value: 1.2 },
  { label: '标准', value: 1.6 },
  { label: '粗', value: 2.6 },
  { label: '特粗', value: 3.6 },
];

export const STATUS_OVERLAY_COLORS: Record<string, string> = {
  ok: '#18a058',
  warn: '#f0a020',
  fail: '#d03050',
  unknown: '#9ca3af',
};
