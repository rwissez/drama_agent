# -*- coding: utf-8 -*-
"""本地项目仓库测试。"""
import json
import sys
import tempfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")

from project_store import ProjectRepository


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"[✓] {label}")


def main():
    with tempfile.TemporaryDirectory() as temp:
        repo = ProjectRepository(temp)
        first = repo.create("同一剧本", "film", {"title": "雨夜"})
        second = repo.create("同一剧本", "film", {"title": "雨夜"})
        check(first["project_id"] != second["project_id"], "相同剧本每次创建独立项目")
        loaded = repo.get(first["project_id"])
        check(loaded["title"] == "雨夜" and repo.read_script(first["project_id"]) == "同一剧本", "项目元数据与原文可恢复")
        check(len(repo.list_projects()) == 2, "项目列表返回全部项目")

        repo.write_artifact(first["project_id"], "scene_plans", "scene-1", {"revision": 1, "value": "a"})
        repo.write_artifact(first["project_id"], "scene_plans", "scene-1", {"revision": 2, "value": "b"}, snapshot=True)
        check(repo.read_artifact(first["project_id"], "scene_plans", "scene-1")["value"] == "b", "产物原子替换后可读取最新值")
        revisions = list((Path(temp) / first["project_id"] / "revisions").glob("*.json"))
        check(len(revisions) == 1 and json.loads(revisions[0].read_text(encoding="utf-8"))["value"] == "a", "覆盖前保存修订快照")

        review_bundle = {"selected_version": "revised", "final_review": {"total_score": 61}}
        repo.write_artifact(first["project_id"], "storyboard_reviews", "scene-1", review_bundle)
        check(repo.read_artifact(first["project_id"], "storyboard_reviews", "scene-1") == review_bundle, "专业审查产物可独立保存和恢复")

        for invalid in ("../escape", "a/b", "", "C:\\temp"):
            try:
                repo.get(invalid)
            except ValueError:
                pass
            else:
                raise AssertionError("危险项目 ID 应被拒绝")
        check(True, "项目 ID 防止路径越界")

        try:
            repo.write_artifact(first["project_id"], "unknown", "x", {})
        except ValueError:
            check(True, "产物目录使用白名单")
        else:
            raise AssertionError("未知产物类型应拒绝")

    print("\n结论：本地项目仓库测试全部通过 ✅")


if __name__ == "__main__":
    main()
