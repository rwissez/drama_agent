# 剧本智能体、素材库与即梦任务包 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 完成“原剧本受约束细化 → 可编辑分镜 → 多图素材库 → 缺图生图 Prompt → 即梦手动任务包 ZIP”的完整本地智能体。

**Architecture:** 新增独立的视觉细化、素材管理与即梦打包模块，继续由现有 Flask 工作台编排。DeepSeek 只生成结构化细化项和单镜建议；所有边界校验、素材 Prompt、文件存储、任务包和失效规则由本地确定性代码完成。

**Tech Stack:** Python 3.10+ dataclasses、Flask、Jinja、原生 JavaScript、JSON 文件仓储、`zipfile`/`csv`/`hashlib` 标准库。

**Spec:** `docs/superpowers/specs/2026-09-18-agent-assets-jimeng-package-design.md`

## Global Constraints

- 不新增剧情、人物、关系、事件结果或对白。
- 所有细化项必须引用真实 `source_node_ids` 和已有实体 ID。
- 回溯只能使用原文、人物历史或已经确认的事实。
- 图片只接受 JPEG、PNG、WebP，单文件不超过 10 MB，并使用内部安全文件名。
- 缺图时生成生图 Prompt，不把 Prompt 当成已上传图片。
- 第一阶段不调用即梦 API；ZIP 是供人工逐镜导入的任务包。
- 继续使用当前 DeepSeek 配置，不增加 OpenAI Key。
- 每项生产代码先有失败测试，再做最小实现。
- 当前目录不是 Git 仓库；以测试检查点代替提交步骤。

---

### Task 1: 视觉细化领域模型与边界校验

**Files:**
- Create: `elaboration.py`
- Create: `test_elaboration.py`

**Interfaces:**
- Produces: `ElaborationItem`, `BoundaryIssue`, `ElaborationPlan`, `validate_elaboration(plan, preprocess, bible)`, `build_elaboration_prompt(scene, nodes, bible, mode, target_duration)`。
- Consumes: `PreprocessResult`, `StoryBible` 和真实场次节点。

- [x] **Step 1: 写失败测试**

```python
def test_rejects_new_dialogue_and_unknown_facts():
    plan = ElaborationPlan(scene_id=scene.id, items=[
        ElaborationItem(id="el-1", source_node_ids=[node.id], kind="flashback",
                        source_basis="原文没有这件事", visual_action="新人物开枪",
                        dialogue="新增台词", estimated_duration=4)
    ])
    issues = validate_elaboration(plan, preprocess, bible)
    assert {item.code for item in issues} >= {"dialogue_not_in_source", "unknown_visual_fact"}

def test_accepts_silent_reaction_insert_and_supported_flashback():
    assert validate_elaboration(valid_plan, preprocess, bible) == []
```

- [x] **Step 2: 运行 `python -m pytest -q test_elaboration.py`，确认因模块不存在失败。**
- [x] **Step 3: 实现 dataclass 往返、八种 `kind` 枚举、ID/原文/实体/对白/时长校验。**
- [x] **Step 4: 实现 DeepSeek 系统 Prompt，明确“只扩展表现，不扩展剧情”，要求返回合法 JSON。**
- [x] **Step 5: 再次运行测试并确认通过。**

### Task 2: 细化存储、DeepSeek 路由与审核生命周期

**Files:**
- Modify: `project_store.py`
- Modify: `app.py`
- Modify: `workbench_service.py`
- Modify: `model_routing.py`
- Create: `test_elaboration_workflow.py`

**Interfaces:**
- Produces artifact kind `elaborations`，路由阶段 `script_elaboration`、`shot_revision`。
- Produces API: `POST .../elaborate`, `PUT .../elaboration`, `POST .../elaboration/review`。

- [x] **Step 1: 写失败测试**，断言细化产物可保存、模型阶段可路由、草稿不能被分镜读取、锁定后修改会清除该场 `scene_plans/storyboard_reviews/enriched_scenes/compiled_prompts/shot_asset_bindings`。
- [x] **Step 2: 运行 `python -m pytest -q test_elaboration_workflow.py`，确认 artifact kind 与路由缺失。**
- [x] **Step 3: 扩展仓储白名单和项目场次状态，保存 `ElaborationPlan.to_dict()`。**
- [x] **Step 4: 增加 `_call_project_stage("script_elaboration", ...)`，解析并校验模型结果；失败保留原文流程。**
- [x] **Step 5: 增加保存与审核接口，返回字段级和全局边界问题。**
- [x] **Step 6: 运行细化工作流、项目仓储、模型路由测试。**

### Task 3: 项目素材库与缺图 Prompt

**Files:**
- Create: `asset_library.py`
- Create: `test_asset_library.py`
- Modify: `project_store.py`

**Interfaces:**
- Produces: `AssetRecord`, `ShotAssetBinding`, `MissingAssetRequirement`。
- Produces: `save_asset(project_dir, file_stream, filename, entity_type, entity_id, role, view)`, `delete_asset(...)`, `compile_missing_asset_prompts(bible, shot, binding)`。

- [x] **Step 1: 写失败测试**，覆盖 PNG/JPEG/WebP 魔数、10 MB 限制、安全文件名、哈希、多图绑定、删除后缺图和人物/场景/道具/首尾帧 Prompt。
- [x] **Step 2: 运行 `python -m pytest -q test_asset_library.py`，确认模块不存在。**
- [x] **Step 3: 实现 `AssetRecord` JSON 往返、文件魔数识别、SHA-256、内部 `asset-<uuid>.<ext>` 文件名和原子索引写入。**
- [x] **Step 4: 实现素材删除时清理全部镜头绑定。**
- [x] **Step 5: 实现确定性缺图 Prompt：稳定主体 + 指定视角 + 美术方向 + 固定负面词。**
- [x] **Step 6: 运行素材库与项目仓储测试。**

