import contextlib

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import auth as auth_router
from app.services import command_render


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


def test_filter_helpers():
    assert command_render.expand_ports("GE0/0/1-4,6") == ["GE0/0/1", "GE0/0/2", "GE0/0/3", "GE0/0/4", "GE0/0/6"]
    assert command_render.expand_ports("Gi0/1-2, Gi0/2") == ["Gi0/1", "Gi0/2"]
    with pytest.raises(ValueError):
        command_render.expand_ports("GE0/0/4-2")
    with pytest.raises(ValueError):
        command_render.expand_ports("not a port!")
    assert command_render.expand_vlans("10,20,30-32") == [10, 20, 30, 31, 32]
    assert command_render.vlan_space("10,20,30-32") == "10 20 30 to 32"
    assert command_render.vlan_csv("10,20,30-32") == "10,20,30-32"
    assert command_render.netmask(24) == "255.255.255.0"
    assert command_render.netmask(0) == "0.0.0.0"
    assert command_render.netmask(32) == "255.255.255.255"
    with pytest.raises(ValueError):
        command_render.expand_vlans("5000")
    with pytest.raises(ValueError):
        command_render.netmask(33)


def test_builtin_templates_and_examples():
    with _client() as c:
        r = c.get("/api/v1/command-templates", params={"include_disabled": "true"})
        assert r.status_code == 200, r.text
        templates = r.json()
        builtin = [t for t in templates if t["is_builtin"]]
        assert len(builtin) >= 36, len(builtin)
        vendors = {t["vendor"] for t in builtin}
        assert vendors == {"huawei", "h3c", "cisco", "ruijie"}
        for t in builtin:
            assert t["examples"], f"{t['slug']} has no examples"
            assert t["enabled"] is True
            for ex in t["examples"]:
                rr = c.post(f"/api/v1/command-templates/{t['id']}/render", json={"params": ex.get("params", {})})
                assert rr.status_code == 200, f"{t['slug']}: {rr.text}"
                data = rr.json()
                for needle in ex.get("expected", []):
                    assert needle in data["annotated"], f"{t['slug']} missing {needle!r} in:\n{data['annotated']}"
                assert data["clean"].strip(), f"{t['slug']} clean output empty"
                for line in data["clean"].splitlines():
                    assert not line.lstrip().startswith("#"), f"{t['slug']} comment leaked into clean: {line!r}"
        # default list hides disabled; all enabled now
        c.delete("/api/v1/command-history")


def test_search_and_filters():
    with _client() as c:
        r = c.get("/api/v1/command-templates", params={"q": "vlan划分"})
        assert r.status_code == 200 and len(r.json()) >= 4
        r = c.get("/api/v1/command-templates", params={"vendor": "huawei"})
        assert {t["vendor"] for t in r.json()} == {"huawei"}
        r = c.get("/api/v1/command-templates", params={"q": "trunk"})
        assert len(r.json()) >= 4
        r = c.get("/api/v1/command-templates", params={"category": "routing"})
        assert len(r.json()) >= 4 and all(t["category"] == "routing" for t in r.json())


def test_render_validation_errors():
    with _client() as c:
        hw = {t["slug"]: t for t in c.get("/api/v1/command-templates").json()}["huawei-vlan-create"]
        r = c.post(f"/api/v1/command-templates/{hw['id']}/render", json={"params": {"vlan_ids": "5000", "name_prefix": "VLAN"}})
        assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_PARAMS"
        r = c.post(f"/api/v1/command-templates/{hw['id']}/render", json={"params": {"vlan_ids": "abc", "name_prefix": "VLAN"}})
        assert r.status_code == 400
        r = c.post(f"/api/v1/command-templates/{hw['id']}/render", json={"params": {"vlan_ids": "10", "name_prefix": "bad name!"}})
        assert r.status_code == 400
        acc = {t["slug"]: t for t in c.get("/api/v1/command-templates").json()}["cisco-access"]
        r = c.post(f"/api/v1/command-templates/{acc['id']}/render", json={"params": {"ports": "??", "vlan_id": 10}})
        assert r.status_code == 400
        route = {t["slug"]: t for t in c.get("/api/v1/command-templates").json()}["huawei-static-route"]
        r = c.post(f"/api/v1/command-templates/{route['id']}/render", json={"params": {"dest": "999.1.1.1", "prefix": 24, "next_hop": "192.168.1.1"}})
        assert r.status_code == 400
        r = c.post(f"/api/v1/command-templates/{route['id']}/render", json={"params": {"dest": "10.0.0.0", "prefix": 99, "next_hop": "192.168.1.1"}})
        assert r.status_code == 400


