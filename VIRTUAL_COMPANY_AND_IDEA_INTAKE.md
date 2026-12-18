# Skynet — virtual company and idea intake policy

Date: 2026-12-18.
Status: proposed operating model and owner-direction record; not yet implemented as a live multi-agent organization.

## 1. The owner experience: one company, natural conversation

The owner should be able to speak naturally to Skynet as if speaking to a company:
- address the Director/CEO for priorities, cross-department work and final reports;
- address a department head (for example Marketing, Research, Finance, Engineering or Operations) for a specialist request;
- ask for a named specialist when the task requires it;
- let the Director route work to the appropriate department without requiring the owner to know internal tool names.

The Director is the default front door. Department names, employee names and titles are a user-friendly interface and an accountability convention. They must map to real task routing, instructions, knowledge scopes, tool permissions and evidence—not merely decorative role-play.

## 2. Language model, agent, department and tool

These are different layers:

- **Language model (LLM):** the reasoning/generation engine. It understands language, analyzes, plans, classifies, writes and proposes tool calls. A model by itself does not own durable tasks, run continuously, or have access to external systems.
- **Agent:** the runtime wrapper around a model (or model selection policy), role instructions, task state, memory/context retrieval, a bounded tool set and a run loop. It can plan a sequence, call permitted tools, inspect results and continue until a stop condition.
- **Department:** an organizational responsibility boundary. It may be implemented by one specialist agent, a workflow, deterministic code, or a combination. A department does not require a permanently running unique model.
- **Tool/capability:** a concrete operation or integration such as search, database query, document generation, code test, Telegram send or provider API call. Tools do not need human-like personalities.
- **Runtime/control plane:** the deterministic server software that stores tasks, schedules work, enforces permissions and budgets, runs tools, records evidence, handles retries and sends notifications.

One model can power multiple agents with different instructions and permissions. Multiple agents do not necessarily mean multiple paid model subscriptions. The model gateway can route different calls to different providers/models according to quality, privacy, latency and cost policy.

## 3. Proposed virtual company structure

### Director / CEO — default interface
Owns the overall task outcome, interprets the owner's request, decides whether to answer directly, ask one clarification, delegate or propose research. Coordinates departments, resolves conflicting recommendations and reports verified outcomes. Cannot override runtime permissions or approve owner-only actions.

### Research & Intelligence
Finds and compares information, records source provenance and freshness, distinguishes evidence from assumptions, and prepares decision briefs. Uses approved research sources and quota-aware collection.

### Marketing & Growth
Researches audiences, positioning, channels, campaigns, content plans, distribution and performance measurement. It may draft campaigns and assets; publishing, ad spend and external messaging remain gated actions.

### Finance & Commercial Analysis
Builds cost/revenue models, unit economics, pricing and scenario analysis. It may analyze and prepare proposals; payments, trades, subscriptions and financial commitments require explicit approval and applicable controls.

### Engineering & Product
Maintains Skynet, researches APIs and architecture, prepares code changes in isolated workspaces, runs tests and drafts pull requests. It cannot directly modify the live production runtime, auto-merge or grant itself new permissions.

### Operations & Integrations
Maintains service inventory, setup plans, integration health, recurring task schedules and provider workflows. Account changes and external writes require scoped permissions and approvals.

### Quality, Risk & Security
Independently checks important outputs, source quality, calculations, tests, security boundaries, costs and policy compliance. It reports defects to the Director and can block release/deployment when acceptance criteria fail.

This is an initial organizational map, not a commitment to create seven always-running agents. Start with one Director agent and selectively invoke specialist agents/workflows where separate expertise, context, permissions or independent review materially improves results. Do not create extra agents just to make the org chart look realistic.

## 4. Naming policy

Names may be assigned to the Director and specialist roles after the role contracts and routing are stable. Each named role must have a concise charter:
- name and title;
- mission and responsibility boundary;
- input/output contract;
- permitted knowledge and tools;
- approval limits and prohibited actions;
- quality criteria and escalation path;
- model routing policy (not a fixed model identity).

Names are presentation labels, not claims that a separate human or separate model exists. A department may be represented by a workflow rather than an autonomous agent when deterministic execution is more reliable.

## 5. Idea intake: an idea is not an approved requirement

The owner's statements must be classified before entering the durable requirements/decisions record.

