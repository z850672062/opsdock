<template>
  <div class="page">
    <div class="back-row">
      <n-button text @click="router.push('/commands')">← 返回模板库</n-button>
    </div>

    <n-spin :show="loading">
      <template v-if="tpl">
        <div class="gen-head">
          <div class="gen-tags">
            <n-tag size="small" :type="vendorTagType(tpl.vendor)" :bordered="false">{{ vendorLabel(tpl.vendor) }}</n-tag>
            <n-tag size="small" :bordered="false">{{ categoryLabel(tpl.category) }}</n-tag>
            <n-tag size="small" :type="riskTagType(tpl.risk_level)" :bordered="false">{{ riskLabel(tpl.risk_level) }}</n-tag>
            <span class="muted">{{ tpl.platform }}</span>
            <span v-if="!tpl.is_builtin" class="muted">· 自定义模板</span>
          </div>
          <h2>{{ tpl.name }}</h2>
          <p class="page-sub">{{ tpl.description }}</p>
        </div>

        <n-alert
          v-if="tpl.risk_level !== 'low'"
          :type="tpl.risk_level === 'high' ? 'error' : 'warning'"
          :bordered="false"
          style="margin-bottom: 14px"
        >
          <b>{{ riskLabel(tpl.risk_level) }}：</b>{{ tpl.risk_note || '请核对配置后再执行。' }}
        </n-alert>

        <div class="gen-layout">
          <section class="card-surface pad">
            <h3 class="sec-title">填写参数</h3>
            <n-form v-if="tpl.params.length" label-placement="top" size="medium" @submit.prevent>
              <n-form-item v-for="p in tpl.params" :key="p.key" :label="p.label" :required="!!p.required">
                <n-select v-if="p.type === 'select'" v-model:value="form[p.key]" :options="selectOptions(p)" />
                <n-input-number
                  v-else-if="p.type === 'number'"
                  v-model:value="form[p.key]"
                  :min="p.min"
                  :max="p.max"
                  :placeholder="p.placeholder || ''"
                  style="width: 220px"
                />
                <n-switch v-else-if="p.type === 'switch'" v-model:value="form[p.key]" />
                <n-input
                  v-else
                  v-model:value="form[p.key]"
                  :placeholder="p.placeholder || ''"
                  :type="p.type === 'port_list' || p.type === 'vlan_list' ? 'textarea' : 'text'"
                  :autosize="p.type === 'port_list' || p.type === 'vlan_list' ? { minRows: 2, maxRows: 4 } : undefined"
                />
                <template v-if="p.help"><div class="param-help muted">{{ p.help }}</div></template>
              </n-form-item>
              <n-button type="primary" size="large" :loading="rendering" @click="generate">生成配置</n-button>
            </n-form>
            <div v-else>
              <p class="muted" style="margin-top: 0">该模板无需参数，直接点击生成即可。</p>
              <n-button type="primary" size="large" :loading="rendering" @click="generate">生成命令</n-button>
            </div>
          </section>

          <section class="card-surface pad result-panel">
            <div class="result-head">
              <h3 class="sec-title" style="margin: 0">生成结果</h3>
              <n-radio-group v-if="result" v-model:value="view" size="small">
                <n-radio-button value="annotated">带注释讲解版</n-radio-button>
                <n-radio-button value="clean">纯命令版</n-radio-button>
              </n-radio-group>
            </div>

            <template v-if="result">
              <div class="view-hint muted">
                {{ view === 'annotated' ? '阅读用：包含 # 行注释与说明，不建议整段粘贴到设备 CLI。' : '粘贴用：已去除注释行，可直接复制到设备 CLI。' }}
              </div>
              <pre class="cmd-pre">{{ shown }}</pre>

              <n-checkbox v-if="needAck" v-model:checked="acked" style="margin: 10px 0 4px">
                我已核对以上配置，确认复制（{{ riskLabel(tpl.risk_level) }}操作）
              </n-checkbox>

              <div class="result-actions">
                <n-button type="primary" :disabled="needAck && !acked" @click="copyShown">
                  <template #icon><n-icon :component="CopyOutline" /></template>
                  复制{{ view === 'clean' ? '纯命令' : '当前内容' }}
                </n-button>
                <n-button :disabled="needAck && !acked" @click="copyClean">复制纯命令（无注释）</n-button>
              </div>
              <div class="muted" style="font-size: 12px; margin-top: 8px">
                已自动保存到生成历史；本工具不会连接或下发到任何设备。
              </div>
            </template>
            <n-empty v-else description="填写左侧参数后点击生成" size="small" style="padding: 48px 0" />
          </section>
        </div>

        <div class="ai-card card-surface">
          <div>
            <div class="ai-title"><n-icon :component="SparklesOutline" /> 没有合适的模板？用 AI 兜底生成</div>
            <div class="muted" style="font-size: 13px">
              描述需求，由 AI 按所选厂商生成配置（带水印提示，人工核对后可另存为模板）。
            </div>
          </div>
          <n-button type="primary" secondary @click="showAiModal = true">AI 生成配置</n-button>
        </div>
        <AiCommandModal v-model:show="showAiModal" :preset-vendor="tpl.vendor" :preset-category="tpl.category" />
      </template>

      <div v-else-if="!loading" class="card-surface pad">
        <n-empty description="模板不存在或已停用">
          <template #extra><n-button @click="router.push('/commands')">返回模板库</n-button></template>
        </n-empty>
      </div>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { CopyOutline, SparklesOutline } from '@vicons/ionicons5';
