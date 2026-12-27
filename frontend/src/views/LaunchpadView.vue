<template>
  <div class="page launchpad-page">
    <div class="page-head">
      <div>
        <h2>本地工具</h2>
        <p class="page-sub">把常用运维软件、自研小工具、网页工具收进一处：点一下就在你当前这台电脑上打开（exe 需先安装轻量「本机启动助手」，只监听 127.0.0.1）</p>
      </div>
      <div class="head-actions">
        <n-tag :type="agent.online ? 'success' : 'default'" :bordered="false" size="small" class="agent-chip" :title="agent.error || ''">
          <span class="dot" :class="{ on: agent.online }"></span>本机助手：{{ agent.online ? '在线' : '未运行' }}
        </n-tag>
        <n-button size="small" :loading="checking" @click="refreshAgent(true)">检测</n-button>
        <n-button size="small" @click="openAgentModal">本机助手设置</n-button>
        <n-button size="small" type="primary" @click="openCreate">+ 新增工具</n-button>
      </div>
    </div>

    <div class="toolbar card-surface">
      <n-input v-model:value="query" clearable placeholder="搜索本地工具（名称 / 说明 / 分类 / 路径）" style="max-width: 360px">
        <template #prefix><n-icon :component="SearchOutline" /></template>
      </n-input>
      <div class="cats">
        <button class="cat-btn" :class="{ active: activeCat === '' }" @click="activeCat = ''">全部</button>
        <button v-for="c in categories" :key="c" class="cat-btn" :class="{ active: activeCat === c }" @click="activeCat = c">{{ c }}</button>
      </div>
    </div>

    <n-alert v-if="!agent.online" type="info" :bordered="false" class="agent-hint">
      当前浏览器所在的电脑还没检测到本机启动助手：exe / 文件夹类工具需要先在右上角「本机助手设置」里下载安装（约 1 分钟）；「网页链接」类型可直接打开。键盘快捷键 <b>Ctrl + K</b> 可随时搜索并启动工具。
    </n-alert>

    <div v-if="groups.length" class="groups">
      <section v-for="g in groups" :key="g.name" class="group">
        <div class="group-title">
          <span>{{ g.name }}</span>
          <span class="muted group-count">{{ g.items.length }}</span>
        </div>
        <div class="tool-grid">
          <div
            v-for="t in g.items"
            :key="t.id"
            class="tool-card"
            :class="{ disabled: !t.enabled, launching: launchingId === t.id }"
            @click="onLaunch(t)"
          >
            <div class="tool-top">
              <div class="tool-emoji">{{ t.icon || '🧰' }}</div>
              <div class="tool-info">
                <div class="tool-name">
                  <span class="name-text">{{ t.name }}</span>
                  <n-tag v-if="t.pinned" size="tiny" type="warning" :bordered="false">置顶</n-tag>
                  <n-tag v-if="!t.enabled" size="tiny" :bordered="false">停用</n-tag>
                  <n-tag v-if="t.run_as_admin" size="tiny" type="error" :bordered="false" title="启动时会弹 UAC 管理员确认">管理员</n-tag>
                </div>
                <div class="tool-desc" :title="t.description || t.path">{{ t.description || t.path }}</div>
              </div>
            </div>
            <div class="tool-foot">
              <span class="tool-meta muted">
                {{ typeLabel(t.target_type) }} · 启动 {{ t.launch_count }} 次<template v-if="t.last_launched_at"> · 最近 {{ fmtTime(t.last_launched_at) }}</template>
              </span>
              <div class="tool-acts" @click.stop>
                <n-button text size="tiny" @click="togglePin(t)">{{ t.pinned ? '取消置顶' : '置顶' }}</n-button>
                <n-button text size="tiny" @click="openEdit(t)">编辑</n-button>
                <n-button text size="tiny" type="error" @click="removeTool(t)">删除</n-button>
              </div>
            </div>
            <div v-if="launchingId === t.id" class="tool-launching"><n-spin size="small" /></div>
          </div>
        </div>
      </section>
    </div>
    <n-empty v-else class="empty" :description="query || activeCat ? '没有匹配的本地工具' : '还没有本地工具'">
      <template #extra>
        <div class="empty-btns">
          <n-button type="primary" @click="openCreate">新增工具</n-button>
          <n-button @click="addPresets">添加常用示例（CrystalDiskInfo / CrystalDiskMark / AIDA64 / Wireshark）</n-button>
        </div>
      </template>
    </n-empty>

    <!-- 新增 / 编辑工具 -->
    <n-modal v-model:show="showForm" preset="card" :title="editingId ? '编辑本地工具' : '新增本地工具'" :style="{ width: '680px', maxWidth: '95vw' }">
      <div class="form-grid">
        <n-form-item label="名称" :show-feedback="false">
          <n-input v-model:value="form.name" placeholder="如：CrystalDiskInfo" maxlength="128" />
        </n-form-item>
        <n-form-item label="分类" :show-feedback="false">
          <n-select v-model:value="form.category" :options="categoryOptions" filterable tag clearable placeholder="选择或输入分类" />
        </n-form-item>
        <n-form-item label="图标" :show-feedback="false" class="span2">
          <div class="icon-row">
            <n-input v-model:value="form.icon" style="width: 84px" maxlength="8" placeholder="🧰" />
            <div class="emoji-quick">
              <button v-for="e in EMOJIS" :key="e" class="emoji-btn" :class="{ on: form.icon === e }" @click="form.icon = e">{{ e }}</button>
            </div>
          </div>
        </n-form-item>
        <n-form-item label="类型" :show-feedback="false">
          <n-select v-model:value="form.target_type" :options="typeOptions" />
        </n-form-item>
        <n-form-item :label="form.target_type === 'url' ? '网址' : form.target_type === 'folder' ? '文件夹路径' : '程序路径（exe）'" :show-feedback="false" class="span2">
          <div class="path-row">
            <n-input v-model:value="form.path" :placeholder="pathPlaceholder" />
            <n-button v-if="form.target_type !== 'url'" :loading="browsing" title="弹出 Windows 文件选择框，自动填入本机完整路径（需要本机启动助手）" @click="browsePath">浏览…</n-button>
          </div>
        </n-form-item>
        <template v-if="form.target_type === 'exe'">
          <n-form-item label="启动参数（可选）" :show-feedback="false">
            <n-input v-model:value="form.args" placeholder="如：--mode fast 或 -n 1" />
          </n-form-item>
          <n-form-item label="工作目录（可选，默认程序所在目录）" :show-feedback="false">
            <n-input v-model:value="form.workdir" placeholder="留空即可" />
          </n-form-item>
        </template>
        <n-form-item label="说明（可选）" :show-feedback="false" class="span2">
          <n-input v-model:value="form.description" maxlength="256" placeholder="一句话说明这个工具用来做什么" />
        </n-form-item>
        <div class="span2 sw-row">
          <n-checkbox v-model:checked="form.run_as_admin" :disabled="form.target_type !== 'exe'">以管理员身份运行（每次启动会弹 UAC）</n-checkbox>
          <n-checkbox v-model:checked="form.pinned">置顶</n-checkbox>
          <n-checkbox v-model:checked="form.enabled">启用</n-checkbox>
        </div>
        <div class="span2 muted form-tip">
          路径支持环境变量，如 <code>%ProgramFiles%\Wireshark\Wireshark.exe</code>、<code>%LOCALAPPDATA%\Programs\xxx\app.exe</code>；每位同事的电脑各自按此路径查找，程序装在不同位置时在各自电脑保持一致或在此调整。
        </div>
      </div>
      <template #footer>
        <div class="footer">
          <n-button @click="showForm = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="saveTool">保存</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 本机助手设置 -->
    <n-modal v-model:show="showAgent" preset="card" title="本机启动助手设置" :style="{ width: '720px', maxWidth: '95vw' }">
      <div class="agent-box">
        <div class="agent-status">
          <n-tag :type="agent.online ? 'success' : 'warning'" :bordered="false">
            本机助手：{{ agent.online ? '在线（v' + (agent.version || '?') + '，端口 ' + agentPort + '）' : '未检测到' }}
          </n-tag>
          <n-button size="small" :loading="checking" @click="refreshAgent(true)">重新检测</n-button>
          <span class="muted">只影响当前浏览器所在的电脑；每位运维同事在自己电脑装一次即可</span>
        </div>

        <n-alert type="info" :bordered="false">
          浏览器不能直接运行 exe，需要在本机运行一个轻量「启动助手」：仅监听 127.0.0.1:{{ agentPort }}，带令牌校验，用 Windows 自带 PowerShell 即可（绿色脚本、自动设置登录自启、托盘图标可退出）。
        </n-alert>

        <ol class="agent-steps">
          <li>
            下载并解压 <b>opsdock-launcher.zip</b>：
            <a :href="launchpadApi.agentDownloadUrl" class="dl-link">
              <n-button size="small" type="primary" secondary>
                <template #icon><n-icon :component="DownloadOutline" /></template>下载启动助手（Windows）
              </n-button>
            </a>
          </li>
          <li>复制下面令牌（提示失效时点「重置令牌」后复制新令牌）</li>
          <li>在解压目录的空白处 Shift + 右键 →「在此处打开 PowerShell 窗口」，执行安装命令（会把助手复制到 <code>%LOCALAPPDATA%\OpsDockLauncher</code> 并设置登录自启）</li>
          <li>右下角出现托盘图标后，点上方「重新检测」显示「在线」，即可回「本地工具」点卡片启动</li>
        </ol>

        <div class="token-row">
          <span class="muted">令牌</span>
          <code class="token-code">{{ agentToken || '加载中…' }}</code>
          <n-button size="small" :disabled="!agentToken" @click="copyToken">复制令牌</n-button>
          <n-button size="small" :disabled="!agentToken" @click="copyInstallCmd">复制安装命令</n-button>
          <n-button size="small" type="error" quaternary @click="rotateToken">重置令牌</n-button>
        </div>
        <pre class="cmd-pre">powershell -ExecutionPolicy Bypass -File .\install-launcher.ps1 -Token "{{ agentToken || '<令牌>' }}"</pre>
        <div class="muted agent-note">
          安全说明：助手只监听本机 127.0.0.1；每次启动请求都要校验令牌（令牌可在上方向重置，旧令牌立即失效）；启动的程序路径以 OpsDock「本地工具」里配置的为准；卸载请运行 uninstall-launcher.ps1。
        </div>
      </div>
      <template #footer>
        <div class="footer"><n-button @click="showAgent = false">关闭</n-button></div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { useRoute } from 'vue-router';
