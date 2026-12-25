from __future__ import annotations

from typing import Any

import json

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, or_, select, update as sa_update
from sqlalchemy.orm import Session

from ..audit import log_audit
from ..database import get_db
from ..deps import api_error, get_current_user
from ..models import (
    AiConversation,
    AiMessage,
    AiPendingAction,
    AiProvider,
    CommandHistory,
    User,
    utcnow,
)
from ..schemas import (
    AiActionOut,
    AiChatIn,
    AiCommandGenerateIn,
    AiCommandGenerateOut,
    AiConversationDetailOut,
    AiConversationIn,
    AiConversationOut,
    AiConversationUpdate,
    AiForkIn,
    AiMessageOut,
    AiProviderIn,
    AiProviderOut,
    AiProviderTestIn,
    AiProviderTestOut,
    AiProviderUpdate,
)
from ..services import ai_engine
from ..services.crypto import decrypt_text, encrypt_text

router = APIRouter(prefix="/ai", tags=["ai"], dependencies=[Depends(get_current_user)])

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def _provider_out(p: AiProvider) -> AiProviderOut:
    return AiProviderOut(
        id=p.id, name=p.name, base_url=p.base_url, model=p.model, timeout=p.timeout,
        is_default=p.is_default, api_key_set=bool(p.api_key_enc),
        created_at=p.created_at, updated_at=p.updated_at,
    )


# ---------------------------------------------------------------- providers

@router.get("/providers", response_model=list[AiProviderOut])
def list_providers(db: Session = Depends(get_db)) -> list[AiProviderOut]:
    rows = db.scalars(select(AiProvider).order_by(AiProvider.id)).all()
    return [_provider_out(p) for p in rows]


