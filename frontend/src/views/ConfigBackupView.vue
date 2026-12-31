<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>配置备份</h2>
        <p class="page-sub">网络设备配置快照 · 华为 / H3C / 思科 / 锐捷 SSH 只读拉取 · 深信服 AC 等网页导出后手工上传 · 内容有变更才存新版本</p>
      </div>
      <div class="head-actions">
        <n-button @click="openGroup(null)">新建分组</n-button>
        <n-button @click="openImport()">从拓扑导入</n-button>
        <n-button type="primary" @click="openDevice(null)">
          <template #icon><n-icon :component="AddOutline" /></template>新增设备
        </n-button>
      </div>
    </div>

    <div v-if="overview" class="stat-grid">
      <div class="stat-card card-surface">
        <div class="stat-label">全部设备</div>
        <div class="stat-value">{{ overview.devices_total }}</div>
        <div class="stat-sub">已启用 {{ overview.devices_enabled }} 台 · {{ overview.groups_total }} 个分组</div>
      </div>
      <div class="stat-card card-surface">
        <div class="stat-label">SSH 自动备份</div>
        <div class="stat-value">{{ overview.ssh_total }}</div>
        <div class="stat-sub">支持华为 / H3C / 思科 / 锐捷</div>
      </div>
      <div class="stat-card card-surface">
        <div class="stat-label">手工上传设备</div>
        <div class="stat-value">{{ overview.upload_total }}</div>
        <div class="stat-sub">深信服 AC 在网页导出后上传</div>
      </div>
      <div class="stat-card card-surface">
        <div class="stat-label">已保存配置版本</div>
        <div class="stat-value">{{ overview.snapshots_total }}</div>
        <div class="stat-sub">占用空间约 {{ fmtBytes(overview.storage_bytes) }}</div>
      </div>
      <div class="stat-card card-surface">
        <div class="stat-label">最近一次备份</div>
        <div class="stat-value stat-value-sm">
          <n-tag v-if="latestRun" size="small" :type="runMeta(latestRun.status).type" :bordered="false">{{ runMeta(latestRun.status).label }}</n-tag>
          <span v-else class="muted">尚未备份</span>
        </div>
        <div class="stat-sub">
          <template v-if="latestRun">{{ fmtDateTime(latestRun.started_at) }} · 新增 {{ latestRun.success_count }} / 无变化 {{ latestRun.unchanged_count }} / 失败 {{ latestRun.failure_count }}</template>
          <template v-else>保存设备后点击上方「备份全部」或手工上传</template>
        </div>
      </div>
    </div>

    <n-alert type="info" :bordered="false" class="notice">
      配置以<strong>明文</strong>保存在本机数据卷的 <code>config-backups</code> 目录（第一版不做静态加密），请妥善保护服务器；建议定期点右上角「导出全部备份 ZIP」另存一份。每台设备保留最近 30 个<strong>有变更</strong>的版本、最多 90 天，最新版永久保留；与最新版内容一致时不重复保存。
    </n-alert>

    <div class="tabbar">
      <div class="tabs">
        <button class="tab-btn" :class="{ active: tab === 'devices' }" @click="tab = 'devices'">设备与分组</button>
        <button class="tab-btn" :class="{ active: tab === 'runs' }" @click="tab = 'runs'">
          备份记录 <span v-if="runs.length" class="tab-count">{{ runs.length }}</span>
        </button>
        <button class="tab-btn" :class="{ active: tab === 'sshkeys' }" @click="tab = 'sshkeys'">
          SSH 密钥 <span v-if="sshKeys.length" class="tab-count">{{ sshKeys.length }}</span>
        </button>
      </div>
      <div class="tab-actions">
        <n-button size="small" :loading="refreshing" @click="refresh">刷新</n-button>
        <n-button size="small" :loading="exporting" :disabled="!overview?.snapshots_total" @click="exportAll">导出全部备份 ZIP</n-button>
      </div>
    </div>

    <div v-if="loading && !overview" class="loading-wrap"><n-spin size="large" /></div>

    <template v-else-if="tab === 'devices'">
      <div class="toolbar card-surface">
        <div class="tb-row">
          <div class="group-chips">
            <button class="chip" :class="{ active: filterGroup === null }" @click="filterGroup = null">
              全部设备 <b>{{ devices.length }}</b>
            </button>
            <button v-for="g in groups" :key="g.id" class="chip" :class="{ active: filterGroup === g.id }" @click="filterGroup = g.id">
              {{ g.name }} <b>{{ g.device_count }}</b>
            </button>
          </div>
          <div v-if="selectedGroup" class="group-actions">
            <span v-if="selectedGroup.description" class="muted group-desc" :title="selectedGroup.description">{{ selectedGroup.description }}</span>
            <n-button size="tiny" :disabled="runBusy || !groupSshCount" @click="runGroup">备份本组（{{ groupSshCount }}）</n-button>
            <n-button size="tiny" @click="openGroup(selectedGroup)">编辑分组</n-button>
            <n-button size="tiny" type="error" quaternary @click="removeGroup(selectedGroup)">删除分组</n-button>
          </div>
        </div>
        <div class="tb-row tb-actions">
          <div class="tb-left">
            <n-input v-model:value="keyword" size="small" clearable placeholder="搜索名称 / 地址 / 型号 / 备注" style="width: 230px">
              <template #prefix><n-icon :component="SearchOutline" /></template>
            </n-input>
            <n-select v-model:value="filterProtocol" size="small" :options="protocolFilterOptions" style="width: 148px" />
          </div>
          <div class="tb-right">
            <n-button size="small" :disabled="runBusy || sshSelectedIds.length === 0" :loading="runRequesting && backingId === null" @click="runSelected">
              备份选中（{{ sshSelectedIds.length }}）
            </n-button>
            <n-button size="small" type="primary" :disabled="runBusy || sshEnabledCount === 0" :loading="runRequesting && backingId === null && sshSelectedIds.length === 0" @click="runAllSsh">
              备份全部 SSH 设备
            </n-button>
            <n-button size="small" type="primary" ghost @click="openDevice(null)">
              <template #icon><n-icon :component="AddOutline" /></template>新增设备
            </n-button>
          </div>
        </div>
        <div class="select-hint muted">
          已选 {{ sshSelectedIds.length }} / {{ readySshDevices.length }} 台可自动备份设备 · 未绑定凭据的 SSH 设备不参与勾选批量备份<span v-if="unboundSshCount">（{{ unboundSshCount }} 台待绑定）</span>
        </div>
      </div>

      <div class="devices-wrap card-surface">
        <div v-if="filteredDevices.length" class="tbl-scroll">
          <div class="dtbl">
            <div class="drow dhead">
              <span class="ck">
                <n-checkbox :checked="allReadyChecked" :indeterminate="someReadyChecked && !allReadyChecked" :disabled="readyFilteredIds.length === 0" @update:checked="toggleAllFiltered" />
              </span>
              <span>设备</span>
              <span>类型 / 厂商</span>
              <span>备份方式 / 凭据</span>
              <span>地址</span>
              <span>分组</span>
              <span>最近备份</span>
              <span>版本</span>
              <span>操作</span>
            </div>
            <div v-for="d in filteredDevices" :key="d.id" class="drow" :class="{ off: !d.enabled }">
              <span class="ck">
                <n-checkbox :checked="selectedIds.includes(d.id)" :disabled="!canSelect(d)" :title="selectHint(d)" @update:checked="(v) => toggleDevice(d.id, v)" />
              </span>
              <span class="d-name">
                <b>{{ d.name }}</b>
                <span class="sub">{{ d.model || '未填写型号' }}<template v-if="!d.enabled"> · 已停用</template></span>
                <span v-if="d.source_topology_id" class="source-chip">来自拓扑</span>
              </span>
              <span class="cell-tags">
                <n-tag size="small" :bordered="false">{{ typeLabel(d.device_type) }}</n-tag>
                <n-tag size="small" :bordered="false">{{ vendorLabel(d.vendor) }}</n-tag>
              </span>
              <span>
                <n-tag size="small" :bordered="false" :type="d.protocol === 'ssh' ? 'info' : 'warning'">{{ protocolLabel(d.protocol) }}</n-tag>
                <span v-if="d.protocol === 'ssh'" class="sub" :class="{ 'warn-text': !d.credential_name }">
                  {{ d.credential_name ? `凭据：${d.credential_name}` : '未绑定凭据，请编辑设备' }}
                </span>
              </span>
              <span class="mono addr">{{ d.protocol === 'ssh' ? `${d.host || '未填写'}:${d.port}` : d.host || '网页后台导出配置' }}</span>
              <span>{{ d.group_name || '未分组' }}</span>
              <span>
                <n-tag size="small" :bordered="false" :type="deviceMeta(d.last_status).type">{{ deviceMeta(d.last_status).label }}</n-tag>
                <span class="sub">{{ d.last_success_at ? fmtDateTime(d.last_success_at) : '尚未成功备份' }}</span>
                <span v-if="d.last_error" class="err-line" :title="d.last_error">{{ d.last_error }}</span>
              </span>
              <span>{{ d.snapshot_count }} 个<n-button size="tiny" text type="primary" style="margin-left: 4px" @click="openSnapshots(d)">查看</n-button></span>
              <span class="d-actions">
                <template v-if="d.protocol === 'ssh'">
                  <n-button size="tiny" :disabled="runBusy || !d.enabled || !d.credential_id" :loading="backingId === d.id" @click="backupOne(d)">备份</n-button>
                </template>
                <template v-else>
                  <n-button size="tiny" type="primary" ghost :disabled="uploadingId !== null" :loading="uploadingId === d.id" @click="triggerUpload(d)">上传配置</n-button>
                </template>
                <n-button v-if="d.protocol === 'ssh' && !d.credential_id" size="tiny" type="warning" ghost @click="openDevice(d)">绑定凭据</n-button>
                <n-button size="tiny" @click="openDevice(d)">编辑</n-button>
                <n-button size="tiny" type="error" quaternary @click="removeDevice(d)">删除</n-button>
              </span>
            </div>
          </div>
        </div>
        <n-empty v-else-if="!loading" :description="devices.length ? '没有符合筛选条件的设备' : '还没有配置备份设备'" style="padding: 44px 0">
          <template #extra>
            <n-space>
              <n-button type="primary" @click="openDevice(null)">新增第一台设备</n-button>
              <n-button @click="openImport()">从拓扑导入</n-button>
              <n-button type="primary" ghost @click="openDevice(null, 'upload')">手工上传设备（深信服 AC 等）</n-button>
            </n-space>
          </template>
        </n-empty>
        <div v-if="filteredDevices.length" class="tbl-foot muted">
          共 {{ filteredDevices.length }} 台（全部 {{ devices.length }} 台） · 手工上传设备先到设备网页导出配置文件，再点「上传配置」；SSH 自动备份只读拉取，不改设备配置。
        </div>
      </div>
      <input ref="fileInput" type="file" class="hidden-file" @change="onFilePicked" />
    </template>

    <template v-else-if="tab === 'runs'">
      <div v-if="runs.length" class="runs-list">
        <div v-for="run in runs" :key="run.id" class="card-surface run-card">
          <div class="run-head">
            <div class="run-title">
              <b>#{{ run.id }}</b>
              <span>{{ run.trigger_type === 'upload' ? '手工上传' : '手动备份' }}</span>
              <n-tag size="small" :type="runMeta(run.status).type" :bordered="false">{{ runMeta(run.status).label }}</n-tag>
              <span v-if="run.status === 'queued' || run.status === 'running'" class="muted">正在自动刷新…</span>
            </div>
            <div class="run-time muted">{{ fmtDateTime(run.started_at) }} · 操作人 {{ run.operator_name || '—' }} · 共 {{ run.total }} 台</div>
          </div>
          <div class="run-counts">
            <span class="ok">新增版本 {{ run.success_count }}</span>
            <span>无变化 {{ run.unchanged_count }}</span>
            <span :class="{ bad: run.failure_count > 0 }">失败 {{ run.failure_count }}</span>
          </div>
          <div class="run-items">
            <div v-for="it in run.items" :key="it.id" class="run-item">
              <span class="ri-name">{{ it.device_name || '（设备已删除）' }}</span>
              <n-tag size="small" :type="itemMeta(it.status).type" :bordered="false">{{ itemMeta(it.status).label }}</n-tag>
              <span class="ri-msg" :class="{ 'ri-error': it.status === 'failed' }">{{ it.message || '—' }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="card-surface">
        <n-empty description="还没有备份记录" style="padding: 44px 0">
          <template #extra><n-button @click="tab = 'devices'">去备份设备</n-button></template>
        </n-empty>
      </div>
    </template>

    <template v-else>
      <div class="card-surface key-intro">
        <div>
          <div class="sec-title">SSH 密钥（推荐）</div>
          <p class="page-sub key-sub">生成专用 Ed25519 / RSA 密钥对，把公钥配置到交换机、路由器、防火墙上的只读账号；私钥只在本机加密保存，页面不会显示。也可以在设备里选用「一键巡检」已有的 SSH 密码 / 私钥凭据。</p>
        </div>
        <n-button type="primary" @click="openKeyModal">
          <template #icon><n-icon :component="KeyOutline" /></template>生成 SSH 密钥
        </n-button>
      </div>
      <div class="card-surface list-wrap">
        <div v-if="sshKeys.length" class="klist">
          <div class="krow khead">
            <span>名称 / 用户名</span><span>类型</span><span>指纹</span><span>创建时间</span><span>操作</span>
          </div>
          <div v-for="k in sshKeys" :key="k.credential_id" class="kitem">
            <div class="krow">
              <span><b>{{ k.name }}</b><span class="sub">{{ k.username }}</span></span>
              <span><n-tag size="small" :bordered="false">{{ k.key_type === 'rsa' ? 'RSA 4096' : 'Ed25519' }}</n-tag></span>
              <span class="mono fp" :title="k.fingerprint">{{ k.fingerprint }}</span>
              <span>{{ fmtDateTime(k.created_at) }}</span>
              <span class="k-actions">
                <n-button size="tiny" @click="copyPublicKey(k.public_key)">复制公钥</n-button>
                <n-button size="tiny" quaternary @click="expandedKeyId = expandedKeyId === k.credential_id ? null : k.credential_id">
                  {{ expandedKeyId === k.credential_id ? '收起' : '查看公钥' }}
                </n-button>
              </span>
            </div>
            <pre v-if="expandedKeyId === k.credential_id" class="pubkey">{{ k.public_key }}</pre>
          </div>
        </div>
        <n-empty v-else description="还没有生成备份专用 SSH 密钥" style="padding: 44px 0">
          <template #extra><n-button type="primary" @click="openKeyModal">生成 SSH 密钥</n-button></template>
        </n-empty>
      </div>
      <n-alert type="info" :bordered="false" style="margin-top: 12px">
        第一版不会自动把公钥写入设备，也不会开启设备的 SSH / 修改配置：请复制公钥，在设备上用管理员手工添加给只读账号，然后到「设备与分组」编辑设备并绑定该密钥凭据。设备需要允许 SSH 登录，命令需为厂商常见只读命令（如 <code>display current-configuration</code> / <code>show running-config</code>）。
      </n-alert>
    </template>

    <!-- 新建 / 编辑分组 -->
    <n-modal v-model:show="showGroupModal" preset="card" :title="editingGroup ? '编辑分组' : '新建分组'" :style="{ width: '460px', maxWidth: '96vw' }">
      <n-form label-placement="top" size="small" @submit.prevent>
        <n-form-item label="分组名称" required>
          <n-input v-model:value="groupForm.name" maxlength="64" placeholder="如：总部 / 分支 / 深信服 AC" @keyup.enter="saveGroup" />
        </n-form-item>
        <n-form-item label="说明（可选）">
          <n-input v-model:value="groupForm.description" maxlength="256" placeholder="如：每周按组备份一次" />
        </n-form-item>
      </n-form>
      <template #footer>
        <div class="footer">
          <n-button @click="showGroupModal = false">取消</n-button>
          <n-button type="primary" :loading="groupSaving" @click="saveGroup">保存</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 新增 / 编辑设备 -->
    <n-modal v-model:show="showDeviceModal" preset="card" :title="editingDevice ? '编辑备份设备' : '新增备份设备'" :style="{ width: '700px', maxWidth: '96vw' }">
      <n-form label-placement="top" size="small" @submit.prevent>
        <div class="grid2">
          <n-form-item label="设备名称" required>
            <n-input v-model:value="deviceForm.name" maxlength="128" placeholder="如：核心交换机 / 深信服 AC" />
          </n-form-item>
          <n-form-item label="备份方式" required>
            <n-radio-group v-model:value="deviceForm.protocol" @update:value="onProtocolChange">
              <n-radio-button value="ssh">SSH 自动备份</n-radio-button>
              <n-radio-button value="upload">网页导出 / 手工上传</n-radio-button>
            </n-radio-group>
          </n-form-item>
        </div>
        <div class="grid2">
          <n-form-item label="厂商" required>
            <n-select v-model:value="deviceForm.vendor" :options="vendorOptions" />
          </n-form-item>
          <n-form-item label="设备类型" required>
            <n-select v-model:value="deviceForm.device_type" :options="deviceTypeOptions" />
          </n-form-item>
        </div>

        <div v-if="deviceForm.protocol === 'ssh'" class="grid2">
          <n-form-item label="管理地址（IP / 主机名）" required>
            <n-input v-model:value="deviceForm.host" maxlength="255" placeholder="如：10.0.0.1" />
          </n-form-item>
          <n-form-item label="SSH 端口">
            <n-input-number v-model:value="deviceForm.port" :min="1" :max="65535" :show-button="false" style="width: 100%" />
          </n-form-item>
        </div>
        <n-form-item v-else label="管理地址 / 设备地址（可选，仅用于识别）">
            <n-input v-model:value="deviceForm.host" maxlength="255" placeholder="如：10.0.0.1" />
        </n-form-item>

        <template v-if="deviceForm.protocol === 'ssh'">
          <n-form-item label="SSH 凭据（只读账号）" required>
            <n-select v-model:value="deviceForm.credential_id" :options="sshCredentialOptions" placeholder="选择 SSH 私钥或 SSH 密码凭据" />
            <template #feedback>
              <span class="muted">没有合适的凭据？<n-button text type="primary" size="tiny" @click="goGenerateKey">去生成 SSH 密钥</n-button>，或到「一键巡检 → 凭据管理」新增 SSH 密码 / 私钥凭据。</span>
            </template>
          </n-form-item>
        </template>

        <div class="grid2">
          <n-form-item label="型号（可选）">
            <n-input v-model:value="deviceForm.model" maxlength="64" placeholder="如：S5735 / RAP2261(G)" />
          </n-form-item>
          <n-form-item label="分组（可选）">
            <n-select v-model:value="deviceForm.group_id" :options="groupOptions" clearable placeholder="不分组" />
          </n-form-item>
        </div>
        <n-form-item label="备注（可选）">
          <n-input v-model:value="deviceForm.notes" type="textarea" maxlength="512" :autosize="{ minRows: 2, maxRows: 4 }" placeholder="如：深信服 AC，网页后台导出配置后在此上传" />
        </n-form-item>
        <n-form-item label="启用">
          <n-switch v-model:value="deviceForm.enabled" />
          <span class="muted switch-tip">{{ deviceForm.protocol === 'ssh' ? '关闭后不参与批量 SSH 备份' : '手工上传设备不受影响，随时可上传' }}</span>
        </n-form-item>

        <n-alert v-if="deviceForm.protocol === 'ssh'" type="info" :bordered="false">
          SSH 自动备份只执行只读命令（关闭分页 + 显示当前配置 / 运行配置），不进入配置模式、不修改设备；账号需有相应只读命令权限。本版仅支持华为、H3C、思科、锐捷的路由器 / 交换机 / 防火墙。
        </n-alert>
        <n-alert v-else type="info" :bordered="false">
          深信服 AC 等请在设备网页后台导出配置文件（如 .cfg / .conf / .zip），保存后回到本页点该设备的「上传配置」；同一份配置不会重复保存版本。本版不接入深信服 SSH，也不包含无线 AP / 瘦 AP 的自动备份。
        </n-alert>
      </n-form>
      <template #footer>
        <div class="footer">
          <n-button @click="showDeviceModal = false">取消</n-button>
          <n-button type="primary" :loading="deviceSaving" @click="saveDevice">保存</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 生成 SSH 密钥 -->
    <n-modal v-model:show="showKeyModal" preset="card" :title="generatedKey ? 'SSH 密钥已生成' : '生成 SSH 密钥'" :style="{ width: '740px', maxWidth: '96vw' }">
      <template v-if="generatedKey">
        <n-alert type="success" :bordered="false">
          密钥对已生成，私钥已加密保存在本机。请复制公钥并添加到目标设备的只读账号，然后编辑备份设备并绑定这个密钥凭据。
        </n-alert>
        <div class="key-result">
          <div class="kr-meta"><b>{{ generatedKey.name }}</b> · 用户名 <code>{{ generatedKey.username }}</code> · {{ generatedKey.key_type === 'rsa' ? 'RSA 4096' : 'Ed25519' }}</div>
          <div class="kr-fp muted">指纹：<code>{{ generatedKey.fingerprint }}</code></div>
          <n-input type="textarea" readonly :value="generatedKey.public_key" :autosize="{ minRows: 3, maxRows: 6 }" class="mono-input" />
        </div>
      </template>
      <n-form v-else label-placement="top" size="small" @submit.prevent>
        <n-form-item label="密钥名称" required>
          <n-input v-model:value="keyForm.name" maxlength="128" placeholder="如：OpsDock 备份密钥" @keyup.enter="saveKey" />
        </n-form-item>
        <div class="grid2">
          <n-form-item label="SSH 用户名" required>
            <n-input v-model:value="keyForm.username" maxlength="64" placeholder="设备上的只读 SSH 账号，如 opsdock-backup" />
          </n-form-item>
          <n-form-item label="密钥类型">
            <n-radio-group v-model:value="keyForm.key_type">
              <n-radio-button value="ed25519">Ed25519（推荐）</n-radio-button>
              <n-radio-button value="rsa">RSA 4096</n-radio-button>
            </n-radio-group>
          </n-form-item>
        </div>
        <n-alert type="info" :bordered="false">
          私钥不会显示在页面，只以加密形式保存在本机数据库（主密钥来自 <code>OPSDOCK_SECRET_KEY</code> 或 <code>data/secret.key</code>）。生成后公钥仍需你手工配置到设备，第一版不会自动登录设备写入。
        </n-alert>
      </n-form>
      <template #footer>
        <div class="footer">
          <template v-if="generatedKey">
            <n-button @click="copyPublicKey(generatedKey.public_key)">复制公钥</n-button>
            <n-button type="primary" @click="showKeyModal = false">完成</n-button>
          </template>
          <template v-else>
            <n-button @click="showKeyModal = false">取消</n-button>
            <n-button type="primary" :loading="keySaving" @click="saveKey">生成密钥</n-button>
          </template>
        </div>
      </template>
    </n-modal>

    <!-- 从拓扑导入 -->
    <n-modal v-model:show="showImport" preset="card" title="从拓扑导入备份设备" :style="{ width: '760px', maxWidth: '96vw' }">
      <template v-if="!importResult">
        <template v-if="topologies.length">
          <div class="grid2">
            <n-form-item label="选择拓扑">
              <n-select v-model:value="importTopologyId" :options="topologyOptions" placeholder="选择拓扑" :disabled="importSaving" @update:value="onImportTopologyChange" />
            </n-form-item>
            <n-form-item label="导入到分组（可选）">
              <n-select v-model:value="importGroupId" :options="groupOptions" clearable placeholder="不分组" :disabled="importSaving" />
            </n-form-item>
          </div>
          <div v-if="importTopology" class="import-box">
            <div class="import-head">
              <span>拓扑节点（已选 {{ importSelected.length }} / {{ importNodes.length }}）</span>
              <n-space :size="6">
                <n-button size="tiny" @click="selectAllImportNodes">全选</n-button>
                <n-button size="tiny" @click="importSelected = []">清空</n-button>
              </n-space>
            </div>
            <n-checkbox-group v-model:value="importSelected" class="import-checks">
              <div v-for="n in importNodes" :key="n.id" class="import-row">
                <n-checkbox :value="String(n.id)">
                  <span class="imp-name">{{ n.name || '未命名设备' }}</span>
                  <n-tag size="small" :bordered="false">{{ nodeTypeLabel(n.type) }}</n-tag>
                  <span class="muted">{{ n.vendor ? vendorLabel(n.vendor) : '未指定厂商' }} · {{ n.mgmt_ip || '无管理 IP' }}</span>
                </n-checkbox>
              </div>
            </n-checkbox-group>
            <div v-if="!importNodes.length" class="muted" style="padding: 12px 0">这个拓扑里还没有节点。</div>
          </div>
          <n-alert type="info" :bordered="false" style="margin-top: 10px">
            华为 / H3C / 思科 / 锐捷的路由器、交换机、防火墙会建为 SSH 自动备份设备（导入后需编辑设备绑定凭据）；深信服 AC 会自动建为「手工上传」设备。无线 AP 第一版不导入；缺少管理 IP 或未指定受支持厂商的节点会跳过并给出原因。
          </n-alert>
        </template>
        <n-empty v-else description="还没有网络拓扑，请先到「拓扑」页面绘制并保存一个拓扑" style="padding: 36px 0">
          <template #extra><n-button @click="goTopology">去拓扑页面</n-button></template>
        </n-empty>
      </template>
      <template v-else>
        <n-alert :type="importResult.created.length ? 'success' : 'warning'" :bordered="false">
          从拓扑导入完成：新建 <b>{{ importResult.created.length }}</b> 台设备，跳过 {{ importResult.skipped.length }} 个节点（共扫描 {{ importResult.total }} 个节点）。
        </n-alert>
        <div v-if="importResult.created.length" class="import-result">
          <div class="import-sub">已导入设备</div>
          <div v-for="d in importResult.created" :key="d.id" class="import-res-row">
            <b>{{ d.name }}</b>
            <n-tag size="small" :bordered="false" :type="d.protocol === 'upload' ? 'warning' : 'info'">{{ protocolLabel(d.protocol) }}</n-tag>
            <span class="muted">{{ deviceLine(d) }}</span>
          </div>
          <div v-if="importResult.created.some((d) => d.protocol === 'ssh')" class="muted import-tip">SSH 设备还未绑定凭据，请在「设备与分组」里点「绑定凭据」后才能自动备份。</div>
        </div>
        <div v-if="importResult.skipped.length" class="import-result">
          <div class="import-sub">跳过明细</div>
          <div v-for="(s, i) in importResult.skipped" :key="i" class="import-skip-row">
            <b>{{ s.name || s.node_id || '—' }}</b>
            <span>{{ s.reason }}</span>
          </div>
        </div>
      </template>
      <template #footer>
        <div class="footer">
          <template v-if="!importResult">
            <n-button @click="showImport = false">取消</n-button>
            <n-button type="primary" :loading="importSaving" :disabled="!importTopology || importSelected.length === 0" @click="doImport">导入所选（{{ importSelected.length }}）</n-button>
          </template>
          <n-button v-else type="primary" @click="showImport = false">完成</n-button>
        </div>
      </template>
    </n-modal>

    <!-- 配置版本 -->
    <n-modal v-model:show="showSnapshots" preset="card" :title="`${snapDevice?.name || ''} · 配置版本`" :style="{ width: '860px', maxWidth: '96vw' }">
      <div v-if="snapsLoading" style="text-align: center; padding: 30px"><n-spin /></div>
      <div v-else-if="snaps.length" class="slist">
        <div class="shead srow">
          <span>备份时间</span><span>来源 / 原文件名</span><span>大小</span><span>SHA-256</span><span>操作</span>
        </div>
        <div v-for="s in snaps" :key="s.id" class="srow">
          <span>{{ fmtDateTime(s.created_at) }}</span>
          <span class="sname-cell">
            <n-tag size="small" :bordered="false" :type="s.source === 'ssh' ? 'info' : 'warning'">{{ s.source === 'ssh' ? 'SSH 自动' : '手工上传' }}</n-tag>
            <span class="sub sname" :title="s.original_name">{{ s.original_name }}</span>
          </span>
          <span>{{ fmtBytes(s.size_bytes) }}</span>
          <span class="mono fp" :title="s.sha256">{{ s.sha256.slice(0, 12) }}…</span>
          <span><n-button size="tiny" :loading="downloadingSnapId === s.id" @click="downloadSnap(s)">下载</n-button></span>
        </div>
      </div>
      <n-empty v-else description="这台设备还没有配置版本" style="padding: 36px 0" />
      <template #footer>
        <div class="snap-foot">
          <span class="muted snap-tip">只保存有变更的版本：与最新版内容一致时只记录「无变化」，不新增快照；最新版永久保留，其余版本最多保留 30 个、90 天。配置明文保存于数据卷 config-backups 目录。</span>
          <n-button @click="showSnapshots = false">关闭</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { AddOutline, KeyOutline, SearchOutline } from '@vicons/ionicons5';
import { credentialApi, topologyApi, type CredentialItem, type TopologyItem } from '../api';
import {
  configBackupApi,
  type BackupDevice,
  type BackupDevicePayload,
  type BackupGroup,
  type BackupImportResult,
  type BackupKeyType,
  type BackupOverview,
  type BackupProtocol,
  type BackupRun,
  type BackupSnapshot,
  type BackupSshKey,
} from '../api/configBackup';
import { dialog, message } from '../ui';
import { copyText, errorMessage, fmtDateTime } from '../utils/format';

type TagType = 'default' | 'primary' | 'info' | 'success' | 'warning' | 'error';
type ImportNode = { id: string; name?: string; type?: string; vendor?: string; mgmt_ip?: string };

const route = useRoute();
const router = useRouter();

const tab = ref<'devices' | 'runs' | 'sshkeys'>('devices');
const loading = ref(true);
const refreshing = ref(false);
const exporting = ref(false);

const overview = ref<BackupOverview | null>(null);
const devices = ref<BackupDevice[]>([]);
const groups = ref<BackupGroup[]>([]);
const runs = ref<BackupRun[]>([]);
const sshKeys = ref<BackupSshKey[]>([]);
const credentials = ref<CredentialItem[]>([]);
const topologies = ref<TopologyItem[]>([]);

const filterGroup = ref<number | null>(null);
const filterProtocol = ref<'all' | 'ssh' | 'upload'>('all');
const keyword = ref('');
const selectedIds = ref<number[]>([]);
const expandedKeyId = ref<number | null>(null);

const runRequesting = ref(false);
const backingId = ref<number | null>(null);
const pollingRunId = ref<number | null>(null);
const uploadingId = ref<number | null>(null);
const uploadTargetId = ref<number | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);
const downloadingSnapId = ref<number | null>(null);

