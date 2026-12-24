# Context continuity and recovery protocol

**ЭТАП 2 · 24.12.2026.** Начни с [руководства](AUDIT.md), [результатов и 100 критериев](AUDIT_PROGRESS.md) и [пульта №32](https://github.com/bramanproject/Skynet/issues/32). Перед выбором задачи сверь SHA и выполни `python -B resume_audit.py --check`. Более ранние снимки ниже описывают историю.

## 22 декабря 2026 · Весь аудит утверждён, редакция 6

[Оригинал в Word](audits/2026-12-22.docx) · [Полный текст](audits/2026-12-22.md) · [Точка продолжения](AUDIT_PROGRESS.md) · [Журнал подтверждений](skynet_runtime/audit_checkpoint.json) · [Ветки и выпуск](BRANCHES.md)

Перед продолжением открыть [пульт](https://github.com/bramanproject/Skynet/issues/32), сверить рабочую версию по [этапу перехода](BRANCHES.md), текущую ветку и открытые разработки. На базе выпуска №35 (`56a4cd2b`) объединены разработки №36–39 и №41–42. В этой ветке проверены дополнительные возможности по №13–15, 25–26, 44, 47, 62, 64 и 65. На стенде воспроизведено 32 узких результата. По трём пунктам есть частичные подтверждения. Новая версия требует отдельного выпуска. Сверить ветку, последний успешный CI и текущий SHA Railway перед продолжением.

Пункт №15 проверен на стенде. Команда `/memory skynet итог` отмечает явные противоречия и истёкшие сроки. Сравнение ограничено словарём и одинаковой формулировкой объекта. Обе исходные записи остаются в проекте. Срок задаётся в конце записи как «до ГГГГ-ММ-ДД» включительно по UTC. Автоматического выбора решения нет.

По №26 проверены два варианта локальной формы и возврат из предпросмотра без повторного ввода. По №64–65 проверены запас времени, затраты и остаток до налогов при полной оплате. Вероятность заказа в боте остаётся неизвестной. Публикаций и откликов нет.

Следующий шаг №48. Проверить независимое обнаружение дефекта статическим анализом и вторым проверяющим на имитаторе. Реальный вызов модели учитывать отдельно. Независимые направления и критерии перечислены в [журнале](AUDIT_PROGRESS.md).

Запустить `python resume_audit.py --check` из проверенной копии. При отсутствии контекста прочитать исходный документ и журнал. Для каждого направления взять незавершённый результат и проверить зависимости. Не считать все пункты без отметки отсутствующими. Сначала проверить код. На изменившемся доказательстве остановить зачёт только его области. Зафиксировать достигнутую границу и следующий проверяемый результат, обновить соответствующие записи и контрольные суммы только после содержательной проверки. Сформировать `AUDIT_PROGRESS.md` из вывода `python resume_audit.py` через временный файл после успешного завершения. Проверить перенос после перезапуска, прочитать запись в GitHub и обновить пульт. При новом аудите сохранить предыдущие редакции и перенести только актуальные выводы. Не восстанавливать исходник по памяти, если он доступен в репозитории.

## 21 декабря 2026 · Миссия владельца

[Общий приоритет компании](AGENTS.md) — выполнять цели и поручения владельца и планы компании. Skynet объединяет всю компанию и личного помощника. Постоянно развивать доход и собственные технологии параллельно. Продажи — один отдел. [Единая инструкция моделей](skynet_runtime/mission.py) и [очередь](skynet_runtime/owner_agenda.json) действуют независимо от выбранной модели.

## Canonical source
Check repository visibility and current SHAs in `bramanproject/Skynet`. Follow [BRANCHES.md](BRANCHES.md) for the active release, queue and development base. Do not assume the chat transcript is complete or authoritative.

## Start of every work session / new chat
1. Open `REVIEW_START_HERE.md` for the latest concise snapshot, then this file.
2. Read `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and the latest `CHAT_LOG/` entry.
3. Read `DECISIONS.md` before proposing a change that affects scope, budget, model routing, security, or owner effort.
4. Inspect the current branch HEAD and latest GitHub Actions result. Do not trust old commit SHAs or old status claims without checking.
5. Continue the first incomplete item in `NEXT_EXECUTION.md`; do not ask the owner to restate project context.

## End of every meaningful work session
1. Submit the authorized code and documentation changes through the task PR described in [BRANCHES.md](BRANCHES.md).
2. Update `STATUS.md` with verified facts only.
3. Update `HANDOFF.md` with current architecture, blockers, branch, exact HEAD, CI evidence, and owner constraints.
4. Update `NEXT_EXECUTION.md` with one ordered, actionable next step and deployment gates.
5. Append a dated `CHAT_LOG/YYYY-MM-DD.md` entry capturing owner requests, decisions, work completed, tests, unresolved issues, and next action.
6. Append new durable decisions to `DECISIONS.md`; do not overwrite history.
7. Read back changed files and verify commit SHA. If CI is pending, say pending; if it fails, record failure and fix it before claiming completion.

## Evidence labels
- Implemented: code exists in the repository.
- Tested: named test suite passed on a specific commit/CI run.
- Deployed: Railway reports a successful deployment.
- Connected: provider credentials and integration have been configured and verified.
- Running: health checks and runtime behavior have been observed.
- Revenue: actual received payments, not forecasts or pipeline.

Never use one label as a substitute for another.

## Chat handoff phrase
The owner can start a new chat and write: “Продолжай Skynet. Сначала прочитай CONTEXT_PROTOCOL.md, STATUS.md, HANDOFF.md, NEXT_EXECUTION.md и последний CHAT_LOG, затем продолжай следующую задачу. Ничего не начинай заново без проверки репозитория.”

## Future automation
After the runtime is deployed, implement append-only event capture and scheduled checkpoints from the server to Git (or a durable database plus Git export). Use atomic writes, commit signing or authenticated Git credentials, retention, backup verification, and failure alerts. Until that is implemented and tested, repository updates are performed explicitly by the executor at the end of each meaningful session; there is no continuous background transcript capture.


## 2026-12-18 — source attachment and independent review
- Owner completed Railway GitHub authorization; staged attachment succeeded and readback confirms repo bramanproject/Skynet, active engineering branch, pinned tested SHA 8090d61d1dfd71fda2f10440a0d5bb3eb43e75d5, /data volume 500 MB, patch 8 changes, non-destructive. No deployment accepted, no live service, no API/Telegram keys verified. Explicit owner confirmation required for apply/deploy.
- Owner asks for independent Astra review via Sintx AI. Added REVIEW_START_HERE.md as concise current snapshot and audit brief. Read-only access or sanitized selected export only; never publish private repo or share secrets. External model's advice is a proposal until verified and approved. Continuous full-chat capture is not implemented; repository retains curated checkpoints.
- Next: ask owner for explicit consent to initial no-API Railway pilot, verify live startup and volume, then guide secure model/Telegram setup and spend limits. Keep main and pinned source unchanged until review/testing gates.
