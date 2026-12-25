<template>
  <div class="page ai-page">
    <div class="page-head">
      <div>
        <h2>AI 助手</h2>
        <p class="page-sub">接入 OpenAI 兼容大模型（如 OpenCode 订阅）· AI 可调用系统工具查询数据；写操作需你点确认后执行并记审计</p>
      </div>
      <n-button @click="openProviders">
        <template #icon><n-icon :component="SettingsOutline" /></template>模型设置
      </n-button>
    </div>

    <div class="ai-layout card-surface">
      <aside class="ai-side">
        <n-button type="primary" block @click="newConversation">
          <template #icon><n-icon :component="AddOutline" /></template>新建对话
        </n-button>
        <n-input v-model:value="convQuery" size="small" clearable placeholder="搜索对话 / 消息" @update:value="onConvQueryChange">
          <template #prefix><n-icon :component="SearchOutline" /></template>
        </n-input>
        <div class="conv-list">
          <div v-for="c in conversations" :key="c.id" class="conv-item" :class="{ active: c.id === activeId }" @click="selectConversation(c.id)">
            <n-icon :component="ChatbubblesOutline" class="conv-ico" />
            <span class="conv-title">{{ c.title }}</span>
            <n-button quaternary circle size="tiny" class="conv-del" title="删除对话" @click.stop="removeConversation(c)">
              <template #icon><n-icon :component="TrashOutline" /></template>
            </n-button>
          </div>
          <div v-if="!conversations.length" class="muted conv-empty">还没有对话，点击上方按钮开始</div>
        </div>
        <div class="side-foot muted">AI 可能出错；写操作执行前请核对确认卡</div>
      </aside>

      <section class="ai-main">
        <template v-if="activeConv">
          <div class="chat-head">
            <div class="chat-title-wrap">
              <template v-if="titleEditing">
                <n-input v-model:value="titleDraft" size="small" style="width: 240px" maxlength="128" @keyup.enter="saveTitle" @blur="saveTitle" />
              </template>
              <template v-else>
                <span class="chat-title">{{ activeConv.title }}</span>
                <n-button quaternary circle size="tiny" title="重命名" @click="startEditTitle">
                  <template #icon><n-icon :component="CreateOutline" /></template>
                </n-button>
              </template>
            </div>
            <div class="chat-head-right">
              <span v-if="contextTokensText" class="chat-stats muted" :title="statsTitle">{{ contextTokensText }} · {{ msgCount }} 条消息</span>
              <n-button size="small" secondary :disabled="busy || compacting" :loading="compacting" title="把较早的消息压缩成一条摘要，减少上下文占用" @click="compactConv">压缩上下文</n-button>
              <n-button size="small" secondary title="导出为 Markdown" @click="exportConv">导出</n-button>
              <span class="muted" style="font-size: 12px">模型</span>
              <n-select :value="activeConv.provider_id || 0" :options="providerSelectOptions" size="small" style="width: 220px" @update:value="changeProvider" />
            </div>
          </div>

          <div ref="scrollEl" class="chat-scroll">
            <div v-if="!historyItems.length && !live.length && !streaming" class="chat-welcome">
              <div class="welcome-title">有什么可以帮你？</div>
              <div class="welcome-sub muted">我可以查询链接 / 拓扑 / 命令模板 / 巡检结果，也可以在你确认后新增或修改链接、触发巡检。</div>
              <div class="suggest-list">
                <button v-for="s in suggestions" :key="s" class="suggest" @click="sendText(s)">{{ s }}</button>
              </div>
            </div>

            <template v-for="it in historyItems" :key="it.key">
              <div v-if="it.role === 'summary'" class="summary-card">
                <div class="summary-head">
                  <n-tag size="tiny" type="info" :bordered="false">历史摘要</n-tag>
                  <span class="muted">较早的对话已压缩为要点</span>
                  <n-button text size="tiny" @click="summaryOpen = !summaryOpen">{{ summaryOpen ? '收起' : '展开' }}</n-button>
                </div>
                <div v-if="summaryOpen" class="assistant-body summary-body">
                  <template v-for="(blk, bi) in it.blocks" :key="bi">
                    <div v-if="blk.type === 'text'" class="md-text" v-html="blk.html"></div>
                    <pre v-else class="summary-code">{{ blk.content }}</pre>
                  </template>
                </div>
              </div>
              <div v-else-if="it.role === 'user'" class="msg-row user">
                <div class="user-wrap">
                  <div v-if="it.refs.length" class="ref-line">
                    <n-tag v-for="r in it.refs" :key="r.id" size="tiny" :bordered="false">引用 #{{ r.id }} {{ r.title }}</n-tag>
                  </div>
                  <template v-if="editingMsgId === it.msgId">
                    <div class="edit-box">
                      <n-input v-model:value="editDraft" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" />
                      <div class="edit-btns">
                        <n-button size="tiny" @click="cancelEdit">取消</n-button>
                        <n-button size="tiny" type="primary" :loading="forking" :disabled="!editDraft.trim() || busy" @click="submitEditBranch">保存并分支重发</n-button>
                      </div>
                    </div>
                  </template>
                  <template v-else>
                    <div class="bubble user-bubble">{{ it.content }}</div>
                    <div class="msg-actions user-actions">
                      <n-button text size="tiny" @click="copyText(it.content)">复制</n-button>
                      <n-button text size="tiny" :disabled="busy" @click="startEditUser(it)">编辑并分支</n-button>
                    </div>
                  </template>
                </div>
              </div>
              <div v-else class="msg-row assistant">
                <div class="avatar">AI</div>
                <div class="assistant-body">
                  <template v-for="(blk, bi) in it.blocks" :key="bi">
                    <div v-if="blk.type === 'text'" class="md-text" v-html="blk.html"></div>
                    <div v-else class="code-block">
                      <div class="code-head">
                        <span class="muted">{{ blk.lang || 'code' }}</span>
                        <n-button size="tiny" quaternary @click="copyText(blk.content || '')">
                          <template #icon><n-icon :component="CopyOutline" /></template>复制
                        </n-button>
                      </div>
                      <pre>{{ blk.content }}</pre>
                    </div>
                  </template>
                  <div class="msg-actions">
                    <n-button text size="tiny" @click="copyText(it.rawContent)">复制</n-button>
                    <n-button text size="tiny" :disabled="busy" @click="forkFrom(it.msgId)">分支</n-button>
                    <n-button v-if="it.isLast" text size="tiny" :disabled="busy || streaming" @click="regenerate">重新生成</n-button>
                  </div>
                </div>
              </div>
            </template>

            <div v-for="act in detailPending" :key="'act' + act.id" class="action-wrap">
              <div class="action-card" :class="act.risk">
                <div class="action-head">
                  <n-icon :component="ShieldCheckmarkOutline" />
                  <span class="action-title">需要你确认的操作</span>
                  <n-tag size="tiny" :type="riskTag(act.risk)" :bordered="false">{{ riskLabel(act.risk) }}</n-tag>
                </div>
                <div class="action-summary">{{ act.summary }}</div>
                <div class="action-args">
                  <span class="muted">工具：{{ act.tool_name }}</span>
                  <code class="args-mono">{{ prettyArgs(act.args) }}</code>
                </div>
                <div class="action-btns">
                  <n-button size="small" type="primary" :disabled="busy" :loading="actingId === act.id" @click="actOnAction(act, true)">确认执行</n-button>
                  <n-button size="small" :disabled="busy" @click="actOnAction(act, false)">取消</n-button>
                </div>
              </div>
            </div>

            <template v-for="it in live" :key="it.key">
              <div v-if="it.kind === 'user'" class="msg-row user">
                <div class="user-wrap">
                  <div v-if="it.refs && it.refs.length" class="ref-line">
                    <n-tag v-for="r in it.refs" :key="r.id" size="tiny" :bordered="false">引用 #{{ r.id }} {{ r.title }}</n-tag>
                  </div>
                  <div class="bubble user-bubble">{{ it.content }}</div>
                </div>
              </div>
              <div v-else-if="it.kind === 'tool'" class="tool-line">
                <n-tag size="tiny" :type="it.ok ? 'success' : 'error'" :bordered="false">{{ it.ok ? '完成' : '出错' }}</n-tag>
                <span class="muted">调用工具 {{ it.name }}</span>
                <n-button text size="tiny" @click="it.open = !it.open">{{ it.open ? '收起结果' : '查看结果' }}</n-button>
                <pre v-if="it.open" class="tool-pre">{{ it.resultText }}</pre>
              </div>
              <div v-else-if="it.kind === 'action'" class="action-wrap">
                <div class="action-card" :class="it.action.risk">
                  <div class="action-head">
                    <n-icon :component="ShieldCheckmarkOutline" />
                    <span class="action-title">需要你确认的操作</span>
                    <n-tag size="tiny" :type="riskTag(it.action.risk)" :bordered="false">{{ riskLabel(it.action.risk) }}</n-tag>
                  </div>
                  <div class="action-summary">{{ it.action.summary }}</div>
                  <div class="action-args">
                    <span class="muted">工具：{{ it.action.tool_name }}</span>
                    <code class="args-mono">{{ prettyArgs(it.action.args) }}</code>
                  </div>
                  <div class="action-btns">
                    <n-button size="small" type="primary" :disabled="busy" :loading="actingId === it.action.id" @click="actOnAction(it.action, true)">确认执行</n-button>
                    <n-button size="small" :disabled="busy" @click="actOnAction(it.action, false)">取消</n-button>
                  </div>
                </div>
              </div>
              <div v-else-if="it.kind === 'action_result'" class="result-line" :class="{ ok: it.ok }">
                <n-tag size="tiny" :type="it.ok ? 'success' : 'default'" :bordered="false">
                  {{ it.status === 'approved' ? (it.ok ? '已执行' : '执行失败') : it.status === 'stopped' ? '已停止' : '已取消' }}
                </n-tag>
                <span class="muted">{{ it.text }}</span>
              </div>
              <div v-else-if="it.kind === 'error'" class="error-line">
                <n-alert type="error" :bordered="false">{{ it.text }}</n-alert>
              </div>
            </template>

            <div v-if="streaming" class="msg-row assistant">
              <div class="avatar">AI</div>
              <div class="assistant-body">
                <template v-if="streamingText">
                  <template v-for="(blk, bi) in streamBlocks" :key="bi">
                    <div v-if="blk.type === 'text'" class="md-text" v-html="blk.html"></div>
                    <div v-else class="code-block">
                      <div class="code-head">
                        <span class="muted">{{ blk.lang || 'code' }}</span>
                        <n-button size="tiny" quaternary @click="copyText(blk.content || '')">
                          <template #icon><n-icon :component="CopyOutline" /></template>复制
                        </n-button>
                      </div>
                      <pre>{{ blk.content }}</pre>
                    </div>
                  </template>
                </template>
                <div v-else class="thinking"><n-spin size="small" /><span class="muted">思考中…</span></div>
              </div>
            </div>
            <div v-if="waitingConfirm && !detailPending.length" class="muted wait-hint">等待你确认写操作…</div>
          </div>

          <div v-if="chatError" class="chat-error">
            <n-alert type="error" :bordered="false" closable @close="chatError = ''">{{ chatError }}</n-alert>
          </div>

          <div class="composer-wrap">
            <div v-if="refs.length" class="ref-chips">
              <n-tag v-for="r in refs" :key="r.id" size="small" closable :bordered="false" @close="removeRef(r.id)">
                引用会话 #{{ r.id }}：{{ r.title }}
              </n-tag>
            </div>
            <div v-if="hashOpen" class="hash-picker">
              <div class="hash-title muted">引用其他会话作为背景资料（Enter 选第一个，Esc 取消）</div>
              <div v-for="c in hashOptions" :key="c.id" class="hash-item" @mousedown.prevent="pickRef(c)">
                <n-icon :component="ChatbubblesOutline" /><span class="hash-name">{{ c.title }}</span>
              </div>
              <div v-if="!hashOptions.length" class="muted hash-empty">没有匹配的会话</div>
            </div>
            <div class="composer">
              <n-input
                v-model:value="input"
                type="textarea"
                :autosize="{ minRows: 2, maxRows: 6 }"
                :placeholder="inputPlaceholder"
                :disabled="busy"
                @keydown="onInputKeydown"
              />
              <div class="composer-btns">
                <n-button v-if="busy" type="warning" secondary @click="stopStream">
                  <template #icon><n-icon :component="StopCircleOutline" /></template>停止
                </n-button>
                <n-button v-else type="primary" :disabled="!input.trim()" @click="sendText(input)">
                  <template #icon><n-icon :component="SendOutline" /></template>发送
                </n-button>
              </div>
            </div>
          </div>
        </template>

        <div v-else class="ai-empty">
          <n-empty description="还没有选择或创建对话">
            <template #extra>
              <div class="empty-btns">
                <n-button type="primary" @click="newConversation">新建对话</n-button>
                <n-button @click="openProviders">模型设置</n-button>
              </div>
            </template>
          </n-empty>
        </div>
      </section>
    </div>

    <n-modal v-model:show="showProviders" preset="card" title="模型设置（OpenAI 兼容接口）" :style="{ width: '780px', maxWidth: '95vw' }">
      <div class="tool-form">
        <n-alert type="info" :bordered="false">
          接入 OpenAI 兼容的 /chat/completions 服务：如 OpenCode 订阅、DeepSeek、通义千问、智谱、Kimi、OpenRouter，或本地 Ollama / vLLM（需支持工具调用才能执行系统操作）。API Key 加密保存，界面不回显。
        </n-alert>

        <div class="prov-list">
          <div v-for="p in providers" :key="p.id" class="prov-item">
            <div class="prov-info">
              <div class="prov-name">
                {{ p.name }}
                <n-tag v-if="p.is_default" size="tiny" type="success" :bordered="false">默认</n-tag>
              </div>
              <div class="prov-sub muted mono">{{ p.base_url }} · {{ p.model }} · Key {{ p.api_key_set ? '已设置' : '未设置' }}</div>
            </div>
            <div class="prov-acts">
              <n-button size="tiny" :loading="testingId === p.id" @click="testProvider(p)">测试</n-button>
              <n-button v-if="!p.is_default" size="tiny" @click="makeDefault(p)">设为默认</n-button>
              <n-button size="tiny" @click="editProvider(p)">编辑</n-button>
              <n-button size="tiny" type="error" quaternary @click="removeProvider(p)">删除</n-button>
            </div>
          </div>
          <div v-if="!providers.length" class="muted" style="font-size: 13px">还没有模型服务，在下方添加一个。</div>
        </div>

        <n-divider style="margin: 4px 0" />

        <div class="prov-form-title">
          {{ editingProviderId ? '编辑模型服务' : '添加模型服务' }}
          <n-button v-if="!editingProviderId" size="tiny" secondary style="margin-left: 8px" @click="fillOpenCodePreset">填入 OpenCode 订阅模板</n-button>
        </div>
        <div class="grid2">
          <n-form-item label="名称" :show-feedback="false"><n-input v-model:value="pf.name" placeholder="如：OpenCode 订阅" /></n-form-item>
          <n-form-item :label="pfModels.length ? `模型名（已获取 ${pfModels.length} 个，可下拉选择或输入）` : '模型名'" :show-feedback="false">
            <n-select
              v-model:value="pf.model"
              :options="modelOptions"
              filterable
              tag
              clearable
              placeholder="点击下方「测试连接」拉取模型列表，或直接输入模型名"
            />
          </n-form-item>
        </div>
        <n-form-item label="Base URL（OpenAI 兼容地址，一般以 /v1 结尾）" :show-feedback="false">
          <n-input v-model:value="pf.base_url" placeholder="如 https://opencode.ai/zen/v1（以服务商文档为准）" />
        </n-form-item>
        <div class="grid2">
          <n-form-item :label="editingProviderId ? 'API Key（留空表示不修改）' : 'API Key'" :show-feedback="false">
            <n-input v-model:value="pf.api_key" type="password" show-password-on="click" placeholder="sk-..." />
          </n-form-item>
          <n-form-item label="超时（秒）" :show-feedback="false">
            <n-input-number v-model:value="pf.timeout" :min="5" :max="600" style="width: 100%" />
          </n-form-item>
        </div>
        <div class="prov-form-foot">
          <n-checkbox v-model:checked="pf.is_default">设为默认模型</n-checkbox>
          <div class="prov-form-btns">
            <n-button size="small" :loading="pfTesting" @click="testProviderForm">测试连接</n-button>
            <n-button size="small" type="primary" :loading="pfSaving" @click="saveProvider">保存</n-button>
            <n-button v-if="editingProviderId" size="small" @click="resetProviderForm">取消编辑</n-button>
          </div>
        </div>
        <div v-if="pfTestMsg" class="muted" style="font-size: 12px">{{ pfTestMsg }}</div>
      </div>
      <template #footer>
        <div class="footer"><n-button @click="showProviders = false">关闭</n-button></div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import {
  AddOutline,
  ChatbubblesOutline,
  CopyOutline,
  CreateOutline,
  SearchOutline,
  SendOutline,
  SettingsOutline,
  ShieldCheckmarkOutline,
  StopCircleOutline,
  TrashOutline,
} from '@vicons/ionicons5';
import type { AiActionItem, AiConversationDetail, AiConversationItem, AiProviderItem } from '../api';
import { aiApi } from '../api';
import { streamSse } from '../api/sse';
import { parseMarkdownBlocks, type MdBlock } from '../utils/markdown';
import { dialog, message } from '../ui';
import { copyText as copyToClipboard, errorMessage } from '../utils/format';

