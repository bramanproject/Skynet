# Chat log — 2026-12-18 — Parallel company operations and reinvestment

Owner clarified that technology development must not stop revenue-generating departments. Skynet should run commercial activity and internal R&D in parallel, like a real company. If revenue is earned, an approved portion may be reinvested into better models, servers, GPUs or other capabilities, but spending must be justified and controlled.

Decisions/requirements captured:
- Separate commercial portfolio from technology/capability portfolio; unrelated work continues when one job is blocked.
- Department responsibilities: Revenue & Sales, Product & Delivery, Marketing & Growth, Finance & Treasury, Engineering & Platform, AI Research & Model Lab, Operations & Customer Success, Risk/Security/Quality.
- A single Director/CEO manager coordinates; departments are responsibility boundaries, not automatically separate paid models.
- Separate queues, priorities, concurrency/resource ceilings and budgets; research cannot consume reserved capacity for customer delivery/revenue-critical work.
- Research ideas require evidence, alternatives, cost/benefit, bounded experiment, baseline comparison, success criteria and owner approval before production or material spend.
- Track realized cash, refunds, fees, taxes, direct delivery costs, infrastructure/API costs and contribution margin. Do not treat pipeline as income.
- Current approved combined Railway + model API ceiling remains USD 15/month until explicitly changed. No GPU/server purchase or additional recurring spend approved.
- Future reinvestment rate and reserve target must be proposed from actual cashflow and explicitly approved by owner; no arbitrary percentage is silently adopted.
- Investment in GPU/servers should compare rental/API vs ownership and include utilization, cost per successful task, payback, maintenance, security and runway.
- Daily/weekly/monthly reporting should distinguish verified actuals from estimates and hypotheses.

Research references reviewed:
- NVIDIA describes a full-stack platform strategy combining hardware, software, libraries and ecosystem, with substantial long-term R&D investment. This supports building reusable platform capabilities rather than buying compute in isolation.
- Alphabet describes centralized AI research supporting products and major AI infrastructure investment, while also noting infrastructure/operating costs and efficiency work.
- Amazon's published principles emphasize customer-first work, ownership, invention, measured investment and stopping/expanding programs based on evidence.
These are operating examples, not templates to copy mechanically; Skynet's scale and cash constraints are very different.

Architecture file created: PARALLEL_COMPANY_OPERATING_MODEL.md.
No runtime implementation, revenue, department automation, GPU purchase or budget change was made. This is owner direction and a proposed operating model.
