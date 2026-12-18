from __future__ import annotations

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from ..config import get_settings
from ..database import get_session_factory
from ..models import InspectionSchedule, utcnow

log = logging.getLogger("opsdock.scheduler")

_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone=get_settings().tz)
    return _scheduler


def validate_cron(expr: str) -> CronTrigger:
    text = (expr or "").strip()
    if not text:
        raise ValueError("Cron 表达式不能为空")
    try:
        return CronTrigger.from_crontab(text, timezone=get_settings().tz)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Cron 表达式无效：{exc}") from exc


def compute_next_run(expr: str) -> datetime | None:
    trig = validate_cron(expr)
    now = datetime.now(trig.timezone)
    nxt = trig.get_next_fire_time(None, now)
    if nxt is None:
        return None
    return nxt.astimezone(timezone.utc).replace(tzinfo=None)


def _job_id(schedule_id: int) -> str:
    return f"inspection-schedule-{schedule_id}"


def sync_schedule_job(schedule_id: int, cron: str, enabled: bool) -> None:
    sched = get_scheduler()
    jid = _job_id(schedule_id)
    try:
        sched.remove_job(jid)
    except Exception:  # noqa: BLE001
        pass
    if not enabled:
        return
    trig = validate_cron(cron)
    sched.add_job(
        _run_scheduled, trigger=trig, id=jid, args=[schedule_id], replace_existing=True,
        misfire_grace_time=300, coalesce=True, max_instances=1,
    )


def remove_schedule_job(schedule_id: int) -> None:
    try:
        get_scheduler().remove_job(_job_id(schedule_id))
    except Exception:  # noqa: BLE001
        pass


def _run_scheduled(schedule_id: int) -> None:
    from .inspection import start_run

    db = get_session_factory()()
    try:
        s = db.get(InspectionSchedule, schedule_id)
        if s is None or not s.enabled:
            return
        s.last_run_at = utcnow()
        try:
            s.next_run_at = compute_next_run(s.cron)
        except ValueError:
            pass
        db.commit()
        try:
            start_run(db, s.scope or {"type": "all"}, trigger_type="schedule", trigger_ref=str(s.id), operator_name="计划任务")
        except ValueError as exc:
            log.warning("Scheduled inspection %s skipped: %s", schedule_id, exc)
    except Exception:  # noqa: BLE001
        log.exception("Scheduled inspection %s failed to start", schedule_id)
    finally:
        db.close()


def start_scheduler() -> None:
    sched = get_scheduler()
    if sched.running:
        return
    sched.start()
    db = get_session_factory()()
    try:
        rows = db.scalars(select(InspectionSchedule).where(InspectionSchedule.enabled.is_(True))).all()
        for row in rows:
            try:
                sync_schedule_job(row.id, row.cron, True)
            except Exception as exc:  # noqa: BLE001
                log.warning("Skip schedule %s: %s", row.id, exc)
    finally:
        db.close()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass
    _scheduler = None
