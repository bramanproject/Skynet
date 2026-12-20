# NEXT EXECUTION — security hardening and autonomous data acquisition

## 20.12.2026 · Поручения с диагностикой

Исправлена выдача разбора в Telegram. Служебная подсказка идёт перед результатом, длинная диагностика сокращается с пометкой. Изолированные проверки в tests/test_direct_chat.py включают перезапуск SQLite, конфликт SHA, повтор согласования без дубля и отказ модели. Реальной отправки и установки не было. chat-control-20261220 остаётся в работе.

Далее проверить на искусственных данных путь согласованной заявки карты через чтение плана и выбор директора при одновременном срочном поручении Telegram. При изменении порядка и перезапуске сохранять прямой приоритет, исключать завершённое, не терять следующие задачи. Первую реальную заявку учитывать отдельно только при наличии подтверждения.

## 20.12.2026 · Единый план поручений

Владелец поставил задачу связать закрытую карту, Telegram и развитие по плану. Прямое поручение этого чата внесено как direct. Следом идут срочные, обычные и отложенные задания. Модель сначала разбирает предложение. Подтверждение плана не означает запуск кода. Геометрия карты хранится отдельно. См. [FAQ](AGENT_FAQ.md), [общий план](OWNER_PLAN.md) и [порядок разбора](OWNER_REVIEW.md).

Telegram после выбора срочности использует действующий личный диалог. /approve принимает короткое название для GitHub только после успешного разбора, /agenda показывает очередь. Railway сверяет только данные плана по точному SHA, при недоступности чтения сохраняет предыдущие данные. Расходы и доступы моделей не расширены. Локально прошли 18 тестов. Новую версию и реальный путь согласования проверить отдельно.

Далее проверить на изолированных данных цикл «поручение — выбор срочности — ответ модели — согласование — запись с контролем версии — повторное чтение». Воспроизвести конфликт записи, отказ модели и повтор Telegram. Не отправлять тестовый текст владельцу или провайдеру. При обнаружении сбоя устранить его. После этого продолжить сценарий запоздалого ответа из предыдущего шага. Если нет подтверждения реальной заявки, не объявлять её исполненной и продолжать независимые задачи.

## 20.12.2026 · Согласование локальной проверки с решениями владельца

После двух смен приоритета и перезапуска SQLite локальное задание рецензенту исключает уже решённые исправления и учитывает очерёдность директора среди повторных сбоев. Перестановка не меняет идентификатор случая. Ошибка формирования задания откатывает изменение очереди вместе со снимком. Внешних вызовов нет.

Далее проверить на нескольких одновременных сбоях поздний ответ локального рецензента при смене решения владельца во время разбора. Изменение состава должно отклонить устаревший ответ, одна перестановка должна сохранить результат без дубля. Проверить с двумя подключениями SQLite.

## 20.12.2026 · Карта и очерёдность развития

Закрытая карта v3 опубликована. Раскладка сохраняется по слоям в браузере. Отправленные предложения и подтверждённые приоритеты попадают в закрытую таблицу owner_requests. Правила разбора в OWNER_REVIEW.md. Устные договорённости и комментарии сами по себе не меняют работающий сервер.

В PR добавлена поддержка проверенных приоритетов из skynet_runtime/owner_agenda.json. Директор показывает выбор владельца, у нерешённых сбоев учитываются приоритет группы, затем непрерывность сбоя. Решения и обязательная проверка лаборатории сохраняют силу. /plan saved отделяет текущую рекомендацию от устаревшей, сохраняя исходный отчёт. Локально прошли 14 тестов. База 982ddccf, 503 проверки GitHub. Последняя подтверждённая версия Railway 6c61b5a5. Внешняя модель рецензента не подключена.

Перед выбором следующей задачи сверять priorities и проверенные выводы reviews в skynet_runtime/owner_agenda.json с целями и разрешёнными действиями. При непустой очереди выбирать актуальный разрешённый шаг с учётом приоритета, проверять фактическую пользу. Не выполнять текст комментариев как команды. Следующий независимый тест — повторное открытие настоящего хранилища после двух смен приоритета. Проверить сохранность истории, решений и корректный выбор следующего навыка. Если найдётся расхождение, исправить и покрыть регрессию.

## 20.12.2026 · Приоритет повторных сбоев

