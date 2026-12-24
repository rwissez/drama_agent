# DeepSeek 提示词资料库与工作台基线 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复当前工作台的已知断点，建立可重复导出的 DeepSeek 提示词与参考资料库，并在桌面生成完整的 `提示词` 文件夹。

**Architecture:** 项目内的 `prompt_library/` 是唯一真相源，保存 Markdown、JSON Schema 与完整样例；`prompt_library_export.py` 负责校验并原样导出到桌面。现有运行时 Prompt 逐步引用同一资料库中的规则片段，但本计划不接入付费生图 API。

**Tech Stack:** Python 3.10+、Flask/Jinja、pytest、Markdown、JSON Schema 文档、UTF-8 文件。

**Spec:** `docs/superpowers/specs/2026-09-18-script-to-video-task-agent-design.md`

## Global Constraints

- 不新增剧情、人物、人物关系、对白或事件结果。
- 仅允许扩展动作、表情、停顿、环境反应、自然情绪过渡、镜头表现和有原文依据的回忆画面。
- 每项扩展与每个镜头必须引用真实 `source_node_ids` 和已有实体 ID。
- DeepSeek 阶段输出结构化 JSON；平台 Prompt 由确定性程序编译。
- 桌面交付目录必须命名为 `提示词`，所有文本使用 UTF-8。
- 当前目录不是 Git 仓库；每项任务以测试结果和文件清单作为检查点，不执行 Git 提交。
- 本计划不调用真实模型 API，不产生图片或视频费用。

---

## File Structure

### Create

- `prompt_library/README.md`：资料库入口、使用顺序、变量说明和 DeepSeek 调用约定。
- `prompt_library/manifest.json`：全部资料文件、用途、阶段和版本清单。
- `prompt_library/global_rules/*.md`：剧情边界、引用、情绪过渡和 JSON 输出规则。
- `prompt_library/schemas/*.schema.json`：六类结构化输出契约。
- `prompt_library/stages/*.md`：十三个阶段的可复制提示词。
- `prompt_library/vocabulary/*.md`：七份电影与视频生成专业词库。
- `prompt_library/examples/*.md`：六类正反少样本。
- `prompt_library/platforms/*.md`：即梦、可灵和通用视频模型适配说明。
- `prompt_library/complete_example/*`：从示例剧本到任务包的完整离线样例。
- `prompt_library_export.py`：校验源资料库并安全导出到指定目录。
- `test_prompt_library.py`：文件完整性、JSON、变量、边界规则和导出测试。
- `test_agent_end_to_end.py`：零 API 的完整阶段数据链测试。

### Modify

- `templates/workbench.html`：修复字典 `items` 与 Jinja 方法冲突。
- `README.md`：同步现有素材库、首尾帧绑定和即梦任务包能力。
- `演示脚本.md`：增加受控扩展、素材检查和任务包演示步骤。
- `首次使用必读.txt`：增加桌面提示词资料库入口说明。

---

### Task 1: 修复视觉细化工作台渲染断点

**Files:**
- Modify: `templates/workbench.html`
- Test: `test_workbench_web.py`

**Interfaces:**
- Consumes: `scene["elaboration"]`，结构为 `{"items": [...], "status": "draft|reviewed"}`。
- Produces: 已保存细化稿时可正常返回 HTTP 200 的工作台页面。

- [ ] **Step 1: 增加精确失败断言**

在现有 `test_elaboration_asset_upload_binding_and_missing_prompt_web_flow` 中先断言页面状态，再检查中文功能区：

```python
response = client.get(f"/projects/{pid}")
assert response.status_code == 200
html = response.get_data(as_text=True)
assert all(label in html for label in (
    "视觉细化台", "素材库", "缺图生图 Prompt", "生成即梦任务包"
))
```

- [ ] **Step 2: 运行单测并确认失败原因**

Run: `python -m pytest -q test_workbench_web.py::test_elaboration_asset_upload_binding_and_missing_prompt_web_flow`

Expected: FAIL，模板中 `s.elaboration.items` 被解释为字典的 `items()` 方法。

- [ ] **Step 3: 修复模板字典访问**

把细化条目循环改成显式键访问：

```jinja2
{% for item in s.elaboration['items'] %}
```

同时搜索 `templates/` 中所有 `.items` 用法；只有确实需要调用字典方法的地方保留点号访问。

- [ ] **Step 4: 验证网页流程**

Run: `python -m pytest -q test_workbench_web.py test_theatrical_ui.py`

