from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_session_factory
from ..models import (
    ConfigBackupDevice,
    ConfigBackupRun,
    ConfigBackupRunItem,
    ConfigBackupSnapshot,
    Credential,
    utcnow,
)
from ..audit import log_audit
from .crypto import decrypt_text, encrypt_text
from .inspection import _load_private_key

log = logging.getLogger("opsdock.config_backup")

# ---------------------------------------------------------------- constants

RETENTION_MAX_VERSIONS = 30
RETENTION_MAX_DAYS = 90
MAX_SSH_CONFIG_BYTES = 16 * 1024 * 1024
MAX_UPLOAD_BYTES = 64 * 1024 * 1024
SSH_CONNECT_TIMEOUT = 10.0
SSH_CONFIG_TIMEOUT = 75.0
SSH_WORKERS = 4

PROTOCOLS = {"ssh", "upload"}
SSH_VENDORS = {"huawei", "h3c", "cisco", "ruijie"}
VENDORS = {"huawei", "h3c", "cisco", "ruijie", "sangfor", "other"}
DEVICE_TYPES = {"router", "switch", "firewall", "ac", "other"}
VENDOR_LABELS = {
    "huawei": "华为", "h3c": "H3C", "cisco": "思科", "ruijie": "锐捷",
    "sangfor": "深信服", "other": "其他",
}
TYPE_LABELS = {
    "router": "路由器", "switch": "交换机", "firewall": "防火墙",
    "ac": "上网行为管理 / AC", "other": "其他",
}
_VENDOR_ALIASES = {
    "huawei": "huawei", "华为": "huawei",
    "h3c": "h3c", "华三": "h3c", "新华三": "h3c",
    "cisco": "cisco", "思科": "cisco",
    "ruijie": "ruijie", "锐捷": "ruijie",
    "sangfor": "sangfor", "深信服": "sangfor", "深信服ac": "sangfor",
    "other": "other", "其他": "other",
}

# 只读执行，不进入 enable / config 模式
SSH_VENDOR_COMMANDS: dict[str, dict[str, str]] = {
    "huawei": {"paging": "screen-length 0 temporary", "command": "display current-configuration", "ext": ".cfg"},
    "h3c": {"paging": "screen-length disable", "command": "display current-configuration", "ext": ".cfg"},
    "cisco": {"paging": "terminal length 0", "command": "show running-config", "ext": ".cfg"},
    "ruijie": {"paging": "terminal length 0", "command": "show running-config", "ext": ".cfg"},
}
_CONFIG_MARKERS = {
    "huawei": ("sysname", "interface ", "return", "version"),
    "h3c": ("sysname", "interface ", "return", "version"),
    "cisco": ("current configuration", "building configuration", "interface ", "version "),
    "ruijie": ("current configuration", "building configuration", "interface ", "version "),
}

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")
_PROMPT_TAIL_RE = re.compile(r"(?:^|\n)([^\n]{1,120}[>#\]$])\s*$")
_PAGING_MARKERS = ("---- more ----", "----more----", "--more--", "-- more --", "--- more ---", "press any key", "more: ")
_ERROR_PATTERNS = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"^\s*%\s*(?:invalid|unrecognized|ambiguous|incomplete|unknown|error)",
        r"^\s*(?:error|错误)\s*[:：]",
        r"unrecognized command",
        r"invalid input",
        r"unknown command",
        r"wrong parameter",
        r"too many parameters",
        r"incomplete command",
        r"ambiguous command",
    )
)


class ConfigBackupError(Exception):
    """给页面直接展示的中文错误。"""


def normalize_vendor(raw: Any) -> str:
    text = str(raw or "").strip()
    low = text.lower()
    if low in VENDORS:
        return low
    if text in _VENDOR_ALIASES:
        return _VENDOR_ALIASES[text]
    if low in _VENDOR_ALIASES:
        return _VENDOR_ALIASES[low]
    return "other"


# ---------------------------------------------------------------- storage

