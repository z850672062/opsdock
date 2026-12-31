from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _clean_url(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    if not v:
        return None
    if len(v) > 2048:
        raise ValueError("URL 过长（最多 2048 字符）")
    low = v.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        raise ValueError("URL 需以 http:// 或 https:// 开头")
    return v


def _normalize_tags(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        v = [part for part in v.replace("，", ",").split(",")]
    out: list[str] = []
    for item in v:
        t = str(item).strip()[:24]
        if t and t not in out:
            out.append(t)
    return out[:10]


# ---------- auth ----------

class AuthStatusOut(BaseModel):
    initialized: bool
    site_name: str = "OpsDock"
    version: str = "0.1.0"


class PasscodeIn(BaseModel):
    passcode: str = Field(min_length=6, max_length=64)


class ChangePasscodeIn(BaseModel):
    old_passcode: str = Field(min_length=1, max_length=64)
    new_passcode: str = Field(min_length=6, max_length=64)


class UserOut(ORMModel):
    id: int
    username: str
    display_name: str
    role: str


# ---------- settings ----------

class SettingsOut(BaseModel):
    site_name: str
    timezone: str
    theme: str
    version: str


class SettingsPatch(BaseModel):
    site_name: str | None = Field(default=None, min_length=1, max_length=64)
    timezone: str | None = Field(default=None, max_length=64)
    theme: Literal["light", "dark", "system"] | None = None


# ---------- categories & links ----------

class CategoryIn(BaseModel):
    scope: Literal["link", "tool"] = "link"
    name: str = Field(min_length=1, max_length=64)
    parent_id: int | None = None
    sort_order: int | None = None


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    parent_id: int | None = None
    sort_order: int | None = None


class CategoryOut(ORMModel):
    id: int
    scope: str
    name: str
    parent_id: int | None
    sort_order: int


class LinkIn(BaseModel):
    kind: Literal["portal", "tool"] = "portal"
    category_id: int | None = None
    name: str = Field(min_length=1, max_length=128)
    url: str
    url_internal: str | None = None
    url_external: str | None = None
    description: str = Field(default="", max_length=512)
    tags: list[str] = Field(default_factory=list)
    icon_type: Literal["auto", "custom", "none"] = "auto"
    icon_url: str | None = None
    is_pinned: bool = False
    sort_order: int | None = None

    @field_validator("url")
    @classmethod
    def _v_url(cls, v: str) -> str:
        cleaned = _clean_url(v)
        if not cleaned:
            raise ValueError("URL 不能为空")
        return cleaned

    @field_validator("url_internal", "url_external")
    @classmethod
    def _v_optional_url(cls, v: str | None) -> str | None:
        return _clean_url(v)

    @field_validator("tags", mode="before")
    @classmethod
    def _v_tags(cls, v: Any) -> list[str]:
        return _normalize_tags(v)


class LinkUpdate(BaseModel):
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)
    url: str | None = None
    url_internal: str | None = None
    url_external: str | None = None
    description: str | None = Field(default=None, max_length=512)
    tags: list[str] | None = None
    icon_type: Literal["auto", "custom", "none"] | None = None
    icon_url: str | None = None
    is_pinned: bool | None = None
    sort_order: int | None = None

    @field_validator("url")
    @classmethod
    def _v_url(cls, v: str | None) -> str | None:
        return _clean_url(v)

    @field_validator("url_internal", "url_external")
    @classmethod
    def _v_optional_url(cls, v: str | None) -> str | None:
        return _clean_url(v)

    @field_validator("tags", mode="before")
    @classmethod
    def _v_tags(cls, v: Any) -> list[str] | None:
        if v is None:
            return None
        return _normalize_tags(v)


class LinkOut(ORMModel):
    id: int
    kind: str
    category_id: int | None
    name: str
    url: str
    url_internal: str | None
    url_external: str | None
    description: str
    tags: list[str]
    icon_type: str
    icon_url: str | None
    sort_order: int
    is_pinned: bool
    click_count: int
    last_accessed_at: datetime | None
    status: str
    status_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReorderItem(BaseModel):
    id: int
    sort_order: int
    category_id: int | None = None


class ReorderIn(BaseModel):
    items: list[ReorderItem]


class ImportJsonIn(BaseModel):
    data: dict[str, Any]
    mode: Literal["merge", "replace"] = "merge"


class ImportResultOut(BaseModel):
    categories_created: int = 0
    links_created: int = 0
    links_skipped: int = 0


class BookmarkPreviewItem(BaseModel):
    index: int
    title: str
    url: str
    folder: str
    exists: bool


class BookmarkPreviewOut(BaseModel):
    items: list[BookmarkPreviewItem]
    total: int
    skipped: int


class BookmarkImportOut(BaseModel):
    categories_created: int = 0
    links_created: int = 0
    links_skipped: int = 0


# ---------- audit ----------

class AuditOut(ORMModel):
    id: int
    ts: datetime
    username: str | None
    source: str
    action: str
    resource_type: str | None
    resource_id: str | None
    summary: str
    result: str


class AuditPageOut(BaseModel):
    items: list[AuditOut]
    total: int
    page: int
    page_size: int


# ---------- network tools ----------

class DnsIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    record_type: Literal["A", "AAAA", "CNAME", "MX", "TXT", "NS"] = "A"


class DnsOut(BaseModel):
    records: list[str]
    elapsed_ms: int


class TcpCheckIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    timeout: float = Field(default=5.0, ge=0.5, le=30)


class TcpCheckOut(BaseModel):
    ok: bool
    latency_ms: int | None = None
    error: str | None = None


class SslCertIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=443, ge=1, le=65535)
    timeout: float = Field(default=6.0, ge=0.5, le=30)