@router.post("/providers", response_model=AiProviderOut, status_code=201)
def create_provider(payload: AiProviderIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AiProviderOut:
    if payload.is_default:
        db.execute(sa_update(AiProvider).values(is_default=False))
    p = AiProvider(
        name=payload.name.strip(), base_url=payload.base_url.strip().rstrip("/"),
        api_key_enc=encrypt_text(payload.api_key) if payload.api_key else "",
        model=payload.model.strip(), timeout=payload.timeout, is_default=payload.is_default, extra={},
    )
    db.add(p)
    db.flush()
    log_audit(db, user=user, action="ai_provider.create", resource_type="ai_provider", resource_id=p.id,
              summary=f"新增模型服务「{p.name}」（{p.model}）")
    db.commit()
    db.refresh(p)
    return _provider_out(p)


@router.patch("/providers/{provider_id}", response_model=AiProviderOut)
def update_provider(
    provider_id: int, payload: AiProviderUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AiProviderOut:
    p = db.get(AiProvider, provider_id)
    if p is None:
        api_error(404, "PROVIDER_NOT_FOUND", "模型服务不存在")
    fields = payload.model_dump(exclude_unset=True)
    if fields.get("is_default") is True:
        db.execute(sa_update(AiProvider).where(AiProvider.id != provider_id).values(is_default=False))
    for key in ("name", "base_url", "model"):
        if fields.get(key) is not None:
            val = str(fields[key]).strip()
            if key == "base_url":
                val = val.rstrip("/")
            if not val:
                api_error(400, "INVALID_PROVIDER", f"{key} 不能为空")
            setattr(p, key, val)
    if fields.get("timeout") is not None:
        p.timeout = int(fields["timeout"])
    if fields.get("is_default") is not None:
        p.is_default = bool(fields["is_default"])
    if isinstance(fields.get("api_key"), str) and fields["api_key"].strip():
        p.api_key_enc = encrypt_text(fields["api_key"].strip())
    log_audit(db, user=user, action="ai_provider.update", resource_type="ai_provider", resource_id=p.id,
              summary=f"修改模型服务「{p.name}」")
    db.commit()
    db.refresh(p)
    return _provider_out(p)


@router.delete("/providers/{provider_id}")
def delete_provider(provider_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    p = db.get(AiProvider, provider_id)
    if p is None:
        api_error(404, "PROVIDER_NOT_FOUND", "模型服务不存在")
    name = p.name
    db.delete(p)
    log_audit(db, user=user, action="ai_provider.delete", resource_type="ai_provider", resource_id=provider_id,
              summary=f"删除模型服务「{name}」")
    db.commit()
    return {"ok": True}


@router.post("/providers/test", response_model=AiProviderTestOut)
def test_provider_payload(payload: AiProviderTestIn, db: Session = Depends(get_db)) -> AiProviderTestOut:
    if not (payload.base_url.strip().lower().startswith("http://") or payload.base_url.strip().lower().startswith("https://")):
        api_error(400, "INVALID_URL", "base_url 需以 http:// 或 https:// 开头")
    api_key = payload.api_key.strip()
    if not api_key and payload.provider_id:
        p = db.get(AiProvider, payload.provider_id)
        if p is not None:
            api_key = decrypt_text(p.api_key_enc)
    ok, message, models = ai_engine.test_provider_connection(payload.base_url.strip(), api_key)
    return AiProviderTestOut(ok=ok, message=message, models=models)


@router.post("/providers/{provider_id}/test", response_model=AiProviderTestOut)
def test_provider(provider_id: int, db: Session = Depends(get_db)) -> AiProviderTestOut:
    p = db.get(AiProvider, provider_id)
    if p is None:
        api_error(404, "PROVIDER_NOT_FOUND", "模型服务不存在")
    ok, message, models = ai_engine.test_provider_connection(p.base_url, decrypt_text(p.api_key_enc))
    return AiProviderTestOut(ok=ok, message=message, models=models)


# ---------------------------------------------------------------- conversations

@router.get("/conversations", response_model=list[AiConversationOut])
def list_conversations(q: str | None = None, db: Session = Depends(get_db)) -> list[AiConversation]:
    stmt = select(AiConversation).order_by(AiConversation.updated_at.desc(), AiConversation.id.desc())
    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        msg_conv_ids = select(AiMessage.conversation_id).where(AiMessage.content.like(like))
        stmt = stmt.where(or_(AiConversation.title.like(like), AiConversation.id.in_(msg_conv_ids)))
    return list(db.scalars(stmt).all())


@router.post("/conversations", response_model=AiConversationOut, status_code=201)
def create_conversation(payload: AiConversationIn, db: Session = Depends(get_db)) -> AiConversation:
    provider = db.scalar(select(AiProvider).where(AiProvider.is_default.is_(True)).order_by(AiProvider.id))
    if provider is None:
        provider = db.scalar(select(AiProvider).order_by(AiProvider.id))
    conv = AiConversation(
        title=(payload.title or "").strip()[:128] or "新对话",
        provider_id=provider.id if provider else None, model=provider.model if provider else "",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/conversations/{conversation_id}", response_model=AiConversationDetailOut)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)) -> AiConversationDetailOut:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    msgs = list(db.scalars(select(AiMessage).where(AiMessage.conversation_id == conversation_id).order_by(AiMessage.id)).all())
    # 上下文摘要（summary）始终排在最前，其余消息按 id 先后
    msgs.sort(key=lambda m: (0 if m.role == "summary" else 1, m.id))
    acts = db.scalars(
        select(AiPendingAction).where(AiPendingAction.conversation_id == conversation_id, AiPendingAction.status == "pending").order_by(AiPendingAction.id)
    ).all()
    out = AiConversationDetailOut.model_validate(conv)
    out.messages = [AiMessageOut.model_validate(m) for m in msgs]
    out.pending_actions = [AiActionOut.model_validate(a) for a in acts]
    out.context_tokens = ai_engine.context_tokens_estimate(out.messages)
    out.total_tokens = sum(int((m.usage or {}).get("total_tokens") or 0) for m in msgs)
    return out


@router.patch("/conversations/{conversation_id}", response_model=AiConversationOut)
def update_conversation(
    conversation_id: int, payload: AiConversationUpdate, db: Session = Depends(get_db)
) -> AiConversation:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    fields = payload.model_dump(exclude_unset=True)
    if fields.get("title") is not None:
        title = str(fields["title"]).strip()
        if not title:
            api_error(400, "INVALID_TITLE", "标题不能为空")
        conv.title = title[:128]
    if "provider_id" in fields:
        pid = fields.get("provider_id")
        if pid is None:
            conv.provider_id = None
        else:
            p = db.get(AiProvider, int(pid))
            if p is None:
                api_error(404, "PROVIDER_NOT_FOUND", "模型服务不存在")
            conv.provider_id = p.id
            conv.model = p.model
    db.commit()
    db.refresh(conv)
    return conv


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)) -> dict:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    db.execute(delete(AiMessage).where(AiMessage.conversation_id == conversation_id))
    db.execute(delete(AiPendingAction).where(AiPendingAction.conversation_id == conversation_id))
    db.delete(conv)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- chat & confirmations

@router.post("/conversations/{conversation_id}/chat")
def chat(conversation_id: int, payload: AiChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StreamingResponse:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    content = payload.content.strip()
    if not content:
        api_error(400, "EMPTY_MESSAGE", "消息内容不能为空")
    if not ai_engine.try_acquire(conversation_id):
        api_error(409, "CONVERSATION_BUSY", "当前会话正在处理中，请稍候")
    ctx = {"user_id": user.id, "username": user.username or user.display_name}
    return StreamingResponse(
        ai_engine.chat_stream(conversation_id, content, ctx, refs=payload.refs),
        media_type="text/event-stream", headers=SSE_HEADERS,
    )


@router.post("/conversations/{conversation_id}/fork", response_model=AiConversationOut, status_code=201)
def fork_conversation(
    conversation_id: int, payload: AiForkIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AiConversation:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    stmt = select(AiMessage).where(AiMessage.conversation_id == conversation_id).order_by(AiMessage.id)
    if payload.up_to_message_id is not None:
        stmt = stmt.where(AiMessage.id <= payload.up_to_message_id)
    src = list(db.scalars(stmt).all())
    title = (payload.title or "").strip() or f"{conv.title}（分支）"
    new_conv = AiConversation(title=title[:128], provider_id=conv.provider_id, model=conv.model)
    db.add(new_conv)
    db.flush()
    for m in src:
        db.add(AiMessage(
            conversation_id=new_conv.id, role=m.role, content=m.content, tool_calls=m.tool_calls,
            tool_call_id=m.tool_call_id, refs=m.refs, usage=m.usage,
        ))
    log_audit(db, user=user, action="ai.conversation.fork", resource_type="ai_conversation", resource_id=new_conv.id,
              summary=f"从会话 #{conv.id} 分支创建「{new_conv.title}」（{len(src)} 条消息）")
    db.commit()
    db.refresh(new_conv)
    return new_conv


@router.post("/conversations/{conversation_id}/regenerate")
def regenerate_conversation(
    conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> StreamingResponse:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    has_user = db.scalar(select(AiMessage.id).where(
        AiMessage.conversation_id == conversation_id, AiMessage.role == "user"
    ).limit(1))
    if has_user is None:
        api_error(400, "NO_USER_MESSAGE", "没有可重新生成的对话内容")
    if not ai_engine.try_acquire(conversation_id):
        api_error(409, "CONVERSATION_BUSY", "当前会话正在处理中，请稍候")
    ctx = {"user_id": user.id, "username": user.username or user.display_name}
    return StreamingResponse(
        ai_engine.regenerate_stream(conversation_id, ctx), media_type="text/event-stream", headers=SSE_HEADERS,
    )


@router.post("/conversations/{conversation_id}/compact", response_model=AiConversationDetailOut)
def compact_conversation_endpoint(
    conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AiConversationDetailOut:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    if not ai_engine.try_acquire(conversation_id):
        api_error(409, "CONVERSATION_BUSY", "当前会话正在处理中，请稍候")
    try:
        ai_engine.compact_conversation(db, conv)
    except ai_engine.AiError as exc:
        api_error(400, "COMPACT_FAILED", str(exc))
    finally:
        ai_engine.release(conversation_id)
    log_audit(db, user=user, action="ai.conversation.compact", resource_type="ai_conversation", resource_id=conv.id,
              summary=f"压缩会话「{conv.title}」上下文")
    db.commit()
    return get_conversation(conversation_id, db)


@router.get("/conversations/{conversation_id}/export")
def export_conversation(conversation_id: int, format: str = "md", db: Session = Depends(get_db)) -> Response:
    conv = db.get(AiConversation, conversation_id)
    if conv is None:
        api_error(404, "CONVERSATION_NOT_FOUND", "会话不存在")
    msgs = list(db.scalars(select(AiMessage).where(AiMessage.conversation_id == conversation_id).order_by(AiMessage.id)).all())
    msgs.sort(key=lambda m: (0 if m.role == "summary" else 1, m.id))
    if format == "json":
        payload = {
            "title": conv.title,
            "exported_at": utcnow().isoformat(),
            "messages": [
                {
                    "role": m.role, "content": m.content, "refs": m.refs, "tool_calls": m.tool_calls,
                    "tool_call_id": m.tool_call_id, "usage": m.usage,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in msgs
            ],
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2, default=str), media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=opsdock-conversation-{conv.id}.json"},
        )
    lines = [f"# {conv.title}", "", f"- 会话 ID：{conv.id}", f"- 模型：{conv.model or '-'}",
             f"- 导出时间：{utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC", ""]
    for m in msgs:
        if m.role == "user":
            ref_txt = ""
            if m.refs:
                ref_txt = "\n\n> 引用会话：" + "、".join(f"#{r.get('id')} {r.get('title')}" for r in m.refs)
            lines += ["## 用户", "", (m.content or "").strip() + ref_txt, ""]
        elif m.role == "assistant":
            if (m.content or "").strip():
                lines += ["## 助手", "", m.content.strip(), ""]
            if m.tool_calls:
                names = "、".join(str(tc.get("name")) for tc in m.tool_calls)
                lines += [f"> 调用工具：{names}", ""]
        elif m.role == "tool":
            lines += ["<details><summary>工具结果</summary>", "", "```json", (m.content or "")[:4000], "```", "", "</details>", ""]
        elif m.role == "summary":
            lines += ["## 历史摘要", "", (m.content or "").strip(), ""]
    return Response(
        content="\n".join(lines), media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=opsdock-conversation-{conv.id}.md"},
    )


def _prepare_action(action_id: int, db: Session) -> AiPendingAction:
    action = db.get(AiPendingAction, action_id)
    if action is None:
        api_error(404, "ACTION_NOT_FOUND", "待确认操作不存在")
    if action.status != "pending":
        api_error(409, "ACTION_ALREADY_DECIDED", f"该操作已处理（状态：{action.status}），不能重复执行")
    age = (utcnow() - action.created_at).total_seconds() if action.created_at else 0
    if age > ai_engine.ACTION_TTL_SECONDS:
        action.status = "expired"
        action.decided_at = utcnow()
        action.decided_by = "system"
        action.result = {"status": "expired"}
        db.commit()
        api_error(400, "ACTION_EXPIRED", "该确认已过期（超过 10 分钟），请重新发起请求")
    if not ai_engine.try_acquire(action.conversation_id):
        api_error(409, "CONVERSATION_BUSY", "当前会话正在处理中，请稍候")
    return action


@router.post("/actions/{action_id}/approve")
def approve_action(action_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StreamingResponse:
    action = _prepare_action(action_id, db)
    ctx = {"user_id": user.id, "username": user.username or user.display_name}
    return StreamingResponse(ai_engine.decide_action_stream(action.id, True, ctx), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StreamingResponse:
    action = _prepare_action(action_id, db)
    ctx = {"user_id": user.id, "username": user.username or user.display_name}
    return StreamingResponse(ai_engine.decide_action_stream(action.id, False, ctx), media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------- command fallback generation

@router.post("/command-generate", response_model=AiCommandGenerateOut)
def command_generate(payload: AiCommandGenerateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AiCommandGenerateOut:
    provider = db.scalar(select(AiProvider).where(AiProvider.is_default.is_(True)).order_by(AiProvider.id))
    if provider is None:
        provider = db.scalar(select(AiProvider).order_by(AiProvider.id))
    if provider is None:
        api_error(400, "AI_NOT_CONFIGURED", "尚未配置模型服务，请先到「AI 助手 → 模型设置」添加 OpenAI 兼容的模型")
    try:
        content = ai_engine.generate_command(
            provider, payload.vendor, payload.platform, payload.category, payload.description, payload.extra,
        )
    except ai_engine.AiError as exc:
        api_error(400, "AI_ERROR", str(exc))
    if not content.strip():
        api_error(502, "AI_EMPTY", "模型没有返回内容，请重试或更换模型")
    hist = CommandHistory(
        template_id=None, template_name="AI 生成", vendor=payload.vendor,
        params={"description": payload.description, "platform": payload.platform, "category": payload.category, "extra": payload.extra},
        output=content, source="ai",
    )
    db.add(hist)
    db.flush()
    log_audit(db, user=user, action="ai.command_generate", resource_type="command_history", resource_id=hist.id,
              summary=f"AI 兜底生成命令（{payload.vendor}）")
    db.commit()
    return AiCommandGenerateOut(
        content=content, vendor=payload.vendor, provider_name=provider.name, model=provider.model, history_id=hist.id,
    )
