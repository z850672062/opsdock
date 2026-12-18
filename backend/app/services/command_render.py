from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml
from jinja2 import StrictUndefined, TemplateSyntaxError, UndefinedError
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import CommandTemplate

log = logging.getLogger("opsdock.commands")

PORT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9\-]*\s?\d+(?:/\d+)*(?::\d+)?$")
IPV4_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,79}$")
PARAM_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
PARAM_TYPES = {"text", "number", "select", "switch", "port_list", "vlan_list", "ipv4"}
RISK_LEVELS = {"low", "medium", "high"}


class ParamValidationError(ValueError):
    pass


# ---------------------------------------------------------------- filters

def expand_ports(value: Any) -> list[str]:
    if value is None:
        raise ValueError("端口列表不能为空")
    raw = str(value).strip()
    if not raw:
        raise ValueError("端口列表不能为空")
    tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
    out: list[str] = []
    last_prefix: str | None = None
    for tok in tokens:
        # 简写：单独的编号沿用上一个端口前缀，如 GE0/0/1-4,6 → GE0/0/6
        if re.match(r"^\d+$", tok):
            if last_prefix is None:
                raise ValueError(f"端口名称格式不正确：{tok}（示例：GE0/0/1、Gi0/1、GE0/0/1-4,6）")
            out.append(f"{last_prefix}{tok}")
            continue
        m = re.match(r"^(.*[^\d\s])\s*(\d+)\s*-\s*(\d+)$", tok)
        if m:
            prefix, start, end = m.group(1), int(m.group(2)), int(m.group(3))
            if end < start:
                raise ValueError(f"端口范围无效：{tok}")
            if end - start + 1 > 64:
                raise ValueError(f"端口范围过大（最多 64 个）：{tok}")
            last_prefix = prefix
            for n in range(start, end + 1):
                out.append(f"{prefix}{n}")
        else:
            out.append(tok)
            pm = re.match(r"^(.*[^\d\s])\s*\d+(?:/\d+)*(?::\d+)?$", tok)
            if pm:
                last_prefix = pm.group(1)
    if len(out) > 128:
        raise ValueError("端口数量过多（最多 128 个）")
    result: list[str] = []
    seen: set[str] = set()
    for p in out:
        if not PORT_RE.match(p):
            raise ValueError(f"端口名称格式不正确：{p}（示例：GE0/0/1、Gi0/1、GE0/0/1-4,6）")
        if p not in seen:
            seen.add(p)
            result.append(p)
    return result


def expand_vlans(value: Any) -> list[int]:
    if value is None:
        raise ValueError("VLAN 列表不能为空")
    if isinstance(value, (list, tuple)):
        tokens = [str(v).strip() for v in value]
    else:
        raw = str(value).strip()
        if not raw:
            raise ValueError("VLAN 列表不能为空")
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
    out: set[int] = set()
    for tok in tokens:
        m = re.match(r"^(\d+)\s*-\s*(\d+)$", tok)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                raise ValueError(f"VLAN 范围无效：{tok}")
            rng = list(range(a, b + 1))
        elif re.match(r"^\d+$", tok):
            rng = [int(tok)]
        else:
            raise ValueError(f"VLAN 写法无效：{tok}（示例：10,20,30-32）")
        for v in rng:
            if v < 1 or v > 4094:
                raise ValueError(f"VLAN ID 超出范围（1-4094）：{v}")
            out.add(v)
    if not out:
        raise ValueError("VLAN 列表不能为空")
    if len(out) > 512:
        raise ValueError("VLAN 数量过多（最多 512 个）")
    return sorted(out)


def _compress(nums: list[int], range_sep: str, join: str) -> str:
    parts: list[str] = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append(f"{nums[i]}{range_sep}{nums[j]}")
        else:
            parts.extend(str(n) for n in nums[i : j + 1])
        i = j + 1
    return join.join(parts)


def vlan_space(value: Any) -> str:
    return _compress(expand_vlans(value), " to ", " ")


def vlan_csv(value: Any) -> str:
    return _compress(expand_vlans(value), "-", ",")


