import logging
import threading
import time
from datetime import datetime,timezone
from .agent import Agent
from .config import Settings
from .commercial_scheduler import schedule_commercial_reviews
from .model_guarded import OpenAICompatibleClient
from .store import Store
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


WORKER_COUNT = 4
LANE_LIMITS = {"revenue": 2, "delivery": 2, "operations": 1, "engineering": 1, "research": 1, "core": 1}


def _worker_loop(worker_id, store, agent, bot, settings, log, stop_event):
    while not stop_event.is_set():
        try:
            if store.is_paused():
                stop_event.wait(1)
                continue
            job = store.next_job(
                max_active=WORKER_COUNT,
                commercial_reserve=2,
                owner_reserve=1,
                lane_limits=LANE_LIMITS,
            )
            if not job:
                stop_event.wait(0.5)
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
                result = agent.run_job(job)
                if not store.finish_job(job["id"], result, job["lease_generation"]):
                    log.warning("Discarded stale result for job %s", job["id"])
                    continue
                store.event("info", "job_completed", {
                    "job_id": job["id"], "kind": job["kind"],
                    "lane": job.get("lane", "operations"), "worker_id": worker_id,
                })
                if settings.telegram_ready:
                    payload = job.get("payload") or {}
                    target_chat = payload.get("telegram_chat_id")
                    target_user = payload.get("telegram_user_id")
                    if target_chat and target_user in settings.telegram_allowed_user_ids and target_chat == target_user:
                        recipients = [target_chat]
                    elif job.get("kind") == "daily_research" or (job.get("kind") == "opportunity_review" and payload.get("scheduled") is True):
                        recipients = list(settings.telegram_allowed_user_ids)
                    else:
                        recipients = []
                    for chat_id in recipients:
                        try:
                            bot.send(chat_id, f"Skynet: задача #{job['id']} завершена\n\n{result}")
                        except Exception:
                            log.exception("Telegram result delivery failed")
            except Exception as exc:
                if not store.fail_job(job["id"], str(exc), job["lease_generation"]):
                    log.warning("Discarded stale failure for job %s", job["id"])
                    continue
                store.event("error", "job_failed", {
                    "job_id": job["id"], "error": str(exc),
                    "lane": job.get("lane", "operations"), "worker_id": worker_id,
                })
                log.exception("Job %s failed", job["id"])
                if settings.telegram_ready:
                    payload = job.get("payload") or {}
                    target_chat = payload.get("telegram_chat_id")
                    target_user = payload.get("telegram_user_id")
                    if target_chat and target_user in settings.telegram_allowed_user_ids and target_chat == target_user:
                        try:
                            bot.send(target_chat, f"Skynet: задача #{job['id']} завершилась с ошибкой.\n{str(exc)[:1000]}")
                        except Exception:
                            log.exception("Telegram failure notification failed")
            finally:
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
    model = OpenAICompatibleClient(s, store)
    agent = Agent(model, store, s)
    bot = TelegramBot(s, store)
    store.event("info", "runtime_started", {
        "version": "0.4.0-security-branch",
        "model_configured": s.model_ready,
        "telegram_configured": s.telegram_ready,
        "safe_fetch_enabled": bool(s.fetch_allowed_hosts),
        "worker_count": WORKER_COUNT,
        "lane_limits": LANE_LIMITS,
        "commercial_reserved_slots": 2,
        "owner_reserved_slots": 1,
        "background_reserved_slots": 1,
    })
    if s.telegram_ready:
        threading.Thread(target=bot.poll_forever, name="telegram-poll", daemon=True).start()
    stop_event = threading.Event()
    for worker_id in range(WORKER_COUNT):
        threading.Thread(
            target=_worker_loop,
            args=(worker_id + 1, store, agent, bot, s, log, stop_event),
            name=f"skynet-worker-{worker_id + 1}",
            daemon=True,
        ).start()
    last_daily_date = None
    last_commercial_date = None
    while True:
        now = datetime.now(timezone.utc)
        if (now.hour >= s.daily_hour_utc and last_daily_date != now.date().isoformat()
                and s.funded_model_ready and not store.is_paused()):
            jid = store.enqueue(
                "daily_research", {"date": now.date().isoformat()},
                lane="research", priority=200,
                idempotency_key=f"daily-research:{now.date().isoformat()}",
            )
            store.event("info", "daily_job_scheduled", {"job_id": jid})
            last_daily_date = now.date().isoformat()
        if now.hour >= s.daily_hour_utc and last_commercial_date != now.date().isoformat() and not store.is_paused():
            try:
                jobs = schedule_commercial_reviews(store, s, now)
                if jobs:
                    store.event("info", "commercial_reviews_scheduled", {"job_ids": jobs})
                last_commercial_date = now.date().isoformat()
            except Exception:
                log.exception("Commercial scheduling failed")
                time.sleep(30)
        time.sleep(2)


if __name__ == "__main__":
    main()