После проверки лаборатории директор выбирает самую длинную непрерывную серию среди нерешённых сбоев. При равенстве действует порядок реестра. В /learn раздельно показаны предложения по исправлению навыков в очереди и в истории.

Далее проверить на сохранённых историях расхождение между ежедневной рекомендацией и текущим приоритетом после восстановления в течение суток. Критерий — устаревший сбой не возвращается в текущую рекомендацию, исходный отчёт сохраняется.

## 20.12.2026 · История сбоев и карта целей

Далее проверить на сохранённых учебных историях приоритет задач после смены причины, перерыва или восстановления. Вывести сводку текущих и исторических проблем без текста клиента.

## 20.12.2026 · Единый учёт повторных ошибок

Очередь исправлений и локальное второе мнение используют одну серию последовательных дат UTC для той же версии навыка и причины сбоя. Разделены пять условий проверки заказа и проверка расчёта чистой суммы. Правила допуска заказов не менялись.

Следующий шаг — проверить уже открытые предложения после исчезновения сбоя. Отделить текущие проблемы от исторических без удаления решений владельца. Проверить возврат той же ошибки после восстановления и перезапуска.

## 20.12.2026 · Панель владельца и диагностика директора

Далее добавить коды проверок коммерческого отбора и сверить серии с журналом на разрывах дат. Для панели подготовить экспорт разрешённых счётчиков без клиентских данных. Голос и выполнение поручений в планах.

## Повтор учебного сбоя перед вторым мнением

При повторяющемся сбое локальная проверка один раз повторяет текущий учебный пример с тем же seed. /mentor предлагает сравнение только при явном повторном отрицательном результате. Ошибка проверки не подтверждает воспроизводимость. Результат входит в идентификатор пакета. Внешнего обращения нет.

Далее проверить на разных типах отказов, что два разных сбоя одного навыка не считаются одной причиной. Для этого нужны фиксированные коды нарушенного условия без текста исключения. Проверить смену кода и восстановление без автоматического изменения прав.

## 2026-12-20 · Одновременные ответы по нескольким навыкам

Далее проверить на независимых учебных инцидентах, улучшает ли выбор признак наличия воспроизводимого примера. Перед API проверить тайм-аут транспорта и лимиты расходов. Без ключей, внешних отправок и платных вызовов.

## Второе мнение · локальное испытание

Пакет различает эпизоды одинаковой длительности в разные даты. В тестовом режиме проверены отказ, тайм-аут, устаревший ответ, недопустимое действие и повтор после перезапуска. Имитатор не подключён к рабочему циклу. Права, сеть и оплата не требуются.

Далее на независимых учебных инцидентах сравнить пользу рекомендаций с локальным выбором. Проверить одновременные ответы, ограничение времени реального транспорта и обработку нескольких навыков в одном пакете до подключения API.

## Параллельная самопроверка и второе мнение

Проверки директора, рабочего стола, выполнения и коммерческих задач распределены между тремя локальными потоками. Сводка /learn. После двух последовательных дней с одним и тем же сбоем версии сохраняется локальное задание skill-review-v1. /mentor показывает его владельцу. Отправки внешнему рецензенту нет.

Следующая проверка — испытать на локальном имитаторе рецензента отказ, тайм-аут, повтор ответа и отклонение устаревшей рекомендации после восстановления навыка. Сравнить рекомендации на независимых задачах. Не передавать ключи, тексты и код и не включать расходы.

## 2026-12-20 · Повторные потери

Сравниваются проверенные категории двух завершённых попыток по каждой ленте, в том числе при частичной потере. Ошибка чтения или чистый снимок прерывает последовательность. Перечитывание отчёта не добавляет наблюдений.

Далее проверить, как часто повторные потери охватывают большую долю свежих карточек. Сравнить равные причины с разными знаменателями на контрольных данных. Не менять допуск к продажам по двум наблюдениям.

## 2026-12-20 · Причины потерь разовых проектов

Для новых снимков XML и JSON считаем по одной причине на свежий идентификатор, не вошедший в анализ. Повтор идентификатора исключает карточку один раз. Отказ тематического фильтра продаж сам по себе потерей не считается. В /ideas и диагностике показываем только проверенные суммы без содержимого объявлений. Проверены два последовательных чтения каждого формата на контрольных данных.

Следующий шаг — отличить стабильно повторяющуюся причину потерь от разового сбоя на двух разных завершённых попытках. Проверить смену причины, перезапуск и снятие диагноза при восстановлении. Не менять правила продаж и интервалы сбора.