Expected: 全部 PASS。

- [ ] **Step 5: 记录检查点**

记录修改文件：`templates/workbench.html`、`test_workbench_web.py`，保存测试输出。

---

### Task 2: 建立资料库清单与导出器

**Files:**
- Create: `prompt_library/manifest.json`
- Create: `prompt_library_export.py`
- Create: `test_prompt_library.py`

**Interfaces:**
- Produces: `validate_prompt_library(source: Path) -> list[str]`，返回错误列表。
- Produces: `export_prompt_library(source: Path, destination: Path) -> Path`，目标已存在时只覆盖资料库清单内的文件，不删除额外用户文件。

- [ ] **Step 1: 写导出器失败测试**

```python
def test_export_preserves_unmanaged_user_files(tmp_path):
    destination = tmp_path / "提示词"
    destination.mkdir()
    personal = destination / "我的修改.md"
    personal.write_text("保留", encoding="utf-8")
    exported = export_prompt_library(LIBRARY_ROOT, destination)
    assert exported == destination
    assert personal.read_text(encoding="utf-8") == "保留"
    assert (destination / "00_使用说明.md").exists()

def test_manifest_paths_are_safe_and_complete():
    errors = validate_prompt_library(LIBRARY_ROOT)
    assert errors == []
```

- [ ] **Step 2: 运行测试并确认缺少模块**

Run: `python -m pytest -q test_prompt_library.py`

Expected: FAIL with `ModuleNotFoundError: prompt_library_export`。

- [ ] **Step 3: 定义清单格式**

`manifest.json` 使用以下固定结构：

```json
{
  "library_name": "剧本到分镜与视频任务包提示词库",
  "version": "1.0.0",
  "encoding": "utf-8",
  "target_model": "DeepSeek",
  "files": [
    {"source": "README.md", "export": "00_使用说明.md", "stage": "guide", "required": true}
  ]
}
```

后续任务向 `files` 数组加入每个受管文件；`source` 和 `export` 必须是相对路径，不能包含 `..` 或绝对路径。

- [ ] **Step 4: 实现安全校验与原子导出**

```python
def validate_prompt_library(source: Path) -> list[str]:
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    errors = []
    for row in manifest["files"]:
        src = Path(row["source"])
        dst = Path(row["export"])
        if src.is_absolute() or dst.is_absolute() or ".." in src.parts or ".." in dst.parts:
            errors.append(f"unsafe path: {row}")
        elif row.get("required") and not (source / src).is_file():
            errors.append(f"missing file: {src.as_posix()}")
    return errors
```

`export_prompt_library` 先写入目标同级临时目录，校验成功后逐文件 `replace` 到目标；不得递归删除目标目录。

- [ ] **Step 5: 运行测试**

Run: `python -m pytest -q test_prompt_library.py`

Expected: 当前仅因后续资料文件尚未创建而显示清单缺失；安全路径与用户文件保留测试通过。

---

### Task 3: 编写全局规则与 JSON Schema

**Files:**
- Create: `prompt_library/README.md`
- Create: `prompt_library/global_rules/剧情边界.md`
- Create: `prompt_library/global_rules/ID与原文引用规则.md`
- Create: `prompt_library/global_rules/情绪过渡规则.md`
- Create: `prompt_library/global_rules/JSON输出总则.md`
- Create: `prompt_library/schemas/StoryBible.schema.json`
- Create: `prompt_library/schemas/ElaborationPlan.schema.json`
- Create: `prompt_library/schemas/ScenePlan.schema.json`
- Create: `prompt_library/schemas/StoryboardReview.schema.json`
- Create: `prompt_library/schemas/ShotSpec.schema.json`
- Create: `prompt_library/schemas/AssetPlan.schema.json`
- Modify: `prompt_library/manifest.json`
- Test: `test_prompt_library.py`

**Interfaces:**
- Produces: 后续阶段提示词引用的稳定规则和字段定义。

- [ ] **Step 1: 写规则与 Schema 测试**

```python
def test_global_rules_state_the_story_boundary():
    text = (LIBRARY_ROOT / "global_rules/剧情边界.md").read_text(encoding="utf-8")
    for phrase in ("不得新增剧情事实", "不得新增对白", "允许延长过渡段", "原文依据"):
        assert phrase in text

def test_every_schema_is_valid_json_and_requires_source_links():
    for path in (LIBRARY_ROOT / "schemas").glob("*.schema.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["type"] == "object"
    elaboration = json.loads((LIBRARY_ROOT / "schemas/ElaborationPlan.schema.json").read_text(encoding="utf-8"))
    required = elaboration["$defs"]["item"]["required"]
    assert "source_node_ids" in required and "source_basis" in required
```