def test_custom_template_crud_clone_and_readonly():
    with _client() as c:
        existing = c.get("/api/v1/command-templates").json()
        hw = {t["slug"]: t for t in existing}["huawei-access"]
        payload = {
            "slug": "test-custom-hostname",
            "name": "修改主机名（测试）",
            "vendor": "huawei",
            "platform": "VRP",
            "category": "ops",
            "keywords": ["主机名", "sysname"],
            "description": "自定义模板测试",
            "params": [
                {"key": "host", "label": "主机名", "type": "text", "required": True, "pattern": "^[A-Za-z0-9-]{1,32}$",
                 "pattern_message": "主机名只能包含字母、数字、连字符"}
            ],
            "body": "# 修改设备主机名\nsysname {{ host }}\n",
            "risk_level": "low",
        }
        r = c.post("/api/v1/command-templates", json=payload)
        assert r.status_code == 201, r.text
        tpl = r.json()
        assert tpl["is_builtin"] is False and tpl["slug"] == "test-custom-hostname"

        # duplicate slug
        assert c.post("/api/v1/command-templates", json=payload).status_code == 409
        # invalid jinja body
        bad = dict(payload, slug="test-bad-jinja", body="{% for x in %}")
        assert c.post("/api/v1/command-templates", json=bad).status_code == 400

        # render custom
        r = c.post(f"/api/v1/command-templates/{tpl['id']}/render", json={"params": {"host": "SW-Core-01"}})
        assert r.status_code == 200 and "sysname SW-Core-01" in r.json()["clean"]
        assert "#" not in r.json()["clean"]
        r = c.post(f"/api/v1/command-templates/{tpl['id']}/render", json={"params": {"host": "bad host!"}})
        assert r.status_code == 400

        # patch custom
        r = c.patch(f"/api/v1/command-templates/{tpl['id']}", json={"name": "修改主机名 v2", "enabled": False})
        assert r.status_code == 200 and r.json()["name"] == "修改主机名 v2" and r.json()["enabled"] is False
        assert tpl["id"] not in {t["id"] for t in c.get("/api/v1/command-templates").json()}
        assert tpl["id"] in {t["id"] for t in c.get("/api/v1/command-templates", params={"include_disabled": "true"}).json()}
        r = c.post(f"/api/v1/command-templates/{tpl['id']}/render", json={"params": {"host": "x"}})
        assert r.status_code == 400 and r.json()["error"]["code"] == "TEMPLATE_DISABLED"

        # builtin readonly
        r = c.patch(f"/api/v1/command-templates/{hw['id']}", json={"name": "改内置"})
        assert r.status_code == 400 and r.json()["error"]["code"] == "BUILTIN_READONLY"
        r = c.patch(f"/api/v1/command-templates/{hw['id']}", json={"enabled": False})
        assert r.status_code == 200 and r.json()["enabled"] is False
        r = c.patch(f"/api/v1/command-templates/{hw['id']}", json={"enabled": True})
        assert r.status_code == 200 and r.json()["enabled"] is True
        assert c.delete(f"/api/v1/command-templates/{hw['id']}").status_code == 400

        # clone builtin
        r = c.post(f"/api/v1/command-templates/{hw['id']}/clone")
        assert r.status_code == 201, r.text
        clone = r.json()
        assert clone["is_builtin"] is False and clone["name"].endswith("（副本）") and clone["slug"].startswith("custom-")
        # clone editable, original untouched
        r = c.patch(f"/api/v1/command-templates/{clone['id']}", json={"name": "我的 Access 模板"})
        assert r.status_code == 200 and r.json()["name"] == "我的 Access 模板"
        assert c.delete(f"/api/v1/command-templates/{clone['id']}").status_code == 200
        assert c.delete(f"/api/v1/command-templates/{tpl['id']}").status_code == 200


