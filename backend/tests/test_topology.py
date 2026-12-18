import contextlib

from fastapi.testclient import TestClient

from app.main import app
from app.routers import auth as auth_router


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


SAMPLE_DATA = {
    "version": 1,
    "nodes": [
        {"id": "n1", "type": "router", "name": "R1", "vendor": "huawei", "model": "AR2220", "mgmt_ip": "10.0.0.1", "x": 100, "y": 100},
        {"id": "n2", "type": "switch", "name": "SW1", "vendor": "huawei", "mgmt_ip": "10.0.0.2", "x": 320, "y": 100, "tags": ["核心"]},
        {"id": "n3", "type": "server", "name": "DB", "x": 540, "y": 100},
    ],
    "edges": [
        {"id": "e1", "source": "n1", "target": "n2", "source_port": "GE0/0/1", "target_port": "GE0/0/24", "label": "上联"},
        {"id": "e2", "source": "n2", "target": "n3", "source_port": "GE0/0/1", "target_port": "eth0"},
    ],
}


def test_topology_crud_and_optimistic_lock():
    with _client() as c:
        r = c.post("/api/v1/topologies", json={"name": "测试拓扑", "description": "desc"})
        assert r.status_code == 201, r.text
        topo = r.json()
        tid = topo["id"]
        assert topo["version"] == 1 and topo["data"]["nodes"] == []

        r = c.get("/api/v1/topologies")
        assert any(t["id"] == tid for t in r.json())

        # update without version -> 400
        r = c.patch(f"/api/v1/topologies/{tid}", json={"data": SAMPLE_DATA})
        assert r.status_code == 400 and r.json()["error"]["code"] == "VERSION_REQUIRED"

        # update with correct version -> version increments
        r = c.patch(f"/api/v1/topologies/{tid}", json={"data": SAMPLE_DATA, "version": 1, "name": "测试拓扑 v2"})
        assert r.status_code == 200, r.text
        updated = r.json()
        assert updated["version"] == 2 and updated["name"] == "测试拓扑 v2"
        assert len(updated["data"]["nodes"]) == 3 and len(updated["data"]["edges"]) == 2

        # stale version -> 409
        r = c.patch(f"/api/v1/topologies/{tid}", json={"data": SAMPLE_DATA, "version": 1})
        assert r.status_code == 409 and r.json()["error"]["code"] == "VERSION_CONFLICT"
        assert c.get(f"/api/v1/topologies/{tid}").json()["version"] == 2

        # only rename does not bump version
        r = c.patch(f"/api/v1/topologies/{tid}", json={"name": "仅改名"})
        assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["name"] == "仅改名"

        # duplicate
        r = c.post(f"/api/v1/topologies/{tid}/duplicate")
        assert r.status_code == 201
        copy = r.json()
        assert copy["id"] != tid and copy["name"].endswith("（副本）") and copy["version"] == 1
        assert len(copy["data"]["nodes"]) == 3

        # export + import
        r = c.get(f"/api/v1/topologies/{tid}/export")
        assert r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "")
        exported = r.json()
        assert exported["kind"] == "topology" and len(exported["topology"]["data"]["nodes"]) == 3

        r = c.post("/api/v1/topologies/import", json={"data": exported})
        assert r.status_code == 201, r.text
        imported = r.json()
        assert imported["name"] == "仅改名" and len(imported["data"]["nodes"]) == 3

        # import raw data (no wrapper) + validation error
        r = c.post("/api/v1/topologies/import", json={"data": {"name": "裸数据", "nodes": SAMPLE_DATA["nodes"], "edges": SAMPLE_DATA["edges"]}})
        assert r.status_code == 201 and len(r.json()["data"]["edges"]) == 2
        bad = {"nodes": [{"id": "a"}], "edges": [{"id": "e", "source": "a", "target": "missing"}]}
        r = c.post("/api/v1/topologies/import", json={"data": bad})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_IMPORT"
        assert c.post("/api/v1/topologies/import", json={"data": "nope"}).status_code == 400

        # validation on patch
        bad_patch = {"version": 2, "data": {"nodes": [{"id": "a"}, {"id": "a"}], "edges": []}}
        assert c.patch(f"/api/v1/topologies/{tid}", json=bad_patch).status_code == 422

        # delete
        assert c.delete(f"/api/v1/topologies/{copy['id']}").status_code == 200
        assert c.get(f"/api/v1/topologies/{copy['id']}").status_code == 404
        for t in c.get("/api/v1/topologies").json():
            c.delete(f"/api/v1/topologies/{t['id']}")
