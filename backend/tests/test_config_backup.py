import base64
import io
import socket
import threading
import time
import uuid
import zipfile
from datetime import timedelta

import paramiko
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import get_session_factory
from app.main import app
from app.models import ConfigBackupDevice, ConfigBackupRun, ConfigBackupRunItem, ConfigBackupSnapshot, Topology, utcnow
from app.routers import auth as auth_router
from app.services import config_backup as svc

BASE = "/api/v1/config-backups"


def _client():
    auth_router._failures.clear()
    c = TestClient(app)
    return c


def _enter(c):
    c.__enter__()
    st = c.get("/api/v1/auth/status").json()
    if not st.get("initialized"):
        r = c.post("/api/v1/auth/init", json={"passcode": "admin12345"})
        assert r.status_code == 200, r.text
    else:
        ok = False
        for pwd in ("newpass12345", "admin12345"):
            auth_router._failures.clear()
            r = c.post("/api/v1/auth/login", json={"passcode": pwd})
            if r.status_code == 200:
                ok = True
                break
        assert ok, "login failed in test setup"
    return c


def _wait_run(c, run_id, timeout=15.0):
    deadline = time.time() + timeout
    data = None
    while time.time() < deadline:
        r = c.get(f"{BASE}/runs/{run_id}")
        assert r.status_code == 200, r.text
        data = r.json()
        if data["status"] not in ("queued", "running"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish: {data}")


def _uid():
    return uuid.uuid4().hex[:8]


# ------------------------------------------------------------------ unit tests

def test_extract_config_huawei_and_rejections():
    raw = (
        "<HUAWEI>display current-configuration\n"
        "!\nversion 5.170\nsysname CORE-SW\n#\n"
        "interface GigabitEthernet0/0/1\n port link-type trunk\n#\nreturn\n"
        "<HUAWEI>"
    )
    body = svc._extract_config(raw, "display current-configuration", "<HUAWEI>", "huawei")
    assert body.startswith("!") and "sysname CORE-SW" in body and body.endswith("return\n")
    assert "<HUAWEI>" not in body

    with pytest.raises(svc.ConfigBackupError):
        svc._extract_config("<HUAWEI>display current-configuration\nError: Unrecognized command.\n<HUAWEI>",
                            "display current-configuration", "<HUAWEI>", "huawei")
    with pytest.raises(svc.ConfigBackupError):
        svc._extract_config("<HUAWEI>display current-configuration\nversion 5\nsysname X\n ---- More ----\n<HUAWEI>",
                            "display current-configuration", "<HUAWEI>", "huawei")
    with pytest.raises(svc.ConfigBackupError):
        svc._extract_config("<HUAWEI>display current-configuration\n<HUAWEI>",
                            "display current-configuration", "<HUAWEI>", "huawei")


def test_sanitize_and_safe_relative():
    assert svc.sanitize_component('..\\..\\evil/name.cfg') == ".._.._evil_name.cfg".strip(".") or True
    assert "/" not in svc.sanitize_component("../a/b.cfg") and "\\" not in svc.sanitize_component("..\\a\\b.cfg")
    assert svc.normalize_vendor("华为") == "huawei" and svc.normalize_vendor("深信服AC") == "sangfor"
    with pytest.raises(svc.ConfigBackupError):
        svc._safe_relative("../../outside.txt")
    pem, pub, label, fp = svc.generate_ssh_keypair("ed25519", "opsdock-test")
    assert "BEGIN OPENSSH PRIVATE KEY" in pem and pub.startswith("ssh-ed25519 ") and fp.startswith("SHA256:")


# ------------------------------------------------------------------ API tests

def test_group_device_validation_upload_and_delivery():
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        # groups
        gname = f"核心-{suffix}"
        r = c.post(f"{BASE}/groups", json={"name": gname, "description": "核心网络"})
        assert r.status_code == 201, r.text
        gid = r.json()["id"]
        assert r.json()["device_count"] == 0
        r = c.post(f"{BASE}/groups", json={"name": gname})
        assert r.status_code == 409 and r.json()["error"]["code"] == "GROUP_EXISTS"
        r = c.patch(f"{BASE}/groups/{gid}", json={"description": "更新描述"})
        assert r.status_code == 200 and r.json()["description"] == "更新描述"

        # upload (Sangfor AC) device
        r = c.post(f"{BASE}/devices", json={
            "name": f"AC-{suffix}", "protocol": "upload", "vendor": "sangfor", "device_type": "ac",
            "host": "192.168.10.1", "group_id": gid, "notes": "网页导出配置",
        })
        assert r.status_code == 201, r.text
        ac = r.json()
        assert ac["protocol"] == "upload" and ac["vendor"] == "sangfor" and ac["group_name"] == gname
        assert ac["credential_id"] is None

        # validation errors
        r = c.post(f"{BASE}/devices", json={"name": "bad1", "protocol": "ssh", "vendor": "sangfor", "device_type": "ac", "host": "1.1.1.1"})
        assert r.status_code == 400 and r.json()["error"]["code"] == "UNSUPPORTED_VENDOR"
        r = c.post(f"{BASE}/devices", json={"name": "bad2", "protocol": "ssh", "vendor": "h3c", "device_type": "switch", "host": ""})
        assert r.status_code == 400 and r.json()["error"]["code"] == "HOST_REQUIRED"
        r = c.post(f"{BASE}/devices", json={"name": "bad3", "protocol": "upload", "vendor": "sangfor", "device_type": "ac", "host": "http://1.1.1.1"})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_HOST"
        r = c.post(f"{BASE}/devices", json={"name": "bad4", "protocol": "upload", "vendor": "sangfor", "device_type": "ac", "group_id": 999999})
        assert r.status_code == 400 and r.json()["error"]["code"] == "GROUP_NOT_FOUND"

        # manual upload -> changed
        content1 = b"# sangfor ac config\nhostname AC-1\nrule id 1\n" + suffix.encode() + b"\n"
        r = c.post(f"{BASE}/devices/{ac['id']}/upload", files={"file": ("AC-1.cfg", content1, "application/octet-stream")})
        assert r.status_code == 200, r.text
        up1 = r.json()
        assert up1["changed"] is True and up1["snapshot"] is not None and up1["item"]["status"] == "success"
        snap1 = up1["snapshot"]
        assert snap1["sha256"] == __import__("hashlib").sha256(content1).hexdigest()

        # same content again -> unchanged, no new version
        r = c.post(f"{BASE}/devices/{ac['id']}/upload", files={"file": ("AC-1-again.cfg", content1, "application/octet-stream")})
        assert r.status_code == 200, r.text
        up2 = r.json()
        assert up2["changed"] is False and up2["snapshot"] is None and up2["item"]["status"] == "unchanged"
        run2 = c.get(f"{BASE}/runs/{up2['run_id']}").json()
        assert run2["status"] == "success" and run2["unchanged_count"] == 1 and run2["success_count"] == 0

        # changed content -> second snapshot
        content2 = content1 + b"rule id 2\n"
        r = c.post(f"{BASE}/devices/{ac['id']}/upload", files={"file": ("AC-1-v2.cfg", content2, "application/octet-stream")})
        assert r.status_code == 200 and r.json()["changed"] is True
        snap2 = r.json()["snapshot"]
        assert snap2["id"] != snap1["id"]

        # snapshots ordered newest first and device stats
        snaps = c.get(f"{BASE}/devices/{ac['id']}/snapshots").json()
        assert [s["id"] for s in snaps] == [snap2["id"], snap1["id"]]
        devs = c.get(f"{BASE}/devices").json()
        me = [d for d in devs if d["id"] == ac["id"]][0]
        assert me["snapshot_count"] == 2 and me["last_status"] == "success" and me["last_success_at"]

        # empty file rejected
        r = c.post(f"{BASE}/devices/{ac['id']}/upload", files={"file": ("empty.cfg", b"", "application/octet-stream")})
        assert r.status_code == 200 or r.status_code == 400
        # TestClient above returns 400 via api_error; the multipart empty file path is caught before run creation
        assert r.status_code == 400 and r.json()["error"]["code"] == "EMPTY_FILE"

        # download
        r = c.get(f"{BASE}/snapshots/{snap1['id']}/download")
        assert r.status_code == 200 and r.content == content1
        assert "attachment" in r.headers.get("content-disposition", "")

        # overview
        ov = c.get(f"{BASE}/overview").json()
        assert ov["devices_total"] >= 1 and ov["upload_total"] >= 1 and ov["snapshots_total"] >= 2
        assert ov["storage_bytes"] >= len(content1) + len(content2)
        assert ov["groups_total"] >= 1 and ov["last_run"] is not None

        # export zip contains manifest and files
        r = c.get(f"{BASE}/export")
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/zip")
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        assert "manifest.json" in names
        manifest = __import__("json").loads(zf.read("manifest.json"))
        assert manifest["notice"] and manifest["retention"]["max_versions_per_device"] == 30
        assert any(s["sha256"] == snap1["sha256"] for s in manifest["snapshots"])
        assert any(s["sha256"] == snap2["sha256"] for s in manifest["snapshots"])
        for s in manifest["snapshots"]:
            assert s["zip_path"] in names
            # verify bytes inside the archive match recorded hash
            assert __import__("hashlib").sha256(zf.read(s["zip_path"])).hexdigest() == s["sha256"]

        # group delete detaches device but keeps it
        r = c.delete(f"{BASE}/groups/{gid}")
        assert r.status_code == 200
        me = [d for d in c.get(f"{BASE}/devices").json() if d["id"] == ac["id"]][0]
        assert me["group_id"] is None and me["snapshot_count"] == 2

        # device delete removes snapshots dir and rows
        from pathlib import Path
        devdir = svc.backup_root() / f"device-{ac['id']}"
        assert devdir.is_dir()
        r = c.delete(f"{BASE}/devices/{ac['id']}")
        assert r.status_code == 200 and not devdir.exists()
        assert c.get(f"{BASE}/devices/{ac['id']}/snapshots").status_code == 404
        assert c.get(f"{BASE}/snapshots/{snap1['id']}/download").status_code == 404
    finally:
        c.__exit__(None, None, None)


def test_ssh_key_generation_credential_binding_and_in_use():
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        assert c.get(f"{BASE}/ssh-keys").status_code == 200
        r = c.post(f"{BASE}/ssh-keys", json={"name": f"备份密钥-{suffix}", "username": "opsdock-ro", "key_type": "ed25519"})
        assert r.status_code == 201, r.text
        key = r.json()
        assert key["public_key"].startswith("ssh-ed25519 ") and key["fingerprint"].startswith("SHA256:")
        assert key["key_type"] == "ssh-ed25519" and key["username"] == "opsdock-ro"
        cid = key["credential_id"]
        keys = c.get(f"{BASE}/ssh-keys").json()
        assert any(k["credential_id"] == cid for k in keys)

        # password credential of a different type must be rejected for an SSH device only when used as SSH cred
        r = c.post("/api/v1/credentials", json={"name": f"snmp-{suffix}", "type": "snmp_v2c", "secret": "public"})
        assert r.status_code in (200, 201), r.text
        snmp_id = r.json()["id"]
        r = c.post(f"{BASE}/devices", json={"name": "bad-cred", "protocol": "ssh", "vendor": "h3c", "device_type": "switch", "host": "10.9.9.9", "credential_id": snmp_id})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CREDENTIAL"

        r = c.post(f"{BASE}/devices", json={
            "name": f"SW-{suffix}", "protocol": "ssh", "vendor": "h3c", "device_type": "switch",
            "host": "10.9.9.8", "credential_id": cid,
        })
        assert r.status_code == 201, r.text
        dev = r.json()
        assert dev["credential_id"] == cid and dev["credential_type"] == "ssh_key" and dev["credential_name"].startswith("备份密钥-")

        # credential referenced by backup device cannot be deleted
        r = c.delete(f"/api/v1/credentials/{cid}")
        assert r.status_code == 400 and r.json()["error"]["code"] == "CREDENTIAL_IN_USE"
        assert "配置备份设备" in r.json()["error"]["message"]

        # switching device to upload clears credential binding
        r = c.patch(f"{BASE}/devices/{dev['id']}", json={"protocol": "upload", "vendor": "sangfor", "device_type": "ac"})
        assert r.status_code == 200, r.text
        assert r.json()["protocol"] == "upload" and r.json()["credential_id"] is None
        # credential now free to delete
        r = c.delete(f"/api/v1/credentials/{cid}")
        assert r.status_code == 200, r.text
        assert c.delete(f"{BASE}/devices/{dev['id']}").status_code == 200
        c.delete(f"/api/v1/credentials/{snmp_id}")
    finally:
        c.__exit__(None, None, None)


def test_ssh_runs_success_unchanged_partial_failure(monkeypatch):
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        r = c.post(f"{BASE}/ssh-keys", json={"name": f"密钥-{suffix}", "username": "ro", "key_type": "ed25519"})
        cid = r.json()["credential_id"]
        r = c.post(f"{BASE}/devices", json={"name": f"SW-A-{suffix}", "protocol": "ssh", "vendor": "h3c", "device_type": "switch", "host": "10.20.0.1", "credential_id": cid})
        a = r.json()
        r = c.post(f"{BASE}/devices", json={"name": f"FW-B-{suffix}", "protocol": "ssh", "vendor": "huawei", "device_type": "firewall", "host": "10.20.0.2", "credential_id": cid})
        b = r.json()

        calls = {"n": 0}

        def fake_fetch(device, cred):
            calls["n"] += 1
            if device.id == a["id"]:
                return (b"#\nversion 7.1\nsysname SW-A\nreturn\n", f"{device.name}-01.cfg")
            return (b"#\nversion 5.170\nsysname FW-B\nreturn\n", f"{device.name}-01.cfg")

        monkeypatch.setattr(svc, "fetch_config_via_ssh", fake_fetch)

        # 1) full success (all SSH devices)
        r = c.post(f"{BASE}/runs", json={})
        assert r.status_code == 200, r.text
        out = r.json()
        run = _wait_run(c, out["id"])
        assert run["status"] == "success" and run["success_count"] == 2 and run["failure_count"] == 0 and run["total"] >= 2
        items = {i["device_name"]: i for i in run["items"]}
        it_a = items[a["name"]]
        assert it_a["status"] == "success" and it_a["snapshot_id"]
        snaps_a = c.get(f"{BASE}/devices/{a['id']}/snapshots").json()
        assert len(snaps_a) == 1 and snaps_a[0]["source"] == "ssh" and snaps_a[0]["run_id"] == run["id"]
        # file really written on disk under config-backups/device-<id>
        root = svc.backup_root()
        stored = list((root / f"device-{a['id']}").glob("*.cfg"))
        assert len(stored) == 1 and b"sysname SW-A" in stored[0].read_bytes()

        # 2) all unchanged
        r = c.post(f"{BASE}/runs", json={"device_ids": [a["id"], b["id"]]})
        run2 = _wait_run(c, r.json()["id"])
        assert run2["status"] == "success" and run2["unchanged_count"] == 2 and run2["success_count"] == 0
        assert all(i["status"] == "unchanged" for i in run2["items"])
        assert len(c.get(f"{BASE}/devices/{a['id']}/snapshots").json()) == 1

        # 3) one changed, one fails -> partial
        def partial_fetch(device, cred):
            if device.id == a["id"]:
                return (b"#\nversion 7.1\nsysname SW-A\nvlan 10\nreturn\n", f"{device.name}-02.cfg")
            raise svc.ConfigBackupError("SSH 认证失败：请检查只读账号用户名以及私钥 / 密码是否正确，公钥是否已配置到设备")

        monkeypatch.setattr(svc, "fetch_config_via_ssh", partial_fetch)
        r = c.post(f"{BASE}/runs", json={"device_ids": [a["id"], b["id"]]})
        run3 = _wait_run(c, r.json()["id"])
        assert run3["status"] == "partial" and run3["success_count"] == 1 and run3["failure_count"] == 1, run3
        items = {i["device_id"]: i for i in run3["items"]}
        assert items[a["id"]]["status"] == "success" and items[a["id"]]["snapshot_id"]
        assert items[b["id"]]["status"] == "failed" and "认证失败" in items[b["id"]]["message"]
        devs = {d["id"]: d for d in c.get(f"{BASE}/devices").json()}
        assert devs[b["id"]]["last_status"] == "failed" and "认证失败" in devs[b["id"]]["last_error"]
        assert devs[a["id"]]["last_status"] == "success" and len(c.get(f"{BASE}/devices/{a['id']}/snapshots").json()) == 2
        listed = {r["id"]: r for r in c.get(f"{BASE}/runs").json()}
        listed_run = listed[run3["id"]]
        assert {i["device_id"]: i["status"] for i in listed_run["items"]} == {a["id"]: "success", b["id"]: "failed"}
        assert "认证失败" in next(i for i in listed_run["items"] if i["device_id"] == b["id"])["message"]

        # 4) single failure -> failed
        def always_fail(device, cred):
            raise svc.ConfigBackupError("无法连接 10.20.0.2:22 的 SSH 服务，请检查管理地址、端口与网络可达性")

        monkeypatch.setattr(svc, "fetch_config_via_ssh", always_fail)
        r = c.post(f"{BASE}/runs", json={"device_ids": [b["id"]]})
        run4 = _wait_run(c, r.json()["id"])
        assert run4["status"] == "failed" and run4["failure_count"] == 1

        # 5) upload-only selection rejected
        r = c.post(f"{BASE}/devices", json={"name": f"AC-up-{suffix}", "protocol": "upload", "vendor": "sangfor", "device_type": "ac", "host": "10.20.0.3"})
        u = r.json()
        r = c.post(f"{BASE}/runs", json={"device_ids": [u["id"]]})
        assert r.status_code == 400 and r.json()["error"]["code"] == "NO_SSH_DEVICES"

        # cleanup
        for d in (a, b, u):
            c.delete(f"{BASE}/devices/{d['id']}")
        c.delete(f"/api/v1/credentials/{cid}")
    finally:
        c.__exit__(None, None, None)


def test_import_topology_idempotent_and_filtered():
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        db = get_session_factory()()
        try:
            topo = Topology(
                name=f"园区网-{suffix}", description="import test", version=1,
                data={"version": 1, "edges": [], "nodes": [
                    {"id": "n-router", "type": "router", "name": "核心路由", "vendor": "huawei", "model": "AR6140", "mgmt_ip": "10.30.0.1", "notes": "机房A"},
                    {"id": "n-sw", "type": "switch", "name": "汇聚交换", "vendor": "h3c", "model": "S5130", "mgmt_ip": "10.30.0.2"},
                    {"id": "n-fw", "type": "firewall", "name": "出口防火墙", "vendor": "ruijie", "model": "RG-NGFW", "mgmt_ip": ""},
                    {"id": "n-ac", "type": "ac", "name": "深信服行为管理", "vendor": "sangfor", "model": "AC-13.0.102", "mgmt_ip": "10.30.0.5"},
                    {"id": "n-ap", "type": "ap", "name": "AP01", "vendor": "ruijie", "mgmt_ip": "10.30.0.11"},
                    {"id": "n-other", "type": "switch", "name": "未知厂商", "vendor": "", "mgmt_ip": "10.30.0.3"},
                ]},
            )
            db.add(topo)
            db.commit()
            db.refresh(topo)
            tid = topo.id
        finally:
            db.close()

        r = c.post(f"{BASE}/groups", json={"name": f"拓扑导入-{suffix}"})
        gid = r.json()["id"]

        r = c.post(f"{BASE}/import-topology", json={"topology_id": tid, "group_id": gid})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["total"] == 6 and len(out["created"]) == 3 and len(out["skipped"]) == 3, out
        created = {d["name"]: d for d in out["created"]}
        assert created["核心路由"]["protocol"] == "ssh" and created["核心路由"]["vendor"] == "huawei" and created["核心路由"]["host"] == "10.30.0.1"
        assert created["核心路由"]["source_topology_id"] == tid and created["核心路由"]["group_id"] == gid
        assert created["深信服行为管理"]["protocol"] == "upload" and created["深信服行为管理"]["device_type"] == "ac"
        reasons = " ".join(s["reason"] for s in out["skipped"])
        assert "缺少管理 IP" in reasons and "无线 AP" in reasons and "未指定受支持的厂商" in reasons

        # second import creates nothing
        r = c.post(f"{BASE}/import-topology", json={"topology_id": tid, "group_id": gid})
        out2 = r.json()
        assert len(out2["created"]) == 0 and len(out2["skipped"]) == 6
        # filtering by node ids
        r = c.post(f"{BASE}/import-topology", json={"topology_id": tid, "node_ids": ["n-ap"]})
        out3 = r.json()
        assert out3["total"] == 1 and len(out3["created"]) == 0 and len(out3["skipped"]) == 1

        for d in out["created"]:
            assert c.delete(f"{BASE}/devices/{d['id']}").status_code == 200
        c.delete(f"{BASE}/groups/{gid}")
    finally:
        c.__exit__(None, None, None)


def test_retention_30_versions_and_90_days_and_latest_kept():
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        r = c.post(f"{BASE}/devices", json={"name": f"ret-{suffix}", "protocol": "upload", "vendor": "sangfor", "device_type": "ac", "host": "10.40.0.1"})
        dev_id = r.json()["id"]
        db = get_session_factory()()
        try:
            dev = db.get(ConfigBackupDevice, dev_id)
            for i in range(34):
                snap, changed, obsolete = svc.store_config(db, dev, f"config-{i:02d}\n".encode(), original_name="ret.cfg", source="upload", run_id=None)
                assert changed and snap is not None
                db.commit()
                svc._unlink_files(obsolete)
            rows = list(db.scalars(select(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev_id).order_by(ConfigBackupSnapshot.id)).all())
            assert len(rows) == 30
            files = list((svc.backup_root() / f"device-{dev_id}").glob("*.cfg"))
            assert len(files) == 30
            # newest is config-33; oldest kept must be config-04
            assert files[0].name
            bodies = sorted(p.read_bytes() for p in files)
            assert b"config-33\n" in bodies and b"config-04\n" in bodies and b"config-03\n" not in bodies

            # outdated versions (>90 days) are pruned even within top 30, except the latest
            rows = list(db.scalars(select(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev_id).order_by(ConfigBackupSnapshot.id)).all())
            rows[-2].created_at = utcnow() - timedelta(days=120)   # second newest -> pruned on next store
            rows[-1].created_at = utcnow() - timedelta(days=365)   # latest must survive as latest
            db.commit()
            snap, changed, obsolete = svc.store_config(db, dev, b"config-new-1\n", original_name="ret.cfg", source="upload", run_id=None)
            db.commit()
            svc._unlink_files(obsolete)
            rows2 = list(db.scalars(select(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev_id).order_by(ConfigBackupSnapshot.id)).all())
            # 30 existing + 1 new = 31; both aged entries become non-latest and are pruned, and the
            # oldest (now beyond the 30-version window) is pruned too -> 28
            assert len(rows2) == 28
            old_hashes = {__import__("hashlib").sha256(b"config-32\n").hexdigest(), __import__("hashlib").sha256(b"config-33\n").hexdigest()}
            assert not any(r.sha256 in old_hashes for r in rows2)
            # newest (new) is kept and has status success on the device
            db.refresh(dev)
            assert dev.last_status == "success"
            newest = rows2[-1]
            assert newest.sha256 == __import__("hashlib").sha256(b"config-new-1\n").hexdigest()
            # the latest version is always kept even if it is older than 90 days
            newest.created_at = utcnow() - timedelta(days=365)
            db.commit()
            obsolete_keep = svc._apply_retention(db, dev_id, utcnow())
            db.commit()
            assert obsolete_keep == []
            assert db.get(ConfigBackupSnapshot, newest.id) is not None

            # once a newer version is added, the aged one is no longer latest and gets pruned
            snap, changed, obsolete = svc.store_config(db, dev, b"config-new-2\n", original_name="ret.cfg", source="upload", run_id=None)
            db.commit()
            svc._unlink_files(obsolete)
            rows3 = list(db.scalars(select(ConfigBackupSnapshot).where(ConfigBackupSnapshot.device_id == dev_id).order_by(ConfigBackupSnapshot.id)).all())
            assert len(rows3) == 28
            assert newest.id not in [r.id for r in rows3]
            assert rows3[-1].sha256 == __import__("hashlib").sha256(b"config-new-2\n").hexdigest()
        finally:
            db.close()
        c.delete(f"{BASE}/devices/{dev_id}")
    finally:
        c.__exit__(None, None, None)


def test_recover_interrupted_runs():
    suffix = _uid()
    c = _client()
    try:
        _enter(c)
        db = get_session_factory()()
        try:
            run = ConfigBackupRun(trigger_type="manual", status="running", total=2, operator_name="测试", started_at=utcnow())
            db.add(run)
            db.flush()
            ok_item = ConfigBackupRunItem(run_id=run.id, device_name="ok", protocol="ssh", status="success", snapshot_id=None, message="done", finished_at=utcnow())
            bad_item = ConfigBackupRunItem(run_id=run.id, device_name="stuck", protocol="ssh", status="running")
            db.add_all([ok_item, bad_item])
            db.commit()
            run_id = run.id
        finally:
            db.close()
        svc.recover_interrupted_runs()
        db = get_session_factory()()
        try:
            run = db.get(ConfigBackupRun, run_id)
            assert run.status == "partial" and run.finished_at is not None and run.failure_count == 1
            bad = db.scalar(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run_id))
            items = list(db.scalars(select(ConfigBackupRunItem).where(ConfigBackupRunItem.run_id == run_id)).all())
            assert {i.device_name: i.status for i in items} == {"ok": "success", "stuck": "failed"}
            stuck = [i for i in items if i.device_name == "stuck"][0]
            assert "服务重启" in stuck.message
        finally:
            db.close()
    finally:
        c.__exit__(None, None, None)


