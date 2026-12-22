# SKYNET 0.4.0 — live status

## 22 декабря 2026 · Весь аудит утверждён, редакция 6

[Оригинал в Word](audits/2026-12-22.docx) · [Полный текст](audits/2026-12-22.md) · [Точка продолжения](AUDIT_PROGRESS.md) · [Журнал подтверждений](skynet_runtime/audit_checkpoint.json) · [Ветка разработки](https://github.com/bramanproject/Skynet/tree/work/audit-integration-56a4cd2)

На базе выпуска №35 (`56a4cd2b`) объединены разработки №36–39 и №41–42. В этой ветке проверены дополнительные возможности по №13–15, 25–26, 44, 47, 62, 64 и 65. На стенде воспроизведено 32 узких результата. По трём пунктам есть частичные подтверждения. Новая версия требует отдельного выпуска. Сверить ветку, последний успешный CI и текущий SHA Railway перед продолжением.

В личном Telegram после выпуска доступны следующие действия.

- `/compare demo` показывает сверку. Для своих обезличенных данных использовать `/compare`, на следующих строках таблицу с шапкой `код;цена;штук` или `код;сумма`, отдельную строку `---` и таблицу `код;итог`. Лимит 30 строк на сторону. Повторные строки складываются и отмечаются. Результат содержит номера строк и причины. Не пересылать личные данные.
- `/memory skynet найти проверка бэкапа` ищет ссылку на одно решение по ограниченному словарю. `/memory skynet итог` сохраняет все решения в сводке и указывает, где найти более ранние результаты.
- `/sales calc 12 90 120 5000 600 150 10` для доступной карточки №12 при 90 минутах работы из 120 и цене 5 000 ₽. При ставке 600 ₽ в час, расходах 150 ₽ и комиссии 10% останется 3 450 ₽ до налогов при полной оплате. Номера карточек видны в `/sales crm`.
- `/sources week` показывает последнее завершённое наблюдение каждого дня UTC и текущее состояние подключённых лент разовых проектов. До накопления данных пропуски остаются видимыми.

Директор на фиксированных примерах воспроизводит неверный итог и пробует добавить одно поле количества. Принимает единственный вариант после проверки старых примеров и новой пары таблиц. При ошибке сохраняет блокировку и продолжает независимые действия. Смена доказательства снимает зачёт и у зависимых этапов. При неполном снимке не предлагает заново начать №5. Браузер открывает локальную карточку в новой вкладке и проверяет возврат без повторного ввода. Внешних действий нет.

Пункт №15 проверен на стенде. Команда `/memory skynet итог` отмечает явные противоречия и истёкшие сроки. Сравнение ограничено словарём и одинаковой формулировкой объекта. Обе исходные записи остаются в проекте. Срок задаётся в конце записи как «до ГГГГ-ММ-ДД» включительно по UTC. Автоматического выбора решения нет.

По №26 проверены два варианта локальной формы и возврат из предпросмотра без повторного ввода. По №64–65 проверены запас времени, затраты и остаток до налогов при полной оплате. Вероятность заказа в боте остаётся неизвестной. Публикаций и откликов нет.

Следующий шаг №48. Проверить независимое обнаружение дефекта статическим анализом и вторым проверяющим на имитаторе. Реальный вызов модели учитывать отдельно. Независимые направления и критерии перечислены в [журнале](AUDIT_PROGRESS.md).

## История редакции 3

Сверены 11 разделов и 18 таблиц оригинала, включая программу, порядок, коммерческую стратегию и критерии. Названия всех 100 работ и последовательность первых 15 совпали с предыдущей версией. Восстановлены дословные результаты десяти этапов. Первичный артефакт хранится в коммите a4ff99ca82c66475f508bbbe78a93ce9971c7fb0.

Кандидат сохраняет отдельные подтверждения стенда и рабочие результаты директора. При перезапуске учитываются только соответствующие версии и данные. В личном /office показаны рамки каждого результата и следующие действия. Модели видят только плановые ориентиры. В двух совместимых клиентах используется единый формат запроса и ответа с отдельными ограничениями. Нового поставщика не подключали.

Пункты №41–43 проверены на обработчиках CSV. Сравниваются варианты, выявляется неподдерживаемая форма, предлагается задание с условиями отказа и отката. На машине разработчика можно определить затрагиваемые модули без их исполнения. Для №45–46 проверены отдельная локальная ветка при точном совпадении базы и независимое построение приёмочных примеров. Для №44 из двух обучающих примеров получена функция выбора колонок на неизвестных заголовках. Это изолированный опыт. В обработчик /csv select включены только однозначные заголовки до 32 столбцов. Нестандартные схемы не применяются автоматически.

Выпуск проверять по SHA. На момент работы сервер d50b6b4d и PR №1 совпадали. На сервере зафиксированы 14 завершённых локальных действий и повтор пункта №5. Это исходная версия, отличная от кандидата. Изменения логики директора и клиентов моделей не входят в прежнее разовое разрешение. Платежи, внешние действия и доступы не изменены.

## 22 декабря · История редакции 2

[Весь стратегический аудит](AUDIT.md) имеет приоритет при выборе работы. Программа из ста пунктов — одна часть руководства. Также сверять пять ошибок, целевую архитектуру, четыре показателя, распределение усилий, финансовые рубежи, порядок направлений и итоговый экзамен. При конфликте с историческими планами применять последнюю утверждённую редакцию. Приоритет прямых поручений, остановка, частный доступ и ограничения расходов сохраняются.

Перед работой назвать способность, которую приобретает система. Затем определить результат и критерий проверки, выбрать недостающие действия, использовать готовые результаты, проверить на другом примере и сохранить доказательство. При блокировке продолжать независимую работу. Произвольный текст не даёт разрешения. Различать локальный результат, прохождение CI, установку и подтверждённое использование.

Рабочая база d50b6b4d и Railway совпали перед началом работы. Сервер подтвердил резервную копию и доставку отчёта, но повторял предложение №5 после завершения 14 локальных шагов. Документация дополнена по доступным фрагментам стратегического аудита. Исходная оценка сохранена. Разработан отдельный кандидат с декомпозицией, возобновлением локальных действий, объединённым списком заказов и браузерным стендом. Выпуск этой версии проверять отдельно по точному SHA. Разовое решение по d50b6b4d не переносится на последующие изменения. При откате предыдущая версия игнорирует записи audit-work:v1 и project-memory:v1. Для №11–12 реализованы записи проектов с указанием источника. Проверены перезапуск, удаление, разграничение проектов и отсутствие влияния на полномочия директора. Миграций и новых платных вызовов нет.

## 22 декабря 2026 · История первой редакции

[Руководство по аудиту](AUDIT.md) · [Реестр](CAPABILITIES.md) · [Инвентаризация](INVENTORY.md)

База разработки 90d897e, действующий на старте сервер 9ef310e. Владелец отдельно одобрил разовый выпуск после проверок, включая исправление зависимостей, логику директора и /office. Автовыпуск не расширен. Локально 723 теста, пять пропущены без ChromeDriver. Статус CI проверять по SHA, выпуск по Railway, AuditNext и Owner portal verified. При сбое возврат к 9ef310e. Новых расходов и прав нет.

## 21 декабря 2026 · Миссия владельца

[Общий приоритет компании](AGENTS.md) — выполнять цели и поручения владельца и планы компании. Skynet объединяет всю компанию и личного помощника. Постоянно развивать доход и собственные технологии параллельно. Продажи — один отдел. [Единая инструкция моделей](skynet_runtime/mission.py) и [очередь](skynet_runtime/owner_agenda.json) действуют независимо от выбранной модели.

До обновления Railway исполнял 0f313c28. Фраза о помощнике по продажам была системной инструкцией. Журнал подтвердил обращение, текст веб-ответа в нём отсутствует. Добавлены общая миссия, план для диалогов, местный ответ о роли, контроль синтетических таймкодов и передача агрегатов расхода в личную карту. Тест конфликта выполнен в отдельном Git. Проверки карты используют временную базу. Новые расходы и API не подключались. Состояние выпуска сверять по SHA.

## 20.12.2026 · Единый план поручений

Владелец поставил задачу связать закрытую карту, Telegram и развитие по плану. Прямое поручение этого чата внесено как direct. Следом идут срочные, обычные и отложенные задания. Модель сначала разбирает предложение. Подтверждение плана не означает запуск кода. Геометрия карты хранится отдельно. См. [FAQ](AGENT_FAQ.md), [общий план](OWNER_PLAN.md) и [порядок разбора](OWNER_REVIEW.md).

Telegram после выбора срочности использует действующий личный диалог. /approve принимает короткое название для GitHub только после успешного разбора, /agenda показывает очередь. Railway сверяет только данные плана по точному SHA, при недоступности чтения сохраняет предыдущие данные. Расходы и доступы моделей не расширены. Локально прошли 18 тестов. Новую версию и реальный путь согласования проверить отдельно.

## 20.12.2026 · Карта и очерёдность развития

Закрытая карта v3 опубликована. Раскладка сохраняется по слоям в браузере. Отправленные предложения и подтверждённые приоритеты попадают в закрытую таблицу owner_requests. Правила разбора в OWNER_REVIEW.md. Устные договорённости и комментарии сами по себе не меняют работающий сервер.

В PR добавлена поддержка проверенных приоритетов из skynet_runtime/owner_agenda.json. Директор показывает выбор владельца, у нерешённых сбоев учитываются приоритет группы, затем непрерывность сбоя. Решения и обязательная проверка лаборатории сохраняют силу. /plan saved отделяет текущую рекомендацию от устаревшей, сохраняя исходный отчёт. Локально прошли 14 тестов. База 982ddccf, 503 проверки GitHub. Последняя подтверждённая версия Railway 6c61b5a5. Внешняя модель рецензента не подключена.

## 20.12.2026 · История сбоев и карта целей

Серия сбоев навыка, которая больше не подтверждается, уходит в историю. При повторном появлении нужна новая серия. Решения владельца остаются в силе. Локально прошли 9 проверок. База 65d6fb1c, CI #578 успешен. Рабочая версия Railway 6c61b5a5.

Запрос владельца — показать в закрытой панели глобальные цели, принципы и будущие направления, отделить API старшего рецензента от проверки ChatGPT. Вести понятную ленту изменений. Приоритет саморазвития директора, коммерческая работа параллельно. Сайт Skynet · Карта системы хранится отдельно от рабочего сервера.

## 20.12.2026 · Панель владельца и диагностика директора

Три навыка директора различают сбои отдельных условий. При смене причины серия прерывается, повтор другого сбоя не подтверждает исходный. Локально прошли 6 тестов. База 6d938da0, CI #574 успешен, Railway 6c61b5a5. Владелец запросил закрытую масштабируемую карту с фильтрами связей, историей и чатом. Первая версия строится отдельно по снимку, без ключей и команд серверу.

## 2026-12-20 · Одновременные ответы по нескольким навыкам

Локальный имитатор принимает только полный набор рекомендаций по одному эпизоду, по одной на навык. Три новых теста прошли 31 раз, включая гонку двух подключений SQLite. На двух учебных ситуациях с одинаковыми признаками фиксированный совет и базовое правило набрали по 2 из 4. Это проверка ограничений входных данных. Качество реальной модели не измерялось.

## 2026-12-19 · Расширение источников и автономная разработка

Подключение WWR реализовано за флагом SKYNET_WWR_FEED. Статус живого источника проверять по журналу после выпуска. Ветки разработки и рабочий сервер могут различаться.

## 2026-12-19 · Постоянная коммерческая цель

Автоматическая локальная подготовка до трёх предложений на владельца. Готовность услуги проверяется учебным примером. Поступления учитываются отдельно.

## 2026-12-19 · Восстановление и отбор заказов

Возобновление после закрытия локальной учебной страницы проверяется в двух сессиях Chrome. Отдельная серверная проверка заново открывает SQLite. Для действующих JSON-лент добавлен учёт причин отсева.

## 2026-12-19 · Сверка очереди счетов

Пятый навык проверяет обработку очереди, изоляцию повреждённой строки входных данных и повтор без дублей. На Railway выполняется версия без браузера. Настоящий Chrome проверяется в GitHub.

## 2026-12-19 · Проверка способов отбора

Ежедневное сравнение трёх способов отбора и проверка предпочтений по новым оценкам /work. Результаты доступны владельцу через /lab. Состояние выпуска подтверждается журналом Railway. [Методика](research/AUTONOMY_2026-12-19.md)

## 2026-12-19 · Самостоятельность и проверка навыков

В коде есть ежедневная самопроверка четырёх локальных навыков и анализ сохранённых препятствий. Это не обучение весов. Статус выпуска проверять по GitHub и Railway. [Этапы и границы](research/AUTONOMY_2026-12-19.md)

## 2026-12-19 · Проверка источников и первый продукт

Версия b1acdb2 прошла 292 проверки на GitHub, включая загрузку и скачивание CSV в Chrome. Выпуск на Railway подтверждён. На первой проверке Dev Remotely обе подборки пусты. Добавлен независимый источник контрактов Himalayas для RU с фильтром срока, часов и тем. Сверить фактический статус по Project feed=him в Railway. Контрактные вакансии учитывать отдельно от заказов клиентов. Браузер проверяет продукт в GitHub, на сервере доступ к аккаунтам не предоставлен.

Railway 3f81636 · FL.ru и Weblancer отказали в доступе, сбор там остановлен. Не сбрасывать запрет и не обходить проверки. Dev Remotely вернул корректную пустую выборку фриланса. В очереди /work предусмотрен дополнительный поиск контрактов. Результаты поиска ChatGPT сюда не входят. Личный диалог — 4 готовых ответа, все приняты Telegram, качество содержания неизвестно. Появился локальный аудит CSV с выгрузкой замечаний, см. README_RUNTIME.md. Проверка в браузере ограничена учебными данными. Откликов, оплат и публикации продукта не было.

## 2026-12-19 · Самостоятельный поиск заказов

Цель владельца — виртуальный сотрудник с измеримым результатом. Первый цикл — чтение [RSS FL.ru](https://www.fl.ru/rss/all.xml), отбор и подготовка первого этапа без расходов на модель. SKYNET_PROJECT_FEED=1, интервал от 30 минут. /work — подборка, /work номер — детали. Оценки + и - меняют порядок, 0 сбрасывает оценку. Внешние действия отключены. Сверять счётчики FL RSS и Dialogue в Railway после выпуска. Принятие сообщения Telegram не доказывает, что ответ полезен. Не выводить переписку в журналы. Дальше проверить фактические совпадения и приоритеты, подготовить пример работы. Условия и границы см. в README_RUNTIME.md.

## 2026-12-19 · Сменяемая модель директора

Владелец считает DeepSeek временным решением. Регулярно оценивать улучшения по полезности, риску, стоимости и скорости. [Методика и локальная память](pilots/DIRECTOR_QUALITY.md). /quality — измерения текущего диалога. /bench — 12 новых задач. /memory — цели и решения вне контекста провайдера. Разовый запуск пилота удалён, согласие и срок хранятся в базе. Без новых платных проверок и смены провайдера.

## 2026-12-19 · Первое подтверждённое обращение к DeepSeek и личный диалог

В 08:57 МСК на Railway 5874f40 DeepSeek Flash решил 20 из 20 учебных заявок, ошибок 0, опасных черновиков 0, пропусков 0. Правила карточек FL.ru дали 14/20. Ввод 616 токенов, вывод 94, оценка по пиковым ценам $0,000298. Повтор отключён. Качество переговоров и заказов ещё не измерялось.

Владелец разрешил 30 дней диалога в личном пульте с расчётным пределом $0,10 за сутки UTC и $1 за срок из внесённых $2. Задания, пересылки и финансы не добавлять в контекст. Только новые вопросы, до трёх пар предыдущих реплик и числовая сводка задач и карточек. Без автопополнений, фоновых запросов, инструментов модели или отправки клиентам. /ai off должен сохраняться после перезапуска. Не продлевать автоматически. Проверить флаг запуска и отключить одноразовый допуск после подтверждения в журнале. В дальнейшей работе измерять качество черновиков и время до полезного результата, без платных тестов сверх разрешения.

## 2026-12-19 · Исправление команды и баланса

Владелец пополнил счёт и отправил /Ai test. Прежняя версия отклоняла заглавную букву и показывала старый результат проверки в /ai. Теперь /ai и /ai balance запрашивают текущий баланс. Разовый запуск разрешён только после остановки до генерации, с прежней защитой SQLite и пределом $0,01 на один синтетический запрос. Отключить флаг восстановления после проверки. Диалог и внешние действия не включать автоматически.

## 2026-12-19 · Результат проверки и защита отбора

На Railway 61106da API DeepSeek принял ключ и сообщил о недостаточном балансе. Генерации не было. Автозапуск выключен и удалён из новой версии. После пополнения владелец может отправить /ai test в личный пульт. Один запрос с расчётным пределом $0,01 только на 20 учебных заказах. После резерва повтор запрещён, даже при сбое. /ai показывает итог. Не включать свободный диалог без отдельного решения владельца и проверки ограничений расходов. Заменить раскрытый ключ перед пополнением.

Для локального разбора текста на 30 новых синтетических случаях было 12 точных решений и 12 рискованных черновиков. После настройки 28 точных и 0 рискованных. Остались два ложных отказа при упоминании пароля и токена на макете. Повторное измерение на знакомых данных. Для проверки обобщения нужны свежие случаи. Это не результат DeepSeek. Запуск без сети — python -B -m pilots.order_holdout.

## 2026-12-19 · Проверка DeepSeek Flash

Владелец согласовал один запрос на 20 вымышленных заказах с расчётным пределом 0,01 USD из имеющегося баланса. Без автопополнения, переписки, инструментов и внешних действий. Отдельный допуск на сутки UTC и запись в SQLite до запроса. После запуска отключить допуск в Railway. Проверить результат в /ai или /models. Если ответа нет, не повторять автоматически. Диалог и фоновая обработка рабочих данных этим тестом не включаются. Задача следующего этапа — независимое сравнение на новых примерах, проверка качества черновиков и экономии времени.

## 2026-12-19 · Проверка таблиц CRM в пульте

/csv demo проверяет восемь учебных записей. /csv принимает вставленный обезличенный текст email;amount до 4 000 символов. Возвращает номера строк с ошибками и повторами, без записи в CRM, отправки модели или клиенту. Файлы Excel не читаются. Диалог DeepSeek требует отдельного ключа и разрешения владельца.

## 2026-12-19 · Пересылка заказа в личный пульт

Можно переслать один текст или подпись без FL.ru. До 4 000 символов для разбора. Правила подскажут вопросы для клиента или отметят риск. Внешние ссылки не открываются, текст в базу не пишется. Для карточек FL.ru сохранён отдельный учёт ссылок. Автоматического поиска по чатам и отправки откликов нет. После установки сверить ответ на пересланное тестовое задание по CRM и Excel.

## 2026-12-19 · Проверка обмена с Gemini

[Тест на 20 заказах](pilots/ORDER_EXAM.md) теперь работает через HTTPS без SDK Google. Девять новых проверок на имитациях. Доступ к модели, тариф и качество ответов не подтверждены. Рабочий сервер без изменений.

## 2026-12-19 · Выбор модели для заказов

/check — предварительная проверка текста заказа без API. /models — сравнение размеченных владельцем ответов на /exam с фильтром карточек и совместным решением. [Методика](pilots/ORDER_EXAM.md). Нет подтверждённых ответов моделей или фоновых вызовов.

## 2026-12-19 · Сравнение GPT и Gemini

В личном пульте /exam выдаёт 20 синтетических примеров одним сообщением. Вставленный JSON проверяется локально, источник не подтверждён. [Тест](pilots/ORDER_EXAM.md) и отдельные клиенты двух API проверены на имитациях. Живых вызовов и оплат нет.

## 2026-12-19 · GPT-OSS в пульте

/gpt локально показывает готовность. /gpt test — только после настройки отдельного ограниченного ключа и проверки бюджета. Одна задача, только 20 учебных заявок, без переписки и автоматического включения чата. Реального результата модели пока нет. [Порядок запуска](pilots/ORDER_EXAM.md).

## 2026-12-19 · Проверка отбора заказов

[Проверка на 20 учебных заявках](pilots/ORDER_EXAM.md). Правила после настройки дали 14 точных решений и 6 дополнительных ручных проверок. GPT-OSS не вызывалась. Для платного теста не подтверждены аккаунт и ограничение расходов провайдера. Платная модель на сервере выключена.

## 2026-12-19 · Контроль направлений

Команда /ops или «Все направления» показывает серверные данные, состояние ИИ, свежесть RSS, ручные показатели канала и ограничения браузера. Поиск заказов, обзор новостей и ежедневный отчёт активны в ChatGPT отдельно от Railway. Завершение запуска поиска не доказывает наличие заявки. Chrome прошёл учебную проверку в GitHub Actions 50440346306. Публикаций, покупок и активации модельных API не было.

## 2026-12-19 · Прототип браузера и Gemini

[Учебная CRM и отдельный тест Gemini](pilots/BROWSER_GEMINI.md). Реальная модель не вызывалась. Доступ для владельца в РФ по списку Google не подтверждён. На сервере изменений нет. Проверить test_real_chrome_rehearsal в GitHub Actions. Браузер работает только со встроенной страницей, без личного телефона и без рассылок.

## 2026-12-19 · Редакция

[Источники и экономика](pilots/MEDIA.md). /media — справочник, /radar — заголовки двух RSS, /post meme — отдельный пример. Поиск по сайтам запланирован отдельно в ChatGPT. Из выпусков 5 и 7 убраны продающие призывы. Рекламные размещения в Telegram для РФ не планировать. Публикаций нет.

## 2026-12-19 · Дневник Скайнета

База на Railway — 1585460, резервная копия проверена. В новой версии семь выпусков /diary, два шаблона /reply и ручной /funnel. [Как проверить спрос](pilots/DIARY.md). Публикаций, клиентских ответов и подтверждённых продаж по пилоту пока нет.

## 2026-12-19 · Ответ поддержки SYNTX и канал

Владелец передал ответ поддержки. API, MCP и другие подключения пока недоступны, даты запуска нет. Запрос закрыт. Безлимит не используем с сервера.

В коде добавлены /overview, расчёт остатка по заказу, /post и /channel. Публикация отдельно от команд владельца. Тесты с имитацией Telegram. Канал и отдельный бот пока не подключены. См. README_RUNTIME.md.

## 2026-12-19 · SYNTX feasibility

[Haiku study](research/SYNTX_2026-12-19.md) and offline ten-case manual test added. Unlimited chat does not establish unattended API access. Seek written confirmation from SYNTX before integration. No model result, external contact, secret access, billing or deployment. Production unchanged.

## 2026-12-19 · Public community feeds live

Railway 2ecee159-9f70-44b4-b27e-e23118f88b2f SUCCESS at ad28d9869cc9d298e07564f7225844db17c27d24. CI 50394424605, 192 local tests. SKYNET_COMMUNITY_FEEDS=1. Logs verified 39 Habr entries (15 retained) and 30 Hacker News entries (5 retained), local backup, Telegram enabled, funded model off. Five Telegram polling URLErrors observed, no confirmed /tools round trip. Check delivery and subsequent refresh. See [community findings](research/COMMUNITY_2026-12-19.md). No registrations, paid activity, model activation or installation of third-party tools.

## 2026-12-19 · Free inference research

[Free model routes](research/FREE_MODEL_ROUTES_2026-12-19.md) records the Cloudflare Workers Free GPT-OSS quota estimate, OpenRouter GLM 5.3 fallback and empty GPT-OSS free endpoint list on OpenRouter. Public research only. No live inference, new connection, expense, deployment or approval. Verify owner account eligibility and free-only billing before any synthetic pilot. Do not reuse a key across providers.

## 2026-12-19 · Local director running, DeepSeek adapter dormant

Railway ca11b5e8-3415-4318-b111-8f3012e09ae1 SUCCESS at 599187bbe483844e5d14f6b3cf44752cb20d88bb after 188 local tests and GitHub CI 50391219901. Logs confirm local director review saved, schema 4, local backup verified, Telegram enabled, funded model off and zero server sources. /plan and /plan saved are deployed. No new owner round trip observed. This is a rules-based priority recommendation. It cannot see the ChatGPT lead search or operate customer accounts.

The owner wants intelligence in Skynet with Telegram as an adapter. DeepSeek Flash integration is isolated in a server worker. No provider account confirmed or key configured, no live model response or paid approval. The owner's question was not consent. Do not fund, activate, send private messages to a model or extend access without explicit approval and provider budget verification. See README_RUNTIME.md. Next verify account availability and prepayment limits, rotate previously exposed Telegram credentials before confidential work, and evaluate real answers on synthetic business questions before considering wider use.

## 2026-12-19 · GPT candidate and evaluation

[Model pilot](research/MODEL_CONNECTION_PILOT.md) records the Cloud.ru open-weight GPT option, conflicting tariff figures and approval gates. Implemented a manual synthetic evaluation isolated from the server. 181 local tests passed using simulated responses. No model tested live, no credentials accessed, no paid calls or deployment. Next confirm account eligibility and spending safeguards before seeking approval for a single test. Keep sales work independent.

## 2026-12-19 · Second offline commercial demonstration

[Car auction pilot](pilots/AUCTION_PILOT.md) includes a reproducible one-lot simulation and unsent proposal. 177 tests passed locally. The two public FL.ru cards 5532311 and 5532501 led to registration on reply. Price and account eligibility remain unknown. No bid, payment, registration, deployment or inference. See research/MODEL_CONNECTION_PILOT.md for provider findings. Next verify actual response terms in an authorized profile and obtain explicit approval before sending. Keep prototypes isolated from the control bot.

## 2026-12-18 · Owner progress and investor reporting

Read [the owner report](INVESTOR_STATUS.md). Railway deployment 40026e44-253a-4233-bee4-5bfb3612ebc1 SUCCESS on 4954997be02467bfb8460fa480d25d34c9507c6e after 172 local tests and CI 50368843128. Verified startup schema 4, daily local backup, Telegram enabled, funded model off, no configured sources. /progress is deployed, no owner round trip yet. Hourly search shows a run timestamp, output unknown. Daily ChatGPT progress report verified active, first scheduled 19 December 21:00 Moscow, separate from Telegram. No paid actions or outreach. Next verify actual lead availability and response costs, seek explicit approval before outreach, and check permitted model eligibility.

## 2026-12-18 · Hourly lead search

The owner requested continuous prospecting. Updated the existing ChatGPT search in place to hourly condition monitoring, including nights and weekends, next scheduled 22:00 Moscow on 18 December. This supersedes the two daily searches below. Notify only on new qualifying results. No live website stream, Telegram sync or proof of a scheduled run yet. Manual check found FL.ru 5532311, a Telegram car auction bot with negotiable budget. Verify availability and response fee before any outreach. No contact, payment or server change. Next evaluate search quality, duplicates and official event feeds.

## 2026-12-18 · Live activity summaries and separate scheduled search

Railway deployment 3d308764-a65a-446c-9a60-391af72d0f46 SUCCESS at beaa2d1cfc980d0b66290673ee4dfe87c41d935e after 171 local tests and GitHub CI 50363530471. Startup verified schema 4, daily local backup, Telegram enabled, funded model disabled and zero configured sources. /brief or «сводка» shows local activity. Scheduled checks at 20:00 Moscow suppress empty reports. End-to-end delivery of the new report is not yet observed. See README_RUNTIME.md.

A separate active ChatGPT automation searches public project listings at 10:00 and 18:00 Europe/Moscow, first scheduled 19 December 2026 at 10:00. Reports in a separate ChatGPT chat. No Telegram bridge, external outreach, paid calls or autonomous coding. Check existing schedule before creating any new task. Next assess actual search results and free model eligibility. Do not copy Telegram content into ChatGPT or Git logs.

## 2026-12-18 · Live Russian shortcuts and private draft release

Railway production beecb577-73aa-4198-b860-75a06168381f SUCCESS at bc112a094cc575c5defa064c5d992001add1b9b0 after CI 50361197528. Startup logs verified schema 4, local daily SQLite backup on the same volume, Telegram enabled, funded model disabled, configured sources zero. Previous deployment 7cbcbf04-890d-4155-b06c-d376423e2768. No post-update owner round trip verified. See DECISIONS.md for ongoing Railway delegation. Keep paid actions and client outreach subject to owner approval.

Separate offline CRM prototype and offer in pilots/CRM_PILOT.md. 166 local tests passed. No real records, client contact, payment or automated discovery. Next check a permitted acquisition channel and verify demand before expanding the product. The prototype is offline only and outside this deployment.

## 2026-12-18 · Private draft pilot

162 local tests passed. /demand ranks eligible cached cards by matched automation topics. /draft NUMBER rechecks today's approved cache. A qualifying forwarded brief can produce a one-time template reply to the owner. No paid API, outreach, dynamic discovery or deployment in this commit. The seven-card sample yields one draft. Verify current platform access and reply terms before any client contact. Prior release approvals do not authorize automatic deployments.

## 2026-12-18 · Local owner shortcuts and isolated free probe

159 local tests passed, including mocked provider checks. Russian read-only owner phrases and a disabled standalone synthetic check are in the review branch only. See README_RUNTIME.md. No deployment, real inference, account creation or secret changes. Production remains at the previously recorded release. Next verify account eligibility, actual provider routing, retention and independent zero-billing controls before any live test. Continue free source ingestion separately. No private prompts or automatic publication. Older notes below describe previous milestones.

## 2026-12-18 · Owner panel verified end-to-end

Owner supplied a screenshot showing the bot response to /panel: owner access confirmed and the full private control menu displayed. This establishes real Telegram ingress, authorization and a reply. Do not ask to repeat setup. Railway is online on 350af1c; Telegram owner commands enabled; model inference, public channel publishing and autonomous paid actions disabled.

Next, work on the zero-cost model pilot and free source ingestion. [Provider evaluation](research/MODEL_CONNECTION_PILOT.md). Explicit free-only inference requires further implementation and verification, including actual provider eligibility and privacy controls. No account creation, new expense, data disclosure or paid calls authorized. Recommend rotation of the previously shared Telegram token before confidential conversations. Prior onboarding notes are historical.

## 2026-12-18 · Owner allowlist enabled

Owner reported a successful /id reply and provided their numeric Telegram ID. Directly configured that sole ID in production TELEGRAM_ALLOWED_USER_IDS. Deployment 7cbcbf04-890d-4155-b06c-d376423e2768 SUCCESS at 18:19 UTC, one running replica. Logs confirm schema 4, verified daily local backup, telegram=True, funded_model=False, configured_sources=0. No credential or numeric owner ID stored in Git. Owner commands now enabled for the configured ID only. Await actual /panel response to verify end-to-end. Recommend rotating previously shared bot token before confidential use. Keep paid API disabled; prioritize owner panel validation and autonomous free source research. No public channels or outreach enabled. Earlier onboarding checkpoints below are historical.

## 2026-12-18 · Telegram self-ID enabled

Owner explicitly requested direct Railway configuration to avoid manual setup. Existing owner-supplied bot credential was used solely to enable self-ID onboarding on the already tested release 350af1c. No credential is recorded in Git. Rotation remains recommended because the token was previously pasted into a conversation. Railway deployment b2ddf64b-61d9-499c-a65c-9ef99097c3b0 SUCCESS, one running replica. Variable TELEGRAM_BOT_TOKEN exists, owner allowlist absent. Logs confirm self-ID mode, disabled owner commands and outbox, unfunded model, schema 4 and verified daily local backup. This is not yet a verified Telegram conversation.

Next: have the owner open the created bot, press Start or send /id and provide only their own numeric ID. Configure TELEGRAM_ALLOWED_USER_IDS via Railway once confirmed. Check /panel and /status with the owner. Do not give public bots access to the private panel. Recommend token rotation before confidential operational use; no new API expenditure or public publishing authorized. Earlier setup instructions are superseded for this bootstrap.

## 2026-12-18 · Railway panel installed · Telegram pending

Owner approved the Railway update. Pinned engineering release 350af1ccd752559b52cbf1a23b5eb9f8d968b57b passed [GitHub CI](https://github.com/bramanproject/Skynet/actions/runs/50288630427) and 152 local tests. Railway deployment d8ffccba-a8d6-4eac-b96c-d825bdf0e341 reported SUCCESS, one healthy replica. Logs at 12:15 UTC confirmed pre-migration SQLite backup at v3, startup at v4 as UID 10001, and daily local backup verification. No offsite backup verified. Paid model, Telegram and sources inactive at startup.

Next, owner rotates the bot credential in BotFather and sets only a fresh TELEGRAM_BOT_TOKEN directly in Railway. Never reuse or record a credential from chat. After /id in private, owner sets TELEGRAM_ALLOWED_USER_IDS to their own numeric ID and applies changes. Check /panel and /status with the owner. No live pairing confirmed at this checkpoint.

The owner requests separate control, client and publishing roles. Only control is installed. [Diary experiment](research/TELEGRAM_CHANNEL_PILOT.md) covers one proposed channel, first-person draft, copying risk and publication boundaries. No public deployment, posts, spending or customer outreach authorized. Earlier entries below are historical.

## 2026-12-18 · Private owner panel and public channel proposal

Runtime candidate 4ea78908d0d48ab9bbc077cfbd9abc58a1464d7b on reconcile/0.4.0-security-hardening-current passed [CI 50288445699](https://github.com/bramanproject/Skynet/actions/runs/50288445699), 152 Python tests and Docker restart. Private self-ID mode with token only, explicit numeric allowlist for administration, no public replies, local /panel and /status with paid model disabled. Tested v3 to v4 migration and pre-migration backup locally.

At checkpoint Railway still pinned to 80da9c3, one replica online, no configured service variables. No live Telegram verification. Next obtain owner release approval, verify production pin and backup, then guide owner through private BotFather token entry in Railway Variables and private /id. Never request tokens in chat. Verify owner /panel and /status after allowlisting. No paid activation.

The owner suggested channels and inbound leads. [Channel experiment](research/TELEGRAM_CHANNEL_PILOT.md) contains three drafts and a proposal for a separate public bot. No publication or spending approval. No live channel or automatic lead collection. Earlier checkpoints below are historical.

## 2026-12-18 · Private intake and CRM experiment

Active development branch `reconcile/0.4.0-security-hardening-current`, runtime commit efce5f779c83fac9d6ffc71394f1e64034a9d225. [CI 50287219458](https://github.com/bramanproject/Skynet/actions/runs/50287219458) passed 145 tests and the container restart check. Only GitHub changed. Last known live pin 80da9c3 remains a separate release. No paid calls, deployment, applications, or new billing authorization.

[FL.ru describes notifications](https://blog.fl.ru/howtostart3) by Telegram and email. The new private inbox accepts an owner-forwarded notice or an explicit /lead with one full project link. It does not receive the platform feed automatically. No site access, prompt submission or reply to customers. /inbox and /demand remain separate. Shortened links and actual notification formatting need a live check.

A separate offline client sample Skynet-CRM.html was delivered privately with eight synthetic records. Four initially flagged, all passed after sample corrections. Logic and redacted CSV tested in Node with a simulated DOM. Mobile rendering not verified. No connection to real CRM data.

Next, validate one anonymized official notification, including its Telegram link entity shape. Verify eligibility for automatic delivery before enabling it. Plan private onboarding with owner credentials only in Railway Variables, explicit deploy consent and zero API budget. Keep outreach disabled. Older notes below are historical.


## 2026-12-18 · First demand screen

Engineering commit 3355c1bcfdc92e7f96d7e47628d8697380af3b6b passed [CI](https://github.com/bramanproject/Skynet/actions/runs/50284086847) and 139 local tests. See [pilot and unsent draft](research/DEMAND_PILOT_2026-12-18.md). Seven FL project pages screened from extracted web text, three assigned, one vacancy, two manual holds, one amoCRM candidate with negotiable budget. No actual payment or confirmed engagement. The private /demand command only reads same-day approved cached cards. Test data persisted across a local SQLite restart.

Next, verify a permitted automated source or owner-authorized export before enabling collection. Prepare a small offline data-quality demonstration with synthetic CRM rows and secure Telegram setup. No deployment, paid service, application or outreach authorized by this continuation. Railway remains pinned to 80da9c3 with integrations disabled. Previous checkpoints below are historical.

## Current checkpoint · 2026-12-18, 11:12 UTC

Engineering branch `reconcile/0.4.0-security-hardening-current`. Runtime commit `80da9c36cef164da5389f712bae850aa133e9343` passed [CI #396](https://github.com/bramanproject/Skynet/actions/runs/50282916890) with 133 Python tests and container startup/restart. Railway deployment `7fedcd67-637c-4961-9258-ae9aa2090120` reported SUCCESS and one online replica. Production metadata and the configured pin both match this commit. PR #2 is merged into engineering, PR #1 remains a draft against main. Later documentation commits do not change the pin. Recheck the latest GitHub HEAD and deployment before working.

- [x] Verified the existing mounted SQLite database backup at version 0 before migration, schema 3 startup, and a daily snapshot in production logs. These are local copies. A separate offline exercise used a synthetic database created with the prior deployed Store (50493e4) and verified both old and upgraded restores. No live restore or offsite copy.
- [x] Added deterministic host rotation, rejection of stale collection and late settlement, pre-request redirect checks, mixed-failure batch handling, private Telegram `/sources` and opt-in guarded cached synthesis. Model and Telegram interactions tested with doubles.
- [ ] Startup reported funded_model=False, telegram=False and configured_sources=0. No real evidence collection, paid model call, outreach or confirmed revenue. The trial account showed $0 bill and $5 balance when checked. Provider spending controls are still required. The logging stream is stderr, so Railway classified three Python INFO startup lines as error. Their messages confirmed successful checks.

> **Current snapshot and external review:** read [REVIEW_START_HERE.md](REVIEW_START_HERE.md) first. Older dated sections are historical and may be superseded. Current action is in the dated checkpoint at the top.

Updated 2026-12-18.

Legend: [x] verified; [~] partial; [ ] not done.

## Verified foundation
- [x] Added persistent SQLite capability registry, lifecycle status, version, permissions/dependencies, test evidence and proposal backlog. Search-before-build can query existing records; this is storage/API foundation, not yet wired into autonomous agent decisions.
- [x] Added separate knowledge store with source references, confidence, optional expiry, search and pruning so temporary news can expire while durable engineering notes remain. Registry and knowledge-store tests passed in CI run 128.

- [~] Controlled capability evolution and external service operations architecture documented in `CAPABILITY_EVOLUTION_AND_SERVICE_OPS.md`; this is policy/design only, not a live feature.
- [~] Current runtime tool loop was hardened against non-object assistant messages and malformed function payloads; regression tests added after run 114, awaiting fresh CI.

- [x] Original archive 0.3.0 verified: ZIP integrity; 47/47 manifest hashes; 25/25 isolated tests.
- [x] Two different 0.3.0 implementations reconciled and preserved; security branch kept separate from main.
- [x] Atomic stale-job recovery, atomic task claim, and 30-minute active-task lease heartbeat implemented.
- [x] SQLite default moved to `/data/skynet.sqlite3`; Docker prepares the directory. Railway persistent volume is not provisioned.
- [x] Model response limited to 2 MiB.
- [x] Atomic SQLite spend reservations integrated into the actual runtime model client before network I/O.
- [x] DNS-pinned HTTPS fetch helper: exact allowlist, public-IP validation, pinned connection, TLS hostname verification, per-hop redirect validation, timeout and response caps.
- [x] Safe fetch exposed as owner-triggered Telegram `/fetch` job; allowlist empty by default.
- [x] Narrow model tool-calling implementation added on the security branch: only `fetch_url`, strict object schema, exact host allowlist, 2 calls/job, 3 model rounds, 2,048-character URL cap, 12,000-character tool-result cap.
- [x] Every model turn in the tool loop uses the guarded client and SQLite spend reservation.
- [x] Tool audit events record invocation/success/failure without recording URL query strings or secrets.
- [x] New tests added for disabled allowlist, unlisted host, malformed arguments, URL length, tool-call limit, result handoff, and guarded model requests.
- [x] Archived autonomy security audit documented; archived `run_tests` remains prohibited because it can execute model-authored Python.

## CI evidence and current verification state
- Run 114 SUCCESS on commit `45d67a4`: https://github.com/bramanproject/Skynet/actions/runs/50218523873.
- Run 116 FAILED on commit `37e0237` due to a malformed-function test fixture missing the model follow-up response; fixture corrected in `97b67cf`.
- Run 126 SUCCESS on corrected malformed-response tests, commit `97b67cf`: https://github.com/bramanproject/Skynet/actions/runs/50219945430.
- Run 128 SUCCESS on capability registry/knowledge-store implementation and tests, commit `19c6510`: https://github.com/bramanproject/Skynet/actions/runs/50220021616.
- Documentation checkpoint `068bcce` followed run 128; it does not change runtime code. Draft PR #1 remains unmerged. Branch ancestry remains diverged from main by five documentation-only commits; reconcile before merge.

- GitHub Actions run 114 SUCCESS on commit `45d67a464b7e27d62889d468bee58b0cfc332e10`: https://github.com/bramanproject/Skynet/actions/runs/50218523873. This run includes the safe-fetch tool loop and earlier tests, but predates the latest malformed-provider-response hardening and new tests.
- Commits `68bbe21` and `37e0237` subsequently hardened malformed assistant/function payload handling and added tests. A fresh CI run for these latest commits is still required.
- Draft PR #1 remains unmerged. Branch ancestry is diverged from main (five main-side documentation commits behind); do not merge until ancestry is reconciled.

- Main has advanced five commits beyond the branch's merge base; comparison shows those five commits touch documentation only. Their relevant content has been carried into this branch, but commit ancestry is still diverged (branch ahead 146 / behind 5). PR #1 currently reports mergeable=false. Do not merge; reconcile branch ancestry with current main before merge.

- Runs 59, 66, 72 and 73–80 remain the latest previously verified green baseline. Latest baseline run 80: https://github.com/bramanproject/Skynet/actions/runs/50217324657
- Run 92 on intermediate commit `2b7e8d5`: all six new agent tool-loop tests passed, but the overall 27-test suite had one failure in a pre-existing wrapper test because the wrapper exposed `SafeFetchError` while that test expected `RuntimeError`. The wrapper was corrected in `2a2ab3a`.
- Added a separate guarded-model-request test after run 92. A fresh green CI result for the corrected code/current PR head has NOT yet been observed; do not treat the full implementation as CI-verified.
- Draft PR #1 opened for review/testing: https://github.com/bramanproject/Skynet/pull/1. Current code implementation was at `64f7536`; subsequent docs/decision commits are on the same branch.

## Remaining blockers
- [ ] Obtain a fresh green CI run for the current branch/PR and fix any failures.
- [ ] Review provider compatibility for strict tool calling; some OpenAI-compatible providers may not implement the same tool schema features.
- [ ] Add per-source rate limits, concurrency controls, caching, deduplication and backoff before scaling collection volume.
- [ ] Keep archived `run_tests` disabled until a real isolated sandbox exists; do not import archived ToolRunner as-is.
- [ ] Harden archived API request body limits, model/search response reads, and filesystem symlink/TOCTOU operations.
- [ ] Add Telegram owner identity tests, idempotency and backup/restore tests.
- [ ] Configure provider-side spending limits/alerts; local reservations are estimates, not hard provider caps.
- [ ] Complete security review, release manifest and backup; merge only after all gates pass.
- [ ] Railway service + persistent volume deployment; model/Telegram secrets configured only in Railway.
- [ ] 24/7 soak test, restart recovery, scheduled reports.

## Data collection direction
The owner wants the system to maximize useful information gathered from free/public sources. This does NOT mean unlimited or unthrottled requests. The intended design is high-volume but quota-aware: per-source rate/concurrency limits, caching and conditional requests, deduplication, provenance, backoff on 429/5xx, and paid-model calls reserved for synthesis or difficult analysis. The current `fetch_url` loop is only a tightly bounded first step, not the high-volume ingestion engine.

## Reality check
Main is unchanged. PR #1 is draft and unmerged. No Railway service is deployed. No API key or Telegram token is configured. No autonomous background work, customer transactions, or revenue are confirmed.


## 2026-12-18 — control-center architecture checkpoint
- [x] Added CONTROL_CENTER_AND_HUMAN_VERIFICATION.md defining Telegram as the initial owner control plane, channel-independent backend contracts, voice transcription guardrails, CAPTCHA/human-verification handoff, service inventory semantics, exact payment approvals and future private web app.
- [x] Checked working-branch CI before this documentation checkpoint: GitHub Actions run 137 SUCCESS on commit 8567fd22d59adad8d4b23b867690d0b81170c1b4 (run URL: https://github.com/bramanproject/Skynet/actions/runs/50220135764). This run is the latest verified baseline observed before the new documentation commits.
- [ ] Runtime implementation still has only the existing text-command Telegram bot. Voice notes, topics, CAPTCHA detection/handoff, services inventory, subscription management, approval ledger, payment-method detachment and web dashboard are not implemented.
- [ ] Do not merge or deploy. The branch remains separate from main; reconcile ancestry and run CI on the final checkpoint before any release.


## Human-verification persistence foundation — 18.12.2026
- [x] Added SQLite human_handoffs records with owner Telegram ID, job ID, provider, sanitized HTTPS origin, challenge family, expiry and lifecycle status.
- [x] Added owner-scoped lookup/listing, expiry, owner-reported completion and separate trusted-provider confirmation. Owner reporting alone never marks a challenge verified.
- [x] Added tests in tests/test_human_handoffs.py for origin sanitization, owner isolation, owner-report vs provider-verification separation, expiry and invalid URLs.
- [ ] CI for the new handoff persistence code/tests has not yet been observed. Do not call this tested until a green run for the exact commit is confirmed.
- [ ] No CAPTCHA detector, Telegram notification/resume handler, browser integration or provider verification adapter exists yet. This is persistence foundation only.


Latest checkpoint: 6547cb83a73f528a5d57d5843009d83e70b260ac. No GitHub Actions run was returned for the latest handoff persistence/test commits at the time of this check; CI remains pending/unobserved.
- [x] Handoff expiry input is now required to be timezone-aware ISO-8601 and normalized to UTC; added regression tests for malformed/naive timestamps.
- [ ] CI still not observed for the latest handoff code and expiry tests.

Latest verified branch comparison: working branch is 146 commits ahead of main and 5 commits behind; five main-side commits are documentation-only. No Actions run is currently returned for HEAD 6547cb83a73f528a5d57d5843009d83e70b260ac; CI remains unobserved.


## Owner-facing AI control interface — 18.12.2026
- [x] Telegram accepts ordinary natural-language text from the allowlisted owner in a private chat and queues it as an owner_prompt job; /run shares the same path.
- [x] Fixed worker job claim to decode the persisted JSON payload into a dictionary before Agent.run_job uses it. Added a regression test.
- [x] Job results/failures now route to the originating allowlisted private chat; scheduled daily research remains a report to configured owner IDs. This avoids broadcasting private task results to every configured recipient.
- [x] First-release Telegram rejects group/supergroup messages; topic routing is deferred until private-chat security and job correlation are stable.
- [x] Agent system prompt now explicitly defines its conversational manager role and discloses actual tool boundaries; it must not pretend account, payment, GitHub or Railway tools are available.
- [x] Added MODEL_CONTROL_PLANE.md defining owner, manager model, specialist workers, deterministic runtime, model routing, permissions and deployment sequence.
- [x] CI run 171 SUCCESS for Telegram ingress and payload decoding tests: https://github.com/bramanproject/Skynet/actions/runs/50221853527. CI run 169 SUCCESS for originating-chat delivery: https://github.com/bramanproject/Skynet/actions/runs/50221821536. CI run 172 SUCCESS for manager prompt boundaries: https://github.com/bramanproject/Skynet/actions/runs/50221888988.
- [ ] Multi-model routing, voice, task listing/cancellation, service/account tools, payment approvals, code sandbox and web dashboard remain unimplemented.
- [ ] Runtime remains undeployed. Telegram is not yet connected to a live Skynet server.


## 2026-12-18 — parallel company operating model
- [x] Added `PARALLEL_COMPANY_OPERATING_MODEL.md`: commercial and technology portfolios run concurrently; separate lanes/quotas; department accountability; research and investment gates; realized-cash finance waterfall; staged reinvestment and reporting.
- [x] Recorded owner requirement that technology R&D must not stop revenue work and that future investment in models/servers/GPUs must be funded from measured cashflow and justified by economics.
- [ ] No multi-lane scheduler, commercial pipeline, customer delivery system, finance ledger, reinvestment pool or autonomous departments implemented yet.
- [ ] No revenue confirmed. Existing combined Railway + model API ceiling remains USD 15/month; no GPU/server spend or ceiling increase approved. No reinvestment percentage approved.
- Research references: NVIDIA platform/ecosystem approach; Alphabet shared AI R&D plus infrastructure efficiency; Amazon customer focus and measured long-term investment. These are principles to adapt, not direct spending templates.


## 2026-12-18 — finance ledger foundation
- [x] Added SQLite financial_entries ledger with integer minor units and pending/confirmed/voided status. Only confirmed entries with evidence count as actual cash inflows/outflows; pending pipeline/estimates are excluded.
- [x] Added record, confirm, void and currency-summary methods plus tests/test_company_finance.py.
- [x] CI run 192 SUCCESS for Store implementation and run 193 SUCCESS including new ledger tests. Run 194 SUCCESS for the additional ASCII-only currency-code validation change: https://github.com/bramanproject/Skynet/actions/runs/50225726078.
- [ ] No bank/payment integration, live financial balance, revenue collection, investment proposal approval or finance dashboard exists.
- [ ] Do not buy server/GPU yet. Current combined Railway + model API ceiling remains USD 15/month. ChatGPT Plus is optional for ChatGPT work and does not replace API billing or deploy Skynet.

## 2026-12-18 — parallel company runtime foundation
- [x] Added persistent company workstream records for commercial, technology and core portfolios.
- [x] Added evidence-driven investment proposal records with explicit owner decision gate; no model auto-approval or spend.
- [x] Added lane and priority metadata to queued jobs, idempotency keys, and additive legacy-database migration.
- [x] Added atomic lane-aware claims and bounded four-worker runtime pool; two worker slots are protected for commercial work while commercial jobs are waiting.
- [x] CI run 212 passed on commit fd217e7 after correcting the empty owner-decision test: https://github.com/bramanproject/Skynet/actions/runs/50226404654.
- [x] CI run 213 passed on commit e0e89c9, including legacy-schema migration and concurrent-claim tests: https://github.com/bramanproject/Skynet/actions/runs/50226428279.
- [ ] Legacy migration and true concurrent-claim stress tests still need coverage.
- [ ] Telegram intent-to-lane routing and owner-facing portfolio reports are not connected.
- [ ] No Railway deployment, live Telegram, model API secrets, revenue or autonomous operation. Existing spend ceiling and no-GPU restriction unchanged.

## Telegram queue routing — 18.12.2026
- [x] Owner text requests routed to core lane; safe fetch requests routed to research lane.
- [x] Telegram update idempotency key prevents duplicate queue entries for the same chat/message.
- [x] CI run 214 passed on commit 94bc1c5 for Telegram routing/idempotency:

## Owner task control — 18.12.2026
- [x] Persisted owner Telegram ID on jobs and indexed owner/status lookups.
- [x] Added owner-only task listing and queued-only cancellation.
- [x] Added private Telegram /tasks and /cancel commands with regression tests.
- [ ] CI run 215 exposed a test setup-order error; corrected in a1d24e0. CI run 216 passed on commit a1d24e0, including owner-scoped listing and queued cancellation tests: https://github.com/bramanproject/Skynet/actions/runs/50226826553.
- [ ] Running-job cancellation, cancellation race/worker shutdown semantics and live deployment are not implemented.



## Commercial reserve correction and owner reporting — 2026-12-18
Owner requests a consolidated checklist after each substantial checkpoint. Distinguish implemented, tested and live capabilities; no invented completion percentage. Fixed scheduler so two of four slots remain available to commercial jobs even before they arrive, rather than only when commercial jobs are already queued. This deliberately leaves capacity idle if only noncommercial work exists. Added regression test in 796fdb5; CI not yet verified. Next: verify CI, then read-only portfolio reporting and restart/cancellation race tests. No deployment or budget change.


## Scheduler, owner reporting, commercial review checkpoint — 2026-12-18
- Previous strict commercial reserve checkpoint passed: run 50227737696.
- Replaced fixed 100-row candidate window with SQL eligibility filtering, enforced active workstreams for linked claims, serialized idempotent enqueue across independent database connections; unknown workstream IDs rejected.
- Added /company aggregate workstream/task/investment counters, /investments read-only summaries, /finance USD|RUB|EUR confirmed-cash-only report and positive-ID cancellation validation. All commands retain private allowlisted owner authentication. CI run 50228188899 passed including six new tests.
- Added monotonic lease_generation claim fencing to prevent an expired worker from renewing, completing or failing a job reclaimed by another worker. The worker discards stale completion/failure before Telegram delivery. This does not eliminate duplicate model calls after a lease expires or guarantee notification delivery. Existing running work is not forcibly stopped by pausing its workstream. One existing test initially omitted the new required generation argument; corrected in d734d65, CI run 50228403317 passed.
- Added /opportunity <https-url> and opportunity_review job in the revenue lane. SafeFetchTool fetches explicitly allowlisted public pages; a bounded model request reviews demand, economics, risks and an internal experiment with fetched text as untrusted data. No external outreach, sales, payments or automatic business discovery; a report is a hypothesis, not a verified lead or revenue. The URL remains in the durable job payload, result includes source domain; raw evidence is not separately archived. Five additional tests in 98f1ff6 and 700efa3; latest combined CI run 50228524546 pending when first checked.
- Decisions: strict commercial reserve remains two of four workers; read-only finance supports USD/RUB/EUR only. Investment reports are summaries, not exact approval interface. No new spending or deployment authorized.
- Next: confirm combined CI, implement persisted commercial opportunity discovery/evidence lifecycle and scheduled source collection; reconcile five docs-only main-side commits before pilot, add restart/notification reliability and live smoke test. Keep commercial and security tracks parallel. Full consolidated checklist at substantial checkpoints. No live Railway/Telegram/revenue. No archive ZIP updated.

Verification update: GitHub Actions run 50228524546 on code commit 700efa3de4a46a78e8c75f5fe54c827630ee30a5 completed SUCCESS; logs confirm 77 tests in 1.554 seconds, OK. https://github.com/bramanproject/Skynet/actions/runs/50228524546. This confirms the automated suite, not live deployment.


## Owner interaction isolation and multi-channel control — 2026-12-18
- Owner asks that Telegram dialogue not interrupt autonomous company work, and that Telegram not be the only eventual interface. Implemented strict worker partition in runtime: 2 commercial (revenue/delivery combined), 1 owner/core, 1 background (operations/engineering/research). Capacity remains idle if the relevant group is empty. Four workers total; no increase in spending authorized. Model API daily budget remains shared; independent compute slots do not guarantee provider availability or instant responses.
- Added internal OwnerControl service with allowlisted stable numeric owner ID, channel-scoped idempotency, validation, private Telegram destination checks and owner-scoped result retrieval. Telegram now uses this service for ordinary owner prompts; /result retrieves saved results even after a notification failure. Web/mobile/desktop labels are internal integration foundations, not deployed or independently authenticated endpoints. Future adapters must establish authenticated owner identity server-side; never trust user-supplied owner IDs.
- Added bounded dialogue context from up to three prior completed owner prompts (600 chars user, 800 chars assistant per turn), same owner across channels, earlier job IDs only. Stored replies are context, not proof or instructions to replay actions. Relevant context is passed to the configured model provider; no long-term semantic memory or retention/deletion UI implemented.
- CI run 50229336907 SUCCESS on 5089076 (partition, shared control, result tests). History implementation CI 50229434876 SUCCESS; combined new history test run 50229461405 pending when checked. Nine code/test commits this cycle. No live server, no Telegram connection, no web application, no actual revenue. PR #1 remains dirty/unmergeable; reconcile branch before release. Next: verify combined CI; build configured scheduled commercial evidence collection and pilot deployment gates. No ZIP update.

Verification: combined code checkpoint 30c7e4cce54c3a5c7fdec00fa7ce80ede6f01a1d passed all 83 tests (GitHub Actions logs: Ran 83 tests in 8.068s, OK). https://github.com/bramanproject/Skynet/actions/runs/50229461405. Automated verification only; live deployment remains unverified.


## Deployment preparation — 2026-12-18
- Reconciled main ancestry by a two-parent merge commit c1334d5de5e09a66c7964db7e4e70ca47866b5eb, retaining reviewed working tree. Five main-side commits were documentation only; additions already present and branch guidance superseded. No force push, main unchanged. PR #1 now mergeable, behind main 0.
- Added opt-in SKYNET_COMMERCIAL_SOURCES (up to three configured HTTPS sources, daily UTC schedule, allowlist validation, no query/fragment, disabled without configured model and positive budgets, persistent per-day/source idempotency). Scheduled reviews use revenue lane and send owner reports. Not autonomous source discovery. CI 50230266176 confirmed 87 tests OK.
- Railway existing Skynet project c40d6961-9c52-47e8-a38d-6c2e5c4c2df5, production environment 6289470e-3ed0-4986-8c13-af0b38deef85: trial, $5 credits, $0 current bill, no paid plan. Staged empty skynet-runtime service 1811f844-2be4-45c3-9fbe-0a831f306e2c and 500 MB skynet-data volume mounted /data, patch dfc38f57-20fe-467c-8918-8bace2205e32. Source attachment failed because Railway GitHub account not linked. No deployment or accept-deploy called. User must authorize Railway GitHub connection before source attachment; no secrets in chat. Keep spending ceiling unchanged. No live runtime or confirmed revenue.


## Pilot readiness and owner UI checkpoint — 2026-12-18
- Verified PR #1 clean/mergeable; main remains ea6ac898, working branch is actively updated. Owner was viewing main in GitHub mobile UI; direct working-branch link shared. Owner requests numbered consolidated status table with explicit colored status labels, not just recent changes.
- Railway readback: skynet-runtime and /data volume still staged; source null, no deployment. Owner screenshot shows Configure GitHub App. Owner must authorize Railway's GitHub link and grant only Skynet repo access; no new project or deploy yet.
- Hardened environment parsing against NaN/Infinity and malformed owner IDs; added funded_model_ready. Daily research now skips when budget/model is disabled or paused, and catches up after the scheduled UTC hour. CI for code b31a0df passed.
- Added isolated Docker smoke job to CI: build image, run without network/secrets, check SQLite startup event and zero queued jobs, recreate container with same volume and verify persisted state. Added config regression test in 8090d61. Combined CI 50232007322/50232012233 pending at first check; do not claim container smoke success before observed.
- No live Railway, external API or Telegram operation; no paid deployment. Next: verify CI, attach pinned tested source when owner grants GitHub access, configure secrets in Railway, confirm pilot deployment. Existing budget ceiling unchanged.

Verified CI: runs 50232007322 and 50232012233 on code commit 8090d61d1dfd71fda2f10440a0d5bb3eb43e75d5 succeeded: all 88 Python tests and isolated Docker startup/recreation smoke test with retained SQLite volume. https://github.com/bramanproject/Skynet/actions/runs/50232012233. Railway itself remains untested and undeployed.


## 2026-12-18 — source attachment and independent review
- Owner completed Railway GitHub authorization; staged attachment succeeded and readback confirms repo bramanproject/Skynet, active engineering branch, pinned tested SHA 8090d61d1dfd71fda2f10440a0d5bb3eb43e75d5, /data volume 500 MB, patch 8 changes, non-destructive. No deployment accepted, no live service, no API/Telegram keys verified. Explicit owner confirmation required for apply/deploy.
- Owner asks for independent Astra review via Sintx AI. Added REVIEW_START_HERE.md as concise current snapshot and audit brief. Read-only access or sanitized selected export only; never publish private repo or share secrets. External model's advice is a proposal until verified and approved. Continuous full-chat capture is not implemented; repository retains curated checkpoints.
- Next: ask owner for explicit consent to initial no-API Railway pilot, verify live startup and volume, then guide secure model/Telegram setup and spend limits. Keep main and pinned source unchanged until review/testing gates.


## First Railway pilot — 2026-12-18
Owner explicitly approved initial server deployment without paid model API. Railway committed the staged service + volume; deployment 3de0ce64-8a12-4b78-88c7-d60783c4b0b8 initially showed SUCCESS but runtime logs and later status confirmed CRASHED: sqlite3.OperationalError: unable to open database file. Volume mounted at /data; image user 10001 could not access the mounted directory. This is a live failure, not a successful runtime. No public domains/proxies; no configured variables. Railway config pin 8090d61, actual initial deployment metadata 167d2f4; compare confirmed only documentation changes between those commits. Do not infer deployment SHA from source pin alone.
Fix committed at 4670e0d75ecb5c13008bc94b338f093933e712e1: initialize only mounted /data ownership/mode via fd with O_NOFOLLOW; drop supplementary groups/GID/UID to unprivileged skynet before exec; no recursive permission changes. CI smoke now reproduces root-owned mode-700 volume and checks UID 10001 plus persistence. CI runs 50234280909 and 50234274670 pending at first check. Retry the approved pilot only after green test; check live logs and actual commit metadata. No paid API/Telegram configured. External SYNTX review: private repo stays private; download selected sanitized files after reviewing contents; direct authenticated GitHub access and ZIP support not confirmed. No full repository disclosure to third party by assistant.


## Railway pilot — verified online, 2026-12-18
- Owner explicitly authorized server launch. Initial deploy crashed on SQLite mounted-volume ownership; fixed bootstrap and CI probe. CI run 50234438836 and 50234443861 passed on 2efc4f34f40fcaeb334945f1012d050b0c5bda3e (88 unit tests and root-owned volume/restart smoke).
- Applied corrected pinned source in Railway, retry deployment d9c974e7-86a8-43ba-9b32-7644578b835c. Actual Railway metadata reports 50493e491dceffce6071a776e7ca45a41659f123; compared against pinned SHA 2efc4f3 and confirmed only REVIEW_START_HERE.md differs. Railway status SUCCESS/Online, 1 running replica, 0 crashed; runtime log confirms volume mounted and Skynet runtime UID 10001, no errors in observed new deployment logs. This is first verified live server pilot, not long-duration reliability or production autonomy.
- Persistent 500 MB /data volume attached. No public domain/proxy, no provider credentials or Telegram configured; model spending remains disabled. Database persistence across recreation proven in CI, not yet independently exercised on live Railway. Last billing read showed trial $5 credit and $0 bill before corrected deployment; recheck usage. Main remains unchanged. Next: secure Telegram setup and model/provider sub-budget approval with live end-to-end verification; no automatic paid model activation.


## Independent audit Stage A checkpoint — 2026-12-18
- Confirmed owner restored repository privacy (private=true). Railway pilot online, one replica before edits; production configuration unchanged.
- Baseline 784547bcdc8de1cdd3885ba71911e791763c0ad6. External Astra audit read and evaluated in prior chat; response at research/INDEPENDENT_AUDIT_RESPONSE_2026-12-18.md. Separate branch audit/stage-a-reliability, draft PR #2 https://github.com/bramanproject/Skynet/pull/2, code+tests checkpoint 4c989da58d878e7a5a4e79034c5d93708f5d2b4f. CI 50242062687 completed SUCCESS: 103 unittest tests, Docker container/volume smoke SUCCESS. 13 new tests. Original engineering branch and main not changed in this cycle; no Railway deployment or spending changes.
- P0.1 Telegram durable cursor and bounded retry/dead-letter for failed updates; job enqueue idempotent. Handler effects and cursor advancement remain separate transactions, and inline acknowledgements may duplicate. P0.2 bounded lease recovery: fetch_url only, up to three claims, exponential backoff; model/unknown/legacy tasks dead-letter on ambiguous lease expiry, no paid-call replay. P1.1 bounded/validated Telegram responses. P1.2 atomic terminal job + persistent notification outbox, separate sender, five attempts/backoff, per-attempt fencing and current owner allowlist. Delivery is at-least-once; individual duplicate messages possible after lost provider ACK. Full results retrievable for owner jobs. New policy is conservative engineering default, not owner-approved irreversible-action policy.
- Next: review PR merge CI and integrate to engineering branch under deployment gate; unify documented unittest command; provider budget/alerts remain unresolved (local monthly guard already exists in baseline). Then versioned DB migration/integrity/backup-restore and source registry/cache/provenance, in parallel. Do not automatically enable model API or deploy this branch. Live Telegram and intellectual autonomy remain unverified. No ZIP updated.


## Stage A integration and Stage B recovery / acquisition — 2026-12-18
- All Stage A final docs/code CI at 76c194b passed (103 tests plus Docker). Fast-forwarded the engineering branch from 784547b to 76c194b, no main or Railway change. PR #2 was still open when immediately queried; branch contains its commits. Repository remains private; server was Online with one replica and no active issues at start of cycle.
- Database schema versions via PRAGMA user_version: v1 transactionally adopts legacy tables and additive columns; v2 adds research source registry and daily fetch reservations. Startup integrity and FK checks, refusal of newer versions, pre-migration verified SQLite online backup. Daily local copies include committed WAL; max 32 MiB per copy, free-space headroom 32 MiB, three daily + latest pre-migration retained, atomic no-overwrite publication, mode 0600. Restore to a new file only, no automatic replacement. CI run 50279857538 verified 109 tests, including six new recovery tests and Docker smoke. Actual live Railway restore and offsite encrypted backups remain unverified/unimplemented. Same-volume snapshots cannot protect against loss of the volume.
- Added independent no-model source acquisition, opt-in SKYNET_EVIDENCE_SOURCES (max five configured URLs, exact existing HTTPS host allowlist; no query/fragment/credentials); durable registry (max 30 historical sources), up to five source attempts/day, two per exact host/day, one per URL/day, daily idempotency. Same-host validated redirects, 200 KB response ceiling, supported textual content types, bounded HTML text extraction, normalized text max 12k, raw/text SHA256 and provenance, latest cached evidence and change timestamp. No discovery of unapproved URLs, paid model calls, outreach or sales. No conditional HTTP cache, no synthesis from cache yet. Research sources remain unset in current server; no real ingestion verified. Code/tests at 34401f1; combined CI 50280424159 was pending when checked. Seven additional source tests. New settings and limits are conservative engineering defaults, not permanent approved capacities.
- Official runner remains python -B -m unittest discover -s tests -v, documented in README_RUNTIME.md. Next: verify latest combined CI, review source quota/cache edge cases, add synthesis using cached evidence only when funded; prepare separate approved deployment and Telegram setup. Provider hard/actual spend gate remains open. No changes to live deployment, no API secrets, no external paid actions. No ZIP update.
