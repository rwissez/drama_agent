# -*- coding: utf-8 -*-
# 封装"调用 DeepSeek 大模型"这个通用能力，所有插件共用这一份
import sys
import os
import json
import time
import datetime
sys.stdout.reconfigure(encoding="utf-8")

from openai import (
    OpenAI,
    AuthenticationError,
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
)
import config

client = OpenAI(
    api_key=config.DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com",
)

TIMEOUT_SECONDS = 120   # 单次请求超时时间（秒）
MAX_RETRIES = 3         # 遇到网络错误/限流/空结果时的最大重试次数

# ---------------------------------------------------------------------------
# 运行日志（可观测性）：每次调用追加一行 JSON 到 logs/llm_calls.jsonl，
# 记录"哪个插件、输入输出多长、耗时多少、用了多少 token"，方便排查和估算成本。
# 日志写失败绝不影响主流程。
# ---------------------------------------------------------------------------
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")

# 内存里的"最近调用"窗口：网页版用它展示本次运行的调用统计（哪几步、耗时、token）
_RECENT_CALLS = []


def recent_calls():
    """返回本进程内所有调用记录的副本（按时间顺序）。"""
    return list(_RECENT_CALLS)


def call_count():
    return len(_RECENT_CALLS)


def _log_call(tag, input_chars, output_chars, seconds, usage):
    record = {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tag": tag or "-",
        "input_chars": input_chars,
        "output_chars": output_chars,
        "seconds": round(seconds, 1),
        "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
        "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
    }
    _RECENT_CALLS.append(record)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        path = os.path.join(LOG_DIR, "llm_calls.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _clean_output(text):
    """去掉模型偶尔会加的 markdown 代码块包裹（``` 前后），返回干净正文。"""
    if not text:
        return ""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def chat(system_prompt, user_content, tag=""):
    """把系统提示 + 用户内容发给 DeepSeek，返回模型回答（带错误处理与重试）。

    tag：调用方插件名，仅用于运行日志。
    """
    if not config.DEEPSEEK_API_KEY:
        raise RuntimeError("未找到 API Key：请在项目根目录的 .env 文件里填写 DEEPSEEK_API_KEY=你的key")

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            started = time.time()
            resp = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                stream=False,
                timeout=TIMEOUT_SECONDS,
            )
            content = _clean_output(resp.choices[0].message.content)
            if not content:
                # 模型返回了空内容，值得重试
                if attempt < MAX_RETRIES:
                    time.sleep(2 * attempt)
                    continue
                raise RuntimeError("模型返回了空内容，请重试。")
            _log_call(tag, len(user_content), len(content), time.time() - started,
                      getattr(resp, "usage", None))
            return content
        except AuthenticationError as e:
            raise RuntimeError("API Key 无效（401）：请检查 .env 里的 Key 是否正确、是否还在有效期。") from e
        except RateLimitError as e:
            if attempt < MAX_RETRIES:
                time.sleep(3 * attempt)
                continue
            raise RuntimeError("请求太频繁或余额不足（429）：请稍后再试，或到 DeepSeek 后台检查余额。") from e
        except (APIConnectionError, APITimeoutError) as e:
            if attempt < MAX_RETRIES:
                time.sleep(2 * attempt)
                continue
            raise RuntimeError(f"网络连接或超时，已重试 {MAX_RETRIES} 次仍失败：{e}") from e
        except Exception as e:
            raise RuntimeError(f"调用 DeepSeek 出错：{e}") from e

    raise RuntimeError("调用失败（未知原因）。")


# ---------------------------------------------------------------------------
# 结构化输出：要求模型返回 JSON，自动解析；解析失败会带着提醒再试一次。
# 两次都失败返回 None —— 由上层决定如何"优雅降级"，绝不让主链路崩掉。
# ---------------------------------------------------------------------------
def _try_parse_json(text):
    """尽力把模型回答解析成 dict：先整体解析，失败则截取最外层 {...} 再试。"""
    if not text:
        return None
    t = text.strip()
    try:
        data = json.loads(t)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, ValueError):
        pass
    start, end = t.find("{"), t.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(t[start:end + 1])
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, ValueError):
            return None
    return None


def chat_json(system_prompt, user_content, tag=""):
    """调用模型并期望得到 JSON 对象。解析失败自动重试一次；仍失败返回 None。"""
    raw = chat(system_prompt, user_content, tag=tag)
    data = _try_parse_json(raw)
    if data is not None:
        return data
    retry_content = (
        user_content
        + "\n\n（注意：你上一次的回答不是合法 JSON。这次请只输出一个合法 JSON 对象，"
        "不要任何解释、前后缀或代码块包裹。）"
    )
    raw = chat(system_prompt, retry_content, tag=tag)
    return _try_parse_json(raw)
