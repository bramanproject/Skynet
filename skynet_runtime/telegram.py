import json
import logging
import time
import urllib.parse
import urllib.request
log=logging.getLogger(__name__)

class TelegramBot:
    def __init__(self,settings,store):self.s=settings;self.store=store;self.offset=0
    def _api(self,method,payload=None,timeout=40):
        req=urllib.request.Request(f"https://api.telegram.org/bot{self.s.telegram_bot_token}/{method}",data=urllib.parse.urlencode(payload or {}).encode(),method="POST")
        with urllib.request.urlopen(req,timeout=timeout) as r:result=json.loads(r.read().decode())
        if not result.get('ok'):raise RuntimeError(f"Telegram API error: {result}")
        return result.get('result')
    def send(self,chat_id,text):
        for i in range(0,len(text),3900):self._api("sendMessage",{"chat_id":chat_id,"text":text[i:i+3900]})
    def _handle(self,update):
        msg=update.get('message') or {}; chat=msg.get('chat') or {}; sender=msg.get('from') or {}; chat_id=chat.get('id'); uid=sender.get('id'); text=(msg.get('text') or '').strip()
        if not chat_id or not uid or not text.startswith('/'):return
        if uid not in self.s.telegram_allowed_user_ids:log.warning("Rejected Telegram user id=%s",uid);return
        command,_,arg=text.partition(' '); command=command.split('@')[0].lower()
        if command in ('/start','/help'):self.send(chat_id,"Skynet подключён. Команды: /status, /pause, /resume, /run <задача>, /fetch <https-url>. Fetch работает только по разрешённому списку доменов. Внешние действия заблокированы.")
        elif command=='/status':self.send(chat_id,json.dumps(self.store.status(),ensure_ascii=False,indent=2))
        elif command=='/pause':self.store.set_paused(True);self.store.event('warning','paused_by_owner',{'telegram_user_id':uid});self.send(chat_id,"Пауза включена.")
        elif command=='/resume':self.store.set_paused(False);self.store.event('info','resumed_by_owner',{'telegram_user_id':uid});self.send(chat_id,"Работа возобновлена.")
        elif command=='/run' and arg:job=self.store.enqueue('owner_prompt',{'text':arg[:12000]});self.send(chat_id,f"Задача #{job} поставлена в очередь.")
        elif command=='/fetch' and arg:
            job=self.store.enqueue('fetch_url',{'url':arg[:2048]})
            self.store.event('info','safe_fetch_queued',{'job_id':job,'telegram_user_id':uid})
            self.send(chat_id,f"Безопасная загрузка #{job} поставлена в очередь. Домен должен быть разрешён в SKYNET_FETCH_ALLOWED_HOSTS.")
        else:self.send(chat_id,"Неизвестная команда. Используй /help.")
    def poll_forever(self):
        if not self.s.telegram_ready:log.info("Telegram disabled: token or allowlist missing");return
        while True:
            try:
                for update in self._api('getUpdates',{'offset':self.offset,'timeout':25},35):
                    self.offset=max(self.offset,update.get('update_id',0)+1)
                    try:self._handle(update)
                    except Exception:log.exception("Telegram update failed")
            except Exception:log.exception("Telegram polling failed");time.sleep(5)