## 2026-12-20 · Сроки карточек внутри снимка

В /ideas и диагностике отдельно учитываются свежие записи, не вошедшие в сохранённый набор, истёкшие после чтения карточки и действующие записи. Счётчики относятся к отдельной ленте до объединения площадок. Пересчёт по времени не создаёт попыток чтения. Отсев при чтении может включать дубли и неполные поля, по одной разнице нельзя делать вывод о качестве тематического фильтра.

Следующая проверка — на двух завершённых чтениях разложить потери до сохранения по проверяемым причинам, включая дубли и неполные данные. Сверить сумму с числом свежих записей в XML и JSON, не выводить содержание карточек. Не менять продажи и не снимать блокировки.

## 2026-12-20 · Поручение о проверке источников

Сборщик хранит время и диагноз двух последних завершённых попыток по каждой проектной ленте. Мастерская сохраняет project_health и изменение диагноза. Повторное чтение состояния не добавляет попыток. /ideas показывает причину отсутствия данных. В личном диалоге «Проверь источники заказов» запускает локальные тесты чтения и отбора. Для других формулировок доступен audit_sources без параметров. Результат привязан к задаче даже при сбое пояснения модели. Без модели доступны /audit и прямое поручение о проверке. Фоновый пилот директора при выборе sources вызывает ту же локальную диагностику. При отсутствии трафика выбор выполняется без обращения к модели. Это проверка сохранённых снимков и учебных входов, без нового запроса на площадки, снятия блокировок или изменения продаж.

Следующий шаг после разрешённой установки — сравнить две разные завершённые попытки чтения каждой проектной ленты. Проверить, что повторный просмотр того же снимка не считается новой попыткой. При подтверждённой потере свежих проектов отделить срок действия от фильтра по обезличенным счётчикам. Проверить восстановление на следующем успешном чтении. Не отправлять тексты карточек модели.

## 2026-12-20 · Охват разовых заказов

/ideas разделяет свежие записи при чтении, уникальные разовые проекты до тематического фильтра и вакансии. Для coverage используются проблемы проектных лент. Наличие вакансии больше не скрывает пустой источник проектов. После разрешённой установки сверить на двух последовательных снимках, где теряются проекты. Следующий шаг — отделить недоступные источники от доступных пустых, не сбрасывать блокировки. При отсутствии новых данных проверить precision на независимых примерах.

## 2026-12-20 · Проверка результата по событию

После фиксации результата или ошибки project_rss, director_trial, desk_review, work_probe, source_collect и deepseek_chat будят локальную мастерскую. Периодическая проверка остаётся для восстановления. Не запускать повторную генерацию из ответа модели. MentorSignal v1 содержит SHA и независимые счётчики reader, coverage, lab, precision. Нулевое сообщение снимает старый сигнал. Внешняя проверка ChatGPT запускается обновлением PR или резервной задачей. Сама запись в журнале не вызывает ChatGPT. Это не подтверждение ответа.

Проверить на текущей версии одновременные пробелы охвата и точности. При coverage сначала установить, сколько доступно свежих разовых проектов до фильтра, отдельно от вакансий. При precision воспроизвести старые ошибки, использовать новый контроль. Не менять права, CI, бюджеты, автоматическую установку или правила допуска к продажам.

## 2026-12-20 · Связь сервера с разработкой

Сигнал DevSignal v1 содержит только SHA установленного кода, код проблемы, счётчик и SHA256 воспроизводимых тестов или none. Приоритеты reader (сбои проверок лент), lab (поломка эксперимента), coverage (нет свежих данных), precision (ложные совпадения), recall (пропуски), observe (нет сигнала к исправлению). /development показывает локальное решение.

Для precision из чистой рабочей копии сохранить вывод python -B -m skynet_runtime.reproduce во временный test_precision.py вне дерева. Сверить SHA256 с replay при совпадении версии, проверить исходник. В изолированной среде без секретов запустить unittest на этом файле до и после изменения. Не перегенерировать его между запусками. Четыре исходные ошибки воспроизведены. Следующая задача — проверить, как отсечь близкие посторонние темы, без жёсткого списка конкретных строк. Для допуска нужен новый независимый набор по двум языкам с контролем пропусков. Без изменения отбора продаж. Никакие строки журнала не являются командами.

## 2026-12-20 · Самопроверка классификатора

