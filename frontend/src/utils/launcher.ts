import { launchpadApi, type LauncherAgentConfig, type LocalToolItem } from '../api';

let cachedCfg: LauncherAgentConfig | null = null;

export async function getAgentConfig(force = false): Promise<LauncherAgentConfig> {
  if (!cachedCfg || force) cachedCfg = await launchpadApi.agentConfig();
  return cachedCfg;
}

export function resetAgentConfigCache() {
  cachedCfg = null;
}

export interface PingResult {
  online: boolean;
  version?: string;
  error?: string;
}

/** 探测浏览器所在电脑上的本机启动助手（http://127.0.0.1:<port>/ping）。 */
export async function pingLauncher(port = 18765, timeoutMs = 1500): Promise<PingResult> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/ping?_=${Date.now()}`, {
      signal: ctrl.signal,
      mode: 'cors',
      cache: 'no-store',
    });
    if (!resp.ok) return { online: false, error: `HTTP ${resp.status}` };
    const data = await resp.json();
    if (data?.app !== 'opsdock-launcher') return { online: false, error: '端口被其他程序占用' };
    return { online: true, version: data?.version };
  } catch (e: any) {
    return { online: false, error: e?.name === 'AbortError' ? '连接超时' : '未检测到本机启动助手' };
  } finally {
    clearTimeout(timer);
  }
}

export interface LaunchResult {
  ok: boolean;
  message: string;
  needInstall?: boolean;
}

/** 启动一个本地工具：URL 直接新标签打开；exe / folder 通过本机启动助手执行，并回报后端计数与审计。 */
export async function launchLocalTool(tool: LocalToolItem): Promise<LaunchResult> {
  if (tool.target_type === 'url') {
    window.open(tool.path, '_blank', 'noopener');
    try {
      await launchpadApi.reportLaunched(tool.id, { ok: true, message: 'url' });
    } catch {
      /* ignore */
    }
    return { ok: true, message: '已在新标签打开' };
  }

  let cfg: LauncherAgentConfig;
  try {
    cfg = await getAgentConfig();
  } catch (e: any) {
    return { ok: false, message: '无法获取本机助手配置：' + (e?.message || e) };
  }
  const ping = await pingLauncher(cfg.port);
  if (!ping.online) {
    return { ok: false, message: '本机启动助手未运行', needInstall: true };
  }

  let result: LaunchResult;
  try {
    const resp = await fetch(`http://127.0.0.1:${cfg.port}/launch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-OpsDock-Token': cfg.token },
      body: JSON.stringify({
        tool_id: tool.id,
        name: tool.name,
        target_type: tool.target_type,
        path: tool.path,
        args: tool.args || '',
        workdir: tool.workdir || '',
        run_as_admin: !!tool.run_as_admin,
      }),
    });
    let data: any = null;
    try {
      data = await resp.json();
    } catch {
      /* ignore */
    }
    if (resp.status === 401) {
      result = { ok: false, message: data?.message || '启动助手令牌无效，请在「本机助手设置」复制最新令牌后重新安装助手', needInstall: true };
    } else if (!resp.ok || !data?.ok) {
      result = { ok: false, message: data?.message || `启动助手返回错误（${resp.status}）` };
    } else {
      result = { ok: true, message: data?.message || '已启动' };
    }
  } catch (e: any) {
    result = { ok: false, message: '调用本机启动助手失败：' + (e?.message || e), needInstall: true };
  }
  try {
    await launchpadApi.reportLaunched(tool.id, { ok: result.ok, message: result.message });
  } catch {
    /* ignore */
  }
  return result;
}

export interface PickResult {
  ok: boolean;
  path?: string;
  cancelled?: boolean;
  message?: string;
  needInstall?: boolean;
}

/** 通过本机启动助手弹出 Windows 原生文件 / 文件夹选择框，返回选择的完整本机路径。 */
export async function pickLocalPath(
  kind: 'file' | 'folder',
  opts: { title?: string; initialDir?: string } = {},
): Promise<PickResult> {
  let cfg: LauncherAgentConfig;
  try {
    cfg = await getAgentConfig();
  } catch (e: any) {
    return { ok: false, message: '无法获取本机助手配置：' + (e?.message || e), needInstall: true };
  }
  const ping = await pingLauncher(cfg.port);
  if (!ping.online) return { ok: false, message: '本机启动助手未运行', needInstall: true };
  try {
    const resp = await fetch(`http://127.0.0.1:${cfg.port}/pick`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-OpsDock-Token': cfg.token },
      body: JSON.stringify({ kind, title: opts.title || '', initial_dir: opts.initialDir || '' }),
    });
    let data: any = null;
    try {
      data = await resp.json();
    } catch {
      /* ignore */
    }
    if (resp.status === 401) {
      return { ok: false, message: data?.message || '启动助手令牌无效，请在「本机助手设置」复制最新令牌后重新安装助手', needInstall: true };
    }
    if (resp.status === 404) {
      return { ok: false, message: '本机启动助手版本过旧（不支持浏览选择），请重新运行 install-launcher.ps1 更新助手', needInstall: true };
    }
    if (!resp.ok || !data?.ok) {
      return { ok: false, cancelled: !!data?.cancelled, message: data?.message || `选择失败（${resp.status}）` };
    }
    return { ok: true, path: String(data.path || '') };
  } catch (e: any) {
    return { ok: false, message: '调用本机启动助手失败：' + (e?.message || e), needInstall: true };
  }
}
