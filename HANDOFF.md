# SKYNET — HANDOFF — 18.12.2026

## 24.12.2026 МСК · ЭТАП 2 · №17

База dev 34673520. Потеря журнала имитатора ранее приводила к повторной выдаче.
В отдельном локальном файле один раз зарегистрировать новую симуляцию через
`register_dispatch`. При восстановлении использовать только `dispatch_trial`.
Исходный черновик и ключ хранит вызывающая сторона. При потере записи остановиться,
сверить копию и состояние. Повторная регистрация потерянного задания недопустима.
Сверены две очереди одновременных повторов, потеря подтверждения, отмена и обрыв при замене.
Сеть и рабочая очередь не задействованы. Для повтора — `python -B -m unittest discover -s tests -p 'test_review*.py'`.
Следующая цепочка — №18, №19, №20. №20 требует также проверенной памяти №15.

## 24.12.2026 МСК · ЭТАП 2 · интеграция №49–50 после #96

База dev c27d2346. Критерии аудита 2026-12-22.6 дополнены свидетельствами по №17, 49, 50.
В графе №49 зависит от №48, а №50 от №49. Результат стенда сохраняется, но не закрывает пропущенные зависимости.
В изоляции повторное использование тех же контрольных строк раньше принималось.
Теперь совпадение входа при любой перестановке полей вызывает возврат из копии.
Для повтора использовать python -B resume_audit.py --check и python -B -m unittest discover -s tests -v.
В tests/exam50 записан исторический результат отдельного экзамена, SHA в нём относится к локальной истории правила.
Повтор этой выборки не подтверждает новое обучение. Нужен независимый экзамен вне арифметики.
№48 подтверждён через оператора, самостоятельный вызов рецензента не доказан. Выпуска нет.

## 24.12.2026 МСК · ЭТАП 2 · #95, аудит №48

Вход — dev fef41dbc, предыдущая вершина 3f9834b4, аудит 2026-12-22.6.
Переход #54 уже завершён, рабочая main 86efbfb7. #96 и #47 проверяются отдельно.
Руководство — [AUDIT.md](AUDIT.md). Все 100 критериев от 24.12 привязаны к номерам
исходного плана. Проверка целостности останавливает выдачу нового предложения
по повреждённым критериям. Рабочая очередь, бюджеты и выпуск не менялись.

