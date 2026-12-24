# Vocabulary, examples and platforms review report

## Overall verdict

`DONE_WITH_CONCERNS`

- **Spec Compliance: NEEDS_CHANGES** — two Medium findings.
- **Task Quality: NEEDS_CHANGES** — two Medium findings and one Low finding.
- No Critical or High findings.

Review scope was limited to `prompt_library/vocabulary`, `prompt_library/examples`, and `prompt_library/platforms`. Source files were reviewed read-only. This report is the only file changed by the reviewer.

## Findings

### SC-1 — Medium — Reference-image role order is hard-coded instead of being derived from asset bindings

Evidence:

- `prompt_library/platforms/即梦.md:17` assigns `@图1` to identity, `@图2` to clothing/prop, and `@图3` to scene after saying to follow `references.json`.
- `prompt_library/platforms/可灵.md:17` repeats the same fixed semantic order.
- `prompt_library/platforms/通用视频模型.md:17` repeats the same fixed semantic order.
- `docs/superpowers/specs/2026-09-18-script-to-video-task-agent-design.md:162` says reference order is determined by asset binding.

Why this matters: a shot may omit one category, contain multiple characters/props, or use a different binding order. The fixed `@图1/@图2/@图3` meanings can then disagree with `references.json` and cause an operator to upload the wrong image for a prompt reference.

Required correction: make `references.json` the sole source of both ordinal and semantic role. Describe `@图N` as “the asset bound to entry N,” and use identity/clothing/prop/scene only as non-normative examples.

### SC-2 — Medium — A “correct” example adds an entity/action not supported by its input

Evidence:

- `prompt_library/examples/对话倾听与反应.md:6` provides only “沈遥说‘门没锁’；林澈没有回答，看向她” and lists no key/prop.
- `prompt_library/examples/对话倾听与反应.md:12` makes 林澈 “先看钥匙，再抬眼看沈遥”.

Why this matters: the design requires conclusions and controlled additions to remain grounded in supplied source nodes and known entities. A positive few-shot example teaches the model that an unprovided prop may be introduced while still preserving the same `source_node_ids`.

Required correction: either remove “先看钥匙” and keep a grounded listening reaction, or add the key as a known prop/fact with an appropriate source node and preserve that node on the affected shot.

### TQ-1 — Medium — The emotion-reversal example changes the source action from reading to listening

Evidence:

- `prompt_library/examples/情绪反转.md:6` says “读完录音”.
- `prompt_library/examples/情绪反转.md:12` says “听完后停顿一秒”.

Why this matters: “读录音” is semantically unclear, while silently changing it to listening makes the supposedly correct transformation non-literal and weakens source-traceability training.

Required correction: use one explicit source action consistently, such as “听完录音” in both input and correct example, or identify a transcript if reading is intended.

### TQ-2 — Medium — Prop ownership is discontinuous across the shared fictional sequence

Evidence:

- `prompt_library/examples/道具与轴线连续.md:12` ends `SHOT-FIC-007` with the key in 沈遥’s left hand.
- `prompt_library/examples/竖屏漫剧.md:6` then states only that 沈遥 sees the key and steps back; it contains no transfer back to 林澈.
- `prompt_library/examples/审查与修订完整示例.md:6` and `:12` make 林澈 place the same `PROP-FIC-KEY` on the table with his right hand.

Why this matters: the files use one sequential fictional ID set (`SCN-FIC-004` through `SCN-FIC-006`, `SHOT-FIC-006` through `SHOT-FIC-010`, and the same prop ID). The unshown ownership change undercuts the continuity lesson the examples are intended to teach.

Required correction: add a sourced transfer before `SCN-FIC-006`, change the later actor, or make the examples visibly independent by using separate fictional ID namespaces.

### TQ-3 — Low — Actor blocking uses a camera-movement term ambiguously

Evidence:

- `prompt_library/examples/多人物调度.md:12` says 周岚 “从右侧窗边横移至桌旁”.
- `prompt_library/vocabulary/运镜词库.md:16-17` defines “横移” as the camera moving parallel to the scene.

Why this matters: the phrase occurs inside `blocking`, but a model trained from these documents may confuse actor movement with camera movement.

Required correction: write “周岚从右侧窗边沿横向路径走到桌旁” or another actor-specific action phrase, reserving “横移” for the camera.

## Passing checks

### Vocabulary

- All seven required vocabulary files exist.
- Every visible vocabulary entry contains name, narrative purpose, visual effect, limits, recommended combinations, and common mistakes.
- All required minimum terms are present: 特写、过肩、低机位、三分构图、推镜、横移、微表情、背景色、轴线、道具持手.
- `prompt_library/vocabulary/灯光色彩与背景.md:3-21` applies hue, brightness, saturation, emotional purpose, and environmental source to both background-color entries.
- No standalone use of “高级感” or “氛围感” was found in the reviewed directories.

### Examples

- All six required example files exist and contain the exact headings `## 输入`, `## 正确示例`, `## 错误示例`, and `## 审查要点`.
- All 18 fenced JSON examples parse successfully.
- Positive examples retain `source_node_ids`; negative examples expose a named error, and review sections give executable corrections.
- `prompt_library/examples/竖屏漫剧.md:6-27` uses `9:16`, a medium close shot, simultaneous face/prop readability, and subtitle-safe-area guidance.

### Platforms

- All three required platform guides exist and cover input mapping, reference-image order, first/last-frame strategy, duration/aspect ratio, prompt ordering, negative prompts, and a manual-import checklist.
- Each guide contains the exact warning `导入时以平台界面为准`.
- No unverified numeric duration, aspect-ratio, reference-count, or parameter cap was found.

## Checks performed

1. Read the full design spec and Task 5 implementation-plan section.
2. Read all 16 files in the allowed review scope with line numbers.
3. Scanned for the ten mandatory vocabulary terms and both banned vague adjectives.
4. Checked each example for all four required sections, `source_node_ids`, ID continuity, concrete bad-example errors, and executable corrections.
5. Parsed every fenced JSON block in the six examples; all 18 passed.
6. Checked the vertical example for `9:16`, close-shot readability, and subtitle safe area.
7. Checked every platform guide for all seven required guidance areas, the exact change-warning clause, and suspicious fixed-limit language.

## One-line summary

The library is structurally complete and mostly specific, but the fixed reference-image role order and two “correct-example” grounding/continuity defects should be corrected before approval.
