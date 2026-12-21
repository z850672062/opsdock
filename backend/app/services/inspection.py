from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import re
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_session_factory
from ..models import Credential, InspectionResult, InspectionRun, InspectionTarget, Link, utcnow
from .crypto import decrypt_text

log = logging.getLogger("opsdock.inspection")

MAX_WORKERS = 10

DEFAULT_CONFIG: dict[str, dict[str, Any]] = {
    "url": {
        "timeout": 10, "keyword": "", "keyword_mode": "contains",
        "latency_warn_ms": 2000, "latency_fail_ms": 5000, "cert_warn_days": 30, "cert_fail_days": 7,
    },
    "port": {"timeout": 5, "latency_warn_ms": 1000},
    "server_ssh": {
        "timeout": 10, "services": "sshd",
        "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90, "disk_warn": 80, "disk_fail": 90,
    },
    "netdev_snmp": {
        "timeout": 3, "retries": 1, "sample_seconds": 3,
        "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90,
        "temp_warn": 65, "temp_fail": 75, "util_warn": 80, "util_fail": 95,
        "err_delta_warn": 100, "interfaces_monitored": "",
    },
    "netdev_ssh": {
        "timeout": 10, "vendor": "auto",
        "cpu_warn": 80, "cpu_fail": 90, "mem_warn": 80, "mem_fail": 90,
    },
}

STATUS_PRIORITY = {"OK": 0, "WARN": 1, "FAIL": 2, "ERROR": 3}


def merged_config(target_type: str, config: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG.get(target_type, {}))
    if isinstance(config, dict):
        for k, v in config.items():
            if v is not None:
                cfg[k] = v
    return cfg


def _res(key: str, label: str, status: str, message: str = "", value: dict[str, Any] | None = None, duration_ms: int = 0) -> dict[str, Any]:
    return {
        "check_key": key, "check_label": label, "status": status,
        "message": (message or "")[:1000], "value": value, "duration_ms": int(duration_ms),
    }


def _num(value: Any) -> float | None:
    try:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        m = re.search(r"-?\d+(?:\.\d+)?", str(value))
        return float(m.group(0)) if m else None
    except (TypeError, ValueError):
        return None


def judge_high(value: float, warn: float, fail: float) -> str:
    if value >= fail:
        return "FAIL"
    if value >= warn:
        return "WARN"
    return "OK"


def worst_status(statuses: list[str]) -> str:
    out = "OK"
    for s in statuses:
        if STATUS_PRIORITY.get(s, 0) > STATUS_PRIORITY.get(out, 0):
            out = s
    return out


def _fmt_uptime(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    sec = int(seconds)
    days, rem = divmod(sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    return f"{days} 天 {hours} 小时 {minutes} 分" if days else f"{hours} 小时 {minutes} 分"


# ---------------------------------------------------------------- URL / port

def _fetch_cert_info(host: str, port: int = 443, timeout: float = 5.0) -> dict[str, Any]:
    """读取证书信息（不校验证书链，内网自签名证书也能查看到期时间）。"""
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                der = ssock.getpeercert(binary_form=True)
        if not der:
            return {"error": "未获取到证书"}
        from cryptography import x509

        cert = x509.load_der_x509_certificate(der)

        def attrs(name: Any) -> dict[str, str]:
            out: dict[str, str] = {}
            for attr in name:
                key = getattr(attr.oid, "_name", None) or attr.oid.dotted_string
                out.setdefault(str(key), str(attr.value))
            return out

        nb = getattr(cert, "not_valid_before_utc", None) or cert.not_valid_before.replace(tzinfo=timezone.utc)
        na = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        subject = attrs(cert.subject)
        issuer = attrs(cert.issuer)
        return {
            "subject": subject, "issuer": issuer,
            "not_before": nb.isoformat(), "not_after": na.isoformat(),
            "days_remaining": (na - now).days,
            "serial": format(cert.serial_number, "x"),
            "self_signed": subject == issuer,
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _is_local_host(host: str) -> bool:
    return (host or "").strip().lower().strip("[]") in {"localhost", "127.0.0.1", "::1"}


def _is_local_url(url: str) -> bool:
    try:
        return _is_local_host(httpx.URL(url).host or "")
    except Exception:  # noqa: BLE001
        return False


def _to_host_docker_internal(url: str) -> str:
    """把 URL 里的 localhost / 127.0.0.1 换回 Docker 宿主机的 host.docker.internal（容器内访问宿主机服务）。"""
    return re.sub(r"^(https?://)(?:localhost|127\.0\.0\.1|\[::1\])(?=[:/?#]|$)", r"\1host.docker.internal", url, count=1, flags=re.I)


def _http_get(url: str, timeout: float, verify: bool) -> tuple[int, str, int, bytes]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; OpsDock-Inspect/1.0)"}
    with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers, verify=verify) as client:
        with client.stream("GET", url) as resp:
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) >= 256 * 1024:
                    break
            return resp.status_code, str(resp.url), len(resp.history), body


def _is_cert_error(exc: Exception) -> bool:
    text = str(exc).lower()
    if "certificate_verify_failed" in text or "certificate verify failed" in text:
        return True
    cause = getattr(exc, "__cause__", None)
    return isinstance(cause, ssl.SSLCertVerificationError) or isinstance(exc, ssl.SSLError)