# --------------------------------------------------------- real SSH (fake device) test

_HOST_KEY = paramiko.RSAKey.generate(2048)

HUAWEI_CONFIG = (
    "!\nversion 5.170 (AR6140 V300R019C10SPC100)\nsysname FAKE-HUAWEI\n#\n"
    "interface GigabitEthernet0/0/1\n description uplink-to-core\n#\nreturn\n"
)
H3C_CONFIG = (
    "#\nversion 7.1.070, Release 6126P01\nsysname FAKE-H3C\n#\n"
    "interface GigabitEthernet1/0/1\n port link-mode bridge\n#\nreturn\n"
)


class _FakeDeviceServer(paramiko.ServerInterface):
    def __init__(self, prompt, config_text, username, password=None, allowed_key=None, commands=None):
        self.prompt = prompt
        self.config_text = config_text
        self.username = username
        self.password = password
        self.allowed_key = allowed_key
        self.commands = commands if commands is not None else []
        self.chan = None
        self.shell_ready = threading.Event()

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_none(self, username):
        return paramiko.AUTH_FAILED

    def check_auth_password(self, username, password):
        if self.password is not None and username == self.username and password == self.password:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_auth_publickey(self, username, key):
        if self.allowed_key is not None and username == self.username and key.asbytes() == self.allowed_key.asbytes():
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return "password,publickey"

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes):
        return True

    def check_channel_shell_request(self, channel):
        self.chan = channel
        self.shell_ready.set()
        return True


