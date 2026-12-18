import type { Component } from 'vue';
import SubnetTool from './SubnetTool.vue';
import BaseTool from './BaseTool.vue';
import NetQueryTool from './NetQueryTool.vue';
import JsonTool from './JsonTool.vue';
import DiffTool from './DiffTool.vue';
import CodecTool from './CodecTool.vue';
import TimestampTool from './TimestampTool.vue';
import RegexTool from './RegexTool.vue';
import HashTool from './HashTool.vue';
import JwtTool from './JwtTool.vue';
import GeneratorTool from './GeneratorTool.vue';
import CronTool from './CronTool.vue';
import PortsRefTool from './PortsRefTool.vue';

export interface ToolDef {
  key: string;
  label: string;
  desc: string;
  component: Component;
}

export interface ToolGroup {
  label: string;
  items: ToolDef[];
}

export const toolGroups: ToolGroup[] = [
  {
    label: '网络计算',
    items: [
      { key: 'subnet', label: '子网 / CIDR 计算', desc: 'CIDR 换算与 VLSM 子网划分（纯浏览器本地计算）', component: SubnetTool },
      { key: 'base', label: '进制转换', desc: '二 / 十 / 十六进制互转，掩码长度与点分十进制互转', component: BaseTool },
    ],
  },
  {
    label: '网络查询',
    items: [
      { key: 'netquery', label: 'DNS / 端口 / 证书 / HTTP', desc: '由 OpsDock 后端发起：DNS 解析、TCP 端口连通性、SSL 证书查看、HTTP 响应头检查', component: NetQueryTool },
    ],
  },
  {
    label: '编解码 / 格式',
    items: [
      { key: 'json', label: 'JSON 格式化', desc: '格式化、压缩与语法校验', component: JsonTool },
      { key: 'diff', label: '文本 Diff', desc: '对比两段文本的差异', component: DiffTool },
      { key: 'codec', label: 'Base64 / URL 编解码', desc: 'Base64 与 URL 编码解码（UTF-8）', component: CodecTool },
      { key: 'timestamp', label: '时间戳转换', desc: 'Unix 时间戳与日期时间互转', component: TimestampTool },
      { key: 'regex', label: '正则测试', desc: '实时查看匹配结果与分组', component: RegexTool },
      { key: 'hash', label: 'Hash 计算', desc: 'MD5 / SHA-1 / SHA-256', component: HashTool },
      { key: 'jwt', label: 'JWT 解析', desc: '解码 Header / Payload 与过期时间（不验签）', component: JwtTool },
      { key: 'generator', label: 'UUID / 随机密码', desc: '生成 UUID 与随机强密码', component: GeneratorTool },
    ],
  },
  {
    label: '运维速查',
    items: [
      { key: 'cron', label: 'Cron 表达式', desc: '解析 Cron 表达式并预测下次执行时间', component: CronTool },
      { key: 'ports', label: '常用端口速查', desc: '常见服务默认端口速查表', component: PortsRefTool },
    ],
  },
];

export const allTools: ToolDef[] = toolGroups.flatMap((g) => g.items);