let alive = true;
let pollTimer: number | null = null;

const protocolFilterOptions = [
  { label: '全部备份方式', value: 'all' },
  { label: 'SSH 自动备份', value: 'ssh' },
  { label: '网页导出 / 手工上传', value: 'upload' },
];

const groupOptions = computed(() => groups.value.map((g) => ({ label: `${g.name}（${g.device_count}）`, value: g.id })));
const topologyOptions = computed(() => topologies.value.map((t) => ({ label: `${t.name}（${(t.data?.nodes || []).length} 个节点）`, value: t.id })));
const sshCredentialOptions = computed(() =>
  credentials.value
    .filter((c) => c.type === 'ssh_key' || c.type === 'ssh_password')
    .map((c) => ({
      label: `${c.name}（${c.type === 'ssh_key' ? 'SSH 密钥' : 'SSH 密码'} · ${c.username || '—'}）`,
      value: c.id,
    })),
);

const selectedGroup = computed(() => groups.value.find((g) => g.id === filterGroup.value) || null);
const latestRun = computed(() => overview.value?.last_run || runs.value[0] || null);
const runBusy = computed(() => pollingRunId.value !== null || runs.value.some((r) => r.status === 'queued' || r.status === 'running'));

function canSelect(d: BackupDevice): boolean {
  return d.protocol === 'ssh' && d.enabled && !!d.credential_id;
}
function selectHint(d: BackupDevice): string {
  if (d.protocol !== 'ssh') return '手工上传设备在行内直接上传配置文件';
  if (!d.enabled) return '设备已停用，不参与自动备份';
  if (!d.credential_id) return '请先编辑设备并绑定 SSH 凭据';
  return '';
}
const readySshDevices = computed(() => devices.value.filter(canSelect));
const sshEnabledCount = computed(() => devices.value.filter((d) => d.protocol === 'ssh' && d.enabled).length);
const unboundSshCount = computed(() => devices.value.filter((d) => d.protocol === 'ssh' && d.enabled && !d.credential_id).length);
const groupSshCount = computed(() => {
  if (filterGroup.value === null) return 0;
  return devices.value.filter((d) => d.group_id === filterGroup.value && d.protocol === 'ssh' && d.enabled).length;
});
const sshSelectedIds = computed(() => readySshDevices.value.filter((d) => selectedIds.value.includes(d.id)).map((d) => d.id));

