import contextlib
import http.server
import socket
import threading
import time

from fastapi.testclient import TestClient

from app.main import app
from app.routers import auth as auth_router
from app.services import crypto, inspection


@contextlib.contextmanager
def _client():
    auth_router._failures.clear()
    with TestClient(app) as c:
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
        yield c


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass

    def do_GET(self):  # noqa: N802
        routes = {
            "/": (200, "ok page hello-opsdock"),
            "/404": (404, "not found"),
            "/500": (500, "server error"),
        }
        code, body = routes.get(self.path, (404, "missing"))
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _wait_run(c: TestClient, run_id: int, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    data = None
    while time.time() < deadline:
        r = c.get(f"/api/v1/inspection/runs/{run_id}")
        assert r.status_code == 200, r.text
        data = r.json()
        if data["status"] != "running":
            return data
        time.sleep(0.15)
    raise AssertionError(f"run {run_id} did not finish in {timeout}s: {data}")


def test_crypto_roundtrip():
    token = crypto.encrypt_text("S3cret!密码")
    assert token.startswith(crypto.PREFIX) and "S3cret" not in token
    assert crypto.decrypt_text(token) == "S3cret!密码"
    assert crypto.encrypt_text("") == ""
    assert crypto.decrypt_text("") == ""
    assert crypto.decrypt_text("garbage") == ""


def test_parsers():
    # CPU: 25%
    l1 = "cpu  100 0 100 800 0 0 0 0 0 0"
    l2 = "cpu  200 0 200 1400 0 0 0 0 0 0"
    assert inspection.parse_cpu_from_stat(l1, l2) == 25.0
    # memory
    new_free = (
        "               total        used        free      shared  buff/cache   available\n"
        "Mem:           16000        4000        2000         100         500        9000\n"
    )
    assert inspection.parse_free_memory(new_free) == (16000.0, 9000.0)
    old_free = (
        "             total       used       free     shared    buffers     cached\n"
        "Mem:          8000       2000       1000        100        500        400\n"
    )
    assert inspection.parse_free_memory(old_free) == (8000.0, 1900.0)
    # df
    df_text = (
        "Filesystem     1024-blocks      Used Available Capacity Mounted on\n"
        "/dev/sda1         104857600  47185920  52428800      48% /\n"
        "tmpfs               1048576     10240   1038336       1% /run\n"
        "/dev/sdb1         209715200 188743680  20971520      90% /data\n"
    )
    mounts = inspection.parse_df(df_text)
    assert [m["mount"] for m in mounts] == ["/", "/data"]
    assert mounts[1]["used_pct"] == 90.0
    # interface brief
    hw = (
        "Interface                   PHY   Protocol  InUti OutUti   inErrors  outErrors\n"
        "GigabitEthernet0/0/1        up    up           0%     0%          0          0\n"
        "GigabitEthernet0/0/2        down  down         0%     0%          0          0\n"
        "GigabitEthernet0/0/3        *down down         0%     0%          0          0\n"
    )
    assert inspection.parse_iface_brief("huawei", hw) == (1, ["GigabitEthernet0/0/2"], 1)
    cisco = (
        "Interface              IP-Address      OK? Method Status                Protocol\n"
        "GigabitEthernet0/1     10.0.0.1        YES NVRAM  up                    up\n"
        "GigabitEthernet0/2     unassigned      YES unset  down                  down\n"
        "GigabitEthernet0/3     unassigned      YES unset  administratively down down\n"
    )
    assert inspection.parse_iface_brief("cisco", cisco) == (1, ["GigabitEthernet0/2"], 1)
    # cisco memory
    used = {"1.3.6.1.4.1.9.9.48.1.1.1.5.1": "300", "1.3.6.1.4.1.9.9.48.1.1.1.5.2": "100"}
    free = {"1.3.6.1.4.1.9.9.48.1.1.1.6.1": "700", "1.3.6.1.4.1.9.9.48.1.1.1.6.2": "100"}
    assert inspection.cisco_mem_percent(used, free) == 50.0


def test_compute_rate_checks():
    interfaces = [
        {"idx": "1", "name": "GE0/0/1", "oper_up": True, "speed_mbps": 1000},
        {"idx": "2", "name": "GE0/0/2", "oper_up": True, "speed_mbps": 1000},
        {"idx": "3", "name": "GE0/0/3", "oper_up": False, "speed_mbps": 1000},
    ]

    def base(in1, out1, err2):
        s = {
            "in": {"x.6.1": str(in1), "x.6.2": "0"},
            "out": {"x.10.1": str(out1), "x.10.2": "0"},
            "in_err": {"x.14.1": "0", "x.14.2": str(err2)},
            "out_err": {"x.20.1": "0", "x.20.2": "0"},
            "in_disc": {"x.13.1": "0", "x.13.2": "0"},
            "out_disc": {"x.19.1": "0", "x.19.2": "0"},
        }
        return s

    s1 = base(1_000_000, 0, 0)
    s2 = base(1_000_000 + 12_500_000, 0, 250)  # +100 Mbit in 1s at 1000Mbps -> 10%
    util, err = inspection.compute_rate_checks(interfaces, s1, s2, 1.0, 100)
    assert util["max"] == 10.0
    assert util["top"][0]["name"] == "GE0/0/1"
    assert err["total_delta"] == 250.0
    assert err["warn_threshold"] == 100


def test_snmp_with_fake_client(monkeypatch):
    class FakeClient:
        calls = 0

        async def get(self, oids):
            return {
                inspection.OID_SYS_DESCR: "Huawei Versatile Routing Platform Software VRP (S5735)",
                inspection.OID_SYS_UPTIME: "12345600",
                inspection.OID_SYS_NAME: "Core-SW",
            }

        async def walk(self, prefix):
            data = {
                inspection.P_IF_DESCR: {
                    inspection.P_IF_DESCR + ".1": "GigabitEthernet0/0/1",
                    inspection.P_IF_DESCR + ".2": "GigabitEthernet0/0/2",
                },
                inspection.P_IF_ADMIN: {inspection.P_IF_ADMIN + ".1": "1", inspection.P_IF_ADMIN + ".2": "1"},
                inspection.P_IF_OPER: {inspection.P_IF_OPER + ".1": "1", inspection.P_IF_OPER + ".2": "2"},
                inspection.P_IF_HIGHSPEED: {inspection.P_IF_HIGHSPEED + ".1": "1000", inspection.P_IF_HIGHSPEED + ".2": "1000"},
                inspection.VENDOR_METRIC_OIDS["huawei"]["cpu"]: {inspection.VENDOR_METRIC_OIDS["huawei"]["cpu"] + ".1": "23"},
                inspection.VENDOR_METRIC_OIDS["huawei"]["mem"]: {inspection.VENDOR_METRIC_OIDS["huawei"]["mem"] + ".1": "45"},
                inspection.VENDOR_METRIC_OIDS["huawei"]["temp"]: {inspection.VENDOR_METRIC_OIDS["huawei"]["temp"] + ".1": "40"},
                inspection.P_IF_HC_IN: {inspection.P_IF_HC_IN + ".1": "1000", inspection.P_IF_HC_IN + ".2": "0"},
                inspection.P_IF_HC_OUT: {inspection.P_IF_HC_OUT + ".1": "1000", inspection.P_IF_HC_OUT + ".2": "0"},
                inspection.P_IF_IN_ERR: {inspection.P_IF_IN_ERR + ".1": "0", inspection.P_IF_IN_ERR + ".2": "0"},
                inspection.P_IF_OUT_ERR: {inspection.P_IF_OUT_ERR + ".1": "0", inspection.P_IF_OUT_ERR + ".2": "0"},
                inspection.P_IF_IN_DISC: {inspection.P_IF_IN_DISC + ".1": "0", inspection.P_IF_IN_DISC + ".2": "0"},
                inspection.P_IF_OUT_DISC: {inspection.P_IF_OUT_DISC + ".1": "0", inspection.P_IF_OUT_DISC + ".2": "0"},
            }
            return data.get(prefix, {})

    monkeypatch.setattr(inspection, "_make_snmp_client", lambda *a, **k: FakeClient())
    cfg = inspection.merged_config("netdev_snmp", {"sample_seconds": 0})
    results = inspection.check_netdev_snmp({"host": "10.0.0.1", "port": 161}, cfg, {"type": "snmp_v2c", "secret": "public", "extra": {}})
    by_key = {r["check_key"]: r for r in results}
    assert by_key["snmp_reach"]["status"] == "OK"
    assert by_key["snmp_reach"]["value"]["vendor"] == "huawei"
    assert by_key["interfaces"]["status"] == "WARN"  # one oper down
    assert by_key["cpu"]["status"] == "OK" and by_key["cpu"]["value"]["cpu_pct"] == 23.0
    assert by_key["mem"]["status"] == "OK" and by_key["mem"]["value"]["mem_pct"] == 45.0
    assert by_key["temp"]["status"] == "OK" and by_key["temp"]["value"]["temp_c"] == 40.0
    assert by_key["utilization"]["status"] == "OK"
    assert by_key["errors"]["status"] == "OK"

    class FailClient:
        async def get(self, oids):
            raise RuntimeError("timeout")

    monkeypatch.setattr(inspection, "_make_snmp_client", lambda *a, **k: FailClient())
    results = inspection.check_netdev_snmp({"host": "10.0.0.2", "port": 161}, cfg, {"type": "snmp_v2c", "secret": "public", "extra": {}})
    assert len(results) == 1 and results[0]["status"] == "FAIL" and results[0]["check_key"] == "snmp_reach"


def test_credentials_and_targets_crud():
    with _client() as c:
        # invalid credential payloads
        assert c.post("/api/v1/credentials", json={"name": "bad", "type": "snmp_v2c", "secret": ""}).status_code == 400
        assert c.post("/api/v1/credentials", json={"name": "bad", "type": "ssh_password", "username": "ops", "secret": ""}).status_code == 400

        r = c.post("/api/v1/credentials", json={"name": "Linux 巡检", "type": "ssh_password", "username": "ops", "secret": "S3cret!"})
        assert r.status_code == 201, r.text
        cred = r.json()
        assert cred["secret_set"] is True and "S3cret" not in r.text
        cid = cred["id"]

        r = c.post(f"/api/v1/credentials/{cid}/test")
        assert r.status_code == 200 and r.json()["ok"] is True

        # ssh_key with garbage -> format test fails gracefully
        r = c.post("/api/v1/credentials", json={"name": "密钥", "type": "ssh_key", "username": "ops", "secret": "not a key"})
        assert r.status_code == 201
        key_id = r.json()["id"]
        r = c.post(f"/api/v1/credentials/{key_id}/test")
        assert r.status_code == 200 and r.json()["ok"] is False
        assert c.delete(f"/api/v1/credentials/{key_id}").status_code == 200

        # snmp cred
        r = c.post("/api/v1/credentials", json={"name": "SNMP 只读", "type": "snmp_v2c", "secret": "public-ro"})
        assert r.status_code == 201
        snmp_id = r.json()["id"]

        # target validation
        assert c.post("/api/v1/inspection/targets", json={"name": "t", "type": "url", "host": "ftp://x"}).status_code == 400
        assert c.post("/api/v1/inspection/targets", json={"name": "t", "type": "port", "host": "127.0.0.1"}).status_code == 400
        assert c.post("/api/v1/inspection/targets", json={"name": "t", "type": "server_ssh", "host": "1.1.1.1"}).status_code == 400
        assert c.post("/api/v1/inspection/targets", json={"name": "t", "type": "server_ssh", "host": "1.1.1.1", "credential_id": snmp_id}).status_code == 400
        assert c.post("/api/v1/inspection/targets", json={"name": "t", "type": "netdev_snmp", "host": "1.1.1.1", "credential_id": cid}).status_code == 400

        r = c.post("/api/v1/inspection/targets", json={
            "name": "SSH 目标", "type": "server_ssh", "host": "10.0.0.5", "credential_id": cid, "tags": ["核心", " linux "],
        })
        assert r.status_code == 201, r.text
        tgt = r.json()
        assert tgt["port"] == 22 and tgt["tags"] == ["核心", "linux"]

        r = c.post("/api/v1/inspection/targets", json={
            "name": "SNMP 目标", "type": "netdev_snmp", "host": "10.0.0.1", "credential_id": snmp_id, "config": {"sample_seconds": 1},
        })
        assert r.status_code == 201 and r.json()["port"] == 161
        snmp_target_id = r.json()["id"]

        # patch
        r = c.patch(f"/api/v1/inspection/targets/{tgt['id']}", json={"name": "SSH 目标 v2", "config": {"cpu_warn": 75}})
        assert r.status_code == 200 and r.json()["name"] == "SSH 目标 v2" and r.json()["config"]["cpu_warn"] == 75
        r = c.patch(f"/api/v1/inspection/targets/{tgt['id']}", json={"host": "bad url only for url type is ok"})
        assert r.status_code == 200  # host for ssh accepts any non-empty string
        assert c.patch(f"/api/v1/inspection/targets/{tgt['id']}", json={"host": ""}).status_code == 400

        # filters
        assert len(c.get("/api/v1/inspection/targets", params={"type": "server_ssh"}).json()) == 1
        assert len(c.get("/api/v1/inspection/targets", params={"tag": "核心"}).json()) == 1

        # credential in use -> cannot delete
        r = c.delete(f"/api/v1/credentials/{cid}")
        assert r.status_code == 400 and r.json()["error"]["code"] == "CREDENTIAL_IN_USE"

        for tid in (tgt["id"], snmp_target_id):
            assert c.delete(f"/api/v1/inspection/targets/{tid}").status_code == 200
        assert c.delete(f"/api/v1/credentials/{cid}").status_code == 200
        assert c.delete(f"/api/v1/credentials/{snmp_id}").status_code == 200


def test_run_url_targets_and_reports():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv_sock.bind(("127.0.0.1", 0))
    srv_sock.listen(1)
    open_port = srv_sock.getsockname()[1]
    closed_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    closed_sock.bind(("127.0.0.1", 0))
    closed_port = closed_sock.getsockname()[1]
    closed_sock.close()
    try:
        with _client() as c:
            r = c.post("/api/v1/links", json={"name": "测试站点", "url": f"http://127.0.0.1:{port}/"})
            assert r.status_code == 201, r.text
            link_id = r.json()["id"]

            def mk(name, ttype, host, **kw):
                payload = {"name": name, "type": ttype, "host": host, **kw}
                rr = c.post("/api/v1/inspection/targets", json=payload)
                assert rr.status_code == 201, rr.text
                return rr.json()

            t_ok = mk("站点首页", "url", f"http://127.0.0.1:{port}/", link_id=link_id, config={"keyword": "hello-opsdock"})
            t_404 = mk("站点 404", "url", f"http://127.0.0.1:{port}/404")
            t_500 = mk("站点 500", "url", f"http://127.0.0.1:{port}/500")
            t_port_open = mk("端口开放", "port", "127.0.0.1", port=open_port)
            t_port_closed = mk("端口关闭", "port", "127.0.0.1", port=closed_port)
            assert t_404["id"] and t_500["id"] and t_port_open["id"] and t_port_closed["id"]

            # target test endpoint
            r = c.post(f"/api/v1/inspection/targets/{t_ok['id']}/test")
            assert r.status_code == 200, r.text
            keys = {x["check_key"]: x["status"] for x in r.json()["results"]}
            assert keys["http_status"] == "OK" and keys["keyword"] == "OK" and keys["latency"] == "OK"

            # run all enabled targets
            r = c.post("/api/v1/inspection/runs", json={"scope": {"type": "all"}})
            assert r.status_code == 201, r.text
            run_id = r.json()["id"]
            detail = _wait_run(c, run_id)
            assert detail["status"] == "completed"
            s = detail["summary"]
            assert s["total_targets"] == 5 and s["completed_targets"] == 5
            assert s["targets"] == {"ok": 2, "warn": 1, "fail": 2, "error": 0}, s
            assert s["checks"]["ok"] >= 6 and s["checks"]["warn"] >= 1 and s["checks"]["fail"] >= 2

            res = detail["results"]
            ok_results = [x for x in res if x["target_name"] == "站点首页"]
            assert ok_results and all(x["target_host"] == f"http://127.0.0.1:{port}/" for x in ok_results)
            assert all(x["link_id"] == link_id for x in ok_results)
            def status_of(target_name, check_key):
                hits = [x["status"] for x in res if x["target_name"] == target_name and x["check_key"] == check_key]
                assert hits, (target_name, check_key)
                return hits[0]

            assert status_of("站点首页", "http_status") == "OK"
            assert status_of("站点首页", "keyword") == "OK"
            assert status_of("站点 404", "http_status") == "WARN"
            assert status_of("站点 500", "http_status") == "FAIL"
            assert status_of("端口开放", "tcp") == "OK"
            assert status_of("端口关闭", "tcp") == "FAIL"

            # link status write-back
            link = c.get(f"/api/v1/links/{link_id}").json()
            assert link["status"] == "ok" and link["status_checked_at"] is not None

            # reports
            r = c.get(f"/api/v1/inspection/runs/{run_id}/report", params={"format": "html"})
            assert r.status_code == 200 and "text/html" in r.headers["content-type"]
            assert "OpsDock 巡检报告" in r.text and "站点首页" in r.text and "站点 500" in r.text
            r = c.get(f"/api/v1/inspection/runs/{run_id}/report", params={"format": "xlsx"})
            assert r.status_code == 200 and r.content[:2] == b"PK"
            assert "spreadsheetml" in r.headers["content-type"]
            audit = c.get("/api/v1/audit-logs", params={"action": "inspection.report_export"}).json()
            assert audit["total"] >= 2

            # scope: targets only
            r = c.post("/api/v1/inspection/runs", json={"scope": {"type": "targets", "ids": [t_ok["id"]]}})
            assert r.status_code == 201
            detail2 = _wait_run(c, r.json()["id"])
            assert detail2["summary"]["total_targets"] == 1 and detail2["summary"]["targets"]["ok"] == 1

            # invalid scopes
            assert c.post("/api/v1/inspection/runs", json={"scope": {"type": "tag", "tag": "nope"}}).status_code == 400
            assert c.post("/api/v1/inspection/runs", json={"scope": {"type": "bad"}}).status_code == 400

            for t in (t_ok, t_404, t_500, t_port_open, t_port_closed):
                c.delete(f"/api/v1/inspection/targets/{t['id']}")
            c.delete(f"/api/v1/links/{link_id}")
    finally:
        server.shutdown()
        srv_sock.close()


def test_schedules_crud():
    with _client() as c:
        assert c.post("/api/v1/inspection/schedules", json={"name": "bad", "cron": "not-a-cron"}).status_code == 400
        assert c.post("/api/v1/inspection/schedules", json={"name": "bad", "cron": "0 3 * * *", "scope": {"type": "tag"}}).status_code == 400
        r = c.post("/api/v1/inspection/schedules", json={"name": "每天凌晨巡检", "cron": "0 3 * * *", "scope": {"type": "all"}})
        assert r.status_code == 201, r.text
        s = r.json()
        assert s["enabled"] is True and s["next_run_at"] is not None and s["scope"] == {"type": "all"}
        sid = s["id"]
        assert any(x["id"] == sid for x in c.get("/api/v1/inspection/schedules").json())

        r = c.patch(f"/api/v1/inspection/schedules/{sid}", json={"enabled": False})
        assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["next_run_at"] is None
        r = c.patch(f"/api/v1/inspection/schedules/{sid}", json={"enabled": True, "cron": "30 4 * * 1-5"})
        assert r.status_code == 200 and r.json()["enabled"] is True and r.json()["next_run_at"] is not None
        assert c.patch(f"/api/v1/inspection/schedules/{sid}", json={"cron": "x y z"}).status_code == 400

        ov = c.get("/api/v1/inspection/overview").json()
        assert "targets_total" in ov and "last_run" in ov and ov["schedules_total"] >= 1

        assert c.delete(f"/api/v1/inspection/schedules/{sid}").status_code == 200
        assert all(x["id"] != sid for x in c.get("/api/v1/inspection/schedules").json())


def test_run_scope_links_inspects_nav_links():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with _client() as c:
            # isolate: remove existing portal links so "links" scope is deterministic
            for l in c.get("/api/v1/links", params={"kind": "portal"}).json():
                c.delete(f"/api/v1/links/{l['id']}")
            ok_link = c.post("/api/v1/links", json={"name": "首页平台", "url": f"http://127.0.0.1:{port}/"}).json()
            bad_link = c.post("/api/v1/links", json={"name": "404 平台", "url": f"http://127.0.0.1:{port}/404"}).json()
            assert ok_link["status"] == "unknown"

            r = c.post("/api/v1/inspection/runs", json={"scope": {"type": "links"}})
            assert r.status_code == 201, r.text
            detail = _wait_run(c, r.json()["id"])
            assert detail["status"] == "completed"
            s = detail["summary"]
            assert s["total_targets"] == 2 and s["completed_targets"] == 2
            assert s["targets"] == {"ok": 1, "warn": 1, "fail": 0, "error": 0}, s
            names = {x["target_name"] for x in detail["results"]}
            assert names == {"首页平台", "404 平台"}
            assert all(str(x.get("target_host") or "").startswith("http://127.0.0.1") for x in detail["results"])
            assert all(x.get("link_id") in (ok_link["id"], bad_link["id"]) for x in detail["results"])
            # link status write-back
            links = {l["name"]: l for l in c.get("/api/v1/links", params={"kind": "portal"}).json()}
            assert links["首页平台"]["status"] == "ok" and links["首页平台"]["status_checked_at"] is not None
            assert links["404 平台"]["status"] == "warn"
            # cleanup
            for l in c.get("/api/v1/links", params={"kind": "portal"}).json():
                c.delete(f"/api/v1/links/{l['id']}")
            # no links -> 400
            assert c.post("/api/v1/inspection/runs", json={"scope": {"type": "links"}}).status_code == 400
    finally:
        server.shutdown()


def test_url_self_signed_cert_fallback():
    import datetime as dt
    import ipaddress
    import os
    import ssl as _ssl
    import tempfile

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=60))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .sign(key, hashes.SHA256())
    )
    tmp = tempfile.mkdtemp(prefix="opsdock-tls-")
    cert_file = os.path.join(tmp, "cert.pem")
    key_file = os.path.join(tmp, "key.pem")
    with open(cert_file, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(key_file, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_file, key_file)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        results = inspection.check_url({"host": f"https://127.0.0.1:{port}/"}, inspection.merged_config("url", {}))
        by_key = {r["check_key"]: r for r in results}
        assert by_key["http_status"]["status"] == "OK", by_key
        assert by_key["ssl_trust"]["status"] == "WARN"
        assert by_key["ssl_cert"]["status"] == "OK" and by_key["ssl_cert"]["value"]["days_remaining"] >= 50
        assert by_key["ssl_cert"]["value"]["self_signed"] is True

        results2 = inspection.check_url({"host": f"https://127.0.0.1:{port}/"}, inspection.merged_config("url", {"verify_ssl": False}))
        keys2 = {r["check_key"]: r["status"] for r in results2}
        assert keys2["http_status"] == "OK" and keys2["ssl_trust"] == "OK"
    finally:
        server.shutdown()


def test_localhost_rewrite_and_fallback(monkeypatch):
    import httpx

    assert inspection._is_local_url("http://localhost:5173/dashboard")
    assert inspection._is_local_url("https://127.0.0.1:8443/")
    assert not inspection._is_local_url("http://10.0.0.5/")
    assert inspection._to_host_docker_internal("http://localhost:5173/dashboard") == "http://host.docker.internal:5173/dashboard"
    assert inspection._to_host_docker_internal("https://127.0.0.1:8443/x") == "https://host.docker.internal:8443/x"

    calls = []

    def fake_http_get(url, timeout, verify):
        calls.append(url)
        if "host.docker.internal" in url:
            return 200, url, 0, b"ok dashboard"
        raise httpx.ConnectError("[Errno 111] Connection refused")

    monkeypatch.setattr(inspection, "_http_get", fake_http_get)
    results = inspection.check_url({"host": "http://localhost:5173/"}, inspection.merged_config("url", {}))
    by_key = {r["check_key"]: r for r in results}
    assert by_key["http_status"]["status"] == "OK"
    assert by_key["http_status"]["value"]["host_rewritten"] is True
    assert "host.docker.internal" in by_key["http_status"]["message"]
    assert calls == ["http://localhost:5173/", "http://host.docker.internal:5173/"]

    calls.clear()
    results = inspection.check_url({"host": "http://10.0.0.9/"}, inspection.merged_config("url", {}))
    assert results[0]["status"] == "FAIL" and calls == ["http://10.0.0.9/"]

    # TCP port fallback for localhost
    class FakeSock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_conn(addr, timeout=None):
        if addr[0] == "localhost":
            raise ConnectionRefusedError("[Errno 111] Connection refused")
        if addr[0] == "host.docker.internal":
            return FakeSock()
        raise OSError("unexpected host")

    monkeypatch.setattr(inspection.socket, "create_connection", fake_conn)
    res = inspection.check_port({"host": "localhost", "port": 5173}, inspection.merged_config("port", {}))
    assert res[0]["status"] == "OK" and res[0]["value"]["host_rewritten"] is True
