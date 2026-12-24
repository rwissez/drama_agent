# 剧本分析 Agent · 早期交付版

此分支保存原始 v3 交付包，包括早期网页、命令行、离线样片和 5 份评测剧本。使用逐镜编辑、候选图管理与即梦任务包，请打开[主工作台](https://github.com/rwissez/drama_agent/tree/main)。

## Windows 快速开始

1. [下载早期版 ZIP](https://github.com/rwissez/drama_agent/archive/refs/heads/legacy-v3.zip)，将整个目录解压到独立文件夹。
2. 双击 `零成本自检(免安装).bat`，使用内置的测试数据检查页面和本地模块。可直接阅读[离线样片](project/demo/离线样片.md)。
3. 需要分析自己的剧本时，将 `project/.env.example` 复制为 `project/.env`，在本地填写 `DEEPSEEK_API_KEY`，或使用同名系统环境变量。
4. 双击 `启动网页版(免安装).bat`，浏览器将打开 http://127.0.0.1:5000。主工作台也使用该端口，切换版本前先关闭正在运行的服务窗口。

## 命令行与评测

双击 `命令行版(免安装).bat`，粘贴剧本后另起一行输入 `END`，也可以将剧本 TXT 拖到该启动文件上。

真实分析、重新生成样片、`project/test_api.py` 和 `project/run_eval.py` 会调用模型，可能产生费用。离线验证请使用上面的自检入口。

- [项目说明](项目说明.md)
- [原版使用文档](project/README.md)
- [评测规则](project/eval/README.md)和[五份剧本](project/eval/cases)
- [交接文档](project/项目交接文档.md)
