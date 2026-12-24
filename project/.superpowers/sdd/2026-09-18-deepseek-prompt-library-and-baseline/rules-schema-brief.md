# Rules and schemas implementer brief

Work in `C:/Users/34748/Desktop/三个项目/剧本分析Agent_交付包_v3(1)/剧本分析Agent_交付包_v3/project`.

Create the global rules and schema portion of the standalone DeepSeek prompt library.

Requirements:

1. Read the full spec at `docs/superpowers/specs/2026-09-18-script-to-video-task-agent-design.md`, especially sections 1, 4–7 and 11.
2. Create `prompt_library/README.md`.
3. Create four complete files under `prompt_library/global_rules/`: `剧情边界.md`, `ID与原文引用规则.md`, `情绪过渡规则.md`, `JSON输出总则.md`.
4. Each rule file contains: 适用阶段、允许、禁止、必须保留、失败判定、自检清单. State explicitly that plot facts, dialogue, people, relationships and outcomes cannot be invented; transitions may be lengthened with evidence-backed action, micro-expression, gaze, breathing, pause, environment response and recollection imagery.
5. Create Draft 2020-12 JSON Schema files under `prompt_library/schemas/`: `StoryBible.schema.json`, `ElaborationPlan.schema.json`, `ScenePlan.schema.json`, `StoryboardReview.schema.json`, `ShotSpec.schema.json`, `AssetPlan.schema.json`.
6. Schemas use `additionalProperties: false` for controlled objects. Elaboration and shot records require `source_node_ids`; elaboration also requires `source_basis`. ShotSpec covers subjects, composition, camera, lighting, background, performance, duration, timeline, start/end state, continuity and negative constraints.
7. Align field names with existing domain modules where reasonable; schemas are documentation contracts and must be readable independently.
8. Validate every JSON file parses. Do not create or edit manifest/tests/stage prompts. Do not dispatch subagents.
9. Self-review for contradictions and placeholders.

Write a full report to `project/.superpowers/sdd/2026-09-18-deepseek-prompt-library-and-baseline/rules-schema-report.md` with created files and validation performed. Return only DONE or DONE_WITH_CONCERNS plus a one-line validation summary.
