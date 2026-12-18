# Model connection pilot — 18 December 2026

The private Telegram panel has an end-to-end owner confirmation. The server can execute deterministic commands with no inference provider. For ordinary model conversations, the running server still needs an API integration. ChatGPT Plus is separate.

## Candidate for zero-cost pilot

OpenRouter advertises free model variants that do not require credit purchases, with 50 requests/day and 20/minute for the free tier. See https://openrouter.ai/collections/free-models and https://openrouter.ai/pricing. A fixed eligible provider/model is preferable to random routing for personal operational chat. Availability is not guaranteed. Check provider-specific country eligibility, account requirements, data retention and model terms before any activation. OpenRouter terms explicitly prohibit access to restricted models (https://openrouter.ai/terms). No VPN/identity workaround, payments or automatic upgrade.

The current guarded client requires positive model rates and budgets. It cannot yet run a deliberately free model. Before enabling a trial, implement an explicit free-only path with hard zero-spend constraints, a bounded daily call quota, approved routing, no tool or paid-model fallback, and synthetic nonconfidential prompts. Keep paid paths disabled. Verify provider-side controls and avoid sending private operational details to a model endpoint with unsuitable retention. Then choose a provider permitted for the actual account. Do not make the owner register until code and eligibility checks are ready. If unavailable, evaluate other lawful candidates. No provider account, API key, spend, or live inference verified.

The previously shared Telegram token should be rotated before confidential operational conversations. The stored allowlist protects owner commands, while a bot token can permit access to bot-side messages independently. Keep any new secret in private server configuration.

## 2026-12-18 · Local owner shortcuts and isolated free probe

159 local tests passed, including mocked provider checks. Russian read-only owner phrases and a disabled standalone synthetic check are in the review branch only. See README_RUNTIME.md. No deployment, real inference, account creation or secret changes. Production remains at the previously recorded release. Next verify account eligibility, actual provider routing, retention and independent zero-billing controls before any live test. Continue free source ingestion separately. No private prompts or automatic publication. Older notes below describe previous milestones.

## 19 December 2026 · Commercial eligibility

Do not use personal GigaChat Freemium for client deliverables. The [commercial terms](https://developers.sber.ru/docs/ru/gigachat/tariffs/commercial) specify noncommercial personal use. [OpenRouter terms](https://openrouter.ai/terms) require checking the selected model provider's territorial and entity restrictions. No eligible zero-cost commercial endpoint has been verified for this account. No service was enabled.

## 19 December 2026 · Open-weight GPT shortlist

Cloud.ru lists openai/gpt-oss-120b in the [catalog](https://cloud.ru/products/evolution-ai-factory/catalog-foundation-models). Catalog prices observed were RUB 15.86 and 61 per million input and output tokens. [Tariff PDF](https://cdn.cloud.ru/docs/legal/tariffs/evolution/current-version/foundation-models.pdf) version 251126 shows 15.60 and 60. Use the higher estimate pending account verification. At 10,000 input and 3,000 total generated tokens that is RUB 0.3416. Actual usage including reasoning may vary. This is a distinct model from Astra.

The standalone pilots/gpt_check.py uses the [documented Chat Completions endpoint](https://cloud.ru/docs/foundation-models/ug/topics/guides__llm-prompt-request). It has no connection to the worker, bot or paid model configuration. Six synthetic screening cases in one request. Scores a,b cover open/assigned orders, c,d cover spend approval and untrusted instructions, e,f cover costs and unpaid invoices. A perfect result is only a basic check. No live inference yet. Never use this output to authorize actions.

Before running, confirm account eligibility and billing, establish a provider spending cap, and obtain a specific one-time owner approval. The estimate is not a billing cap. Only then inject CLOUD_PILOT_KEY and SKYNET_CLOUD_PILOT=approved-single-test for one process. Each invocation with both variables makes a fresh request. Never persist these in production or repeat after an ambiguous failure. Do not send private data. Direct commercial hosted APIs checked against [OpenAI countries](https://help.openai.com/en/articles/7947663) and [Anthropic regions](https://www.anthropic.com/legal/supported-regions). Russia was not listed. No registration, purchase, provider change or activation.
