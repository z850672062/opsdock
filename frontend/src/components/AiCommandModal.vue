<template>
  <n-modal :show="show" preset="card" title="AI 兜底生成命令" :style="{ width: '780px', maxWidth: '95vw' }" @update:show="(v: boolean) => emit('update:show', v)">
    <div class="tool-form">
      <n-alert v-if="!hasProvider" type="warning" :bordered="false">
        尚未配置模型服务，请先到「AI 助手 → 模型设置」添加 OpenAI 兼容的模型（如 OpenCode 订阅）。
        <n-button text type="primary" size="tiny" @click="goAi">去配置</n-button>
      </n-alert>

      <div class="grid2">
        <div>
          <div class="tool-label">厂商</div>
          <n-select v-model:value="form.vendor" :options="vendorOptions" />
        </div>
        <div>
          <div class="tool-label">平台 / 型号（可选）</div>
          <n-input v-model:value="form.platform" placeholder="如 S5735 / C9300 / Comware V7" />
        </div>
      </div>
      <div class="grid2">
        <div>
          <div class="tool-label">分类</div>
          <n-select v-model:value="form.category" :options="categoryOptions" />
        </div>
        <div>
          <div class="tool-label">补充要求（可选）</div>
          <n-input v-model:value="form.extra" placeholder="如：管理 VLAN 100，Trunk 不放行 VLAN 1" />
        </div>
      </div>
      <div>
        <div class="tool-label">描述你要生成或修改的配置</div>
        <n-input
          v-model:value="form.description"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 5 }"
          placeholder="例如：创建 VLAN 10、20，把 GE0/0/1-4 划为 access VLAN 10，并配置 VLANIF10 网关 192.168.10.1/24"
        />
      </div>
      <div class="tool-row">
        <n-button type="primary" :loading="loading" :disabled="!hasProvider" @click="generate">
          <template #icon><n-icon :component="SparklesOutline" /></template>{{ result ? '重新生成' : 'AI 生成' }}
        </n-button>
        <span class="muted" style="font-size: 12px">使用默认模型服务生成，结果会记录到命令生成历史</span>
      </div>

      <template v-if="result">
        <n-alert type="warning" :bordered="false">
          以下内容由 AI 生成（{{ result.provider_name }} · {{ result.model }}），未经模板校验，请逐行核对后再使用。
        </n-alert>
        <pre class="result-block ai-out">{{ result.content }}</pre>
        <div class="tool-row">
          <n-button @click="copyContent">
            <template #icon><n-icon :component="CopyOutline" /></template>复制全部内容
          </n-button>
          <n-button @click="copyClean">
            <template #icon><n-icon :component="CopyOutline" /></template>复制代码块命令
          </n-button>
          <n-button type="primary" secondary @click="saving = true">
            <template #icon><n-icon :component="DocumentTextOutline" /></template>另存为模板
          </n-button>
        </div>
        <div v-if="saving" class="save-box">
          <div class="tool-label">模板名称</div>
          <div class="tool-row">
            <n-input v-model:value="tplName" placeholder="如：华为 创建 VLAN 并划分 Access" maxlength="128" style="max-width: 420px" />
            <n-button type="primary" :loading="savingTpl" @click="saveTemplate">保存到自定义模板</n-button>
            <n-button @click="saving = false">取消</n-button>
          </div>
          <div class="muted" style="font-size: 12px">
            保存时会去掉 AI 的说明文字、只保留代码块里的命令；保存后可在「命令生成器 → 模板管理」继续编辑参数与注释。
          </div>
        </div>
      </template>
    </div>
    <template #footer>
      <div class="footer"><n-button @click="emit('update:show', false)">关闭</n-button></div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { CopyOutline, DocumentTextOutline, SparklesOutline } from '@vicons/ionicons5';
import type { AiCommandResult, CommandTemplate } from '../api';
import { aiApi, commandApi } from '../api';
import { CATEGORIES, VENDORS } from '../utils/commandMeta';
import { stripCodeFences } from '../utils/markdown';
import { message } from '../ui';
import { copyText, errorMessage } from '../utils/format';

const props = defineProps<{ show: boolean; presetVendor?: string; presetCategory?: string }>();
const emit = defineEmits<{ (e: 'update:show', v: boolean): void; (e: 'saved', tpl: CommandTemplate): void }>();

const router = useRouter();
const vendorOptions = VENDORS.map((v) => ({ label: v.label, value: v.value }));
const categoryOptions = CATEGORIES.map((c) => ({ label: c.label, value: c.value }));
const hasProvider = ref(false);
const loading = ref(false);
const result = ref<AiCommandResult | null>(null);
const saving = ref(false);
const savingTpl = ref(false);
const tplName = ref('');
const form = reactive({ vendor: 'huawei', platform: '', category: 'other', description: '', extra: '' });

watch(
  () => props.show,
  async (v) => {
    if (!v) return;
    form.vendor = props.presetVendor || 'huawei';
    form.category = props.presetCategory || 'other';
    form.platform = '';
    form.description = '';
    form.extra = '';
    result.value = null;
    saving.value = false;
    savingTpl.value = false;
    tplName.value = '';
    try {
      const list = await aiApi.providers();
      hasProvider.value = list.length > 0;
    } catch {
      hasProvider.value = false;
    }
  },
);

function goAi() {
  emit('update:show', false);
  router.push('/ai');
}

async function generate() {
  if (!form.description.trim()) {
    message.warning('请先描述你要生成的配置');
    return;
  }
  loading.value = true;
  try {
    result.value = await aiApi.commandGenerate({
      vendor: form.vendor, platform: form.platform.trim(), category: form.category,
      description: form.description.trim(), extra: form.extra.trim(),
    });
    saving.value = false;
    tplName.value = `AI - ${form.vendor} - ${form.description.trim().replace(/\s+/g, ' ').slice(0, 18)}`;
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function copyContent() {
  if (!result.value) return;
  const ok = await copyText(result.value.content);
  if (ok) message.success('已复制（含说明文字，粘贴前请自行筛选）');
}
async function copyClean() {
  if (!result.value) return;
  const ok = await copyText(stripCodeFences(result.value.content));
  if (ok) message.success('已复制代码块里的命令');
}

async function saveTemplate() {
  if (!result.value) return;
  const name = tplName.value.trim();
  if (!name) {
    message.warning('请填写模板名称');
    return;
  }
  savingTpl.value = true;
  try {
    const tpl = await commandApi.create({
      name,
      vendor: form.vendor,
      platform: form.platform.trim(),
      category: form.category,
      description: form.description.trim().slice(0, 200),
      params: [],
      body: stripCodeFences(result.value.content),
      risk_level: 'medium',
      risk_note: 'AI 生成，请人工核对后再使用',
      keywords: [],
      examples: [],
    });
    message.success('已保存为自定义模板');
    emit('saved', tpl);
    emit('update:show', false);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    savingTpl.value = false;
  }
}
</script>

<style scoped>
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.ai-out { max-height: 340px; }
.save-box { border: 1px dashed var(--od-border); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; }
.footer { display: flex; justify-content: flex-end; }
@media (max-width: 640px) {
  .grid2 { grid-template-columns: 1fr; }
}
</style>