def backup_root() -> Path:
    root = get_settings().data_path / "config-backups"
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o700)
    except OSError:
        pass
    return root


def _safe_relative(rel: str) -> Path:
    root = backup_root().resolve()
    p = (root / rel).resolve()
    try:
        p.relative_to(root)
    except ValueError as exc:
        raise ConfigBackupError("非法的备份文件路径") from exc
    return p


def sanitize_component(value: str, fallback: str = "file", max_len: int = 96) -> str:
    text = str(value or "")
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]+', "_", text)
    text = text.strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = fallback
    if len(text) > max_len:
        stem, dot, ext = text.rpartition(".")
        if dot and 1 <= len(ext) <= 8:
            text = stem[: max_len - len(ext) - 1] + "." + ext
        else:
            text = text[:max_len]
    return text


def _extension(original_name: str, default: str = ".cfg") -> str:
    suffix = Path(sanitize_component(original_name, "backup.txt")).suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        return suffix
    return default


def _write_atomic(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target.parent, 0o700)
    except OSError:
        pass
    tmp = target.with_name(target.name + ".part-" + uuid.uuid4().hex[:8])
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _unlink_files(paths: list[str]) -> None:
    for rel in paths:
        try:
            _safe_relative(rel).unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            log.warning("无法删除旧配置快照文件：%s", rel, exc_info=True)


def remove_device_dir(device_id: int) -> None:
    try:
        path = _safe_relative(f"device-{device_id}")
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    except Exception:  # noqa: BLE001
        log.warning("无法删除设备备份目录 device-%s", device_id, exc_info=True)


def record_failure(device: ConfigBackupDevice, message: str) -> None:
    device.last_checked_at = utcnow()
    device.last_status = "failed"
    device.last_error = (message or "备份失败")[:500]


def _apply_retention(db: Session, device_id: int, now) -> list[str]:
    rows = db.scalars(
        select(ConfigBackupSnapshot)
        .where(ConfigBackupSnapshot.device_id == device_id)
        .order_by(ConfigBackupSnapshot.id.desc())
    ).all()
    cutoff = now - timedelta(days=RETENTION_MAX_DAYS)
    obsolete: list[str] = []
    for idx, snap in enumerate(rows):
        keep = idx == 0  # 最新版永久保留
        if idx > 0 and idx < RETENTION_MAX_VERSIONS and snap.created_at and snap.created_at >= cutoff:
            keep = True
        if not keep:
            if snap.filename:
                obsolete.append(snap.filename)
            db.delete(snap)
    return obsolete


def store_config(
    db: Session,
    device: ConfigBackupDevice,
    data: bytes,
    *,
    original_name: str,
    source: str,
    run_id: int | None,
) -> tuple[ConfigBackupSnapshot | None, bool, list[str]]:
    """保存一份配置。与最新版哈希一致时不新增版本。返回 (snapshot|None, changed, 待删旧文件)。"""
    if not data:
        raise ConfigBackupError("配置内容为空，未保存")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ConfigBackupError("配置文件过大，超过 64 MB 上限")
    now = utcnow()
    sha = hashlib.sha256(data).hexdigest()
    latest = db.scalars(
        select(ConfigBackupSnapshot)
        .where(ConfigBackupSnapshot.device_id == device.id)
        .order_by(ConfigBackupSnapshot.id.desc())
        .limit(1)
    ).first()
    if latest is not None and latest.sha256 == sha:
        device.last_checked_at = now
        device.last_success_at = now
        device.last_status = "unchanged"
        device.last_error = ""
        db.flush()
        return None, False, []

    ext = _extension(original_name)
    rel = f"device-{device.id}/{now:%Y%m%d-%H%M%S}-{sha[:12]}{ext}"
    target = _safe_relative(rel)
    if target.exists():
        rel = f"device-{device.id}/{now:%Y%m%d-%H%M%S}-{sha[:12]}-{uuid.uuid4().hex[:4]}{ext}"
        target = _safe_relative(rel)
    _write_atomic(target, data)
    try:
        snap = ConfigBackupSnapshot(
            device_id=device.id,
            run_id=run_id,
            filename=rel,
            original_name=sanitize_component(original_name, f"config{ext}", 180),
            sha256=sha,
            size_bytes=len(data),
            source=source if source in ("ssh", "upload") else "ssh",
            created_at=now,
        )
        db.add(snap)
        db.flush()
        device.last_checked_at = now
        device.last_success_at = now
        device.last_status = "success"
        device.last_error = ""
        db.flush()
        obsolete = _apply_retention(db, device.id, now)
        db.flush()
        return snap, True, obsolete
    except Exception:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- SSH fetch

