from __future__ import annotations
import os, time, traceback
from pathlib import Path
from .store import Store
from .llm import ModelRouter
from .tools import ToolRunner
from .telegram import TelegramBot

WORKSPACE=os.getenv('SKYNET_WORKSPACE','/app/workspace')
DB_PATH=os.getenv('SKYNET_DB','/data/skynet.sqlite3')
POLL_SECONDS=int(os.getenv('POLL_SECONDS','5'))

def main():
    Path(WORKSPACE).mkdir(parents=True,exist_ok=True)
    store=Store(DB_PATH); router=ModelRouter(); tools=ToolRunner(WORKSPACE,store=store); telegram=TelegramBot(store)
    # First-run recurring maintenance task; safe, internal, no customer-facing actions.
    store.add_schedule('daily-project-audit',
      'Inspect the project workspace. Identify broken tests, unfinished work and the single highest-value safe next improvement. Make only small internal code/documentation changes, run tests, and report exact evidence. Do not perform external business actions.',86400) if not store.db.execute("SELECT 1 FROM schedules WHERE name='daily-project-audit'").fetchone() else None
    while True:
        telegram.poll()
        store.due_schedules()
        if store.get_setting('worker_paused','0')=='1':
            time.sleep(POLL_SECONDS); continue
        task=store.claim()
        if not task:
            time.sleep(POLL_SECONDS); continue
        try:
            summary=f"Project root: {WORKSPACE}. Current task ID: {task['id']}. All external side effects are prohibited."
            result=router.run(task['prompt'],tools,summary,store=store)
            store.finish(task['id'],result)
            telegram.send(f"Skynet завершил задачу #{task['id']}: {task['title']}\n\n{result}")
        except Exception as e:
            store.fail(task['id'],f'{type(e).__name__}: {e}\n{traceback.format_exc()}')
            telegram.send(f"Skynet: задача #{task['id']} завершилась ошибкой: {type(e).__name__}: {e}")
        time.sleep(1)

if __name__=='__main__': main()