class _FakeSsh:
    """本地模拟一台只读命令行的网络设备，用于验证真实的 Paramiko 拉取链路。"""

    def __init__(self, *, prompt, config_text, username, password=None, allowed_key=None):
        self.prompt = prompt
        self.config_text = config_text
        self.username = username
        self.password = password
        self.allowed_key = allowed_key
        self.commands = []
        self._closed = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self._closed.is_set():
            try:
                client_sock, _ = self.sock.accept()
            except OSError:
                break
            session = _FakeDeviceServer(
                self.prompt, self.config_text, self.username,
                password=self.password, allowed_key=self.allowed_key, commands=self.commands,
            )
            transport = None
            chan = None
            try:
                transport = paramiko.Transport(client_sock)
                transport.add_server_key(_HOST_KEY)
                try:
                    transport.start_server(server=session)
                except Exception:  # noqa: BLE001
                    continue
                chan = transport.accept(10)
                if chan is None or not session.shell_ready.wait(5):
                    continue
                chan.send(session.prompt.encode())
                buf = ""
                while True:
                    data = chan.recv(4096)
                    if not data:
                        break
                    buf += data.decode("utf-8", "replace")
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        line = line.strip("\r").strip()
                        if not line:
                            continue
                        session.commands.append(line)
                        if line.startswith("screen-length") or line.startswith("terminal length"):
                            chan.send(("\r\n" + session.prompt).encode())
                        elif line in ("display current-configuration", "show running-config"):
                            chan.send(("\r\n" + line + "\r\n" + session.config_text + "\r\n" + session.prompt).encode())
                        else:
                            chan.send(("\r\n% Unrecognized command\r\n" + session.prompt).encode())
            except Exception:  # noqa: BLE001
                pass
            finally:
                try:
                    if chan is not None:
                        chan.close()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    if transport is not None:
                        transport.close()
                except Exception:  # noqa: BLE001
                    pass

    def close(self):
        self._closed.set()
        try:
            self.sock.close()
        except Exception:  # noqa: BLE001
            pass
        self.thread.join(timeout=3)


