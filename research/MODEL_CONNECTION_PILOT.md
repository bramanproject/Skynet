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