import { DownloadOutline, SearchOutline } from '@vicons/ionicons5';
import { launchpadApi, type LocalToolItem } from '../api';
import { copyText as copyToClipboard, errorMessage } from '../utils/format';
import { getAgentConfig, pingLauncher, pickLocalPath, resetAgentConfigCache, launchLocalTool } from '../utils/launcher';
import { dialog, message } from '../ui';

const EMOJIS = ['🧰', '💽', '📊', '🖥️', '🦈', '🌐', '📡', '🔧', '🛠️', '🤖', '📁', '🔐', '🧪', '📝', '⚡', '🗺️'];
const typeOptions = [
  { label: '程序（exe）', value: 'exe' },
  { label: '文件夹', value: 'folder' },
  { label: '网页链接（新标签打开，无需助手）', value: 'url' },
];

const route = useRoute();
const tools = ref<LocalToolItem[]>([]);
const query = ref('');
const activeCat = ref('');
const launchingId = ref<number | null>(null);
const checking = ref(false);
const agent = reactive<{ online: boolean; version: string; error: string }>({ online: false, version: '', error: '' });
const agentPort = ref(18765);

const showAgent = ref(false);
const agentToken = ref('');

const showForm = ref(false);
const editingId = ref<number | null>(null);
const saving = ref(false);
const browsing = ref(false);
const form = reactive({
  name: '',
  category: '常用软件',
  icon: '🧰',
  description: '',
  target_type: 'exe' as 'exe' | 'folder' | 'url',
  path: '',
  args: '',
  workdir: '',
  run_as_admin: false,
  pinned: false,
  enabled: true,
});

