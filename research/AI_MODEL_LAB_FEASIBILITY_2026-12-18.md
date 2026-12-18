# Research brief — Skynet AI Research & Model Lab

Date: 2026-12-18
Status: IDEA UNDER EVALUATION — NOT AN APPROVED PRODUCT REQUIREMENT OR IMPLEMENTATION TASK

## Owner's idea
Create a Skynet department that develops and improves its own language model over time, initially using downloadable open-weight models rather than relying exclusively on paid external APIs, with a long-term aspiration to approach frontier systems such as the model the owner calls Astra 6.3.

## Problem to solve
Reduce long-term dependence on external model APIs, improve privacy/control, lower marginal inference costs where economical, and build durable model expertise and differentiation for Skynet.

## Important distinctions
1. Running downloaded weights is self-hosted inference, not creating a new model.
2. Retrieval/memory/knowledge stores improve what a system can access, but do not by themselves change model weights or general reasoning ability.
3. Fine-tuning adapts an existing base model to a target behavior/domain. Parameter-efficient methods such as LoRA/PEFT reduce the number of trainable parameters and resource requirements, but do not magically turn a small model into a frontier model.
4. Continued pretraining changes model weights using additional corpora and requires carefully curated data and significant compute.
5. Distillation transfers selected behavior/knowledge from a stronger teacher into a smaller student. DeepSeek-R1 published distilled 1.5B–70B variants based on Qwen/Llama families, illustrating the approach.
6. Training a competitive general-purpose frontier model from scratch is a fundamentally different undertaking, requiring very large compute, data, evaluation and research investment. It is not a sensible initial project for the current Skynet budget/stage.

## Evidence and current options
- Qwen4-35B-A3B was announced on 2026-12-04. Hugging Face's announcement describes it as a multimodal MoE model with approximately 35B main parameters and 3.8B active parameters per token, plus embeddings; it is licensed Apache-2.0 according to the announcement. This is a concrete example of a downloadable model family, but exact model-card terms and artifacts must be checked at selection time.
- Qwen4 model artifacts are documented for local deployment through engines including vLLM, SGLang and llama.cpp; performance and cost depend on hardware, quantization, context length and concurrency.
- DeepSeek-R1's published distillation family includes 1.5B, 7B, 8B, 14B, 32B and 70B checkpoints. Distillation is a practical route to compact specialist models, not proof that a small model matches its teacher in all domains.
- Hugging Face PEFT documents LoRA and other parameter-efficient fine-tuning approaches. These train a small set of adapter parameters rather than updating every base-model parameter.
- Hugging Face TRL documents SFT, DPO, GRPO, reward modelling and knowledge-distillation workflows. These are available building blocks, not turnkey guarantees of quality.
- vLLM provides an inference/serving engine with quantization and batching options; hosting still requires suitable compute and operations.

## Options compared

### Option A — Keep external APIs only
Pros: best access to high-end models without owning inference infrastructure; low initial engineering effort.
Cons: provider dependency, usage charges, external data processing, pricing/availability changes.
Use: keep as a strong-model fallback and independent evaluator.

### Option B — Self-host open-weight models without training
Pros: ownership of runtime, more control over data, predictable marginal cost at sufficient utilization, useful for routine bounded tasks.
Cons: GPU/server expense, operations, model quality limits, quantization trade-offs, updates and security maintenance.
Use: likely first practical experiment, subject to hardware and cost benchmark.

### Option C — Fine-tune an open-weight model
Pros: can improve specific repeatable tasks, style, structured outputs, tool selection or domain workflows; LoRA/PEFT lowers training footprint.
Cons: requires high-quality examples and evaluation; can overfit, forget general capabilities or learn errors; must retain a base-model rollback.
Use: after task logs and accepted examples produce a sufficiently clean dataset.

### Option D — Distill a strong teacher into a smaller student
Pros: can transfer selected skills into a lower-cost model; published DeepSeek-R1 distills demonstrate this family of methods.
Cons: teacher outputs may contain errors; synthetic data can narrow behavior; student does not automatically inherit all teacher abilities.
Use: later for specific task families with independent verification.

### Option E — Train a frontier general model from scratch
Pros: maximum theoretical control and ownership.
Cons: extreme compute/data/research cost, very long timeline, major talent and infrastructure needs; not justified by current budget or project maturity.
Use: do not pursue now.

