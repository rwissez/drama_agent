# Vocabulary, examples and platforms implementer brief

Work in `C:/Users/34748/Desktop/三个项目/剧本分析Agent_交付包_v3(1)/剧本分析Agent_交付包_v3/project`.

Create the professional vocabulary, few-shot examples and platform guidance for the standalone DeepSeek prompt library.

Requirements:

1. Read the full spec at `docs/superpowers/specs/2026-09-18-script-to-video-task-agent-design.md` and Task 5 in the implementation plan.
2. Create under `prompt_library/vocabulary/`: `景别与机位.md`, `角度与构图.md`, `运镜词库.md`, `动作与微表情.md`, `灯光色彩与背景.md`, `连续性规则.md`, `视频模型负面词.md`.
3. Each vocabulary entry gives name, narrative purpose, visual effect, limits, recommended combinations and common mistakes. Cover at minimum: 特写、过肩、低机位、三分构图、推镜、横移、微表情、背景色、轴线、道具持手.
4. Background color guidance uses hue + brightness + saturation + emotional purpose + environmental source. Avoid empty adjectives such as “高级感” as standalone instruction.
5. Create under `prompt_library/examples/`: `情绪反转.md`, `对话倾听与反应.md`, `多人物调度.md`, `道具与轴线连续.md`, `竖屏漫剧.md`, `审查与修订完整示例.md`.
6. Every example contains headings 输入、正确示例、错误示例、审查要点; use consistent fictional IDs and preserve `source_node_ids`. Each bad example demonstrates a specific error and each review supplies an executable correction. The vertical-drama example uses 9:16, close-shot readability and subtitle safe area.
7. Create under `prompt_library/platforms/`: `即梦.md`, `可灵.md`, `通用视频模型.md`.
8. Each platform guide covers input mapping, reference-image order, first/last-frame strategy, duration/aspect ratio, prompt ordering, negative prompts and manual-import checklist. Treat current platform limits as potentially changing and say `导入时以平台界面为准` rather than inventing fixed limits.
9. Do not create/edit manifest, tests, schemas, stages, README or complete example files. Do not dispatch subagents.
10. Self-review for completeness, inconsistent IDs and vague filler.

Write a full report to `project/.superpowers/sdd/2026-09-18-deepseek-prompt-library-and-baseline/vocab-examples-report.md` with files created and checks performed. Return only DONE or DONE_WITH_CONCERNS plus a one-line document summary.