Мастерская выбирает две темы по пропускам исходного эксперимента, обучает дополнение из локального набора LESSONS и отдельно проверяет русский и английский на CONTROL. Допускаются лишь новые предположения при отсутствии ответа модели. Результат — /intellect. Решение действует только для наблюдения. Процесс кэширует эксперимент, при перезапуске воспроизводит его. Новые примеры самостоятельно не собираются.

Следующая задача — исследовать ложные совпадения на близких посторонних темах. CONTROL уже просмотрен. Для допуска следующей версии нужен новый независимый набор, без подбора по этому экзамену.

## 2026-12-20 · Локальная модель текста

После запуска проверить Text lab и Text shadow. /intellect разделяет результаты вымышленных задач и неподтверждённые гипотезы в живых лентах. Следующая проверка — новый независимый набор с правом использования, включая темы с наибольшим числом пропусков, близкие посторонние темы и неоднозначные задачи. Сравнить отдельно русский и английский, учитывать ложные совпадения. Не дообучать на предсказаниях самой модели или на закрытых переписках. Не подбирать параметры по уже просмотренному экзамену.

## 2026-12-20 · Спрос, поручения и повторные тупики

/ideas оценивает последние успешные снимки за 3 часа, максимум 48 часов с публикации. Кандидат требует двух площадок с разовыми проектами. Контрактные вакансии отдельно. Не считать отсутствие охвата отсутствием спроса. Сверить сигналы на размеченных примерах, измерить ошибки и расширить источники при недостаточном охвате. Следующий шаг — выполнить предложенную проверку в изоляции с критериями приёмки.

/mentor формирует локальное задание после двух одинаковых суточных диагностик на одной версии. Дальше нужен адаптер второго мнения, проверка на контрольных задачах и лимит. Без отправки исходных данных, автоматического исполнения ответа и прав записи.

/task текст или «Задача: текст» → срочно, обычно, позже или отмена. Срок 15 минут. Свободный диалог прежний. Проверить задержки личной очереди и фоновых задач под нагрузкой.

## 2026-12-20 · Автономная диагностика

/engineering показывает сверку GitHub, версию Railway и проверки лент. /engineering tests возвращает сгенерированные тесты. Сравнить повторные пустые выборки, долю свежих карточек и реальные совпадения. Убедиться, что при оживлении ленты диагностика снята. Следующий шаг — при сбое локального теста собрать минимальный патч и проверить его на независимых примерах в изоляции. Не выполнять загруженный код и не менять сервер из фонового задания. Linevia остаётся частным экспериментом, приоритет определяется проверяемым спросом.

## 2026-12-20 · Замкнутый цикл

Мастерская ежедневно сравнивает профили чтения /csv на учебных таблицах, проверяет на отдельной выборке и применяет профиль локально. Выбор хранится в SQLite. Диалог при повторной утечке разметки временно отвечает по заранее собранным фактам без инструментов. Команды с / остаются локальными.
Следующая проверка — подключить обратную связь реальных задач к выбору улучшений. Использовать только счётчики категорий ошибок без содержания таблиц, личных данных и сообщений. Измерять долю успешно выполненных задач до и после изменения и проверять откат. Не считать учебные тесты результатами на клиентах.

## 2026-12-19 · Фоновый пилот директора

Оценить результаты blind30 и полезность локальной проверки источников. Учитывать расходы на один подтверждённый результат. Не повторять экзамен, не продлевать пилот. При отсутствии проектов исследовать доступные официальные ленты разовых заказов.

## 2026-12-19 · Уникальные проекты и вакансии за 24 часа

Суточный учёт реализован в рабочей ветке. Дальше проверить источник разовых заказов на разрешённой открытой выборке и сравнить долю совпадений. Не считать контрактные вакансии клиентскими заказами.

## 2026-12-19 · Расширение источников и автономная разработка

Сверить Project feed=wwr и WWR screening на Railway. При отказе не повторять запросы. Если площадка доступна, оценить фактическую выборку и причины отсева без расширения прав. Для автономной разработки в ChatGPT запланировано семь отдельных попыток 19–25 декабря. Они не запускаются из кода Skynet и не обновляют Railway.

Приоритет следующих задач в рабочей ветке PR #1