const filteredDevices = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return devices.value.filter((d) => {
    if (filterGroup.value !== null && d.group_id !== filterGroup.value) return false;
    if (filterProtocol.value !== 'all' && d.protocol !== filterProtocol.value) return false;
    if (!kw) return true;
    return [d.name, d.host, d.model, d.notes, d.vendor, d.group_name, d.credential_name, d.device_type]
      .filter(Boolean)
      .some((s) => String(s).toLowerCase().includes(kw));
  });
});
const readyFilteredIds = computed(() => filteredDevices.value.filter(canSelect).map((d) => d.id));
const allReadyChecked = computed(() => readyFilteredIds.value.length > 0 && readyFilteredIds.value.every((id) => selectedIds.value.includes(id)));
const someReadyChecked = computed(() => readyFilteredIds.value.some((id) => selectedIds.value.includes(id)));

const importTopology = computed(() => topologies.value.find((t) => t.id === importTopologyId.value) || null);
const importNodes = computed<ImportNode[]>(() => {
  const nodes = (importTopology.value?.data?.nodes || []) as unknown as ImportNode[];
  return nodes.filter((n) => n && n.id);
});

function toggleDevice(id: number, checked: boolean) {
  const set = new Set(selectedIds.value);
  if (checked) set.add(id);
  else set.delete(id);
  selectedIds.value = [...set];
}
function toggleAllFiltered(checked: boolean) {
  const set = new Set(selectedIds.value);
  for (const id of readyFilteredIds.value) {
    if (checked) set.add(id);
    else set.delete(id);
  }
  selectedIds.value = [...set];
}

