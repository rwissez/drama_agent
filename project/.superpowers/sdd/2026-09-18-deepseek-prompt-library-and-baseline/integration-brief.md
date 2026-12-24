# Prompt library integration implementer brief

Work in `C:/Users/34748/Desktop/三个项目/剧本分析Agent_交付包_v3(1)/剧本分析Agent_交付包_v3/project` after the rules, schemas, stages, vocabulary, examples and platform documents exist.

Integrate, test and export the prompt library without changing its authored content except to fix verified consistency defects.

Requirements:

1. Read Tasks 2, 6 and 7 of `docs/superpowers/plans/2026-09-18-deepseek-prompt-library-and-baseline.md` and the confirmed design spec.
2. Create `prompt_library/manifest.json` listing every managed file, its export path, stage and required flag. Export names follow the design: README becomes `00_使用说明.md`; folders become `01_全局规则`, `02_数据结构`, `03_阶段提示词`, `04_专业词库`, `05_少样本示例`, `06_平台适配`, `07_完整示例项目`.
3. Create `prompt_library_export.py` with `validate_prompt_library(source: Path) -> list[str]` and `export_prompt_library(source: Path, destination: Path) -> Path`. Reject absolute/parent paths, validate required sources, copy atomically per file, never delete unmanaged destination files, and provide a CLI accepting `--source` and `--destination`.
4. Create `test_prompt_library.py` covering manifest safety/completeness, UTF-8 readability, JSON parsing, required headings, allowed template variables, story-boundary phrases, required vocabulary terms, example sections, platform disclaimers, export preservation of unmanaged files and source/export SHA-256 equality.
5. Create `prompt_library/complete_example/` with `输入剧本.md`, `01_story_bible.json`, `02_elaboration.json`, `03_scene_plan.json`, `04_review.json`, `05_shot_specs.json`, `06_asset_plan.json`, `07_compiled_prompts.json`, `08_任务包说明.md`. Use a one-scene 8–12 shot version of 《温室来电》 with explicit source-node IDs, one emotional transition, one clue insert, one review correction, character/location/prop requirements and first/last-frame needs.
6. Create `test_agent_end_to_end.py` validating source coverage is 100%, entity and shot references exist, ordering is stable, duration/timeline boundaries are valid and asset-plan references resolve.
7. Update `README.md`, `演示脚本.md` and root `首次使用必读.txt` so they accurately describe the existing asset library, first/last-frame bindings, Jimeng task package, the new prompt library and the boundary that the app does not directly generate video.
8. Run focused tests, then the full zero-cost test suite. Do not call a live model API. Do not dispatch subagents.
9. Export to `C:/Users/34748/Desktop/提示词` only after validation is clean. Preserve unmanaged user files if the folder already exists.
10. Self-review the manifest, tests, documentation and exported file hashes.

Write a full report to `project/.superpowers/sdd/2026-09-18-deepseek-prompt-library-and-baseline/integration-report.md` with files changed, commands, full test summaries and export destination. Return only DONE or DONE_WITH_CONCERNS plus a one-line test summary.
