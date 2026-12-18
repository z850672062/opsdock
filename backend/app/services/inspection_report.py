from __future__ import annotations

import json
from html import escape
from io import BytesIO
from typing import Any

from jinja2 import Template
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

STATUS_TEXT = {"OK": "通过", "WARN": "警告", "FAIL": "失败", "ERROR": "错误"}
STATUS_COLOR = {"OK": "#18a058", "WARN": "#f0a020", "FAIL": "#d03050", "ERROR": "#d03050"}

_HTML_TEMPLATE = Template(
    """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>OpsDock 巡检报告 #{{ run.id }}</title>
<style>
  body { font-family: "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif; color: #1f2937; margin: 0; background: #f5f7fb; }
  .wrap { max-width: 1080px; margin: 0 auto; padding: 28px 24px 48px; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .sub { color: #6b7280; font-size: 13px; margin-bottom: 18px; }
  .meta { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }
  .meta div { background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px 12px; font-size: 13px; }
  .meta span { display: block; color: #6b7280; font-size: 12px; margin-bottom: 4px; }
  .cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 20px; }
  .card { background: #fff; border: 1px solid #e5e7eb; border-radius: 12px; padding: 12px 14px; }
  .card .num { font-size: 26px; font-weight: 700; }
  .card .lbl { color: #6b7280; font-size: 12px; margin-top: 2px; }
  .card.ok .num { color: #18a058; } .card.warn .num { color: #f0a020; } .card.fail .num { color: #d03050; } .card.error .num { color: #d03050; }
  .target { background: #fff; border: 1px solid #e5e7eb; border-radius: 12px; margin-bottom: 14px; overflow: hidden; page-break-inside: avoid; }
  .target-head { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-bottom: 1px solid #eef0f3; }
  .target-head .name { font-weight: 600; font-size: 15px; }
  .target-head .type { color: #6b7280; font-size: 12px; }
  .badge { display: inline-block; padding: 1px 8px; border-radius: 999px; color: #fff; font-size: 12px; font-weight: 600; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 7px 14px; border-bottom: 1px solid #f0f2f5; vertical-align: top; }
  th { background: #fafbfc; color: #6b7280; font-weight: 600; font-size: 12px; }
  tr:last-child td { border-bottom: none; }
  .msg { white-space: pre-wrap; word-break: break-all; }
  .dur { color: #6b7280; white-space: nowrap; }
  .foot { color: #9ca3af; font-size: 12px; text-align: center; margin-top: 24px; }
  @media print { body { background: #fff; } .wrap { padding: 0; } }
</style>
</head>
<body>
<div class="wrap">
  <h1>OpsDock 巡检报告</h1>
  <div class="sub">运行 #{{ run.id }} · {{ trigger_label }} · {{ started_text }} · 操作人：{{ run.operator_name or '—' }}</div>
  <div class="meta">
    <div><span>开始时间</span>{{ started_text }}</div>
    <div><span>结束时间</span>{{ finished_text }}</div>
    <div><span>耗时</span>{{ duration_text }}</div>
    <div><span>巡检目标</span>{{ summary.total_targets }} 个（完成 {{ summary.completed_targets }} 个）</div>
  </div>
  <div class="cards">
    {% for key, label in [('ok', '通过'), ('warn', '警告'), ('fail', '失败'), ('error', '错误')] %}
    <div class="card {{ key }}"><div class="num">{{ summary.targets[key] }}</div><div class="lbl">{{ label }}（目标）</div></div>
    {% endfor %}
  </div>
  <div class="cards">
    {% for key, label in [('ok', '通过'), ('warn', '警告'), ('fail', '失败'), ('error', '错误')] %}
    <div class="card {{ key }}"><div class="num">{{ summary.checks[key] }}</div><div class="lbl">{{ label }}（检查项）</div></div>
    {% endfor %}
  </div>
  {% for g in groups %}
  <div class="target">
    <div class="target-head">
      <span class="badge" style="background: {{ status_color[g.status] }}">{{ status_text[g.status] }}</span>
      <span class="name">{{ g.target_name }}</span>
      <span class="type">{{ g.target_type }}</span>
    </div>
    <table>
      <thead><tr><th style="width: 150px">检查项</th><th style="width: 70px">状态</th><th>说明 / 指标</th><th style="width: 80px">耗时</th></tr></thead>
      <tbody>
      {% for r in g.results %}
        <tr>
          <td>{{ r.check_label }}</td>
          <td><span class="badge" style="background: {{ status_color[r.status] }}">{{ status_text[r.status] }}</span></td>
          <td class="msg">{{ r.message }}</td>
          <td class="dur">{{ r.duration_ms }} ms</td>
        </tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
  {% endfor %}
  <div class="foot">由 OpsDock 自动生成 · 报告不包含任何凭据明文</div>
</div>
</body>
</html>
"""
)


def _fmt_dt(value: Any) -> str:
    if not value:
        return "—"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:  # noqa: BLE001
        return str(value)


def _duration_text(run: dict[str, Any]) -> str:
    started = run.get("started_at")
    finished = run.get("finished_at")
    if not started or not finished:
        return "—"
    try:
        sec = max(0, int((finished - started).total_seconds()))
    except Exception:  # noqa: BLE001
        return "—"
    return f"{sec // 60} 分 {sec % 60} 秒" if sec >= 60 else f"{sec} 秒"


