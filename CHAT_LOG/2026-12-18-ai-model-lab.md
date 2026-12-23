# 2026-12-18 — Candidate idea: Skynet's own language model

## Owner's idea
The owner asked whether ChatGPT, Skynet, or stronger models could create a proprietary language model that improves over time and eventually approaches frontier systems such as Astra 6.3. They pointed out that open-weight models can be downloaded and self-hosted rather than accessed only through APIs. They asked whether an AI/model research department is needed and said "Продолжай".

## Governance classification
This is an IDEA / HYPOTHESIS under evaluation, not an approved requirement. Do not automatically add it to the implementation backlog or authorize GPU spend, model training, model downloads or a permanent department. Research first, then present a decision.

## Research performed
Created `research/AI_MODEL_LAB_FEASIBILITY_2026-12-18.md` with:
- distinction between self-hosting, RAG/memory, fine-tuning, continued pretraining, distillation and training from scratch;
- current examples including Qwen4-35B-A3B (announced 2026-12-04; Apache-2.0 per Hugging Face announcement) and DeepSeek-R1 distilled models;
- PEFT/LoRA, TRL post-training and vLLM serving references;
- comparison of API-only, self-hosted inference, fine-tuning, distillation and pretraining;
- staged benchmark-first recommendation, data controls, evaluation, rollback and economic gates.

## Preliminary conclusion
A model research function is strategically plausible, but a frontier model trained from scratch is not justified at Skynet's current stage and budget. The practical route to test is: benchmark actual Skynet tasks → pilot self-hosted open-weight inference → fine-tune narrowly with curated approved examples → distill selected skills if evidence supports it. Keep external frontier models as fallback/evaluators. There is no guarantee of catching Astra 6.3 in general capability; narrower specialist superiority may be possible.

## Next step
Before asking the owner to approve any ongoing department or spend, define representative task benchmark and compare candidate models on quality, cost per successful task, latency, hardware requirements, privacy and maintenance. Present evidence and recommendation for explicit owner decision.