class SslCertOut(BaseModel):
    subject: dict[str, str]
    issuer: dict[str, str]
    not_before: str
    not_after: str
    days_remaining: int
    san: list[str]
    serial: str


class HttpHeadIn(BaseModel):
    url: str
    method: Literal["GET", "HEAD"] = "GET"
    timeout: float = Field(default=8.0, ge=1, le=30)

    @field_validator("url")
    @classmethod
    def _v_url(cls, v: str) -> str:
        cleaned = _clean_url(v)
        if not cleaned:
            raise ValueError("URL 不能为空")
        return cleaned


class HttpHeadOut(BaseModel):
    status_code: int
    final_url: str
    redirects: int
    elapsed_ms: int
    headers: dict[str, str]


class SystemInfoOut(BaseModel):
    version: str
    links: int
    tools: int
    categories: int
    audits: int


# ---------- command templates ----------

VendorLiteral = Literal["huawei", "h3c", "cisco", "ruijie"]
RiskLiteral = Literal["low", "medium", "high"]


class CommandTemplateIn(BaseModel):
    slug: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=1, max_length=128)
    vendor: VendorLiteral
    platform: str = Field(default="", max_length=64)
    category: str = Field(default="other", max_length=32)
    keywords: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=512)
    params: list[dict[str, Any]] = Field(default_factory=list)
    body: str = Field(min_length=1)
    clean_body: str | None = None
    risk_level: RiskLiteral = "low"
    risk_note: str = Field(default="", max_length=512)
    examples: list[dict[str, Any]] = Field(default_factory=list)
    version: str = Field(default="1.0", max_length=16)
    author: str = Field(default="", max_length=64)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("模板名称不能为空")
        return v

    @field_validator("keywords", mode="before")
    @classmethod
    def _v_keywords(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            v = [part.strip() for part in v.replace("，", ",").split(",")]
        out: list[str] = []
        for item in v:
            t = str(item).strip()[:32]
            if t and t not in out:
                out.append(t)
        return out[:20]

    @field_validator("category", "platform")
    @classmethod
    def _v_strip(cls, v: str | None) -> str:
        return (v or "").strip()[:64]


class CommandTemplateUpdate(BaseModel):
    slug: str | None = Field(default=None, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=128)
    vendor: VendorLiteral | None = None
    platform: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=32)
    keywords: list[str] | None = None
    description: str | None = Field(default=None, max_length=512)
    params: list[dict[str, Any]] | None = None
    body: str | None = None
    clean_body: str | None = None
    risk_level: RiskLiteral | None = None
    risk_note: str | None = Field(default=None, max_length=512)
    examples: list[dict[str, Any]] | None = None
    version: str | None = Field(default=None, max_length=16)
    author: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None

    @field_validator("keywords", mode="before")
    @classmethod
    def _v_keywords(cls, v: Any) -> list[str] | None:
        if v is None:
            return None
        return CommandTemplateIn._v_keywords(v)