def _group_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    index: dict[Any, dict[str, Any]] = {}
    for r in results:
        key = r.get("target_id") if r.get("target_id") is not None else r.get("target_name")
        if key not in index:
            g = {"target_id": r.get("target_id"), "target_name": r.get("target_name") or "—", "target_type": r.get("target_type") or "", "results": []}
            index[key] = g
            groups.append(g)
        index[key]["results"].append(r)
    priority = {"OK": 0, "WARN": 1, "FAIL": 2, "ERROR": 3}
    for g in groups:
        worst = "OK"
        for r in g["results"]:
            if priority.get(r.get("status"), 0) > priority.get(worst, 0):
                worst = r.get("status")
        g["status"] = worst
    return groups


def build_html_report(run: dict[str, Any], results: list[dict[str, Any]]) -> str:
    summary = run.get("summary") or {}
    summary.setdefault("total_targets", len(_group_results(results)))
    summary.setdefault("completed_targets", len(_group_results(results)))
    for k in ("targets", "checks"):
        summary.setdefault(k, {"ok": 0, "warn": 0, "fail": 0, "error": 0})
    trigger = {"manual": "手动触发", "schedule": "定时任务", "ai": "AI 触发", "api": "API 触发"}.get(run.get("trigger_type"), run.get("trigger_type") or "")
    return _HTML_TEMPLATE.render(
        run=run,
        results=results,
        groups=_group_results(results),
        summary=summary,
        status_text=STATUS_TEXT,
        status_color=STATUS_COLOR,
        trigger_label=trigger,
        started_text=_fmt_dt(run.get("started_at")),
        finished_text=_fmt_dt(run.get("finished_at")),
        duration_text=_duration_text(run),
    )


def build_xlsx_report(run: dict[str, Any], results: list[dict[str, Any]]) -> bytes:
    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2F6FED")
    thin = Side(style="thin", color="D9DEE7")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")

    def style_header(ws, ncols: int) -> None:
        for c in range(1, ncols + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border = border
        ws.freeze_panes = "A2"

    # Sheet 1: 汇总
    ws = wb.active
    ws.title = "汇总"
    summary = run.get("summary") or {}
    tcounts = summary.get("targets") or {}
    ccounts = summary.get("checks") or {}
    rows = [
        ["运行编号", run.get("id")],
        ["触发方式", {"manual": "手动触发", "schedule": "定时任务", "ai": "AI 触发", "api": "API 触发"}.get(run.get("trigger_type"), run.get("trigger_type") or "")],
        ["开始时间", _fmt_dt(run.get("started_at"))],
        ["结束时间", _fmt_dt(run.get("finished_at"))],
        ["耗时", _duration_text(run)],
        ["操作人", run.get("operator_name") or "—"],
        ["巡检目标（总数）", summary.get("total_targets", len(_group_results(results)))],
        ["目标：通过 / 警告 / 失败 / 错误", f"{tcounts.get('ok', 0)} / {tcounts.get('warn', 0)} / {tcounts.get('fail', 0)} / {tcounts.get('error', 0)}"],
        ["检查项：通过 / 警告 / 失败 / 错误", f"{ccounts.get('ok', 0)} / {ccounts.get('warn', 0)} / {ccounts.get('fail', 0)} / {ccounts.get('error', 0)}"],
    ]
    ws.append(["项目", "内容"])
    for r in rows:
        ws.append(r)
    style_header(ws, 2)
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 70

    # Sheet 2: 明细
    ws2 = wb.create_sheet("明细")
    headers = ["目标", "目标类型", "检查项", "状态", "状态说明", "消息", "指标(JSON)", "耗时(ms)"]
    ws2.append(headers)
    for r in results:
        ws2.append([
            r.get("target_name"), r.get("target_type"), r.get("check_label") or r.get("check_key"),
            r.get("status"), STATUS_TEXT.get(r.get("status"), r.get("status")),
            r.get("message") or "", json.dumps(r.get("value"), ensure_ascii=False) if r.get("value") is not None else "",
            int(r.get("duration_ms") or 0),
        ])
    style_header(ws2, len(headers))
    for col, width in zip("ABCDEFGH", [22, 14, 20, 8, 10, 60, 50, 10]):
        ws2.column_dimensions[col].width = width
    for row in ws2.iter_rows(min_row=2, max_row=ws2.max_row):
        for cell in row:
            cell.alignment = wrap
            cell.border = border

    # Sheet 3: 异常项
    ws3 = wb.create_sheet("异常项")
    ws3.append(headers)
    for r in results:
        if r.get("status") in ("WARN", "FAIL", "ERROR"):
            ws3.append([
                r.get("target_name"), r.get("target_type"), r.get("check_label") or r.get("check_key"),
                r.get("status"), STATUS_TEXT.get(r.get("status"), r.get("status")),
                r.get("message") or "", json.dumps(r.get("value"), ensure_ascii=False) if r.get("value") is not None else "",
                int(r.get("duration_ms") or 0),
            ])
    style_header(ws3, len(headers))
    for col, width in zip("ABCDEFGH", [22, 14, 20, 8, 10, 60, 50, 10]):
        ws3.column_dimensions[col].width = width
    for row in ws3.iter_rows(min_row=2, max_row=ws3.max_row):
        for cell in row:
            cell.alignment = wrap
            cell.border = border

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
