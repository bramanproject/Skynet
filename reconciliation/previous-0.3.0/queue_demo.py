"""Сценарная проверка для вымышленных событий. Ни сети, ни реальных отправок."""
import sqlite3, json, re, sys
from pathlib import Path

EVENTS=[('id_01','hour','yes',2),('id_02','song','no',1),('id_03','human','',0),('id_04','refund','',0),('id_05','unknown','',0),('id_06','song','yes',3),('id_07','mix','',0)]

def route(kind,backing,hours):
    if kind=='human': return 'administrator','Запрос на связь с администратором студии.'
    if kind=='refund': return 'owner_review','Запрос на возврат. Денежная операция не выполнялась.'
    if kind=='mix': return 'draft','Ориентир за сведение одного трека 4500 ₽. Уточните состав дорожек.'
    if kind not in ('hour','song'): return 'administrator','Нестандартная задача. Нужны детали.'
    if backing!='yes': return 'clarify','Нужна помощь с фонограммой или у вас есть готовая? Стоимость пока не определена.'
    if type(hours)!=int or not 1<=hours<=3:return 'clarify','Сколько часов записи планируете?'
    total=2000*hours if kind=='hour' else 7500+max(0,hours-2)*2000
    return 'draft',f'По демонстрационному прайсу ориентир {total} ₽. Время не забронировано.'

def ingest(db, events):
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, event TEXT, stage TEXT, draft TEXT)')
        new=0
        for key,kind,m,h in events:
            if not re.fullmatch(r'id_[0-9]{2,6}',key):raise ValueError('Только идентификаторы демо')
            stage,text=route(kind,m,h)
            payload=json.dumps([kind,m,h])
            ins=db.execute('INSERT OR IGNORE INTO jobs VALUES (?,?,?,?)',(key,payload,stage,text))
            new+=ins.rowcount
            if not ins.rowcount and db.execute('SELECT event FROM jobs WHERE id=?',(key,)).fetchone()[0]!=payload:
                raise ValueError('Событие изменено под прежним ключом. Пакет отменён.')
        return new

if __name__=='__main__':
    db=sqlite3.connect(Path(__file__).with_name('demo.sqlite3'))
    try:
        print('Новых тестовых событий:',ingest(db,EVENTS))
        for k,s,t in db.execute('SELECT id,stage,draft FROM jobs ORDER BY id'):print(k,s,t)
        print('Отправок 0. Списаний 0. Режим демонстрации.')
    finally:db.close()
