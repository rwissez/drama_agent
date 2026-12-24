# -*- coding: utf-8 -*-
# 第一个测试脚本：验证你的 Key 能成功调用 DeepSeek

import sys
# 这一行让中文在 Windows 终端里正常显示，不用深究原理
sys.stdout.reconfigure(encoding="utf-8")

from openai import OpenAI
import config

client = OpenAI(
    api_key=config.DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com",   # DeepSeek 的接口地址
)

response = client.chat.completions.create(
    model="deepseek-chat",   # DeepSeek 的通用对话模型
    messages=[
        {"role": "system", "content": "你是一个友好的助手，回答要简洁。"},
        {"role": "user", "content": "请用一句话介绍你自己。"},
    ],
    stream=False,
)

# 把模型返回的内容打印出来
print(response.choices[0].message.content)