const providers = ref<AiProviderItem[]>([]);
const conversations = ref<AiConversationItem[]>([]);
const activeId = ref<number | null>(null);
const detail = ref<AiConversationDetail | null>(null);
const input = ref('');
const busy = ref(false);
const streaming = ref(false);
const streamingText = ref('');
const waitingConfirm = ref(false);
const chatError = ref('');
const live = ref<any[]>([]);
const actingId = ref<number | null>(null);
const scrollEl = ref<HTMLElement | null>(null);
let abortCtrl: AbortController | null = null;
const titleEditing = ref(false);
const titleDraft = ref('');
const convQuery = ref('');
let convSearchTimer: ReturnType<typeof setTimeout> | null = null;
const refs = ref<{ id: number; title: string }[]>([]);
const editingMsgId = ref<number | null>(null);
const editDraft = ref('');
const forking = ref(false);
const compacting = ref(false);
const summaryOpen = ref(false);
const suggestions = [
  '上周巡检有哪些失败项？',
  '帮我搜索 zabbix 相关的链接',
  '统计一下导航台里一共有多少个平台链接',
  '用华为命令创建一个 VLAN 10，并加入 GE0/0/1-4',
];

const activeConv = computed<AiConversationItem | null>(() => {
  if (activeId.value == null) return null;
  return conversations.value.find((c) => c.id === activeId.value) || (detail.value && detail.value.id === activeId.value ? detail.value : null);
});
const detailPending = computed<AiActionItem[]>(() => detail.value?.pending_actions || []);
type HistoryItem =
  | { key: string; role: 'user'; msgId: number; content: string; refs: { id: number; title: string }[] }
  | { key: string; role: 'assistant'; msgId: number; blocks: MdBlock[]; rawContent: string; isLast: boolean }
  | { key: string; role: 'summary'; blocks: MdBlock[] };

