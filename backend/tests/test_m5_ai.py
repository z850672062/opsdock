import contextlib
import http.server
import json
import threading

import pytest
from fastapi.testclient import TestClient

from app.database import get_session_factory
from app.main import app
from app.models import AiPendingAction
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


class _FakeState:
    def __init__(self):
        self.queue = []
        self.requests = []


def _start_fake_server():
    state = _FakeState()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send_json(self, obj, code=200):
            data = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path.endswith("/models"):
                self._send_json({"object": "list", "data": [{"id": "fake-model", "object": "model"}]})
            else:
                self._send_json({"error": "not found"}, 404)

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            state.requests.append(body)
            if not self.path.endswith("/chat/completions"):
                self._send_json({"error": "not found"}, 404)
                return
            item = state.queue.pop(0) if state.queue else ("json", {"choices": [{"message": {"role": "assistant", "content": "(no scripted response)"}}]})
            kind, payload = item
            if kind == "json":
                self._send_json(payload)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            for chunk in payload:
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, state


def _content_stream(*parts):
    chunks = [{"choices": [{"index": 0, "delta": {"content": p}}]} for p in parts]
    chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    return ("stream", chunks)


def _tool_call_stream(call_id, name, args):
    args_str = json.dumps(args, ensure_ascii=False)
    half = len(args_str) // 2
    chunks = [
        {"choices": [{"index": 0, "delta": {"role": "assistant", "content": None, "tool_calls": [
            {"index": 0, "id": call_id, "type": "function", "function": {"name": name, "arguments": ""}}]}}]},
        {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": args_str[:half]}}]}}]},
        {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": args_str[half:]}}]}}]},
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
    ]
    return ("stream", chunks)


def _parse_sse(text):
    events = []
    for block in text.split("\n\n"):
        ev = None
        data = None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if ev:
            events.append((ev, data))
    return events


@pytest.fixture
def fake():
    srv, state = _start_fake_server()
    yield srv, state
    srv.shutdown()


def _ensure_fake_provider(c, port):
    for p in c.get("/api/v1/ai/providers").json():
        c.delete(f"/api/v1/ai/providers/{p['id']}")
    r = c.post("/api/v1/ai/providers", json={
        "name": "Fake OpenAI", "base_url": f"http://127.0.0.1:{port}/v1",
        "api_key": "sk-test-secret", "model": "fake-model", "is_default": True,
    })
    assert r.status_code == 201, r.text
    return r.json()


def test_provider_crud_and_test(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        p = _ensure_fake_provider(c, port)
        assert p["api_key_set"] is True and "sk-test-secret" not in json.dumps(p)
        r = c.post(f"/api/v1/ai/providers/{p['id']}/test")
        assert r.status_code == 200 and r.json()["ok"] is True and "fake-model" in r.json()["models"]

        r = c.post("/api/v1/ai/providers", json={
            "name": "Second", "base_url": f"http://127.0.0.1:{port}/v1", "api_key": "k2", "model": "m2", "is_default": True,
        })
        assert r.status_code == 201
        second = r.json()
        providers = {x["id"]: x for x in c.get("/api/v1/ai/providers").json()}
        assert providers[second["id"]]["is_default"] is True and providers[p["id"]]["is_default"] is False

        r = c.patch(f"/api/v1/ai/providers/{second['id']}", json={"name": "Second v2", "api_key": ""})
        assert r.status_code == 200 and r.json()["name"] == "Second v2" and r.json()["api_key_set"] is True
        assert c.delete(f"/api/v1/ai/providers/{second['id']}").status_code == 200

        # test connection with payload (stored key reused when api_key empty)
        r = c.post("/api/v1/ai/providers/test", json={"base_url": f"http://127.0.0.1:{port}/v1", "api_key": "", "provider_id": p["id"]})
        assert r.status_code == 200 and r.json()["ok"] is True


def test_chat_read_tool_flow(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        r = c.post("/api/v1/links", json={"name": "AI测试-Zabbix-Token", "url": "http://10.0.0.10/zabbix"})
        assert r.status_code == 201
        link_id = r.json()["id"]

        conv = c.post("/api/v1/ai/conversations", json={}).json()
        cid = conv["id"]
        assert conv["title"] == "新对话"

        state.queue.append(_tool_call_stream("call_search_1", "search_links", {"query": "AI测试"}))
        state.queue.append(_content_stream("已找到 ", "Zabbix 链接"))

        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "帮我找 AI测试 相关的链接"})
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("text/event-stream")
        events = _parse_sse(r.text)
        names = [e[0] for e in events]
        assert "delta" in names and "message" in names and "tool_result" in names and "done" in names and "error" not in names, names
        tool_ev = [d for e, d in events if e == "tool_result"][0]
        assert tool_ev["name"] == "search_links" and "AI测试-Zabbix-Token" in json.dumps(tool_ev["result"], ensure_ascii=False)
        final_msg = [d for e, d in events if e == "message"][-1]
        assert "Zabbix" in final_msg["content"]

        # model requests: first one had tools defined, second one included the tool result
        assert len(state.requests) == 2
        first_req = state.requests[0]
        assert any(t["function"]["name"] == "create_link" for t in first_req["tools"])
        assert "sk-test-secret" not in json.dumps(first_req) and "sk-test-secret" not in json.dumps(first_req, ensure_ascii=False)
        second_msgs = state.requests[1]["messages"]
        assert any(m["role"] == "tool" and "AI测试-Zabbix-Token" in m["content"] for m in second_msgs)

        detail = c.get(f"/api/v1/ai/conversations/{cid}").json()
        assert detail["title"].startswith("帮我找")
        roles = [m["role"] for m in detail["messages"]]
        assert roles == ["user", "assistant", "tool", "assistant"]
        assert detail["messages"][1]["tool_calls"][0]["name"] == "search_links"
        c.delete(f"/api/v1/ai/conversations/{cid}")
        c.delete(f"/api/v1/links/{link_id}")


def test_chat_write_confirmation_flow(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        conv = c.post("/api/v1/ai/conversations", json={}).json()
        cid = conv["id"]

        # 1) model asks to create a link -> confirmation required, nothing created yet
        state.queue.append(_tool_call_stream("call_create_1", "create_link", {"name": "Grafana-AI确认测试", "url": "http://10.0.0.11:3000", "tags": ["监控"]}))
        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "帮我加一个 Grafana 链接"})
        events = _parse_sse(r.text)
        names = [e[0] for e in events]
        assert "confirmation_required" in names and "awaiting_confirmation" in names, names
        action = [d["action"] for e, d in events if e == "confirmation_required"][0]
        assert action["tool_name"] == "create_link" and "Grafana-AI确认测试" in action["summary"] and action["status"] == "pending"
        assert c.get("/api/v1/links", params={"q": "Grafana-AI确认测试"}).json() == []

        pending = c.get(f"/api/v1/ai/conversations/{cid}").json()["pending_actions"]
        assert len(pending) == 1 and pending[0]["id"] == action["id"]

        # 2) approve -> action_result + resumed model reply -> link created + audit log
        state.queue.append(_content_stream("已为你添加 Grafana 链接。"))
        r = c.post(f"/api/v1/ai/actions/{action['id']}/approve")
        assert r.status_code == 200, r.text
        ev2 = _parse_sse(r.text)
        names2 = [e[0] for e in ev2]
        assert "action_result" in names2 and "done" in names2 and "error" not in names2, names2
        res = [d for e, d in ev2 if e == "action_result"][0]
        assert res["status"] == "approved" and res["ok"] is True
        links = c.get("/api/v1/links", params={"q": "Grafana-AI确认测试"}).json()
        assert len(links) == 1 and links[0]["url"] == "http://10.0.0.11:3000"
        new_link_id = links[0]["id"]
        audit = c.get("/api/v1/audit-logs", params={"action": "ai.tool_call"}).json()
        assert audit["total"] >= 1
        top = audit["items"][0]
        assert top["action"] == "ai.tool_call" and top["source"] == "ai" and "Grafana-AI确认测试" in top["summary"]
        assert c.get(f"/api/v1/ai/conversations/{cid}").json()["pending_actions"] == []

        # 3) approving again -> 409
        assert c.post(f"/api/v1/ai/actions/{action['id']}/approve").status_code == 409

        # 4) reject flow: model asks to delete the link, user cancels -> link still exists
        state.queue.append(_tool_call_stream("call_del_1", "delete_link", {"id": new_link_id}))
        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "把刚才那个链接删掉"})
        ev3 = _parse_sse(r.text)
        action2 = [d["action"] for e, d in ev3 if e == "confirmation_required"][0]
        assert action2["tool_name"] == "delete_link" and action2["risk"] == "medium"
        state.queue.append(_content_stream("好的，已取消删除。"))
        r = c.post(f"/api/v1/ai/actions/{action2['id']}/reject")
        ev4 = _parse_sse(r.text)
        res2 = [d for e, d in ev4 if e == "action_result"][0]
        assert res2["status"] == "rejected" and res2["ok"] is False
        assert len(c.get("/api/v1/links", params={"q": "Grafana-AI确认测试"}).json()) == 1
        detail = c.get(f"/api/v1/ai/conversations/{cid}").json()
        assert detail["messages"][-1]["role"] == "assistant" and "取消" in detail["messages"][-1]["content"]
        assert any(m["role"] == "tool" and "cancelled_by_user" in (m["content"] or "") for m in detail["messages"])

        # 5) expired action -> 400 ACTION_EXPIRED
        state.queue.append(_tool_call_stream("call_exp_1", "create_link", {"name": "Expired-Test", "url": "http://10.0.0.99"}))
        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "再加一个链接"})
        ev5 = _parse_sse(r.text)
        action3 = [d["action"] for e, d in ev5 if e == "confirmation_required"][0]
        db = get_session_factory()()
        try:
            from datetime import timedelta
            from app.models import utcnow
            row = db.get(AiPendingAction, action3["id"])
            row.created_at = utcnow() - timedelta(seconds=700)
            db.commit()
        finally:
            db.close()
        r = c.post(f"/api/v1/ai/actions/{action3['id']}/approve")
        assert r.status_code == 400 and r.json()["error"]["code"] == "ACTION_EXPIRED"
        assert c.get("/api/v1/links", params={"q": "Expired-Test"}).json() == []

        c.delete(f"/api/v1/ai/conversations/{cid}")
        c.delete(f"/api/v1/links/{new_link_id}")