def netmask(prefix: Any) -> str:
    try:
        p = int(prefix)
    except (TypeError, ValueError):
        raise ValueError("掩码长度无效")
    if p < 0 or p > 32:
        raise ValueError("掩码长度需在 0-32 之间")
    mask = ((0xFFFFFFFF << (32 - p)) & 0xFFFFFFFF) if p else 0
    return ".".join(str((mask >> shift) & 0xFF) for shift in (24, 16, 8, 0))


def get_env() -> SandboxedEnvironment:
    env = SandboxedEnvironment(
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters.update(
        {
            "expand_ports": expand_ports,
            "expand_vlans": expand_vlans,
            "vlan_space": vlan_space,
            "vlan_csv": vlan_csv,
            "netmask": netmask,
        }
    )
    return env


# ---------------------------------------------------------------- validation / rendering

def validate_params(schema: list[dict[str, Any]] | None, raw: dict[str, Any] | None) -> dict[str, Any]:
    schema = schema or []
    raw = raw if isinstance(raw, dict) else {}
    cleaned: dict[str, Any] = {}
    errors: list[str] = []
    for p in schema:
        if not isinstance(p, dict):
            continue
        key = str(p.get("key") or "")
        label = str(p.get("label") or key)
        ptype = p.get("type", "text")
        value = raw.get(key, p.get("default"))

        if ptype == "switch":
            if isinstance(value, str):
                cleaned[key] = value.strip().lower() in ("1", "true", "yes", "on")
            else:
                cleaned[key] = bool(value)
            continue

        if ptype == "number":
            if value is None or (isinstance(value, str) and not value.strip()):
                if p.get("required"):
                    errors.append(f"{label} 不能为空")
                else:
                    cleaned[key] = None
                continue
            try:
                num = int(value)
            except (TypeError, ValueError):
                errors.append(f"{label} 必须是整数")
                continue
            if p.get("min") is not None and num < int(p["min"]):
                errors.append(f"{label} 不能小于 {p['min']}")
                continue
            if p.get("max") is not None and num > int(p["max"]):
                errors.append(f"{label} 不能大于 {p['max']}")
                continue
            cleaned[key] = num
            continue

        text = "" if value is None else str(value).strip()
        if not text:
            if p.get("required"):
                errors.append(f"{label} 不能为空")
                continue
            cleaned[key] = ""
            continue

        if ptype == "select":
            opts = p.get("options") or []
            allowed = {str(o.get("value")) if isinstance(o, dict) else str(o) for o in opts}
            if allowed and text not in allowed:
                errors.append(f"{label} 的取值无效")
                continue
        elif ptype == "ipv4":
            if not _is_ipv4(text):
                errors.append(f"{label} 不是有效的 IPv4 地址")
                continue
        elif ptype == "port_list":
            try:
                expand_ports(text)
            except ValueError as exc:
                errors.append(f"{label}：{exc}")
                continue
        elif ptype == "vlan_list":
            try:
                expand_vlans(text)
            except ValueError as exc:
                errors.append(f"{label}：{exc}")
                continue

        pat = p.get("pattern")
        if pat:
            try:
                if not re.fullmatch(str(pat), text):
                    errors.append(str(p.get("pattern_message") or f"{label} 格式不正确"))
                    continue
            except re.error:
                pass
        cleaned[key] = text

    if errors:
        raise ParamValidationError("；".join(errors))
    return cleaned


def _is_ipv4(text: str) -> bool:
    m = IPV4_RE.match(text)
    if not m:
        return False
    return all(0 <= int(g) <= 255 for g in m.groups())


def validate_template(params_schema: Any, body: str | None, clean_body: str | None = None) -> None:
    if params_schema is None:
        params_schema = []
    if not isinstance(params_schema, list):
        raise ValueError("参数定义（params）必须是数组")
    seen: set[str] = set()
    for p in params_schema:
        if not isinstance(p, dict):
            raise ValueError("参数定义项必须是对象")
        key = str(p.get("key") or "").strip()
        if not PARAM_KEY_RE.match(key):
            raise ValueError(f"参数 key 无效：{key!r}（需小写字母开头，仅字母、数字、下划线）")
        if key in seen:
            raise ValueError(f"参数 key 重复：{key}")
        seen.add(key)
        ptype = p.get("type", "text")
        if ptype not in PARAM_TYPES:
            raise ValueError(f"参数 {key} 的类型无效：{ptype}（可选：{'/'.join(sorted(PARAM_TYPES))}）")
        if not str(p.get("label") or "").strip():
            raise ValueError(f"参数 {key} 缺少 label")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("模板正文 body 不能为空")
    env = get_env()
    for src, label in ((body, "模板正文 body"), (clean_body, "纯命令正文 clean_body")):
        if src is None or not str(src).strip():
            continue
        try:
            env.parse(str(src))
        except TemplateSyntaxError as exc:
            raise ValueError(f"{label} 语法错误：{exc.message}（第 {exc.lineno} 行）") from exc


def strip_comments(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    out: list[str] = []
    for ln in lines:
        if ln.strip() == "" and (not out or out[-1] == ""):
            continue
        out.append(ln)
    while out and out[-1] == "":
        out.pop()
    return ("\n".join(out) + "\n") if out else ""


def render_template(tpl: CommandTemplate, raw_params: dict[str, Any] | None) -> tuple[str, str, dict[str, Any]]:
    cleaned = validate_params(tpl.params or [], raw_params or {})
    env = get_env()
    try:
        annotated = env.from_string(tpl.body).render(**cleaned).strip("\n") + "\n"
        if (tpl.clean_body or "").strip():
            clean = env.from_string(tpl.clean_body).render(**cleaned).strip("\n") + "\n"
        else:
            clean = strip_comments(annotated)
    except ValueError:
        raise
    except (UndefinedError, TemplateSyntaxError) as exc:
        raise ValueError(f"模板渲染失败：{exc}") from exc
    return annotated, clean, cleaned


# ---------------------------------------------------------------- seed builtin templates

TEMPLATE_FIELDS = (
    "name", "vendor", "platform", "category", "keywords", "description", "params",
    "body", "clean_body", "risk_level", "risk_note", "examples", "version", "author",
)


def _load_yaml_templates(base: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for path in sorted(list(base.glob("*.yaml")) + list(base.glob("*.yml"))):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            log.warning("Skip template file %s: %s", path, exc)
            continue
        seq = data.get("templates") if isinstance(data, dict) else data
        if not isinstance(seq, list):
            continue
        for raw in seq:
            if isinstance(raw, dict):
                items.append(raw)
    return items


def seed_builtin_templates(db: Session) -> int:
    base = Path(get_settings().templates_dir)
    if not base.is_dir():
        return 0
    created = 0
    for raw in _load_yaml_templates(base):
        slug = str(raw.get("slug") or "").strip()
        if not SLUG_RE.match(slug):
            log.warning("Skip builtin template with invalid slug: %r", slug)
            continue
        try:
            validate_template(raw.get("params") or [], raw.get("body") or "", raw.get("clean_body"))
        except ValueError as exc:
            log.warning("Skip builtin template %s: %s", slug, exc)
            continue
        fields: dict[str, Any] = {k: raw.get(k) for k in TEMPLATE_FIELDS}
        fields["params"] = fields["params"] or []
        fields["keywords"] = [str(x).strip() for x in (fields["keywords"] or []) if str(x).strip()]
        fields["description"] = str(fields["description"] or "")
        fields["platform"] = str(fields["platform"] or "")
        fields["category"] = str(fields["category"] or "other")
        fields["risk_level"] = fields["risk_level"] if fields["risk_level"] in RISK_LEVELS else "low"
        fields["risk_note"] = str(fields["risk_note"] or "")
        fields["examples"] = fields["examples"] or []
        fields["version"] = str(fields["version"] or "1.0")
        fields["author"] = str(fields["author"] or "OpsDock")
        existing = db.scalar(select(CommandTemplate).where(CommandTemplate.slug == slug))
        if existing is None:
            db.add(CommandTemplate(slug=slug, is_builtin=True, enabled=True, **fields))
            created += 1
        elif existing.is_builtin:
            for key, val in fields.items():
                setattr(existing, key, val)
        # slug occupied by a custom template -> leave it alone
    db.flush()
    return created