def _decode_terminal(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return raw.decode("gb18030")
        except UnicodeDecodeError:
            return raw.decode("utf-8", "replace")


def _clean_terminal(text: str) -> str:
    text = _ANSI_RE.sub("", text)
    text = text.replace("\x07", "").replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 终端输入回显的退格
    for _ in range(3):
        new = re.sub(r"[^\n\x08]\x08", "", text)
        if new == text:
            break
        text = new
    return text.replace("\x08", "")


def _learn_prompt(text: str) -> str | None:
    lines = [ln.strip() for ln in _clean_terminal(text).split("\n") if ln.strip()]
    if not lines:
        return None
    last = lines[-1]
    if len(last) <= 120 and last[-1] in ">#]$":
        return last
    return None


def _read_until_prompt(
    chan: Any,
    *,
    timeout: float,
    max_bytes: int,
    prompt_re: re.Pattern[str] | None = None,
) -> str:
    buf = bytearray()
    deadline = time.monotonic() + timeout
    pattern = prompt_re or _PROMPT_TAIL_RE
    while time.monotonic() < deadline:
        if len(buf) > max_bytes:
            raise ConfigBackupError(f"设备返回内容超过上限（{max_bytes // (1024 * 1024)} MB），已停止拉取")
        try:
            chunk = chan.recv(65535)
        except socket.timeout:
            chunk = b""
        except Exception as exc:  # noqa: BLE001
            raise ConfigBackupError(f"读取 SSH 会话失败：{exc}") from exc
        if chunk:
            buf.extend(chunk)
            # 仅对尾部做轻量解码与提示符匹配，避免对大配置反复整段解码
            tail = bytes(buf[-2048:]).decode("utf-8", "ignore")
            if pattern.search(_clean_terminal(tail)):
                quiet = time.monotonic() + 0.18
                while time.monotonic() < quiet:
                    try:
                        more = chan.recv(65535)
                    except socket.timeout:
                        more = b""
                    except Exception:  # noqa: BLE001
                        break
                    if more:
                        buf.extend(more)
                        quiet = time.monotonic() + 0.18
                    elif chan.closed or chan.eof_received:
                        break
                    else:
                        time.sleep(0.02)
                break
            continue
        if chan.closed or chan.eof_received:
            break
        # 没有数据：等待下一轮（有的设备输出有停顿，不能因为短暂空闲就判定完成）
        time.sleep(0.03)
    if not buf:
        raise ConfigBackupError("SSH 会话没有返回任何内容（可能被设备断开连接）")
    text = _clean_terminal(_decode_terminal(bytes(buf)))
    if prompt_re is not None and not prompt_re.search(text):
        raise ConfigBackupError("等待设备命令行提示符超时，配置拉取未完成")
    return text


def _extract_config(text: str, command: str, prompt: str, vendor: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and lines[-1].strip() == prompt:
        lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
    for i, ln in enumerate(lines[:8]):
        s = ln.strip()
        if s == command or (s.endswith(command) and len(s) <= len(prompt) + len(command) + 4):
            lines = lines[i + 1:]
            break
    while lines and (not lines[-1].strip() or lines[-1].strip() == prompt):
        lines.pop()
    body = "\n".join(lines).strip("\n")
    if not body.strip():
        raise ConfigBackupError("设备返回的配置为空，未保存")
    for line in body.splitlines():
        for rx in _ERROR_PATTERNS:
            if rx.search(line):
                raise ConfigBackupError(f"设备返回疑似错误信息：{line.strip()[:140]}")
    low = body.lower()
    for marker in _PAGING_MARKERS:
        if marker in low:
            raise ConfigBackupError("设备输出仍包含分页提示，配置可能不完整，未保存")
    encoded_size = len(body.encode("utf-8"))
    if encoded_size > MAX_SSH_CONFIG_BYTES:
        raise ConfigBackupError("设备配置超过 16 MB 上限，未保存")
    markers = _CONFIG_MARKERS.get(vendor, ())
    if len(body) < 30 or (markers and not any(m in low for m in markers)):
        raise ConfigBackupError("设备返回内容不像一份完整配置（可能命令不支持或输出被截断），未保存")
    return body.rstrip() + "\n"


def _friendly_ssh_error(exc: Exception, host: str, port: int) -> str:
    if isinstance(exc, ConfigBackupError):
        return str(exc)
    try:
        import paramiko

        if isinstance(exc, paramiko.AuthenticationException):
            return "SSH 认证失败：请检查只读账号用户名以及私钥 / 密码是否正确，公钥是否已配置到设备"
        if isinstance(exc, paramiko.BadHostKeyException):
            return "SSH 主机密钥与本地记录不一致，已停止连接"
        if isinstance(exc, paramiko.SSHException) and "Unable to connect" in str(exc):
            return f"无法连接 {host}:{port} 的 SSH 服务，请检查管理地址、端口与网络可达性"
    except Exception:  # noqa: BLE001
        pass
    if isinstance(exc, socket.gaierror):
        return f"无法解析管理地址 {host}"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return f"连接 {host}:{port} 超时，请检查管理地址与网络可达性"
    if isinstance(exc, ConnectionRefusedError):
        return f"{host}:{port} 拒绝 SSH 连接，请确认设备已开启 SSH 服务"
    name = type(exc).__name__
    if name == "NoValidConnectionsError":
        return f"无法连接 {host}:{port}，请检查管理地址、端口与路由"
    if isinstance(exc, OSError):
        return f"网络错误：{exc}"
    return f"SSH 拉取失败：{exc}"


def fetch_config_via_ssh(device: ConfigBackupDevice, cred: Credential) -> tuple[bytes, str]:
    vendor = device.vendor
    if vendor not in SSH_VENDORS or vendor not in SSH_VENDOR_COMMANDS:
        raise ConfigBackupError("第一版 SSH 自动备份仅支持华为、H3C、思科、锐捷设备；深信服 AC 请在网页导出后手工上传")
    spec = SSH_VENDOR_COMMANDS[vendor]
    host = (device.host or "").strip()
    port = int(device.port or 22)
    if not host:
        raise ConfigBackupError("未填写设备管理地址")
    if cred.type not in ("ssh_key", "ssh_password"):
        raise ConfigBackupError("绑定的凭据不是 SSH 类型，请在设备上重新选择 SSH 凭据")
    username = (cred.username or "").strip()
    if not username:
        raise ConfigBackupError("SSH 凭据缺少用户名")
    try:
        secret = decrypt_text(cred.secret_enc)
        passphrase = decrypt_text(cred.passphrase_enc)
    except Exception as exc:  # noqa: BLE001
        raise ConfigBackupError("凭据解密失败，请检查 SECRET_KEY 或重新保存凭据") from exc
    if not secret:
        raise ConfigBackupError("SSH 凭据内容为空，请重新保存凭据")

    client = None
    chan = None
    try:
        from .inspection import _open_ssh

        client = _open_ssh(host, port, username, secret, passphrase, cred.type == "ssh_key", SSH_CONNECT_TIMEOUT)
        chan = client.invoke_shell(width=500, height=1000)
        chan.settimeout(0.25)
        time.sleep(0.15)
        initial = ""
        try:
            initial = _read_until_prompt(chan, timeout=5.0, max_bytes=512 * 1024)
        except ConfigBackupError:
            initial = ""
        prompt = _learn_prompt(initial)
        if not prompt:
            chan.send("\n")
            time.sleep(0.1)
            more = _read_until_prompt(chan, timeout=5.0, max_bytes=512 * 1024)
            prompt = _learn_prompt(initial + "\n" + more)
        if not prompt:
            raise ConfigBackupError("无法识别设备命令行提示符，已停止拉取")
        prompt_re = re.compile(re.escape(prompt) + r"[ \t]*$", re.MULTILINE)

        # 关闭分页（不进入 enable / 配置模式），失败不致命，后续会检查分页标记
        try:
            chan.send(spec["paging"] + "\n")
            _read_until_prompt(chan, timeout=10.0, max_bytes=1024 * 1024, prompt_re=prompt_re)
        except ConfigBackupError:
            pass
        except Exception:  # noqa: BLE001
            pass

        command = spec["command"]
        chan.send(command + "\n")
        raw = _read_until_prompt(
            chan, timeout=SSH_CONFIG_TIMEOUT, max_bytes=MAX_SSH_CONFIG_BYTES + 1024 * 1024, prompt_re=prompt_re
        )
        body = _extract_config(raw, command, prompt, vendor)
        now = utcnow()
        original_name = f"{device.name}-{now:%Y%m%d-%H%M%S}{spec.get('ext', '.cfg')}"
        return body.encode("utf-8"), original_name
    except ConfigBackupError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConfigBackupError(_friendly_ssh_error(exc, host, port)) from exc
    finally:
        try:
            if chan is not None:
                chan.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            if client is not None:
                client.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- SSH keys

def _fingerprint(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def generate_ssh_keypair(key_type: str = "ed25519", comment: str = "opsdock-backup") -> tuple[str, str, str, str]:
    """返回 (OpenSSH 私钥 PEM, authorized_keys 公钥行, 密钥类型, 指纹)。"""
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
    except Exception as exc:  # noqa: BLE001
        raise ConfigBackupError("当前环境缺少 cryptography，无法生成密钥") from exc
    if key_type == "rsa":
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    else:
        key_type = "ed25519"
        private_key = ed25519.Ed25519PrivateKey.generate()
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.OpenSSH,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    pub = private_key.public_key()
    pub_openssh = pub.public_bytes(
        encoding=serialization.Encoding.OpenSSH, format=serialization.PublicFormat.OpenSSH
    ).decode("ascii")
    parts = pub_openssh.split()
    key_label = parts[0]
    blob = base64.b64decode(parts[1])
    safe_comment = re.sub(r"[^A-Za-z0-9_.-]+", "-", comment or "opsdock-backup")[:48] or "opsdock-backup"
    public_line = f"{key_label} {parts[1]} {safe_comment}"
    return pem, public_line, key_label, _fingerprint(blob)


def create_ssh_key_credential(db: Session, *, name: str, username: str, key_type: str) -> Credential:
    comment = f"opsdock-backup-{username}"
    pem, public_line, key_label, fingerprint = generate_ssh_keypair(key_type, comment)
    cred = Credential(
        name=name.strip()[:128],
        type="ssh_key",
        username=username.strip()[:64],
        secret_enc=encrypt_text(pem),
        passphrase_enc="",
        extra={
            "public_key": public_line,
            "key_type": key_label,
            "fingerprint": fingerprint,
            "generated_by": "config_backup",
        },
    )
    db.add(cred)
    db.flush()
    return cred


def credential_key_info(cred: Credential) -> dict[str, Any] | None:
    if cred.type != "ssh_key" or not cred.secret_enc:
        return None
    extra = cred.extra if isinstance(cred.extra, dict) else {}
    public_key = str(extra.get("public_key") or "").strip()
    key_type = str(extra.get("key_type") or "").strip()
    fingerprint = str(extra.get("fingerprint") or "").strip()
    if not public_key:
        try:
            pkey = _load_private_key(decrypt_text(cred.secret_enc), decrypt_text(cred.passphrase_enc))
            label = pkey.get_name()
            blob = pkey.asbytes()
            public_key = f"{label} {base64.b64encode(blob).decode('ascii')} opsdock-backup-{cred.username or 'ro'}"
            key_type = key_type or label
            fingerprint = fingerprint or _fingerprint(blob)
        except Exception:  # noqa: BLE001
            return None
    if not fingerprint and public_key:
        try:
            fingerprint = _fingerprint(base64.b64decode(public_key.split()[1]))
        except Exception:  # noqa: BLE001
            fingerprint = ""
    return {
        "credential_id": cred.id,
        "name": cred.name,
        "username": cred.username or "",
        "key_type": key_type or (public_key.split()[0] if public_key else ""),
        "public_key": public_key,
        "fingerprint": fingerprint,
        "created_at": cred.created_at,
    }


# ---------------------------------------------------------------- backup runs

_RUN_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="opsdock-config-backup")
_SUBMIT_LOCK = threading.Lock()


def submit_run(run_id: int) -> None:
    with _SUBMIT_LOCK:
        _RUN_EXECUTOR.submit(_execute_run, run_id)


def recover_interrupted_runs() -> None:
    db = get_session_factory()()
    try:
        runs = db.scalars(select(ConfigBackupRun).where(ConfigBackupRun.status.in_(("queued", "running")))).all()
        if not runs:
            return
        now = utcnow()
        for run in runs:
            items = db.scalars(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run.id)).all()
            for item in items:
                if item.status in ("queued", "running"):
                    item.status = "failed"
                    item.message = "服务重启，任务已中断"
                    item.finished_at = now
            success = sum(1 for it in items if it.status == "success")
            unchanged = sum(1 for it in items if it.status == "unchanged")
            failed = sum(1 for it in items if it.status not in ("success", "unchanged"))
            run.total = len(items)
            run.success_count = success
            run.unchanged_count = unchanged
            run.failure_count = failed
            run.finished_at = now
            if failed == 0 and len(items) > 0:
                run.status = "success"
            elif success + unchanged == 0:
                run.status = "failed"
            else:
                run.status = "partial"
        db.commit()
        log.warning("已恢复 %d 个中断的配置备份任务", len(runs))
    except Exception:  # noqa: BLE001
        log.warning("恢复中断的配置备份任务失败", exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
    finally:
        db.close()


def _finish_item_failure(db: Session, item_id: int, device_id: int | None, message: str) -> None:
    try:
        db.rollback()
    except Exception:  # noqa: BLE001
        pass
    item = db.get(ConfigBackupRunItem, item_id)
    device = db.get(ConfigBackupDevice, device_id) if device_id else None
    if item is not None:
        item.status = "failed"
        item.message = (message or "备份失败")[:500]
        item.finished_at = utcnow()
    if device is not None:
        record_failure(device, message)
    db.commit()


def _execute_item(item_id: int) -> None:
    db = get_session_factory()()
    try:
        item = db.get(ConfigBackupRunItem, item_id)
        if item is None:
            return
        device_id = item.device_id
        item.status = "running"
        item.started_at = utcnow()
        db.commit()
        device = db.get(ConfigBackupDevice, device_id) if device_id else None
        if device is None:
            _finish_item_failure(db, item_id, device_id, "设备已被删除，无法备份")
            return
        if not device.enabled:
            _finish_item_failure(db, item_id, device_id, "设备已停用，已跳过")
            return
        if device.protocol != "ssh":
            _finish_item_failure(db, item_id, device_id, "该设备采用网页导出 / 手工上传方式，请导出配置文件后手工上传")
            return
        if not (device.host or "").strip():
            _finish_item_failure(db, item_id, device_id, "未填写设备管理地址")
            return
        cred = db.get(Credential, device.credential_id) if device.credential_id else None
        if cred is None:
            _finish_item_failure(db, item_id, device_id, "未绑定 SSH 凭据，请编辑设备并选择只读账号凭据")
            return
        try:
            data, original_name = fetch_config_via_ssh(device, cred)
        except Exception as exc:  # noqa: BLE001
            msg = _friendly_ssh_error(exc, (device.host or "").strip(), int(device.port or 22))
            log.info("配置备份失败：device=%s %s", device.name, msg)
            _finish_item_failure(db, item_id, device_id, msg)
            return

        obsolete: list[str] = []
        run_id = item.run_id
        try:
            snap, changed, obsolete = store_config(
                db, device, data, original_name=original_name, source="ssh", run_id=run_id
            )
            item = db.get(ConfigBackupRunItem, item_id)
            if item is not None:
                item.snapshot_id = snap.id if snap is not None else None
                item.status = "success" if changed else "unchanged"
                item.message = "已保存新版本配置" if changed else "配置无变化，沿用最新版本"
                item.finished_at = utcnow()
            db.commit()
        except Exception as exc:  # noqa: BLE001
            log.warning("保存配置快照失败：device=%s", device.name, exc_info=True)
            _finish_item_failure(db, item_id, device_id, f"保存配置快照失败：{exc}")
            return
        _unlink_files(obsolete)
    except Exception:  # noqa: BLE001
        log.exception("配置备份子任务异常：item=%s", item_id)
        try:
            _finish_item_failure(db, item_id, None, "备份任务内部错误，请查看服务日志")
        except Exception:  # noqa: BLE001
            log.exception("记录配置备份失败状态时出错：item=%s", item_id)
    finally:
        db.close()


def _execute_run(run_id: int) -> None:
    db = get_session_factory()()
    try:
        run = db.get(ConfigBackupRun, run_id)
        if run is None:
            return
        run.status = "running"
        db.commit()
        items = db.scalars(
            select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run_id).order_by(ConfigBackupRunItem.id)
        ).all()
        item_ids = [it.id for it in items]
        if item_ids:
            workers = min(SSH_WORKERS, len(item_ids))
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="opsdock-config-pull") as pool:
                futures = {pool.submit(_execute_item, iid): iid for iid in item_ids}
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception:  # noqa: BLE001
                        log.exception("配置备份线程异常：item=%s", futures[future])

        db.expire_all()
        run = db.get(ConfigBackupRun, run_id)
        if run is None:
            return
        items = db.scalars(
            select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run_id).order_by(ConfigBackupRunItem.id)
        ).all()
        success = sum(1 for it in items if it.status == "success")
        unchanged = sum(1 for it in items if it.status == "unchanged")
        failed = sum(1 for it in items if it.status not in ("success", "unchanged"))
        run.total = len(items)
        run.success_count = success
        run.unchanged_count = unchanged
        run.failure_count = failed
        run.finished_at = utcnow()
        if failed == 0 and len(items) > 0:
            run.status = "success"
        elif success + unchanged == 0:
            run.status = "failed"
        else:
            run.status = "partial"
        try:
            log_audit(
                db,
                username=run.operator_name or None,
                source="web",
                action="config_backup.run.complete",
                resource_type="config_backup_run",
                resource_id=run.id,
                summary=f"配置备份任务 #{run.id} 完成：新版本 {success}，无变化 {unchanged}，失败 {failed}",
                result="success" if failed == 0 else "failed",
            )
        except Exception:  # noqa: BLE001
            log.warning("写入配置备份审计日志失败", exc_info=True)
        db.commit()
    except Exception:  # noqa: BLE001
        log.exception("配置备份任务执行失败：run=%s", run_id)
        try:
            db.rollback()
            run = db.get(ConfigBackupRun, run_id)
            if run is not None and run.status in ("queued", "running"):
                run.status = "failed"
                run.finished_at = utcnow()
                items = db.scalars(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run_id)).all()
                for it in items:
                    if it.status in ("queued", "running"):
                        it.status = "failed"
                        it.message = "备份任务执行异常，请查看服务日志"
                        it.finished_at = run.finished_at
                run.failure_count = sum(1 for it in items if it.status == "failed")
                db.commit()
        except Exception:  # noqa: BLE001
            log.exception("标记配置备份任务失败状态时出错：run=%s", run_id)
    finally:
        db.close()


