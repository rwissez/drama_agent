# Stage prompts implementer brief

Work in `C:/Users/34748/Desktop/三个项目/剧本分析Agent_交付包_v3(1)/剧本分析Agent_交付包_v3/project`.

Create thirteen production-quality, standalone DeepSeek stage prompt documents.

Requirements:

1. Read the full spec at `docs/superpowers/specs/2026-09-18-script-to-video-task-agent-design.md`, especially sections 1, 3, 4, 6, 7 and 10.
2. Create under `prompt_library/stages/`: `01_剧本理解.md`, `02_受控扩展.md`, `03_粗分镜.md`, `04_分镜审查.md`, `05_定向修订.md`, `06_详细镜头.md`, `07_AI单镜修改.md`, `08_素材需求规划.md`, `09_人物参考图生图.md`, `10_场景参考图生图.md`, `11_道具参考图生图.md`, `12_镜头首尾帧生图.md`, `13_视频平台Prompt编译说明.md`.
3. Every file contains these headings: 用途、输入、System Prompt、User Prompt 模板、输出结构、自检、正确示例、错误示例.
4. System prompts are directly copyable into DeepSeek and demand valid JSON only for model reasoning stages. User templates use only these variables when relevant: 剧本文本、原文节点、StoryBible、场次、受控扩展、粗分镜、审查报告、详细镜头、相邻镜头、用户修改要求、素材库、美术方向、平台约束.
5. Preserve IDs and source references. Never invent plot facts, dialogue, people, relationships or outcomes. Allow evidence-backed emotional transitions and recollection imagery.
6. Detailed-shot output covers shot size, camera position, angle, composition, movement, focus, background color, lighting, action, micro-expression, performance intensity, audio, timing and start/end states.
7. Single-shot revision says verbatim: `只修改目标镜头`, `保留镜头 ID`, `保留 source_node_ids`, and considers `相邻镜头`.
8. Image-prompt stages output positive prompt, negative prompt, reference slots, aspect ratio and resolution; they must not claim an image already exists.
9. Platform compiler instructions preserve locked facts and explain deterministic compilation rather than asking DeepSeek to redesign the shot.
10. Do not create/edit manifest, schemas, README, tests, examples, vocabulary or platforms. Do not dispatch subagents.
11. Self-review all variables and required headings.

Write a full report to `project/.superpowers/sdd/2026-09-18-deepseek-prompt-library-and-baseline/stages-report.md` with files created and checks performed. Return only DONE or DONE_WITH_CONCERNS plus a one-line document summary.
