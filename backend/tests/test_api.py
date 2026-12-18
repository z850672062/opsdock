import socket
import threading

from fastapi.testclient import TestClient

from app.main import app

PASSCODE = "admin12345"
NEW_PASSCODE = "newpass12345"


def _client() -> TestClient:
    return TestClient(app)


def test_health_and_uninitialized():
    with _client() as c:
        r = c.get("/api/v1/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"
        r = c.get("/api/v1/auth/status")
        assert r.status_code == 200
        assert r.json()["initialized"] is False


def test_requires_auth():
    with _client() as c:
        r = c.get("/api/v1/links")
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_init_validation_and_init():
    with _client() as c:
        r = c.post("/api/v1/auth/init", json={"passcode": "123"})
        assert r.status_code == 422
        r = c.post("/api/v1/auth/init", json={"passcode": PASSCODE})
        assert r.status_code == 200 and r.json()["username"] == "admin"
        r = c.get("/api/v1/auth/me")
        assert r.status_code == 200
        # second init rejected
        r = c.post("/api/v1/auth/init", json={"passcode": PASSCODE})
        assert r.status_code == 409


def test_categories_links_flow():
    with _client() as c:
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 200

        r = c.post("/api/v1/categories", json={"scope": "link", "name": "监控"})
        assert r.status_code == 201, r.text
        root_id = r.json()["id"]

        r = c.post("/api/v1/categories", json={"scope": "link", "name": "子分类", "parent_id": root_id})
        assert r.status_code == 201
        child_id = r.json()["id"]

        r = c.post("/api/v1/categories", json={"scope": "link", "name": "三级", "parent_id": child_id})
        assert r.status_code == 400 and r.json()["error"]["code"] == "MAX_DEPTH"

        # category from another scope rejected for link
        tool_cat = c.post("/api/v1/categories", json={"scope": "tool", "name": "工具分类"}).json()

        r = c.post(
            "/api/v1/links",
            json={
                "name": "Zabbix",
                "url": "http://10.0.0.10/zabbix",
                "url_internal": "http://10.0.0.10/zabbix",
                "url_external": "https://zabbix.example.com",
                "description": "监控平台",
                "tags": ["监控", " 监控 ", "zabbix"],
                "category_id": root_id,
                "is_pinned": True,
            },
        )
        assert r.status_code == 201, r.text
        link = r.json()
        link_id = link["id"]
        assert link["tags"] == ["监控", "zabbix"]
        assert link["status"] == "unknown"

        # invalid url & wrong category scope
        assert c.post("/api/v1/links", json={"name": "x", "url": "ftp://x"}).status_code == 422
        r = c.post("/api/v1/links", json={"name": "x", "url": "http://x.example", "category_id": tool_cat["id"]})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CATEGORY"

        r = c.get("/api/v1/links", params={"kind": "portal", "q": "zabbix"})
        assert r.status_code == 200 and any(l["id"] == link_id for l in r.json())
        r = c.get("/api/v1/links", params={"tag": "监控"})
        assert any(l["id"] == link_id for l in r.json())

        r = c.patch(f"/api/v1/links/{link_id}", json={"name": "Zabbix 监控", "description": "已更新"})
        assert r.status_code == 200 and r.json()["name"] == "Zabbix 监控"

        r = c.post(f"/api/v1/links/{link_id}/click")
        assert r.status_code == 200
        r = c.get(f"/api/v1/links/{link_id}")
        assert r.json()["click_count"] == 1 and r.json()["last_accessed_at"] is not None

        # export
        r = c.get("/api/v1/links/export")
        assert r.status_code == 200
        exported = r.json()
        assert exported["app"] == "OpsDock" and len(exported["links"]) >= 1
        assert "attachment" in r.headers.get("content-disposition", "")

        # import merge: existing skipped + new created
        payload = {
            "categories": exported["categories"],
            "links": exported["links"]
            + [{"kind": "portal", "name": "Grafana", "url": "http://10.0.0.11:3000", "category_id": root_id}],
        }
        r = c.post("/api/v1/links/import/json", json={"data": payload, "mode": "merge"})
        assert r.status_code == 200
        data = r.json()
        assert data["links_created"] == 1 and data["links_skipped"] >= 1

        # reorder
        links = c.get("/api/v1/links", params={"kind": "portal"}).json()
        items = [{"id": l["id"], "sort_order": i} for i, l in enumerate(reversed(links))]
        r = c.post("/api/v1/links/reorder", json={"items": items})
        assert r.status_code == 200 and r.json()["updated"] == len(items)

        # delete category moves links to uncategorized
        r = c.delete(f"/api/v1/categories/{root_id}")
        assert r.status_code == 400 and r.json()["error"]["code"] == "HAS_CHILDREN"
        assert c.delete(f"/api/v1/categories/{child_id}").status_code == 200
        assert c.delete(f"/api/v1/categories/{root_id}").status_code == 200
        moved = c.get(f"/api/v1/links/{link_id}").json()
        assert moved["category_id"] is None


def test_bookmarks_import():
    html = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
  <DT><H3>书签栏</H3>
  <DL><p>
    <DT><A HREF="https://prometheus.example.com">Prometheus &amp; Alertmanager</A>
    <DT><H3>云平台</H3>
    <DL><p>
      <DT><A HREF="https://console.example.com">云控制台</A>
      <DT><A HREF="javascript:void(0)">忽略我</A>
    </DL><p>
  </DL><p>
  <DT><H3>其他书签</H3>
  <DL><p>
    <DT><A HREF="https://grafana.example.com">Grafana</A>
    <DT><A HREF="https://prometheus.example.com">重复</A>
  </DL><p>
</DL><p>"""
    with _client() as c:
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 200
        files = {"file": ("bookmarks.html", html.encode("utf-8"), "text/html")}
        r = c.post("/api/v1/links/import/bookmarks/preview", files=files)
        assert r.status_code == 200, r.text
        preview = r.json()
        assert preview["total"] == 3  # duplicate & javascript removed
        folders = {i["title"]: i["folder"] for i in preview["items"]}
        assert folders["云控制台"] == "云平台"
        assert folders["Grafana"] == ""
        assert all(i["exists"] is False for i in preview["items"])
        r = c.post(
            "/api/v1/links/import/bookmarks",
            files={"file": ("bookmarks.html", html.encode("utf-8"), "text/html")},
            data={"selected": "all", "mode": "folders"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["links_created"] == 3
        r = c.post("/api/v1/links/import/bookmarks/preview", files=files)
        assert all(i["exists"] is True for i in r.json()["items"])
        cats = c.get("/api/v1/categories", params={"scope": "link"}).json()
        assert any(cat["name"] == "云平台" for cat in cats)
        # import again -> skipped
        r = c.post(
            "/api/v1/links/import/bookmarks",
            files={"file": ("bookmarks.html", html.encode("utf-8"), "text/html")},
            data={"selected": "all", "mode": "folders"},
        )
        assert r.json()["links_created"] == 0 and r.json()["links_skipped"] == 3


def test_settings_and_tools():
    with _client() as c:
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 200
        r = c.get("/api/v1/settings")
        assert r.status_code == 200 and r.json()["site_name"] == "OpsDock"
        r = c.patch("/api/v1/settings", json={"site_name": "我的运维台", "theme": "dark"})
        assert r.status_code == 200 and r.json()["site_name"] == "我的运维台"
        assert c.patch("/api/v1/settings", json={"timezone": "Mars/Olympus"}).status_code == 400

        # tcp check against a local listening socket
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def _accept_one():
            try:
                srv.settimeout(3)
                conn, _ = srv.accept()
                conn.close()
            except OSError:
                pass

        t = threading.Thread(target=_accept_one, daemon=True)
        t.start()
        r = c.post("/api/v1/tools/tcp-check", json={"host": "127.0.0.1", "port": port, "timeout": 2})
        assert r.status_code == 200 and r.json()["ok"] is True
        srv.close()
        r = c.post("/api/v1/tools/tcp-check", json={"host": "127.0.0.1", "port": port, "timeout": 1})
        assert r.status_code == 200 and r.json()["ok"] is False

        # http-head validation rejects non-http url
        r = c.post("/api/v1/tools/http-head", json={"url": "not-a-url"})
        assert r.status_code == 422


def test_audit_logs_and_backup():
    with _client() as c:
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 200
        r = c.get("/api/v1/audit-logs", params={"action": "link.create"})
        assert r.status_code == 200 and r.json()["total"] >= 1
        r = c.get("/api/v1/system/info")
        assert r.status_code == 200 and r.json()["version"]
        r = c.get("/api/v1/system/backup")
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/zip")


def test_change_passcode_and_bruteforce():
    with _client() as c:
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 200
        r = c.post("/api/v1/auth/change-passcode", json={"old_passcode": "wrong", "new_passcode": NEW_PASSCODE})
        assert r.status_code == 400
        r = c.post("/api/v1/auth/change-passcode", json={"old_passcode": PASSCODE, "new_passcode": NEW_PASSCODE})
        assert r.status_code == 200
        # old session still valid (cookie refreshed) and old passcode rejected
        assert c.get("/api/v1/auth/me").status_code == 200
        c.post("/api/v1/auth/logout")
        assert c.post("/api/v1/auth/login", json={"passcode": PASSCODE}).status_code == 401
        # 4 more failures -> total 5 -> next is throttled
        for _ in range(4):
            assert c.post("/api/v1/auth/login", json={"passcode": "badpass"}).status_code == 401
        assert c.post("/api/v1/auth/login", json={"passcode": NEW_PASSCODE}).status_code == 429
