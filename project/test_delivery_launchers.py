import tempfile
import unittest
import subprocess
from pathlib import Path


class DeliveryLauncherTests(unittest.TestCase):
    def test_env_inspection_never_returns_secret(self):
        from preflight import inspect_env

        with tempfile.TemporaryDirectory() as folder:
            env_path = Path(folder) / ".env"
            secret = "sk-sensitive-value"
            env_path.write_text(f"DEEPSEEK_API_KEY={secret}\n", encoding="utf-8")
            result = inspect_env(env_path)

        self.assertTrue(result["configured"])
        self.assertNotIn(secret, str(result))

    def test_delivery_launchers_are_present_and_use_bundled_python(self):
        package_root = Path(__file__).resolve().parent.parent
        expected = [
            "安装与环境检测(免安装).bat",
            "一键快速使用(免安装).bat",
            "启动网页版(免安装).bat",
            "零成本自检(免安装).bat",
        ]
        for name in expected:
            path = package_root / name
            self.assertTrue(path.exists(), name)
            text = path.read_text(encoding="utf-8-sig")
            self.assertIn("python\\python.exe", text)

    def test_no_cost_check_explicitly_excludes_live_api_test(self):
        from preflight import discover_zero_cost_tests

        project_root = Path(__file__).resolve().parent
        names = {path.name for path in discover_zero_cost_tests(project_root)}
        self.assertIn("test_web_render.py", names)
        self.assertNotIn("test_api.py", names)
        self.assertNotIn("test_workbench_live.py", names)

    def test_project_directory_has_one_click_launcher(self):
        project_root = Path(__file__).resolve().parent
        launcher = project_root / "一键打开.bat"
        self.assertTrue(launcher.exists())
        text = launcher.read_text(encoding="utf-8-sig")
        self.assertIn("..\\python\\python.exe", text)
        self.assertIn("preflight.py --quick", text)
        self.assertIn("app.py", text)
        self.assertIn("http://127.0.0.1:5000", text)

    def test_app_parses_with_the_bundled_python_version(self):
        project_root = Path(__file__).resolve().parent
        bundled_python = project_root.parent / "python" / "python.exe"
        result = subprocess.run(
            [str(bundled_python), "-m", "py_compile", str(project_root / "app.py"), str(project_root / "elaboration.py")],
            cwd=project_root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_no_cost_discovery_excludes_future_live_tests(self):
        from preflight import discover_zero_cost_tests

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("test_local.py", "test_api.py", "test_workbench_live.py", "test_future_live.py"):
                (root / name).touch()
            self.assertEqual([p.name for p in discover_zero_cost_tests(root)], ["test_local.py"])


if __name__ == "__main__":
    unittest.main()
