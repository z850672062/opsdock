from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from starlette.background import BackgroundTask

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import (
    ConfigBackupDevice,
    ConfigBackupGroup,
    ConfigBackupRun,
    ConfigBackupRunItem,
    ConfigBackupSnapshot,
    Credential,
    Topology,
    User,
    utcnow,
)
from ..schemas import (
    ConfigBackupDeviceIn,
    ConfigBackupDeviceOut,
    ConfigBackupDeviceUpdate,
    ConfigBackupGroupIn,
    ConfigBackupGroupOut,
    ConfigBackupGroupUpdate,
    ConfigBackupImportIn,
    ConfigBackupImportOut,
    ConfigBackupImportSkipped,
    ConfigBackupOverviewOut,
    ConfigBackupRunIn,
    ConfigBackupRunItemOut,
    ConfigBackupRunOut,
    ConfigBackupSnapshotOut,
    ConfigBackupSshKeyIn,
    ConfigBackupSshKeyOut,
    ConfigBackupUploadOut,
)
from ..services import config_backup as svc

log = logging.getLogger("opsdock.config_backup.api")

router = APIRouter(
    prefix="/config-backups",
    tags=["config-backup"],
    dependencies=[Depends(get_current_user)],
)

SSH_CRED_TYPES = ("ssh_key", "ssh_password")


# ---------------------------------------------------------------- serializers

def _devices_out(db: Session, devices: list[ConfigBackupDevice]) -> list[ConfigBackupDeviceOut]:
    if not devices:
        return []
    out = [ConfigBackupDeviceOut.model_validate(d) for d in devices]
    group_ids = {d.group_id for d in devices if d.group_id}
    cred_ids = {d.credential_id for d in devices if d.credential_id}
    dev_ids = [d.id for d in devices]
    group_map: dict[int, str] = {}
    if group_ids:
        group_map = {int(r[0]): r[1] for r in db.execute(select(ConfigBackupGroup.id, ConfigBackupGroup.name).where(ConfigBackupGroup.id.in_(group_ids))).all()}
    cred_map: dict[int, tuple[str, str]] = {}
    if cred_ids:
        cred_map = {int(r[0]): (r[1], r[2]) for r in db.execute(select(Credential.id, Credential.name, Credential.type).where(Credential.id.in_(cred_ids))).all()}
    stat_map: dict[int, tuple[int, datetime | None]] = {}
    if dev_ids:
        rows = db.execute(
            select(ConfigBackupSnapshot.device_id, func.count(ConfigBackupSnapshot.id), func.max(ConfigBackupSnapshot.created_at))
            .where(ConfigBackupSnapshot.device_id.in_(dev_ids))
            .group_by(ConfigBackupSnapshot.device_id)
        ).all()
        stat_map = {int(r[0]): (int(r[1]), r[2]) for r in rows}
    for o, d in zip(out, devices):
        o.group_name = group_map.get(d.group_id, "") if d.group_id else ""
        if d.credential_id and d.credential_id in cred_map:
            o.credential_name, o.credential_type = cred_map[d.credential_id]
        cnt, latest = stat_map.get(d.id, (0, None))
        o.snapshot_count = cnt
        o.latest_snapshot_at = latest
    return out


def _snapshot_out(s: ConfigBackupSnapshot, device_name: str = "") -> ConfigBackupSnapshotOut:
    o = ConfigBackupSnapshotOut.model_validate(s)
    o.device_name = device_name
    return o


def _run_out(run: ConfigBackupRun, items: list[ConfigBackupRunItem] | None = None) -> ConfigBackupRunOut:
    o = ConfigBackupRunOut.model_validate(run)
    if items is not None:
        o.items = [ConfigBackupRunItemOut.model_validate(i) for i in items]
    return o


def _group_out(group: ConfigBackupGroup, count: int = 0) -> ConfigBackupGroupOut:
    o = ConfigBackupGroupOut.model_validate(group)
    o.device_count = count
    return o