const historyItems = computed<HistoryItem[]>(() => {
  const msgs = detail.value?.messages || [];
  const out: HistoryItem[] = [];
  let lastAssistantKey: string | null = null;
  for (const m of msgs) {
    if (m.role === 'user') {
      out.push({ key: 'm' + m.id, role: 'user', msgId: m.id, content: m.content || '', refs: (m.refs as any[]) || [] });
    } else if (m.role === 'summary') {
      out.push({ key: 'm' + m.id, role: 'summary', blocks: parseMarkdownBlocks(m.content || '') });
    } else if (m.role === 'assistant' && (m.content || '').trim()) {
      const key = 'm' + m.id;
      out.push({ key, role: 'assistant', msgId: m.id, blocks: parseMarkdownBlocks(m.content || ''), rawContent: m.content || '', isLast: false });
      lastAssistantKey = key;
    }
  }
  if (lastAssistantKey) {
    const last = out.find((x) => x.key === lastAssistantKey);
    if (last && last.role === 'assistant') last.isLast = true;
  }
  return out;
});
const msgCount = computed(() => (detail.value?.messages || []).filter((m) => m.role === 'user' || m.role === 'assistant').length);
const contextTokensText = computed(() => {
  const n = detail.value?.context_tokens || 0;
  if (!n) return '';
  return n >= 1000 ? '约 ' + (n / 1000).toFixed(1) + 'k tokens' : '约 ' + n + ' tokens';
});
const statsTitle = computed(() => {
  const d = detail.value;
  const est = d?.context_tokens ? `当前上下文约 ${d.context_tokens} tokens（按字符估算，最近 40 条消息）` : '';
  const total = d?.total_tokens ? `累计输出/输入估算 ${d.total_tokens} tokens` : '';
  return [est, total].filter(Boolean).join('；') || '上下文占用';
});
const hashMatch = computed(() => {
  const m = /(^|\s)#([^\s#]*)$/.exec(input.value);
  return m ? { prefixLen: input.value.length - m[2].length - 1, query: m[2] } : null;
});
const hashOpen = computed(() => !busy.value && activeId.value != null && !!hashMatch.value);
const hashOptions = computed(() => {
  const q = (hashMatch.value?.query || '').toLowerCase();
  const used = new Set(refs.value.map((r) => r.id));
  return conversations.value
    .filter((c) => c.id !== activeId.value && !used.has(c.id) && (!q || c.title.toLowerCase().includes(q)))
    .slice(0, 8);
});
const streamBlocks = computed<MdBlock[]>(() => parseMarkdownBlocks(streamingText.value));
const providerSelectOptions = computed(() => [
  { label: '默认模型', value: 0 },
  ...providers.value.map((p) => ({ label: `${p.name}${p.is_default ? '（默认）' : ''} · ${p.model}`, value: p.id })),
]);
const inputPlaceholder = computed(() => (providers.value.length ? '输入消息，Enter 发送，Shift+Enter 换行' : '请先在“模型设置”中配置模型服务'));
const modelOptions = computed(() => pfModels.value.map((m) => ({ label: m, value: m })));

