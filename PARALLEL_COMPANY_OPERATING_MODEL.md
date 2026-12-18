# SKYNET — PARALLEL COMPANY OPERATING MODEL
Date: 2026-12-18
Status: owner direction captured; architecture proposal, not yet implemented or financially approved.

## 1. Core rule: commercial continuity and capability development run in parallel
Skynet must not stop revenue-oriented work whenever it researches or improves its own technology. The company has two persistent work portfolios:
- **Commercial portfolio:** discover and validate customer problems, acquire leads, qualify opportunities, prepare offers, deliver approved products/services, support customers, collect payment, measure retention and contribution margin.
- **Technology and capability portfolio:** improve internal automation, model routing, data acquisition, reusable tools, reliability, security, evaluation, and infrastructure efficiency.

A shared scheduler/manager allocates bounded worker capacity to both portfolios. A task in one portfolio must not pause unrelated jobs in the other. Only shared hard constraints (cash, compute, provider quotas, security incidents, owner pause, or a system-wide outage) may throttle both. A blocked task should pause only its own dependency chain.

## 2. Company structure and accountability
The Director/CEO agent is the single owner-facing interface and portfolio coordinator. Functional departments are responsibility boundaries, not necessarily separate paid models:
- **Revenue & Sales:** market discovery, lead research, qualification, offers, pipeline and follow-up.
- **Product & Delivery:** package validated customer value into repeatable products/workflows and deliver within approved scope.
- **Marketing & Growth:** positioning, channels, experiments, acquisition and conversion measurement.
- **Finance & Treasury:** cash ledger, costs, contribution margin, runway, budget, invoices and reinvestment proposals.
- **Engineering & Platform:** runtime, integrations, reliability, automation and internal tools.
- **AI Research & Model Lab:** benchmark models, inference efficiency, fine-tuning/distillation feasibility and controlled experiments.
- **Operations & Customer Success:** service quality, support, renewals and operational checklists.
- **Risk, Security & Quality:** independent review, permissions, tests, fraud/security controls and release gates.

At first, these can be workflows handled by one manager model plus deterministic jobs and a small number of specialist prompts. Do not instantiate one paid model per department by default. Create a separate specialist only when its workload, context, permissions or independent review justify it.

## 3. Parallel execution and resource isolation
Implement separate queues/lanes and budgets for:
1. revenue-critical work;
2. customer delivery and support;
3. platform reliability/security;
4. research and experiments;
5. scheduled reporting/administration.

The scheduler must support per-lane concurrency, priority, deadlines, retry/backoff, cancellation and resource ceilings. Research jobs cannot consume reserved capacity for live customer delivery or revenue-critical work. The manager can reprioritize based on evidence, but cannot silently disable a whole department. On low cash or infrastructure pressure, pause optional experiments first; preserve safe customer commitments and core operations.

Suggested initial scheduling policy (to validate in load tests): reserve capacity for revenue/customer delivery and core reliability first; cap exploratory R&D to a small fixed share of worker/compute capacity until stable revenue exists. This is a scheduling proposal, not a deployed guarantee.

## 4. Research-to-investment gate
Every technology idea enters an idea/research backlog, not directly into production. The sequence is:
1. identify the customer or internal bottleneck;
2. search existing capabilities and prior evidence;
3. compare build, buy, rent/API, open-weight/self-host and do-nothing alternatives;
4. estimate total cost (compute, storage, network, engineering time, maintenance, security, opportunity cost);
5. define measurable success criteria and a time-boxed experiment;
6. run in a sandbox with spend and resource ceilings;
7. compare results against baseline, including cost per successful task;
8. present a decision: reject, defer, run another experiment, or approve rollout;
9. stage rollout, monitor, and preserve rollback.

No model may approve its own budget, buy hardware, start paid subscriptions, raise provider limits, or deploy an unreviewed model. GPU/server purchases and material recurring commitments require an owner-approved business case.

## 5. Treasury and reinvestment policy
Track **realized cash**, not optimistic pipeline or forecast revenue. For each product/channel record gross receipts, refunds/chargebacks, payment fees, taxes/withholding where applicable, direct delivery costs, model/API costs, infrastructure, and contribution margin.

Proposed cash waterfall:
1. settle refunds, taxes, payment fees and direct obligations;
2. fund essential operating costs and a reserve/runway target;
3. identify genuinely free cash after those obligations;
4. allocate a pre-agreed portion of free cash to a reinvestment pool;
5. release investment tranches only against approved milestones and measured returns.

Before recurring revenue and a reliable cash reserve exist, keep the current owner-approved combined infrastructure + model API ceiling of **USD 15/month**. This ceiling is not permission to exceed provider controls or to spend on GPU hardware. No new GPU/server spend is approved by this document.

Once revenue is real and cashflow is measured, Finance should propose a reinvestment percentage and reserve policy based on margins, volatility, runway and growth opportunities. The percentage must be explicitly approved by the owner; do not invent a permanent split. Investments should be staged (small pilot → measured result → expansion) rather than a single large commitment.

## 6. Investment scorecard
Each proposed investment must include:
- problem and affected department/customer;
- baseline and alternative options;
- one-time and recurring cost, including GPU hours and engineering/maintenance;
- expected measurable benefit and uncertainty range;
- payback or value-realization hypothesis;
- impact on cash runway and reserved commercial capacity;
- data/privacy/security/licensing constraints;
- success threshold, deadline and stop-loss/rollback condition;
- owner approval state and actual spend to date.

For model infrastructure, benchmark quality, latency, throughput, VRAM/RAM, utilization, uptime, privacy, operational burden and cost per successful task. Rent or API access may be superior to buying GPUs at low utilization; purchase only when measured sustained workload and economics justify ownership.

## 7. Operating cadence and reporting
The Director should provide a concise daily report:
- cash received and contribution margin (only verified figures);
- active pipeline and next revenue actions;
- customer delivery/status and blockers;
- technology improvements shipped and evidence;
- experiments running, spend committed and results;
- risks/incidents and decisions needed from owner.

Weekly, compare department objectives with outcomes and reallocate capacity. Monthly, review cash, runway, reinvestment pool, product/channel economics and model/infrastructure utilization. Reports must distinguish actuals, estimates and hypotheses.

## 8. Current reality and implementation order
This is a target operating model, not a claim that these departments are live. Current Skynet runtime is not deployed, Telegram is not connected, no customer revenue is confirmed, and the current runtime does not yet implement multi-lane scheduling, finance ledger, reinvestment controls or a live department system.

Implementation sequence:
1. preserve security and get a fresh green CI on the current branch;
2. implement durable portfolio/department/task records and owner-visible status;
3. add isolated queues, lane priorities, concurrency/resource quotas and per-job cancellation;
4. add commercial opportunity/pipeline and customer-delivery tracking before claiming a sales engine;
5. add a finance ledger for verified receipts/costs and budget reservations;
6. connect capability registry and idea intake to the manager;
7. implement experiment proposals and approval gates;
8. add model routing and AI Model Lab benchmark workflow;
9. only after live evidence, add reinvestment pool calculations and optional GPU/server procurement proposals.

## 9. Owner's strategic intent
The owner wants Skynet to behave like a real company: earn revenue continuously, reinvest a controlled portion of actual proceeds into better technology, and scale only when economics justify it. Ideas are candidates for investigation, not automatic requirements. Revenue work and R&D must proceed concurrently, with transparent priorities, separate budgets and explicit approval for material spending.
