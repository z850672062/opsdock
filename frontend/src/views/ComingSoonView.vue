<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>{{ info.title }}</h2>
        <p class="page-sub">{{ info.desc }}</p>
      </div>
    </div>
    <div class="card-surface pad soon-card">
      <div class="soon-badge">{{ info.stage }} 里程碑</div>
      <h3>该模块按 PRD 的计划在后续里程碑交付</h3>
      <ul class="soon-list">
        <li v-for="f in info.features" :key="f">{{ f }}</li>
      </ul>
      <p class="muted">当前版本先完成了 M1（基座与导航 + 工具箱）。后续按 M2 命令生成器 → M3 拓扑 → M4 巡检 → M5 AI 助手的顺序推进。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';

const route = useRoute();
const map: Record<string, { title: string; stage: string; desc: string; features: string[] }> = {
  commands: {
    title: '命令生成器',
    stage: 'M2',
    desc: '选模板 → 填参数 → 生成带注释配置，支持 AI 兜底生成。',
    features: ['华为 / H3C / Cisco / 锐捷 模板库', '参数表单与端口列表辅助', '带注释讲解版 / 纯命令版切换与复制', '自定义模板、历史记录与 AI 兜底生成'],
  },
  topology: {
    title: '网络拓扑',
    stage: 'M3',
    desc: '拖拽画拓扑、巡检状态叠加、联动生成配置。',
    features: ['拖拽画布与节点 / 连线属性', '多拓扑管理与 JSON 导入导出', '巡检状态叠加与节点快捷操作', '拓扑 → 生成配置联动'],
  },
  inspection: {
    title: '一键巡检',
    stage: 'M4',
    desc: 'URL / 端口 / SSH 服务器 / SNMP 网络设备巡检与报告导出。',
    features: ['目标与凭据管理（加密存储）', '一键巡检与定时任务', 'HTML / Excel 报告导出', '巡检结果回写链接状态灯'],
  },
  ai: {
    title: 'AI 助手',
    stage: 'M5',
    desc: '接入 OpenAI 兼容大模型：AI 给方案 → 你确认 → 执行 → 记审计。',
    features: ['OpenAI 兼容 Provider 配置（OpenCode 订阅等）', '工具调用与只读查询', '写操作确认卡片与审计日志', '命令兜底生成'],
  },
};

const info = computed(
  () => map[String(route.name)] || { title: '即将推出', stage: '—', desc: '', features: [] },
);
</script>

<style scoped>
.pad { padding: 24px; max-width: 760px; }
.soon-card h3 { margin: 10px 0 12px; font-size: 16px; }
.soon-badge {
  display: inline-block; font-size: 12px; font-weight: 600; color: var(--od-primary);
  background: rgba(47, 111, 237, .10); padding: 3px 10px; border-radius: 999px;
}
.soon-list { margin: 0 0 16px; padding-left: 20px; line-height: 2; font-size: 14px; }
</style>
