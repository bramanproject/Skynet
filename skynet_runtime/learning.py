"""Local capability checks and gap discovery. No prompts, customer text or outbound I/O."""
from datetime import timezone
import logging
from .market import enabled, FEEDS
from .model_choice import local

SKILLS = {
    "dialogue-routing": ("Понимание вопроса о коде", "1.0.0", "skynet_runtime.director_core.code_question"),
    "dialogue-output": ("Чистота ответа модели", "1.0.0", "skynet_runtime.director_core.safe_reply"),
    "director-control": ("Управление мастерской", "1.0.0", "skynet_runtime.workshop.intent"),
    "crm-csv": ("Проверка CSV", "1.0.0", "pilots.crm_audit.audit"),
    "queue-recovery": ("Восстановление очереди", "1.0.0", "skynet_runtime.checkpoints.exercise"),
    "invoice-queue": ("Очередь счетов", "1.0.0", "skynet_runtime.invoice_worker.exercise"),
    "invoice-check": ("Сверка счетов", "1.0.0", "pilots.invoice_review.reconcile"),
    "order-screen": ("Риски заказов", "1.0.0", "skynet_runtime.model_choice.local"),
    "order-margin": ("Расчёт заказа", "1.0.0", "skynet_runtime.director.estimate"),
}
GAPS = {
    "market-coverage": ("Мало подходящих заказов", "Сравнить причины отсева и проверить дополнительную открытую площадку. Не отключать фильтры."),
    "market-authorized-access": ("Доступ к площадкам", "Найти официальный API или разрешённую выгрузку. Проверить права и стоимость."),
    "market-verification": ("Проверка сайтом", "Найти поддерживаемый способ продолжить сессию и проверить результат у сервиса."),
    "market-feed-format": ("Чтение источников", "Сверить формат ответов с документацией и обновить тесты чтения."),
}
GAPS.update({"repair-"+key: ("Исправить навык «"+v[0]+"»",
    "Воспроизвести сбой по дате на учебных данных и проверить исправление отдельно.") for key,v in SKILLS.items()})
STEPS = {"observe":"собираю подтверждения", "backlog":"предложение в очереди",
         "knowledge":"сначала проверить известное решение", "inspect":"проверить имеющийся модуль и его статус",
         "reuse":"проверить применимость активного инструмента", "decided":"решение уже принято, дубль не создан"}
WHY = {"denied":"отказ в доступе, причина не установлена", "challenge":"сайт запросил проверку",
       "html":"вместо данных пришла веб-страница", "redirect":"остановлено перенаправление",
       "format":"изменился формат данных","size":"ответ превышает лимит","unavailable":"нет ответа нужного формата"}


def exercise(key, seed):
    # Known invariants with varying amounts and positions. This is a regression check, not an LLM score.
    from .skill_review import condition
    n = 2 + seed % 37
    if key == "dialogue-routing":
        from .director_core import code_question
        name = f"module_{n}.py"
        return (condition("file-name", code_question("покажи файл " + name) == name)
                and condition("path-boundary", code_question("покажи ../" + name) is None)
                and condition("module-list", code_question("покажи свои модули") == "files"))
    if key == "dialogue-output":
        from .director_core import safe_reply
        plain = f"В очереди {n} задач"
        return (condition("plain", safe_reply(plain) == plain) and condition("markup", all(plain not in safe_reply(tag + plain)
                for tag in ("<tool_calls>", "<｜DSML｜invoke>", "<invoke name=abc>"))))
    if key == "director-control":
        from .workshop import intent
        return (condition("start", intent("скайнет, запусти мастерскую") is True) and condition("stop", intent("останови мастерскую") is False)
                and condition("negation", intent("не запускай мастерскую") is None)
                and condition("publish", intent("строй скайнет и опубликуй") is None))
    if key == "crm-csv":
        from pilots.crm_audit import audit
        rows = [f"case{i}@example.test;{n}" for i in range(5)]
        pos = seed % 4
        rows[pos] = "one@example.test;10"
        rows[4] = "ONE@example.test;"
        got = audit(("email;amount\n"+"\n".join(rows)).encode()).splitlines()[1:]
        expected = [f"{i};ok" for i in range(1,6)]
        expected[pos] = f"{pos+1};email_repeated"
        expected[4] = "5;amount_missing|email_repeated"
        return got == expected
    if key == "queue-recovery":
        from .checkpoints import exercise as recovery_test
        return recovery_test(seed)
    if key == "invoice-queue":
        from .invoice_worker import exercise as invoice_test
        return invoice_test(seed)
    if key == "invoice-check":
        from pilots.invoice_review import reconcile
        raw = f"sku;unit;qty;price;amount\nA;kg;{n};10;{10*n+1}".encode()
        return reconcile(raw,str(10*n),{("A","kg"):("9","11")}) == {
            "records":1,"review":[{"line":1,"flags":["math"]}],"total_status":"mismatch"}
    if key == "order-screen":
        base = f"Проверить {n} строк CSV"
        return all(condition(code,local(base+extra)[0]==want) for code,extra,want in (
            ("screen-draft","","draft"),("screen-closed",", заказ закрыт","skip"),
            ("screen-deposit",", нужен залог","reject"),
            ("screen-fee",", отклик стоит 50 рублей","approval"),
            ("screen-review",", обойти капчу","review")))
    if key == "order-margin":
        from .director import estimate
        value = estimate(f"заказ {n*100}, комиссия 15%, расходы {n}")
        return condition("margin-net", f"— {84*n}.00 ₽." in value)
    return False