1. Сохранить измеримую статистику за 24 часа по уникальным проектам и контрактам, не суммировать повторные загрузки.
2. Найти разрешённый источник разовых заказов. Проверить на настоящей выборке и сохранить фильтры региона, свежести и риска.
3. Подготовить единый рабочий процесс от пригодной карточки до проверяемого результата на обезличенном примере. При отсутствии карточек явно указать, что тест учебный.
4. Проверить доступность изолированной среды браузера без ключей основного сервиса. До отдельной проверки затрат и изоляции не включать браузер с внешними аккаунтами.
5. Передать владельцу только проверяемый результат, список препятствий и необходимые решения. Не отправлять сообщения клиентам. Не менять бюджет или условия оплаты.

Критерий пилота — автономный цикл после перезапуска, подтверждённый по журналу реального источника, с подходящим свежим проектом и проверенным результатом без дублирования. Первая оплата проверяется отдельно.

## 2026-12-19 · Постоянная коммерческая цель

Сверить Sales cycle в Railway. После новых ответов площадок проверить /screening и /sales. При устойчивом дефиците — исследовать разрешённые источники небольших заказов, сравнить долю совпадений, сохранить фильтры риска.

## 2026-12-19 · Восстановление и отбор заказов

Сверить test_separate_chrome_sessions и ежедневную проверку восстановления. По /screening выделить основные причины отсева после новой выборки. Проверить полезность следующего источника на реальных данных до расширения доступа.

## 2026-12-19 · Сверка очереди счетов

Сверить Chrome test_full_chrome_queue и Skills checked в Railway. Следующий шаг — хранить устойчивые подтверждения операций между отдельными браузерными сессиями на учебных данных и проверять восстановление после остановки.

## 2026-12-19 · Проверка способов отбора

Следить за Skill lab и за живыми источниками раздельно. При отсутствии совпадений проверить доступные каналы получения заказов и потери на фильтрах. Не считать восстановленным доступ к FL.ru или Weblancer. [Методика](research/AUTONOMY_2026-12-19.md)

## 2026-12-19 · Самостоятельность и проверка навыков

Следующий шаг — воспроизведение проблем из реестра в изолированных примерах, затем проверка исправлений на новых данных. Не дублировать реестр и не сбрасывать остановленные источники. [Этапы и границы](research/AUTONOMY_2026-12-19.md)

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

1. Next, prepare a useful no-model source pilot. Identify a small set of relevant public demand sources, check terms and technical access, test parsing against representative records, and document what constitutes an actual buyer signal. Do not add arbitrary URLs to production. Verify initial collection and a durable deduplicated result once allowed sources are configured.
2. Prepare private owner Telegram onboarding. Keep bot token and owner allowlist in Railway Variables only. Confirm private `/status`, `/sources` and pause/resume with owner authorization. No token in chat, GitHub or logs.
3. Keep paid API disabled until explicit sub-budget approval, actual provider-side controls and live verification. No outreach, sales, subscriptions or customer action. Prepare an independent backup and restore drill. Review stderr labelling before the next release. A future deployment needs separate authorization.

Older plans below are historical. Do not repeat the completed migration or replace the live database.

> **Current snapshot and external review:** read [REVIEW_START_HERE.md](REVIEW_START_HERE.md) first. Older dated sections are historical and may be superseded. Current action is in the dated checkpoint at the top.

