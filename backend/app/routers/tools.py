from __future__ import annotations

import socket
import ssl
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from fastapi import APIRouter, Depends

from ..deps import api_error, get_current_user
from ..schemas import DnsIn, DnsOut, HttpHeadIn, HttpHeadOut, SslCertIn, SslCertOut, TcpCheckIn, TcpCheckOut

router = APIRouter(prefix="/tools", tags=["tools"], dependencies=[Depends(get_current_user)])


@router.post("/dns", response_model=DnsOut)
def dns_lookup(payload: DnsIn) -> DnsOut:
    host = payload.host.strip()
    started = time.perf_counter()
    records: list[str] = []
    try:
        import dns.resolver

        resolver = dns.resolver.Resolver(configure=True)
        resolver.lifetime = 5.0
        answers = resolver.resolve(host, payload.record_type)
        for r in answers:
            if payload.record_type == "MX":
                records.append(f"{r.preference} {r.exchange}")
            elif payload.record_type == "TXT":
                try:
                    records.append(b"".join(r.strings).decode("utf-8", "ignore"))
                except Exception:
                    records.append(str(r).strip('"'))
            else:
                records.append(str(r))
    except Exception as exc:  # noqa: BLE001
        name = type(exc).__name__
        if name in ("NXDOMAIN", "NoAnswer", "NoNameservers"):
            records = []
            if name == "NoNameservers":
                api_error(400, "DNS_ERROR", f"解析失败：{exc}")
        else:
            api_error(400, "DNS_ERROR", f"解析失败：{exc}")
    elapsed = int((time.perf_counter() - started) * 1000)
    return DnsOut(records=records, elapsed_ms=elapsed)


@router.post("/tcp-check", response_model=TcpCheckOut)
def tcp_check(payload: TcpCheckIn) -> TcpCheckOut:
    started = time.perf_counter()
    try:
        with socket.create_connection((payload.host.strip(), payload.port), timeout=payload.timeout):
            pass
        return TcpCheckOut(ok=True, latency_ms=int((time.perf_counter() - started) * 1000))
    except OSError as exc:
        return TcpCheckOut(ok=False, error=str(exc) or exc.__class__.__name__)


def _flatten_name(tuples) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in tuples or ():
        try:
            key, value = item
        except (TypeError, ValueError):
            continue
        out.setdefault(str(key), str(value))
    return out


@router.post("/ssl-cert", response_model=SslCertOut)
def ssl_cert(payload: SslCertIn) -> SslCertOut:
    host = payload.host.strip()
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, payload.port), timeout=payload.timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
    except Exception as exc:  # noqa: BLE001
        api_error(400, "SSL_ERROR", f"获取证书失败：{exc}")
        raise  # unreachable, keeps type checkers happy
    if not cert:
        api_error(400, "SSL_ERROR", "未获取到证书信息")
    subject = _flatten_name(cert.get("subject"))
    issuer = _flatten_name(cert.get("issuer"))
    try:
        not_before = parsedate_to_datetime(cert.get("notBefore"))
        not_after = parsedate_to_datetime(cert.get("notAfter"))
    except Exception:  # noqa: BLE001
        api_error(400, "SSL_ERROR", "证书时间解析失败")
        raise
    now = datetime.now(timezone.utc)
    days_remaining = (not_after - now).days
    san = [str(v) for k, v in cert.get("subjectAltName", ()) if k.lower() in ("dns", "ip address")]
    return SslCertOut(
        subject=subject,
        issuer=issuer,
        not_before=not_before.isoformat(),
        not_after=not_after.isoformat(),
        days_remaining=days_remaining,
        san=san,
        serial=str(cert.get("serialNumber", "")),
    )


@router.post("/http-head", response_model=HttpHeadOut)
def http_head(payload: HttpHeadIn) -> HttpHeadOut:
    started = time.perf_counter()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; OpsDock/0.1)"}
    try:
        with httpx.Client(timeout=payload.timeout, follow_redirects=True, headers=headers) as client:
            with client.stream(payload.method, payload.url) as resp:
                result_headers = {k: v for k, v in resp.headers.items()}
                elapsed = int((time.perf_counter() - started) * 1000)
                return HttpHeadOut(
                    status_code=resp.status_code,
                    final_url=str(resp.url),
                    redirects=len(resp.history),
                    elapsed_ms=elapsed,
                    headers=result_headers,
                )
    except Exception as exc:  # noqa: BLE001
        api_error(400, "HTTP_ERROR", f"请求失败：{exc}")
        raise