def check_url(target: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    url = str(target.get("host") or "")
    timeout = float(cfg.get("timeout") or 10)
    verify = cfg.get("verify_ssl", True)
    if isinstance(verify, str):
        verify = verify.strip().lower() not in ("0", "false", "no", "off", "")
    verify = bool(verify)
    started = time.perf_counter()
    status_code: int | None = None
    final_url = ""
    redirects = 0
    body = b""
    error: str | None = None
    ssl_trust_issue: str | None = None
    host_rewritten = False
    used_url = url
    candidates = [url]
    if _is_local_url(url):
        alt = _to_host_docker_internal(url)
        if alt and alt != url:
            candidates.append(alt)
    last_exc: Exception | None = None
    for cand in candidates:
        ssl_trust_issue = None
        try:
            try:
                if verify:
                    status_code, final_url, redirects, body = _http_get(cand, timeout, True)
                else:
                    status_code, final_url, redirects, body = _http_get(cand, timeout, False)
            except Exception as exc:  # noqa: BLE001
                if verify and _is_cert_error(exc):
                    # 内网常见自签名证书：忽略证书校验再试一次，同时记录“证书不受信任”警告
                    ssl_trust_issue = "证书校验未通过（自签名或不受信任的证书）"
                    status_code, final_url, redirects, body = _http_get(cand, timeout, False)
                else:
                    raise
            used_url = cand
            host_rewritten = cand != url
            break
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            continue
    else:
        error = str(last_exc) if last_exc is not None else "无响应"
    if not error and host_rewritten:
        final_url = final_url or used_url
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if error or status_code is None:
        return [_res("http_status", "HTTP 访问", "FAIL", f"请求失败：{error or '无响应'}", {"url": url}, elapsed_ms)]

    out: list[dict[str, Any]] = []
    if status_code >= 500:
        st = "FAIL"
    elif status_code >= 400:
        st = "WARN"
    else:
        st = "OK"
    extra_notes = ""
    if ssl_trust_issue:
        extra_notes += "（证书校验未通过，已忽略）"
    if host_rewritten:
        extra_notes += "（已自动改用 host.docker.internal 访问宿主机服务）"
    out.append(
        _res(
            "http_status", "HTTP 状态码", st,
            f"HTTP {status_code}" + (f"（重定向 {redirects} 次，最终地址 {final_url}）" if redirects else "") + extra_notes,
            {"status_code": status_code, "redirects": redirects, "final_url": final_url,
             "elapsed_ms": elapsed_ms, "host_rewritten": host_rewritten, "checked_url": used_url},
        )
    )
    if ssl_trust_issue:
        out.append(_res("ssl_trust", "SSL 证书信任", "WARN", ssl_trust_issue + "（已忽略证书校验完成可用性检查）",
                        {"verify_ssl": verify}))
    elif not verify:
        out.append(_res("ssl_trust", "SSL 证书信任", "OK", "已按配置关闭证书校验（verify_ssl=false）", {"verify_ssl": False}))
    lt_warn = float(cfg.get("latency_warn_ms") or 2000)
    lt_fail = float(cfg.get("latency_fail_ms") or 5000)
    out.append(_res("latency", "响应耗时", judge_high(elapsed_ms, lt_warn, lt_fail), f"{elapsed_ms} ms", {"latency_ms": elapsed_ms}, elapsed_ms))

    final_low = (final_url or url).lower()
    if url.lower().startswith("https://") or final_low.startswith("https://"):
        parsed = httpx.URL(final_url or url)
        port = parsed.port or 443
        cert = _fetch_cert_info(parsed.host or "", port, timeout=min(timeout, 6))
        if cert.get("error"):
            out.append(_res("ssl_cert", "SSL 证书", "WARN", f"未获取到证书信息：{cert['error']}"))
        else:
            days = int(cert.get("days_remaining", 0))
            cw = int(cfg.get("cert_warn_days") or 30)
            cf = int(cfg.get("cert_fail_days") or 7)
            st = "FAIL" if days < cf else "WARN" if days < cw else "OK"
            note = "（自签名证书）" if cert.get("self_signed") else ""
            out.append(_res("ssl_cert", "SSL 证书", st, f"剩余 {days} 天{note}（到期 {str(cert.get('not_after', ''))[:10]}）", {
                "days_remaining": days, "not_after": cert.get("not_after"), "subject": cert.get("subject"),
                "issuer": cert.get("issuer"), "self_signed": cert.get("self_signed", False),
            }))

    kw = str(cfg.get("keyword") or "").strip()
    if kw:
        text = body.decode("utf-8", errors="ignore")
        found = kw in text
        mode = str(cfg.get("keyword_mode") or "contains")
        ok = found if mode == "contains" else not found
        out.append(_res("keyword", "关键词断言", "OK" if ok else "FAIL",
                        f"{'包含' if found else '未包含'}关键词「{kw}」" + ("（要求不包含）" if mode == "not_contains" else ""),
                        {"keyword": kw, "found": found, "mode": mode}))
    return out


def check_port(target: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    host = str(target.get("host") or "")
    port = int(target.get("port") or 0)
    timeout = float(cfg.get("timeout") or 5)
    started = time.perf_counter()
    host_rewritten = False
    try:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
        except OSError as exc:
            if _is_local_host(host):
                # 容器内访问宿主机服务：localhost 连不上时改用 host.docker.internal 重试
                with socket.create_connection(("host.docker.internal", port), timeout=timeout):
                    pass
                host_rewritten = True
            else:
                raise exc
    except OSError as exc:
        return [_res("tcp", "TCP 端口连通", "FAIL", f"连接 {host}:{port} 失败：{exc}", {"host": host, "port": port}, int((time.perf_counter() - started) * 1000))]
    latency = int((time.perf_counter() - started) * 1000)
    warn = float(cfg.get("latency_warn_ms") or 1000)
    st = "WARN" if latency >= warn else "OK"
    note = "（已自动改用 host.docker.internal 访问宿主机服务）" if host_rewritten else ""
    return [_res("tcp", "TCP 端口连通", st, f"{host}:{port} 可连接，耗时 {latency} ms{note}",
                 {"host": host, "port": port, "latency_ms": latency, "host_rewritten": host_rewritten}, latency)]


# ---------------------------------------------------------------- SSH helpers

def _load_private_key(key_text: str, passphrase: str):
    import paramiko
    from io import StringIO

    last: Exception | None = None
    for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
        try:
            return cls.from_private_key(StringIO(key_text), password=passphrase or None)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise ValueError(f"私钥解析失败：{last}")


def _open_ssh(host: str, port: int, username: str, secret: str, passphrase: str, key_based: bool, timeout: float):
    import paramiko

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kwargs: dict[str, Any] = dict(
        hostname=host, port=port or 22, username=username, timeout=timeout,
        banner_timeout=timeout, auth_timeout=timeout, look_for_keys=False, allow_agent=False,
    )
    if key_based:
        kwargs["pkey"] = _load_private_key(secret, passphrase)
    else:
        kwargs["password"] = secret
    client.connect(**kwargs)
    return client


def _ssh_exec(client: Any, cmd: str, timeout: float = 10) -> str:
    try:
        _stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
        out = stdout.read().decode("utf-8", "ignore")
        if not out.strip():
            out = stderr.read().decode("utf-8", "ignore")
        return out
    except Exception as exc:  # noqa: BLE001
        return f"__ERROR__{exc}"


# ---------------------------------------------------------------- pure parsers (Linux)

def parse_cpu_from_stat(line1: str, line2: str) -> float | None:
    def parse(line: str) -> list[int] | None:
        parts = line.split()
        if not parts or parts[0] != "cpu":
            return None
        try:
            return [int(x) for x in parts[1:9]]
        except ValueError:
            return None

    a = parse(line1)
    b = parse(line2)
    if not a or not b:
        return None
    # user nice system idle iowait irq softirq steal
    def sums(v: list[int]) -> tuple[int, int]:
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        total = sum(v)
        return total, idle

    total_a, idle_a = sums(a)
    total_b, idle_b = sums(b)
    dt = total_b - total_a
    di = idle_b - idle_a
    if dt <= 0:
        return None
    return round(max(0.0, min(100.0, (1 - di / dt) * 100)), 1)


def parse_free_memory(text: str) -> tuple[float, float] | None:
    """Return (total_bytes, available_bytes). Supports `free -b` / `free -k` (new & old column layouts)."""
    header: list[str] | None = None
    for line in (text or "").splitlines():
        parts = line.split()
        if not parts:
            continue
        low = [p.lower() for p in parts]
        if header is None and "total" in low and "used" in low and "free" in low:
            header = low
            continue
        if not low[0].startswith("mem"):
            continue
        try:
            nums = [float(x) for x in parts[1:]]
        except ValueError:
            continue
        if not nums or nums[0] <= 0:
            continue
        h = header or []

        def val(name: str) -> float:
            if name in h and h.index(name) < len(nums):
                return nums[h.index(name)]
            return 0.0

        if "available" in h:
            available = val("available")
        elif "buffers" in h or "cached" in h:
            available = val("free") + val("buffers") + val("cached")
        elif len(nums) >= 6:
            available = nums[5]
        else:
            available = nums[2] + (nums[4] if len(nums) > 4 else 0) + (nums[5] if len(nums) > 5 else 0)
        return float(nums[0]), float(available)
    return None


def parse_df(text: str) -> list[dict[str, Any]]:
    mounts: list[dict[str, Any]] = []
    skip = ("/dev", "/sys", "/proc", "/run", "/snap", "/boot/efi")
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) < 6 or parts[0] == "Filesystem":
            continue
        try:
            total_k = int(parts[1])
            used_k = int(parts[2])
        except ValueError:
            continue
        mount = parts[5]
        if mount.startswith(skip) or total_k <= 0:
            continue
        try:
            pct = float(parts[4].rstrip("%"))
        except ValueError:
            pct = used_k / total_k * 100
        mounts.append({
            "mount": mount, "total_gb": round(total_k / 1024 / 1024, 1),
            "used_gb": round(used_k / 1024 / 1024, 1), "used_pct": round(pct, 1),
        })
    return mounts


def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        s = line.strip()
        if s:
            return s
    return ""


# ---------------------------------------------------------------- server SSH (Linux)

def check_server_ssh(target: dict[str, Any], cfg: dict[str, Any], cred: dict[str, Any]) -> list[dict[str, Any]]:
    host = str(target.get("host") or "")
    port = int(target.get("port") or 22)
    timeout = float(cfg.get("timeout") or 10)
    started = time.perf_counter()
    try:
        client = _open_ssh(host, port, str(cred.get("username") or ""), str(cred.get("secret") or ""),
                           str(cred.get("passphrase") or ""), cred.get("type") == "ssh_key", timeout)
    except Exception as exc:  # noqa: BLE001
        return [_res("ssh_login", "SSH 登录", "ERROR", f"SSH 连接或认证失败：{exc}", None, int((time.perf_counter() - started) * 1000))]
    out: list[dict[str, Any]] = [
        _res("ssh_login", "SSH 登录", "OK", f"SSH 登录成功（{host}:{port}）", None, int((time.perf_counter() - started) * 1000))
    ]
    try:
        hostname = _first_line(_ssh_exec(client, "hostname 2>/dev/null || cat /etc/hostname 2>/dev/null"))
        os_line = _first_line(_ssh_exec(client, "grep -E '^(PRETTY_NAME|VERSION)=' /etc/os-release 2>/dev/null | head -1"))
        os_text = os_line.split("=", 1)[1].strip('"') if "=" in os_line else os_line
        kernel = _first_line(_ssh_exec(client, "uname -r 2>/dev/null"))
        up_raw = _first_line(_ssh_exec(client, "cat /proc/uptime 2>/dev/null"))
        uptime_sec = _num(up_raw.split()[0]) if up_raw else None
        load_raw = _first_line(_ssh_exec(client, "cat /proc/loadavg 2>/dev/null"))
        cores_raw = _first_line(_ssh_exec(client, "nproc 2>/dev/null || grep -c ^processor /proc/cpuinfo 2>/dev/null"))
        cores = int(cores_raw) if cores_raw.isdigit() else None
        out.append(_res(
            "system", "系统信息", "OK",
            f"{hostname or host} · {os_text or kernel or '未知系统'} · 运行 {_fmt_uptime(uptime_sec)}",
            {"hostname": hostname, "os": os_text, "kernel": kernel, "uptime_seconds": uptime_sec, "load": load_raw, "cores": cores},
        ))

        cpu_raw = _ssh_exec(client, "head -1 /proc/stat; sleep 1; head -1 /proc/stat", timeout=15)
        lines = [ln for ln in cpu_raw.splitlines() if ln.startswith("cpu")]
        cpu = parse_cpu_from_stat(lines[0], lines[1]) if len(lines) >= 2 else None
        if cpu is None:
            out.append(_res("cpu", "CPU 使用率", "WARN", "未能解析 CPU 使用率（/proc/stat 输出异常）", {"raw": cpu_raw[:200]}))
        else:
            out.append(_res("cpu", "CPU 使用率", judge_high(cpu, float(cfg.get("cpu_warn") or 80), float(cfg.get("cpu_fail") or 90)),
                            f"{cpu}%", {"cpu_pct": cpu}))

        mem_raw = _ssh_exec(client, "free -b 2>/dev/null || free -k 2>/dev/null")
        mem = parse_free_memory(mem_raw)
        if mem is None or mem[0] <= 0:
            out.append(_res("mem", "内存使用率", "WARN", "未能解析内存使用率（free 输出异常）", {"raw": mem_raw[:200]}))
        else:
            total, avail = mem
            pct = round((total - avail) / total * 100, 1)
            out.append(_res("mem", "内存使用率", judge_high(pct, float(cfg.get("mem_warn") or 80), float(cfg.get("mem_fail") or 90)),
                            f"{pct}%（可用 {round(avail / 1024 ** 3, 1)} GB / 共 {round(total / 1024 ** 3, 1)} GB）",
                            {"mem_pct": pct, "total_bytes": total, "available_bytes": avail}))

        disk_raw = _ssh_exec(client, "df -P -k 2>/dev/null")
        mounts = parse_df(disk_raw)
        if not mounts:
            out.append(_res("disk", "磁盘使用率", "WARN", "未能解析磁盘使用率（df 输出异常）", {"raw": disk_raw[:200]}))
        else:
            worst = max(mounts, key=lambda m: m["used_pct"])
            st = judge_high(worst["used_pct"], float(cfg.get("disk_warn") or 80), float(cfg.get("disk_fail") or 90))
            out.append(_res("disk", "磁盘使用率", st,
                            f"最高 {worst['mount']} {worst['used_pct']}%（{worst['used_gb']} GB / {worst['total_gb']} GB）",
                            {"mounts": mounts}))

        svc_raw = str(cfg.get("services") or "").strip()
        if svc_raw:
            svcs = [s.strip() for s in re.split(r"[,，\s]+", svc_raw) if s.strip() and re.fullmatch(r"[A-Za-z0-9_.@-]{1,40}", s.strip())]
            if svcs:
                active: list[str] = []
                down_svcs: list[str] = []
                for svc in svcs:
                    cmd = f"systemctl is-active {svc} 2>/dev/null || (pgrep -x {svc} >/dev/null 2>&1 && echo active || echo inactive)"
                    status_text = _first_line(_ssh_exec(client, cmd)) or "unknown"
                    if status_text == "active":
                        active.append(svc)
                    else:
                        down_svcs.append(f"{svc}({status_text})")
                out.append(_res("services", "关键服务", "FAIL" if down_svcs else "OK",
                                ("全部运行中：" + ", ".join(svcs)) if not down_svcs else ("未运行：" + ", ".join(down_svcs)),
                                {"active": active, "inactive": down_svcs}))

        ts_raw = _first_line(_ssh_exec(
            client,
            "timedatectl show -p NTPSynchronized --value 2>/dev/null || (chronyc tracking 2>/dev/null | grep -i 'System time' | head -1) || echo unknown",
        )) or "unknown"
        ts_low = ts_raw.strip().lower()
        if ts_low == "yes":
            out.append(_res("timesync", "时间同步", "OK", "NTP 已同步"))
        elif ts_low == "no":
            out.append(_res("timesync", "时间同步", "WARN", "NTP 未同步（timedatectl: NTPSynchronized=no）", {"raw": ts_raw.strip()}))
        else:
            out.append(_res("timesync", "时间同步", "OK", f"无法自动判断 NTP 状态：{ts_raw.strip()[:120]}", {"raw": ts_raw.strip()}))
    except Exception as exc:  # noqa: BLE001
        out.append(_res("internal", "执行异常", "ERROR", f"巡检执行异常：{exc}"))
    finally:
        try:
            client.close()
        except Exception:  # noqa: BLE001
            pass
    return out


# ---------------------------------------------------------------- network devices via SSH

def parse_iface_brief(vendor: str, text: str) -> tuple[int, list[str], int]:
    up = 0
    down: list[str] = []
    admin_down = 0
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith(("interface", "port", "----", "===")) or "ip-address" in low or "phystatus" in low:
            continue
        tokens = line.split()
        name = tokens[0]
        if not re.match(r"^[A-Za-z]", name):
            continue
        if vendor in ("cisco", "ruijie"):
            if len(tokens) < 4:
                continue
            if "administratively" in low:
                admin_down += 1
                continue
            status, proto = tokens[-2].lower(), tokens[-1].lower()
            if status == "up" and proto == "up":
                up += 1
            elif status in ("up", "down") and proto in ("up", "down"):
                down.append(name)
        else:
            if len(tokens) < 3:
                continue
            phy, proto = tokens[1].lower(), tokens[2].lower()
            if phy.startswith("*") or "administratively" in low:
                admin_down += 1
                continue
            if phy == "up" and proto == "up":
                up += 1
            elif "down" in phy or "down" in proto:
                down.append(name)
            else:
                up += 1
    return up, down, admin_down


def _first_pct(text: str, pattern: str | None = None) -> float | None:
    if pattern:
        m = re.search(pattern, text or "", re.I)
        if m:
            try:
                return float(m.group(1))
            except (ValueError, IndexError):
                pass
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text or "")
    return float(m.group(1)) if m else None