const categories = computed(() => Array.from(new Set(tools.value.map((t) => t.category || '常用软件'))));
const categoryOptions = computed(() => Array.from(new Set([...categories.value, '常用软件', '磁盘检测', '硬件检测', '抓包分析', '自研工具', '网页工具'])).map((c) => ({ label: c, value: c })));
const pathPlaceholder = computed(() => {
  if (form.target_type === 'url') return 'https://example.com/...';
  if (form.target_type === 'folder') return '如：D:\\Tools 或 %USERPROFILE%\\Desktop';
  return '如：%ProgramFiles%\\Wireshark\\Wireshark.exe 或 D:\\Tools\\my-ai.exe';
});

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase();
  return tools.value.filter((t) => {
    if (activeCat.value && (t.category || '常用软件') !== activeCat.value) return false;
    if (!q) return true;
    return [t.name, t.description, t.category, t.path, t.args].some((x) => (x || '').toLowerCase().includes(q));
  });
});
const groups = computed(() => {
  const out: Array<{ name: string; items: LocalToolItem[] }> = [];
  const pinned = filtered.value.filter((t) => t.pinned);
  if (pinned.length) out.push({ name: '置顶', items: pinned });
  const rest = filtered.value.filter((t) => !t.pinned);
  const map = new Map<string, LocalToolItem[]>();
  for (const t of rest) {
    const c = t.category || '常用软件';
    if (!map.has(c)) map.set(c, []);
    map.get(c)!.push(t);
  }
  for (const [name, items] of map) out.push({ name, items });
  return out;
});