# ---------------------------------------------------------------- ZIP export

def build_export_zip() -> tuple[Path, str]:
    db = get_session_factory()()
    tmp_path: Path | None = None
    try:
        devices = db.scalars(select(ConfigBackupDevice).order_by(ConfigBackupDevice.id)).all()
        snaps = db.scalars(
            select(ConfigBackupSnapshot).order_by(ConfigBackupSnapshot.device_id, ConfigBackupSnapshot.id.desc())
        ).all()
        by_device: dict[int, list[ConfigBackupSnapshot]] = {}
        for snap in snaps:
            by_device.setdefault(snap.device_id, []).append(snap)
        if not snaps:
            raise ConfigBackupError("还没有可导出的配置备份，请先完成一次备份或手工上传")
        root = backup_root()
        tmp_dir = root / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(tmp_dir, 0o700)
        except OSError:
            pass
        # 清理一天前残留的导出临时文件
        cutoff = time.time() - 86400
        for old in tmp_dir.glob("opsdock-config-export-*.zip"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink(missing_ok=True)
            except OSError:
                pass
        fd, tmp_name = tempfile.mkstemp(prefix="opsdock-config-export-", suffix=".zip", dir=str(tmp_dir))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        now = utcnow()
        manifest: dict[str, Any] = {
            "generated_at": now.isoformat() + "Z",
            "generator": "OpsDock 配置备份",
            "notice": "本压缩包为配置备份的明文副本，请妥善保管并按单位的数据安全要求传递与存放。",
            "retention": {
                "max_versions_per_device": RETENTION_MAX_VERSIONS,
                "max_days": RETENTION_MAX_DAYS,
                "latest_always_kept": True,
            },
            "devices": [],
            "snapshots": [],
        }
        with zipfile.ZipFile(str(tmp_path), "w", zipfile.ZIP_DEFLATED) as zf:
            for dev in devices:
                dev_snaps = by_device.get(dev.id, [])
                if not dev_snaps:
                    continue
                folder = f"{sanitize_component(dev.name, 'device', 64)}-{dev.id}"
                manifest["devices"].append(
                    {
                        "id": dev.id,
                        "name": dev.name,
                        "vendor": dev.vendor,
                        "device_type": dev.device_type,
                        "model": dev.model,
                        "protocol": dev.protocol,
                        "host": dev.host,
                        "port": dev.port,
                        "notes": dev.notes,
                    }
                )
                for snap in dev_snaps:
                    try:
                        src = _safe_relative(snap.filename)
                    except ConfigBackupError:
                        continue
                    if not src.is_file():
                        log.warning("导出时找不到快照文件：%s", snap.filename)
                        continue
                    ts = snap.created_at.strftime("%Y%m%d-%H%M%S") if snap.created_at else "unknown"
                    arc_name = f"{folder}/{ts}_{snap.id}_{sanitize_component(snap.original_name, f'config-{snap.id}{_extension(snap.original_name)}', 120)}"
                    zf.write(str(src), arc_name)
                    manifest["snapshots"].append(
                        {
                            "id": snap.id,
                            "device_id": snap.device_id,
                            "device_name": dev.name,
                            "zip_path": arc_name,
                            "original_name": snap.original_name,
                            "sha256": snap.sha256,
                            "size_bytes": snap.size_bytes,
                            "source": snap.source,
                            "run_id": snap.run_id,
                            "created_at": snap.created_at.isoformat() + "Z" if snap.created_at else None,
                        }
                    )
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        if not manifest["snapshots"]:
            raise ConfigBackupError("没有找到实际可导出的备份文件")
        filename = f"opsdock-config-backups-{now:%Y%m%d-%H%M%S}.zip"
        return tmp_path, filename
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    finally:
        db.close()