def blockers(store, settings):
    return [(key,state) for key in enabled(settings) if
            (state:=store.market_state(key)).get("status") in ("blocked","format","size","unavailable")]


def update(store, settings, now):
    if store.is_paused():
        return False
    if now.utcoffset() is None:
        raise ValueError("Expected aware timestamp")
    day = now.astimezone(timezone.utc).date()
    previous = store.learning_snapshot()
    versions = {key:v[1] for key,v in SKILLS.items()}
    run = previous.get("day") != str(day) or previous.get("versions") != versions
    checks = {}
    if run:
        from .skill_review import examine
        uncertain = set()
        failures = {}
        checks = examine(exercise,day.toordinal(),uncertain=uncertain,failures=failures)
    else:
        failures = previous.get("failures", {})
        checks = previous["checks"]
    history = previous.get("history",[])[:]
    if previous and previous["day"] != str(day):
        record = {k:previous[k] for k in ("day","checks","versions")}
        record["failures"] = previous.get("failures", {})
        if "lab" in previous:
            record["lab"] = previous["lab"]
        history.append(record)
    history = history[-29:]
    from .skill_review import failure_days, packet, replay
    snapshot = dict(day=str(day),checks=checks,versions=versions,history=history,failures=failures)
    evidence = {}
    for key,passed in checks.items():
        if not passed:
            evidence["repair-"+key] = failure_days(snapshot,key,versions[key])
    for source in enabled(settings):
        feed = store.market_state(source)
        if (feed.get("status")=="ok" and feed.get("dry_runs",0)>=3
                and 0<=now.timestamp()-feed.get("success",0)<7200):
            evidence.setdefault("market-coverage",set()).add(FEEDS[source][2])
    for source,state in blockers(store,settings):
        if state.get("reason") == "challenge":
            gap = "market-verification"
        elif state["status"] == "blocked":
            gap = "market-authorized-access"
        elif state["status"] in ("format","size"):
            gap = "market-feed-format"
        else:
            continue
        evidence.setdefault(gap,set()).add(FEEDS[source][2])
    gaps = {k:(*GAPS[k],sorted(v)) for k,v in evidence.items()}
    snapshot["evidence"] = {k:sorted(v) for k,v in evidence.items()}
    from .agenda import preferences
    choices = preferences()
    snapshot["replay"] = (replay(packet(snapshot, SKILLS, choices=choices), exercise, day.toordinal(), uncertain)
                          if run else previous.get("replay", {}))
    from .skill_lab import compare, refresh, VERSION
    lab = previous.get("lab",{})
    if run or lab.get("version") != VERSION:
        try:
            lab = compare(day.toordinal())
        except Exception:
            lab = {"version":VERSION,"error":True}
    snapshot["lab"] = lab
    try:
        snapshot["preferences"] = refresh(store,settings,previous.get("preferences",{}))
    except Exception:
        logging.getLogger("skynet").warning("Skill lab feedback unavailable")
        snapshot["preferences"] = {}
    if not store.apply_learning(previous,snapshot,SKILLS if run else {},gaps,
                                repairs={"repair-"+key: GAPS["repair-"+key] for key in SKILLS},
                                mentor_packet=lambda state: packet(state, SKILLS, choices=choices)):
        return False
    if snapshot["evidence"] != previous.get("evidence",{}):
        for gap,refs in snapshot["evidence"].items():
            logging.getLogger("skynet").info("Skill lab gap=%s observations=%d action=%s",
                gap,len(refs),snapshot["actions"][gap])
    if lab.get("error"):
        logging.getLogger("skynet").warning("Skill lab failed")
    else:
        logging.getLogger("skynet").info("Skill lab choice=%s baseline=%d candidate=%d total=%d passed=%s",
            lab["choice"],lab["baseline"]["correct"],lab["candidate"]["correct"],
            lab["candidate"]["total"],lab["passed"])
    logging.getLogger("skynet").info("Skills checked=%d passed=%d gaps=%d backlog=%d",
        len(checks),sum(checks.values()),len(gaps),list(snapshot["actions"].values()).count("backlog"))
    return True