class CommandTemplateOut(ORMModel):
    id: int
    slug: str
    name: str
    vendor: str
    platform: str
    category: str
    keywords: list[str]
    description: str
    params: list[dict[str, Any]]
    body: str
    clean_body: str | None
    risk_level: str
    risk_note: str
    examples: list[dict[str, Any]]
    is_builtin: bool
    enabled: bool
    version: str
    author: str
    created_at: datetime
    updated_at: datetime


class CommandRenderIn(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


class CommandRenderOut(BaseModel):
    annotated: str
    clean: str
    template_id: int
    template_name: str
    vendor: str
    risk_level: str
    risk_note: str


class CommandHistoryOut(ORMModel):
    id: int
    template_id: int | None
    template_name: str
    vendor: str
    params: dict[str, Any]
    output: str
    source: str
    created_at: datetime


class TemplateImportIn(BaseModel):
    data: Any
    mode: Literal["skip", "overwrite"] = "skip"


class TemplateImportOut(BaseModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0


# ---------- topology ----------

class TopologyNode(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: str = Field(default="switch", max_length=24)
    name: str = Field(default="", max_length=128)
    vendor: str = Field(default="", max_length=24)
    model: str = Field(default="", max_length=64)
    mgmt_ip: str = Field(default="", max_length=64)
    link_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=1000)
    x: float = 0
    y: float = 0

    @field_validator("tags", mode="before")
    @classmethod
    def _v_tags(cls, v: Any) -> list[str]:
        return _normalize_tags(v)


class TopologyEdge(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)
    source_port: str = Field(default="", max_length=64)
    target_port: str = Field(default="", max_length=64)
    bandwidth: str = Field(default="", max_length=32)
    description: str = Field(default="", max_length=256)
    label: str = Field(default="", max_length=64)
    agg_group: str = Field(default="", max_length=32)
    color: str = Field(default="", max_length=16)
    dashed: bool = False
    width: float = Field(default=1.6, ge=0.5, le=8)


class TopologyData(BaseModel):
    version: int = 1
    nodes: list[TopologyNode] = Field(default_factory=list)
    edges: list[TopologyEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_refs(self) -> "TopologyData":
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("节点 id 不能重复")
        edge_ids = [e.id for e in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("连线 id 不能重复")
        id_set = set(ids)
        for e in self.edges:
            if e.source not in id_set or e.target not in id_set:
                raise ValueError("连线引用了不存在的节点")
            if e.source == e.target:
                raise ValueError("连线不能连接同一个节点")
        return self


class TopologyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=512)
    data: TopologyData | None = None

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("拓扑名称不能为空")
        return v


class TopologyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    data: TopologyData | None = None
    version: int | None = None


class TopologyImportIn(BaseModel):
    data: Any


class TopologyOut(ORMModel):
    id: int
    name: str
    description: str
    data: dict[str, Any]
    version: int
    created_at: datetime
    updated_at: datetime
    updated_by: str | None


# ---------- inspection ----------

CredentialTypeLiteral = Literal["ssh_password", "ssh_key", "snmp_v2c", "snmp_v3"]
TargetTypeLiteral = Literal["url", "port", "server_ssh", "netdev_snmp", "netdev_ssh"]
CheckStatusLiteral = Literal["OK", "WARN", "FAIL", "ERROR"]


class CredentialIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    type: CredentialTypeLiteral
    username: str = Field(default="", max_length=64)
    secret: str = Field(default="", max_length=16384)
    passphrase: str = Field(default="", max_length=1024)
    extra: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("凭据名称不能为空")
        return v


class CredentialUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    username: str | None = Field(default=None, max_length=64)
    secret: str | None = Field(default=None, max_length=16384)
    passphrase: str | None = Field(default=None, max_length=1024)
    extra: dict[str, Any] | None = None


class CredentialOut(BaseModel):
    id: int
    name: str
    type: str
    username: str
    secret_set: bool
    passphrase_set: bool
    extra: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class TargetIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    type: TargetTypeLiteral
    host: str = Field(default="", max_length=512)
    port: int | None = Field(default=None, ge=1, le=65535)
    link_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    credential_id: int | None = None
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("目标名称不能为空")
        return v

    @field_validator("tags", mode="before")
    @classmethod
    def _v_tags(cls, v: Any) -> list[str]:
        return _normalize_tags(v)


class TargetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    type: TargetTypeLiteral | None = None
    host: str | None = Field(default=None, max_length=512)
    port: int | None = Field(default=None, ge=1, le=65535)
    link_id: int | None = None
    tags: list[str] | None = None
    credential_id: int | None = None
    enabled: bool | None = None
    config: dict[str, Any] | None = None

    @field_validator("tags", mode="before")
    @classmethod
    def _v_tags(cls, v: Any) -> list[str] | None:
        if v is None:
            return None
        return _normalize_tags(v)


class TargetOut(ORMModel):
    id: int
    name: str
    type: str
    host: str
    port: int | None
    link_id: int | None
    tags: list[str]
    credential_id: int | None
    enabled: bool
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ScheduleIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    cron: str = Field(min_length=1, max_length=64)
    scope: dict[str, Any] = Field(default_factory=lambda: {"type": "all"})
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("任务名称不能为空")
        return v


class ScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    cron: str | None = Field(default=None, min_length=1, max_length=64)
    scope: dict[str, Any] | None = None
    enabled: bool | None = None


class ScheduleOut(ORMModel):
    id: int
    name: str
    cron: str
    scope: dict[str, Any]
    enabled: bool
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RunCreateIn(BaseModel):
    scope: dict[str, Any] = Field(default_factory=lambda: {"type": "all"})
    trigger_type: Literal["manual", "api", "ai"] = "manual"


class ResultOut(ORMModel):
    id: int
    target_id: int | None
    target_name: str
    target_type: str
    check_key: str
    check_label: str
    status: str
    value: dict[str, Any] | None
    message: str
    duration_ms: int
    target_host: str | None = None
    target_port: int | None = None
    link_id: int | None = None


class CheckResultOut(BaseModel):
    check_key: str
    check_label: str
    status: str
    value: dict[str, Any] | None = None
    message: str = ""
    duration_ms: int = 0


class RunOut(ORMModel):
    id: int
    trigger_type: str
    trigger_ref: str
    scope: dict[str, Any]
    status: str
    started_at: datetime
    finished_at: datetime | None
    summary: dict[str, Any]
    operator_name: str


class RunDetailOut(RunOut):
    results: list[ResultOut] = Field(default_factory=list)


class OverviewOut(BaseModel):
    targets_total: int
    targets_enabled: int
    credentials_total: int
    schedules_total: int
    schedules_enabled: int
    running_runs: int
    last_run: RunOut | None = None


class CredentialTestOut(BaseModel):
    ok: bool
    message: str


class TargetTestOut(BaseModel):
    results: list[CheckResultOut]


# ---------- AI assistant ----------

class AiProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    base_url: str = Field(min_length=8, max_length=512)
    api_key: str = Field(default="", max_length=1024)
    model: str = Field(min_length=1, max_length=128)
    timeout: int = Field(default=60, ge=5, le=600)
    is_default: bool = False

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("名称不能为空")
        return v

    @field_validator("base_url")
    @classmethod
    def _v_base_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        low = v.lower()
        if not (low.startswith("http://") or low.startswith("https://")):
            raise ValueError("base_url 需以 http:// 或 https:// 开头")
        return v

    @field_validator("model")
    @classmethod
    def _v_model(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("模型名不能为空")
        return v


class AiProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    base_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, max_length=1024)
    model: str | None = Field(default=None, max_length=128)
    timeout: int | None = Field(default=None, ge=5, le=600)
    is_default: bool | None = None

    @field_validator("base_url")
    @classmethod
    def _v_base_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().rstrip("/")
        if not (v.lower().startswith("http://") or v.lower().startswith("https://")):
            raise ValueError("base_url 需以 http:// 或 https:// 开头")
        return v

    @field_validator("name", "model")
    @classmethod
    def _v_strip(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("不能为空")
        return v


class AiProviderOut(BaseModel):
    id: int
    name: str
    base_url: str
    model: str
    timeout: int
    is_default: bool
    api_key_set: bool
    created_at: datetime
    updated_at: datetime


class AiProviderTestIn(BaseModel):
    base_url: str
    api_key: str = ""
    model: str = ""
    provider_id: int | None = None


class AiProviderTestOut(BaseModel):
    ok: bool
    message: str
    models: list[str] = Field(default_factory=list)


class AiConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=128)


class AiConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    provider_id: int | None = None


class AiConversationOut(ORMModel):
    id: int
    title: str
    provider_id: int | None
    model: str
    created_at: datetime
    updated_at: datetime


class AiMessageOut(ORMModel):
    id: int
    conversation_id: int
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None
    tool_call_id: str | None
    refs: list[dict[str, Any]] | None = None
    usage: dict[str, Any] | None = None
    created_at: datetime


class AiActionOut(ORMModel):
    id: int
    conversation_id: int
    message_id: int | None
    tool_call_id: str | None
    tool_name: str
    args: dict[str, Any]
    summary: str
    risk: str
    status: str
    created_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    result: dict[str, Any] | None


class AiConversationDetailOut(AiConversationOut):
    messages: list[AiMessageOut] = Field(default_factory=list)
    pending_actions: list[AiActionOut] = Field(default_factory=list)
    context_tokens: int = 0
    total_tokens: int = 0


class AiChatIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    refs: list[int] = Field(default_factory=list, max_length=3)


class AiForkIn(BaseModel):
    up_to_message_id: int | None = None
    title: str | None = Field(default=None, max_length=128)


class AiCommandGenerateIn(BaseModel):
    vendor: Literal["huawei", "h3c", "cisco", "ruijie"]
    description: str = Field(min_length=1, max_length=2000)
    platform: str = Field(default="", max_length=128)
    category: str = Field(default="other", max_length=32)
    extra: str = Field(default="", max_length=1000)


class AiCommandGenerateOut(BaseModel):
    content: str
    vendor: str
    provider_name: str
    model: str
    history_id: int


# ---------- 本地工具快速启动（Launchpad / 本机启动助手） ----------

class LocalToolIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    category: str = Field(default="常用软件", max_length=64)
    icon: str = Field(default="🧰", max_length=16)
    description: str = Field(default="", max_length=256)
    target_type: Literal["exe", "folder", "url"] = "exe"
    path: str = Field(default="", max_length=1024)
    args: str = Field(default="", max_length=512)
    workdir: str = Field(default="", max_length=512)
    run_as_admin: bool = False
    pinned: bool = False
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _v_tool_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("名称不能为空")
        return v

    @field_validator("category")
    @classmethod
    def _v_tool_category(cls, v: str) -> str:
        v = v.strip()
        return v[:64] if v else "常用软件"

    @field_validator("icon")
    @classmethod
    def _v_tool_icon(cls, v: str) -> str:
        v = (v or "").strip()
        return v[:16] if v else "🧰"


class LocalToolUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    category: str | None = Field(default=None, max_length=64)
    icon: str | None = Field(default=None, max_length=16)
    description: str | None = Field(default=None, max_length=256)
    target_type: Literal["exe", "folder", "url"] | None = None
    path: str | None = Field(default=None, max_length=1024)
    args: str | None = Field(default=None, max_length=512)
    workdir: str | None = Field(default=None, max_length=512)
    run_as_admin: bool | None = None
    pinned: bool | None = None
    enabled: bool | None = None


class LocalToolOut(ORMModel):
    id: int
    name: str
    category: str
    icon: str
    description: str
    target_type: str
    path: str
    args: str
    workdir: str
    run_as_admin: bool
    pinned: bool
    enabled: bool
    sort_order: int
    launch_count: int
    last_launched_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LaunchReportIn(BaseModel):
    ok: bool = True
    message: str = Field(default="", max_length=512)


class AgentConfigOut(BaseModel):
    token: str
    port: int
    helper_base: str
    download_url: str
    platform: str = "windows"


# ---------- config backup ----------

BackupProtocolLiteral = Literal["ssh", "upload"]
BackupKeyTypeLiteral = Literal["ed25519", "rsa"]


class ConfigBackupGroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=256)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("分组名称不能为空")
        return v


class ConfigBackupGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("分组名称不能为空")
        return v


class ConfigBackupGroupOut(ORMModel):
    id: int
    name: str
    description: str
    device_count: int = 0
    created_at: datetime


class ConfigBackupDeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    protocol: BackupProtocolLiteral = "ssh"
    vendor: str = Field(default="h3c", max_length=16)
    device_type: str = Field(default="switch", max_length=16)
    model: str = Field(default="", max_length=64)
    host: str = Field(default="", max_length=255)
    port: int = Field(default=22, ge=1, le=65535)
    credential_id: int | None = None
    group_id: int | None = None
    enabled: bool = True
    notes: str = Field(default="", max_length=512)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("设备名称不能为空")
        return v


class ConfigBackupDeviceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    protocol: BackupProtocolLiteral | None = None
    vendor: str | None = Field(default=None, max_length=16)
    device_type: str | None = Field(default=None, max_length=16)
    model: str | None = Field(default=None, max_length=64)
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    credential_id: int | None = None
    group_id: int | None = None
    enabled: bool | None = None
    notes: str | None = Field(default=None, max_length=512)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("设备名称不能为空")
        return v


class ConfigBackupDeviceOut(ORMModel):
    id: int
    name: str
    protocol: str
    vendor: str
    device_type: str
    model: str
    host: str
    port: int
    credential_id: int | None
    credential_name: str = ""
    credential_type: str = ""
    group_id: int | None
    group_name: str = ""
    enabled: bool
    notes: str
    source_topology_id: int | None
    last_checked_at: datetime | None
    last_success_at: datetime | None
    last_status: str
    last_error: str
    snapshot_count: int = 0
    latest_snapshot_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConfigBackupSnapshotOut(ORMModel):
    id: int
    device_id: int
    device_name: str = ""
    original_name: str
    sha256: str
    size_bytes: int
    source: str
    run_id: int | None
    created_at: datetime


class ConfigBackupRunItemOut(ORMModel):
    id: int
    run_id: int
    device_id: int | None
    device_name: str
    protocol: str
    status: str
    snapshot_id: int | None
    message: str
    started_at: datetime | None
    finished_at: datetime | None


class ConfigBackupRunOut(ORMModel):
    id: int
    trigger_type: str
    status: str
    total: int
    success_count: int
    unchanged_count: int
    failure_count: int
    operator_id: int | None
    operator_name: str
    started_at: datetime
    finished_at: datetime | None
    items: list[ConfigBackupRunItemOut] = Field(default_factory=list)


class ConfigBackupRunIn(BaseModel):
    device_ids: list[int] = Field(default_factory=list)
    group_ids: list[int] = Field(default_factory=list)


class ConfigBackupUploadOut(BaseModel):
    run_id: int
    item: ConfigBackupRunItemOut
    snapshot: ConfigBackupSnapshotOut | None = None
    changed: bool


class ConfigBackupImportIn(BaseModel):
    topology_id: int
    node_ids: list[str] = Field(default_factory=list)
    group_id: int | None = None


class ConfigBackupImportSkipped(BaseModel):
    node_id: str = ""
    name: str = ""
    reason: str


class ConfigBackupImportOut(BaseModel):
    created: list[ConfigBackupDeviceOut] = Field(default_factory=list)
    skipped: list[ConfigBackupImportSkipped] = Field(default_factory=list)
    total: int = 0


class ConfigBackupSshKeyIn(BaseModel):
    name: str = Field(default="备份 SSH 密钥", min_length=1, max_length=128)
    username: str = Field(default="opsdock-backup", min_length=1, max_length=64)
    key_type: BackupKeyTypeLiteral = "ed25519"

    @field_validator("name", "username")
    @classmethod
    def _v_trim(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("不能为空")
        return v


class ConfigBackupSshKeyOut(BaseModel):
    credential_id: int
    name: str
    username: str
    key_type: str
    public_key: str
    fingerprint: str
    created_at: datetime


class ConfigBackupOverviewOut(BaseModel):
    devices_total: int
    devices_enabled: int
    ssh_total: int
    upload_total: int
    groups_total: int
    snapshots_total: int
    storage_bytes: int
    last_run: ConfigBackupRunOut | None = None