def _netdev_cpu_mem(client: Any, vendor: str) -> tuple[float | None, float | None, str]:
    raw = ""
    cpu: float | None = None
    mem: float | None = None
    if vendor == "huawei":
        cpu_raw = _ssh_exec(client, "display cpu-usage")
        mem_raw = _ssh_exec(client, "display memory-usage")
        cpu = _first_pct(cpu_raw, r"CPU\s*Usage[^0-9%]{0,40}(\d+(?:\.\d+)?)\s*%")
        mem = _first_pct(mem_raw, r"Memory\s*Using\s*Percentage[^0-9%]{0,40}(\d+(?:\.\d+)?)\s*%")
        raw = (cpu_raw + "\n" + mem_raw)[:400]
    elif vendor == "h3c":
        cpu_raw = _ssh_exec(client, "display cpu-usage")
        mem_raw = _ssh_exec(client, "display memory")
        cpu = _first_pct(cpu_raw, r"CPU\s*usage[^0-9%]{0,40}(\d+(?:\.\d+)?)\s*%")
        mem = _first_pct(mem_raw, r"(?:Memory|Mem)[^\n%]{0,50}?(\d+(?:\.\d+)?)\s*%")
        raw = (cpu_raw + "\n" + mem_raw)[:400]
    elif vendor == "cisco":
        cpu_raw = _ssh_exec(client, "show processes cpu | include CPU utilization")
        mem_raw = _ssh_exec(client, "show processes memory | include Processor Pool Total")
        cpu = _first_pct(cpu_raw, r"five seconds:\s*(\d+(?:\.\d+)?)\s*%")
        m = re.search(r"Total:\s*(\d+)\s+Used:\s*(\d+)", mem_raw or "", re.I)
        if m:
            total = float(m.group(1))
            used = float(m.group(2))
            if total > 0:
                mem = round(used / total * 100, 1)
        raw = (cpu_raw + "\n" + mem_raw)[:400]
    else:
        cpu_raw = _ssh_exec(client, "show cpu")
        mem_raw = _ssh_exec(client, "show memory")
        cpu = _first_pct(cpu_raw)
        mem = _first_pct(mem_raw)
        raw = (cpu_raw + "\n" + mem_raw)[:400]
    return cpu, mem, raw