def priority(store):
    state = store.learning_snapshot()
    if not state:
        return ""
    if "lab" in state and not state["lab"].get("passed"):
        return "Развитие · проверить эксперимент с источниками. /lab"
    from .skill_review import failure_days
    # Rank only current episodes. Registry order breaks ties after a restart.
    failed = [k for k in SKILLS if state["checks"].get(k) is False
              and state["actions"].get("repair-"+k) != "decided"]
    if failed:
        from .agenda import preferences, rank
        choices = preferences()
        key = min(failed, key=lambda k: (rank(k, choices), -len(failure_days(state, k, SKILLS[k][1]))))
        return "Развитие · проверить сбой навыка «"+SKILLS[key][0]+"». /learn"
    for key,action in sorted(state["actions"].items(),key=lambda pair:pair[1]=="observe"):
        if key.startswith("repair-") and action == "decided":
            continue
        return f"Развитие · {GAPS[key][0]} — {STEPS[action]}. /learn"
    if any(state["checks"].get(k) is False for k in SKILLS):
        return "Развитие · по сбоям уже принято решение. /learn"
    return "Развитие · учебные проверки пройдены. /learn"


def report(store,settings,owner):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    state = store.learning_snapshot()
    if not state:
        return "Ожидается первая проверка навыков после резервного копирования."
    lines = [f"Самопроверка · {state['day']} UTC", "Проверены программы на учебных данных."]
    counts = store.repair_counts({"repair-"+k: GAPS["repair-"+k] for k in SKILLS})
    lines.append(f"Исправления навыков · в очереди {counts['proposed']} · в истории {counts['historical']}")
    for key,passed in state["checks"].items():
        if key not in SKILLS:
            continue
        lines.append(SKILLS[key][0]+(" · пройдено" if passed else " · ошибка"))
    if state["history"]:
        old = state["history"][-1]
        for key,passed in old["checks"].items():
            if key in SKILLS and key in state["checks"] and state["checks"][key]!=passed:
                lines.append(SKILLS[key][0]+(" · новый сбой" if passed else " · снова проходит"))
    for key in state.get("archived_repairs", []):
        if key[7:] in SKILLS:
            lines.append(SKILLS[key[7:]][0]+" · предыдущая серия сбоев перенесена в историю.")
    for key,action in state["actions"].items():
        label,plan = GAPS[key]
        unit = "дней со сбоем" if key.startswith("repair-") else "сайтов"
        lines.append(f"{label} · {unit} {len(state['evidence'][key])}. {STEPS[action].capitalize()}.")
        if action in ("backlog","observe"):
            lines.append(plan)
    if "lab" in state:
        lines.append("Сравнение способов отбора и твои оценки — /lab.")
    lines.append("Проверки и предложения без изменения модели, прав и бюджета. Препятствия — /access.")
    return "\n".join(lines)


def access(store,settings,owner):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    lines = ["Доступ к источникам"]
    for key,state in blockers(store,settings):
        reason = WHY.get(state.get("reason"),WHY.get(state["status"],"нужна диагностика"))
        lines.append(f"{FEEDS[key][0]} · {reason}. "+("Запросы остановлены." if state.get("blocked") else "Повтор с задержкой."))
    if len(lines)==1:
        lines.append("Зафиксированных препятствий нет.")
    handoffs = [row for row in store.list_pending_human_handoffs(owner) if row["expires_at"]>store.now()]
    if handoffs:
        for row in handoffs[:5]:
            lines.append(f"Задача №{row['job_id']} · ожидается проверка. Подтверждение возможно только через сервис.")
    else:
        lines.append("Проверок, которые можно продолжить в твоей сессии, сейчас нет.")
    lines.append("Остальные источники работают по своему расписанию. Результаты — /work.")
    return "\n".join(lines)
