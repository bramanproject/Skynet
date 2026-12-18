# Бесплатные варианты для Skynet · 19 декабря 2026

Проверены публичные условия, каталоги и перечни доступных серверов. Реальных запросов к моделям не было. Доступность для конкретного аккаунта владельца не установлена. Никаких регистраций, смены тарифа, изменения рабочего сервера или отправки сообщений из Telegram.

## Первый кандидат — Cloudflare Workers AI на Workers Free

[GPT-OSS 120B](https://developers.cloudflare.com/workers-ai/models/gpt-oss-120b/) и [GPT-OSS 20B](https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/) размещены у Cloudflare. Это модели OpenAI с открытыми весами, отличные от Astra. [Лицензия и условия](https://help.openai.com/en/articles/11870455-openai-open-weight-models-gpt-oss) допускают коммерческое применение в рамках правил использования.

[Тариф](https://developers.cloudflare.com/workers-ai/platform/pricing/) даёт 10 000 Neurons в сутки на весь аккаунт. Сброс в 03:00 по Москве. На Workers Free при исчерпании запросы останавливаются. На платном плане поведение другое. Не использовать платный план или предоплаченный шлюз для проверки бесплатного варианта.

| Модель | Neurons за миллион входных / выходных токенов | Запросов по 2 000 + 500 | Запросов по 10 000 + 3 000 |
|---|---|---:|---:|
| GPT-OSS 120B | 31 818 / 68 182 | 102 | 19 |
| GPT-OSS 20B | 18 182 / 27 273 | 199 | 37 |

Столбцы — независимые расчёты по всей дневной квоте, округлены вниз. Учитывать историю, системные инструкции, все тарифицируемые выходные токены и другие обращения. Для 24 больших запросов к 120B понадобится около 12 545 Neurons. Смешанный сценарий из 24 больших задач на 20B и 5 больших на 120B потребует около 8 941 Neurons. Расписание поиска в ChatGPT отдельно и эту квоту сейчас не расходует.

[Подключение через REST](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) требует идентификатор аккаунта и отдельный API-токен. [Документация по совместимости](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) описывает Responses API для GPT-OSS. До внедрения проверить доступность по региону и аккаунту, тариф, [обработку данных](https://developers.cloudflare.com/workers-ai/platform/data-usage/) и возможность подключения. [Cloudflare предупреждает о проблемах доступа из России](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/service-disruption/).

Следующий шаг при наличии подходящего аккаунта — отдельный тест на шести вымышленных сценариях из pilots/gpt_check.py с адаптером ответа Cloudflare. Сверить реальное потребление с расчётом. Проверить отсутствие платного перехода. Запретить отправку переписки и вызов инструментов до согласования. Существующий тест Cloud.ru обращается к другому провайдеру. Не подставлять в него токен Cloudflare.

## Резервные пути

- [GLM 5.3 через OpenRouter](https://openrouter.ai/z-ai/glm-5.3:free). В [списке серверов](https://openrouter.ai/api/v1/models/z-ai/glm-5.3:free/endpoints) при проверке указан Decart с нулевой ценой. [Общая квота бесплатных версий](https://openrouter.ai/collections/free-models/) без пополнения — 50 попыток в день, 20 в минуту. Совместимость с региональными условиями, строгим запретом хранения и лимитом генерации старого пробного клиента не установлена.
- У [бесплатного GPT-OSS 120B в OpenRouter](https://openrouter.ai/api/v1/models/openai/gpt-oss-120b:free/endpoints) увидели пустой список endpoints. Проверять повторно перед выбором. Одной страницы с нулевой ценой недостаточно.
- [Ollama для Windows](https://docs.ollama.com/windows) позволяет локально запустить [gpt-oss:20b](https://ollama.com/library/gpt-oss:20b) при наличии подходящего компьютера. Для автономной работы без домашнего компьютера нужен отдельный хост.
- [Использование плана ChatGPT в приложениях](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt) зависит от типа приложения и доступности интеграции. Для закрытого удалённого сервиса Skynet доступ не подтверждён. [Подписка Claude и Claude API оплачиваются отдельно](https://support.claude.com/en/articles/9876003-why-is-claude-api-usage-billed-separately-from-my-paid-claude-plan).
