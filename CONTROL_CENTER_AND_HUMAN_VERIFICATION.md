# Skynet control center, voice interface and human-verification workflow

Status: approved product direction / architecture specification. This document does not claim that voice, CAPTCHA handling, service inventory or payment operations are implemented.

## Product direction

Telegram is the first owner-facing control plane for Skynet, not the permanent system backend. A future private Skynet web application/mobile app will use the same command, identity, approval, audit and job APIs. Telegram is an adapter over those services; business rules must not live only inside Telegram handlers.

The owner should be able to speak or type natural-language commands, inspect system state, receive reports, approve specific actions, and resume work blocked on a human step. The interface should be proactive about showing blockers and next actions, without requiring the owner to micromanage routine research.

## Telegram interaction model

### Initial secure surface
- Begin with a private bot chat and an explicit numeric Telegram user-ID allowlist. Never treat a display name, username, forwarded message or group membership as owner authentication.
- Keep commands and conversational requests available in the same private chat.
- Add a structured menu for: Overview, Tasks, Services & subscriptions, Payments & approvals, Research, Security, Settings.
- Use Telegram forum topics only as an optional later presentation layer in a dedicated private supergroup. Topics are a Telegram chat feature, not a backend architecture. The bot must bind each topic to a known function and continue enforcing the same owner identity and permission checks in every topic.
- Do not move the owner to a group merely to obtain topic-like organization. Private bot chat is the safer first milestone.
- Every command maps to a typed internal intent/job. The handler validates identity, parses intent, checks permissions, creates an auditable job/approval request, and returns a job or request ID.
- Long-running jobs report accepted / running / waiting for owner / completed / failed states. Updates must be idempotent and correlated to the originating chat and message.
- Provide /help, /status, /pause, /resume, /tasks, /services, /approvals, and /cancel <id> only when the corresponding backend capability exists. Do not expose fake commands before implementation.

### Voice
- Accept Telegram voice notes and audio files only from the allowlisted owner.
- Download files through Telegram's official Bot API with strict size, duration, MIME/type and timeout limits; never trust the supplied filename or content type alone.
- Transcribe using a configured speech-to-text provider through a separately budgeted adapter. API costs and provider data handling must be explicit; no silent paid fallback.
- Show the transcription and parsed intent before any high-impact operation. Low-risk read-only requests may be executed under the owner's configured policy; ambiguous or consequential commands require clarification/confirmation.
- Keep original audio retention off by default; retain only the transcript and minimal audit metadata unless the owner explicitly opts in.
- Voice authentication is not identity proof. A voice match must never replace Telegram user-ID allowlisting or action-specific approval.

## Human verification / CAPTCHA handling

Skynet should detect and classify a human-verification challenge and recover gracefully, not promise to defeat every CAPTCHA.

Supported workflow:
1. Detect a challenge or explicit provider verification requirement during a permitted browser/provider flow.
2. Record a human_verification_required event with provider, task ID, safe URL origin, challenge family if known, timestamp and expiry. Do not store challenge answers, session cookies or sensitive page content in logs.
3. Pause only the affected task and create a pending owner handoff.
4. Send the owner a Telegram message explaining which service requires verification, why the task is blocked, what official action is required, and a secure provider-controlled continuation link or browser handoff where available.
5. The owner completes the provider's official verification flow. Skynet resumes only after the provider flow reports success or the owner explicitly confirms completion and the session is revalidated.
6. Expire stale challenges, prevent replay, and record the result.

Policy:
- Do not bypass anti-bot controls, rate limits, access controls, account restrictions, KYC, region/sanctions restrictions or provider terms.
- Do not use CAPTCHA-solving farms, stealth fingerprints, proxy rotation or automated challenge-answering to impersonate a human or evade a provider's controls.
- Accessibility features and provider-approved verification mechanisms may be used where the provider permits them.
- If a CAPTCHA is not provider-approved for automation, hand it to the owner. If no legitimate handoff exists, stop and report the blocker rather than retrying aggressively.
- A CAPTCHA is not authorization to create accounts, spend money or access restricted data.