const labels: Record<string, string> = {
  huawei: '华为',
  h3c: 'H3C',
  cisco: '思科',
  ruijie: '锐捷',
  sangfor: '深信服',
  other: '其他',
  router: '路由器',
  switch: '交换机',
  firewall: '防火墙',
  ac: '无线 AC',
  ap: '无线 AP',
  server: '服务器',
  terminal: '终端',
  storage: '存储/NAS',
  custom: '自定义',
};
function vendorLabel(v?: string | null): string {
  if (!v) return '未指定';
  return labels[v.toLowerCase()] || v;
}
function typeLabel(v?: string | null): string {
  if (!v) return '其他';
  return labels[v.toLowerCase()] || v;
}
function nodeTypeLabel(v?: string | null): string {
  return typeLabel(v);
}
function protocolLabel(v: string): string {
  return v === 'ssh' ? 'SSH 自动备份' : '网页导出 / 手工上传';
}

function deviceMeta(status: string): { label: string; type: TagType } {
  switch (status) {
    case 'success':
      return { label: '成功', type: 'success' };
    case 'unchanged':
      return { label: '无变化', type: 'info' };
    case 'failed':
      return { label: '失败', type: 'error' };
    case 'partial':
      return { label: '部分失败', type: 'warning' };
    default:
      return { label: '未备份', type: 'default' };
  }
}
function runMeta(status: string): { label: string; type: TagType } {
  switch (status) {
    case 'queued':
      return { label: '排队中', type: 'default' };
    case 'running':
      return { label: '备份中', type: 'info' };
    case 'success':
      return { label: '成功', type: 'success' };
    case 'partial':
      return { label: '部分成功', type: 'warning' };
    case 'failed':
      return { label: '失败', type: 'error' };
    default:
      return { label: status, type: 'default' };
  }
}
function itemMeta(status: string): { label: string; type: TagType } {
  switch (status) {
    case 'queued':
      return { label: '排队中', type: 'default' };
    case 'running':
      return { label: '执行中', type: 'info' };
    case 'success':
      return { label: '已保存', type: 'success' };
    case 'unchanged':
      return { label: '无变化', type: 'default' };
    case 'failed':
      return { label: '失败', type: 'error' };
    default:
      return { label: status, type: 'default' };
  }
}