### Task 4: 素材 API、视觉细化台与素材库 UI

**Files:**
- Modify: `app.py`
- Modify: `templates/workbench.html`
- Modify: `static/workbench-ui.js`
- Modify: `static/theatre-ui.css`
- Modify: `test_workbench_web.py`
- Modify: `test_theatrical_ui.py`

**Interfaces:**
- Consumes Task 2/3 的细化和素材接口。
- Produces素材 GET/POST/DELETE、镜头绑定 PUT，以及工作台“视觉细化台”“素材库”界面。

- [x] **Step 1: 写失败 Web 测试**，上传一张最小 PNG，断言返回内部资产 ID、实体绑定和页面预览；上传文本伪装 PNG 返回 415，超限返回 413。
- [x] **Step 2: 写失败 UI 结构测试**，断言细化项、边界状态、多角度上传、缺图 Prompt、镜头素材绑定控件存在。
- [x] **Step 3: 运行 `python test_workbench_web.py` 与 `python test_theatrical_ui.py`，确认失败。**
- [x] **Step 4: 实现 API，并通过 `send_from_directory` 只读取已经登记的内部素材文件。**
- [x] **Step 5: 实现细化草稿生成/编辑/锁定界面和素材实体卡片。**
- [x] **Step 6: 实现上传、删除、复制生图 Prompt 和镜头素材绑定交互。**
- [x] **Step 7: 运行 Web/UI/素材测试。**

### Task 5: 快捷选项与单镜 AI 建议

**Files:**
- Create: `shot_presets.py`
- Create: `test_shot_presets.py`
- Modify: `app.py`
- Modify: `coarse_editor.py`
- Modify: `templates/workbench.html`
- Modify: `static/workbench-ui.js`

**Interfaces:**
- Produces: `apply_shot_preset(shot, category, value)`，API `POST .../shots/<shot-id>/suggest`。
- Consumes: 当前镜头、前后镜、原文、锁定细化项和用户指令。

- [x] **Step 1: 写失败测试**，覆盖景别、角度、运镜、建立/反应/留白/插入/回溯/转场、表演和背景色快捷项；未知值拒绝。
- [x] **Step 2: 写失败集成测试**，单镜建议只能替换目标镜头，必须保留 ID、原文和实体引用，并让详细镜头、Prompt、素材绑定和即梦包失效。
- [x] **Step 3: 运行测试确认失败。**
- [x] **Step 4: 实现纯代码快捷项与抽屉按钮。**
- [x] **Step 5: 使用 `shot_revision` 阶段实现单镜建议，并调用现有校验器验证结果。**
- [x] **Step 6: 运行快捷项、场次规划和工作台测试。**

### Task 6: 即梦手动任务包编译器

**Files:**
- Create: `jimeng_package.py`
- Create: `test_jimeng_package.py`
- Modify: `app.py`
- Modify: `project_store.py`

**Interfaces:**
- Produces: `build_jimeng_package(project, scenes, bible, assets, bindings, output_path) -> PackageManifest`。
- Produces API: `POST /api/projects/<id>/jimeng-packages` 与下载接口。

- [x] **Step 1: 写失败测试**，在内存/临时目录中生成 ZIP，并检查 `manifest.json`、UTF-8 CSV、说明、缺图清单、每镜 Prompt、首尾帧 Prompt、相对素材路径和路径穿越防护。
- [x] **Step 2: 运行 `python -m pytest -q test_jimeng_package.py`，确认模块不存在。**
- [x] **Step 3: 实现 manifest dataclass 和稳定目录命名；使用 `zipfile.ZipFile` 直接写入，失败时删除临时文件。**
- [x] **Step 4: 复制已登记素材并生成 `references.json`；缺图时写 Prompt 与 `missing_assets.md`。**
- [x] **Step 5: 实现打包和下载 API，只允许已审核且已编译场次。**
- [x] **Step 6: 运行打包、仓储和 Web 测试。**

### Task 7: 即梦交付台、端到端回归与文档

**Files:**
- Modify: `templates/workbench.html`
- Modify: `static/workbench-ui.js`
- Modify: `static/theatre-ui.css`
- Modify: `README.md`
- Modify: `演示脚本.md`
- Create: `test_agent_end_to_end.py`

**Interfaces:**
- Consumes前六项全部能力。
- Produces完整工作台流程与《温室来电》端到端离线回归。

- [x] **Step 1: 写失败端到端测试**，创建《温室来电》项目、保存并锁定细化、保存粗/细分镜、上传人物 PNG、生成缺失场景和道具 Prompt、打包 ZIP，并断言 8–12 镜任务顺序稳定。
- [x] **Step 2: 写失败 UI 测试**，断言逐镜准备状态和“生成即梦任务包”按钮存在。
- [x] **Step 3: 实现即梦交付台，显示 `ready / missing_with_prompt / blocked`，支持选择场次并下载 ZIP。**
- [x] **Step 4: 更新 README 和路演脚本，明确手动导入边界和操作顺序。**
- [x] **Step 5: 运行所有新增测试。**
- [x] **Step 6: 运行全部零成本测试（排除 `test_workbench_live.py` 和会真实调用模型的脚本）。**
- [x] **Step 7: 检查设计要求逐项落实，记录仍需要即梦 API 权限才能完成的自动提交能力。**


