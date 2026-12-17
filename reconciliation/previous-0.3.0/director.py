"""Скайнет. Локальный отчёт одного периода по каналам. Python 3.9+, без сети."""
import csv, sys, re
from decimal import Decimal as D
from pathlib import Path
from collections import defaultdict

FIELDS='source,inquiries,qualified,accepted,paid,revenue,refunds,fees,delivery,ads,tax,owner_minutes'.split(',')

def evaluate(path, fixed, target='70000'):
    def num(s,integer=False):
        if not isinstance(s,str) or not re.fullmatch(r'[0-9]{1,10}'+(r'' if integer else r'(?:[.][0-9]{1,2})?'),s):
            raise ValueError('Заполните все суммы, включая нули. Десятичный разделитель — точка.')
        return D(s)
    overhead=num(fixed)
    goal=num(target)
    seen=set()
    total=defaultdict(int)
    lines=[]
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        table=csv.reader(f)
        if next(table,None)!=FIELDS: raise ValueError('Ожидается заголовок из шаблона')
        for i,row in enumerate(table,2):
            if len(row)!=len(FIELDS):raise ValueError(f'Проверьте столбцы строки {i}')
            src=row[0].strip()
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,32}',src) or src.lower() in seen: raise ValueError(f'Повтор или неверный код канала в строке {i}')
            seen.add(src.lower())
            vals=[num(x,j<4 or j==10) for j,x in enumerate(row[1:])]
            n,q,a,p,r,b,fee,work,ads,tax,time=vals
            if not n>=q>=a>=p or bool(p)!=bool(r) or b>r: raise ValueError(f'Проверьте воронку и оплаты в строке {i}')
            margin=r-b-fee-work-ads-tax
            reason=('нет обращений, проверить канал' if n==0 else 'нет подходящих заявок, проверить аудиторию' if q==0 else 'нет принятых заявок, проверить условия приёмки' if a==0 else 'нет оплат, разобрать отказы и срок оплаты' if p==0 else 'вклад неположительный, не расширять' if margin<=0 else 'вклад положительный, проверить повторяемость и трудозатраты')
            lines.append(f'{src} | {int(p)} оплат | вклад {margin:.2f} руб. | {reason}')
            total['margin']+=margin
            total['minutes']+=time
            total['paid']+=p
    if not seen:return 'Нет наблюдений. Результат неизвестен.'
    result=total['margin']-overhead
    lines.extend([f'После внесённых затрат и общих расходов {result:.2f} руб.',f'До цели {max(D(0),goal-result):.2f} руб.',f'Владелец потратил {total["minutes"]} мин. Его труд не оценён в рублях.', 'Удерживать бюджет до проверки повторяемости. Из одного периода нельзя вывести рост или эффект внедрения.'])
    return '\n'.join(lines)

if __name__=='__main__':
    if len(sys.argv) not in (3,4):sys.exit('python director.py channels.csv общие_расходы [цель]')
    try: print(evaluate(*sys.argv[1:]))
    except (ValueError,OSError,csv.Error) as e:sys.exit('Расчёт остановлен. '+str(e))