- [ ] **Step 2: 运行测试确认资料缺失**

Run: `python -m pytest -q test_prompt_library.py -k "global_rules or schema"`

Expected: FAIL with missing file assertions。

- [ ] **Step 3: 编写四份全局规则**

每份规则必须依次包含：`适用阶段`、`允许`、`禁止`、`必须保留`、`失败判定`、`自检清单`。情绪过渡规则明确允许微动作、视线、呼吸、停顿、环境反馈、反应镜头和有依据的回忆画面，并明确不能借过渡创造新事件。

- [ ] **Step 4: 编写六份 JSON Schema**

所有对象设置 `"additionalProperties": false`。实体引用使用字符串 ID 数组；镜头和扩展必须要求 `source_node_ids`。`ShotSpec` 必须要求以下对象：

```json
{
  "required": [
    "id", "scene_id", "source_node_ids", "narrative_purpose",
    "subjects", "composition", "camera", "lighting", "background",
    "performance", "duration", "timeline", "start_state", "end_state",
    "continuity", "negative_constraints"
  ]
}
```

- [ ] **Step 5: 更新清单并运行测试**

Run: `python -m pytest -q test_prompt_library.py`

Expected: 全局规则、Schema 与清单测试通过。

---

### Task 4: 编写十三个阶段提示词

**Files:**
- Create: `prompt_library/stages/01_剧本理解.md`
- Create: `prompt_library/stages/02_受控扩展.md`
- Create: `prompt_library/stages/03_粗分镜.md`
- Create: `prompt_library/stages/04_分镜审查.md`
- Create: `prompt_library/stages/05_定向修订.md`
- Create: `prompt_library/stages/06_详细镜头.md`
- Create: `prompt_library/stages/07_AI单镜修改.md`
- Create: `prompt_library/stages/08_素材需求规划.md`
- Create: `prompt_library/stages/09_人物参考图生图.md`
- Create: `prompt_library/stages/10_场景参考图生图.md`
- Create: `prompt_library/stages/11_道具参考图生图.md`
- Create: `prompt_library/stages/12_镜头首尾帧生图.md`
- Create: `prompt_library/stages/13_视频平台Prompt编译说明.md`
- Modify: `prompt_library/manifest.json`
- Test: `test_prompt_library.py`

**Interfaces:**
- Consumes: 全局规则、对应 Schema、使用者替换的 `{{变量名}}`。
- Produces: 可直接复制到 DeepSeek 的 System Prompt、User Prompt 模板和 JSON 输出约束。

- [ ] **Step 1: 写阶段文档契约测试**

```python
REQUIRED_HEADINGS = (
    "## 用途", "## System Prompt", "## User Prompt 模板",
    "## 输出结构", "## 自检", "## 错误示例"
)

def test_stage_prompts_are_complete_and_have_no_unlisted_variables():
    allowed = {
        "剧本文本", "原文节点", "StoryBible", "场次", "受控扩展",
        "粗分镜", "审查报告", "详细镜头", "相邻镜头", "用户修改要求",
        "素材库", "美术方向", "平台约束"
    }
    for path in sorted((LIBRARY_ROOT / "stages").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert all(heading in text for heading in REQUIRED_HEADINGS)
        assert set(re.findall(r"\{\{([^{}]+)\}\}", text)) <= allowed
```

- [ ] **Step 2: 运行测试确认阶段文档缺失**

Run: `python -m pytest -q test_prompt_library.py -k stage_prompts`

Expected: FAIL，因为十三个文件尚未全部创建。

- [ ] **Step 3: 使用统一模板编写每个阶段**

每个文件按以下固定结构完成，正文不得使用“自行补充”“酌情发挥”等无边界措辞：

```markdown
# 阶段名称
## 用途
## 输入
## System Prompt
## User Prompt 模板
## 输出结构
## 自检
## 正确示例
## 错误示例
```

System Prompt 均要求只输出合法 JSON；第 09–12 阶段是生图 Prompt 编译说明，输出正向 Prompt、负向 Prompt、参考图槽位、比例和分辨率，不假装图片已经生成。第 13 阶段明确平台 Prompt 是确定性编译目标，不让 DeepSeek改变已锁定剧情和镜头事实。

