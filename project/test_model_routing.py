# -*- coding: utf-8 -*-
import os, sys, tempfile, json
sys.stdout.reconfigure(encoding="utf-8")
from model_routing import ModelConfigStore, ModelProfile, RoutedChatJSON, TaskRoute, profile_chat_json

def check(x, label):
    if not x: raise AssertionError(label)
    print(f"[✓] {label}")

def main():
    with tempfile.TemporaryDirectory() as temp:
        store = ModelConfigStore(temp)
        store.save_profiles([ModelProfile("main", "主模型", "https://api.example/v1", "m1", "KEY_MAIN")])
        text = open(os.path.join(temp, "model_profiles.json"), encoding="utf-8").read()
        check("secret-value" not in text and "KEY_MAIN" in text, "配置只保存密钥环境变量名")
        check(store.profile_status("main")["key_configured"] is False, "报告缺失密钥但不返回密钥")
        os.environ["KEY_MAIN"] = "secret-value"
        store.save_profiles(store.load_profiles() + [ModelProfile("backup", "备用", "https://api.backup/v1", "m2", "KEY_BACKUP")])
        os.environ["KEY_BACKUP"] = "backup-secret"
        store.save_routes([TaskRoute("scene_beats", "main", "backup")])
        calls=[]
        def caller(profile, system, user, tag):
            calls.append(profile.id)
            if profile.id == "main": raise TimeoutError("timeout")
            return {"ok": True}
        result=RoutedChatJSON(store, caller).call("scene_beats", "s", "u")
        check(result == {"ok": True} and calls == ["main", "backup"], "主模型可重试失败后切换备用")
        calls.clear()
        def bad_input(profile, system, user, tag):
            calls.append(profile.id); raise ValueError("invalid input")
        try: RoutedChatJSON(store, bad_input).call("scene_beats", "s", "u")
        except ValueError: pass
        check(calls == ["main"], "明确输入错误不切换备用")
        calls.clear()
        def invalid_json(profile, system, user, tag):
            calls.append(profile.id)
            if profile.id=="main": raise json.JSONDecodeError("bad","x",0)
            return {"fallback":True}
        check(RoutedChatJSON(store,invalid_json).call("scene_beats","s","u")["fallback"] and calls==["main","backup"], "非法 JSON 自动切换备用模型")
        class Message: content='{"ok": true}'
        class Choice: message=Message()
        class Response: choices=[Choice()]
        class Completions:
            def create(self,**kwargs): return Response()
        class Chat: completions=Completions()
        class Client: chat=Chat()
        check(profile_chat_json(store.get_profile("main"),"s","u","tag",client_factory=lambda **kwargs:Client())=={"ok":True}, "模型档案可执行 OpenAI 兼容 JSON 调用")
    print("\n结论：模型路由测试全部通过 ✅")
if __name__ == "__main__": main()
