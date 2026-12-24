# Stage prompt library report

## Files created

- `prompt_library/stages/01_剧本理解.md`
- `prompt_library/stages/02_受控扩展.md`
- `prompt_library/stages/03_粗分镜.md`
- `prompt_library/stages/04_分镜审查.md`
- `prompt_library/stages/05_定向修订.md`
- `prompt_library/stages/06_详细镜头.md`
- `prompt_library/stages/07_AI单镜修改.md`
- `prompt_library/stages/08_素材需求规划.md`
- `prompt_library/stages/09_人物参考图生图.md`
- `prompt_library/stages/10_场景参考图生图.md`
- `prompt_library/stages/11_道具参考图生图.md`
- `prompt_library/stages/12_镜头首尾帧生图.md`
- `prompt_library/stages/13_视频平台Prompt编译说明.md`

## Checks performed

- Confirmed all thirteen required files were created under `prompt_library/stages/`.
- Confirmed every document contains the required headings: 用途、输入、System Prompt、User Prompt 模板、输出结构、自检、正确示例、错误示例.
- Checked user-template placeholders against the allowed vocabulary only: 剧本文本、原文节点、StoryBible、场次、受控扩展、粗分镜、审查报告、详细镜头、相邻镜头、用户修改要求、素材库、美术方向、平台约束.
- Checked every reasoning-stage system prompt requires a single valid JSON response and prohibits unsupported plot additions.
- Checked source-node traceability and ID preservation rules, including verbatim single-shot requirements: `只修改目标镜头`、`保留镜头 ID`、`保留 source_node_ids`.
- Checked detailed-shot schema covers framing, camera, composition, movement, focus, background color, lighting, action, micro-expression, performance intensity, audio, timing, and start/end states.
- Checked all image-prompt stages return positive/negative prompts, reference slots, aspect ratio, resolution, and planned—not already-existing—image states.
- Checked the platform compiler document specifies deterministic assembly from locked data rather than shot redesign.
- No manifest, schema, README, test, example, vocabulary, or platform files were created or edited.

## Fix round 1/5

### Files changed

- `prompt_library/stages/01_剧本理解.md`
- `prompt_library/stages/02_受控扩展.md`
- `prompt_library/stages/03_粗分镜.md`
- `prompt_library/stages/04_分镜审查.md`
- `prompt_library/stages/05_定向修订.md`
- `prompt_library/stages/06_详细镜头.md`
- `prompt_library/stages/07_AI单镜修改.md`
- `prompt_library/stages/08_素材需求规划.md`
- `prompt_library/stages/09_人物参考图生图.md`
- `prompt_library/stages/10_场景参考图生图.md`
- `prompt_library/stages/11_道具参考图生图.md`
- `prompt_library/stages/12_镜头首尾帧生图.md`
- `prompt_library/stages/13_视频平台Prompt编译说明.md`
- `.superpowers/sdd/2026-09-18-deepseek-prompt-library-and-baseline/stages-report.md`

### Checks and results

1. Command: `$need='## 用途','## 输入','## 执行步骤','## System Prompt','## User Prompt 模板','## 输出结构','## 字段说明','## 自检','## 正确示例','## 错误示例'; Get-ChildItem prompt_library/stages -Filter '*.md' | ForEach-Object { $file=$_.FullName; $name=$_.Name; $m=@($need | Where-Object { -not (Select-String -LiteralPath $file -SimpleMatch $_ -Quiet) }); "${name}:$($m.Count)" }`.
   Result: all 13 stage files report `0` missing required headings.
2. Command: `rg -n -F -e 'revision_attempt' -e 'revise_once' -e 'manual_review' prompt_library/stages/04_分镜审查.md`.
   Result: input state and fixed zero/one-attempt decision rules are present.
3. Command: `rg -n -F -e '完整替换' -e 'parent_shot_id' prompt_library/stages/05_定向修订.md`.
   Result: complete replacement plan and split-shot traceability are present in instructions, schema, and example.
4. Command: `rg -n -F -e '完整 ShotSpec' -e 'dialogue' prompt_library/stages/06_详细镜头.md prompt_library/stages/07_AI单镜修改.md`.
   Result: detailed shots expose verbatim dialogue and single-shot revisions return a complete ShotSpec.
5. Command: `rg -n -F 'missing_with_prompt' prompt_library/stages/13_视频平台Prompt编译说明.md`.
   Result: compiler schema, instructions, field explanation, and example consistently support `missing_with_prompt`.
6. Command: `$allowed='剧本文本','原文节点','StoryBible','场次','受控扩展','粗分镜','审查报告','详细镜头','相邻镜头','用户修改要求','素材库','美术方向','平台约束'; $tokens=Get-ChildItem prompt_library/stages -Filter '*.md' | ForEach-Object { [regex]::Matches((Get-Content -Raw $_.FullName),'\{\{([^}]+)\}\}') | ForEach-Object { $_.Groups[1].Value } } | Sort-Object -Unique; @($tokens | Where-Object { $_ -notin $allowed }).Count`.
   Result: `0` placeholders outside the approved variable vocabulary.
7. Command: `$n=0;$bad=0; Get-ChildItem prompt_library/stages -Filter '*.md' | ForEach-Object { [regex]::Matches((Get-Content -Raw $_.FullName),'(?s)```json\s*(.*?)\s*```') | ForEach-Object { $n++; try { $null=$_.Groups[1].Value | ConvertFrom-Json -ErrorAction Stop } catch { $bad++ } } }; "JSON_BLOCKS=$n; JSON_INVALID_COUNT=$bad"`.
   Result: `JSON_BLOCKS=39; JSON_INVALID_COUNT=0`.