def check_netdev_ssh(target: dict[str, Any], cfg: dict[str, Any], cred: dict[str, Any]) -> list[dict[str, Any]]:
    host = str(target.get("host") or "")
    port = int(target.get("port") or 22)
    timeout = float(cfg.get("timeout") or 10)
    started = time.perf_counter()
    try:
        client = _open_ssh(host, port, str(cred.get("username") or ""), str(cred.get("secret") or ""),
                           str(cred.get("passphrase") or ""), cred.get("type") == "ssh_key", timeout)
    except Exception as exc:  # noqa: BLE001
        return [_res("ssh_login", "SSH 登录", "ERROR", f"SSH 连接或认证失败：{exc}", None, int((time.perf_counter() - started) * 1000))]
    out: list[dict[str, Any]] = [
        _res("ssh_login", "SSH 登录", "OK", f"SSH 登录成功（{host}:{port}）", None, int((time.perf_counter() - started) * 1000))
    ]
    try:
        # 关闭分页（不同厂商命令，失败忽略）
        for cmd in ("screen-length 0 temporary", "screen-length disable", "terminal length 0"):
            _ssh_exec(client, cmd, timeout=5)

        vendor = str(cfg.get("vendor") or "auto").lower()
        version_out = ""
        if vendor in ("auto", "huawei", "h3c", "ruijie"):
            ver_disp = _ssh_exec(client, "display version", timeout=10)
            if vendor == "auto":
                low = ver_disp.lower()
                if "huawei" in low or "vrp" in low:
                    vendor = "huawei"
                elif "h3c" in low or "comware" in low:
                    vendor = "h3c"
                elif "ruijie" in low or "rgos" in low:
                    vendor = "ruijie"
            if vendor in ("huawei", "h3c", "ruijie"):
                version_out = ver_disp
        if vendor in ("auto", "cisco"):
            ver_show = _ssh_exec(client, "show version", timeout=10)
            if vendor == "auto" and ("cisco" in ver_show.lower() or "ios" in ver_show.lower()):
                vendor = "cisco"
            if vendor == "cisco":
                version_out = ver_show
        if vendor == "auto":
            vendor = "unknown"

        uptime_text = ""
        m = re.search(r"uptime is\s+(.+)", version_out or "", re.I)
        if m:
            uptime_text = m.group(1).strip().splitlines()[0][:100]
        excerpt = _first_line(version_out)[:120]
        out.append(_res(
            "version", "版本 / 运行时长", "OK",
            (f"设备运行时长：{uptime_text}" if uptime_text else "已获取版本信息（未解析到运行时长）"),
            {"vendor": vendor, "uptime": uptime_text, "excerpt": excerpt},
        ))

        iface_cmd = "display interface brief" if vendor in ("huawei", "h3c") else "show ip interface brief"
        iface_out = _ssh_exec(client, iface_cmd, timeout=12)
        if iface_out.startswith("__ERROR__"):
            out.append(_res("interfaces", "接口摘要", "WARN", f"命令执行失败：{iface_out[9:]}"))
        else:
            up_count, down_list, admin_down = parse_iface_brief(vendor, iface_out)
            st = "WARN" if down_list else "OK"
            shown = ", ".join(down_list[:10]) + ("…" if len(down_list) > 10 else "")
            msg = f"接口 up {up_count} 个" + (f"，非预期 down {len(down_list)} 个：{shown}" if down_list else "") + (f"（另有 {admin_down} 个管理性关闭）" if admin_down else "")
            out.append(_res("interfaces", "接口摘要", st, msg, {"up": up_count, "down": down_list[:50], "admin_down": admin_down}))

        cpu, mem, raw = _netdev_cpu_mem(client, vendor)
        if cpu is None:
            out.append(_res("cpu", "CPU 使用率", "OK", "已执行命令，但未能解析 CPU 数值", {"raw": raw[:200]}))
        else:
            out.append(_res("cpu", "CPU 使用率", judge_high(cpu, float(cfg.get("cpu_warn") or 80), float(cfg.get("cpu_fail") or 90)),
                            f"{cpu}%", {"cpu_pct": cpu}))
        if mem is None:
            out.append(_res("mem", "内存使用率", "OK", "已执行命令，但未能解析内存数值", {"raw": raw[:200]}))
        else:
            out.append(_res("mem", "内存使用率", judge_high(mem, float(cfg.get("mem_warn") or 80), float(cfg.get("mem_fail") or 90)),
                            f"{mem}%", {"mem_pct": mem}))
    except Exception as exc:  # noqa: BLE001
        out.append(_res("internal", "执行异常", "ERROR", f"巡检执行异常：{exc}"))
    finally:
        try:
            client.close()
        except Exception:  # noqa: BLE001
            pass
    return out