def test_command_generate_endpoint(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        state.queue.append(("json", {"choices": [{"message": {"role": "assistant", "content": "# 创建 VLAN\nsystem-view\nvlan 10\nquit"}}]}))
        r = c.post("/api/v1/ai/command-generate", json={"vendor": "huawei", "description": "创建 vlan 10"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["provider_name"] == "Fake OpenAI" and "vlan 10" in data["content"] and data["history_id"] > 0
        hist = c.get("/api/v1/command-history", params={"limit": 5}).json()
        assert any(h["id"] == data["history_id"] and h["source"] == "ai" and "vlan 10" in h["output"] for h in hist)


def test_opencode_session_and_user_agent_headers():
    from app.models import AiProvider
    from app.services import ai_engine

    p = AiProvider(name="oc", base_url="https://opencode.ai/inference/go/openai/v1", model="m", api_key_enc="")
    h = ai_engine._headers("k", session_id="opsdock-conversation-3", opencode=ai_engine._is_opencode_provider(p))
    assert h["x-opencode-session"] == "opsdock-conversation-3"
    assert h["User-Agent"].startswith("OpsDock/")
    assert h["Authorization"] == "Bearer k"

    p2 = AiProvider(name="ds", base_url="https://api.deepseek.com/v1", model="m", api_key_enc="")
    h2 = ai_engine._headers("k", session_id="s", opencode=ai_engine._is_opencode_provider(p2))
    assert "x-opencode-session" not in h2
    assert h2["User-Agent"].startswith("OpsDock/")


def test_favicon_endpoint_returns_204_when_unavailable():
    import socket as _socket

    s = _socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with _client() as c:
        r = c.get("/api/v1/links/favicon", params={"url": f"http://127.0.0.1:{port}/"})
        assert r.status_code == 204
        # second call is served from the negative cache immediately
        r2 = c.get("/api/v1/links/favicon", params={"url": f"http://127.0.0.1:{port}/"})
        assert r2.status_code == 204


def test_conversation_fork_search_and_export(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        conv = c.post("/api/v1/ai/conversations", json={"title": "交换机巡检讨论"}).json()
        cid = conv["id"]
        state.queue.append(_content_stream("第一轮回答"))
        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "检查核心交换机状态"})
        assert r.status_code == 200
        detail = c.get(f"/api/v1/ai/conversations/{cid}").json()
        assert detail["context_tokens"] > 0
        msgs = detail["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant"]
        assert msgs[1]["usage"] and msgs[1]["usage"]["total_tokens"] > 0
        # fork up to assistant message
        forked = c.post(f"/api/v1/ai/conversations/{cid}/fork", json={"up_to_message_id": msgs[-1]["id"]}).json()
        assert forked["id"] != cid and forked["title"].endswith("（分支）")
        fdetail = c.get(f"/api/v1/ai/conversations/{forked['id']}").json()
        assert [m["role"] for m in fdetail["messages"]] == ["user", "assistant"]
        # fork before first message -> empty conversation
        empty_fork = c.post(f"/api/v1/ai/conversations/{cid}/fork", json={"up_to_message_id": msgs[0]["id"] - 1}).json()
        assert c.get(f"/api/v1/ai/conversations/{empty_fork['id']}").json()["messages"] == []
        # search by title and by message content
        hits = c.get("/api/v1/ai/conversations", params={"q": "核心交换机"}).json()
        assert any(x["id"] == cid for x in hits)
        hits2 = c.get("/api/v1/ai/conversations", params={"q": "交换机巡检讨论"}).json()
        assert any(x["id"] == cid for x in hits2)
        assert all(x["id"] != cid for x in c.get("/api/v1/ai/conversations", params={"q": "绝不存在关键字xyz"}).json())
        # export markdown / json
        md = c.get(f"/api/v1/ai/conversations/{cid}/export")
        assert md.status_code == 200 and "attachment" in md.headers.get("content-disposition", "")
        assert "交换机巡检讨论" in md.text and "第一轮回答" in md.text and "## 用户" in md.text
        js = c.get(f"/api/v1/ai/conversations/{cid}/export", params={"format": "json"}).json()
        assert js["title"] == "交换机巡检讨论" and len(js["messages"]) == 2
        for x in (cid, forked["id"], empty_fork["id"]):
            c.delete(f"/api/v1/ai/conversations/{x}")


def test_chat_with_referenced_conversation(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        conv_a = c.post("/api/v1/ai/conversations", json={"title": "网络拓扑排查"}).json()
        state.queue.append(_content_stream("A 的结论：核心交换机端口 Gi0/1 异常"))
        c.post(f"/api/v1/ai/conversations/{conv_a['id']}/chat", json={"content": "帮我查核心交换机"})
        conv_b = c.post("/api/v1/ai/conversations", json={}).json()
        state.queue.append(_content_stream("已结合引用会话给出结论"))
        r = c.post(
            f"/api/v1/ai/conversations/{conv_b['id']}/chat",
            json={"content": "结合 # 会话继续分析", "refs": [conv_a["id"], conv_b["id"]]},
        )
        assert r.status_code == 200
        req = state.requests[-1]
        sys_msgs = [m for m in req["messages"] if m["role"] == "system"]
        assert any("网络拓扑排查" in m["content"] and "Gi0/1 异常" in m["content"] for m in sys_msgs)
        detail = c.get(f"/api/v1/ai/conversations/{conv_b['id']}").json()
        user_msg = detail["messages"][0]
        assert user_msg["refs"] == [{"id": conv_a["id"], "title": "网络拓扑排查"}]
        md = c.get(f"/api/v1/ai/conversations/{conv_b['id']}/export").text
        assert "引用会话" in md and "网络拓扑排查" in md
        c.delete(f"/api/v1/ai/conversations/{conv_a['id']}")
        c.delete(f"/api/v1/ai/conversations/{conv_b['id']}")


def test_regenerate_and_compact(fake):
    srv, state = fake
    port = srv.server_address[1]
    with _client() as c:
        _ensure_fake_provider(c, port)
        conv = c.post("/api/v1/ai/conversations", json={}).json()
        cid = conv["id"]
        for i in range(4):
            state.queue.append(_content_stream(f"回答{i}"))
            r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": f"问题{i}"})
            assert r.status_code == 200
        detail = c.get(f"/api/v1/ai/conversations/{cid}").json()
        assert len(detail["messages"]) == 8

        # regenerate: replaces the last assistant message
        state.queue.append(_content_stream("重新生成的新回答"))
        r = c.post(f"/api/v1/ai/conversations/{cid}/regenerate")
        assert r.status_code == 200
        names = [e[0] for e in _parse_sse(r.text)]
        assert "reset" in names and "message" in names and "done" in names and "error" not in names
        detail = c.get(f"/api/v1/ai/conversations/{cid}").json()
        assert len(detail["messages"]) == 8
        assert detail["messages"][-1]["content"] == "重新生成的新回答"

        # compact: summarise older messages into a summary message
        state.queue.append(("json", {"choices": [{"message": {"role": "assistant", "content": "- 历史要点摘要"}}]}))
        r = c.post(f"/api/v1/ai/conversations/{cid}/compact")
        assert r.status_code == 200, r.text
        detail = r.json()
        roles = [m["role"] for m in detail["messages"]]
        assert roles[0] == "summary" and "summary" in roles and len(detail["messages"]) < 8

        # next chat includes the summary as a system message
        state.queue.append(_content_stream("基于摘要继续回答"))
        r = c.post(f"/api/v1/ai/conversations/{cid}/chat", json={"content": "继续"})
        assert r.status_code == 200
        msgs = state.requests[-1]["messages"]
        assert any(m["role"] == "system" and "此前对话摘要" in m["content"] for m in msgs)

        # compact on a short conversation fails cleanly
        short = c.post("/api/v1/ai/conversations", json={}).json()
        state.queue.append(_content_stream("短回答"))
        c.post(f"/api/v1/ai/conversations/{short['id']}/chat", json={"content": "短问题"})
        r2 = c.post(f"/api/v1/ai/conversations/{short['id']}/compact")
        assert r2.status_code == 400 and r2.json()["error"]["code"] == "COMPACT_FAILED"
        c.delete(f"/api/v1/ai/conversations/{cid}")
        c.delete(f"/api/v1/ai/conversations/{short['id']}")