function typeLabel(t: string) {
  return t === 'url' ? '网页' : t === 'folder' ? '文件夹' : '程序';
}
function fmtTime(iso: string | null) {
  if (!iso) return '';
  return iso.replace('T', ' ').slice(5, 16);
}

async function loadTools() {
  try {
    tools.value = await launchpadApi.tools();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function refreshAgent(notify = false) {
  checking.value = true;
  try {
    const res = await pingLauncher(agentPort.value);
    agent.online = res.online;
    agent.version = res.version || '';
    agent.error = res.error || '';
    if (notify) {
      if (res.online) message.success('本机启动助手在线');
      else message.warning('未检测到本机启动助手：' + (res.error || '请先安装并启动'));
    }
  } finally {
    checking.value = false;
  }
}

async function loadAgentToken() {
  try {
    const cfg = await getAgentConfig(true);
    agentPort.value = cfg.port;
    agentToken.value = cfg.token;
  } catch (err) {
    message.error(errorMessage(err));
  }
}

async function openAgentModal() {
  showAgent.value = true;
  await refreshAgent();
  await loadAgentToken();
}

async function copyToken() {
  const ok = await copyToClipboard(agentToken.value);
  if (ok) message.success('令牌已复制');
  else message.error('复制失败');
}
async function copyInstallCmd() {
  const cmd = `powershell -ExecutionPolicy Bypass -File .\\install-launcher.ps1 -Token "${agentToken.value}"`;
  const ok = await copyToClipboard(cmd);
  if (ok) message.success('安装命令已复制');
  else message.error('复制失败');
}

function rotateToken() {
  dialog.warning({
    title: '重置令牌',
    content: '重置后旧令牌立即失效：所有已安装本机助手的电脑都需要重新运行安装脚本并填入新令牌，才能继续启动程序。确定重置吗？',
    positiveText: '重置',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const cfg = await launchpadApi.rotateAgentToken();
        resetAgentConfigCache();
        agentToken.value = cfg.token;
        agentPort.value = cfg.port;
        message.success('令牌已重置，请复制新令牌到各电脑重新安装助手');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

async function onLaunch(t: LocalToolItem) {
  if (launchingId.value != null) return;
  if (!t.enabled) {
    message.warning(`「${t.name}」已停用，可在编辑里启用`);
    return;
  }
  launchingId.value = t.id;
  try {
    const res = await launchLocalTool(t);
    if (res.ok) {
      message.success(res.message || `已启动 ${t.name}`);
      await loadTools();
    } else if (res.needInstall) {
      message.warning(res.message + '，请先安装 / 更新本机启动助手');
      await openAgentModal();
    } else {
      message.error(res.message || '启动失败');
      await loadTools();
    }
  } finally {
    launchingId.value = null;
  }
}

function resetForm() {
  Object.assign(form, {
    name: '', category: '常用软件', icon: '🧰', description: '', target_type: 'exe',
    path: '', args: '', workdir: '', run_as_admin: false, pinned: false, enabled: true,
  });
}
function openCreate() {
  editingId.value = null;
  resetForm();
  showForm.value = true;
}
function openEdit(t: LocalToolItem) {
  editingId.value = t.id;
  Object.assign(form, {
    name: t.name, category: t.category, icon: t.icon || '🧰', description: t.description || '',
    target_type: t.target_type, path: t.path, args: t.args || '', workdir: t.workdir || '',
    run_as_admin: !!t.run_as_admin, pinned: !!t.pinned, enabled: !!t.enabled,
  });
  showForm.value = true;
}
async function browsePath() {
  if (browsing.value) return;
  browsing.value = true;
  try {
    const kind = form.target_type === 'folder' ? 'folder' : 'file';
    const initial = form.path.trim() || form.workdir.trim();
    const res = await pickLocalPath(kind, {
      title: kind === 'folder' ? '选择文件夹' : `选择程序${form.name.trim() ? ' - ' + form.name.trim() : ''}`,
      initialDir: initial,
    });
    if (res.ok && res.path) {
      form.path = res.path;
      if (kind === 'file' && !form.name.trim()) {
        const base = res.path.split('\\').pop() || '';
        form.name = base.replace(/\.exe$/i, '') || base;
      }
    } else if (res.cancelled) {
      // 用户取消选择
    } else if (res.needInstall) {
      message.warning((res.message || '本机启动助手未运行') + '，请先在「本机助手设置」安装 / 更新助手；也可以手动粘贴路径');
      await openAgentModal();
    } else {
      message.error(res.message || '选择失败');
    }
  } finally {
    browsing.value = false;
  }
}

async function saveTool() {
  if (!form.name.trim()) return message.warning('请填写名称');
  if (!form.path.trim()) return message.warning(form.target_type === 'url' ? '请填写网址' : '请填写路径');
  saving.value = true;
  try {
    const payload: Record<string, unknown> = {
      name: form.name.trim(), category: (form.category || '').trim() || '常用软件', icon: form.icon || '🧰',
      description: form.description || '', target_type: form.target_type, path: form.path.trim(),
      args: form.target_type === 'exe' ? form.args || '' : '',
      workdir: form.target_type === 'exe' ? form.workdir || '' : '',
      run_as_admin: form.target_type === 'exe' && form.run_as_admin,
      pinned: !!form.pinned, enabled: !!form.enabled,
    };
    if (editingId.value) await launchpadApi.update(editingId.value, payload);
    else await launchpadApi.create(payload);
    message.success('已保存');
    showForm.value = false;
    await loadTools();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    saving.value = false;
  }
}
async function togglePin(t: LocalToolItem) {
  try {
    await launchpadApi.update(t.id, { pinned: !t.pinned });
    await loadTools();
  } catch (err) {
    message.error(errorMessage(err));
  }
}
function removeTool(t: LocalToolItem) {
  dialog.warning({
    title: '删除本地工具',
    content: `确定删除「${t.name}」吗？不会卸载电脑上的程序本身。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await launchpadApi.remove(t.id);
        message.success('已删除');
        await loadTools();
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}
async function addPresets() {
  try {
    const res = await launchpadApi.seedPresets();
    message.success(res.added ? `已添加 ${res.added} 个常用示例` : '常用示例已存在');
    await loadTools();
  } catch (err) {
    message.error(errorMessage(err));
  }
}

onMounted(async () => {
  await loadTools();
  try {
    const cfg = await getAgentConfig(true);
    agentPort.value = cfg.port;
  } catch {
    /* ignore */
  }
  await refreshAgent();
  if (route.query.agent === '1') await openAgentModal();
});
</script>

<style scoped>
.launchpad-page { display: flex; flex-direction: column; gap: 14px; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.agent-chip { display: inline-flex; align-items: center; gap: 6px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #b0b0b0; display: inline-block; }
.dot.on { background: #18a058; box-shadow: 0 0 0 3px rgba(24, 160, 88, .18); }
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; flex-wrap: wrap; }
.cats { display: flex; gap: 6px; flex-wrap: wrap; }
.cat-btn { border: 1px solid var(--od-border); background: transparent; color: var(--od-text); border-radius: 999px; padding: 3px 12px; font-size: 12.5px; cursor: pointer; }
.cat-btn:hover { border-color: var(--od-primary); color: var(--od-primary); }
.cat-btn.active { background: var(--od-primary); border-color: var(--od-primary); color: #fff; }
.agent-hint { font-size: 13px; }
.groups { display: flex; flex-direction: column; gap: 18px; }
.group-title { display: flex; align-items: baseline; gap: 8px; font-weight: 700; font-size: 15px; margin-bottom: 8px; }
.group-count { font-size: 12px; font-weight: 400; }
.tool-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 12px; }
.tool-card { position: relative; border: 1px solid var(--od-border); border-radius: 12px; background: var(--od-card); padding: 12px 12px 9px; cursor: pointer; transition: border-color .15s, box-shadow .15s, transform .1s; display: flex; flex-direction: column; gap: 9px; }
.tool-card:hover { border-color: var(--od-primary); box-shadow: 0 6px 18px rgba(0, 0, 0, .08); }
.tool-card:active { transform: scale(.995); }
.tool-card.disabled { opacity: .55; }
.tool-card.launching { cursor: progress; }
.tool-top { display: flex; gap: 10px; align-items: flex-start; min-width: 0; }
.tool-emoji { width: 42px; height: 42px; border-radius: 10px; background: rgba(47, 111, 237, .1); display: flex; align-items: center; justify-content: center; font-size: 22px; flex-shrink: 0; }
.tool-info { min-width: 0; flex: 1; }
.tool-name { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; font-weight: 600; font-size: 14px; }
.name-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
.tool-desc { font-size: 12px; opacity: .68; margin-top: 3px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; word-break: break-all; }
.tool-foot { display: flex; align-items: center; justify-content: space-between; gap: 6px; border-top: 1px dashed var(--od-border); padding-top: 7px; }
.tool-meta { font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tool-acts { display: flex; gap: 2px; flex-shrink: 0; opacity: 0; transition: opacity .15s; }
.tool-card:hover .tool-acts { opacity: .9; }
.tool-launching { position: absolute; inset: 0; background: rgba(127, 127, 127, .08); border-radius: 12px; display: flex; align-items: center; justify-content: center; }
.empty { padding: 40px 0; }
.empty-btns { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 14px; }
.span2 { grid-column: 1 / -1; }
.icon-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.emoji-quick { display: flex; gap: 4px; flex-wrap: wrap; }
.emoji-btn { border: 1px solid transparent; background: transparent; font-size: 18px; line-height: 1; padding: 4px 5px; border-radius: 8px; cursor: pointer; }
.emoji-btn:hover { background: var(--od-hover); }
.emoji-btn.on { border-color: var(--od-primary); background: rgba(47, 111, 237, .1); }
.sw-row { display: flex; gap: 16px; flex-wrap: wrap; align-items: center; }
.form-tip { font-size: 12px; line-height: 1.6; }
.path-row { display: flex; gap: 8px; align-items: center; width: 100%; }
.path-row :deep(.n-input) { flex: 1; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
.agent-box { display: flex; flex-direction: column; gap: 12px; }
.agent-status { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; }
.agent-steps { margin: 0; padding-left: 20px; font-size: 13.5px; line-height: 1.9; }
.agent-steps code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; background: rgba(127, 127, 127, .14); padding: 1px 5px; border-radius: 4px; }
.dl-link { display: inline-block; margin-left: 6px; text-decoration: none; }
.token-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; }
.token-code { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; background: rgba(127, 127, 127, .12); padding: 4px 8px; border-radius: 6px; word-break: break-all; }
.cmd-pre { margin: 0; padding: 9px 11px; border-radius: 8px; border: 1px solid var(--od-border); background: rgba(127, 127, 127, .06); font-family: ui-monospace, Consolas, monospace; font-size: 12px; white-space: pre-wrap; word-break: break-all; }
.agent-note { font-size: 12px; line-height: 1.6; }
@media (max-width: 720px) {
  .form-grid { grid-template-columns: 1fr; }
}
</style>