# ---------------------------------------------------------------- network devices via SNMP

OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
P_IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
P_IF_ADMIN = "1.3.6.1.2.1.2.2.1.7"
P_IF_OPER = "1.3.6.1.2.1.2.2.1.8"
P_IF_IN_ERR = "1.3.6.1.2.1.2.2.1.14"
P_IF_OUT_ERR = "1.3.6.1.2.1.2.2.1.20"
P_IF_IN_DISC = "1.3.6.1.2.1.2.2.1.13"
P_IF_OUT_DISC = "1.3.6.1.2.1.2.2.1.19"
P_IF_HIGHSPEED = "1.3.6.1.2.1.31.1.1.1.15"
P_IF_HC_IN = "1.3.6.1.2.1.31.1.1.1.6"
P_IF_HC_OUT = "1.3.6.1.2.1.31.1.1.1.10"

# 首批适配：华为 / H3C / Cisco 的 CPU、内存、温度（私有 MIB）
VENDOR_METRIC_OIDS: dict[str, dict[str, str]] = {
    "huawei": {
        "cpu": "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5",
        "mem": "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.7",
        "temp": "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.11",
    },
    "h3c": {
        "cpu": "1.3.6.1.4.1.25506.2.6.1.1.1.1.6",
        "mem": "1.3.6.1.4.1.25506.2.6.1.1.1.1.7",
        "temp": "1.3.6.1.4.1.25506.2.6.1.1.1.1.12",
    },
    "cisco": {
        "cpu": "1.3.6.1.4.1.9.9.109.1.1.1.1.8",
        "mem_used": "1.3.6.1.4.1.9.9.48.1.1.1.5",
        "mem_free": "1.3.6.1.4.1.9.9.48.1.1.1.6",
    },
}


def _val_str(val: Any) -> str:
    try:
        return str(val.prettyPrint())
    except Exception:  # noqa: BLE001
        return str(val)


class SnmpClient:
    """Thin async wrapper over pysnmp 7 asyncio HLAPI (SNMP v1 / v2c / v3)."""

    def __init__(self, host: str, port: int, cred: dict[str, Any], timeout: float = 3.0, retries: int = 1):
        from pysnmp.hlapi.v3arch import asyncio as ha

        self.ha = ha
        self.host = host
        self.port = int(port or 161)
        self.timeout = float(timeout or 3)
        self.retries = int(retries or 0)
        self.engine = ha.SnmpEngine()
        self.auth = self._build_auth(cred)

    def _build_auth(self, cred: dict[str, Any]):
        ha = self.ha
        ctype = cred.get("type")
        extra = cred.get("extra") or {}
        if ctype == "snmp_v3":
            username = str(cred.get("username") or "")
            auth_proto = str(extra.get("auth_protocol") or "SHA").upper()
            priv_proto = str(extra.get("priv_protocol") or "AES").upper()
            auth_key = str(cred.get("secret") or "")
            priv_key = str(cred.get("passphrase") or "")
            auth_map = {"SHA": ha.usmHMACSHAAuthProtocol, "MD5": ha.usmHMACMD5AuthProtocol, "NONE": ha.usmNoAuthProtocol}
            priv_map = {"AES": ha.usmAesCfb128Protocol, "DES": ha.usmDESPrivProtocol, "NONE": ha.usmNoPrivProtocol}
            ap = auth_map.get(auth_proto, ha.usmHMACSHAAuthProtocol)
            pp = priv_map.get(priv_proto, ha.usmAesCfb128Protocol)
            if ap == ha.usmNoAuthProtocol or not auth_key:
                return ha.UsmUserData(username)
            if pp == ha.usmNoPrivProtocol or not priv_key:
                return ha.UsmUserData(username, authKey=auth_key, authProtocol=ap)
            return ha.UsmUserData(username, authKey=auth_key, privKey=priv_key, authProtocol=ap, privProtocol=pp)
        community = str(cred.get("secret") or "public")
        mp_model = 0 if str(extra.get("version") or "v2c").lower() == "v1" else 1
        return ha.CommunityData(community, mpModel=mp_model)

    async def _target(self):
        return await self.ha.UdpTransportTarget.create((self.host, self.port), timeout=self.timeout, retries=self.retries)

    async def get(self, oids: list[str]) -> dict[str, str]:
        ha = self.ha
        target = await self._target()
        var_binds = [ha.ObjectType(ha.ObjectIdentity(o)) for o in oids]
        err_ind, err_stat, _idx, binds = await ha.get_cmd(self.engine, self.auth, target, ha.ContextData(), *var_binds)
        if err_ind:
            raise RuntimeError(str(err_ind))
        if err_stat:
            raise RuntimeError(f"SNMP 错误：{err_stat}")
        return {str(o): _val_str(v) for o, v in binds}

    async def walk(self, prefix: str, max_rows: int = 2000) -> dict[str, str]:
        ha = self.ha
        target = await self._target()
        out: dict[str, str] = {}
        current = prefix
        while len(out) < max_rows:
            err_ind, err_stat, _idx, binds = await ha.next_cmd(
                self.engine, self.auth, target, ha.ContextData(), ha.ObjectType(ha.ObjectIdentity(current))
            )
            if err_ind:
                raise RuntimeError(str(err_ind))
            if err_stat or not binds:
                break
            oid, val = binds[0]
            oid_str = str(oid)
            if not (oid_str == prefix or oid_str.startswith(prefix + ".")):
                break
            if oid_str in out:
                break
            out[oid_str] = _val_str(val)
            current = oid_str
        return out


def _make_snmp_client(host: str, port: int, cred: dict[str, Any], timeout: float, retries: int) -> Any:
    """Factory kept separate so tests can monkeypatch a fake SNMP client."""
    return SnmpClient(host, port, cred, timeout=timeout, retries=retries)