# ---------------------------------------------------------------- validation helpers

def _validate_device(
    db: Session,
    *,
    protocol: str,
    vendor: str,
    device_type: str,
    host: str,
    port: int,
    credential_id: int | None,
    group_id: int | None,
) -> dict[str, Any]:
    protocol = str(protocol or "").strip().lower()
    if protocol not in svc.PROTOCOLS:
        api_error(400, "INVALID_DEVICE", "不支持的备份方式，请选择 SSH 自动拉取或网页导出 / 手工上传")
    vendor = svc.normalize_vendor(vendor)
    if vendor not in svc.VENDORS:
        api_error(400, "INVALID_VENDOR", "不支持的设备厂商")
    device_type = str(device_type or "").strip().lower() or "other"
    if device_type not in svc.DEVICE_TYPES:
        api_error(400, "INVALID_DEVICE_TYPE", "不支持的设备类型")
    host = (host or "").strip()
    if host and (re.search(r"\s", host) or "/" in host or host.lower().startswith(("http://", "https://"))):
        api_error(400, "INVALID_HOST", "管理地址请填写 IP 或主机名（不需要 http:// 前缀，也不能包含空格）")
    try:
        port = int(port)
    except (TypeError, ValueError):
        api_error(400, "INVALID_PORT", "SSH 端口必须是 1-65535 之间的整数")
    if not 1 <= port <= 65535:
        api_error(400, "INVALID_PORT", "SSH 端口必须是 1-65535 之间的整数")
    if group_id is not None:
        if db.get(ConfigBackupGroup, group_id) is None:
            api_error(400, "GROUP_NOT_FOUND", "所选分组不存在，请重新选择")
    if credential_id is not None:
        cred = db.get(Credential, credential_id)
        if cred is None:
            api_error(400, "CREDENTIAL_NOT_FOUND", "所选 SSH 凭据不存在")
        if cred.type not in SSH_CRED_TYPES:
            api_error(400, "INVALID_CREDENTIAL", "请选择 SSH 密钥或 SSH 密码类型的凭据")
        if protocol != "ssh":
            api_error(400, "INVALID_DEVICE", "网页导出 / 手工上传方式不需要绑定 SSH 凭据")
    if protocol == "ssh":
        if vendor not in svc.SSH_VENDORS:
            api_error(400, "UNSUPPORTED_VENDOR", "SSH 自动备份第一版仅支持华为、H3C、思科、锐捷；深信服 AC 请选择「网页导出 / 手工上传」方式")
        if not host:
            api_error(400, "HOST_REQUIRED", "SSH 自动备份需要填写设备管理地址")
        if device_type not in ("router", "switch", "firewall"):
            api_error(400, "UNSUPPORTED_TYPE", "SSH 自动备份第一版支持路由器 / 交换机 / 防火墙；其他设备请选择网页导出 / 手工上传")
    return {
        "protocol": protocol,
        "vendor": vendor,
        "device_type": device_type,
        "host": host,
        "port": port,
        "credential_id": credential_id,
        "group_id": group_id,
    }


def _get_device(db: Session, device_id: int) -> ConfigBackupDevice:
    dev = db.get(ConfigBackupDevice, device_id)
    if dev is None:
        api_error(404, "DEVICE_NOT_FOUND", "备份设备不存在或已被删除")
    return dev


def _cleanup_export_file(path: str) -> None:
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------- groups

@router.get("/groups", response_model=list[ConfigBackupGroupOut])
def list_groups(db: Session = Depends(get_db)) -> list[ConfigBackupGroupOut]:
    groups = db.scalars(select(ConfigBackupGroup).order_by(ConfigBackupGroup.id)).all()
    counts = {int(r[0]): int(r[1]) for r in db.execute(select(ConfigBackupDevice.group_id, func.count(ConfigBackupDevice.id)).where(ConfigBackupDevice.group_id.is_not(None)).group_by(ConfigBackupDevice.group_id)).all()}
    return [_group_out(g, counts.get(g.id, 0)) for g in groups]


