"""Bounded local skill evolution. Only numeric profiles survive the exercise."""
import csv
import io
import itertools
from datetime import timezone
from pilots.crm_audit import audit

VERSION = 1
# A profile selects a subset of normalizers. No generated code or remote input.
DELIMITER, RUSSIAN, REORDER = 1, 2, 4
ALIAS = {"почта":"email", "сумма":"amount", "сумма сделки":"amount",
         "электронная почта":"email","e-mail":"email"}


def normalize(raw, profile):
    if type(profile) is not int or not 0 <= profile < 8 or len(raw)>16384 or b"\0" in raw:
        raise ValueError
    if not profile:
        return raw
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    sep = ";"
    if profile & DELIMITER:
        # Use the same CR, LF and CRLF boundaries as the CSV reader.
        head = stream.readline()
        stream.seek(0)
        options = [s for s in (";",",","\t") if s in head]
        if len(options)!=1:
            raise ValueError
        sep, = options
    reader = csv.reader(stream, delimiter=sep, strict=True)
    fields = next(reader,[])
    if profile & RUSSIAN:
        fields = [ALIAS.get(x.strip().casefold(),x.strip().casefold()) for x in fields]
    reverse = fields==["amount","email"] and profile & REORDER
    if not reverse and fields!=["email","amount"]:
        raise ValueError
    result = io.StringIO(newline="")
    writer = csv.writer(result,delimiter=";")
    writer.writerow(["email","amount"])
    for row in reader:
        if len(row)!=2:
            raise ValueError
        writer.writerow(row[::-1] if reverse else row)
    return result.getvalue().encode()


def cases(seed, holdout):
    # Labels are specified independently of the normalizers.
    aliases = ("Электронная почта","Сумма сделки") if holdout else ("Почта","Сумма")
    for sep,names,reverse in itertools.product((";", "\t" if holdout else ","), (("email","amount"),aliases), (False,True)):
        address = f"user{seed}@example.test"
        rows = [names,(address,str(seed)), (address.upper(),"0"), ("bad","")]
        out = io.StringIO(newline="")
        writer = csv.writer(out,delimiter=sep)
        for row in rows:
            writer.writerow(row[::-1] if reverse else row)
        yield out.getvalue().encode(), "record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n3;email_format|amount_missing\n"
    # Keep LF in training and exercise a CR-only export on recertification.
    decimal = (b"email;amount\rcheck@example.test;0,25" if holdout else
               b"email;amount\nok@example.test;77,10")
    yield decimal, "record;checks\n1;ok\n"
    for invalid in ("email;email\na;b","email;amount\na;b;c","email,amount\n\"a,b",
                    "email;amount;phone\na;b;c","unknown;amount\na;1","email;amount\na;1\0"):
        yield invalid.encode(),None


def score(profile, tasks):
    solved = set()
    for i,(raw,expected) in enumerate(tasks):
        try:
            got = audit(normalize(raw,profile))
        except (ValueError,csv.Error):
            got = None
        if got == expected:
            solved.add(i)
    return solved


def active(record):
    profile = record.get("profile")
    return profile if (record.get("version")==VERSION and type(profile) is int
                       and 0<=profile<8 and record.get("verified") is True) else 0


def advance(previous, now):
    day = now.astimezone(timezone.utc).date()
    if previous.get("version")==VERSION and previous.get("day")==str(day):
        return previous
    seed = day.toordinal()
    train = list(cases(seed,False))
    test = list(cases(seed+1,True))
    current = active(previous)
    results = {p:score(p,train) for p in range(8)}
    best = max(results,key=lambda p:(len(results[p]),-p.bit_count()))
    baseline, incumbent = score(0,test),score(current,test)
    candidate = score(best,test)
    valid = len(candidate)==len(test) and len(results[best])==len(train)
    if valid and candidate > incumbent and results[best]>=results[current]:
        choice,action = best,"promote"
    elif len(incumbent)!=len(test) or len(results[current])!=len(train):
        choice,action = 0,"rollback" if current else "reject"
    else:
        choice,action = current,"keep"
    log = previous.get("history",[])[-13:]
    log.append([str(day),action,choice,len(candidate)])
    return dict(version=VERSION,day=str(day),profile=choice,verified=action in ("promote","keep"),
                baseline=len(baseline),tested=len(test),passed=len(score(choice,test)),
                action=action,history=log)


def summary(record):
    if not record:
        return "Цикл проверки навыка ещё не завершён."
    action = {"promote":"улучшение применено","keep":"повторная проверка пройдена",
              "rollback":"возврат к базовому режиму","reject":"изменение отклонено"}.get(record.get("action"),"нет оценки")
    return (f"Telegram /csv · {action}. Учебные проверки за {record['day']} UTC · "
            f"базовый режим {record['baseline']}/{record['tested']}, текущий {record['passed']}/{record['tested']}. "
            + ("Поддерживаются русские заголовки, табуляция, запятая и обратный порядок колонок."
               if active(record)==7 else ""))