### Intake classes
- **Idea / brainstorm:** a possibility to investigate. Store in a lightweight candidate inbox only; do not treat as a requirement or begin implementation automatically.
- **Question:** a request for explanation or research. Answer it; do not convert it into a product requirement unless the owner explicitly asks.
- **Hypothesis:** a claim or proposed solution that needs evidence. Test it before deciding.
- **Request / instruction:** a direct request to perform work. Clarify only if essential; still check feasibility, safety, cost and dependencies.
- **Constraint / preference:** a stated boundary or preference. Record as a candidate constraint, but confirm if it materially changes architecture, cost or risk.
- **Decision / approval:** an explicit choice after the relevant evidence is presented. Only this class can create or supersede an owner-approved durable decision.
- **Rejected / deferred:** an idea reviewed and not selected, or postponed with a reason and revisit condition.

Do not infer approval from enthusiasm, a hypothetical example, a question, or the phrase “what if”.

### Idea review lifecycle
1. Capture the idea verbatim in a candidate inbox with date, origin and the problem it might solve.
2. Restate the underlying problem separately from the suggested solution.
3. Search current code, capability registry, project docs and previous decisions to see whether it already exists or conflicts with existing work.
4. Research the market/technical options using authoritative current sources where relevant. Record source, date, terms, cost, availability, privacy/security implications and confidence.
5. Compare at least: do nothing/current process, reuse existing capability, buy/integrate a service, build a new capability. Include simpler alternatives where appropriate.
6. Assess expected value, user benefit, implementation effort, operating cost, ongoing maintenance, reliability, vendor lock-in, security/privacy/legal risk and effect on current milestones.
7. Produce a short recommendation: accept for design, run a limited experiment, defer, reject, or request one missing decision. State evidence and uncertainty.
8. Present the result to the owner. Do not silently turn a candidate into an approved requirement.
9. Only after explicit owner acceptance, add/update the durable decision and requirements; then create implementation tasks in the backlog.
10. If rejected or deferred, preserve the conclusion and reason so the same idea is not repeatedly re-investigated. Reopen only if new evidence or circumstances materially change.

### Low-risk exception
For inexpensive, reversible internal experiments that do not alter production, spend beyond an already approved cap, access private data, contact third parties or change external state, the system may run a bounded test if the owner has delegated that class of experimentation. It must label it as an experiment, set a time/cost limit and report the result. A test is not approval for full implementation.

### Approval gates
The owner must explicitly decide before:
- adding a material new product goal or changing a core project priority;
- committing recurring spend or exceeding the approved budget;
- creating/connecting external accounts or granting new scopes;
- sending messages, publishing, placing ads, buying, subscribing, trading or changing payment settings;
- deploying to production or materially changing security boundaries.

## 6. Records and traceability

Keep distinct records:
- **Idea inbox:** raw candidates and status (new, researching, ready for decision, accepted, experiment, deferred, rejected).
- **Research brief:** evidence, sources, alternatives, costs, risks and recommendation.
- **Decision log:** only owner-approved decisions, with date and superseding links.
- **Requirements/specification:** approved observable behavior and acceptance criteria.
- **Execution backlog:** implementation tasks linked to the approved decision/spec.
- **Experiment log:** hypothesis, bounded test, result and decision.

An accepted idea should link to its research brief and resulting decision. A rejected idea should retain the reason. Temporary research evidence should have timestamps/provenance/expiry and must not automatically become permanent project memory.

## 7. Quality and accountability

The Director owns the end-to-end result, but each department owns the evidence for its work. High-impact results should receive independent review. Reports must distinguish completed, tested, proposed, blocked and unavailable. No agent may claim an external action succeeded without trusted confirmation from the relevant tool/provider.

## 8. Rollout sequence

1. Keep the current single conversational manager as the first working implementation.
2. Define the typed idea/request/decision intake and candidate inbox.
3. Connect capability and knowledge search to manager planning.
4. Add department routing and charters; start with Research, Engineering and Quality as the first specialist workflows.
5. Add a named Director and department labels in Telegram only after routing is real and testable.
6. Add more departments only when actual workload and evaluation justify them.
7. Add task ownership, status, cancellation, reports and audit visibility.
8. Add voice through the same intent pipeline after transcription and confirmation safeguards exist.

## 9. Current reality

This document is a proposed architecture and process policy. The runtime currently has one configured OpenAI-compatible model and a narrow safe-fetch tool loop on an unmerged development branch. It does not yet have a live Director, named department agents, idea inbox/research approval workflow, multi-model routing, deployed Telegram bot or continuous background operation.