function riskLabel(r: string) {
  return r === 'high' ? '高风险' : r === 'medium' ? '中风险' : '低风险';
}
function riskTag(r: string) {
  return r === 'high' ? 'error' : r === 'medium' ? 'warning' : 'success';
}
function prettyArgs(args: any) {
  if (args === null || args === undefined) return '{}';
  if (typeof args === 'string') return args;
  try {
    const text = JSON.stringify(args);
    return text.length > 400 ? text.slice(0, 400) + '…' : text;
  } catch {
    return String(args);
  }
}
async function copyText(text: string) {
  const ok = await copyToClipboard(text || '');
  if (ok) message.success('已复制');
  else message.error('复制失败');
}

function scrollToBottom() {
  nextTick(() => {
    const el = scrollEl.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

async function loadProviders() {
  try {
    providers.value = await aiApi.providers();
  } catch (err) {
    message.error(errorMessage(err));
  }
}
async function loadConversations() {
  try {
    const q = convQuery.value.trim();
    conversations.value = await aiApi.conversations(q || undefined);
  } catch (err) {
    message.error(errorMessage(err));
  }
}
function onConvQueryChange() {
  if (convSearchTimer) clearTimeout(convSearchTimer);
  convSearchTimer = setTimeout(() => {
    loadConversations();
  }, 280);
}
async function reloadDetail(silent = false) {
  if (activeId.value == null) {
    detail.value = null;
    return;
  }
  try {
    detail.value = await aiApi.conversation(activeId.value);
    const c = conversations.value.find((x) => x.id === activeId.value);
    if (c && detail.value) {
      if (c.title !== detail.value.title) c.title = detail.value.title;
      c.provider_id = detail.value.provider_id;
      c.model = detail.value.model;
    }
  } catch (err) {
    if (!silent) message.error(errorMessage(err));
    detail.value = null;
  }
}

async function selectConversation(id: number) {
  if (busy.value) {
    message.warning('当前对话正在处理中，请稍候或先停止');
    return;
  }
  activeId.value = id;
  live.value = [];
  streamingText.value = '';
  chatError.value = '';
  titleEditing.value = false;
  refs.value = [];
  editingMsgId.value = null;
  summaryOpen.value = false;
  await reloadDetail();
  scrollToBottom();
}

async function newConversation() {
  if (busy.value) return;
  try {
    const c = await aiApi.createConversation({});
    await loadConversations();
    activeId.value = c.id;
    live.value = [];
    chatError.value = '';
    await reloadDetail();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function removeConversation(c: AiConversationItem) {
  dialog.warning({
    title: '删除对话',
    content: `确定删除「${c.title}」及其全部消息吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await aiApi.removeConversation(c.id);
        if (activeId.value === c.id) {
          activeId.value = null;
          detail.value = null;
        }
        await loadConversations();
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

function startEditTitle() {
  if (!activeConv.value) return;
  titleDraft.value = activeConv.value.title;
  titleEditing.value = true;
}
async function saveTitle() {
  if (!titleEditing.value || activeId.value == null) return;
  titleEditing.value = false;
  const t = titleDraft.value.trim();
  if (!t) return;
  try {
    const c = await aiApi.updateConversation(activeId.value, { title: t });
    if (activeConv.value) activeConv.value.title = c.title;
    if (detail.value) detail.value.title = c.title;
    await loadConversations();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function changeProvider(v: number) {
  if (activeId.value == null) return;
  try {
    const c = await aiApi.updateConversation(activeId.value, { provider_id: v || null });
    if (activeConv.value) {
      activeConv.value.provider_id = c.provider_id;
      activeConv.value.model = c.model;
    }
    if (detail.value) {
      detail.value.provider_id = c.provider_id;
      detail.value.model = c.model;
    }
    await loadConversations();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function handleEvent(ev: string, data: any) {
  if (ev === 'delta') {
    streamingText.value += data.text || '';
    streaming.value = true;
  } else if (ev === 'message') {
    if (data.role === 'assistant') {
      if (data.content) streamingText.value = data.content;
      streaming.value = true;
    }
  } else if (ev === 'tool_result') {
    live.value.push({
      key: 'tool' + Date.now() + Math.random(),
      kind: 'tool',
      name: data.name,
      ok: !(data.result && data.result.error),
      resultText: JSON.stringify(data.result, null, 2),
      open: false,
    });
  } else if (ev === 'confirmation_required') {
    live.value.push({ key: 'act' + data.action.id, kind: 'action', action: data.action });
  } else if (ev === 'awaiting_confirmation') {
    waitingConfirm.value = true;
  } else if (ev === 'action_result') {
    live.value = live.value.filter((it) => !(it.kind === 'action' && it.action.id === data.id));
    live.value.push({
      key: 'ar' + data.id + Date.now(),
      kind: 'action_result',
      ok: !!data.ok,
      status: data.status,
      text:
        data.status === 'approved'
          ? data.ok
            ? '写操作已执行成功，正在继续…'
            : '执行失败：' + JSON.stringify(data.result)
          : '已取消该操作，正在继续…',
    });
  } else if (ev === 'reset') {
    live.value = [];
    streamingText.value = '';
    waitingConfirm.value = false;
  } else if (ev === 'done') {
    waitingConfirm.value = false;
  } else if (ev === 'error') {
    const msg = data.message || '未知错误';
    chatError.value = msg;
    message.error(msg);
    live.value.push({ key: 'err' + Date.now(), kind: 'error', text: msg });
  }
}

async function sendText(text?: string) {
  const content = (text ?? input.value).trim();
  if (!content || busy.value || activeId.value == null) return;
  if (!providers.value.length) {
    message.warning('请先在“模型设置”中配置模型服务');
    return;
  }
  chatError.value = '';
  input.value = '';
  busy.value = true;
  streaming.value = false;
  streamingText.value = '';
  waitingConfirm.value = false;
  const refIds = refs.value.map((r) => r.id);
  const refSnap = [...refs.value];
  refs.value = [];
  live.value = [{ key: 'u' + Date.now(), kind: 'user', content, refs: refSnap }];
  abortCtrl = new AbortController();
  scrollToBottom();
  try {
    await streamSse(`/ai/conversations/${activeId.value}/chat`, { content, refs: refIds }, handleEvent, abortCtrl.signal);
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      message.info('已停止生成');
    } else {
      chatError.value = errorMessage(err);
      message.error(chatError.value);
      live.value.push({ key: 'err' + Date.now(), kind: 'error', text: chatError.value });
    }
  } finally {
    busy.value = false;
    streaming.value = false;
    streamingText.value = '';
    waitingConfirm.value = false;
    abortCtrl = null;
    await reloadDetail(true);
    await loadConversations();
    live.value = [];
    scrollToBottom();
  }
}

async function actOnAction(action: AiActionItem, approve: boolean) {
  if (busy.value || activeId.value == null) return;
  busy.value = true;
  actingId.value = action.id;
  streaming.value = false;
  streamingText.value = '';
  waitingConfirm.value = true;
  abortCtrl = new AbortController();
  scrollToBottom();
  try {
    const path = approve ? `/ai/actions/${action.id}/approve` : `/ai/actions/${action.id}/reject`;
    await streamSse(path, {}, handleEvent, abortCtrl.signal);
  } catch (err: any) {
    if (err?.name === 'AbortError') message.info('已停止');
    else {
      chatError.value = errorMessage(err);
      message.error(chatError.value);
    }
  } finally {
    busy.value = false;
    actingId.value = null;
    streaming.value = false;
    streamingText.value = '';
    waitingConfirm.value = false;
    abortCtrl = null;
    await reloadDetail(true);
    await loadConversations();
    live.value = [];
    scrollToBottom();
  }
}

function stopStream() {
  abortCtrl?.abort();
}

function onInputKeydown(e: KeyboardEvent) {
  if (hashOpen.value) {
    if (e.key === 'Escape') {
      e.preventDefault();
      removeHashToken();
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && hashOptions.value.length) {
      e.preventDefault();
      pickRef(hashOptions.value[0]);
      return;
    }
  }
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!busy.value) sendText(input.value);
  }
}

function removeHashToken() {
  const m = hashMatch.value;
  if (!m) return;
  input.value = input.value.slice(0, m.prefixLen).replace(/\s+$/, '');
}
function pickRef(c: AiConversationItem) {
  if (refs.value.length >= 3) {
    message.warning('最多引用 3 个会话');
    removeHashToken();
    return;
  }
  if (!refs.value.some((r) => r.id === c.id)) refs.value.push({ id: c.id, title: c.title });
  removeHashToken();
}
function removeRef(id: number) {
  refs.value = refs.value.filter((r) => r.id !== id);
}

function startEditUser(it: Extract<HistoryItem, { role: 'user' }>) {
  editingMsgId.value = it.msgId;
  editDraft.value = it.content;
}
function cancelEdit() {
  editingMsgId.value = null;
  editDraft.value = '';
}
async function forkFrom(msgId: number) {
  if (busy.value || activeId.value == null) return;
  try {
    const forked = await aiApi.forkConversation(activeId.value, { up_to_message_id: msgId });
    await loadConversations();
    activeId.value = forked.id;
    live.value = [];
    chatError.value = '';
    refs.value = [];
    editingMsgId.value = null;
    summaryOpen.value = false;
    await reloadDetail();
    scrollToBottom();
    message.success('已创建分支会话');
  } catch (err) {
    message.error(errorMessage(err));
  }
}
async function submitEditBranch() {
  if (busy.value || forking.value || activeId.value == null || editingMsgId.value == null) return;
  const content = editDraft.value.trim();
  if (!content) return;
  if (!providers.value.length) {
    message.warning('请先在“模型设置”中配置模型服务');
    return;
  }
  forking.value = true;
  try {
    const msgs = detail.value?.messages || [];
    const idx = msgs.findIndex((m) => m.id === editingMsgId.value);
    let prevId: number | null = null;
    for (let i = idx - 1; i >= 0; i--) {
      if (msgs[i].role !== 'summary') {
        prevId = msgs[i].id;
        break;
      }
    }
    const forked = await aiApi.forkConversation(activeId.value, { up_to_message_id: prevId });
    await loadConversations();
    activeId.value = forked.id;
    editingMsgId.value = null;
    editDraft.value = '';
    live.value = [];
    chatError.value = '';
    await reloadDetail();
    message.success('已创建分支，正在重新发送…');
    await sendText(content);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    forking.value = false;
  }
}
async function regenerate() {
  if (busy.value || activeId.value == null) return;
  if (!providers.value.length) {
    message.warning('请先在“模型设置”中配置模型服务');
    return;
  }
  // 先从界面去掉最后一条回答，流式过程直接看到新回答
  const d = detail.value;
  if (d) {
    let lastUserIdx = -1;
    for (let i = d.messages.length - 1; i >= 0; i--) {
      if (d.messages[i].role === 'user') {
        lastUserIdx = i;
        break;
      }
    }
    if (lastUserIdx >= 0) d.messages = d.messages.slice(0, lastUserIdx + 1);
    d.pending_actions = [];
  }
  busy.value = true;
  streaming.value = false;
  streamingText.value = '';
  waitingConfirm.value = false;
  live.value = [];
  chatError.value = '';
  abortCtrl = new AbortController();
  scrollToBottom();
  try {
    await streamSse(`/ai/conversations/${activeId.value}/regenerate`, {}, handleEvent, abortCtrl.signal);
  } catch (err: any) {
    if (err?.name === 'AbortError') message.info('已停止生成');
    else {
      chatError.value = errorMessage(err);
      message.error(chatError.value);
    }
  } finally {
    busy.value = false;
    streaming.value = false;
    streamingText.value = '';
    waitingConfirm.value = false;
    abortCtrl = null;
    await reloadDetail(true);
    await loadConversations();
    live.value = [];
    scrollToBottom();
  }
}
function compactConv() {
  if (busy.value || compacting.value || activeId.value == null) return;
  dialog.warning({
    title: '压缩上下文',
    content: '将把较早的对话压缩成一条要点摘要，只保留最近几条消息继续对话；原始较早消息会被摘要替代。继续吗？',
    positiveText: '压缩',
    negativeText: '取消',
    onPositiveClick: async () => {
      compacting.value = true;
      try {
        const res = await aiApi.compactConversation(activeId.value!);
        detail.value = res;
        summaryOpen.value = true;
        await loadConversations();
        message.success('已压缩，较早的对话已归纳为摘要');
        scrollToBottom();
      } catch (err) {
        message.error(errorMessage(err));
      } finally {
        compacting.value = false;
      }
    },
  });
}
function exportConv() {
  if (activeId.value == null) return;
  const a = document.createElement('a');
  a.href = aiApi.exportUrl(activeId.value, 'md');
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---------------- provider settings ----------------
const showProviders = ref(false);
const editingProviderId = ref<number | null>(null);
const testingId = ref<number | null>(null);
const pfTesting = ref(false);
const pfSaving = ref(false);
const pfTestMsg = ref('');
const pfModels = ref<string[]>([]);
const pf = reactive({
  name: '',
  base_url: '',
  model: '',
  api_key: '',
  timeout: 60,
  is_default: false,
});

function resetProviderForm() {
  editingProviderId.value = null;
  pf.name = '';
  pf.base_url = '';
  pf.model = '';
  pf.api_key = '';
  pf.timeout = 60;
  pf.is_default = providers.value.length === 0;
  pfTestMsg.value = '';
  pfModels.value = [];
}
async function openProviders() {
  showProviders.value = true;
  await loadProviders();
  resetProviderForm();
}
function fillOpenCodePreset() {
  pf.name = 'OpenCode 订阅';
  pfTestMsg.value = '请填写 OpenCode 订阅的 Base URL（OpenAI 兼容地址，一般以 /v1 结尾）、API Key 与模型名，以其控制台 / 文档为准。';
}
function editProvider(p: AiProviderItem) {
  editingProviderId.value = p.id;
  pf.name = p.name;
  pf.base_url = p.base_url;
  pf.model = p.model;
  pf.api_key = '';
  pf.timeout = p.timeout || 60;
  pf.is_default = p.is_default;
  pfTestMsg.value = '';
  pfModels.value = [];
  // 编辑时后台拉取一次该服务的模型列表（失败不影响编辑）
  aiApi
    .testProviderPayload({ base_url: p.base_url, api_key: '', provider_id: p.id })
    .then((res) => {
      if (res.ok && res.models.length && editingProviderId.value === p.id) pfModels.value = res.models;
    })
    .catch(() => undefined);
}
async function saveProvider() {
  if (!pf.name.trim() || !pf.base_url.trim() || !pf.model.trim()) {
    message.warning('请填写名称、Base URL 与模型名');
    return;
  }
  pfSaving.value = true;
  try {
    if (editingProviderId.value) {
      const payload: Record<string, unknown> = {
        name: pf.name.trim(), base_url: pf.base_url.trim(), model: pf.model.trim(),
        timeout: pf.timeout || 60, is_default: pf.is_default,
      };
      if (pf.api_key.trim()) payload.api_key = pf.api_key.trim();
      await aiApi.updateProvider(editingProviderId.value, payload);
    } else {
      await aiApi.createProvider({
        name: pf.name.trim(), base_url: pf.base_url.trim(), model: pf.model.trim(),
        api_key: pf.api_key, timeout: pf.timeout || 60, is_default: pf.is_default,
      });
    }
    message.success('已保存');
    await loadProviders();
    await loadConversations();
    if (activeId.value != null) await reloadDetail(true);
    resetProviderForm();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    pfSaving.value = false;
  }
}
async function testProvider(p: AiProviderItem) {
  testingId.value = p.id;
  try {
    const res = await aiApi.testProvider(p.id);
    if (res.ok) message.success(res.message + (res.models.length ? `（${res.models.slice(0, 5).join(', ')}）` : ''));
    else message.error(res.message);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    testingId.value = null;
  }
}
async function testProviderForm() {
  if (!pf.base_url.trim()) return message.warning('请先填写 Base URL');
  pfTesting.value = true;
  pfTestMsg.value = '';
  try {
    const res = await aiApi.testProviderPayload({
      base_url: pf.base_url.trim(), api_key: pf.api_key, provider_id: editingProviderId.value,
    });
    if (res.ok && res.models.length) {
      pfModels.value = res.models;
      if (!pf.model.trim()) pf.model = res.models[0];
    }
    pfTestMsg.value = (res.ok ? '连接成功：' : '连接失败：') + res.message + (res.models.length ? `；已获取 ${res.models.length} 个模型，可在“模型名”下拉选择` : '');
    if (res.ok) message.success('连接成功' + (res.models.length ? `，已获取 ${res.models.length} 个模型，可在下拉框选择` : ''));
    else message.error(res.message);
  } catch (err) {
    pfTestMsg.value = errorMessage(err);
    message.error(pfTestMsg.value);
  } finally {
    pfTesting.value = false;
  }
}
async function makeDefault(p: AiProviderItem) {
  try {
    await aiApi.updateProvider(p.id, { is_default: true });
    await loadProviders();
    if (activeId.value != null) await reloadDetail(true);
    await loadConversations();
    message.success(`已将「${p.name}」设为默认`);
  } catch (err) {
    message.error(errorMessage(err));
  }
}
function removeProvider(p: AiProviderItem) {
  dialog.warning({
    title: '删除模型服务',
    content: `确定删除「${p.name}」吗？使用它的会话将回退到默认模型。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await aiApi.removeProvider(p.id);
        await loadProviders();
        if (editingProviderId.value === p.id) resetProviderForm();
        if (activeId.value != null) await reloadDetail(true);
        message.success('已删除');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

watch(
  [streamingText, () => live.value.length, () => detail.value?.messages.length, () => detail.value?.pending_actions.length],
  () => scrollToBottom(),
);

onMounted(async () => {
  await loadProviders();
  await loadConversations();
});
onUnmounted(() => {
  abortCtrl?.abort();
});
</script>

<style scoped>
.ai-page { display: flex; flex-direction: column; height: calc(100vh - 56px); }
.ai-layout { flex: 1; min-height: 0; display: grid; grid-template-columns: 240px minmax(0, 1fr); overflow: hidden; }
.ai-side { display: flex; flex-direction: column; gap: 10px; padding: 12px; border-right: 1px solid var(--od-border); min-height: 0; }
.conv-list { flex: 1; overflow: auto; display: flex; flex-direction: column; gap: 3px; }
.conv-item { display: flex; align-items: center; gap: 6px; padding: 7px 8px; border-radius: 8px; cursor: pointer; font-size: 13px; }
.conv-item:hover { background: var(--od-hover); }
.conv-item.active { background: rgba(47, 111, 237, .12); color: var(--od-primary); font-weight: 600; }
.conv-ico { opacity: .6; flex-shrink: 0; }
.conv-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv-del { opacity: 0; }
.conv-item:hover .conv-del { opacity: .75; }
.conv-empty { font-size: 12px; padding: 8px; line-height: 1.6; }
.side-foot { font-size: 11px; line-height: 1.5; }
.ai-main { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.chat-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 16px; border-bottom: 1px solid var(--od-border); flex-wrap: wrap; }
.chat-title-wrap { display: flex; align-items: center; gap: 4px; min-width: 0; }
.chat-title { font-weight: 600; font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 420px; }
.chat-head-right { display: flex; align-items: center; gap: 6px; }
.chat-scroll { flex: 1; overflow-y: auto; padding: 18px 20px 8px; display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.chat-welcome { margin: 40px auto 0; max-width: 620px; text-align: center; }
.welcome-title { font-size: 20px; font-weight: 700; margin-bottom: 6px; }
.welcome-sub { font-size: 13px; line-height: 1.6; margin-bottom: 16px; }
.suggest-list { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
.suggest { border: 1px solid var(--od-border); background: var(--od-card); color: var(--od-text); border-radius: 10px; padding: 7px 12px; font-size: 13px; cursor: pointer; }
.suggest:hover { border-color: var(--od-primary); color: var(--od-primary); }
.msg-row { display: flex; gap: 10px; }
.msg-row.user { justify-content: flex-end; }
.bubble { max-width: 78%; padding: 9px 13px; border-radius: 12px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.user-bubble { background: var(--od-primary); color: #fff; border-bottom-right-radius: 4px; }
.avatar { width: 30px; height: 30px; border-radius: 8px; background: linear-gradient(135deg, #2f6fed, #1aa7ec); color: #fff; font-size: 12px; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.assistant-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.md-text { font-size: 14px; line-height: 1.7; word-break: break-word; }
.md-text :deep(code) { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; background: rgba(127, 127, 127, .14); padding: 1px 5px; border-radius: 4px; }
.md-text :deep(.md-h) { font-weight: 700; margin: 8px 0 3px; font-size: 15px; }
.md-text :deep(.md-h1) { font-size: 18px; }
.md-text :deep(.md-h2) { font-size: 16px; }
.md-text :deep(.md-h4) { font-size: 14px; }
.md-text :deep(.md-p) { margin: 3px 0; }
.md-text :deep(.md-ul), .md-text :deep(.md-ol) { margin: 4px 0; padding-left: 22px; }
.md-text :deep(.md-ul li), .md-text :deep(.md-ol li) { margin: 2px 0; }
.md-text :deep(.md-table-wrap) { overflow-x: auto; margin: 8px 0; }
.md-text :deep(.md-table) { border-collapse: collapse; width: 100%; font-size: 13px; }
.md-text :deep(.md-table th), .md-text :deep(.md-table td) { border: 1px solid var(--od-border); padding: 5px 10px; text-align: left; vertical-align: top; }
.md-text :deep(.md-table th) { background: rgba(127, 127, 127, .09); font-weight: 600; white-space: nowrap; }
.md-text :deep(.md-quote) { margin: 6px 0; padding: 3px 12px; border-left: 3px solid var(--od-border); opacity: .85; }
.md-text :deep(.md-hr) { border: none; border-top: 1px solid var(--od-border); margin: 10px 0; }
.md-text :deep(a) { color: var(--od-primary); }
.code-block { border: 1px solid var(--od-border); border-radius: 10px; overflow: hidden; background: rgba(127, 127, 127, .06); }
.code-head { display: flex; align-items: center; justify-content: space-between; padding: 3px 8px 3px 12px; border-bottom: 1px solid var(--od-border); font-size: 11.5px; }
.code-block pre { margin: 0; padding: 10px 12px; overflow-x: auto; font-family: ui-monospace, "Cascadia Code", Consolas, Menlo, monospace; font-size: 12.5px; line-height: 1.6; white-space: pre; }
.thinking { display: flex; align-items: center; gap: 8px; padding: 4px 0; }
.tool-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; padding-left: 40px; }
.tool-pre { width: 100%; margin: 4px 0 0; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--od-border); background: rgba(127, 127, 127, .06); font-family: ui-monospace, Consolas, monospace; font-size: 12px; max-height: 220px; overflow: auto; white-space: pre-wrap; word-break: break-all; }
.action-wrap { padding-left: 40px; }
.action-card { border: 1px solid var(--od-border); border-left-width: 4px; border-radius: 10px; padding: 10px 14px; background: rgba(240, 160, 32, .05); }
.action-card.low { border-left-color: var(--od-primary); background: rgba(47, 111, 237, .04); }
.action-card.medium { border-left-color: #f0a020; }
.action-card.high { border-left-color: #d03050; background: rgba(208, 48, 80, .05); }
.action-head { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 13.5px; }
.action-title { flex: 1; }
.action-summary { font-size: 14px; margin: 6px 0 4px; word-break: break-word; }
.action-args { font-size: 12px; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.args-mono { font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; opacity: .75; word-break: break-all; }
.action-btns { display: flex; gap: 8px; margin-top: 10px; }
.result-line { display: flex; align-items: center; gap: 8px; font-size: 12.5px; padding-left: 40px; }
.error-line { padding-left: 40px; }
.wait-hint { font-size: 12.5px; padding-left: 40px; }
.chat-error { padding: 8px 16px 0; }
.composer { display: flex; gap: 10px; align-items: flex-end; padding: 12px 16px 14px; border-top: 1px solid var(--od-border); }
.composer :deep(.n-input) { flex: 1; }
.composer-btns { flex-shrink: 0; }
.ai-empty { flex: 1; display: flex; align-items: center; justify-content: center; }
.empty-btns { display: flex; gap: 8px; }
.prov-list { display: flex; flex-direction: column; gap: 6px; max-height: 220px; overflow: auto; }
.prov-item { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px; border: 1px solid var(--od-border); border-radius: 8px; flex-wrap: wrap; }
.prov-info { min-width: 0; flex: 1; }
.prov-name { font-weight: 600; font-size: 13.5px; display: flex; align-items: center; gap: 6px; }
.prov-sub { font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.prov-acts { display: flex; gap: 4px; flex-wrap: wrap; }
.prov-form-title { font-weight: 600; font-size: 13.5px; display: flex; align-items: center; flex-wrap: wrap; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.prov-form-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.prov-form-btns { display: flex; gap: 6px; flex-wrap: wrap; }
.footer { display: flex; justify-content: flex-end; }
.user-wrap { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; max-width: 78%; }
.user-wrap .bubble { max-width: 100%; }
.ref-line { display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }
.msg-actions { display: flex; gap: 2px; opacity: 0; transition: opacity .15s; }
.msg-row:hover .msg-actions { opacity: .85; }
.user-actions { justify-content: flex-end; }
.edit-box { width: min(560px, 78vw); display: flex; flex-direction: column; gap: 6px; }
.edit-btns { display: flex; gap: 6px; justify-content: flex-end; }
.summary-card { border: 1px dashed var(--od-border); border-radius: 10px; padding: 8px 12px; background: rgba(47, 111, 237, .04); }
.summary-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.summary-body { margin-top: 6px; }
.summary-code { margin: 4px 0; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--od-border); overflow-x: auto; font-size: 12px; }
.chat-stats { font-size: 12px; white-space: nowrap; }
.composer-wrap { position: relative; border-top: 1px solid var(--od-border); }
.composer-wrap .composer { border-top: none; }
.ref-chips { display: flex; gap: 6px; flex-wrap: wrap; padding: 8px 16px 0; }
.hash-picker { position: absolute; left: 16px; right: 16px; bottom: calc(100% + 4px); max-height: 240px; overflow: auto; background: var(--od-card); border: 1px solid var(--od-border); border-radius: 10px; box-shadow: 0 8px 24px rgba(0, 0, 0, .18); padding: 6px; z-index: 20; }
.hash-title { font-size: 11.5px; padding: 2px 6px 6px; }
.hash-item { display: flex; align-items: center; gap: 8px; padding: 7px 8px; border-radius: 8px; cursor: pointer; font-size: 13px; }
.hash-item:hover { background: var(--od-hover); }
.hash-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hash-empty { font-size: 12px; padding: 6px 8px; }
@media (max-width: 800px) {
  .ai-page { height: auto; }
  .ai-layout { grid-template-columns: 1fr; }
  .ai-side { border-right: none; border-bottom: 1px solid var(--od-border); max-height: 180px; }
  .chat-scroll { min-height: 50vh; }
  .grid2 { grid-template-columns: 1fr; }
}
</style>