## Service and subscription inventory

The service catalog must distinguish:
- discovered public service (not necessarily an account the owner has);
- owner-confirmed account;
- OAuth/API connection;
- browser-managed login (metadata only; credentials held in a secrets manager);
- payment method reference;
- active subscription / recurring payment;
- cancellation or card-detachment state, with evidence and timestamp.

Never infer "all services where the owner is registered" from email search alone. Build a reconciled inventory from explicitly connected sources (e.g. owner-authorized email receipts, provider OAuth/account pages, and manually confirmed entries), show coverage and confidence, and label unknowns. Store only minimum metadata and source provenance.

The future /services command should support filters for connected accounts, subscriptions, renewals, payment method references and items needing attention. It must not expose full card numbers, CVV, passwords, session cookies or raw access tokens.

## Financial and account operations

Read-only discovery can be automated within granted scopes. Changes to payment methods, cancellations, account closure, new subscriptions, purchases and external communications require a separate permission policy.

For each consequential action, create a single-use approval record containing:
- exact service/merchant and owner account reference;
- exact requested operation (e.g. cancel renewal vs cancel service vs detach payment method);
- reason and expected effect;
- exact amount/currency and recurrence/maximum commitment if money is involved;
- fees, renewal date, cancellation/refund terms when known;
- payment instrument reference only (never PAN/CVV);
- scope, expiry, unique approval ID and evidence/source snapshot.

Any change in merchant, operation, amount, currency, recurrence, terms or payment instrument invalidates the approval and requires a new one. Approval must be bound to the exact action and expire after use or timeout. Provider-hosted checkout/confirmation is preferred. Never store raw card data or banking passwords.

## Shared backend and future Jarvis interface

Create a channel-independent command API:
- CommandRequest: owner identity, channel, conversation/thread, text/transcript, attachment metadata, idempotency key.
- Intent: typed action, entities, confidence, risk tier, required scopes and missing fields.
- Job: queued/running/waiting_owner/completed/failed/cancelled, progress, result reference and originating conversation.
- ApprovalRequest: exact action summary, risk, amount/terms, expiry and one-time approval token.
- HumanHandoff: provider, task, reason, secure continuation method, expiry and resume condition.
- AuditEvent: actor, action, resource, result, timestamp and redacted evidence.
- ServiceRecord: provider, owner-confirmed account reference, connection state, subscriptions, renewal metadata and provenance.

Telegram, web app and future mobile app must call the same application services. Authorization, payment policy, CAPTCHA handoff, task state and audit logic must be enforced server-side, not in client UI.

## Implementation sequence

1. Stabilize current runtime CI and branch reconciliation; retain private Telegram allowlist.
2. Add typed command/job contracts, idempotency keys, per-chat correlation and structured task status.
3. Add read-only Telegram menu and /tasks; keep existing /status, /pause, /resume, /run, /fetch behavior covered by tests.
4. Add human-handoff persistence and Telegram notification/resume flow; CAPTCHA detection is only added to approved browser/provider integrations, not arbitrary stealth browsing.
5. Add voice ingestion and transcription adapter with size/time limits, owner-only access, budget guard and transcript confirmation.
6. Add service catalog and read-only subscription inventory with provenance and coverage labels.
7. Add one-time action approval ledger and secrets-manager adapter before any account or payment mutation.
8. Build the private web dashboard on the same backend API; Telegram remains an adapter and emergency control surface.

## Explicit non-claims

At the time this specification was written, runtime has no voice-note ingestion/transcription, CAPTCHA detection/handoff, service inventory, subscription manager, payment-method detachment, approval ledger, secrets manager, topic routing, or web dashboard. These are planned capabilities, not deployed features.