def _detect_vendor(sys_descr: str) -> str:
    low = (sys_descr or "").lower()
    if "huawei" in low or "vrp" in low or "huawei-entity" in low:
        return "huawei"
    if "h3c" in low or "comware" in low:
        return "h3c"
    if "ruijie" in low or "rgos" in low:
        return "ruijie"
    if "cisco" in low or "ios" in low:
        return "cisco"
    return ""


def _by_index(walk: dict[str, str], prefix: str) -> dict[str, str]:
    plen = len(prefix) + 1
    return {k[plen:]: v for k, v in (walk or {}).items() if k.startswith(prefix + ".")}


def _max_numeric(walk: dict[str, str]) -> float | None:
    vals = [v for v in (_num(x) for x in (walk or {}).values()) if v is not None]
    return max(vals) if vals else None


def cisco_mem_percent(used_walk: dict[str, str], free_walk: dict[str, str]) -> float | None:
    used = _by_index(used_walk, VENDOR_METRIC_OIDS["cisco"]["mem_used"])
    free = _by_index(free_walk, VENDOR_METRIC_OIDS["cisco"]["mem_free"])
    pcts: list[float] = []
    for idx, u in used.items():
        if idx not in free:
            continue
        uv, fv = _num(u), _num(free[idx])
        if uv is None or fv is None or uv + fv <= 0:
            continue
        pcts.append(round(uv / (uv + fv) * 100, 1))
    return max(pcts) if pcts else None


