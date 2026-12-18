<template>
  <div class="tool-form">
    <n-input v-model:value="q" placeholder="搜索端口 / 服务名 / 说明，如 3306、ssh、prometheus" clearable />
    <div class="overflow-x">
      <table class="mini-table">
        <thead><tr><th>端口</th><th>协议</th><th>服务</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.port + row.service">
            <td class="mono">{{ row.port }}</td><td class="mono">{{ row.proto }}</td><td>{{ row.service }}</td><td class="muted">{{ row.desc }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="!filtered.length" class="muted" style="padding: 12px 0">没有匹配的端口</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';

interface PortRow { port: string; proto: string; service: string; desc: string }

const rows: PortRow[] = [
  { port: '20, 21', proto: 'TCP', service: 'FTP', desc: '文件传输协议（20 数据 / 21 控制）' },
  { port: '22', proto: 'TCP', service: 'SSH', desc: '加密远程登录 / SFTP / SCP' },
  { port: '23', proto: 'TCP', service: 'Telnet', desc: '明文远程登录（不安全）' },
  { port: '25', proto: 'TCP', service: 'SMTP', desc: '邮件发送' },
  { port: '53', proto: 'UDP/TCP', service: 'DNS', desc: '域名解析（TCP 用于大响应 / 区域传送）' },
  { port: '67, 68', proto: 'UDP', service: 'DHCP', desc: 'DHCP 服务器（67）/ 客户端（68）' },
  { port: '69', proto: 'UDP', service: 'TFTP', desc: '简单文件传输（网络设备镜像 / 配置）' },
  { port: '80', proto: 'TCP', service: 'HTTP', desc: 'Web 服务' },
  { port: '110', proto: 'TCP', service: 'POP3', desc: '邮件接收' },
  { port: '123', proto: 'UDP', service: 'NTP', desc: '时间同步' },
  { port: '137-139, 445', proto: 'TCP/UDP', service: 'NetBIOS / SMB', desc: 'Windows 文件共享' },
  { port: '143', proto: 'TCP', service: 'IMAP', desc: '邮件接收' },
  { port: '161, 162', proto: 'UDP', service: 'SNMP', desc: 'SNMP 查询（161）/ Trap（162）' },
  { port: '179', proto: 'TCP', service: 'BGP', desc: '边界网关协议' },
  { port: '389', proto: 'TCP/UDP', service: 'LDAP', desc: '目录服务' },
  { port: '443', proto: 'TCP', service: 'HTTPS', desc: '加密 Web 服务' },
  { port: '465', proto: 'TCP', service: 'SMTPS', desc: '加密 SMTP' },
  { port: '500, 4500', proto: 'UDP', service: 'IPsec / IKE', desc: 'IKE（500）/ NAT-T（4500）' },
  { port: '514', proto: 'UDP', service: 'Syslog', desc: '日志采集（部分实现用 TCP 514）' },
  { port: '587', proto: 'TCP', service: 'SMTP Submission', desc: '邮件提交' },
  { port: '636', proto: 'TCP', service: 'LDAPS', desc: '加密目录服务' },
  { port: '873', proto: 'TCP', service: 'rsync', desc: '文件同步' },
  { port: '993, 995', proto: 'TCP', service: 'IMAPS / POP3S', desc: '加密邮件接收' },
  { port: '1194', proto: 'UDP/TCP', service: 'OpenVPN', desc: 'VPN' },
  { port: '1433', proto: 'TCP', service: 'SQL Server', desc: 'Microsoft SQL Server' },
  { port: '1521', proto: 'TCP', service: 'Oracle', desc: 'Oracle 数据库监听' },
  { port: '1701', proto: 'UDP', service: 'L2TP', desc: 'VPN' },
  { port: '1723', proto: 'TCP', service: 'PPTP', desc: 'VPN（已不推荐）' },
  { port: '2049', proto: 'TCP/UDP', service: 'NFS', desc: '网络文件系统' },
  { port: '2181', proto: 'TCP', service: 'ZooKeeper', desc: '客户端连接端口' },
  { port: '2375, 2376', proto: 'TCP', service: 'Docker API', desc: 'Docker 守护进程（2376 为 TLS）' },
  { port: '3000', proto: 'TCP', service: 'Grafana', desc: 'Grafana 默认端口 / Node 应用常用' },
  { port: '3128', proto: 'TCP', service: 'Squid', desc: 'HTTP 代理' },
  { port: '3306', proto: 'TCP', service: 'MySQL / MariaDB', desc: '数据库' },
  { port: '3389', proto: 'TCP', service: 'RDP', desc: 'Windows 远程桌面' },
  { port: '5000', proto: 'TCP', service: 'Docker Registry / Flask', desc: '常用应用端口' },
  { port: '5432', proto: 'TCP', service: 'PostgreSQL', desc: '数据库' },
  { port: '5672', proto: 'TCP', service: 'AMQP', desc: 'RabbitMQ 等消息队列' },
  { port: '5900', proto: 'TCP', service: 'VNC', desc: '远程桌面' },
  { port: '6379', proto: 'TCP', service: 'Redis', desc: '缓存 / 键值数据库' },
  { port: '6443', proto: 'TCP', service: 'Kubernetes API Server', desc: 'K8s 控制面' },
  { port: '8080', proto: 'TCP', service: 'HTTP Alt / Tomcat', desc: '备用 Web 端口' },
  { port: '8443', proto: 'TCP', service: 'HTTPS Alt', desc: '备用 HTTPS 端口' },
  { port: '8888', proto: 'TCP', service: 'Jupyter / HTTP Alt', desc: '常用应用端口' },
  { port: '9090', proto: 'TCP', service: 'Prometheus', desc: 'Prometheus 默认端口' },
  { port: '9092', proto: 'TCP', service: 'Kafka', desc: 'Kafka Broker' },
  { port: '9200, 9300', proto: 'TCP', service: 'Elasticsearch', desc: 'HTTP（9200）/ 节点传输（9300）' },
  { port: '9418', proto: 'TCP', service: 'Git', desc: 'Git 原生协议' },
  { port: '10250', proto: 'TCP', service: 'Kubelet API', desc: 'K8s 节点代理' },
  { port: '11211', proto: 'TCP/UDP', service: 'Memcached', desc: '内存缓存' },
  { port: '27017', proto: 'TCP', service: 'MongoDB', desc: '数据库' },
  { port: '4789', proto: 'UDP', service: 'VXLAN', desc: 'Overlay 网络（Flannel / NSX 等）' },
];

const q = ref('');
const filtered = computed(() => {
  const needle = q.value.trim().toLowerCase();
  if (!needle) return rows;
  return rows.filter((r) => `${r.port} ${r.proto} ${r.service} ${r.desc}`.toLowerCase().includes(needle));
});
</script>

<style scoped>
.overflow-x { overflow-x: auto; max-height: 480px; overflow-y: auto; }
.mini-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.mini-table th, .mini-table td { border-bottom: 1px solid var(--od-border); padding: 6px 8px; text-align: left; }
.mini-table th { position: sticky; top: 0; background: var(--od-card, #fff); }
</style>
