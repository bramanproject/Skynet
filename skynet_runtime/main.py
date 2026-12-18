import logging
import threading
import time
from datetime import datetime,timezone
from .agent import Agent
from .config import Settings
from .model_guarded import OpenAICompatibleClient
from .store import Store
from .telegram import TelegramBot

LEASE_HEARTBEAT_SECONDS = 30 * 60


def _renew_lease_while_running(store, job_id, stop_event, log):
    while not stop_event.wait(LEASE_HEARTBEAT_SECONDS):
        try:
            if not store.renew_job_lease(job_id):
                log.warning("Job lease no longer owned; heartbeat stopped for job %s", job_id)
                return
        except Exception:
            log.exception("Job lease heartbeat failed for job %s", job_id)
            return


def main():
    s=Settings.from_env();logging.basicConfig(level=getattr(logging,s.log_level,logging.INFO),format='%(asctime)s %(levelname)s %(message)s');log=logging.getLogger('skynet')
    store=Store(s.db_path);model=OpenAICompatibleClient(s,store);agent=Agent(model,store,s);bot=TelegramBot(s,store)
    store.event('info','runtime_started',{'version':'0.4.0-security-branch','model_configured':s.model_ready,'telegram_configured':s.telegram_ready,'safe_fetch_enabled':bool(s.fetch_allowed_hosts)})
    if s.telegram_ready:threading.Thread(target=bot.poll_forever,name='telegram-poll',daemon=True).start()
    last_daily_date=None
    while True:
        now=datetime.now(timezone.utc)
        if now.hour==s.daily_hour_utc and last_daily_date!=now.date().isoformat():
            jid=store.enqueue('daily_research',{'date':now.date().isoformat()});store.event('info','daily_job_scheduled',{'job_id':jid});last_daily_date=now.date().isoformat()
        if not store.is_paused():
            job=store.next_job()
            if job:
                stop_heartbeat=threading.Event()
                heartbeat=threading.Thread(
                    target=_renew_lease_while_running,
                    args=(store,job['id'],stop_heartbeat,log),
                    name=f'lease-heartbeat-{job["id"]}',
                    daemon=True,
                )
                heartbeat.start()
                try:
                    result=agent.run_job(job)
                    stop_heartbeat.set();heartbeat.join(timeout=2)
                    store.finish_job(job['id'],result);store.event('info','job_completed',{'job_id':job['id'],'kind':job['kind']})
                    if s.telegram_ready:
                        payload = job.get("payload") or {}
                        target_chat = payload.get("telegram_chat_id")
                        target_user = payload.get("telegram_user_id")
                        if target_chat and target_user in s.telegram_allowed_user_ids and target_chat == target_user:
                            recipients = [target_chat]
                        elif job.get("kind") == "daily_research":
                            recipients = list(s.telegram_allowed_user_ids)
                        else:
                            recipients = []
                        for chat_id in recipients:
                            try:
                                bot.send(chat_id, f"Skynet: задача #{job['id']} завершена\\n\\n{result}")
                            except Exception:
                                log.exception("Telegram result delivery failed")
                except Exception as exc:
                    stop_heartbeat.set();heartbeat.join(timeout=2)
                    store.fail_job(job['id'],str(exc));store.event('error','job_failed',{'job_id':job['id'],'error':str(exc)});log.exception('Job failed')
                    if s.telegram_ready:
                        payload = job.get("payload") or {}
                        target_chat = payload.get("telegram_chat_id")
                        target_user = payload.get("telegram_user_id")
                        if target_chat and target_user in s.telegram_allowed_user_ids and target_chat == target_user:
                            try:
                                bot.send(target_chat, f"Skynet: задача #{job['id']} завершилась с ошибкой.\\n{str(exc)[:1000]}")
                            except Exception:
                                log.exception("Telegram failure notification failed")
                finally:
                    stop_heartbeat.set()
        time.sleep(2)
if __name__=='__main__':main()