def test_export_and_import_templates():
    with _client() as c:
        # create one custom template for export
        payload = {
            "slug": "test-export-tpl", "name": "导出测试模板", "vendor": "cisco", "category": "ops",
            "params": [], "body": "# 保存配置\nwrite memory\n",
        }
        r = c.post("/api/v1/command-templates", json=payload)
        assert r.status_code == 201, r.text
        exported_id = r.json()["id"]

        r = c.get("/api/v1/command-templates/export", params={"scope": "custom"})
        assert r.status_code == 200
        data = r.json()
        assert data["kind"] == "command-templates"
        assert any(t["slug"] == "test-export-tpl" for t in data["templates"])
        assert all("body" in t for t in data["templates"])

        # import a new template via JSON body
        new_tpl = {
            "slug": "test-imported-tpl", "name": "导入测试模板", "vendor": "huawei", "category": "ops",
            "params": [], "body": "# 显示版本\ndisplay version\n",
        }
        r = c.post("/api/v1/command-templates/import", json={"data": {"templates": [new_tpl]}, "mode": "skip"})
        assert r.status_code == 200 and r.json()["created"] == 1
        r = c.post("/api/v1/command-templates/import", json={"data": {"templates": [new_tpl]}, "mode": "skip"})
        assert r.status_code == 200 and r.json()["skipped"] == 1
        # overwrite mode updates custom
        updated = dict(new_tpl, name="导入测试模板 v2")
        r = c.post("/api/v1/command-templates/import", json={"data": [updated], "mode": "overwrite"})
        assert r.status_code == 200 and r.json()["updated"] == 1
        names = {t["slug"]: t["name"] for t in c.get("/api/v1/command-templates", params={"include_disabled": "true"}).json()}
        assert names["test-imported-tpl"] == "导入测试模板 v2"

        # import-file with YAML
        yaml_text = """
templates:
  - slug: test-imported-yaml
    name: YAML 导入模板
    vendor: h3c
    platform: Comware V7
    category: ops
    keywords: [test]
    description: from yaml
    params: []
    body: |
      # 保存
      save force
    risk_level: low
    examples: []
"""
        r = c.post(
            "/api/v1/command-templates/import-file",
            files={"file": ("tpl.yaml", yaml_text.encode("utf-8"), "application/x-yaml")},
            data={"mode": "skip"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["created"] == 1
        # builtin cannot be overwritten by import
        r = c.post("/api/v1/command-templates/import", json={"data": [{"slug": "huawei-access", "name": "hack", "vendor": "huawei", "body": "x"}], "mode": "overwrite"})
        assert r.status_code == 200 and r.json()["updated"] == 0 and r.json()["skipped"] == 1

        # cleanup
        for t in c.get("/api/v1/command-templates", params={"include_disabled": "true"}).json():
            if t["slug"] in ("test-export-tpl", "test-imported-tpl", "test-imported-yaml"):
                c.delete(f"/api/v1/command-templates/{t['id']}")
        assert exported_id > 0


def test_command_history():
    with _client() as c:
        hw = {t["slug"]: t for t in c.get("/api/v1/command-templates").json()}["huawei-trunk"]
        r = c.post(f"/api/v1/command-templates/{hw['id']}/render", json={"params": {"ports": "GE0/0/1", "vlans": "10,20,30-32", "native_vlan": 1}})
        assert r.status_code == 200
        r = c.get("/api/v1/command-history", params={"limit": 5})
        assert r.status_code == 200
        items = r.json()
        assert len(items) >= 1
        first = items[0]
        assert first["template_id"] == hw["id"] and first["template_name"] == hw["name"]
        assert first["params"]["ports"] == "GE0/0/1" and "port trunk allow-pass vlan 10 20 30 to 32" in first["output"]
        assert c.delete("/api/v1/command-history").status_code == 200
        assert c.get("/api/v1/command-history").json() == []
