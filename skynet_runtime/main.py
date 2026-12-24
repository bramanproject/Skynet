import logging
import threading
import time
from datetime import datetime,timezone
from .agent import Agent
from .brief import schedule_briefs
from .director import daily_review
from .config import Settings
from .commercial_scheduler import schedule_commercial_reviews
from .source_registry import schedule_evidence, configured_sources
from .evidence_digest import schedule_digest
from .model_guarded import OpenAICompatibleClient
from .store import SCHEMA_VERSION, Store
from .telegram import TelegramBot

LEASE_HEARTBEAT_SECONDS = 30 * 60


def _renew_lease_while_running(store, job_id, lease_generation, stop_event, log):
    while not stop_event.wait(LEASE_HEARTBEAT_SECONDS):
        try:
            if not store.renew_job_lease(job_id, lease_generation):
                log.warning("Job lease no longer owned; heartbeat stopped for job %s", job_id)
                return
        except Exception:
            log.exception("Job lease heartbeat failed for job %s", job_id)
            return


from . import processes

WORKER_COUNT = 8
LANE_LIMITS = {"revenue": 2, "delivery": 2, "operations": 1, "engineering": 1, "research": 1, "core": 1}


# A completed input wakes the local reviewer. No callback re-enqueues the
# producer or starts inference. A burst needs only one read of current state.
REVIEW_INPUTS = frozenset(("project_rss","desk_review","director_trial","work_probe","source_collect","deepseek_chat"))


def _worker_loop(worker_id, store, agent, bot, settings, log, stop_event, review_ready=None):
    while not stop_event.is_set():
        try:
            epoch = store.job_epoch
            if store.is_paused():
                with store.job_ready:
                    store.job_ready.wait_for(lambda: epoch != store.job_epoch, 1)
                continue
            job = store.next_job(
                max_active=WORKER_COUNT,
                commercial_reserve=4,
                owner_reserve=1,
                lane_limits=LANE_LIMITS,
                notification_owners=settings.telegram_allowed_user_ids if settings.telegram_ready else (),
            )
            if not job:
                with store.job_ready:
                    store.job_ready.wait_for(lambda: epoch != store.job_epoch, 1)
                continue
            stop_heartbeat = threading.Event()
            heartbeat = threading.Thread(
                target=_renew_lease_while_running,
                args=(store, job["id"], job["lease_generation"], stop_heartbeat, log),
                name=f"lease-heartbeat-{job['id']}",
                daemon=True,
            )
            heartbeat.start()
            try:
                with processes.track(job["kind"],job["id"]) as action:
                    result = agent.run_job(job)
                    if not store.finish_job(job["id"], result, job["lease_generation"], settings.telegram_allowed_user_ids if settings.telegram_ready else ()):
                        action["status"]="deferred"
                        log.warning("Discarded stale result for job %s", job["id"])
                        continue
                if review_ready is not None and job["kind"] in REVIEW_INPUTS:
                    review_ready.set()
                store.event("info", "job_completed", {
                    "job_id": job["id"], "kind": job["kind"],
                    "lane": job.get("lane", "operations"), "worker_id": worker_id,
                })
            except Exception as exc:
                if not store.fail_job(job["id"], str(exc), job["lease_generation"], settings.telegram_allowed_user_ids if settings.telegram_ready else ()):
                    log.warning("Discarded stale failure for job %s", job["id"])
                    continue
                if review_ready is not None and job["kind"] in REVIEW_INPUTS:
                    review_ready.set()
                store.event("error", "job_failed", {
                    "job_id": job["id"], "error": str(exc),
                    "lane": job.get("lane", "operations"), "worker_id": worker_id,
                })
                log.exception("Job %s failed", job["id"])
            finally:
                store.wake_workers()
                stop_heartbeat.set()
                heartbeat.join(timeout=2)
        except Exception:
            log.exception("Worker %s loop error", worker_id)
            stop_event.wait(2)