На повторном выборе обёртка общего итератора теряла незавершённого родителя.
До исправления первое решение было пустым, второе ошибочно разрешало зависимый шаг.
Теперь принимаются только обычные списки и кортежи. Проверены отказ до чтения,
повтор, нормальное завершение, смена SHA, отмена и отказ рецензента.
Для повтора используй `python -B -m unittest discover -s tests -v` и
`python -B resume_audit.py --check`. За итоговым CI и независимым разбором
на точном SHA см. [PR №95](https://github.com/bramanproject/Skynet/pull/95).
Проверка через оператора не подтверждает автономную работу модели в Skynet.
Дальше — сверить актуальную версию с результатом разбора и проверить №49–50
с резервной копией, отказом и восстановлением очереди в изоляции.

## 24 декабря 2026 МСК · №48 · проверка планировщика

База dev fef41dbc, аудит 2026-12-22.6. Ветка work/planner-review-48. Переход #54 завершён, выпуск main 86efbfb7. Черновик #47 остаётся отдельным. Сервис и права не менялись.

В изоляции подмена проверки всех зависимостей проверкой первых двух прошла 16 тестов test_audit_work при подмене функции в памяти. Дополнительный контроль выявил раннюю выдачу результата в одном из 125 сочетаний. Независимо проверены структура условия и поведение. Обычная реализация проходит все сочетания. Структурная проверка узкая и требует пересмотра при эквивалентном рефакторинге.

Повторить через python -B -m unittest discover -s tests -p test_planner_review.py и python -B resume_audit.py --check. Полная проверка по CI для точного SHA. Следующая работа — слепая проверка другого дефекта с контрольным исправлением и привязкой вердикта к SHA. Отдельно подтвердить другую модель и допустимость расходов. Имитатор не подтверждает доступ к API. При блокировке выбрать независимый шаг №17 с учётом имеющихся тестов маршрутизации.

## 22 декабря 2026 · Весь аудит утверждён, редакция 6

[Оригинал в Word](audits/2026-12-22.docx) · [Полный текст](audits/2026-12-22.md) · [Точка продолжения](AUDIT_PROGRESS.md) · [Журнал подтверждений](skynet_runtime/audit_checkpoint.json) · [Ветки и выпуск](BRANCHES.md)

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

Следующий шаг №44. Выйти за пределы выборки столбцов. В изолированной ветке на задаче сверки двух выгрузок составить функцию из выбора полей, группировки и сравнения. Заранее подготовить независимую пару файлов с повтором, отсутствующей записью, разными итогами и неоднозначным совпадением. Сравнить с текущим обработчиком. Успех требует точного списка расхождений без раскрытия исходных строк и отказа при неоднозначности. Ограничиться разрешёнными операциями, не исполнять произвольный текст. При неудаче сохранить исходный обработчик. Параллельные шаги по направлениям перечислены в журнале.

## 22 декабря · История редакции 2

[Весь стратегический аудит](AUDIT.md) имеет приоритет при выборе работы. Программа из ста пунктов — одна часть руководства. Также сверять пять ошибок, целевую архитектуру, четыре показателя, распределение усилий, финансовые рубежи, порядок направлений и итоговый экзамен. При конфликте с историческими планами применять последнюю утверждённую редакцию. Приоритет прямых поручений, остановка, частный доступ и ограничения расходов сохраняются.

Перед работой назвать способность, которую приобретает система. Затем определить результат и критерий проверки, выбрать недостающие действия, использовать готовые результаты, проверить на другом примере и сохранить доказательство. При блокировке продолжать независимую работу. Произвольный текст не даёт разрешения. Различать локальный результат, прохождение CI, установку и подтверждённое использование.

Рабочая база d50b6b4d и Railway совпали перед началом работы. Сервер подтвердил резервную копию и доставку отчёта, но повторял предложение №5 после завершения 14 локальных шагов. Документация дополнена по доступным фрагментам стратегического аудита. Исходная оценка сохранена. Разработан отдельный кандидат с декомпозицией, возобновлением локальных действий, объединённым списком заказов и браузерным стендом. Выпуск этой версии проверять отдельно по точному SHA. Разовое решение по d50b6b4d не переносится на последующие изменения. При откате предыдущая версия игнорирует записи audit-work:v1 и project-memory:v1. Для №11–12 реализованы записи проектов с указанием источника. Проверены перезапуск, удаление, разграничение проектов и отсутствие влияния на полномочия директора. Миграций и новых платных вызовов нет.

## 22 декабря 2026 · История первой редакции

[Руководство по аудиту](AUDIT.md) · [Реестр](CAPABILITIES.md) · [Инвентаризация](INVENTORY.md)

База разработки 90d897e, действующий на старте сервер 9ef310e. Владелец отдельно одобрил разовый выпуск после проверок, включая исправление зависимостей, логику директора и /office. Автовыпуск не расширен. Локально 723 теста, пять пропущены без ChromeDriver. Статус CI проверять по SHA, выпуск по Railway, AuditNext и Owner portal verified. При сбое возврат к 9ef310e. Новых расходов и прав нет.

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

Восстановлена работа из приватной ветки reconcile/0.4.0-security-hardening-current, PR #1. База 6423c9e75ec14a19914bec6ba3631eb81df326b4, GitHub Actions #570 success. Railway skynet-runtime на 6c61b5a5. Цель владельца — автономный директор, параллельные направления, сотрудники, браузер, медиа и доход. Поиск заказов лишь одно направление. Согласование расходов сохраняется.

Локальный имитатор принимает только полный набор рекомендаций по одному эпизоду, по одной на навык. Три новых теста прошли 31 раз, включая гонку двух подключений SQLite. На двух учебных ситуациях с одинаковыми признаками фиксированный совет и базовое правило набрали по 2 из 4. Это проверка ограничений входных данных. Качество реальной модели не измерялось.

Далее проверить на независимых учебных инцидентах, улучшает ли выбор признак наличия воспроизводимого примера. Перед API проверить тайм-аут транспорта и лимиты расходов. Без ключей, внешних отправок и платных вызовов.

## 2026-12-19 · Цикл проверки проектов

desk_loop каждые 300 секунд читает текущие /sales после резервной копии. Одна задача на владельца и подпись проекта, без повторного обхода сайтов. /desk показывает результаты, при отсутствии проектов — причины отсева. Вакансии исключены. PLUGINS содержит две внутренние функции, без загрузки внешнего кода. Простые карточки обрабатываются локально. Для неоднозначных карточек в рамках действующего пилота модель выбирает первую проверку и после получения двух результатов уточняющий вопрос. Только фиксированные признаки, без адресов и текстов объявлений. После окончания пилота доступна только локальная обработка. Никаких отправок. После установки проверить Desk review verified, количество решений модели и число разных проектов. Не считать тесты продажами.

## 2026-12-19 · Проверка запуска

Railway e900eacf — blind30 30/30 против 28/30, lab 6 строк и 6 вариантов. WWR вернул 25 записей без допустимых ссылок. Проверить разбивку WWR screening после очередного штатного чтения. Поддержка UTM проверена на фикстуре, причина отказа на живой ленте пока неизвестна. Не сбрасывать интервал повторов.

## 2026-12-19 · Фоновый пилот директора

Фоновая оценка DeepSeek Flash. Команда /trial показывает сводку. Не передавать исходные карточки, сообщения или секреты. После установки проверить Director trial blind30, review, lab и состояние частного диалога в журналах. Не повторять платный экзамен при неясном результате.

## 2026-12-19 · Задания по карточкам

После цикла продаж work_probe ставит локальные испытания в очередь delivery. Сверить /plan и /sales. Учебная проверка не означает выполненный заказ. Платная ветка отключена, проверена с подставным ответом. Настройки планирования отделены от личного чата. Дальше измерить выигрыш от модели на независимой выборке до расходов.

## 2026-12-19 · Очередь Linevia

pilots.crm_queue выполняет один проход очереди CSV с проверкой скачанного результата и повторным использованием после рестарта. Инструкция в pilots/BROWSER_GEMINI.md. Тест Chrome использует только учебные данные. Следующий шаг — запуск по событию в отдельном окружении без доступа к сети и ключам. Не запускать Chrome в контейнере основного сервиса.

## 2026-12-19 · Автосортировка и Linevia

Лаборатория сравнивает прогнозы на более поздних оценках. Если новый способ точнее и не увеличивает число ложных рекомендаций, /sales применяет его в пределах текущей тройки. Изменение набора оценок отключает результат до следующего пересчёта. Проверено на синтетической истории. Рост выручки не измерен.

Медиапилот и веб-проверка CRM используют бренд Linevia. Следующие задачи — проверка русской озвучки на реальном устройстве, независимый эксперимент на открытых заказах и изолированное выполнение браузерного задания. Согласие на личный чат не распространяется на фоновые платные запросы.

## 2026-12-19 · Голос и видео

См. [карту этапов](SKYNET_ROADMAP.md). Локальный pilots.crm_media проверен на учебном CSV. Монтаж и синтез речи запускаются отдельно от сервера. Следующий шаг — связать проверенный результат с задачей и исключить повторную обработку после сбоя.

## 2026-12-19 · Восстановление подготовки предложений

При сбое локального примера /sales показывает затронутую услугу. Цикл повторяет только неудачные проверки через 5, 10, 20, 40 минут, затем раз в час до смены суток UTC. После восстановления отбор идёт по актуальным карточкам. Расписание хранится в снимке владельца. Проверено на учебных данных.

## 2026-12-19 · Уникальные проекты и вакансии за 24 часа

/screening и /plan получают суточные итоги из истории успешных опросов. Не переносить старые счётчики в историю задним числом. Отдельно проверять фактическую версию на сервере.

## 2026-12-19 · Расширение источников и автономная разработка

Сверять HEAD PR #1 и реально запущенную версию Railway отдельно. Не активировать неподтверждённые изменения, подготовленные по расписанию. Публичная RSS We Work Remotely не требует учётной записи.

## 2026-12-19 · Постоянная коммерческая цель

Проверить обновление в GitHub, резервную копию и строку Sales cycle. При нуле совпадений различать отсутствие новых данных, отсутствие пригодных карточек и недоступность площадки. Старый снимок до введения latest не использовать для предложений.

## 2026-12-19 · Восстановление и отбор заказов

/screening показывает последние ответы площадок. Старая /funnel относится к каналу. Журнал учебного браузера отделён от основной базы сервера. Не выдавать локальный эксперимент за работу в сторонних системах.

## 2026-12-19 · Сверка очереди счетов

Сверить /learn и тест Chrome. Пилот не подключён к банку или облачной бухгалтерии. При конфликте сохранённый результат не перезаписывается. Не выдавать повтор в одной вкладке за восстановление после её закрытия.

## 2026-12-19 · Проверка способов отбора

Команда /lab показывает локальные испытания. После обновления сверить Skill lab и Skills checked. Не выдавать испытание на искусственных сбоях за получение доступа. Оценки из прежних версий сохраняют своё действие в сортировке, в новый опыт входят только новые примеры. [Методика](research/AUTONOMY_2026-12-19.md)

## 2026-12-19 · Самостоятельность и проверка навыков

Проверить после выпуска строку Skills checked в Railway и состояние /learn. Сохранить ограничения бюджета личного диалога. Не считать отказ площадки доказательством CAPTCHA. [Этапы и границы](research/AUTONOMY_2026-12-19.md)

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

Latest session summary in `CHAT_LOG/2026-12-18.md`. The owner approved this restart with database backup and no paid API. Combined pilot ceiling stays at $15/month. The Work tab selection does not configure the server. No new paid services, external messages, or automatic future deployments were approved.

Daily source tasks rotate within exact host quotas. After collection, optional `SKYNET_CACHED_DIGEST=1` replaces scheduled live model research and URL reviews. The guarded client receives only new text excerpts with no tools. Version 3 records dispatch claims before inference. Uncertain failures remain blocked to prevent repeat billing. The default is off. The deployed service has no Telegram, source, or model settings. All three INFO lines in Railway stderr are normal startup messages. Route informational logs to stdout in a future reviewed release.

> **Current snapshot and external review:** read [REVIEW_START_HERE.md](REVIEW_START_HERE.md) first. Older dated sections are historical and may be superseded. Current action is in the dated checkpoint at the top.

## First action for any new chat/model
Read `CONTEXT_PROTOCOL.md`, `STATUS.md`, this file, `NEXT_EXECUTION.md`, `DECISIONS.md`, and the latest `CHAT_LOG/` entry. Then inspect the current branch HEAD, PR #1 and latest Actions result. GitHub is the canonical source of truth; do not rely on partial chat history or ask the owner to restate requirements.

## Owner intent and working rules
Build a genuinely autonomous server-side system that researches, develops, tests, performs approved reversible work, keeps durable history, and reports through Telegram. Minimize recurring owner effort; do not shift daily routine or niche selection back to the owner. Income goals are targets, not forecasts. Music label/video work is not the current priority.

The owner may simply say “Продолжай”; the executor should take the next incomplete item from `NEXT_EXECUTION.md`. Never claim code is tested, deployed, connected, running, or earning money without evidence.

## Durable context protection
- `CONTEXT_PROTOCOL.md`: exact recovery procedure for a new chat and end-of-session checkpoint.
- `DECISIONS.md`: durable owner decisions and constraints.
- `CHAT_LOG/2026-12-18.md`: current session record.
- Every meaningful session must update `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and append a dated chat log.
- Automatic continuous capture is NOT implemented yet. Until server deployment, checkpoints are committed explicitly at the end of meaningful work sessions.

## Current branch and review
- Current branch is 146 commits ahead and 5 behind `main`; the five main-side commits are documentation-only and their relevant content has been copied into the branch, but Git ancestry remains diverged. PR #1 reports mergeable=false. Do not merge; reconcile ancestry before any merge.

Repository: private `bramanproject/Skynet`.
Working branch: `reconcile/0.4.0-security-hardening-current`.
Draft PR #1: https://github.com/bramanproject/Skynet/pull/1
Main remains unchanged; do not merge before fresh green CI and security gates pass.

## Guarded model client
- Actual runtime imports `skynet_runtime/model_guarded.py`.
- Each model request reserves estimated spend/call allowance in SQLite before network I/O, settles successful usage, and releases reservations on failure.
- The new `complete_messages` method supports chat message arrays and tool schemas while retaining the same reservation guard.
- Local estimates are not provider hard caps; configure provider-side spend limits before paid API use.

## Safe HTTPS fetch and model tool calling
- `skynet_runtime/safe_fetch.py`: HTTPS-only, exact host allowlist, DNS public-IP validation, direct pinned-IP connection, TLS hostname verification, manual per-hop redirect validation, timeout and body limits.
- `skynet_runtime/safe_fetch_tool.py`: URL length, scheme, credentials, port and exact-host validation before network access.
- `Agent` now exposes only one function to the model: `fetch_url`. No shell, Python execution, file writes, generic URL fetch, or arbitrary tools.
- The tool loop allows at most two fetch calls per job and three model rounds; tool results are capped at 12,000 characters.
- Empty `SKYNET_FETCH_ALLOWED_HOSTS` means no tool schema is exposed.
- Audit events record tool invocation/success/failure and avoid logging URL query strings or secrets.
- Every model round goes through `model_guarded.py` and its SQLite reservation.
- New tests cover disabled allowlist, unlisted host, malformed arguments, URL length, per-job call limit, result handoff and guarded request construction.
- CI run 92 failed on an intermediate commit due to an exception-type expectation in the pre-existing safe-fetch wrapper test; the wrapper was corrected afterward. A fresh green run for the current PR head is not yet verified.

## Data acquisition strategy
Owner direction: maximize useful data from free/public sources and minimize paid model calls. Do not equate “free” with unlimited. Before high-volume collection, build per-source quota/rate/concurrency controls, caching/conditional requests, deduplication, source provenance and backoff. Use paid models primarily for synthesis and complex reasoning. Current fetch tool is deliberately limited and is not yet a bulk ingestion engine.

## Capability registry implementation checkpoint
- Added SQLite tables/methods in `skynet_runtime/store.py` for versioned capabilities, capability proposals, and knowledge items with optional expiry.
- Registry records include lifecycle status, permissions, dependencies, docs/test evidence and last verification timestamp. Search returns active/approved capabilities first.
- Proposal backlog stores recurrence count and source references.
- Knowledge items store category, provenance, confidence and expiry; expired items are excluded from normal search and can be pruned.
- Added `tests/test_capability_registry.py`; current registry/test commits are `5a79d08` and `19c6510`; CI run 128 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50220021616.
- Still not connected to the LLM's decision loop; it cannot yet detect capability gaps and propose/implement tools automatically.

- Owner wants Skynet to detect recurring capability gaps, search existing tools/knowledge, implement reusable modules, test/version them, and retain prior solutions rather than repeatedly rediscovering them.
- Policy/design is documented in `CAPABILITY_EVOLUTION_AND_SERVICE_OPS.md`: capability registry, engineering knowledge base, separate expiring research store, opportunity backlog, sandboxed code changes, tests/security review, PR/deploy gates and rollback.
- Owner also wants Skynet eventually to discover/configure legitimate external services and accounts. This must use permitted provider flows, lawful phone/SIM services, least-privilege OAuth/secrets storage and no KYC/region/anti-abuse evasion.
- Payments are deny-by-default: every purchase/subscription requires a fresh action-specific approval with merchant, purpose, exact amount/currency, recurrence, expiry and payment reference. No raw card/CVV/bank passwords in system storage or chat.
- These capabilities are architecture only; no live account creation, SIM provisioning, credential vault or payment approval ledger exists.

See `reconciliation/ARCHIVE_TOOL_SECURITY_AUDIT_2026-12-18.md`.
Critical blocker: archived `run_tests` executes unittest discovery in a workspace where the agent can write Python files. Do not enable it until a genuine isolated sandbox exists. Other blockers include redirect/DNS-rebinding gap, unbounded API request body and model/search responses, and filesystem TOCTOU risks.

## Infrastructure and budget
- Railway project `Skynet` exists; no service, volume, or deployment.
- Owner-approved ceiling: up to USD 15/month combined Railway + model API. No separate sublimits approved.
- No API key, Telegram token, Railway Variables, or live worker. Never ask for secrets in chat; later enter them only through Railway Variables.
- No deployed runtime, connected model/Telegram, 24/7 operation, sales, or revenue.

## Next work
1. Get fresh green CI for PR #1/current HEAD; inspect logs and fix all failures.
2. Review the tool loop for provider compatibility, malformed provider responses, call-ID handling, prompt injection boundaries and audit completeness.
3. Add a quota-aware source registry/collector: per-host rate and concurrency limits, caching/ETag/Last-Modified, deduplication, provenance and 429/5xx backoff.
4. Keep archived `run_tests` disabled; design a separate isolated code sandbox only after security review.
5. Fix archived API body and model/search response limits, filesystem race defenses, Telegram owner tests, idempotency and backup/restore.
6. Configure provider-side spending limits/alerts, complete security review, release manifest and backup; only then consider merge and deployment.


## Preserved architecture and unresolved archive detail
- Railway project ID: `c40d6961-9c52-47e8-a38d-6c2e5c4c2df5`; production environment exists, but no service, volume or deployment exists.
- The nested historical snapshot inside the uploaded ZIP is 70,812 bytes, ZIP integrity OK, 33 entries and 32 manifest files. Its exact historical release version remains unresolved; verify before any future archive merge.
- Intended model routing remains deterministic Python first; optional free inference only after quality/privacy/uptime checks; GPT-6 Luna as low-cost paid fallback; Terra/Sol for medium tasks; Astra selectively for hard tasks/review. No silent paid fallback.
- The owner's USD 15/month combined ceiling applies to Railway + model API; the previously discussed $5/$10 split was not approved as separate hard sublimits.


## Telegram control center / human-verification direction — 18.12.2026
- New architecture specification: CONTROL_CENTER_AND_HUMAN_VERIFICATION.md. Telegram is the initial control plane, while a future private web/mobile app will reuse a channel-independent backend API.
- The intended owner experience includes natural-language text and voice, tasks, services/subscriptions, approvals, research and security. Start with a private bot chat; forum topics in a private supergroup are optional later, not a required first step.
- Voice requires a separately budgeted transcription adapter, bounded media handling, transcript/intent confirmation for consequential commands, and no raw audio retention by default. Voice is not authentication.
- CAPTCHA handling is a human-verification handoff: detect, pause only the affected job, notify the owner with an official continuation path, then resume only after verification/session revalidation. No anti-bot evasion or solver-farm approach.
- Service inventory must label source coverage and distinguish public discovery from owner-confirmed accounts. Cancellation, payment detachment and account closure are separate actions with exact one-time approvals.
- None of these new Telegram/service/voice/CAPTCHA features are implemented in runtime yet. Current bot remains text-only with /status, /pause, /resume, /run and /fetch.
- Latest previously observed CI baseline before this docs checkpoint: run 137 SUCCESS, https://github.com/bramanproject/Skynet/actions/runs/50220135764. Re-run CI after all checkpoint commits.


## Human-verification persistence foundation — latest implementation
- Added human_handoffs SQLite table and bounded Store methods to create, owner-scope lookup/list, record an owner report, confirm via trusted provider evidence, and expire stale handoffs.
- Only safe HTTPS origin is stored; path/query/session token is discarded. An owner report moves the record to owner_reported, never directly to verified. A trusted provider adapter must supply evidence to mark verified.
- Added tests/test_human_handoffs.py covering origin sanitization, owner isolation, expiry and provider-only verification confirmation.
- Commit with new tests: 1691c7acaeae50b5b054f10c6a9c5170c2bf088d. CI has not yet been observed for this commit.
- This is storage groundwork only: no CAPTCHA detection, provider/browser adapter, Telegram challenge notification or automatic task resume is implemented.

- Follow-up hardening validates handoff expiry as timezone-aware ISO-8601 and normalizes it to UTC; regression tests cover malformed and timezone-naive timestamps. Latest code/test commits: 308c3dca5d9ea8025842db6edceb34f0775e492e and bd13cdb122c7bbaaf2c4d51b5873761ed609a1e6. CI remains unobserved.

Latest checkpoint HEAD: 6547cb83a73f528a5d57d5843009d83e70b260ac. Latest branch comparison: 146 commits ahead and 5 behind main; the five main-side commits are documentation-only. No CI run is currently returned for this exact HEAD.


## Owner-facing conversational control plane — 18.12.2026
- Owner does not want to use GitHub or edit code. Normal operation must be through a natural-language AI interface, initially a private Telegram chat.
- The owner speaks to Skynet. A server-side manager/orchestrator model interprets requests and chooses only tools approved by deterministic runtime policy. Specialist models may later handle bounded subtasks; the runtime owns permissions, queue, budgets, audit, approvals and external tool execution.
- Added MODEL_CONTROL_PLANE.md. The current runtime still has only one configured OpenAI-compatible model via OPENAI_MODEL; it is not inherently GPT-6 from ChatGPT app and does not use ChatGPT GO/Plus subscription. Multi-model routing is a future implementation.
- Telegram now accepts plain text and /run as owner_prompt jobs, with private-chat and numeric user-ID allowlist checks. Group/supergroup chats are rejected for now.
- Fixed next_job to JSON-decode the job payload before passing it to Agent; this was a runtime bug because Agent expects payload as a dictionary. Added regression coverage.
- Worker results/errors route only to the originating allowlisted private chat, rather than broadcasting every owner prompt to every configured user. Scheduled daily research remains an owner report.
- CI: run 171 SUCCESS (Telegram ingress/payload tests) https://github.com/bramanproject/Skynet/actions/runs/50221853527; run 169 SUCCESS (originating chat routing) https://github.com/bramanproject/Skynet/actions/runs/50221821536; run 172 SUCCESS (manager prompt boundaries) https://github.com/bramanproject/Skynet/actions/runs/50221888988.
- Voice, multi-model routing, task listing/cancel, capability registry in agent planning, service/account/payment tools, code sandbox and web dashboard are not yet implemented.
- No Railway deployment or live Telegram bot connection exists yet.


## Parallel company operations and reinvestment — 18.12.2026
- Owner requirement: commercial/revenue work and internal technology development must run concurrently; R&D must not stop unrelated revenue/customer work.
- Added `PARALLEL_COMPANY_OPERATING_MODEL.md`: separate commercial and capability portfolios; functional departments; one Director/CEO manager; isolated queues, priorities, concurrency and resource budgets; research/investment gates; finance cash waterfall; daily/weekly/monthly reporting.
- Department names are accountability boundaries, not a requirement to run a separate paid model per department. Start with one manager plus deterministic workflows and bounded specialists.
- Current combined Railway + model API ceiling remains USD 15/month. No GPU/server purchase, budget increase or recurring spend approved. No reinvestment percentage approved; calculate only from realized cash and propose an owner-approved rate after actual margin/reserve data exists.
- No revenue, live departments, multi-lane scheduler, finance ledger, reinvestment controls or deployed runtime are currently verified. This is architecture and owner direction only.
- Research references: NVIDIA full-stack platform/ecosystem strategy; Alphabet centralized AI research and AI infrastructure investment with explicit efficiency/cost considerations; Amazon customer-first, ownership, invention and measured investment principles. Adapt principles to Skynet's much smaller scale; do not copy large-company spending.
- New log: `CHAT_LOG/2026-12-18-parallel-company.md`.


## Cash ledger foundation and owner support — 18.12.2026
- Added financial_entries to SQLite using integer minor currency units, direction/category/source, evidence reference and pending/confirmed/voided lifecycle. Pending entries are not included in cash actuals; only confirmed entries with evidence count.
- Added Store methods record_financial_entry, confirm_financial_entry, void_financial_entry, and financial_summary; tests in tests/test_company_finance.py cover actual-vs-pending separation, inflows/outflows, voiding and validation.
- CI run 192 SUCCESS for ledger Store code: https://github.com/bramanproject/Skynet/actions/runs/50225686342. CI run 193 SUCCESS including ledger tests: https://github.com/bramanproject/Skynet/actions/runs/50225700697. Latest ASCII-only currency validation commit 2d090ace6033bc073eca611f8a640c5a462d9bfc passed CI run 194: https://github.com/bramanproject/Skynet/actions/runs/50225726078.
- This is a local database foundation only: no bank/payment connector, actual financial balance, revenue collection, investment approvals or dashboard exists.
- Owner should not purchase a server/GPU now. ChatGPT Plus may expose GPT-6.3 Astra as rollout permits, but owner should verify model picker availability before paying solely for Astra. ChatGPT subscription and API billing are separate. Existing combined Railway + API ceiling remains USD 15/month.
- When deployment is ready, owner assistance should be limited to one-time Railway setup and entering secrets directly in Railway Variables; never send secrets in chat.
- See CHAT_LOG/2026-12-18-finance-ledger-and-owner-support.md.

## Latest engineering checkpoint — company portfolios and worker lanes (18.12.2026)
- Latest code commits on branch reconcile/0.4.0-security-hardening-current:
  - 0d0a8bd: additive SQLite schema for company workstreams and investment proposals, plus legacy jobs-table column migration.
  - ab063e3: lane/priority/workstream/idempotency-aware enqueue and atomic lane-capacity claim.
  - c83052f: four-worker runtime pool with bounded per-lane concurrency and two reserved commercial slots when commercial work is queued.
  - 99aaac6: regression tests for portfolios, explicit owner investment decisions and lane scheduling.
- CI run 206 failed because one test expected empty owner-decision text to return false; the implementation correctly raises ValueError. The test was fixed. Run 212 passed on fd217e7: https://github.com/bramanproject/Skynet/actions/runs/50226404654. Additional migration/concurrency tests are in e0e89c9; CI run 213 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50226428279.
- The scheduler supports revenue, delivery, operations, engineering, research and core lanes. Global active cap 4; lane caps 2/2/1/1/1/1; commercial reserve 2.
- Workstream records distinguish commercial, technology and core portfolios. Investment proposals require explicit owner decision; there is no payment or deployment action.
- Important: this is source-code implementation only. No Railway runtime, persistent volume, API key, Telegram bot or live autonomous departments.
- Immediate next step: inspect CI 206, correct any failures, then test migration and concurrent claims. Do not merge/deploy; branch ancestry/security gates remain unresolved.

## Telegram-to-lane checkpoint
- Telegram owner prompts now enqueue into core lane with priority 10; fetch requests enqueue into research lane.
- Telegram chat/message IDs form an idempotency key to suppress duplicate tasks after repeated updates.
- Added replay regression test. Run 213 passed prior lane/migration tests; CI run 214 SUCCESS on commit 94bc1c5 for this change: https://github.com/bramanproject/Skynet/actions/runs/50226546994.

## Owner task control checkpoint
- Jobs now persist owner Telegram ID in an indexed column, enabling exact owner-only task history queries.
- Store methods list_owner_jobs and cancel_owner_job expose only the owner's tasks and cancel only jobs still queued. Running jobs remain non-cancellable in this first implementation.
- Telegram now exposes /tasks and /cancel <id> in the allowlisted private chat.
- Regression tests cover ownership isolation, queued/running behavior and command handling. CI run 215 failed due to test setup order (the supposedly queued job was claimed first). The test was corrected in a1d24e0; CI run 216 SUCCESS on commit a1d24e0: https://github.com/bramanproject/Skynet/actions/runs/50226826553.
- No deployment/live bot. Commands are code-only until the runtime is deployed.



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