- [ ] **Step 4: 增加单镜修改保护测试**

```python
def test_single_shot_prompt_protects_identity_and_neighbors():
    text = (LIBRARY_ROOT / "stages/07_AI单镜修改.md").read_text(encoding="utf-8")
    for phrase in ("只修改目标镜头", "保留镜头 ID", "保留 source_node_ids", "相邻镜头"):
        assert phrase in text
```

- [ ] **Step 5: 更新清单并运行测试**

Run: `python -m pytest -q test_prompt_library.py`

Expected: 阶段文档契约全部通过。

---

### Task 5: 编写专业词库、少样本与平台适配

**Files:**
- Create: `prompt_library/vocabulary/景别与机位.md`
- Create: `prompt_library/vocabulary/角度与构图.md`
- Create: `prompt_library/vocabulary/运镜词库.md`
- Create: `prompt_library/vocabulary/动作与微表情.md`
- Create: `prompt_library/vocabulary/灯光色彩与背景.md`
- Create: `prompt_library/vocabulary/连续性规则.md`
- Create: `prompt_library/vocabulary/视频模型负面词.md`
- Create: `prompt_library/examples/情绪反转.md`
- Create: `prompt_library/examples/对话倾听与反应.md`
- Create: `prompt_library/examples/多人物调度.md`
- Create: `prompt_library/examples/道具与轴线连续.md`
- Create: `prompt_library/examples/竖屏漫剧.md`
- Create: `prompt_library/examples/审查与修订完整示例.md`
- Create: `prompt_library/platforms/即梦.md`
- Create: `prompt_library/platforms/可灵.md`
- Create: `prompt_library/platforms/通用视频模型.md`
- Modify: `prompt_library/manifest.json`
- Test: `test_prompt_library.py`

**Interfaces:**
- Produces: 阶段 Prompt 可引用的受控词表、正反例和平台字段映射。

- [ ] **Step 1: 写内容覆盖测试**

```python
def test_vocabulary_covers_required_directing_dimensions():
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (LIBRARY_ROOT / "vocabulary").glob("*.md")
    )
    for term in ("特写", "过肩", "低机位", "三分构图", "推镜", "横移", "微表情", "背景色", "轴线", "道具持手"):
        assert term in combined

def test_examples_contain_input_good_bad_and_review():
    for path in (LIBRARY_ROOT / "examples").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert all(section in text for section in ("## 输入", "## 正确示例", "## 错误示例", "## 审查要点"))
```

- [ ] **Step 2: 运行测试确认缺失**

Run: `python -m pytest -q test_prompt_library.py -k "vocabulary or examples"`

Expected: FAIL with missing required terms or files。

- [ ] **Step 3: 编写七份词库**

每个词条至少包含：名称、适用叙事目的、视觉效果、适用限制、推荐组合、常见错误。背景色词库使用“色相 + 明度 + 饱和度 + 情绪目的 + 环境来源”，不使用“高级感”“氛围感”等空泛词。

- [ ] **Step 4: 编写六份完整少样本**

每份示例使用虚构且彼此一致的 ID，正确示例逐镜保留 `source_node_ids`；错误示例必须展示一种明确错误，审查部分给出可执行修订指令。竖屏漫剧示例使用 `9:16`，强调主体可读性、近景比例和字幕安全区。

- [ ] **Step 5: 编写三份平台适配说明**

每份文档包含：输入字段映射、参考图顺序、首尾帧策略、时长与比例、Prompt 顺序、负面词、人工导入检查表。对可能变化的平台限制标记为“导入时以平台界面为准”，不写未经验证的固定上限。

- [ ] **Step 6: 更新清单并运行测试**

Run: `python -m pytest -q test_prompt_library.py`

Expected: 词库、示例、平台和清单测试全部通过。

---

### Task 6: 建立完整离线示例项目

**Files:**
- Create: `prompt_library/complete_example/输入剧本.md`
- Create: `prompt_library/complete_example/01_story_bible.json`
- Create: `prompt_library/complete_example/02_elaboration.json`
- Create: `prompt_library/complete_example/03_scene_plan.json`
- Create: `prompt_library/complete_example/04_review.json`
- Create: `prompt_library/complete_example/05_shot_specs.json`
- Create: `prompt_library/complete_example/06_asset_plan.json`
- Create: `prompt_library/complete_example/07_compiled_prompts.json`
- Create: `prompt_library/complete_example/08_任务包说明.md`
- Modify: `prompt_library/manifest.json`
- Create: `test_agent_end_to_end.py`

