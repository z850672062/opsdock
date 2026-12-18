function n(id: string, type: string, name: string, x: number, y: number, extra: Record<string, any> = {}) {
  return { id, type, name, vendor: '', model: '', mgmt_ip: '', link_id: null, tags: [] as string[], notes: '', x, y, ...extra };
}

function e(id: string, source: string, target: string, extra: Record<string, any> = {}) {
  return {
    id, source, target, source_port: '', target_port: '', bandwidth: '', description: '', label: '',
    agg_group: '', color: '', dashed: false, width: 1.6, ...extra,
  };
}

export function sampleCampus() {
  return {
    version: 1,
    nodes: [
      n('n_cloud', 'cloud', '互联网 / 专线', 520, 30),
      n('n_fw', 'firewall', '出口防火墙', 520, 140, { vendor: 'huawei', model: 'USG6000', mgmt_ip: '10.0.0.254', tags: ['边界'] }),
      n('n_core1', 'switch', '核心交换机 A', 360, 260, { vendor: 'huawei', model: 'S5735', mgmt_ip: '10.0.0.1', tags: ['核心层'] }),
      n('n_core2', 'switch', '核心交换机 B', 680, 260, { vendor: 'huawei', model: 'S5735', mgmt_ip: '10.0.0.2', tags: ['核心层'] }),
      n('n_agg1', 'switch', '汇聚交换机（办公）', 260, 380, { vendor: 'huawei', model: 'S5735', mgmt_ip: '10.0.0.11', tags: ['汇聚层'] }),
      n('n_agg2', 'switch', '汇聚交换机（服务器）', 780, 380, { vendor: 'h3c', model: 'S5130', mgmt_ip: '10.0.0.12', tags: ['汇聚层'] }),
      n('n_acc1', 'switch', '接入交换机 1F', 150, 500, { vendor: 'huawei', model: 'S5735', mgmt_ip: '10.0.0.21' }),
      n('n_acc2', 'switch', '接入交换机 2F', 370, 500, { vendor: 'huawei', model: 'S5735', mgmt_ip: '10.0.0.22' }),
      n('n_acc3', 'switch', '接入交换机 3F', 680, 500, { vendor: 'h3c', model: 'S5130', mgmt_ip: '10.0.0.23' }),
      n('n_srv', 'server', '业务服务器', 900, 500, { mgmt_ip: '10.0.10.10', tags: ['服务器区'] }),
    ],
    edges: [
      e('e_cloud_fw', 'n_cloud', 'n_fw', { label: '出口链路', bandwidth: '1G', source_port: 'G0/0/1', target_port: 'GE0/0/0' }),
      e('e_fw_core1', 'n_fw', 'n_core1', { source_port: 'GE0/0/1', target_port: 'GE0/0/1', bandwidth: '1G' }),
      e('e_fw_core2', 'n_fw', 'n_core2', { source_port: 'GE0/0/2', target_port: 'GE0/0/1', bandwidth: '1G' }),
      e('e_core_peer', 'n_core1', 'n_core2', { label: '互联', source_port: 'GE0/0/48', target_port: 'GE0/0/48', bandwidth: '10G' }),
      e('e_core1_agg1', 'n_core1', 'n_agg1', { source_port: 'GE0/0/2', target_port: 'GE0/0/49', bandwidth: '10G' }),
      e('e_core2_agg2', 'n_core2', 'n_agg2', { source_port: 'GE0/0/2', target_port: 'GE0/0/49', bandwidth: '10G' }),
      e('e_agg1_acc1', 'n_agg1', 'n_acc1', { source_port: 'GE0/0/1', target_port: 'GE0/0/49' }),
      e('e_agg1_acc2', 'n_agg1', 'n_acc2', { source_port: 'GE0/0/2', target_port: 'GE0/0/49' }),
      e('e_agg2_acc3', 'n_agg2', 'n_acc3', { source_port: 'GE0/0/1', target_port: 'GE0/0/49' }),
      e('e_agg2_srv', 'n_agg2', 'n_srv', { source_port: 'GE0/0/2', target_port: 'eth0', label: '服务器上联' }),
    ],
  };
}

export function sampleDc() {
  return {
    version: 1,
    nodes: [
      n('d_cloud', 'cloud', '云 / 外部网络', 360, 40),
      n('d_fw', 'firewall', '边界防火墙', 360, 150, { vendor: 'cisco', model: 'FPR', mgmt_ip: '172.16.0.254' }),
      n('d_core', 'switch', '核心交换机', 360, 270, { vendor: 'cisco', model: 'C9300', mgmt_ip: '172.16.0.1', tags: ['核心'] }),
      n('d_tor', 'switch', 'TOR 接入交换机', 360, 390, { vendor: 'ruijie', model: 'RG-S5750', mgmt_ip: '172.16.0.2', tags: ['接入'] }),
      n('d_srv', 'server', '数据库服务器', 600, 390, { mgmt_ip: '172.16.10.10' }),
      n('d_term', 'terminal', '管理终端', 120, 390),
      n('d_cam', 'camera', '监控摄像头', 600, 500, { mgmt_ip: '172.16.10.21', tags: ['安防'] }),
      n('d_phone', 'phone', 'IP 电话', 120, 500, { mgmt_ip: '172.16.10.31' }),
    ],
    edges: [
      e('de1', 'd_cloud', 'd_fw', { source_port: 'eth0', target_port: 'GE0/0', bandwidth: '1G' }),
      e('de2', 'd_fw', 'd_core', { source_port: 'GE0/1', target_port: 'Gi1/0/1', bandwidth: '1G' }),
      e('de3', 'd_core', 'd_tor', { source_port: 'Gi1/0/2', target_port: 'Gi0/1', bandwidth: '10G' }),
      e('de4', 'd_tor', 'd_srv', { source_port: 'Gi0/2', target_port: 'eth0' }),
      e('de5', 'd_tor', 'd_term', { source_port: 'Gi0/3', target_port: 'eth0' }),
      e('de6', 'd_tor', 'd_cam', { source_port: 'Gi0/4', target_port: 'eth0', label: 'PoE' }),
      e('de7', 'd_tor', 'd_phone', { source_port: 'Gi0/5', target_port: 'eth0', label: 'PoE' }),
    ],
  };
}
