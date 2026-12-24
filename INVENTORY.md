# Инвентаризация модулей Skynet

Модулей 98, направленных зависимостей 414, групп совпадений 1.

Статические импорты внутри skynet_runtime. Динамические связи и совпадения поведения требуют отдельной проверки. Сравнение синтаксических деревьев функций от 20 узлов без имени и координат. Совпадение требует проверки назначения.

- dev_engine.state@71, director_pr.load@89

| Модуль | Зависит от |
|---|---|
| [__init__](skynet_runtime/__init__.py) | — |
| [acceptance_cases](skynet_runtime/acceptance_cases.py) | — |
| [agenda](skynet_runtime/agenda.py) | learning, owner_plan |
| [agent](skynet_runtime/agent.py) | brief, cloud_exam, deepseek_exam, desk_loop, direct_chat, evidence_digest, market, mission, safe_fetch_tool, source_registry, trial, work_probe |
| [audit](skynet_runtime/audit.py) | audit_resume, owner_plan |
| [audit_resume](skynet_runtime/audit_resume.py) | — |
| [audit_work](skynet_runtime/audit_work.py) | audit, autonomy, capability_gap, export_check, goal_planner, market, mission, opportunity_book, owner_plan, processes, sales |
| [autonomy](skynet_runtime/autonomy.py) | audit, audit_work, bench, continuation, council, department_briefs, dev_engine, director_pr, frontier, mission, owner_plan, portfolio, processes, senior |
| [backup](skynet_runtime/backup.py) | — |
| [bench](skynet_runtime/bench.py) | — |
| [brief](skynet_runtime/brief.py) | direct_chat, market |
| [build_models](skynet_runtime/build_models.py) | offer_rules, processes, senior |
| [capability_gap](skynet_runtime/capability_gap.py) | acceptance_cases, crm_worker, skill_cycle |
| [channel](skynet_runtime/channel.py) | diary |
| [checkpoints](skynet_runtime/checkpoints.py) | invoice_worker |
| [cloud_exam](skynet_runtime/cloud_exam.py) | — |
| [commercial_scheduler](skynet_runtime/commercial_scheduler.py) | safe_fetch_tool |
| [community](skynet_runtime/community.py) | — |
| [config](skynet_runtime/config.py) | — |
| [continuation](skynet_runtime/continuation.py) | agenda, media_sync, owner_plan, plan_checks |
| [council](skynet_runtime/council.py) | autonomy, bench, director_pr, dispatch_lab, mission, owner_cycle, owner_plan, portfolio, processes, senior |
| [crm_worker](skynet_runtime/crm_worker.py) | skill_cycle |
| [decision_lookup](skynet_runtime/decision_lookup.py) | — |
| [deepseek_exam](skynet_runtime/deepseek_exam.py) | direct_chat |
| [demand](skynet_runtime/demand.py) | director_core, model_choice, source_registry |
| [department_briefs](skynet_runtime/department_briefs.py) | owner_plan |
| [desk_loop](skynet_runtime/desk_loop.py) | market, sales, work_probe |
| [dev_engine](skynet_runtime/dev_engine.py) | autonomy, continuation, director_pr, media_sync, owner_plan, processes, senior, text_lab |
| [dev_queue](skynet_runtime/dev_queue.py) | director_core, owner_cycle, web_dialogue |
| [development](skynet_runtime/development.py) | department_briefs, director_core, director_pr, ideas, reproduce, senior, source_audit, workshop |
| [diary](skynet_runtime/diary.py) | — |
| [direct_chat](skynet_runtime/direct_chat.py) | deepseek_exam, development, director_core, engineering, ideas, learning, market, mission, model_turn, owner_cycle, owner_plan, release, reply_review, skill_review, source_audit, text_lab, workshop |
| [director](skynet_runtime/director.py) | agenda, community, demand, diary, direct_chat, ideas, learning, market, market_window, owner_plan, quality, source_registry, work_probe |
| [director_core](skynet_runtime/director_core.py) | dev_engine, market, mission, release, reply_review, workshop |
| [director_pr](skynet_runtime/director_pr.py) | director_core, owner_cycle, owner_plan, release |
| [dispatch_lab](skynet_runtime/dispatch_lab.py) | — |
| [editorial](skynet_runtime/editorial.py) | community |
| [engineering](skynet_runtime/engineering.py) | director_core, ideas, market, release, source_audit, workshop, wwr |
| [evidence_digest](skynet_runtime/evidence_digest.py) | model_guarded, safe_fetch_tool, source_registry |
| [export_check](skynet_runtime/export_check.py) | — |
| [finance_snapshot](skynet_runtime/finance_snapshot.py) | deepseek_exam, direct_chat |
| [free_probe](skynet_runtime/free_probe.py) | config, store |
| [frontier](skynet_runtime/frontier.py) | autonomy, bench, dispatch_lab, portfolio |
| [goal_planner](skynet_runtime/goal_planner.py) | — |
| [ideas](skynet_runtime/ideas.py) | demand, director_core, market, source_audit |
| [improvement](skynet_runtime/improvement.py) | ideas, text_examples, text_lab |
| [invoice_worker](skynet_runtime/invoice_worker.py) | director_core |
| [learning](skynet_runtime/learning.py) | agenda, checkpoints, director, director_core, invoice_worker, market, model_choice, skill_lab, skill_review, workshop |
| [main](skynet_runtime/main.py) | agent, brief, commercial_scheduler, config, desk_loop, development, direct_chat, director, director_core, evidence_digest, learning, market, model_guarded, owner_cycle, owner_plan, processes, release, sales, self_build, source_registry, store, telegram, trial, work_probe, workshop |
| [market](skynet_runtime/market.py) | demand, director_core, ideas, market_window, model_choice, safe_fetch, skill_lab, source_audit, text_lab, work_probe, wwr |
| [market_window](skynet_runtime/market_window.py) | — |
| [media_sync](skynet_runtime/media_sync.py) | — |
| [mission](skynet_runtime/mission.py) | agenda, audit, owner_plan |
| [model](skynet_runtime/model.py) | — |
| [model_choice](skynet_runtime/model_choice.py) | deepseek_exam, demand, director_core |
| [model_guarded](skynet_runtime/model_guarded.py) | model_turn |
| [model_turn](skynet_runtime/model_turn.py) | — |
| [offer_rules](skynet_runtime/offer_rules.py) | offer_samples |
| [offer_samples](skynet_runtime/offer_samples.py) | offer_rules, work_probe |
| [office](skynet_runtime/office.py) | audit, mission, owner_plan, processes |
| [opportunity_book](skynet_runtime/opportunity_book.py) | market, sales, wwr |
| [order_quote](skynet_runtime/order_quote.py) | market, opportunity_book, sales |
| [owner_control](skynet_runtime/owner_control.py) | — |
| [owner_cycle](skynet_runtime/owner_cycle.py) | dev_engine, dev_queue, direct_chat, director_core, director_pr, finance_snapshot, owner_plan, owner_web, plan_checks, release |
| [owner_plan](skynet_runtime/owner_plan.py) | agenda, dev_engine, director_core, mission, plan_pr, private_agenda, release |
| [owner_tasks](skynet_runtime/owner_tasks.py) | direct_chat |
| [owner_web](skynet_runtime/owner_web.py) | processes, web_dialogue |
| [plan_checks](skynet_runtime/plan_checks.py) | backup, director_core, owner_plan, source_audit |
| [plan_pr](skynet_runtime/plan_pr.py) | director_core, owner_plan |
| [portfolio](skynet_runtime/portfolio.py) | agenda, autonomy, bench, council, desk_loop, frontier, ideas, market, mission, owner_plan, processes, sales, skill_lab |
| [private_agenda](skynet_runtime/private_agenda.py) | director_core, mission, owner_plan, plan_pr |
| [processes](skynet_runtime/processes.py) | autonomy, council, dev_engine, director_core, director_pr, main, owner_plan, senior |
| [project_memory](skynet_runtime/project_memory.py) | audit, decision_lookup, director_core |
| [quality](skynet_runtime/quality.py) | model_choice |
| [release](skynet_runtime/release.py) | backup, development, director_core, workshop |
| [reply_review](skynet_runtime/reply_review.py) | director_core, director_pr, mission, owner_cycle, owner_plan |
| [reproduce](skynet_runtime/reproduce.py) | improvement, text_lab |
| [safe_fetch](skynet_runtime/safe_fetch.py) | — |
| [safe_fetch_tool](skynet_runtime/safe_fetch_tool.py) | safe_fetch |
| [sales](skynet_runtime/sales.py) | desk_loop, invoice_worker, market, offer_rules, opportunity_book, order_quote, self_build, skill_lab, work_probe |
| [self_build](skynet_runtime/self_build.py) | build_models, dev_engine, director_core, offer_rules, offer_samples, owner_plan, sales |
| [senior](skynet_runtime/senior.py) | bench, director_core, processes |
| [skill_cycle](skynet_runtime/skill_cycle.py) | — |
| [skill_lab](skynet_runtime/skill_lab.py) | market |
| [skill_review](skynet_runtime/skill_review.py) | agenda, learning |
| [source_audit](skynet_runtime/source_audit.py) | engineering, ideas, market, source_history |
| [source_history](skynet_runtime/source_history.py) | ideas, market, source_audit |
| [source_registry](skynet_runtime/source_registry.py) | community, safe_fetch, safe_fetch_tool |
| [store](skynet_runtime/store.py) | backup, dev_engine, director_core, market_window, owner_plan |
| [sync_review](skynet_runtime/sync_review.py) | — |
| [telegram](skynet_runtime/telegram.py) | agenda, brief, channel, cloud_exam, community, crm_worker, deepseek_exam, demand, desk_loop, development, diary, direct_chat, director, director_core, editorial, engineering, export_check, finance_snapshot, ideas, invoice_worker, learning, market, mission, model_choice, office, owner_control, owner_cycle, owner_plan, owner_tasks, processes, project_memory, quality, release, reply_review, sales, skill_cycle, skill_lab, skill_review, source_audit, source_history, sync_review, text_lab, trial, workshop |
| [text_examples](skynet_runtime/text_examples.py) | — |
| [text_lab](skynet_runtime/text_lab.py) | ideas, improvement, market, text_examples, workshop |
| [trial](skynet_runtime/trial.py) | ideas, market, model_choice, sales, source_audit, work_probe |
| [web_dialogue](skynet_runtime/web_dialogue.py) | department_briefs, dev_queue, development, direct_chat, director_core, director_pr, mission, owner_plan, processes, senior, workshop |
| [work_probe](skynet_runtime/work_probe.py) | model_guarded, sales |
| [workshop](skynet_runtime/workshop.py) | department_briefs, director_core, engineering, ideas, market, media_sync, release, sales, skill_cycle, text_lab |
| [wwr](skynet_runtime/wwr.py) | demand, director_core, ideas, market, work_probe |
