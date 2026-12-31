from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import ConfigBackupDevice, Credential, InspectionResult, InspectionRun, InspectionSchedule, InspectionTarget, Link, User
from ..schemas import (
    CheckResultOut,
    CredentialIn,
    CredentialOut,
    CredentialTestOut,
    CredentialUpdate,
    OverviewOut,
    ResultOut,
    RunCreateIn,
    RunDetailOut,
    RunOut,
    ScheduleIn,
    ScheduleOut,
    ScheduleUpdate,
    TargetIn,
    TargetOut,
    TargetTestOut,
    TargetUpdate,
)
from ..services import inspection, inspection_report, scheduler
from ..services.crypto import decrypt_text, encrypt_text

log = logging.getLogger("opsdock.inspection.api")

router = APIRouter(tags=["inspection"], dependencies=[Depends(get_current_user)])

SSH_CRED_TYPES = ("ssh_password", "ssh_key")
SNMP_CRED_TYPES = ("snmp_v2c", "snmp_v3")


# ---------------------------------------------------------------- credentials

def _cred_out(c: Credential) -> CredentialOut:
    return CredentialOut(
        id=c.id, name=c.name, type=c.type, username=c.username or "",
        secret_set=bool(c.secret_enc), passphrase_set=bool(c.passphrase_enc),
        extra=c.extra or {}, created_at=c.created_at, updated_at=c.updated_at,
    )


def _check_cred_shape(ctype: str, username: str, secret: str, passphrase: str, extra: dict[str, Any], require_secret: bool) -> None:
    username = (username or "").strip()
    secret = secret or ""
    passphrase = passphrase or ""
    if ctype == "ssh_password":
        if not username:
            api_error(400, "INVALID_CREDENTIAL", "SSH 密码凭据需要填写用户名")
        if require_secret and not secret.strip():
            api_error(400, "INVALID_CREDENTIAL", "SSH 密码凭据需要填写密码")
    elif ctype == "ssh_key":
        if not username:
            api_error(400, "INVALID_CREDENTIAL", "SSH 私钥凭据需要填写用户名")
        if require_secret and not secret.strip():
            api_error(400, "INVALID_CREDENTIAL", "SSH 私钥凭据需要粘贴私钥内容")
    elif ctype == "snmp_v2c":
        if require_secret and not secret.strip():
            api_error(400, "INVALID_CREDENTIAL", "SNMP v2c 凭据需要填写 Community")
    elif ctype == "snmp_v3":
        if not username:
            api_error(400, "INVALID_CREDENTIAL", "SNMPv3 凭据需要填写用户名")
        ap = str((extra or {}).get("auth_protocol") or "SHA").upper()
        pp = str((extra or {}).get("priv_protocol") or "AES").upper()
        if ap not in ("SHA", "MD5", "NONE"):
            api_error(400, "INVALID_CREDENTIAL", "认证协议需为 SHA / MD5 / NONE")
        if pp not in ("AES", "DES", "NONE"):
            api_error(400, "INVALID_CREDENTIAL", "加密协议需为 AES / DES / NONE")
        if require_secret and ap != "NONE" and not secret.strip():
            api_error(400, "INVALID_CREDENTIAL", "SNMPv3 使用认证时需填写认证密码")
        if require_secret and pp != "NONE" and not passphrase.strip():
            api_error(400, "INVALID_CREDENTIAL", "SNMPv3 使用加密时需填写加密密码")


@router.get("/credentials", response_model=list[CredentialOut])
def list_credentials(db: Session = Depends(get_db)) -> list[CredentialOut]:
    rows = db.scalars(select(Credential).order_by(Credential.id)).all()
    return [_cred_out(c) for c in rows]