def main():
    s = Settings.from_env()
    logging.basicConfig(
        level=getattr(logging, s.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    log = logging.getLogger("skynet")
    store = Store(s.db_path)
    from .director_core import installed_revision, installed_modules
    log.info("Runtime revision=%s modules=%d default_data_path=%s",
             installed_revision() or "unknown",len(installed_modules()),s.db_path=="/data/skynet.sqlite3")
    if s.director_trial:
        store.trial_backup()
        log.info("Director trial verified local backup before worker startup")
        from .work_probe import planner
        log.info("Director trial configured=%s until=%s",bool(planner(store,s,datetime.now(timezone.utc))),s.probe_until)
    log.info("SQLite ready schema=%d funded_model=%s telegram=%s configured_sources=%d",
             SCHEMA_VERSION, s.funded_model_ready, s.telegram_ready, len(configured_sources(s)))
    if s.telegram_bot_token and not s.telegram_ready:
        log.info("Telegram self-ID only. Owner commands and outbox disabled.")
    from .direct_chat import ready as private_ready
    if private_ready(s):
        owner, = s.telegram_allowed_user_ids
        log.info("Private dialogue enabled=%s expiry=%s paused=%s",
                 bool(store.chat_access(owner)), store.chat_access(owner) or "disabled",store.is_paused())
        metrics = store.dialogue_metrics(owner)
        completed = [row for row in metrics if row["status"] == "done"]
        log.info("Dialogue 30d last100 completed=%d accepted=%d failed=%d",
                 len(completed), sum(bool(row["accepted"]) for row in completed),
                 len(metrics)-len(completed))
    from .owner_plan import restore
    restore(store)
    model = OpenAICompatibleClient(s, store)
    agent = Agent(model, store, s)
    bot = TelegramBot(s, store)
    from .owner_cycle import start as start_owner_cycle
    start_owner_cycle(store, s)
    store.event("info", "runtime_started", {
        "version": "0.4.0-security-branch",
        "model_configured": s.model_ready,
        "telegram_configured": s.telegram_ready,
        "safe_fetch_enabled": bool(s.fetch_allowed_hosts),
        "worker_count": WORKER_COUNT,
        "lane_limits": LANE_LIMITS,
        "commercial_reserved_slots": 4,
        "owner_reserved_slots": 1,
        "background_reserved_slots": 3,
    })
    stop_event = threading.Event()
    review_ready = threading.Event()
    if s.telegram_bot_token:
        threading.Thread(target=bot.poll_forever, name="telegram-poll", daemon=True).start()
    if s.telegram_ready:
        threading.Thread(target=bot.deliver_forever, args=(stop_event,), name="telegram-outbox", daemon=True).start()
    for worker_id in range(WORKER_COUNT):
        threading.Thread(
            target=_worker_loop,
            args=(worker_id + 1, store, agent, bot, s, log, stop_event, review_ready),
            name=f"skynet-worker-{worker_id + 1}",
            daemon=True,
        ).start()
    threading.Thread(target=processes.report,args=(store,s,stop_event),name="process-monitor",daemon=True).start()
    next_brief_check = 0.0
    next_market_check = 0.0
    last_backup_date = None
    next_backup_attempt = 0.0
    next_learning = 0.0
    next_sales = 0.0
    next_desk = 0.0
    next_build = 0.0
    last_daily_date = None
    last_commercial_date = None
    collection_ids = []
    last_evidence_date = None
    next_digest_attempt = 0.0
    next_evidence_attempt = 0.0
    while True:
        # Consume before reading state. Events arriving during the read stay set.
        completed = review_ready.is_set()
        if completed:
            review_ready.clear()
        now = datetime.now(timezone.utc)
        if (s.project_feed or s.extra_feeds) and time.monotonic() >= next_market_check:
            next_market_check = time.monotonic() + 60
            try:
                from .market import schedule, enabled
                for feed in enabled(s):
                    schedule(store, s, now, feed)
            except Exception as exc:
                log.warning("Project feed scheduler error=%s", type(exc).__name__)
        if time.monotonic() >= next_brief_check:
            next_brief_check = time.monotonic() + 300
            try:
                schedule_briefs(store, s, now)
                if daily_review(store, s, now):
                    log.info("Local director review saved")
            except Exception as exc:
                log.warning("Brief scheduler failed: %s", type(exc).__name__)
        if last_backup_date != now.date().isoformat() and time.monotonic() >= next_backup_attempt:
            try:
                store.create_backup(now)
                last_backup_date = now.date().isoformat()
                log.info("Verified daily SQLite backup for %s", last_backup_date)
                store.event("info", "local_backup_verified", {"date": last_backup_date})
            except Exception as exc:
                log.warning("Local backup failed: %s", type(exc).__name__)
                store.event("error", "local_backup_failed", {"error_type": type(exc).__name__})
                next_backup_attempt = time.monotonic() + 300
        if (last_backup_date == now.date().isoformat() and s.telegram_ready
                and time.monotonic() >= next_learning and not store.is_paused()):
            try:
                from .learning import update
                update(store, s, now)
                next_learning = time.monotonic() + 300
            except Exception as exc:
                log.warning("Learning review failed type=%s",type(exc).__name__)
                next_learning = time.monotonic() + 300
        if (last_backup_date == now.date().isoformat() and s.telegram_ready
                and time.monotonic() >= next_sales and not store.is_paused()):
            next_sales = time.monotonic() + 60
            try:
                from .sales import update as prepare_sales
                prepare_sales(store,s,now)
                from .work_probe import schedule as schedule_probes
                schedule_probes(store,s,now)
                from .trial import schedule as schedule_trial
                schedule_trial(store,s,now)
            except Exception as exc:
                log.warning("Sales cycle failed type=%s",type(exc).__name__)
        if (last_backup_date == now.date().isoformat() and s.telegram_ready
                and time.monotonic() >= next_desk and not store.is_paused()):
            next_desk = time.monotonic() + 300
            try:
                from .desk_loop import schedule as schedule_desk
                schedule_desk(store,s,now)
            except Exception as exc:
                log.warning("Desk scheduler failed type=%s",type(exc).__name__)
        if (last_backup_date == now.date().isoformat() and s.telegram_ready
                and (completed or time.monotonic()>=next_build) and not store.is_paused()):
            if completed:
                log.info("Local development review after settled job")
            next_build = time.monotonic()+300
            from .workshop import tick
            from .release import check_head
            try:
                from .owner_plan import refresh
                with processes.track("github"):
                    refresh(store)
                    check_head(store,now,s)
            except Exception as exc:
                log.warning("GitHub ref check unavailable type=%s",type(exc).__name__)
            else:
                try:
                    from .self_build import wake
                    wake(store, s)
                except Exception as exc:
                    log.warning("SelfBuild startup failed type=%s",type(exc).__name__)
            for owner in s.telegram_allowed_user_ids:
                try:
                    with processes.track("build"):
                        tick(store,s,owner)
                except Exception as exc:
                    log.warning("Build cycle failed type=%s",type(exc).__name__)
            try:
                from .development import publish
                publish(store,s,now)
            except Exception as exc:
                log.warning("Development signal failed type=%s",type(exc).__name__)
        if (now.hour >= s.daily_hour_utc and last_daily_date != now.date().isoformat()
                and not s.cached_digest and s.funded_model_ready and not store.is_paused()):
            jid = store.enqueue(
                "daily_research", {"date": now.date().isoformat()},
                lane="research", priority=200,
                idempotency_key=f"daily-research:{now.date().isoformat()}",
            )
            store.event("info", "daily_job_scheduled", {"job_id": jid})
            last_daily_date = now.date().isoformat()
        if now.hour >= s.daily_hour_utc and last_evidence_date != now.date().isoformat() and time.monotonic() >= next_evidence_attempt and not store.is_paused():
            try:
                collection_ids = schedule_evidence(store, s, now)
                if collection_ids:
                    store.event("info", "source_collection_scheduled", {"job_ids": collection_ids})
                last_evidence_date = now.date().isoformat()
            except Exception as exc:
                log.warning("Source scheduler failed: %s", type(exc).__name__)
                next_evidence_attempt = time.monotonic()+300
        if (s.cached_digest and last_evidence_date == now.date().isoformat()
                and last_daily_date != last_evidence_date and time.monotonic() >= next_digest_attempt):
            try:
                if schedule_digest(store, s, now, collection_ids):
                    last_daily_date = last_evidence_date
                next_digest_attempt = time.monotonic() + 15
            except Exception as exc:
                log.warning("Digest scheduling failed: %s", type(exc).__name__)
                next_digest_attempt = time.monotonic() + 300
        if now.hour >= s.daily_hour_utc and last_commercial_date != now.date().isoformat() and not store.is_paused():
            try:
                jobs = schedule_commercial_reviews(store, s, now)
                if jobs:
                    store.event("info", "commercial_reviews_scheduled", {"job_ids": jobs})
                last_commercial_date = now.date().isoformat()
            except Exception:
                log.exception("Commercial scheduling failed")
                time.sleep(30)
        review_ready.wait(2)


if __name__ == "__main__":
    main()