**Interfaces:**
- Consumes: 六份 Schema 与十三个阶段的字段约定。
- Produces: 可人工检查且无需模型 API 的完整示例数据链。

- [ ] **Step 1: 写端到端一致性测试**

```python
def test_complete_example_preserves_source_and_entity_references():
    bible = load_json("01_story_bible.json")
    elaboration = load_json("02_elaboration.json")
    plan = load_json("03_scene_plan.json")
    specs = load_json("05_shot_specs.json")
    known_characters = {row["id"] for row in bible["characters"]}
    source_ids = {"node-001", "node-002", "node-003", "node-004"}
    assert all(set(row["source_node_ids"]) <= source_ids for row in elaboration["items"])
    assert all(set(row["source_node_ids"]) <= source_ids for row in plan["shots"])
    assert all(set(row["visible_character_ids"]) <= known_characters for row in plan["shots"])
    assert {row["id"] for row in specs["shots"]} == {row["id"] for row in plan["shots"]}
```

- [ ] **Step 2: 运行测试确认示例缺失**

Run: `python -m pytest -q test_agent_end_to_end.py`

Expected: FAIL with missing example files。

- [ ] **Step 3: 编写单场 8–12 镜示例**

使用现有《温室来电》演示故事，但重新建立明确的四个原文节点。示例必须展示一次情绪过渡扩展、一次关键信息插入镜、一次审查修订、一个人物参考图需求、一个场景参考图需求、一个道具参考图需求和每镜首尾帧需求。

- [ ] **Step 4: 验证全部引用与时长**

测试同时断言：原文节点覆盖率 100%；镜头顺序连续；每镜总时长大于 0；时间轴从 0 开始并在总时长结束；素材计划引用的镜头和实体全部存在。

- [ ] **Step 5: 运行端到端测试**

Run: `python -m pytest -q test_agent_end_to_end.py test_prompt_library.py`

Expected: 全部 PASS。

---

### Task 7: 同步产品文档并导出桌面资料库

**Files:**
- Modify: `README.md`
- Modify: `演示脚本.md`
- Modify: `../首次使用必读.txt`
- Execute: `prompt_library_export.py`
- Test: `test_prompt_library.py`

**Interfaces:**
- Consumes: 已通过校验的 `prompt_library/manifest.json`。
- Produces: `C:\Users\34748\Desktop\提示词\` 完整资料库。

- [ ] **Step 1: 写文档一致性测试**

```python
def test_readme_matches_existing_asset_and_package_features():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "素材库" in text
    assert "首尾帧" in text
    assert "即梦任务包" in text
    assert "没有人物/道具参考图资产层" not in text
```

- [ ] **Step 2: 更新三份用户文档**

README 写明系统边界：能够生成分镜、Prompt、参考素材计划和人工导入任务包；当前不直接生成视频。演示脚本增加“受控扩展 → 锁定分镜 → 检查素材 → 生成任务包”。首次使用说明增加桌面 `提示词` 文件夹的用途和推荐阅读顺序。

- [ ] **Step 3: 运行全部零成本测试**

Run: `python -m pytest -q`

Expected: 排除真实 API 测试后全部 PASS；如果仓库现有测试配置未排除真实调用脚本，则显式运行全部 `test_*.py` 并排除 `*_live.py` 与 `test_api.py`。

- [ ] **Step 4: 校验并导出桌面资料库**

Run:

```powershell
python prompt_library_export.py --source prompt_library --destination "C:\Users\34748\Desktop\提示词"
```

Expected: 输出文件数量、资料库版本和目标目录；错误列表为空。

- [ ] **Step 5: 对比源与导出内容**

逐项读取 `manifest.json`，断言每个源文件与导出文件的 SHA-256 相同，并确认目标目录中的额外用户文件未被删除。

- [ ] **Step 6: 最终检查点**

保存以下证据：完整测试摘要、桌面导出文件清单、清单校验结果、示例项目引用检查结果。

---

## 后续独立计划

本计划完成后，再分别制定并执行：

1. `image-generation-execution`：生图供应商适配、异步任务、重试、恢复和成本预览。
2. `asset-version-and-reference-graph`：素材版本、`@图N` 引用、采用状态和素材关系视图。
3. `storyboard-grid-generation`：宫格生成、元数据、自动切格和镜头回绑。
4. `video-task-package-v2`：即梦/可灵任务协议、就绪检查和版本化打包。
