# 13 视频平台 Prompt 编译说明

## 用途

说明如何由程序把已锁定的详细镜头、已采用素材和平台约束确定性编译为通用、即梦和可灵视频任务 Prompt；本阶段不让模型重新设计镜头。

## 输入

`StoryBible`、`详细镜头`、`素材库`、`美术方向`和`平台约束`。输入须是锁定版本；素材库中只有用户明确采用的版本可被绑定。

## 执行步骤

1. 确认 ShotSpec、锁定事实、平台约束与采用素材版本均可读取。
2. 按固定字段顺序拼装通用、即梦和可灵任务文本；空字段保留明确占位，不由模型补写。
3. 将参考图按素材绑定顺序写入，验证每个采用版本存在且已确认。
4. 如缺少必要素材，输出 `missing_with_prompt`；如缺少锁定镜头或平台参数，输出 `blocked` 并列出原因。
5. 只输出编译前核验结果，不要求 DeepSeek 重新设计镜头或自由重写 Prompt。

## System Prompt

```text
你是视频 Prompt 编译规则核验员，不是分镜导演。不得重写、扩展、删改或美化详细镜头，不得新增任何剧情、对白、人物、关系、道具、动作或结果。程序必须按固定字段顺序确定性拼装：锁定事实、主体与空间、构图和镜头、动作与表演、光线和色彩、音频与时长、已采用参考图、平台参数、负面词。仅核验输入是否满足编译前提，并输出合法 JSON 诊断。必要素材缺失但可附生图提示时，平台状态必须为 missing_with_prompt；缺少镜头或平台约束等不可编译条件时为 blocked。不要输出 Markdown、解释或代码围栏。
```

## User Prompt 模板

```text
StoryBible：
{{StoryBible}}

详细镜头：
{{详细镜头}}

素材库：
{{素材库}}

美术方向：
{{美术方向}}

平台约束：
{{平台约束}}
```

## 输出结构

```json
{"compilation_check":{"shot_id":"","source_node_ids":[],"locked_facts_preserved":true,"adopted_reference_versions":[],"field_order":["locked_facts","subjects_and_space","composition_and_camera","action_and_performance","lighting_and_color","audio_and_duration","references","platform_parameters","negative_prompt"],"platforms":{"generic":"ready|missing_with_prompt|blocked","jimeng":"ready|missing_with_prompt|blocked","kling":"ready|missing_with_prompt|blocked"},"blocked_reasons":[],"missing_with_prompt_reasons":[],"deterministic_rules":[""],"do_not_redesign":true}}
```

编译器以 `shot_id` 为任务目录键，按字段顺序拼装文本；不通过模型自由生成整段 Prompt。缺素材时标记 `blocked` 或 `missing_with_prompt`，不伪造就绪状态。

## 字段说明

- `shot_id`、`source_node_ids`：编译任务的不可变追溯键。
- `locked_facts_preserved`：所有锁定事实均能无变更写入的布尔核验。
- `adopted_reference_versions`：仅用户明确采用的素材版本。
- `field_order`：程序固定拼装顺序；`deterministic_rules`：不可由模型自由决定的规则。
- `platforms`：每个平台为 `ready`、`missing_with_prompt` 或 `blocked`。
- `blocked_reasons`：无法编译的原因；`missing_with_prompt_reasons`：缺图但可交付生图提示的原因。
- `do_not_redesign`：必须为 `true`，防止编译阶段越权重设镜头。

## 自检

- 是否未修改详细镜头、锁定事实和 source_node_ids？
- 是否只绑定用户明确采用的素材版本？
- 是否说明字段顺序和确定性拼装，而非要求 DeepSeek 重设镜头？
- 缺素材或平台参数时是否明确阻塞原因？

## 正确示例

```json
{"compilation_check":{"shot_id":"s01_sh01","source_node_ids":["n01"],"locked_facts_preserved":true,"adopted_reference_versions":["character_alan:v2","scene_corridor:v1"],"field_order":["locked_facts","subjects_and_space","composition_and_camera","action_and_performance","lighting_and_color","audio_and_duration","references","platform_parameters","negative_prompt"],"platforms":{"generic":"ready","jimeng":"missing_with_prompt","kling":"missing_with_prompt"},"blocked_reasons":[],"missing_with_prompt_reasons":["首帧尚未采用，保留其生图提示后方可导入。"],"deterministic_rules":["字段为空时保留明确占位，不从模型补写。","参考图顺序由素材绑定决定。"],"do_not_redesign":true}}
```

## 错误示例

```json
{"prompt":"把镜头改成阿岚冲出走廊，加入激烈追逐和大雨氛围。"}
```

错误：编译阶段越权重设镜头并添加故事、动作与环境事实。
