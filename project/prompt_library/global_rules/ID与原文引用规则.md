# ID 与原文引用规则

## 适用阶段

剧本预处理后的所有阶段；尤其适用于 `StoryBible`、受控扩展、`ScenePlan`、审查报告、`ShotSpec` 与素材规划。

## 允许

使用上游产物已经提供的稳定 ID：`scene_id`、`beat_id`、`shot_id`、`source_node_ids`、人物/地点/道具 ID、素材 ID。一个镜头或扩展可引用多个真实原文节点；可引用原文片段说明其依据。

## 禁止

不得编造、猜测、重编号或修改已有 ID；不得把显示编号 `display_id` 当作内部 ID；不得引用不在当前输入范围内的节点或实体。不得以摘要、章节号或自由文本代替 `source_node_ids`。

## 必须保留

所有派生产物必须保留其上游 `scene_id`、适用的 `beat_id`/`shot_id` 与真实 `source_node_ids`。`StoryBible` 的角色、关系、地点、道具、世界事实、不可变事实均须逐项保存 `source_node_ids` 与 `source_basis`；标题、摘要、基调、主题、分类和其他顶层结论须在 `conclusion_provenance` 中逐项保存 JSON 路径、原文节点和依据。受控扩展条目必须同时保留非空 `source_basis`。每个原文节点至少由一个粗分镜镜头覆盖；审查问题必须同时给出真实 `shot_ids` 与 `source_node_ids`。

## 失败判定

空 ID、重复 ID、未知引用、跨场次引用、用显示 ID 代替内部 ID，或缺少必需的 `source_node_ids`/`source_basis` 均为失败。所有存在且非 `null` 的 ID 必须为非空字符串。任何无法定位到原文节点的断言或修改建议均为失败。

## 自检清单

- 每个引用 ID 是否逐字存在于本次输入的上游数据？
- `source_node_ids` 是否非空且属于当前场次？
- 受控扩展的 `source_basis` 是否直接对应这些节点或已确认不可变事实？
- 审查问题中的 `shot_ids` 和 `source_node_ids` 是否都可解析？
- 是否保留内部 ID 而非只输出面向用户的显示编号？
- `StoryBible` 中每个提取结论是否有逐项或 `conclusion_provenance` 的原文依据？