@router.post("/credentials", response_model=CredentialOut, status_code=201)
def create_credential(payload: CredentialIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> CredentialOut:
    _check_cred_shape(payload.type, payload.username, payload.secret, payload.passphrase, payload.extra, require_secret=True)
    cred = Credential(
        name=payload.name.strip(), type=payload.type, username=payload.username.strip(),
        secret_enc=encrypt_text(payload.secret), passphrase_enc=encrypt_text(payload.passphrase),
        extra=payload.extra or {},
    )
    db.add(cred)
    db.flush()
    log_audit(db, user=user, action="credential.create", resource_type="credential", resource_id=cred.id,
              summary=f"新建凭据「{cred.name}」（{cred.type}）")
    db.commit()
    db.refresh(cred)
    return _cred_out(cred)


@router.patch("/credentials/{credential_id}", response_model=CredentialOut)
def update_credential(
    credential_id: int, payload: CredentialUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> CredentialOut:
    cred = db.get(Credential, credential_id)
    if cred is None:
        api_error(404, "CREDENTIAL_NOT_FOUND", "凭据不存在")
    fields = payload.model_dump(exclude_unset=True)
    new_name = fields.get("name")
    if new_name is not None:
        new_name = str(new_name).strip()
        if not new_name:
            api_error(400, "INVALID_CREDENTIAL", "凭据名称不能为空")
    new_username = fields["username"].strip() if isinstance(fields.get("username"), str) else cred.username
    new_extra = fields["extra"] if isinstance(fields.get("extra"), dict) else (cred.extra or {})
    has_secret = bool(cred.secret_enc) or bool((fields.get("secret") or "").strip())
    has_pass = bool(cred.passphrase_enc) or bool((fields.get("passphrase") or "").strip())
    _check_cred_shape(
        cred.type, new_username, fields.get("secret") or ("x" if has_secret else ""),
        fields.get("passphrase") or ("x" if has_pass else ""), new_extra, require_secret=not has_secret,
    )
    if new_name is not None:
        cred.name = new_name
    if isinstance(fields.get("username"), str):
        cred.username = fields["username"].strip()
    if isinstance(fields.get("extra"), dict):
        cred.extra = fields["extra"]
    if isinstance(fields.get("secret"), str) and fields["secret"].strip():
        cred.secret_enc = encrypt_text(fields["secret"])
    if isinstance(fields.get("passphrase"), str) and fields["passphrase"].strip():
        cred.passphrase_enc = encrypt_text(fields["passphrase"])
    log_audit(db, user=user, action="credential.update", resource_type="credential", resource_id=cred.id,
              summary=f"修改凭据「{cred.name}」")
    db.commit()
    db.refresh(cred)
    return _cred_out(cred)


@router.delete("/credentials/{credential_id}")
def delete_credential(credential_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    cred = db.get(Credential, credential_id)
    if cred is None:
        api_error(404, "CREDENTIAL_NOT_FOUND", "凭据不存在")
    used = db.scalar(select(func.count()).select_from(InspectionTarget).where(InspectionTarget.credential_id == cred.id)) or 0
    backup_used = db.scalar(select(func.count()).select_from(ConfigBackupDevice).where(ConfigBackupDevice.credential_id == cred.id)) or 0
    if used > 0 or backup_used > 0:
        parts = []
        if used > 0:
            parts.append(f"{used} 个巡检目标")
        if backup_used > 0:
            parts.append(f"{backup_used} 台配置备份设备")
        api_error(400, "CREDENTIAL_IN_USE", f"该凭据正在被 {' 和 '.join(parts)} 使用，请先解除绑定或删除相关目标")
    name = cred.name
    db.delete(cred)
    log_audit(db, user=user, action="credential.delete", resource_type="credential", resource_id=credential_id,
              summary=f"删除凭据「{name}」")
    db.commit()
    return {"ok": True}


@router.post("/credentials/{credential_id}/test", response_model=CredentialTestOut)
def test_credential(credential_id: int, db: Session = Depends(get_db)) -> CredentialTestOut:
    cred = db.get(Credential, credential_id)
    if cred is None:
        api_error(404, "CREDENTIAL_NOT_FOUND", "凭据不存在")
    ok = True
    message = "凭据格式检查通过"
    try:
        if cred.type == "ssh_key":
            key = decrypt_text(cred.secret_enc)
            if not key.strip():
                ok, message = False, "未设置私钥内容"
            else:
                inspection._load_private_key(key, decrypt_text(cred.passphrase_enc))
        elif cred.type == "ssh_password":
            if not (cred.username or "").strip() or not cred.secret_enc:
                ok, message = False, "缺少用户名或密码"
        elif cred.type == "snmp_v2c":
            if not cred.secret_enc:
                ok, message = False, "缺少 Community"
        elif cred.type == "snmp_v3":
            if not (cred.username or "").strip():
                ok, message = False, "缺少用户名"
    except Exception as exc:  # noqa: BLE001
        ok, message = False, f"格式检查失败：{exc}"
    return CredentialTestOut(ok=ok, message=f"{message}（仅检查凭据格式，连通性请在巡检目标上点击“测试”）")


# ---------------------------------------------------------------- targets

def _validate_target_fields(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    name = str(data.get("name") or "").strip()
    if not name:
        api_error(400, "INVALID_TARGET", "目标名称不能为空")
    ttype = str(data.get("type") or "")
    if ttype not in ("url", "port", "server_ssh", "netdev_snmp", "netdev_ssh"):
        api_error(400, "INVALID_TARGET", "目标类型无效")
    host = str(data.get("host") or "").strip()
    port = data.get("port")
    cred_id = data.get("credential_id")
    config = data.get("config")
    if config is None:
        config = {}
    if not isinstance(config, dict):
        api_error(400, "INVALID_TARGET", "config 必须是 JSON 对象")
    link_id = data.get("link_id")
    if link_id is not None:
        link = db.get(Link, int(link_id))
        if link is None or link.kind != "portal":
            api_error(400, "INVALID_TARGET", "关联的平台链接不存在")
    if ttype == "url":
        if not re.match(r"^https?://", host, re.I):
            api_error(400, "INVALID_TARGET", "URL 目标需以 http:// 或 https:// 开头")
        port = None
        cred_id = None
    elif ttype == "port":
        if not host:
            api_error(400, "INVALID_TARGET", "请填写主机地址")
        if not port:
            api_error(400, "INVALID_TARGET", "端口目标需要填写端口")
        cred_id = None
    elif ttype in ("server_ssh", "netdev_ssh"):
        if not host:
            api_error(400, "INVALID_TARGET", "请填写主机地址")
        port = int(port) if port else 22
        if not cred_id:
            api_error(400, "INVALID_TARGET", "SSH 类目标需要选择 SSH 凭据")
        cred = db.get(Credential, int(cred_id))
        if cred is None or cred.type not in SSH_CRED_TYPES:
            api_error(400, "INVALID_TARGET", "请选择类型为 SSH 的凭据")
    elif ttype == "netdev_snmp":
        if not host:
            api_error(400, "INVALID_TARGET", "请填写设备地址")
        port = int(port) if port else 161
        if not cred_id:
            api_error(400, "INVALID_TARGET", "SNMP 目标需要选择 SNMP 凭据")
        cred = db.get(Credential, int(cred_id))
        if cred is None or cred.type not in SNMP_CRED_TYPES:
            api_error(400, "INVALID_TARGET", "请选择类型为 SNMP 的凭据")
    return {"name": name, "type": ttype, "host": host, "port": port, "credential_id": cred_id, "config": config, "link_id": link_id}


@router.get("/inspection/targets", response_model=list[TargetOut])
def list_targets(
    type: str | None = None, tag: str | None = None, enabled: bool | None = None, db: Session = Depends(get_db)
) -> list[InspectionTarget]:
    stmt = select(InspectionTarget).order_by(InspectionTarget.id)
    if type:
        stmt = stmt.where(InspectionTarget.type == type)
    if enabled is not None:
        stmt = stmt.where(InspectionTarget.enabled.is_(enabled))
    items = list(db.scalars(stmt).all())
    if tag:
        items = [t for t in items if tag in (t.tags or [])]
    return items


@router.post("/inspection/targets", response_model=TargetOut, status_code=201)
def create_target(payload: TargetIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> InspectionTarget:
    fields = _validate_target_fields(db, payload.model_dump())
    target = InspectionTarget(
        **fields, tags=payload.tags, enabled=payload.enabled,
    )
    db.add(target)
    db.flush()
    log_audit(db, user=user, action="inspection_target.create", resource_type="inspection_target", resource_id=target.id,
              summary=f"新增巡检目标「{target.name}」（{target.type}）")
    db.commit()
    db.refresh(target)
    return target


@router.get("/inspection/targets/{target_id}", response_model=TargetOut)
def get_target(target_id: int, db: Session = Depends(get_db)) -> InspectionTarget:
    target = db.get(InspectionTarget, target_id)
    if target is None:
        api_error(404, "TARGET_NOT_FOUND", "巡检目标不存在")
    return target  # type: ignore[return-value]


@router.patch("/inspection/targets/{target_id}", response_model=TargetOut)
def update_target(
    target_id: int, payload: TargetUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> InspectionTarget:
    target = db.get(InspectionTarget, target_id)
    if target is None:
        api_error(404, "TARGET_NOT_FOUND", "巡检目标不存在")
    fields = payload.model_dump(exclude_unset=True)
    merged: dict[str, Any] = {
        "name": target.name, "type": target.type, "host": target.host, "port": target.port,
        "link_id": target.link_id, "credential_id": target.credential_id, "config": target.config or {},
        "tags": target.tags or [], "enabled": target.enabled,
    }
    for key, value in fields.items():
        if value is None and key not in ("link_id", "credential_id", "port"):
            continue
        merged[key] = value
    validated = _validate_target_fields(db, merged)
    for key, value in validated.items():
        setattr(target, key, value)
    target.tags = merged.get("tags") or []
    target.enabled = bool(merged.get("enabled", True))
    log_audit(db, user=user, action="inspection_target.update", resource_type="inspection_target", resource_id=target.id,
              summary=f"修改巡检目标「{target.name}」")
    db.commit()
    db.refresh(target)
    return target


@router.delete("/inspection/targets/{target_id}")
def delete_target(target_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    target = db.get(InspectionTarget, target_id)
    if target is None:
        api_error(404, "TARGET_NOT_FOUND", "巡检目标不存在")
    name = target.name
    db.delete(target)
    log_audit(db, user=user, action="inspection_target.delete", resource_type="inspection_target", resource_id=target_id,
              summary=f"删除巡检目标「{name}」")
    db.commit()
    return {"ok": True}


@router.post("/inspection/targets/{target_id}/test", response_model=TargetTestOut)
def test_target(target_id: int, db: Session = Depends(get_db)) -> TargetTestOut:
    target = db.get(InspectionTarget, target_id)
    if target is None:
        api_error(404, "TARGET_NOT_FOUND", "巡检目标不存在")
    cred = db.get(Credential, target.credential_id) if target.credential_id else None
    payload = inspection.target_payload(target, cred)
    results = inspection.run_target_checks(payload, payload.get("credential"))
    return TargetTestOut(results=[CheckResultOut(**r) for r in results])


# ---------------------------------------------------------------- runs

def _result_dict(r: InspectionResult) -> dict[str, Any]:
    return {
        "target_id": r.target_id, "target_name": r.target_name, "target_type": r.target_type,
        "check_key": r.check_key, "check_label": r.check_label, "status": r.status,
        "value": r.value, "message": r.message, "duration_ms": r.duration_ms,
    }


@router.post("/inspection/runs", response_model=RunDetailOut, status_code=201)
def create_run(payload: RunCreateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RunDetailOut:
    try:
        run = inspection.start_run(
            db, payload.scope, trigger_type=payload.trigger_type, operator_id=user.id,
            operator_name=user.username or user.display_name,
        )
        log_audit(db, user=user, action="inspection.run", resource_type="inspection_run", resource_id=run.id,
                  summary=f"触发巡检（{run.summary.get('total_targets', 0)} 个目标）")
        db.commit()
    except ValueError as exc:
        api_error(400, "INVALID_SCOPE", str(exc))
    run = db.get(InspectionRun, run.id)
    return get_run(run.id, db)  # type: ignore[arg-type]


@router.get("/inspection/runs", response_model=list[RunOut])
def list_runs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[InspectionRun]:
    return list(db.scalars(select(InspectionRun).order_by(InspectionRun.id.desc()).limit(limit)).all())


@router.get("/inspection/runs/{run_id}", response_model=RunDetailOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> RunDetailOut:
    run = db.get(InspectionRun, run_id)
    if run is None:
        api_error(404, "RUN_NOT_FOUND", "巡检记录不存在")
    results = db.scalars(
        select(InspectionResult).where(InspectionResult.run_id == run_id).order_by(InspectionResult.id)
    ).all()
    out = RunDetailOut.model_validate(run)
    is_links_scope = (run.scope or {}).get("type") == "links"
    target_cache: dict[int, Any] = {}
    link_cache: dict[int, Any] = {}
    enriched: list[ResultOut] = []
    for r in results:
        item = ResultOut.model_validate(r)
        tid = r.target_id
        if tid is not None:
            if is_links_scope:
                if tid not in link_cache:
                    link_cache[tid] = db.get(Link, tid)
                link = link_cache[tid]
                if link is not None:
                    item.target_host = link.url_internal or link.url
                    item.link_id = link.id
            else:
                if tid not in target_cache:
                    target_cache[tid] = db.get(InspectionTarget, tid)
                tgt = target_cache[tid]
                if tgt is not None:
                    item.target_host = tgt.host
                    item.target_port = tgt.port
                    if tgt.link_id:
                        item.link_id = tgt.link_id
        enriched.append(item)
    out.results = enriched
    return out


@router.get("/inspection/runs/{run_id}/report")
def export_run_report(
    run_id: int,
    format: str = Query(default="html", pattern="^(html|xlsx)$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    run = db.get(InspectionRun, run_id)
    if run is None:
        api_error(404, "RUN_NOT_FOUND", "巡检记录不存在")
    if run.status == "running":
        api_error(400, "RUN_RUNNING", "巡检尚未完成，请稍后再导出报告")
    results = [
        _result_dict(r)
        for r in db.scalars(select(InspectionResult).where(InspectionResult.run_id == run_id).order_by(InspectionResult.id)).all()
    ]
    run_dict = {
        "id": run.id, "trigger_type": run.trigger_type, "started_at": run.started_at, "finished_at": run.finished_at,
        "summary": run.summary or {}, "operator_name": run.operator_name,
    }
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if format == "xlsx":
        data = inspection_report.build_xlsx_report(run_dict, results)
        log_audit(db, user=user, action="inspection.report_export", resource_type="inspection_run", resource_id=run_id,
                  summary=f"导出巡检报告 Excel（运行 #{run_id}）")
        db.commit()
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="opsdock-inspection-{run_id}-{stamp}.xlsx"'},
        )
    html = inspection_report.build_html_report(run_dict, results)
    log_audit(db, user=user, action="inspection.report_export", resource_type="inspection_run", resource_id=run_id,
              summary=f"导出巡检报告 HTML（运行 #{run_id}）")
    db.commit()
    return HTMLResponse(
        content=html,
        headers={"Content-Disposition": f'inline; filename="opsdock-inspection-{run_id}-{stamp}.html"'},
    )


# ---------------------------------------------------------------- schedules

def _clean_scope(scope: Any) -> dict[str, Any]:
    try:
        return inspection.validate_scope(scope)
    except ValueError as exc:
        api_error(400, "INVALID_SCOPE", str(exc))
        raise


@router.get("/inspection/schedules", response_model=list[ScheduleOut])
def list_schedules(db: Session = Depends(get_db)) -> list[InspectionSchedule]:
    return list(db.scalars(select(InspectionSchedule).order_by(InspectionSchedule.id)).all())


@router.post("/inspection/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(
    payload: ScheduleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> InspectionSchedule:
    scope = _clean_scope(payload.scope)
    try:
        next_run = scheduler.compute_next_run(payload.cron) if payload.enabled else None
    except ValueError as exc:
        api_error(400, "INVALID_CRON", str(exc))
    sched = InspectionSchedule(
        name=payload.name.strip(), cron=payload.cron.strip(), scope=scope, enabled=payload.enabled, next_run_at=next_run,
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    try:
        scheduler.sync_schedule_job(sched.id, sched.cron, sched.enabled)
    except Exception as exc:  # noqa: BLE001
        log.warning("Failed to register schedule job %s: %s", sched.id, exc)
    log_audit(db, user=user, action="inspection_schedule.create", resource_type="inspection_schedule", resource_id=sched.id,
              summary=f"新建定时巡检「{sched.name}」（{sched.cron}）")
    db.commit()
    db.refresh(sched)
    return sched


@router.patch("/inspection/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: int, payload: ScheduleUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> InspectionSchedule:
    sched = db.get(InspectionSchedule, schedule_id)
    if sched is None:
        api_error(404, "SCHEDULE_NOT_FOUND", "定时任务不存在")
    fields = payload.model_dump(exclude_unset=True)
    if "scope" in fields and fields["scope"] is not None:
        sched.scope = _clean_scope(fields["scope"])
    if "name" in fields and fields["name"] is not None:
        name = str(fields["name"]).strip()
        if not name:
            api_error(400, "INVALID_NAME", "任务名称不能为空")
        sched.name = name
    if "cron" in fields and fields["cron"] is not None:
        try:
            scheduler.validate_cron(fields["cron"])
        except ValueError as exc:
            api_error(400, "INVALID_CRON", str(exc))
        sched.cron = str(fields["cron"]).strip()
    if "enabled" in fields and fields["enabled"] is not None:
        sched.enabled = bool(fields["enabled"])
    try:
        sched.next_run_at = scheduler.compute_next_run(sched.cron) if sched.enabled else None
    except ValueError as exc:
        api_error(400, "INVALID_CRON", str(exc))
    db.commit()
    db.refresh(sched)
    try:
        scheduler.sync_schedule_job(sched.id, sched.cron, sched.enabled)
    except Exception as exc:  # noqa: BLE001
        log.warning("Failed to sync schedule job %s: %s", sched.id, exc)
    log_audit(db, user=user, action="inspection_schedule.update", resource_type="inspection_schedule", resource_id=sched.id,
              summary=f"修改定时巡检「{sched.name}」")
    db.commit()
    db.refresh(sched)
    return sched


@router.delete("/inspection/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    sched = db.get(InspectionSchedule, schedule_id)
    if sched is None:
        api_error(404, "SCHEDULE_NOT_FOUND", "定时任务不存在")
    name = sched.name
    scheduler.remove_schedule_job(schedule_id)
    db.delete(sched)
    log_audit(db, user=user, action="inspection_schedule.delete", resource_type="inspection_schedule", resource_id=schedule_id,
              summary=f"删除定时巡检「{name}」")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- overview

@router.get("/inspection/overview", response_model=OverviewOut)
def inspection_overview(db: Session = Depends(get_db)) -> OverviewOut:
    def count(model: Any, *wheres: Any) -> int:
        stmt = select(func.count()).select_from(model)
        for w in wheres:
            stmt = stmt.where(w)
        return db.scalar(stmt) or 0

    last = db.scalar(select(InspectionRun).order_by(InspectionRun.id.desc()).limit(1))
    return OverviewOut(
        targets_total=count(InspectionTarget),
        targets_enabled=count(InspectionTarget, InspectionTarget.enabled.is_(True)),
        credentials_total=count(Credential),
        schedules_total=count(InspectionSchedule),
        schedules_enabled=count(InspectionSchedule, InspectionSchedule.enabled.is_(True)),
        running_runs=count(InspectionRun, InspectionRun.status == "running"),
        last_run=RunOut.model_validate(last) if last is not None else None,
    )