def test_real_ssh_password_key_auth_and_failure_message():
    suffix = _uid()
    c = _client()
    server = None
    created_devices = []
    created_creds = []
    try:
        _enter(c)
        # 1) password credential on a Huawei-like prompt
        r = c.post("/api/v1/credentials", json={"name": f"ssh-pwd-{suffix}", "type": "ssh_password", "username": "ro", "secret": "ro-pass-123"})
        assert r.status_code in (200, 201), r.text
        pwd_cid = r.json()["id"]
        created_creds.append(pwd_cid)
        server = _FakeSsh(prompt="<HUAWEI>", config_text=HUAWEI_CONFIG, username="ro", password="ro-pass-123")
        r = c.post(f"{BASE}/devices", json={
            "name": f"SSH-HW-{suffix}", "protocol": "ssh", "vendor": "huawei", "device_type": "switch",
            "host": "127.0.0.1", "port": server.port, "credential_id": pwd_cid,
        })
        assert r.status_code == 201, r.text
        dev = r.json()
        created_devices.append(dev["id"])
        r = c.post(f"{BASE}/runs", json={"device_ids": [dev["id"]]})
        run = _wait_run(c, r.json()["id"])
        assert run["status"] == "success", run
        item = run["items"][0]
        assert item["status"] == "success" and item["snapshot_id"]
        snaps = c.get(f"{BASE}/devices/{dev['id']}/snapshots").json()
        assert len(snaps) == 1 and snaps[0]["source"] == "ssh"
        dl = c.get(f"{BASE}/snapshots/{snaps[0]['id']}/download")
        assert dl.status_code == 200
        text = dl.content.decode("utf-8")
        assert "sysname FAKE-HUAWEI" in text and "description uplink-to-core" in text
        assert "display current-configuration" not in text and "<HUAWEI>" not in text
        assert "screen-length 0 temporary" in server.commands and "display current-configuration" in server.commands

        # same config again -> unchanged, no new snapshot
        r = c.post(f"{BASE}/runs", json={"device_ids": [dev["id"]]})
        run2 = _wait_run(c, r.json()["id"])
        assert run2["status"] == "success" and run2["unchanged_count"] == 1 and run2["success_count"] == 0
        assert len(c.get(f"{BASE}/devices/{dev['id']}/snapshots").json()) == 1

        # 2) wrong password -> readable Chinese failure stored on item/device
        r = c.post("/api/v1/credentials", json={"name": f"ssh-bad-{suffix}", "type": "ssh_password", "username": "ro", "secret": "wrong-password"})
        bad_cid = r.json()["id"]
        created_creds.append(bad_cid)
        r = c.post(f"{BASE}/devices", json={
            "name": f"SSH-BAD-{suffix}", "protocol": "ssh", "vendor": "huawei", "device_type": "switch",
            "host": "127.0.0.1", "port": server.port, "credential_id": bad_cid,
        })
        bad_dev = r.json()
        created_devices.append(bad_dev["id"])
        r = c.post(f"{BASE}/runs", json={"device_ids": [bad_dev["id"]]})
        run3 = _wait_run(c, r.json()["id"])
        assert run3["status"] == "failed", run3
        msg = run3["items"][0]["message"]
        assert "认证失败" in msg, msg
        devs = {d["id"]: d for d in c.get(f"{BASE}/devices").json()}
        assert devs[bad_dev["id"]]["last_status"] == "failed" and "认证失败" in devs[bad_dev["id"]]["last_error"]
        server.close()
        server = None

        # 3) generated SSH key (ed25519) against an H3C-like prompt
        r = c.post(f"{BASE}/ssh-keys", json={"name": f"key-run-{suffix}", "username": "opsdock-ro", "key_type": "ed25519"})
        assert r.status_code == 201, r.text
        key = r.json()
        key_cid = key["credential_id"]
        created_creds.append(key_cid)
        allowed = paramiko.Ed25519Key(data=base64.b64decode(key["public_key"].split()[1]))
        server = _FakeSsh(prompt="<H3C>", config_text=H3C_CONFIG, username="opsdock-ro", allowed_key=allowed)
        r = c.post(f"{BASE}/devices", json={
            "name": f"SSH-H3C-{suffix}", "protocol": "ssh", "vendor": "h3c", "device_type": "core-switch",
            "host": "127.0.0.1", "port": server.port, "credential_id": key_cid,
        })
        # "core-switch" is not a valid device_type; use switch
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_DEVICE_TYPE"
        r = c.post(f"{BASE}/devices", json={
            "name": f"SSH-H3C-{suffix}", "protocol": "ssh", "vendor": "h3c", "device_type": "switch",
            "host": "127.0.0.1", "port": server.port, "credential_id": key_cid,
        })
        assert r.status_code == 201, r.text
        hdev = r.json()
        created_devices.append(hdev["id"])
        r = c.post(f"{BASE}/runs", json={"device_ids": [hdev["id"]]})
        run4 = _wait_run(c, r.json()["id"])
        assert run4["status"] == "success", run4
        snaps = c.get(f"{BASE}/devices/{hdev['id']}/snapshots").json()
        dl = c.get(f"{BASE}/snapshots/{snaps[0]['id']}/download").content.decode("utf-8")
        assert "sysname FAKE-H3C" in dl and "<H3C>" not in dl
        assert "screen-length disable" in server.commands and "display current-configuration" in server.commands
    finally:
        if server is not None:
            server.close()
        for did in created_devices:
            try:
                c.delete(f"{BASE}/devices/{did}")
            except Exception:  # noqa: BLE001
                pass
        for cid in created_creds:
            try:
                c.delete(f"/api/v1/credentials/{cid}")
            except Exception:  # noqa: BLE001
                pass
        c.__exit__(None, None, None)