@router.post("/groups", response_model=ConfigBackupGroupOut, status_code=201)
def create_group(payload: ConfigBackupGroupIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupGroupOut:
    name = payload.name.strip()
    exists = db.scalar(select(ConfigBackupGroup).where(func.lower(ConfigBackupGroup.name) == name.lower()))
    if exists is not None:
        api_error(409, "GROUP_EXISTS", f"分组「{name}」已存在")
    g = ConfigBackupGroup(name=name, description=payload.description.strip())
    db.add(g)
    db.flush()
    log_audit(db, user=user, action="config_backup.group.create", resource_type="config_backup_group", resource_id=g.id, summary=f"新建备份分组「{g.name}」")
    db.commit()
    db.refresh(g)
    return _group_out(g, 0)


@router.patch("/groups/{group_id}", response_model=ConfigBackupGroupOut)
def update_group(group_id: int, payload: ConfigBackupGroupUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupGroupOut:
    g = db.get(ConfigBackupGroup, group_id)
    if g is None:
        api_error(404, "GROUP_NOT_FOUND", "分组不存在")
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is not None:
        name = str(fields["name"]).strip()
        conflict = db.scalar(select(ConfigBackupGroup).where(func.lower(ConfigBackupGroup.name) == name.lower(), ConfigBackupGroup.id != g.id))
        if conflict is not None:
            api_error(409, "GROUP_EXISTS", f"分组「{name}」已存在")
        g.name = name
    if "description" in fields and fields["description"] is not None:
        g.description = str(fields["description"]).strip()
    log_audit(db, user=user, action="config_backup.group.update", resource_type="config_backup_group", resource_id=g.id, summary=f"编辑备份分组「{g.name}」")
    db.commit()
    db.refresh(g)
    count = db.scalar(select(func.count()).select_from(ConfigBackupDevice).where(ConfigBackupDevice.group_id == g.id)) or 0
    return _group_out(g, int(count))


@router.delete("/groups/{group_id}")
def delete_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    g = db.get(ConfigBackupGroup, group_id)
    if g is None:
        api_error(404, "GROUP_NOT_FOUND", "分组不存在")
    name = g.name
    for d in db.scalars(select(ConfigBackupDevice).where(ConfigBackupDevice.group_id == group_id)).all():
        d.group_id = None
    db.delete(g)
    log_audit(db, user=user, action="config_backup.group.delete", resource_type="config_backup_group", resource_id=group_id, summary=f"删除备份分组「{name}」（设备保留并移到未分组）")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- devices

@router.get("/devices", response_model=list[ConfigBackupDeviceOut])
def list_devices(db: Session = Depends(get_db)) -> list[ConfigBackupDeviceOut]:
    rows = db.scalars(select(ConfigBackupDevice).order_by(ConfigBackupDevice.id)).all()
    return _devices_out(db, list(rows))


@router.post("/devices", response_model=ConfigBackupDeviceOut, status_code=201)
def create_device(payload: ConfigBackupDeviceIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupDeviceOut:
    v = _validate_device(
        db, protocol=payload.protocol, vendor=payload.vendor, device_type=payload.device_type,
        host=payload.host, port=payload.port, credential_id=payload.credential_id, group_id=payload.group_id,
    )
    dev = ConfigBackupDevice(
        name=payload.name.strip()[:128], model=payload.model.strip()[:64], notes=payload.notes.strip()[:512],
        enabled=bool(payload.enabled), **v,
    )
    db.add(dev)
    db.flush()
    log_audit(db, user=user, action="config_backup.device.create", resource_type="config_backup_device", resource_id=dev.id, summary=f"新建备份设备「{dev.name}」（{dev.protocol} / {dev.vendor}）")
    db.commit()
    db.refresh(dev)
    return _devices_out(db, [dev])[0]


@router.patch("/devices/{device_id}", response_model=ConfigBackupDeviceOut)
def update_device(device_id: int, payload: ConfigBackupDeviceUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupDeviceOut:
    dev = _get_device(db, device_id)
    fields = payload.model_dump(exclude_unset=True)
    protocol = fields.get("protocol", dev.protocol)
    credential_id = fields["credential_id"] if "credential_id" in fields else dev.credential_id
    if protocol == "upload" and "credential_id" not in fields:
        credential_id = None
    v = _validate_device(
        db,
        protocol=protocol,
        vendor=fields.get("vendor", dev.vendor),
        device_type=fields.get("device_type", dev.device_type),
        host=fields.get("host", dev.host),
        port=fields.get("port", dev.port),
        credential_id=credential_id,
        group_id=fields["group_id"] if "group_id" in fields else dev.group_id,
    )
    if fields.get("name") is not None:
        dev.name = str(fields["name"]).strip()[:128]
    if fields.get("model") is not None:
        dev.model = str(fields["model"]).strip()[:64]
    if fields.get("notes") is not None:
        dev.notes = str(fields["notes"]).strip()[:512]
    if fields.get("enabled") is not None:
        dev.enabled = bool(fields["enabled"])
    for key, value in v.items():
        setattr(dev, key, value)
    log_audit(db, user=user, action="config_backup.device.update", resource_type="config_backup_device", resource_id=dev.id, summary=f"编辑备份设备「{dev.name}」")
    db.commit()
    db.refresh(dev)
    return _devices_out(db, [dev])[0]


@router.delete("/devices/{device_id}")
def delete_device(device_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    dev = _get_device(db, device_id)
    name = dev.name
    snap_count = db.scalar(select(func.count()).select_from(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev.id)) or 0
    db.execute(delete(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev.id))
    db.delete(dev)
    log_audit(db, user=user, action="config_backup.device.delete", resource_type="config_backup_device", resource_id=device_id, summary=f"删除备份设备「{name}」（同时清理 {snap_count} 个历史版本）")
    db.commit()
    svc.remove_device_dir(device_id)
    return {"ok": True}


# ---------------------------------------------------------------- SSH keys

@router.get("/ssh-keys", response_model=list[ConfigBackupSshKeyOut])
def list_ssh_keys(db: Session = Depends(get_db)) -> list[ConfigBackupSshKeyOut]:
    creds = db.scalars(select(Credential).where(Credential.type == "ssh_key").order_by(Credential.id)).all()
    out: list[ConfigBackupSshKeyOut] = []
    for c in creds:
        info = svc.credential_key_info(c)
        if info:
            out.append(ConfigBackupSshKeyOut(**info))
    return out


@router.post("/ssh-keys", response_model=ConfigBackupSshKeyOut, status_code=201)
def generate_ssh_key(payload: ConfigBackupSshKeyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupSshKeyOut:
    cred = svc.create_ssh_key_credential(db, name=payload.name.strip(), username=payload.username.strip(), key_type=payload.key_type)
    info = svc.credential_key_info(cred)
    if not info:
        db.rollback()
        api_error(500, "KEY_GENERATION_FAILED", "SSH 密钥生成失败，请重试")
    log_audit(db, user=user, action="config_backup.ssh_key.generate", resource_type="credential", resource_id=cred.id, summary=f"生成 SSH 备份密钥「{cred.name}」（只读账号 {cred.username}，{info['key_type']}）")
    db.commit()
    db.refresh(cred)
    info = svc.credential_key_info(cred) or info
    return ConfigBackupSshKeyOut(**info)


# ---------------------------------------------------------------- topology import

@router.post("/import-topology", response_model=ConfigBackupImportOut)
def import_topology(payload: ConfigBackupImportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupImportOut:
    topo = db.get(Topology, payload.topology_id)
    if topo is None:
        api_error(404, "TOPOLOGY_NOT_FOUND", "拓扑不存在或已被删除")
    if payload.group_id is not None and db.get(ConfigBackupGroup, payload.group_id) is None:
        api_error(400, "GROUP_NOT_FOUND", "所选分组不存在，请重新选择")
    raw_nodes = topo.data.get("nodes") if isinstance(topo.data, dict) else []
    nodes = [n for n in (raw_nodes or []) if isinstance(n, dict)]
    wanted = {str(x) for x in (payload.node_ids or []) if str(x).strip()}
    if wanted:
        nodes = [n for n in nodes if str(n.get("id")) in wanted]
    existing = list(db.scalars(select(ConfigBackupDevice)).all())
    imported_nodes = {(d.source_topology_id, d.source_node_id) for d in existing if d.source_topology_id}
    ssh_hosts = {(d.host or "").strip().lower() for d in existing if d.protocol == "ssh" and (d.host or "").strip()}
    upload_keys: set[tuple[str, ...]] = set()
    for d in existing:
        if d.protocol == "upload":
            h = (d.host or "").strip().lower()
            upload_keys.add(("host", h) if h else ("name", d.name.strip().lower(), d.vendor))

    created: list[ConfigBackupDevice] = []
    skipped: list[ConfigBackupImportSkipped] = []

    for n in nodes:
        node_id = str(n.get("id") or "")
        name = str(n.get("name") or "").strip() or "未命名设备"
        dtype = str(n.get("type") or "").strip().lower()
        vendor = svc.normalize_vendor(n.get("vendor"))
        mgmt = str(n.get("mgmt_ip") or "").strip()
        model = str(n.get("model") or "").strip()[:64]
        notes = str(n.get("notes") or "").strip()[:512]

        def skip(reason: str) -> None:
            skipped.append(ConfigBackupImportSkipped(node_id=node_id, name=name, reason=reason))

        if dtype == "ap":
            skip("无线 AP 第一版暂不纳入备份（管理 AC 不可用时无法拉取配置）")
            continue
        if vendor == "sangfor":
            if dtype not in ("router", "switch", "firewall", "ac", "server", "custom", "other"):
                skip("不是可备份的网络设备类型")
                continue
            protocol = "upload"
            device_type = "ac"
        else:
            if vendor not in svc.SSH_VENDORS:
                skip("未指定受支持的厂商（第一版支持华为 / H3C / 思科 / 锐捷 / 深信服）")
                continue
            if dtype not in ("router", "switch", "firewall"):
                skip("第一版仅导入路由器 / 交换机 / 防火墙（无线 AP 暂不纳入）")
                continue
            if not mgmt:
                skip("缺少管理 IP")
                continue
            protocol = "ssh"
            device_type = dtype

        if node_id and (topo.id, node_id) in imported_nodes:
            skip("该拓扑节点已导入过，未重复创建")
            continue
        if protocol == "ssh":
            if mgmt.lower() in ssh_hosts:
                skip("已存在相同管理地址的备份设备")
                continue
        else:
            key = ("host", mgmt.lower()) if mgmt else ("name", name.strip().lower(), vendor)
            if key in upload_keys:
                skip("已存在相同的深信服 AC 设备")
                continue

        dev = ConfigBackupDevice(
            name=name[:128], protocol=protocol, vendor=vendor, device_type=device_type,
            model=model, host=mgmt[:255], port=22, credential_id=None,
            group_id=payload.group_id, enabled=True, notes=notes,
            source_topology_id=topo.id, source_node_id=node_id[:64],
        )
        db.add(dev)
        db.flush()
        created.append(dev)
        if node_id:
            imported_nodes.add((topo.id, node_id))
        if protocol == "ssh":
            ssh_hosts.add(mgmt.lower())
        else:
            upload_keys.add(("host", mgmt.lower()) if mgmt else ("name", name.strip().lower(), vendor))

    log_audit(
        db, user=user, action="config_backup.import_topology", resource_type="topology", resource_id=topo.id,
        summary=f"从拓扑「{topo.name}」导入配置备份设备：新建 {len(created)} 台，跳过 {len(skipped)} 个节点",
        result="success" if created else "noop",
    )
    db.commit()
    for d in created:
        db.refresh(d)
    return ConfigBackupImportOut(created=_devices_out(db, created), skipped=skipped, total=len(nodes))


# ---------------------------------------------------------------- runs / backups

@router.post("/runs", response_model=ConfigBackupRunOut)
def start_run(payload: ConfigBackupRunIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ConfigBackupRunOut:
    all_devices = list(db.scalars(select(ConfigBackupDevice).order_by(ConfigBackupDevice.id)).all())
    if payload.device_ids:
        wanted = set(int(x) for x in payload.device_ids)
        candidates = [d for d in all_devices if d.id in wanted]
    elif payload.group_ids:
        wanted_groups = set(int(x) for x in payload.group_ids)
        candidates = [d for d in all_devices if d.group_id in wanted_groups]
    else:
        candidates = all_devices
    selected: list[ConfigBackupDevice] = []
    seen: set[int] = set()
    for d in candidates:
        if d.id in seen:
            continue
        seen.add(d.id)
        if d.enabled and d.protocol == "ssh":
            selected.append(d)
    if not selected:
        if candidates and all(d.protocol == "upload" for d in candidates):
            api_error(400, "NO_SSH_DEVICES", "所选设备都是网页导出 / 手工上传方式，请先导出配置文件后再手动上传")
        api_error(400, "NO_SSH_DEVICES", "没有可备份的 SSH 设备：请确认设备已启用，且所选设备支持 SSH 自动拉取")
    try:
        run = ConfigBackupRun(
            trigger_type="manual", status="queued", total=len(selected),
            operator_id=user.id, operator_name=(user.display_name or user.username or "")[:64], started_at=utcnow(),
        )
        db.add(run)
        db.flush()
        for d in selected:
            db.add(ConfigBackupRunItem(run_id=run.id, device_id=d.id, device_name=d.name, protocol=d.protocol, status="queued"))
        log_audit(db, user=user, action="config_backup.run.start", resource_type="config_backup_run", resource_id=run.id, summary=f"发起配置备份任务：{len(selected)} 台 SSH 设备")
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        api_error(500, "RUN_CREATE_FAILED", f"创建备份任务失败：{exc}")
    db.refresh(run)
    items = list(db.scalars(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run.id).order_by(ConfigBackupRunItem.id)).all())
    out = _run_out(run, items)
    svc.submit_run(run.id)
    return out


@router.get("/runs", response_model=list[ConfigBackupRunOut])
def list_runs(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)) -> list[ConfigBackupRunOut]:
    runs = db.scalars(select(ConfigBackupRun).order_by(ConfigBackupRun.id.desc()).limit(limit)).all()
    if not runs:
        return []
    run_ids = [r.id for r in runs]
    items_by_run: dict[int, list[ConfigBackupRunItem]] = {}
    items = db.scalars(
        select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id.in_(run_ids)).order_by(ConfigBackupRunItem.id)
    ).all()
    for item in items:
        items_by_run.setdefault(item.run_id, []).append(item)
    return [_run_out(r, items_by_run.get(r.id, [])) for r in runs]


@router.get("/runs/{run_id}", response_model=ConfigBackupRunOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> ConfigBackupRunOut:
    run = db.get(ConfigBackupRun, run_id)
    if run is None:
        api_error(404, "RUN_NOT_FOUND", "备份记录不存在")
    items = list(db.scalars(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run.id).order_by(ConfigBackupRunItem.id)).all())
    return _run_out(run, items)


@router.get("/overview", response_model=ConfigBackupOverviewOut)
def overview(db: Session = Depends(get_db)) -> ConfigBackupOverviewOut:
    devices = list(db.scalars(select(ConfigBackupDevice)).all())
    snap_count, storage = db.execute(select(func.count(ConfigBackupSnapshot.id), func.coalesce(func.sum(ConfigBackupSnapshot.size_bytes), 0))).one()
    groups = db.scalar(select(func.count()).select_from(ConfigBackupGroup)) or 0
    last_run = db.scalars(select(ConfigBackupRun).order_by(ConfigBackupRun.id.desc()).limit(1)).first()
    return ConfigBackupOverviewOut(
        devices_total=len(devices),
        devices_enabled=sum(1 for d in devices if d.enabled),
        ssh_total=sum(1 for d in devices if d.protocol == "ssh"),
        upload_total=sum(1 for d in devices if d.protocol == "upload"),
        groups_total=int(groups),
        snapshots_total=int(snap_count or 0),
        storage_bytes=int(storage or 0),
        last_run=_run_out(last_run) if last_run is not None else None,
    )


@router.get("/devices/{device_id}/snapshots", response_model=list[ConfigBackupSnapshotOut])
def list_snapshots(device_id: int, db: Session = Depends(get_db)) -> list[ConfigBackupSnapshotOut]:
    dev = _get_device(db, device_id)
    snaps = db.scalars(
        select(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == device_id)
        .order_by(ConfigBackupSnapshot.id.desc())
    ).all()
    return [_snapshot_out(s, dev.name) for s in snaps]


@router.post("/devices/{device_id}/upload", response_model=ConfigBackupUploadOut)
async def upload_config(
    device_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ConfigBackupUploadOut:
    dev = _get_device(db, device_id)
    original_name = svc.sanitize_component(file.filename or "config.cfg", "config.cfg", 180)
    try:
        data = await file.read(svc.MAX_UPLOAD_BYTES + 1)
    except Exception as exc:  # noqa: BLE001
        api_error(400, "UPLOAD_FAILED", f"读取上传文件失败：{exc}")
    finally:
        try:
            await file.close()
        except Exception:  # noqa: BLE001
            pass
    if not data:
        api_error(400, "EMPTY_FILE", "上传的文件为空，未保存")
    if len(data) > svc.MAX_UPLOAD_BYTES:
        api_error(400, "FILE_TOO_LARGE", "文件超过 64 MB 上限，请拆分后再上传")

    now = utcnow()
    operator = (user.display_name or user.username or "")[:64]
    run = ConfigBackupRun(trigger_type="upload", status="running", total=1, operator_id=user.id, operator_name=operator, started_at=now)
    db.add(run)
    db.flush()
    run_id = run.id
    item = ConfigBackupRunItem(run_id=run.id, device_id=dev.id, device_name=dev.name, protocol="upload", status="running", started_at=now)
    db.add(item)
    db.flush()
    item_id = item.id
    db.commit()

    obsolete: list[str] = []
    try:
        dev = db.get(ConfigBackupDevice, device_id)
        run = db.get(ConfigBackupRun, run_id)
        item = db.get(ConfigBackupRunItem, item_id)
        snap, changed, obsolete = svc.store_config(db, dev, data, original_name=original_name, source="upload", run_id=run_id)
        item.snapshot_id = snap.id if snap is not None else None
        item.status = "success" if changed else "unchanged"
        item.message = "已上传并保存新版本" if changed else "配置与最新版本一致，未新增版本"
        item.finished_at = utcnow()
        run.success_count = 1 if changed else 0
        run.unchanged_count = 0 if changed else 1
        run.failure_count = 0
        run.status = "success"
        run.finished_at = item.finished_at
        log_audit(
            db, user=user, action="config_backup.upload", resource_type="config_backup_device", resource_id=dev.id,
            summary=f"手工上传配置「{dev.name}」：{'保存新版本' if changed else '配置无变化'}（{len(data)} 字节）",
        )
        db.commit()
        db.refresh(item)
        db.refresh(run)
        if snap is not None:
            db.refresh(snap)
    except Exception as exc:  # noqa: BLE001
        log.warning("手工上传配置失败：device=%s", device_id, exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        msg = str(exc) if isinstance(exc, svc.ConfigBackupError) else f"保存上传文件失败：{exc}"
        dev = db.get(ConfigBackupDevice, device_id)
        run = db.get(ConfigBackupRun, run_id)
        item = db.get(ConfigBackupRunItem, item_id)
        finished = utcnow()
        if dev is not None:
            svc.record_failure(dev, msg)
        if item is not None:
            item.status = "failed"
            item.message = msg[:500]
            item.finished_at = finished
        if run is not None:
            run.status = "failed"
            run.success_count = 0
            run.unchanged_count = 0
            run.failure_count = 1
            run.finished_at = finished
        try:
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        api_error(400, "UPLOAD_FAILED", msg)
    svc._unlink_files(obsolete)  # noqa: SLF001
    snap_out = None
    if item.snapshot_id:
        snap_row = db.get(ConfigBackupSnapshot, item.snapshot_id)
        if snap_row is not None:
            snap_out = _snapshot_out(snap_row, dev.name)
    return ConfigBackupUploadOut(run_id=run.id, item=ConfigBackupRunItemOut.model_validate(item), snapshot=snap_out, changed=item.status == "success")


@router.get("/snapshots/{snapshot_id}/download")
def download_snapshot(snapshot_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FileResponse:
    snap = db.get(ConfigBackupSnapshot, snapshot_id)
    if snap is None:
        api_error(404, "SNAPSHOT_NOT_FOUND", "配置版本不存在或已被清理")
    dev = db.get(ConfigBackupDevice, snap.device_id)
    try:
        path = svc._safe_relative(snap.filename)  # noqa: SLF001
    except svc.ConfigBackupError:
        api_error(404, "FILE_NOT_FOUND", "备份文件路径无效")
    if not path.is_file():
        api_error(404, "FILE_NOT_FOUND", "备份文件不存在或已被清理")
    ts = snap.created_at.strftime("%Y%m%d-%H%M%S") if snap.created_at else "backup"
    dev_name = svc.sanitize_component(dev.name if dev else f"device-{snap.device_id}", "device", 64)
    ext = svc._extension(snap.original_name)  # noqa: SLF001
    if snap.source == "upload":
        download_name = svc.sanitize_component(f"{dev_name}_{ts}_{snap.original_name}", f"{dev_name}_{ts}{ext}", 160)
    else:
        download_name = svc.sanitize_component(f"{dev_name}_{ts}{ext}", f"config_{ts}{ext}", 160)
    log_audit(db, user=user, action="config_backup.snapshot.download", resource_type="config_backup_snapshot", resource_id=snap.id, summary=f"下载配置备份：{dev.name if dev else snap.device_id} 的 {ts} 版本")
    db.commit()
    return FileResponse(str(path), media_type="application/octet-stream", filename=download_name)


@router.get("/export")
def export_zip(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FileResponse:
    try:
        path, filename = svc.build_export_zip()
    except svc.ConfigBackupError as exc:
        api_error(400, "NO_BACKUPS", str(exc))
    except Exception as exc:  # noqa: BLE001
        log.exception("导出配置备份 ZIP 失败")
        api_error(500, "EXPORT_FAILED", f"导出 ZIP 失败：{exc}")
    log_audit(db, user=user, action="config_backup.export", resource_type="config_backup", summary="导出配置备份 ZIP（包含全部保留版本与 manifest.json）")
    db.commit()
    return FileResponse(str(path), media_type="application/zip", filename=filename, background=BackgroundTask(_cleanup_export_file, str(path)))
