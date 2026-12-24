# Global rules and schemas report

## Scope completed

Created the standalone DeepSeek prompt-library introduction:

- `prompt_library/README.md`

Created four global-rule documents:

- `prompt_library/global_rules/剧情边界.md`
- `prompt_library/global_rules/ID与原文引用规则.md`
- `prompt_library/global_rules/情绪过渡规则.md`
- `prompt_library/global_rules/JSON输出总则.md`

Every rule document includes the required sections: 适用阶段、允许、禁止、必须保留、失败判定、自检清单. Together they make the non-invention boundary explicit for plot facts, dialogue, people, relationships and outcomes. They also explicitly permit evidence-backed action, micro-expression, gaze, breathing, pause, environment response, recollection imagery and lengthened emotional transitions.

Created Draft 2020-12 schema contracts:

- `prompt_library/schemas/StoryBible.schema.json`
- `prompt_library/schemas/ElaborationPlan.schema.json`
- `prompt_library/schemas/ScenePlan.schema.json`
- `prompt_library/schemas/StoryboardReview.schema.json`
- `prompt_library/schemas/ShotSpec.schema.json`
- `prompt_library/schemas/AssetPlan.schema.json`

## Contract alignment

- Field names follow the existing `domain.models`, `domain.storyboard`, `domain.shot_spec`, `elaboration`, `storyboard_review`, and `asset_library` modules where equivalents exist.
- Controlled records use `additionalProperties: false`; dynamic entity-ID maps intentionally allow only string-valued or ID-array values.
- Elaboration items require nonempty `source_node_ids` and `source_basis`; their `dialogue` is limited by documentation to verbatim referenced dialogue and remains subject to deterministic program validation.
- Detailed ShotSpec records require `source_node_ids` and include subjects, composition, camera, lighting, background (inside composition), performance, duration, timeline, start/development/climax/end states, continuity and negative constraints.
- Storyboard review issues require traceable shot and source-node IDs; seven review dimensions match the existing module.

## Validation performed

1. Parsed all six `.json` schema files with PowerShell `ConvertFrom-Json`: all passed.
2. Walked every local `$ref` and confirmed it resolves to a `$defs` entry: all passed (65 local references checked).
3. Searched the newly created rule/schema library for unfinished placeholder markers: none found.
4. Manually cross-checked required fields and object boundaries against the existing domain models and the design specification.
5. Corrected one self-review finding before completion: elaboration `dialogue` now permits only verbatim source dialogue rather than incorrectly requiring it always be empty.

No manifest, tests, or stage prompts were created or changed.

## Integration follow-up

The root integration pass resolved all review findings: StoryBible conclusions now carry source provenance; world facts use a closed structured form; AssetPlan includes costume requirements and shot bindings; ShotSpec explicitly covers depth of field, background color and performance intensity; dialogue provenance and nonempty identifiers are constrained. All schema JSON files parse successfully and the prompt-library test suite checks Draft declarations, closed top-level objects and required-field presence. The environment does not include the optional `jsonschema` package, so this zero-cost delivery uses standard JSON parsing plus deterministic structural and cross-file checks rather than claiming third-party meta-schema validation.
