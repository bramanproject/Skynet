# Skynet model control plane and owner interface

Status: architecture decision plus initial Telegram natural-language ingress. The permanent server-side manager is not deployed.

## Owner experience

The owner should not need GitHub, a terminal, Python, JSON or slash-command syntax for normal work. The primary interaction is a private Telegram conversation: type naturally, later send voice notes, receive an acknowledgement/job ID, and get the result in the same chat. Structured menus and optional topics are navigation aids, not a replacement for natural language.

The owner speaks to Skynet, not directly to a provider model. Telegram is the channel adapter. A server-side application service validates identity and permissions, creates a durable job, invokes the manager model, dispatches approved tools, records evidence and returns a result to the originating private chat.

## Roles

### Owner
- Sets goals, priorities, constraints and budget ceiling.
- Approves exact high-impact external actions.
- Can pause/resume the system and inspect status.
- Does not need to operate GitHub or edit code.

### Manager / orchestrator model
- The primary conversational brain for owner requests and task planning.
- Interprets natural language into a typed intent and determines whether the request is read-only, internal engineering, or an external/high-impact action.
- Checks the capability registry and engineering knowledge before proposing a new tool.
- Selects only tools exposed by the server-side permission registry.
- Verifies tool outputs and reports what actually happened.
- Does not gain permissions by prompt instruction and cannot bypass approval gates.

### Specialist workers
- Optional lower-cost or task-specific models for extraction, classification, transcription, coding drafts, research synthesis and review.
- Workers receive bounded subtasks and return structured results to the manager.
- They do not independently approve spending, change accounts, deploy code or broaden permissions.

### Deterministic runtime
- Owns queue, scheduler, database, leases, retries, idempotency, rate limits, secrets references, budgets, approvals, audit trail, tool execution and notifications.
- Enforces authorization and safety outside the model. A model response is never itself proof that an action succeeded.
- Runs independently on the server after deployment; ChatGPT subscription sessions do not run this worker.

## Model routing

Use a model gateway with explicit per-task routing:
1. Deterministic Python and cached data first where possible.
2. Free/local or low-cost model for bounded extraction/classification only after quality, privacy, availability and rate-limit checks.
3. Configured low-cost paid model for ordinary conversation and synthesis.
4. Stronger model only for genuinely complex planning, difficult code review or high-risk analysis, with an explicit spend reservation.
5. If the preferred model is unavailable or the task exceeds its budget, pause/ask the owner or use an explicitly approved fallback. Never silently switch to a more expensive model.

Every route records provider, model, task class, estimated/actual cost, latency, result quality and fallback reason. Model routing is deterministic policy in the runtime, not a free-form choice by the model. Provider-side spend caps are still required.

The current runtime does not yet implement this multi-model router. It has one OpenAI-compatible configured model, OPENAI_MODEL, accessed through model_guarded.py; actual provider/model depends on deployment configuration. It is not automatically the GPT-6 model in the ChatGPT app and does not inherit a ChatGPT GO/Plus subscription.

## Tool authority

The manager sees only currently registered, approved tool schemas. Each tool has:
- stable capability ID/version and lifecycle status;
- strict input/output schema and bounded payload sizes;
- required permission scopes and risk tier;
- allowlisted provider/domain and rate/cost limits;
- timeout, idempotency and audit behavior;
- tests, last verification and known limitations.

Tool permissions are checked by the runtime at execution time. Model-authored text cannot grant itself access. New tools follow proposal → research → isolated implementation → tests/security review → PR → owner approval → deployment. No direct production self-edit or auto-merge.

## Action classes

- Read-only: inspect current runtime status or approved public sources within existing scopes.
- Internal reversible: create a research job, draft a plan, classify data, prepare code in an isolated workspace.
- Owner approval required: account changes, messages to third parties, purchases, subscriptions, payment-method changes, external publishing, production deployment and other consequential operations.
- Prohibited: bypassing provider security controls, KYC/region/sanctions restrictions, unauthorized access or anti-abuse controls.

Approvals are exact, single-use and expiring. The model may prepare an approval request but cannot approve it for the owner.

## Conversation and task lifecycle

1. Telegram validates numeric owner ID and private chat.
2. A natural-language message becomes a bounded owner_prompt job with originating user/chat/message metadata.
3. The manager interprets the request and either answers, asks one clarification, or dispatches approved tools.
4. Long work runs as a durable job with status and audit events.
5. The result or failure is sent only to the originating allowlisted private chat. Scheduled owner reports use the configured owner allowlist.
6. Future voice transcripts enter through the same command contract; voice is not an authentication factor.
7. Human verification and approvals pause the relevant job and resume only after the required trusted evidence/owner authorization.

## Current implementation checkpoint

- Telegram now accepts ordinary text messages from the numeric allowlisted owner in a private chat and queues them as owner_prompt; /run uses the same path.
- Job payload JSON is decoded when a worker claims it, so the agent receives the expected structured payload.
- Job results/failures are routed to the originating allowlisted private chat instead of being broadcast to every configured owner ID. Scheduled daily research remains an owner report.
- The agent system prompt now identifies it as the conversational Skynet manager and explicitly states its real tool boundaries. It must not pretend that account, payment, GitHub or Railway tools are available.
- Group chats are rejected in the first release. Topics are deferred until private-chat workflow and authorization are stable.
- Voice, multi-model routing, service/account tools, self-editing/code sandbox, task listing/cancellation and the web dashboard remain unimplemented.
- No runtime deployment exists yet. Telegram cannot be used until the bot token, owner ID and model API configuration are safely entered into the deployed service environment.

## Implementation order

1. Finish CI for natural-language Telegram ingress, decoded job payloads and originating-chat reply routing.
2. Add typed intents, task status/list/cancel and clarification flow.
3. Add capability-registry and knowledge-base lookup to manager planning.
4. Add explicit model gateway/routing and per-model budget policy.
5. Add human-handoff notification/resume, then voice transcription.
6. Add reviewed tool registry, isolated coding workflow and scoped approval ledger.
7. Deploy private runtime with persistent storage and secrets; test restart recovery and owner-only access.
8. Build a private web dashboard on the same backend API; keep Telegram as a supported control surface.

No user-facing feature should be advertised as available until deployed and tested end-to-end.
