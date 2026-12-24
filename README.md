# 剧本分析 Agent

将中文剧本整理成可修改、可追溯的分镜，再生成逐镜视频提示词和参考素材任务包。

## 选择版本

| 版本 | 适用场景 | 下载 |
| --- | --- | --- |
| [主工作台 · main](https://github.com/rwissez/drama_agent/tree/main) | 管理多场剧本、审查分镜、生成和绑定图片、导出即梦任务包 | [下载主工作台 ZIP](https://github.com/rwissez/drama_agent/archive/refs/heads/main.zip) |
| [早期交付版 · legacy-v3](https://github.com/rwissez/drama_agent/tree/legacy-v3) | 使用旧版网页和命令行，查看[离线样片](https://github.com/rwissez/drama_agent/blob/legacy-v3/project/demo/离线样片.md)与[五份评测剧本](https://github.com/rwissez/drama_agent/tree/legacy-v3/project/eval/cases) | [下载早期版 ZIP](https://github.com/rwissez/drama_agent/archive/refs/heads/legacy-v3.zip) |

下文适用于主工作台。两个版本各自包含完整的 Windows 运行环境，请分别解压到独立目录。早期版的启动方式见[该分支的使用说明](https://github.com/rwissez/drama_agent/blob/legacy-v3/README.md)。

## Windows 快速运行

克隆本仓库或下载完整 ZIP，解压后双击根目录的 `一键快速使用(免安装).bat`，也可双击 `project/一键打开.bat`。仓库保留 Windows 内置 Python。工作台地址为 http://127.0.0.1:5000。

本地密钥可通过环境变量或 `project/.env` 配置。可复制 `project/.env.example` 作为模板。文本模型可用 DeepSeek，图片模型在「模型设置 → 图片模型」中配置 Seedream 或兼容接口。生成候选图可能产生服务费用，由用户主动提交。

## 工作流程

1. 输入剧本，识别场次、对白和动作，保存原文引用。
2. 在保留剧情的前提下细化动作、表情与过渡，生成粗分镜并审查。
3. 人工修改并锁定，生成详细镜头和通用、即梦、可灵提示词。
4. 上传参考图或生成候选图，选定后绑定到对应镜头。
5. 导出即梦任务包，按镜号手动提交。可灵提示词可在工作台单独查看和复制。

复杂字幕稿、OCR 文本和小说式长段落的切分需要人工复核。当前视频生成在外部平台完成。

## 文档与验证

- [工作台说明](project/README.md)
- [DeepSeek 提示词资料库](project/prompt_library/README.md)
- [提示词与素材示例](project/prompt_library/complete_example/08_任务包说明.md)

在 Windows 上使用独立的 Python 开发环境，可在本仓库根目录执行以下命令。启动器测试会调用仓库随附的 `python/python.exe`。

```powershell
cd project
python -m pip install -r requirements.txt pytest
python -m pytest -q
```

项目数据保存在 `project/projects/`。请单独备份自己的剧本、图片和成品，分享仓库时请排除本地密钥和项目数据。
