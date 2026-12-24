# -*- coding: utf-8 -*-
# 配置加载器：从项目根目录的 .env 文件读取 API Key（Key 不进代码、不被提交）
import os

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def _load_env():
    if os.path.exists(_ENV_PATH):
        with open(_ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_env()

# 对外暴露 API Key（优先读系统环境变量，其次读 .env）
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
