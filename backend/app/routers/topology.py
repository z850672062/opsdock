from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import Topology, User
from ..schemas import TopologyCreate, TopologyData, TopologyImportIn, TopologyOut, TopologyUpdate

router = APIRouter(prefix="/topologies", tags=["topology"], dependencies=[Depends(get_current_user)])

EMPTY_DATA: dict[str, Any] = {"version": 1, "nodes": [], "edges": []}


def _get_or_404(db: Session, topology_id: int) -> Topology:
    tpl = db.get(Topology, topology_id)
    if tpl is None:
        api_error(404, "TOPOLOGY_NOT_FOUND", "拓扑不存在")
    return tpl  # type: ignore[return-value]


@router.get("", response_model=list[TopologyOut])
def list_topologies(db: Session = Depends(get_db)) -> list[Topology]:
    return list(db.scalars(select(Topology).order_by(Topology.updated_at.desc(), Topology.id.desc())).all())


@router.post("", response_model=TopologyOut, status_code=201)
def create_topology(
    payload: TopologyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Topology:
    data = payload.data.model_dump() if payload.data is not None else dict(EMPTY_DATA)
    topo = Topology(
        name=payload.name.strip(), description=payload.description or "", data=data, version=1,
        updated_by=user.username,
    )
    db.add(topo)
    db.flush()
    log_audit(
        db, user=user, action="topology.create", resource_type="topology", resource_id=topo.id,
        summary=f"新建拓扑「{topo.name}」",
    )
    db.commit()
    db.refresh(topo)
    return topo


def _normalize_import(data: Any) -> tuple[str, str, TopologyData]:
    if not isinstance(data, dict):
        api_error(400, "INVALID_IMPORT", "导入内容格式不正确：需要 JSON 对象")
    inner: dict[str, Any] = data
    if isinstance(data.get("topology"), dict):
        inner = data["topology"]
    name = str(inner.get("name") or "").strip() or "导入的拓扑"
    description = str(inner.get("description") or "")
    raw_data = inner.get("data")
    if raw_data is None and ("nodes" in inner or "edges" in inner):
        raw_data = {"version": 1, "nodes": inner.get("nodes") or [], "edges": inner.get("edges") or []}
    if not isinstance(raw_data, dict):
        api_error(400, "INVALID_IMPORT", "导入内容缺少拓扑数据（data / nodes / edges）")
    try:
        parsed = TopologyData.model_validate(raw_data)
    except Exception as exc:  # noqa: BLE001
        api_error(400, "INVALID_IMPORT", f"拓扑数据校验失败：{exc}")
        raise
    return name[:128], description[:512], parsed


@router.post("/import", response_model=TopologyOut, status_code=201)
def import_topology(
    payload: TopologyImportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Topology:
    name, description, parsed = _normalize_import(payload.data)
    topo = Topology(name=name, description=description, data=parsed.model_dump(), version=1, updated_by=user.username)
    db.add(topo)
    db.flush()
    log_audit(
        db, user=user, action="topology.import", resource_type="topology", resource_id=topo.id,
        summary=f"导入拓扑「{topo.name}」（{len(parsed.nodes)} 节点 / {len(parsed.edges)} 连线）",
    )
    db.commit()
    db.refresh(topo)
    return topo


@router.get("/{topology_id}", response_model=TopologyOut)
def get_topology(topology_id: int, db: Session = Depends(get_db)) -> Topology:
    return _get_or_404(db, topology_id)


@router.patch("/{topology_id}", response_model=TopologyOut)
def update_topology(
    topology_id: int, payload: TopologyUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Topology:
    topo = _get_or_404(db, topology_id)
    fields = payload.model_dump(exclude_unset=True)

    if fields.get("data") is not None:
        if payload.version is None:
            api_error(400, "VERSION_REQUIRED", "更新拓扑数据需提供 version")
        if payload.version != topo.version:
            api_error(409, "VERSION_CONFLICT", "拓扑已被其他页面或用户修改，请刷新后重试")
        topo.data = fields["data"]
        topo.version = (topo.version or 1) + 1

    if "name" in fields and fields["name"] is not None:
        new_name = str(fields["name"]).strip()
        if not new_name:
            api_error(400, "INVALID_NAME", "拓扑名称不能为空")
        topo.name = new_name[:128]
    if "description" in fields and fields["description"] is not None:
        topo.description = str(fields["description"])[:512]

    topo.updated_by = user.username
    db.commit()
    db.refresh(topo)
    return topo


@router.post("/{topology_id}/duplicate", response_model=TopologyOut, status_code=201)
def duplicate_topology(
    topology_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Topology:
    src = _get_or_404(db, topology_id)
    copy = Topology(
        name=((src.name or "拓扑") + "（副本）")[:128], description=src.description or "",
        data=src.data or dict(EMPTY_DATA), version=1, updated_by=user.username,
    )
    db.add(copy)
    db.flush()
    log_audit(
        db, user=user, action="topology.duplicate", resource_type="topology", resource_id=copy.id,
        summary=f"复制拓扑「{src.name}」→「{copy.name}」",
    )
    db.commit()
    db.refresh(copy)
    return copy


@router.delete("/{topology_id}")
def delete_topology(topology_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    topo = _get_or_404(db, topology_id)
    name = topo.name
    db.delete(topo)
    log_audit(
        db, user=user, action="topology.delete", resource_type="topology", resource_id=topology_id,
        summary=f"删除拓扑「{name}」",
    )
    db.commit()
    return {"ok": True}


@router.get("/{topology_id}/export")
def export_topology(topology_id: int, db: Session = Depends(get_db)) -> JSONResponse:
    topo = _get_or_404(db, topology_id)
    payload = {
        "app": "OpsDock",
        "kind": "topology",
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "topology": {"name": topo.name, "description": topo.description or "", "data": topo.data or dict(EMPTY_DATA)},
    }
    filename = f"opsdock-topology-{topo.id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    return JSONResponse(content=payload, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
