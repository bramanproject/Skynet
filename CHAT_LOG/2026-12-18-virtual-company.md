# 2026-12-18 — Virtual company, language models and idea governance

## Owner questions and direction
The owner asked for a clear distinction between the language model and an AI agent inside Skynet, whether Skynet will contain language models, and how each part functions. The owner proposed interacting with Skynet as with a real company: speaking to a Director or a department such as Marketing, and optionally assigning names to departments/tools so the interface is intuitive.

The owner also explicitly corrected the idea-capture process: an idea must not automatically become a requirement. First investigate and evaluate it, then recommend whether to accept, experiment, defer or reject. Only an explicit owner decision should promote it into approved requirements/decisions.

## Architecture explanation
- Language model: reasoning and language engine.
- Agent: model plus role instructions, context/memory retrieval, bounded tools, durable task state and an execution loop.
- Department: responsibility boundary implemented by an agent, deterministic workflow or both.
- Tool/capability: concrete operation; it need not be anthropomorphized.
- Runtime: deterministic queue, scheduler, persistence, permissions, budget, audit, execution and notifications.
A single model may serve multiple role-specific agents. Multiple departments do not imply one paid model or subscription per department.

## Work performed
- Added `VIRTUAL_COMPANY_AND_IDEA_INTAKE.md` describing the proposed org structure, role/name semantics, idea classification, research/evaluation lifecycle, approval gates and staged rollout.
- Updated `DECISIONS.md` to preserve the owner's direction while explicitly marking this as an operating-model proposal, not approval to build every department or launch multi-agent features immediately.
- The proposal recommends one Director/default interface first; specialist agents/workflows only when separate context, permissions, expertise or independent review adds measurable value.
- The idea lifecycle separates raw idea inbox, research brief, decision log, approved requirements, execution backlog and experiment log.

## Verification and repository state
- New policy document commit: `c19b95ca8c4a295fc6015082cafe108deedbea59`.
- Decision log commit: `7a24920da85149dc358bf00abd5ce6bf5453d252`.
- Working branch: `reconcile/0.4.0-security-hardening-current`.
- Compared with `main`: 150 commits ahead, 5 behind; history remains diverged. PR #1 remains draft/unmerged and reports non-mergeable. Do not merge or deploy.
- Workflow runs for the latest docs-only commits were not returned by the push-event query; latest branch CI and the human-handoff expiry tests still require explicit verification.
- No new runtime feature, named agent, Telegram deployment or multi-model router was implemented in this documentation checkpoint.

## Next engineering action
Continue the manager interface foundation: add owner-scoped task list/status/cancel and typed intent/clarification handling; connect capability and knowledge search before proposing new capabilities. Before merging, reconcile branch ancestry with main and obtain green CI for current runtime changes, including human-handoff expiry validation.