import type { CommandRenderResult, CommandTemplate, TemplateParamDef } from '../api';
import { commandApi } from '../api';
import AiCommandModal from '../components/AiCommandModal.vue';
import { categoryLabel, riskLabel, riskTagType, vendorLabel, vendorTagType } from '../utils/commandMeta';
import { message } from '../ui';
import { copyText, errorMessage } from '../utils/format';

const route = useRoute();
const router = useRouter();
const tpl = ref<CommandTemplate | null>(null);
const loading = ref(true);
const rendering = ref(false);
const result = ref<CommandRenderResult | null>(null);
const showAiModal = ref(false);
const view = ref<'annotated' | 'clean'>('annotated');
const acked = ref(false);
const form = reactive<Record<string, any>>({});

const needAck = computed(() => tpl.value?.risk_level === 'high');
const shown = computed(() => (result.value ? (view.value === 'clean' ? result.value.clean : result.value.annotated) : ''));

function initForm() {
  const t = tpl.value;
  if (!t) return;
  for (const k of Object.keys(form)) delete form[k];
  for (const p of t.params) {
    if (p.type === 'number') {
      form[p.key] = p.default === undefined || p.default === null || p.default === '' ? null : Number(p.default);
    } else if (p.type === 'switch') {
      form[p.key] = !!p.default;
    } else if (p.type === 'select') {
      form[p.key] = p.default !== undefined && p.default !== null ? String(p.default) : p.options?.[0]?.value ?? '';
    } else {
      form[p.key] = p.default !== undefined && p.default !== null ? String(p.default) : '';
    }
  }
}

function selectOptions(p: TemplateParamDef) {
  return (p.options || []).map((o) =>
    typeof o === 'string' ? { label: String(o), value: String(o) } : { label: o.label, value: String(o.value) },
  );
}

function buildParams(): Record<string, any> {
  const out: Record<string, any> = {};
  for (const p of tpl.value?.params || []) {
    const v = form[p.key];
    if (p.type === 'number') {
      if (v !== null && v !== undefined && v !== '') out[p.key] = Number(v);
    } else if (p.type === 'switch') {
      out[p.key] = !!v;
    } else {
      out[p.key] = v ?? '';
    }
  }
  return out;
}

async function generate() {
  if (!tpl.value) return;
  rendering.value = true;
  try {
    result.value = await commandApi.render(tpl.value.id, buildParams());
    view.value = 'annotated';
    acked.value = false;
    message.success('已生成（已保存到生成历史）');
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    rendering.value = false;
  }
}

async function copyShown() {
  if (!result.value) return;
  const ok = await copyText(shown.value);
  if (ok) {
    message.success(
      view.value === 'clean' ? '已复制纯命令，可粘贴到设备 CLI' : '已复制（含注释，粘贴前请去掉 # 注释行）',
    );
  } else {
    message.error('复制失败');
  }
}

async function copyClean() {
  if (!result.value) return;
  const ok = await copyText(result.value.clean);
  if (ok) message.success('已复制纯命令，可粘贴到设备 CLI');
  else message.error('复制失败');
}

async function load() {
  loading.value = true;
  result.value = null;
  try {
    tpl.value = await commandApi.get(Number(route.params.id));
    initForm();
    const pf = route.query.prefill;
    if (typeof pf === 'string' && pf) {
      try {
        const data = JSON.parse(pf);
        for (const p of tpl.value.params) {
          if (!(p.key in data)) continue;
          const v = data[p.key];
          if (p.type === 'number') {
            const n = Number(v);
            if (!Number.isNaN(n)) form[p.key] = n;
          } else if (p.type === 'switch') {
            form[p.key] = !!v;
          } else if (p.type === 'select') {
            const allowed = (p.options || []).map((o) => String(typeof o === 'object' ? o.value : o));
            if (allowed.includes(String(v))) form[p.key] = String(v);
          } else {
            form[p.key] = String(v);
          }
        }
        await generate();
        return;
      } catch {
        /* ignore bad prefill */
      }
    }
    const hid = route.query.history;
    if (hid) {
      try {
        const hist = await commandApi.history(50);
        const item = hist.find((h) => String(h.id) === String(hid));
        if (item) {
          for (const [k, v] of Object.entries(item.params || {})) {
            if (k in form) form[k] = v;
          }
          await generate();
        }
      } catch {
        /* ignore */
      }
    }
  } catch {
    tpl.value = null;
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.back-row { margin-bottom: 8px; }
.gen-head { margin-bottom: 12px; }
.gen-head h2 { margin: 8px 0 2px; font-size: 20px; }
.gen-tags { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; }
.pad { padding: 18px 20px; }
.sec-title { margin: 0 0 12px; font-size: 15px; font-weight: 600; }
.gen-layout { display: grid; grid-template-columns: minmax(300px, 1fr) minmax(0, 1.25fr); gap: 14px; align-items: start; }
.param-help { font-size: 12px; margin-top: 4px; width: 100%; }
.result-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }
.view-hint { font-size: 12px; margin-bottom: 8px; }
.cmd-pre {
  margin: 0; padding: 14px; border-radius: 10px; border: 1px solid var(--od-border);
  background: rgba(127, 127, 127, .07); font-family: ui-monospace, "Cascadia Code", Consolas, Menlo, monospace;
  font-size: 13px; line-height: 1.65; white-space: pre; overflow: auto; max-height: 460px; min-height: 160px;
}
.result-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.ai-card { margin-top: 14px; padding: 14px 18px; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.ai-title { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 600; margin-bottom: 4px; }
@media (max-width: 900px) { .gen-layout { grid-template-columns: 1fr; } }
</style>