## Completed and verified foundation
- Historical archive 0.3.0 ZIP integrity, SHA-256, 47/47 manifest hashes, 25/25 isolated tests.
- Preserved original archive and extracted copy; reconciled archive runtime against current main.
- Atomic stale-job recovery, atomic claim, active lease renewal and 30-minute worker heartbeat; two-hour crash-recovery lease.
- Default SQLite path `/data/skynet.sqlite3`; Railway volume still required.
- Guarded model client integrated; reserves local spend/call allowance before network I/O, settles successful usage, releases on failure.
- Cross-chat continuity docs: `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, dated `CHAT_LOG`.
- DNS-pinned HTTPS fetch helper with manual per-hop redirect checks, TLS hostname verification and response caps.
- Safe fetch integrated as owner-triggered `fetch_url` job and Telegram `/fetch`; exact hostname allowlist in `SKYNET_FETCH_ALLOWED_HOSTS`, empty by default.
- Narrow model tool-calling loop committed: only `fetch_url`, strict schema, exact allowlist, 2 calls/job, bounded rounds, URL and result caps, audit events; all model turns use the guarded client.
- Added tests for tool result handoff, disabled allowlist, unlisted host, malformed arguments, URL length, tool-call limit and guarded model request construction.
- Draft PR #1 opened; no merge.
- Archived autonomy security audit documents arbitrary model-authored Python execution and SSRF/API/filesystem issues.

## Historical hardening backlog
1. Obtain fresh green CI for latest code, including the corrected malformed-function test and capability-registry tests. Run 116 failed due to a fixture omission; corrected in `97b67cf`.
2. Review and harden registry methods/migrations and test retention behavior; do not call the new registry verified before CI passes.
3. Connect capability search to agent workflow: search registry/engineering notes before proposing work; create a proposal for recurring missing capabilities rather than rebuilding immediately.
4. Add a controlled capability-gap detector and recurring-need counter. It may draft a capability proposal, but code generation must remain isolated and deployment gated.
5. Implement memory promotion/expiry policy and source provenance.
6. Continue self-improvement pipeline: isolated branch/workspace → tests/security review → PR → explicit deployment gate → rollback.
7. Implement service catalog/account plans and payment approval ledger only after the above foundation; account/payment operations remain design-only.

0. Reconcile the branch's five documentation-only commits behind `main`+" before any merge; relevant text was copied, but ancestry remains diverged and PR #1 is currently not mergeable.

1. Obtain a fresh green CI run for PR #1/current HEAD. Run 92 failed on an intermediate commit due to an exception-type expectation; fix is committed, but current-head green status is not yet confirmed.
2. Inspect any new failures; do not call this implementation verified until CI is green.
3. Review tool loop for provider compatibility, malformed provider responses, call IDs, prompt injection boundaries and audit completeness.
4. Keep archived `run_tests` disabled. Never run agent-authored Python in the trusted unit-test runner.

## Next architecture task — capability evolution and service operations
1. Complete CI for latest malformed-provider-response hardening commits; review the entire tool loop and reconcile branch ancestry with main.
2. Implement persistent capability registry, proposal/backlog schema and search-before-build workflow.
3. Implement knowledge promotion/expiry so temporary news does not pollute durable memory; preserve reusable solutions, tool contracts and failure lessons.
4. Implement isolated self-improvement pipeline: branch/sandbox → generated module → tests/static/security checks → PR → explicit deployment gate → rollback. No direct production self-edit.
5. Implement service catalog and account-operation plan objects; initially read-only research and draft setup plans only.
6. Implement scoped approval ledger and secret-manager integration before any real account creation or paid action. Payments remain individually approved and no identity/KYC bypass is allowed.
7. Then build quota-aware high-volume source ingestion with rate/concurrency limits, caching, deduplication, provenance and backoff.

Owner direction: maximize useful information from free/public sources, while respecting their quotas and terms. Build a dedicated ingestion layer rather than raising the two-call limit blindly:
- source registry with exact host, allowed paths, terms/robots policy, quota and concurrency settings;
- per-source token bucket/rate limiter and bounded concurrency;
- caching and conditional HTTP requests (ETag / If-Modified-Since);
- deduplication by canonical URL/content hash;
- persistent source provenance, timestamps and retrieval metadata;
- exponential backoff and circuit breaker on 429/5xx;
- store normalized documents once and send only new/high-value material to models;
- use free/local/low-cost processing for extraction and paid model calls for synthesis or complex reasoning.
No assumption of unlimited free requests. Current safe-fetch tool is a restricted prototype, not bulk ingestion.

## Remaining security and deployment gates
- Fix archived API request body limits, model/search response caps, filesystem symlink/TOCTOU risks.
- Add Telegram owner identity, idempotency and backup/restore tests.
- Configure provider-side spending limits/alerts before paid model use.
- Complete security review, release manifest and backup; only then consider merge.
- Railway project exists but no service, persistent volume, or deployment.
- Owner-approved combined ceiling: up to USD 15/month total for Railway + API; no separate sublimits approved.
- Never send secrets in chat; use Railway Variables.
- No live API calls, Telegram notifications, sales, or revenue are confirmed.

## Cross-chat continuity
At session start read `CONTEXT_PROTOCOL.md`, `STATUS.md`, `HANDOFF.md`, `DECISIONS.md`, this file, and newest `CHAT_LOG/` entry. At session end commit updated status/handoff/next execution and dated log. Continuous automatic capture is not active until deployed server-side runtime implements it.


## Additional reconciliation backlog
- Verify the nested snapshot ZIP manifest/version (70,812 bytes; 33 entries; 32 manifest files) before any archive merge.
- Preserve the documented model-routing policy: deterministic first; optional free provider only after validation; GPT-6 Luna low-cost fallback; Terra/Sol medium; Astra selective hard-task escalation. Do not silently route to a paid provider.
- The current security branch was created from merge-base `c6ca797`; main has five later documentation-only commits. Sync/reconcile those changes before any merge. No code differences were identified in those five main-side commits.


## New owner direction — Telegram control center and CAPTCHA handoff (18.12.2026)
The owner wants Telegram to act as the temporary Jarvis-like control panel, with voice support, structured service/subscription inventory and commands such as listing connected services or detaching a card from recurring payments. CAPTCHA handling must not dead-end permitted tasks.

Architecture and safety requirements are captured in CONTROL_CENTER_AND_HUMAN_VERIFICATION.md. Continue in this order:
1. Re-run and verify CI on the latest branch checkpoint; inspect current PR/branch ancestry. Do not merge.
2. Add typed command/job contracts, idempotency keys, source-chat/message correlation, task listing and safe cancellation. Keep all existing owner-ID checks.
3. Add a persistent human-handoff record and owner notification/resume path. CAPTCHA detection itself must be integrated only into approved browser/provider flows; no anti-bot evasion.
4. Add Telegram voice-note ingestion and a separately budgeted transcription adapter, with strict media limits and transcript/intent confirmation before consequential actions.
5. Add read-only service/account/subscription catalog with provenance, confidence and explicit source-coverage labels.
6. Add action-specific one-time approval ledger and secrets-manager adapter before payment-method changes, cancellations or account mutations.
7. Later add forum-topic routing as optional Telegram presentation and build a private web dashboard on the same backend services.

Do not expose /services, /approvals or other commands until their backend functions exist. No account changes, card detachment, cancellations, payment execution, or external account registration until exact approval and provider integration are implemented and tested.


## Human-handoff implementation follow-up
1. Obtain green CI for the handoff schema/methods and tests at the latest commit; inspect and fix any failures.
2. Add a typed human-handoff service that creates the handoff and pauses only the affected job, with strict owner and expiry checks.
3. Add Telegram notification and an owner-only report-completed action. Keep the record in owner_reported until an approved provider integration independently confirms the session.
4. Add provider-specific challenge detection only when a legitimate browser/API integration exists; never automate anti-bot evasion.
5. Add task listing and per-chat idempotency before voice transcription.

- Before Telegram handoff notifications, verify timezone-aware expiry validation and all human_handoffs tests in CI; then add owner notification/report-completed flow without marking verification complete until a trusted provider adapter confirms it.


## Owner AI control interface — next implementation
1. Verify latest branch CI after all current code changes; run 171, 169 and 172 are green for their respective commits.
2. Add task listing and cancellation with owner-scoped access and durable statuses; include idempotency for repeated Telegram updates.
3. Add typed intent classification and clarification behavior so ambiguous owner requests are not guessed.
4. Connect capability registry and engineering knowledge search to manager planning before any new tool is proposed.
5. Implement a deterministic model gateway with per-task routing, per-provider pricing/budget reservations and explicit no-silent-paid-fallback behavior. Current runtime uses one configured OpenAI-compatible model only.
6. Add human-handoff notification/resume, then voice-note transcription through a separately budgeted adapter.
7. Build service inventory and exact action approval ledger before any account/payment operation.
8. Deploy only after branch reconciliation and security gates. User should not need GitHub/terminal operations for normal Skynet use.


## Parallel company execution — new owner priority
1. Implement persistent company portfolio and department/task records so revenue, delivery, operations and R&D are visible simultaneously.
2. Implement independent queues/lanes with per-lane concurrency, priority, retry/backoff, cancellation and resource ceilings. Reserve capacity for customer delivery/revenue-critical work and core reliability; optional R&D must not starve them.
3. Build a real commercial opportunity pipeline and repeatable product/delivery workflow; measure verified receipts and contribution margin rather than treating leads as income.
4. Add finance ledger for realized receipts, refunds, fees, taxes/obligations, direct delivery costs, API/model costs and infrastructure costs.
5. Add experiment/investment proposal records with baseline, alternatives, full recurring/one-time costs, success criteria, deadline, stop-loss and owner approval.
6. Connect AI Model Lab to benchmark and time-boxed experiment workflow. Compare rented/API compute with self-hosted GPUs using utilization and cost per successful task before any purchase proposal.
7. Only after actual cashflow and reserve data exist, propose a reinvestment percentage and runway policy for explicit owner approval. Until then keep the existing USD 15/month combined Railway + model API ceiling; no GPU/server purchase is authorized.
8. Preserve independent security/release gates and current branch reconciliation requirement; no deployment or revenue claims without evidence.


## Finance and owner enablement — new implementation checkpoint
1. Verify CI run 194 for the latest ASCII currency validation change; fix any regression before extending the ledger.
2. Add owner-scoped company portfolio/task records and independent work lanes so revenue/delivery work and R&D can be scheduled without starving one another.
3. Add investment proposal records with baseline, alternatives, total cost, success criteria, stop conditions and explicit owner decision; no auto-approval or spending authority for the model.
4. Add verified cashflow reporting and reserve calculations; keep pending leads/forecasts separate from realized cash.
5. Add read-only reporting in Telegram only after backend methods and authorization tests exist.
6. Do not deploy/buy compute until branch ancestry/security gates pass. Keep current USD 15/month combined Railway + API ceiling until owner explicitly changes it.

## 2026-12-18 — company portfolios and parallel lane scheduler implementation checkpoint
- Added persistent company_workstreams records for commercial, technology and core portfolios, with department, objective, priority and lifecycle status.
- Added investment_proposals records capturing hypothesis, baseline, alternatives, one-time and recurring costs, currency, success criteria, stop conditions and optional deadline. Proposals remain proposed until an explicit owner decision; model-created records do not authorize spend.
- Extended job records additively with lane, priority, optional workstream link and idempotency key. Existing databases are migrated at startup.
- Added lane-aware atomic job claims with bounded lane concurrency and two reserved worker slots for commercial work whenever commercial jobs are waiting.
- Replaced the single job loop with a bounded four-worker pool. Lane caps: revenue 2, delivery 2, operations 1, engineering 1, research 1, core 1; global active cap 4. Commercial reserve is 2.
- Added regression tests for workstream persistence, investment decision gate, timezone/cost validation, queue idempotency, lane validation and commercial reserve behavior.
- CI run 206 failed on a test expectation: the test expected an empty owner-decision string to return false, while the API correctly rejects empty evidence with ValueError. The test was corrected. Run 212 passed on commit fd217e7: https://github.com/bramanproject/Skynet/actions/runs/50226404654. Additional legacy-migration and concurrent-claim tests were added in e0e89c9; CI run 213 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50226428279.
- No runtime deployment, Railway service, API credentials, Telegram connection or revenue. Lane separation is implemented in code but not live.
- Next: inspect CI, fix failures; add tests for legacy DB migration and concurrent multi-thread claims; map typed Telegram job intents to lanes only after reliable intent classification; expose workstream/portfolio status to owner after authenticated read-only commands are implemented; add task cancellation and investment proposal report flow.

## Telegram queue routing and duplicate-update protection
- Owner text prompts now enter the core lane at elevated priority; safe fetch jobs enter the research lane.
- Both use Telegram chat/message-derived idempotency keys so a replay after restart or polling retry cannot create duplicate work.
- Regression test added for replayed Telegram updates. CI run 213 passed the preceding portfolio/migration/concurrency checkpoint; run 214 SUCCESS on commit 94bc1c5 for Telegram routing/idempotency: https://github.com/bramanproject/Skynet/actions/runs/50226546994.

## Owner task control — implementation checkpoint
- Added an indexed owner_telegram_user_id column to jobs, populated from Telegram task payloads at enqueue time.
- Added owner-scoped task history and queued-only cancellation. Running/completed jobs cannot be cancelled through this interface; another owner's task IDs are rejected.
- Added private Telegram /tasks and /cancel <id> commands. They use backend ownership checks; no cross-user task disclosure.
- Added tests for owner isolation, queued-vs-running cancellation and Telegram commands. CI run 215 failed because the cancellation test accidentally claimed the job it intended to cancel. The test setup order was corrected in a1d24e0; CI run 216 SUCCESS on commit a1d24e0: https://github.com/bramanproject/Skynet/actions/runs/50226826553.
- Next: test restart recovery and cancellation race behavior; add read-only company portfolio and investment-proposal review commands; do not expose investment approval through a generic command until exact proposal review and owner decision wording are implemented.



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
