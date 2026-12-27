import contextlib
import io
import zipfile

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


def test_launchpad_presets_and_crud():
    with _client() as c:
        tools = c.get("/api/v1/launchpad/tools").json()
        names = [t["name"] for t in tools]
        assert "CrystalDiskInfo" in names and "Wireshark" in names and "AIDA64 Extreme" in names

        # validation
        r = c.post("/api/v1/launchpad/tools", json={"name": "无路径", "target_type": "exe", "path": ""})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_TOOL"
        r = c.post("/api/v1/launchpad/tools", json={"name": "坏URL", "target_type": "url", "path": "ftp://x"})
        assert r.status_code == 400

        # create exe tool (pinned)
        r = c.post("/api/v1/launchpad/tools", json={
            "name": "我的AI小工具", "category": "自研工具", "icon": "🤖", "target_type": "exe",
            "path": r"D:\tools\my-ai.exe", "args": "--mode fast", "run_as_admin": True, "pinned": True,
        })
        assert r.status_code == 201, r.text
        tool = r.json()
        assert tool["pinned"] is True and tool["args"] == "--mode fast" and tool["launch_count"] == 0
        first = c.get("/api/v1/launchpad/tools").json()[0]
        assert first["id"] == tool["id"]

        # update
        r = c.patch(f"/api/v1/launchpad/tools/{tool['id']}", json={
            "args": "-v", "pinned": False, "target_type": "folder", "path": r"D:\tools",
        })
        assert r.status_code == 200 and r.json()["path"] == r"D:\tools" and r.json()["args"] == "-v"
        r = c.patch(f"/api/v1/launchpad/tools/{tool['id']}", json={"path": ""})
        assert r.status_code == 400

        # report launched
        r = c.post(f"/api/v1/launchpad/tools/{tool['id']}/launched", json={"ok": True, "message": "已启动"})
        assert r.status_code == 200 and r.json()["launch_count"] == 1
        r = c.post(f"/api/v1/launchpad/tools/{tool['id']}/launched", json={"ok": False, "message": "找不到程序"})
        assert r.status_code == 200 and r.json()["launch_count"] == 1
        audits = c.get("/api/v1/audit-logs", params={"action": "launchpad.launch"}).json()
        assert audits["total"] >= 2

        # url tool
        r = c.post("/api/v1/launchpad/tools", json={
            "name": "在线子网计算", "target_type": "url", "path": "https://example.com/subnet",
        })
        assert r.status_code == 201
        url_tool = r.json()

        # seed-presets adds only missing ones
        r = c.post("/api/v1/launchpad/tools/seed-presets")
        assert r.status_code == 200 and r.json()["added"] == 0

        # delete
        assert c.delete(f"/api/v1/launchpad/tools/{tool['id']}").status_code == 200
        assert c.delete(f"/api/v1/launchpad/tools/{url_tool['id']}").status_code == 200
        assert c.delete("/api/v1/launchpad/tools/999999").status_code == 404


def test_launchpad_agent_config_and_download():
    with _client() as c:
        cfg = c.get("/api/v1/launchpad/agent-config").json()
        assert cfg["port"] == 18765 and cfg["helper_base"] == "http://127.0.0.1:18765"
        assert len(cfg["token"]) >= 20
        assert c.get("/api/v1/launchpad/agent-config").json()["token"] == cfg["token"]

        r = c.get("/api/v1/launchpad/agent/download")
        assert r.status_code == 200 and "zip" in r.headers.get("content-type", "")
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = set(zf.namelist())
        assert {"opsdock-launcher.ps1", "install-launcher.ps1", "uninstall-launcher.ps1", "README.txt"} <= names
        content = zf.read("opsdock-launcher.ps1").decode("utf-8")
        assert "TcpListener" in content and "Start-Process" in content and "X-OpsDock-Token" in content

        rotated = c.post("/api/v1/launchpad/agent-config/rotate").json()
        assert rotated["token"] != cfg["token"]
        assert c.get("/api/v1/launchpad/agent-config").json()["token"] == rotated["token"]
