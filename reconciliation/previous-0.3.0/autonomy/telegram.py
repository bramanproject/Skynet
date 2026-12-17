"""Optional owner-only Telegram control and notification channel."""
from __future__ import annotations
import json, os, urllib.parse, urllib.request, urllib.error

class TelegramBot:
    def __init__(self, store):
        self.store=store; self.token=os.getenv('TELEGRAM_BOT_TOKEN',''); self.pairing=os.getenv('TELEGRAM_PAIRING_CODE','')
    def _call(self, method, payload):
        req=urllib.request.Request('https://api.telegram.org/bot'+self.token+'/'+method,
            data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
        with urllib.request.urlopen(req,timeout=8) as r: return json.loads(r.read().decode())
    def send(self, text):
        chat=self.store.get_setting('owner_chat_id')
        if not self.token or not chat: return
        try: self._call('sendMessage',{'chat_id':chat,'text':text[:3900]})
        except Exception: pass
    def poll(self):
        if not self.token: return
        offset=int(self.store.get_setting('telegram_offset','0'))
        try: data=self._call('getUpdates',{'offset':offset,'timeout':1,'allowed_updates':['message']})
        except Exception: return
        for update in data.get('result',[]):
            self.store.set_setting('telegram_offset',int(update['update_id'])+1)
            msg=update.get('message') or {}; chat=msg.get('chat') or {}; chat_id=str(chat.get('id',''))
            text=(msg.get('text') or '').strip()
            if not chat_id or not text: continue
            owner=self.store.get_setting('owner_chat_id')
            if text.startswith('/start'):
                supplied=text.partition(' ')[2].strip()
                if owner is None and self.pairing and supplied==self.pairing:
                    self.store.set_setting('owner_chat_id',chat_id)
                    self.send('Skynet подключён. Этот Telegram-чат закреплён как владелец. Команды: /task, /status, /pause, /resume, /help.')
                elif owner==chat_id: self.send('Skynet уже подключён к этому чату. /help — команды.')
                else: self._call('sendMessage',{'chat_id':chat_id,'text':'Доступ запрещён. Используй /start с секретным кодом сопряжения, который задан владельцем в настройках сервера.'})
                continue
            if owner!=chat_id:
                self._call('sendMessage',{'chat_id':chat_id,'text':'Доступ запрещён.'}); continue
            if text.startswith('/task '):
                prompt=text[6:].strip()
                if not prompt: self.send('Добавь описание задачи после /task')
                else:
                    tid=self.store.enqueue('Telegram task',prompt)
                    self.send(f'Задача #{tid} добавлена в очередь.')
            elif text=='/status':
                tasks=self.store.list_tasks(8)
                if not tasks: self.send('Очередь пока пуста.')
                else: self.send('\n'.join(f"#{x['id']} · {x['status']} · {x['title']}" for x in tasks))
            elif text=='/pause':
                self.store.set_setting('worker_paused','1'); self.send('Worker приостановлен. Уже выполняющаяся задача завершится.')
            elif text=='/resume':
                self.store.set_setting('worker_paused','0'); self.send('Worker возобновлён.')
            elif text=='/help':
                self.send('/task текст — поставить задачу\n/status — последние задачи\n/pause — остановить новые задачи\n/resume — продолжить\n/help — помощь')
            else: self.send('Неизвестная команда. /help')