## Recommended direction for evaluation
Recommend a staged, reversible AI Research & Model Lab initiative, but do not yet approve a full department, recurring GPU spend, or model-training program.

Stage 0 — Benchmark before build:
- Define Skynet's actual task mix (Russian conversation, planning, coding, research synthesis, tool calling, structured extraction, verification).
- Create a fixed, versioned benchmark from representative tasks with expected outputs/rubrics and held-out cases.
- Compare at least one strong external model and two suitable open-weight candidates on identical tasks.
- Measure task success, factuality, tool-call correctness, latency, tokens, memory/GPU requirements, cost per successful task, privacy and operational burden.
- Benchmark both quality and total cost of ownership; do not select by parameter count or marketing benchmark alone.

Stage 1 — Local inference pilot:
- Run a suitable open-weight model on rented GPU infrastructure or a controlled local machine.
- Do not purchase hardware until measurements justify it.
- Keep the strong external model as a fallback, with explicit routing and spend limits.
- No sensitive owner data in training datasets unless explicitly authorized and scrubbed.

Stage 2 — Data and fine-tuning pilot:
- Collect only approved, high-quality examples from successful and corrected tasks.
- Store source, permission, provenance, labels, quality score and exclusion reason.
- Create train/validation/test splits before training; never train on the held-out test set.
- Try LoRA/PEFT or SFT on one narrow, measurable task family.
- Evaluate for regressions, memorization, privacy leakage, prompt injection and tool misuse.
- Preserve immutable base checkpoints and rollback.

Stage 3 — Model improvement pipeline:
- Candidate generation, training, evaluation, red-team, independent approval and staged rollout.
- Model versions are immutable and signed/hashed; no self-promotion into production.
- Monitor drift and regressions; automatically roll back on defined failure thresholds.
- Research team can propose training runs, but cannot raise budgets, acquire data, change permissions or deploy models without approval.

Stage 4 — Consider original pretraining only if:
- Skynet has demonstrated sustained economic value from local models;
- there is a compelling domain or language niche not served by existing models;
- lawful, high-quality data is available;
- compute, research staffing, funding and evaluation justify the program;
- a formal feasibility study and owner approval exist.

## Critical design principle: separate memory from weights
Do not put every conversation, changing fact or temporary research result into model weights.
- Stable project facts, user-approved preferences and current knowledge belong in controlled stores with provenance and update/delete rules.
- Skills, tools and deterministic workflows belong in the capability registry.
- Model weights should be changed only for repeatable behavioral/capability improvements supported by curated examples and evaluation.
This separation reduces retraining costs and makes information easier to correct or expire.

## Risks and controls
- Licensing: verify exact model, tokenizer, training data and derivative-use terms before commercial deployment.
- Data rights/privacy: only use data Skynet is entitled to process and train on; exclude secrets, personal identifiers and unapproved private content.
- Quality collapse: benchmark, holdout sets, regression suites, rollback.
- Self-reinforcing errors: do not blindly train on model-generated answers; require external/independent verification and human labels for high-impact examples.
- Security: isolate training and inference; model output is untrusted; no unrestricted tools; keep permissions in deterministic runtime.
- Economics: compare cost per successful task, including idle GPU, storage, engineering and monitoring—not only token price.
- Frontier gap: do not promise to catch Astra 6.3 or any frontier model. Narrow specialist superiority may be achievable; general parity is uncertain and may remain uneconomic.

## Decision requested later
After Stage 0 benchmark and hardware/cost study, present the owner with:
- whether to establish the department as a permanent function or temporary research project;
- recommended open-weight candidate(s) and license review;
- hosting options and measured monthly cost;
- quality comparison against strong external models;
- proposed experiment scope, budget ceiling, risks and stop conditions.

Until then, this remains a researched candidate idea. No new production requirement, recurring expense, model download, training job or deployment is authorized.
 
## Sources
- Qwen4 announcement (2026-12-04): https://huggingface.co/blog/qwen4
- Qwen4 official model repository: https://github.com/QwenLM/Qwen4
- Qwen4 model card: https://huggingface.co/Qwen/Qwen4-35B-A3B
- DeepSeek-R1 repository and distilled checkpoints: https://github.com/deepseek-ai/DeepSeek-R1
- Hugging Face PEFT / LoRA: https://huggingface.co/docs/peft/en/package_reference/lora
- Hugging Face TRL post-training: https://huggingface.co/docs/trl/quickstart
- vLLM serving: https://docs.vllm.ai/en/stable/
