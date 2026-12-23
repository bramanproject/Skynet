# Chat log — 2026-12-18 — cash ledger implementation and owner support

Owner asked how to help accelerate Skynet and whether to pay for a server, ChatGPT Plus for GPT-6.3 Astra, or another service.

Guidance:
- Do not buy a server/GPU yet. Current runtime is not ready for deployment; branch reconciliation, security review, and operational gates remain.
- ChatGPT Plus can provide access to GPT-6.3 Astra as staged rollout permits, but verify that Astra is actually visible in the account model picker before paying solely for it. Plus does not provide a server API endpoint for Skynet.
- ChatGPT and API billing are separate. API usage must remain within the existing USD 15/month combined Railway + model API ceiling until owner explicitly changes it.
- No secret keys, Telegram bot tokens, or credentials should be sent in chat. Later enter them directly into Railway Variables.
- Owner can accelerate most by being available for one-time Railway configuration and secure secret entry when deployment is genuinely ready; no purchase needed now.

Implementation performed:
- Added financial_entries SQLite table with integer minor-unit amounts, currency, direction, category, evidence reference, and pending/confirmed/voided lifecycle.
- Added Store methods to record pending entries, confirm with evidence, void pending entries, and summarize confirmed cash inflows/outflows by currency.
- Pending pipeline estimates are excluded from actual cash totals; only confirmed entries count. This prevents leads/forecasts from being reported as received revenue.
- Added tests/test_company_finance.py covering pending-vs-actual, cash inflows/outflows, voiding, validation, and evidence requirements.
- GitHub Actions run 192 SUCCESS on Store implementation commit 590007d3ef56d0eff9e8e85337abb822c7a4d500; run 193 SUCCESS on test commit a007b21d727b4a7dd815f00fdcdba6c949a3f050. Run 194 for subsequent ASCII currency validation commit 2d090ace6033bc073eca611f8a640c5a462d9bfc was in progress at checkpoint.
- No live bank/payment connection, automatic revenue collection, actual cash balance, financial dashboard or investment approval workflow exists yet. Ledger is only a safe data foundation; it does not move money.
