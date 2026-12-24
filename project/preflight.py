"""Offline-safe delivery package checks and launcher preflight."""

from __future__ import annotations

import argparse
import importlib
import socket
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = PROJECT_ROOT.parent
REPORT_PATH = PACKAGE_ROOT / "环境检测报告.txt"
APP_MARKERS = ("STORY ATELIER", "剧本分析", "镜幕")


def inspect_env(env_path: Path) -> dict[str, object]:
    """Return configuration state only; credential values never leave this function."""
    if not env_path.exists():
        return {"exists": False, "configured": False}
    configured = False
    for raw_line in env_path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip().upper().endswith("API_KEY") and value.strip().strip('"\''):
            configured = True
            break
    return {"exists": True, "configured": configured}


def discover_zero_cost_tests(project_root: Path) -> list[Path]:
    """Local tests only; API tests must use test_api.py or the *_live.py suffix."""
    return sorted(
        path for path in project_root.glob("test_*.py")
        if path.name != "test_api.py" and not path.name.endswith("_live.py")
    )


def check_port() -> tuple[str, str]:
    sock = socket.socket()
    sock.settimeout(0.35)
    try:
        if sock.connect_ex(("127.0.0.1", 5000)) != 0:
            return "ready", "5000 端口可用"
    finally:
        sock.close()
    try:
        with urllib.request.urlopen("http://127.0.0.1:5000", timeout=1) as response:
            page = response.read(300_000).decode("utf-8", errors="ignore")
        if any(marker in page for marker in APP_MARKERS):
            return "running", "检测到本项目已经在 http://127.0.0.1:5000 运行"
    except Exception:
        pass
    return "blocked", "5000 端口已被其他程序占用"


def base_checks() -> tuple[list[str], list[str], list[str]]:
    passed, warnings, failures = [], [], []
    required = [
        PACKAGE_ROOT / "python" / "python.exe",
        PROJECT_ROOT / "app.py",
        PROJECT_ROOT / "templates" / "index.html",
        PROJECT_ROOT / "templates" / "workbench.html",
        PROJECT_ROOT / "static" / "theatre-ui.css",
        PROJECT_ROOT / "static" / "theatre-ui.js",
        PROJECT_ROOT / "config",
        PROJECT_ROOT / "戏剧知识库.md",
    ]
    missing = [str(path.relative_to(PACKAGE_ROOT)) for path in required if not path.exists()]
    if missing:
        failures.append("缺少核心文件：" + "、".join(missing))
    else:
        passed.append("核心程序、页面、视觉资源和默认知识库完整")

    missing_modules = []
    for module in ("flask", "openai", "pydantic"):
        try:
            importlib.import_module(module)
        except Exception:
            missing_modules.append(module)
    if missing_modules:
        failures.append("Python 依赖不可用：" + "、".join(missing_modules))
    else:
        passed.append("Python 运行依赖可用")

    env = inspect_env(PROJECT_ROOT / ".env")
    if env["configured"]:
        passed.append("检测到 API 密钥配置（内容已隐藏）")
    else:
        warnings.append("尚未检测到 API 密钥；仍可启动，并在网页的模型设置中配置")

    port_state, port_message = check_port()
    if port_state == "ready":
        passed.append(port_message)
    elif port_state == "running":
        warnings.append(port_message)
    else:
        failures.append(port_message)
    return passed, warnings, failures


def run_zero_cost_tests() -> tuple[list[str], list[str]]:
    passed, failures = [], []
    for test_path in discover_zero_cost_tests(PROJECT_ROOT):
        result = subprocess.run(
            [sys.executable, str(test_path)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if result.returncode == 0:
            passed.append(f"{test_path.name} 通过")
        else:
            tail = (result.stdout + result.stderr).strip()[-800:]
            failures.append(f"{test_path.name} 失败\n{tail}")
    return passed, failures


def write_report(passed: list[str], warnings: list[str], failures: list[str]) -> None:
    lines = [f"剧本分析 Agent 环境检测报告  {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    lines.extend(f"[通过] {item}" for item in passed)
    lines.extend(f"[提醒] {item}" for item in warnings)
    lines.extend(f"[失败] {item}" for item in failures)
    lines.extend(["", f"汇总：通过 {len(passed)}，提醒 {len(warnings)}，失败 {len(failures)}"])
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="只执行启动前检查")
    parser.add_argument("--full", action="store_true", help="执行全部零成本测试")
    args = parser.parse_args()
    passed, warnings, failures = base_checks()
    if args.full and not failures:
        test_passed, test_failures = run_zero_cost_tests()
        passed.extend(test_passed)
        failures.extend(test_failures)
    write_report(passed, warnings, failures)
    print("\n".join([*(f"[OK] {x}" for x in passed), *(f"[WARN] {x}" for x in warnings), *(f"[FAIL] {x}" for x in failures)]))
    print(f"\n检测报告：{REPORT_PATH}")
    if failures:
        return 1
    if any("已经在" in warning for warning in warnings):
        return 10
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