function fmtBytes(n?: number | null): string {
  const v = Number(n || 0);
  if (v < 1024) return `${v} B`;
  if (v < 1024 * 1024) return `${(v / 1024).toFixed(1)} KB`;
  if (v < 1024 * 1024 * 1024) return `${(v / 1024 / 1024).toFixed(1)} MB`;
  return `${(v / 1024 / 1024 / 1024).toFixed(2)} GB`;
}
function deviceLine(d: BackupDevice): string {
  if (d.protocol === 'upload') return `深信服 AC · 网页导出后手工上传${d.host ? ` · ${d.host}` : ''}`;
  return `${vendorLabel(d.vendor)} ${typeLabel(d.device_type)} · ${d.host || '未填写地址'}:${d.port}`;
}

function upsertRun(run: BackupRun) {
  const idx = runs.value.findIndex((r) => r.id === run.id);
  if (idx >= 0) runs.value[idx] = run;
  else runs.value.unshift(run);
}

async function loadAll(silent = false) {
  if (!silent) loading.value = true;
  try {
    const [ov, dv, gr, rn, keys, creds] = await Promise.all([
      configBackupApi.overview(),
      configBackupApi.devices(),
      configBackupApi.groups(),
      configBackupApi.runs(50),
      configBackupApi.sshKeys(),
      credentialApi.list(),
    ]);
    overview.value = ov;
    devices.value = dv;
    groups.value = gr;
    runs.value = rn;
    sshKeys.value = keys;
    credentials.value = creds;
    const selectable = new Set(dv.filter(canSelect).map((d) => d.id));
    selectedIds.value = selectedIds.value.filter((id) => selectable.has(id));
    if (filterGroup.value !== null && !gr.some((g) => g.id === filterGroup.value)) filterGroup.value = null;
    ensurePolling();
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function refresh() {
  refreshing.value = true;
  try {
    await loadAll(true);
  } finally {
    refreshing.value = false;
  }
}

function ensurePolling() {
  if (!alive) return;
  if (pollTimer !== null || pollingRunId.value !== null) return;
  const active = runs.value.find((r) => r.status === 'queued' || r.status === 'running');
  if (!active) return;
  pollTimer = window.setTimeout(() => {
    pollTimer = null;
    void pollRun(active.id);
  }, 350);
}

function announceRun(run: BackupRun) {
  const parts: string[] = [];
  if (run.success_count) parts.push(`新增 ${run.success_count} 个版本`);
  if (run.unchanged_count) parts.push(`${run.unchanged_count} 台无变化`);
  if (run.failure_count) parts.push(`${run.failure_count} 台失败`);
  const detail = parts.join('，') || '没有执行设备';
  if (run.status === 'success') {
    if (run.success_count) message.success(`备份完成：${detail}`);
    else message.info(`备份完成：${detail}`);
  } else if (run.status === 'failed') {
    message.error(`备份失败：${detail}，请查看备份记录里的失败原因`);
  } else if (run.status === 'partial') {
    message.warning(`部分完成：${detail}，请查看备份记录`);
  }
}

async function pollRun(id: number) {
  if (!alive || pollingRunId.value !== null) return;
  pollingRunId.value = id;
  try {
    const run = await configBackupApi.run(id);
    if (!alive) return;
    upsertRun(run);
    if (run.status === 'queued' || run.status === 'running') {
      pollTimer = window.setTimeout(() => {
        pollTimer = null;
        pollingRunId.value = null;
        void pollRun(id);
      }, 800);
      return;
    }
    pollingRunId.value = null;
    await loadAll(true);
    if (!alive) return;
    announceRun(run);
    if (run.failure_count > 0 || run.status === 'failed' || run.status === 'partial') tab.value = 'runs';
    ensurePolling();
  } catch (err) {
    pollingRunId.value = null;
    if (alive) message.error(errorMessage(err));
  }
}

async function doRun(payload: { device_ids?: number[]; group_ids?: number[] }, oneId?: number) {
  if (runBusy.value) {
    message.warning('已有备份任务正在进行，请等待完成');
    return;
  }
  runRequesting.value = true;
  if (oneId !== undefined) backingId.value = oneId;
  try {
    const run = await configBackupApi.startRun(payload);
    upsertRun(run);
    selectedIds.value = [];
    message.info(run.total > 0 ? `已开始备份 ${run.total} 台设备…` : '备份任务已创建');
    ensurePolling();
    if (!pollingRunId.value && pollTimer === null) await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    runRequesting.value = false;
    backingId.value = null;
  }
}

function runSelected() {
  const ids = [...sshSelectedIds.value];
  if (!ids.length) return;
  void doRun({ device_ids: ids });
}
function runAllSsh() {
  if (!sshEnabledCount.value) return;
  if (unboundSshCount.value > 0) {
    dialog.warning({
      title: '备份全部 SSH 设备',
      content: `有 ${unboundSshCount.value} 台已启用的 SSH 设备还没有绑定凭据，本次备份会把它们记为失败。是否继续？`,
      positiveText: '继续备份',
      negativeText: '取消',
      onPositiveClick: () => {
        void doRun({});
      },
    });
    return;
  }
  void doRun({});
}
function runGroup() {
  if (filterGroup.value === null || !groupSshCount.value) return;
  void doRun({ group_ids: [filterGroup.value] });
}
function backupOne(d: BackupDevice) {
  if (!canSelect(d)) return;
  void doRun({ device_ids: [d.id] }, d.id);
}

// ---------- 分组 ----------
const showGroupModal = ref(false);
const editingGroup = ref<BackupGroup | null>(null);
const groupSaving = ref(false);
const groupForm = reactive({ name: '', description: '' });
function openGroup(g: BackupGroup | null) {
  editingGroup.value = g;
  groupForm.name = g?.name || '';
  groupForm.description = g?.description || '';
  showGroupModal.value = true;
}
async function saveGroup() {
  const name = groupForm.name.trim();
  if (!name) {
    message.warning('请填写分组名称');
    return;
  }
  groupSaving.value = true;
  try {
    if (editingGroup.value) await configBackupApi.updateGroup(editingGroup.value.id, { name, description: groupForm.description.trim() });
    else {
      const g = await configBackupApi.createGroup({ name, description: groupForm.description.trim() });
      filterGroup.value = g.id;
    }
    message.success('分组已保存');
    showGroupModal.value = false;
    await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    groupSaving.value = false;
  }
}
function removeGroup(g: BackupGroup | null) {
  if (!g) return;
  dialog.warning({
    title: '删除分组',
    content: `确定删除分组「${g.name}」吗？组内设备与配置版本不会删除，设备会变为「未分组」。`,
    positiveText: '删除分组',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await configBackupApi.removeGroup(g.id);
        if (filterGroup.value === g.id) filterGroup.value = null;
        message.success('分组已删除');
        await loadAll(true);
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

// ---------- 设备 ----------
const showDeviceModal = ref(false);
const editingDevice = ref<BackupDevice | null>(null);
const deviceSaving = ref(false);
const deviceForm = reactive({
  name: '',
  protocol: 'ssh' as BackupProtocol,
  vendor: 'h3c',
  device_type: 'switch',
  model: '',
  host: '',
  port: 22 as number | null,
  credential_id: null as number | null,
  group_id: null as number | null,
  enabled: true,
  notes: '',
});

const vendorOptions = computed(() =>
  deviceForm.protocol === 'ssh'
    ? [
        { label: '华为（Huawei）', value: 'huawei' },
        { label: 'H3C（新华三）', value: 'h3c' },
        { label: '思科（Cisco）', value: 'cisco' },
        { label: '锐捷（Ruijie）', value: 'ruijie' },
      ]
    : [
        { label: '深信服（Sangfor，网页导出后手工上传）', value: 'sangfor' },
        { label: '其他（手工上传）', value: 'other' },
      ],
);
const deviceTypeOptions = computed(() =>
  deviceForm.protocol === 'ssh'
    ? [
        { label: '路由器', value: 'router' },
        { label: '交换机', value: 'switch' },
        { label: '防火墙', value: 'firewall' },
      ]
    : [
        { label: '无线 AC', value: 'ac' },
        { label: '路由器', value: 'router' },
        { label: '交换机', value: 'switch' },
        { label: '防火墙', value: 'firewall' },
        { label: '其他', value: 'other' },
      ],
);

function openDevice(d: BackupDevice | null, preferProtocol?: BackupProtocol) {
  editingDevice.value = d;
  if (d) {
    deviceForm.name = d.name;
    deviceForm.protocol = d.protocol;
    deviceForm.vendor = d.vendor || (d.protocol === 'ssh' ? 'h3c' : 'other');
    deviceForm.device_type = d.device_type || (d.protocol === 'ssh' ? 'switch' : 'other');
    deviceForm.model = d.model || '';
    deviceForm.host = d.host || '';
    deviceForm.port = d.port || 22;
    deviceForm.credential_id = d.credential_id ?? null;
    deviceForm.group_id = d.group_id ?? null;
    deviceForm.enabled = d.enabled;
    deviceForm.notes = d.notes || '';
  } else {
    const proto = preferProtocol || 'ssh';
    deviceForm.name = '';
    deviceForm.protocol = proto;
    deviceForm.vendor = proto === 'ssh' ? 'h3c' : 'sangfor';
    deviceForm.device_type = proto === 'ssh' ? 'switch' : 'ac';
    deviceForm.model = '';
    deviceForm.host = '';
    deviceForm.port = 22;
    deviceForm.credential_id = null;
    deviceForm.group_id = filterGroup.value;
    deviceForm.enabled = true;
    deviceForm.notes = '';
  }
  showDeviceModal.value = true;
}

function onProtocolChange(v: unknown) {
  const proto = (v === 'upload' ? 'upload' : 'ssh') as BackupProtocol;
  deviceForm.protocol = proto;
  deviceForm.credential_id = null;
  if (proto === 'upload') {
    deviceForm.vendor = 'sangfor';
    deviceForm.device_type = 'ac';
  } else {
    deviceForm.vendor = 'h3c';
    deviceForm.device_type = 'switch';
    if (!deviceForm.port) deviceForm.port = 22;
  }
}

function goGenerateKey() {
  showDeviceModal.value = false;
  tab.value = 'sshkeys';
  openKeyModal();
}

async function saveDevice() {
  const name = deviceForm.name.trim();
  if (!name) {
    message.warning('请填写设备名称');
    return;
  }
  if (deviceForm.protocol === 'ssh') {
    if (!deviceForm.host.trim()) {
      message.warning('SSH 自动备份需要填写设备管理地址');
      return;
    }
    if (!deviceForm.credential_id) {
      message.warning('请绑定 SSH 凭据；还没有的话可以点击「去生成 SSH 密钥」');
      return;
    }
  }
  const payload: BackupDevicePayload = {
    name,
    protocol: deviceForm.protocol,
    vendor: deviceForm.vendor,
    device_type: deviceForm.device_type,
    model: deviceForm.model.trim(),
    host: deviceForm.host.trim(),
    port: Number(deviceForm.port) || 22,
    credential_id: deviceForm.protocol === 'ssh' ? deviceForm.credential_id : null,
    group_id: deviceForm.group_id ?? null,
    enabled: deviceForm.enabled,
    notes: deviceForm.notes.trim(),
  };
  deviceSaving.value = true;
  try {
    if (editingDevice.value) await configBackupApi.updateDevice(editingDevice.value.id, payload);
    else await configBackupApi.createDevice(payload);
    message.success('设备已保存');
    showDeviceModal.value = false;
    await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    deviceSaving.value = false;
  }
}

function removeDevice(d: BackupDevice) {
  dialog.warning({
    title: '删除备份设备',
    content: `确定删除「${d.name}」吗？它的 ${d.snapshot_count} 个配置版本也会一并删除且不可恢复。建议先点右上角「导出全部备份 ZIP」留存。`,
    positiveText: '删除设备与版本',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await configBackupApi.removeDevice(d.id);
        selectedIds.value = selectedIds.value.filter((id) => id !== d.id);
        message.success('已删除');
        await loadAll(true);
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}

// ---------- 手工上传 ----------
function triggerUpload(d: BackupDevice) {
  if (uploadingId.value !== null) return;
  uploadTargetId.value = d.id;
  void nextTick(() => fileInput.value?.click());
}
async function onFilePicked(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files && input.files[0];
  const deviceId = uploadTargetId.value;
  input.value = '';
  uploadTargetId.value = null;
  if (!file || !deviceId) return;
  uploadingId.value = deviceId;
  const dev = devices.value.find((d) => d.id === deviceId);
  try {
    const res = await configBackupApi.uploadConfig(deviceId, file);
    if (res.changed) message.success(`配置已保存：${dev?.name || '设备'}（${file.name}）`);
    else message.info(`配置与最新版本一致，未新增版本：${dev?.name || '设备'}（${file.name}）`);
    await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
    try {
      await loadAll(true);
    } catch {
      /* ignore */
    }
  } finally {
    uploadingId.value = null;
  }
}

// ---------- 版本 / 下载 / 导出 ----------
const showSnapshots = ref(false);
const snapDevice = ref<BackupDevice | null>(null);
const snaps = ref<BackupSnapshot[]>([]);
const snapsLoading = ref(false);

async function openSnapshots(d: BackupDevice) {
  snapDevice.value = d;
  snaps.value = [];
  showSnapshots.value = true;
  snapsLoading.value = true;
  try {
    snaps.value = await configBackupApi.snapshots(d.id);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    snapsLoading.value = false;
  }
}
async function downloadSnap(s: BackupSnapshot) {
  if (downloadingSnapId.value !== null) return;
  downloadingSnapId.value = s.id;
  try {
    await configBackupApi.downloadSnapshot(s);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    downloadingSnapId.value = null;
  }
}
async function exportAll() {
  if (exporting.value) return;
  exporting.value = true;
  try {
    await configBackupApi.exportZip();
    message.success('已开始下载 ZIP 备份包');
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    exporting.value = false;
  }
}

// ---------- SSH 密钥 ----------
const showKeyModal = ref(false);
const keySaving = ref(false);
const generatedKey = ref<BackupSshKey | null>(null);
const keyForm = reactive({ name: 'OpsDock 备份密钥', username: 'opsdock-backup', key_type: 'ed25519' as BackupKeyType });

function openKeyModal() {
  generatedKey.value = null;
  keyForm.name = 'OpsDock 备份密钥';
  keyForm.username = 'opsdock-backup';
  keyForm.key_type = 'ed25519';
  showKeyModal.value = true;
}
watch(showKeyModal, (visible) => {
  if (!visible) generatedKey.value = null;
});
async function saveKey() {
  if (!keyForm.name.trim()) {
    message.warning('请填写密钥名称');
    return;
  }
  if (!keyForm.username.trim()) {
    message.warning('请填写 SSH 用户名');
    return;
  }
  keySaving.value = true;
  try {
    const key = await configBackupApi.generateSshKey({
      name: keyForm.name.trim(),
      username: keyForm.username.trim(),
      key_type: keyForm.key_type,
    });
    generatedKey.value = key;
    message.success('SSH 密钥已生成，请复制公钥并配置到设备');
    await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    keySaving.value = false;
  }
}
async function copyPublicKey(text: string) {
  const ok = await copyText(text);
  if (ok) message.success('公钥已复制，请在设备上配置给只读账号');
  else message.error('浏览器不允许自动复制，请点「查看公钥」后手动复制');
}

// ---------- 拓扑导入 ----------
const showImport = ref(false);
const importTopologyId = ref<number | null>(null);
const importGroupId = ref<number | null>(null);
const importSelected = ref<string[]>([]);
const importResult = ref<BackupImportResult | null>(null);
const importSaving = ref(false);

function selectAllImportNodes() {
  importSelected.value = importNodes.value.map((n) => String(n.id));
}
function onImportTopologyChange() {
  selectAllImportNodes();
}
async function openImport(topologyId?: number) {
  importResult.value = null;
  importSaving.value = false;
  try {
    topologies.value = await topologyApi.list();
  } catch (err) {
    message.error(errorMessage(err));
  }
  if (!topologies.value.length) {
    importTopologyId.value = null;
    importSelected.value = [];
    showImport.value = true;
    return;
  }
  const validPreferred = topologyId !== undefined && topologies.value.some((t) => t.id === topologyId);
  importTopologyId.value = validPreferred ? Number(topologyId) : topologies.value[0].id;
  importGroupId.value = filterGroup.value;
  selectAllImportNodes();
  showImport.value = true;
}
async function doImport() {
  if (!importTopologyId.value) {
    message.warning('请选择拓扑');
    return;
  }
  if (!importSelected.value.length) {
    message.warning('请至少勾选一个节点');
    return;
  }
  importSaving.value = true;
  try {
    const res = await configBackupApi.importTopology({
      topology_id: importTopologyId.value,
      node_ids: [...importSelected.value],
      group_id: importGroupId.value ?? null,
    });
    importResult.value = res;
    if (res.created.length) message.success(`已从拓扑导入 ${res.created.length} 台设备`);
    else message.warning('没有新导入的设备，请查看跳过原因');
    await loadAll(true);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    importSaving.value = false;
  }
}
function goTopology() {
  showImport.value = false;
  void router.push('/topology');
}

onMounted(async () => {
  alive = true;
  await loadAll();
  if (route.query.import === '1' && route.query.topology_id) {
    const tid = Number(route.query.topology_id);
    await openImport(Number.isFinite(tid) && tid > 0 ? tid : undefined);
    void router.replace({ path: '/config-backups' });
  }
});
onUnmounted(() => {
  alive = false;
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer);
    pollTimer = null;
  }
});
</script>

<style scoped>
.page { max-width: 1440px; }
.head-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.loading-wrap { display: flex; justify-content: center; padding: 80px 0; }

.stat-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
.stat-card { padding: 14px 16px; min-height: 88px; }
.stat-label { font-size: 12px; opacity: .62; margin-bottom: 6px; }
.stat-value { font-size: 26px; font-weight: 700; line-height: 1.15; letter-spacing: -.5px; }
.stat-value-sm { font-size: 15px; min-height: 30px; display: flex; align-items: center; }
.stat-sub { margin-top: 6px; font-size: 12px; opacity: .62; line-height: 1.45; }
.notice { margin-bottom: 14px; font-size: 13px; line-height: 1.6; }
.notice code, .key-intro code, .n-alert code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }

.tabbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; border-bottom: 1px solid var(--od-border); margin-bottom: 14px; flex-wrap: wrap; }
.tabs { display: flex; gap: 4px; }
.tab-btn {
  appearance: none; background: transparent; border: none; border-bottom: 2px solid transparent; color: var(--od-text);
  font-size: 14px; padding: 9px 12px 8px; cursor: pointer; opacity: .7; display: inline-flex; align-items: center; gap: 6px;
}
.tab-btn:hover { opacity: 1; }
.tab-btn.active { color: var(--od-primary); border-bottom-color: var(--od-primary); opacity: 1; font-weight: 600; }
.tab-count { font-size: 11px; padding: 0 6px; border-radius: 9px; background: var(--od-hover); line-height: 18px; opacity: .8; }
.tab-actions { display: flex; gap: 8px; padding-bottom: 6px; }

.toolbar { padding: 12px 14px; margin-bottom: 12px; display: flex; flex-direction: column; gap: 10px; }
.tb-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.tb-actions { align-items: center; }
.tb-left, .tb-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.group-chips { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.chip {
  appearance: none; border: 1px solid var(--od-border); background: transparent; color: var(--od-text);
  border-radius: 16px; padding: 4px 11px; font-size: 12.5px; cursor: pointer; white-space: nowrap;
}
.chip b { font-weight: 600; opacity: .55; margin-left: 3px; }
.chip:hover { background: var(--od-hover); }
.chip.active { border-color: var(--od-primary); color: var(--od-primary); background: rgba(47, 111, 237, .1); }
.chip.active b { opacity: .8; }
.group-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.group-desc { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.select-hint { font-size: 12px; padding-left: 2px; }

.devices-wrap { padding: 0; overflow: hidden; }
.tbl-scroll { overflow-x: auto; }
.dtbl { min-width: 1240px; }
.drow {
  display: grid;
  grid-template-columns: 30px minmax(150px, 1.15fr) 122px 178px 140px 84px 180px 98px 226px;
  gap: 8px; align-items: center; padding: 11px 14px; border-bottom: 1px solid var(--od-border); font-size: 13px;
}
.drow:last-child { border-bottom: none; }
.drow.dhead { font-size: 12px; opacity: .6; font-weight: 600; padding-top: 10px; padding-bottom: 10px; }
.drow.off .d-name, .drow.off .cell-tags, .drow.off .addr { opacity: .62; }
.ck { display: flex; align-items: center; justify-content: center; }
.d-name { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.d-name b { font-size: 13.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sub { display: block; font-size: 11.5px; opacity: .62; line-height: 1.45; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-chip { align-self: flex-start; font-size: 10.5px; color: var(--od-primary); background: rgba(47, 111, 237, .1); border-radius: 4px; padding: 1px 5px; margin-top: 1px; }
.cell-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.addr { font-size: 12px; word-break: break-all; }
.warn-text { color: #d9911a; opacity: .95; }
.err-line { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font-size: 11px; color: #d03050; line-height: 1.4; margin-top: 2px; }
.d-actions { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.tbl-foot { padding: 9px 14px; border-top: 1px solid var(--od-border); font-size: 12px; line-height: 1.5; }
.hidden-file { display: none; }

.runs-list { display: flex; flex-direction: column; gap: 12px; }
.run-card { padding: 14px 16px; }
.run-head { display: flex; justify-content: space-between; gap: 10px; align-items: baseline; flex-wrap: wrap; }
.run-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13.5px; }
.run-title b { font-size: 15px; }
.run-time { font-size: 12px; }
.run-counts { display: flex; gap: 14px; font-size: 12.5px; margin: 8px 0 10px; opacity: .8; }
.run-counts .ok { color: #18a058; }
.run-counts .bad { color: #d03050; }
.run-items { border-top: 1px solid var(--od-border); }
.run-item { display: grid; grid-template-columns: minmax(130px, 200px) 74px minmax(0, 1fr); gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px dashed var(--od-border); font-size: 12.5px; }
.run-item:last-child { border-bottom: none; }
.ri-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ri-msg { line-height: 1.5; word-break: break-word; opacity: .82; }
.ri-error { color: #d03050; opacity: 1; }

.key-intro { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 16px; margin-bottom: 12px; flex-wrap: wrap; }
.sec-title { font-size: 15px; font-weight: 600; }
.key-sub { max-width: 880px; line-height: 1.55; }
.list-wrap { padding: 0; overflow: hidden; }
.klist { overflow-x: auto; }
.krow { display: grid; grid-template-columns: minmax(160px, 1.1fr) 90px minmax(190px, 1.5fr) 140px 150px; gap: 10px; align-items: center; padding: 10px 14px; font-size: 13px; min-width: 840px; }
.krow.khead { font-size: 12px; opacity: .6; font-weight: 600; border-bottom: 1px solid var(--od-border); }
.kitem { border-bottom: 1px solid var(--od-border); }
.kitem:last-child { border-bottom: none; }
.kitem .krow { border-bottom: none; }
.fp { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.k-actions { display: flex; gap: 4px; align-items: center; }
.pubkey { margin: 0 14px 10px; padding: 10px 12px; border-radius: 6px; background: var(--od-hover); font-family: ui-monospace, Consolas, monospace; font-size: 12px; word-break: break-all; white-space: pre-wrap; line-height: 1.55; user-select: all; }

.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.footer { display: flex; justify-content: flex-end; gap: 8px; }
.switch-tip { margin-left: 10px; font-size: 12px; }
.sub { font-size: 11.5px; opacity: .62; }

.import-box { border: 1px solid var(--od-border); border-radius: 8px; padding: 10px 12px; }
.import-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 13px; font-weight: 600; margin-bottom: 6px; }
.import-checks { display: flex; flex-direction: column; gap: 2px; max-height: 280px; overflow-y: auto; padding-right: 4px; }
.import-row { padding: 5px 2px; border-bottom: 1px dashed var(--od-border); font-size: 13px; }
.import-row:last-child { border-bottom: none; }
.imp-name { font-weight: 600; margin-right: 6px; }
.import-row .muted { margin-left: 6px; font-size: 12px; }
.import-result { margin-top: 12px; }
.import-sub { font-size: 12.5px; font-weight: 600; opacity: .7; margin-bottom: 6px; }
.import-res-row, .import-skip-row { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; font-size: 12.5px; padding: 5px 0; border-bottom: 1px dashed var(--od-border); }
.import-skip-row span { opacity: .8; line-height: 1.5; }
.import-tip { margin-top: 6px; line-height: 1.5; font-size: 12px; }

.key-result { margin-top: 12px; }
.kr-meta { font-size: 13px; margin-bottom: 4px; }
.kr-meta code, .kr-fp code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.kr-fp { font-size: 12px; margin-bottom: 8px; word-break: break-all; }
.mono-input :deep(textarea) { font-family: ui-monospace, Consolas, monospace; font-size: 12px; line-height: 1.55; }

.slist { overflow-x: auto; }
.srow { display: grid; grid-template-columns: 132px minmax(200px, 1.5fr) 80px 120px 70px; gap: 10px; align-items: center; padding: 9px 4px; border-bottom: 1px solid var(--od-border); font-size: 12.5px; min-width: 680px; }
.srow:last-child { border-bottom: none; }
.shead { font-size: 12px; opacity: .6; font-weight: 600; }
.sname-cell { min-width: 0; }
.sname { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.snap-foot { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.snap-tip { font-size: 12px; line-height: 1.55; text-align: left; }
@media (max-width: 1100px) {
  .stat-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 720px) {
  .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid2 { grid-template-columns: 1fr; }
  .snap-foot { flex-direction: column; align-items: flex-start; }
}
</style>