def compute_rate_checks(
    interfaces: list[dict[str, Any]], s1: dict[str, dict[str, str]], s2: dict[str, dict[str, str]], dt: float, err_warn: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Pure helper: compute per-interface utilization and error deltas between two samples."""
    util_rows: list[dict[str, Any]] = []
    total_err_delta = 0.0
    for item in interfaces:
        idx = item["idx"]
        name = item["name"]
        if not item.get("oper_up"):
            continue
        din = (_num(s2["in"].get(k_of(s2["in"], idx))) or 0) - (_num(s1["in"].get(k_of(s1["in"], idx))) or 0)
        dout = (_num(s2["out"].get(k_of(s2["out"], idx))) or 0) - (_num(s1["out"].get(k_of(s1["out"], idx))) or 0)
        speed = item.get("speed_mbps") or 0
        if din >= 0 and dout >= 0 and speed > 0 and dt > 0:
            util = round((din + dout) * 8 / (dt * speed * 1e6) * 100, 1)
            util_rows.append({"idx": idx, "name": name, "util_pct": util, "speed_mbps": speed})
        for key in ("in_err", "out_err", "in_disc", "out_disc"):
            a = _num(s1[key].get(k_of(s1[key], idx))) or 0
            b = _num(s2[key].get(k_of(s2[key], idx))) or 0
            if b >= a:
                total_err_delta += b - a
    util_rows.sort(key=lambda x: x["util_pct"], reverse=True)
    return {"top": util_rows[:5], "max": util_rows[0]["util_pct"] if util_rows else None}, {
        "total_delta": total_err_delta, "warn_threshold": err_warn
    }


def k_of(sample: dict[str, str], idx: str) -> str:
    # sample keys are full OIDs ending with ".<idx>"
    for k in sample:
        if k.endswith("." + idx):
            return k
    return idx


async def _snmp_collect(client: Any, sample_seconds: float) -> dict[str, Any]:
    data: dict[str, Any] = {"sys": None, "error": None, "if": {}, "vendor": {}, "counters": None, "notes": []}
    try:
        data["sys"] = await client.get([OID_SYS_DESCR, OID_SYS_UPTIME, OID_SYS_NAME])
    except Exception as exc:  # noqa: BLE001
        data["error"] = str(exc)
        return data
    vendor = _detect_vendor(str(data["sys"].get(OID_SYS_DESCR) or ""))
    data["vendor_name"] = vendor
    try:
        data["if"] = {
            "descr": await client.walk(P_IF_DESCR),
            "admin": await client.walk(P_IF_ADMIN),
            "oper": await client.walk(P_IF_OPER),
        }
        try:
            data["if"]["speed"] = await client.walk(P_IF_HIGHSPEED)
        except Exception:  # noqa: BLE001
            data["if"]["speed"] = {}
    except Exception as exc:  # noqa: BLE001
        data["notes"].append(f"接口表查询失败：{exc}")
    try:
        if vendor in ("huawei", "h3c"):
            o = VENDOR_METRIC_OIDS[vendor]
            data["vendor"] = {
                "cpu": await client.walk(o["cpu"]),
                "mem": await client.walk(o["mem"]),
                "temp": await client.walk(o["temp"]),
            }
        elif vendor == "cisco":
            o = VENDOR_METRIC_OIDS[vendor]
            data["vendor"] = {
                "cpu": await client.walk(o["cpu"]),
                "mem_used": await client.walk(o["mem_used"]),
                "mem_free": await client.walk(o["mem_free"]),
            }
    except Exception as exc:  # noqa: BLE001
        data["notes"].append(f"厂商指标查询失败：{exc}")

    async def sample() -> dict[str, dict[str, str]]:
        return {
            "in": await client.walk(P_IF_HC_IN),
            "out": await client.walk(P_IF_HC_OUT),
            "in_err": await client.walk(P_IF_IN_ERR),
            "out_err": await client.walk(P_IF_OUT_ERR),
            "in_disc": await client.walk(P_IF_IN_DISC),
            "out_disc": await client.walk(P_IF_OUT_DISC),
        }

    try:
        s1 = await sample()
        t1 = time.monotonic()
        if sample_seconds > 0:
            await asyncio.sleep(sample_seconds)
        s2 = await sample()
        t2 = time.monotonic()
        data["counters"] = {"s1": s1, "s2": s2, "dt": max(t2 - t1, 0.001)}
    except Exception as exc:  # noqa: BLE001
        data["notes"].append(f"流量 / 错误计数采样失败：{exc}")
    return data


def check_netdev_snmp(target: dict[str, Any], cfg: dict[str, Any], cred: dict[str, Any]) -> list[dict[str, Any]]:
    host = str(target.get("host") or "")
    port = int(target.get("port") or 161)
    started = time.perf_counter()
    client = _make_snmp_client(host, port, cred, float(cfg.get("timeout") or 3), int(cfg.get("retries") or 0))
    data = asyncio.run(_snmp_collect(client, float(cfg.get("sample_seconds") or 0)))
    if data.get("error") or not data.get("sys"):
        return [_res("snmp_reach", "SNMP 可达性", "FAIL", f"SNMP 查询失败：{data.get('error') or '无响应'}",
                     {"host": host, "port": port}, int((time.perf_counter() - started) * 1000))]

    out: list[dict[str, Any]] = []
    sysinfo = data["sys"]
    sys_descr = str(sysinfo.get(OID_SYS_DESCR) or "")
    sys_name = str(sysinfo.get(OID_SYS_NAME) or "")
    ticks = _num(sysinfo.get(OID_SYS_UPTIME))
    uptime_sec = ticks / 100 if ticks is not None else None
    vendor = data.get("vendor_name") or ""
    out.append(_res(
        "snmp_reach", "SNMP 可达性", "OK",
        f"{sys_name or host} · {vendor or '未知厂商'} · 运行 {_fmt_uptime(uptime_sec)}",
        {"sys_name": sys_name, "sys_descr": sys_descr[:200], "uptime_seconds": uptime_sec, "vendor": vendor,
         "latency_ms": int((time.perf_counter() - started) * 1000)},
    ))

    # ---- interfaces ----
    ifdata = data.get("if") or {}
    descr = _by_index(ifdata.get("descr", {}), P_IF_DESCR)
    admin = _by_index(ifdata.get("admin", {}), P_IF_ADMIN)
    oper = _by_index(ifdata.get("oper", {}), P_IF_OPER)
    speed = _by_index(ifdata.get("speed", {}), P_IF_HIGHSPEED)
    monitored_raw = str(cfg.get("interfaces_monitored") or "").strip()
    monitored = {s.strip() for s in re.split(r"[,，\s]+", monitored_raw) if s.strip()} if monitored_raw else None
    interfaces: list[dict[str, Any]] = []
    idxs = sorted(set(descr) | set(oper) | set(admin), key=lambda x: (len(x), x))
    for idx in idxs:
        name = descr.get(idx) or f"if{idx}"
        if monitored is not None and name not in monitored:
            continue
        a = str(admin.get(idx, "1"))
        o = str(oper.get(idx, "1"))
        if a == "2":  # admin down -> skip
            continue
        interfaces.append({
            "idx": idx, "name": name, "oper_up": o == "1", "oper": o, "admin": a,
            "speed_mbps": _num(speed.get(idx)) or 0,
        })
    if interfaces:
        up_list = [i for i in interfaces if i["oper_up"]]
        down_list = [i["name"] for i in interfaces if not i["oper_up"]]
        st = "WARN" if down_list else "OK"
        shown = ", ".join(down_list[:10]) + ("…" if len(down_list) > 10 else "")
        msg = f"接口 up {len(up_list)} 个" + (f"，oper down {len(down_list)} 个：{shown}" if down_list else "")
        out.append(_res("interfaces", "接口状态", st, msg, {"up": len(up_list), "down": down_list[:50], "monitored": bool(monitored)}))
    elif data.get("notes"):
        out.append(_res("interfaces", "接口状态", "WARN", "；".join(n for n in data["notes"] if "接口" in n) or "未获取到接口表"))

    # ---- vendor metrics ----
    vdata = data.get("vendor") or {}
    cpu = _max_numeric(vdata.get("cpu", {})) if vendor in ("huawei", "h3c", "cisco") else None
    if vendor in ("huawei", "h3c"):
        mem = _max_numeric(vdata.get("mem", {}))
        temp = _max_numeric(vdata.get("temp", {}))
    elif vendor == "cisco":
        mem = cisco_mem_percent(vdata.get("mem_used", {}), vdata.get("mem_free", {}))
        temp = None
    else:
        mem = None
        temp = None
    if cpu is not None:
        out.append(_res("cpu", "CPU 使用率", judge_high(cpu, float(cfg.get("cpu_warn") or 80), float(cfg.get("cpu_fail") or 90)),
                        f"{cpu}%", {"cpu_pct": cpu, "vendor": vendor}))
    if mem is not None:
        out.append(_res("mem", "内存使用率", judge_high(mem, float(cfg.get("mem_warn") or 80), float(cfg.get("mem_fail") or 90)),
                        f"{mem}%", {"mem_pct": mem, "vendor": vendor}))
    if temp is not None:
        out.append(_res("temp", "温度", judge_high(temp, float(cfg.get("temp_warn") or 65), float(cfg.get("temp_fail") or 75)),
                        f"{temp} ℃", {"temp_c": temp, "vendor": vendor}))
    if cpu is None and mem is None and temp is None:
        out.append(_res("vendor_metrics", "厂商扩展指标", "OK",
                        f"未采集到 CPU / 内存 / 温度（厂商：{vendor or '未知'}，设备可能不支持对应 MIB 或未放开访问权限）",
                        {"vendor": vendor}))

    # ---- counters (utilization & errors) ----
    c = data.get("counters")
    if c:
        util_info, err_info = compute_rate_checks(
            interfaces, c["s1"], c["s2"], c["dt"], float(cfg.get("err_delta_warn") or 100)
        )
        if util_info["max"] is not None:
            mx = util_info["max"]
            st = judge_high(mx, float(cfg.get("util_warn") or 80), float(cfg.get("util_fail") or 95))
            top_name = util_info["top"][0]["name"] if util_info["top"] else ""
            out.append(_res("utilization", "接口带宽利用率", st, f"最高 {top_name} {mx}%（采样 {round(c['dt'], 1)} 秒）",
                            {"top": util_info["top"], "max_pct": mx, "sample_seconds": round(c["dt"], 2)}))
        else:
            out.append(_res("utilization", "接口带宽利用率", "OK", "没有可用于计算利用率的接口（需 oper up 且 ifHighSpeed > 0）"))
        total_err = err_info["total_delta"]
        st = "WARN" if total_err > err_info["warn_threshold"] else "OK"
        out.append(_res("errors", "接口错包 / 丢包增量", st,
                        f"采样期间增量 {int(total_err)}（阈值 {int(err_info['warn_threshold'])}）",
                        {"delta": int(total_err), "threshold": int(err_info["warn_threshold"])}))
    elif any("采样" in n or "计数" in n for n in data.get("notes", [])):
        out.append(_res("counters", "流量 / 错误计数", "WARN", "；".join(n for n in data["notes"] if "采样" in n or "计数" in n)))

    if data.get("notes"):
        out.append(_res("snmp_notes", "采集备注", "OK", "；".join(data["notes"])[:500], {"notes": data["notes"]}))
    return out


# ---------------------------------------------------------------- dispatch & run orchestration

def run_target_checks(target: dict[str, Any], credential: dict[str, Any] | None) -> list[dict[str, Any]]:
    ttype = str(target.get("type") or "")
    cfg = merged_config(ttype, target.get("config"))
    try:
        if ttype == "url":
            return check_url(target, cfg)
        if ttype == "port":
            return check_port(target, cfg)
        if ttype == "server_ssh":
            if not credential:
                return [_res("credential", "凭据", "ERROR", "未配置 SSH 凭据")]
            return check_server_ssh(target, cfg, credential)
        if ttype == "netdev_ssh":
            if not credential:
                return [_res("credential", "凭据", "ERROR", "未配置 SSH 凭据")]
            return check_netdev_ssh(target, cfg, credential)
        if ttype == "netdev_snmp":
            if not credential:
                return [_res("credential", "凭据", "ERROR", "未配置 SNMP 凭据")]
            return check_netdev_snmp(target, cfg, credential)
        return [_res("type", "目标类型", "ERROR", f"不支持的目标类型：{ttype}")]
    except Exception as exc:  # noqa: BLE001
        log.exception("Inspection target %s failed", target.get("id"))
        return [_res("internal", "执行异常", "ERROR", f"巡检执行异常：{exc}")]


def credential_payload(cred: Any | None) -> dict[str, Any] | None:
    if cred is None:
        return None
    return {
        "id": cred.id, "name": cred.name, "type": cred.type, "username": cred.username or "",
        "secret": decrypt_text(cred.secret_enc), "passphrase": decrypt_text(cred.passphrase_enc),
        "extra": cred.extra or {},
    }


def target_payload(target: Any, cred: Any | None = None) -> dict[str, Any]:
    return {
        "id": target.id, "name": target.name, "type": target.type, "host": target.host, "port": target.port,
        "link_id": target.link_id, "tags": target.tags or [], "config": target.config or {},
        "credential": credential_payload(cred) if cred is not None else None,
    }


def validate_scope(scope: Any) -> dict[str, Any]:
    if not isinstance(scope, dict):
        raise ValueError("巡检范围格式不正确")
    stype = scope.get("type")
    if stype == "all":
        return {"type": "all"}
    if stype == "tag":
        tag = str(scope.get("tag") or "").strip()
        if not tag:
            raise ValueError("按标签巡检需要提供 tag")
        return {"type": "tag", "tag": tag}
    if stype == "targets":
        ids = scope.get("ids")
        if not isinstance(ids, list) or not ids:
            raise ValueError("按目标巡检需要提供目标 id 列表")
        try:
            clean = sorted({int(x) for x in ids})
        except (TypeError, ValueError):
            raise ValueError("目标 id 列表格式不正确")
        return {"type": "targets", "ids": clean}
    if stype == "links":
        return {"type": "links"}
    raise ValueError("不支持的巡检范围类型（可选：all / tag / targets / links）")


def select_portal_links(db: Session) -> list[Any]:
    """导航台里所有可访问的平台链接（优先用内网地址）。"""
    links = db.scalars(select(Link).where(Link.kind == "portal").order_by(Link.sort_order, Link.id)).all()
    return [l for l in links if (l.url_internal or l.url)]


def count_scope(db: Session, scope: dict[str, Any]) -> int:
    clean = validate_scope(scope)
    if clean["type"] == "links":
        return len(select_portal_links(db))
    return len(resolve_targets(db, clean))


def resolve_targets(db: Session, scope: dict[str, Any]) -> list[Any]:
    scope = validate_scope(scope)
    stmt = select(InspectionTarget).where(InspectionTarget.enabled.is_(True)).order_by(InspectionTarget.id)
    targets = list(db.scalars(stmt).all())
    if scope["type"] == "tag":
        targets = [t for t in targets if scope["tag"] in (t.tags or [])]
    elif scope["type"] == "targets":
        idset = set(scope["ids"])
        targets = [t for t in targets if t.id in idset]
    return targets


def summarize_results(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"ok": 0, "warn": 0, "fail": 0, "error": 0}
    for it in items:
        key = str(it.get("status", "OK")).lower()
        if key in counts:
            counts[key] += 1
    return counts


def target_status(results: list[dict[str, Any]]) -> str:
    if not results:
        return "ERROR"
    return worst_status([str(r.get("status", "OK")) for r in results])


def start_run(
    db: Session, scope: Any, trigger_type: str = "manual", operator_id: int | None = None,
    operator_name: str = "", trigger_ref: str = "",
) -> Any:
    clean_scope = validate_scope(scope)
    total = count_scope(db, clean_scope)
    if total == 0:
        if clean_scope["type"] == "links":
            raise ValueError("导航台里还没有可巡检的平台链接（请先在首页添加链接）")
        raise ValueError("没有可巡检的目标（请检查目标是否启用，或范围筛选是否正确）")
    run = InspectionRun(
        trigger_type=trigger_type, trigger_ref=trigger_ref or "", scope=clean_scope, status="running",
        started_at=utcnow(),
        summary={
            "total_targets": total, "completed_targets": 0,
            "targets": {"ok": 0, "warn": 0, "fail": 0, "error": 0},
            "checks": {"ok": 0, "warn": 0, "fail": 0, "error": 0},
        },
        operator_id=operator_id, operator_name=operator_name or "",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    t = threading.Thread(target=execute_run, args=(run.id,), daemon=True, name=f"opsdock-inspect-{run.id}")
    t.start()
    return run


def execute_run(run_id: int) -> None:
    SessionLocal = get_session_factory()
    db: Session | None = SessionLocal()
    try:
        run = db.get(InspectionRun, run_id)
        if run is None or run.status != "running":
            return
        scope = run.scope or {"type": "all"}
        payloads: list[dict[str, Any]] = []
        if scope.get("type") == "links":
            for l in select_portal_links(db):
                payloads.append({
                    "id": l.id, "name": l.name, "type": "url", "host": (l.url_internal or l.url),
                    "port": None, "link_id": l.id, "tags": l.tags or [], "config": {}, "credential": None,
                })
        else:
            for t in resolve_targets(db, scope):
                cred = db.get(Credential, t.credential_id) if t.credential_id else None
                payloads.append(target_payload(t, cred))
        db.close()
        db = None

        summary: dict[str, Any] = {
            "total_targets": len(payloads), "completed_targets": 0,
            "targets": {"ok": 0, "warn": 0, "fail": 0, "error": 0},
            "checks": {"ok": 0, "warn": 0, "fail": 0, "error": 0},
        }
        if not payloads:
            _finish_run(run_id, summary)
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            future_map = {pool.submit(run_target_checks, p, p.get("credential")): p for p in payloads}
            for fut in concurrent.futures.as_completed(future_map):
                p = future_map[fut]
                try:
                    results = fut.result()
                except Exception as exc:  # noqa: BLE001
                    results = [_res("internal", "执行异常", "ERROR", f"巡检执行异常：{exc}")]
                sdb = SessionLocal()
                try:
                    for r in results:
                        sdb.add(InspectionResult(
                            run_id=run_id, target_id=p["id"], target_name=p["name"], target_type=p["type"],
                            check_key=r["check_key"], check_label=r["check_label"], status=r["status"],
                            value=r.get("value"), message=(r.get("message") or "")[:1000],
                            duration_ms=int(r.get("duration_ms") or 0),
                        ))
                    tstatus = target_status(results)
                    tkey = {"OK": "ok", "WARN": "warn", "FAIL": "fail", "ERROR": "error"}[tstatus]
                    summary["targets"][tkey] += 1
                    for r in results:
                        ckey = str(r.get("status", "OK")).lower()
                        if ckey in summary["checks"]:
                            summary["checks"][ckey] += 1
                    summary["completed_targets"] += 1
                    if p.get("link_id"):
                        link = sdb.get(Link, p["link_id"])
                        if link is not None:
                            link.status = {"OK": "ok", "WARN": "warn", "FAIL": "fail", "ERROR": "fail"}[tstatus]
                            link.status_checked_at = utcnow()
                    srun = sdb.get(InspectionRun, run_id)
                    if srun is not None:
                        srun.summary = dict(summary)
                    sdb.commit()
                except Exception:  # noqa: BLE001
                    log.exception("Failed to persist results for run %s", run_id)
                    sdb.rollback()
                finally:
                    sdb.close()
        _finish_run(run_id, summary)
    except Exception:  # noqa: BLE001
        log.exception("Inspection run %s aborted", run_id)
        try:
            sdb = SessionLocal()
            r = sdb.get(InspectionRun, run_id)
            if r is not None:
                r.status = "aborted"
                r.finished_at = utcnow()
                sdb.commit()
            sdb.close()
        except Exception:  # noqa: BLE001
            pass
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:  # noqa: BLE001
                pass


def _finish_run(run_id: int, summary: dict[str, Any]) -> None:
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        run = db.get(InspectionRun, run_id)
        if run is not None:
            run.status = "completed"
            run.finished_at = utcnow()
            run.summary = dict(summary)
            db.commit()
    finally:
        db.close()
