# -*- coding: utf-8 -*-
"""OpenAI 兼容模型档案与主备任务路由。"""
from dataclasses import asdict, dataclass
import json, os
from pathlib import Path

def profile_chat_json(profile, system, user, tag="", client_factory=None):
    from openai import OpenAI
    factory=client_factory or OpenAI
    key=os.getenv(profile.api_key_env,"")
    if not key: raise RuntimeError(f"API key environment variable is not configured: {profile.api_key_env}")
    client=factory(api_key=key,base_url=profile.base_url)
    response=client.chat.completions.create(model=profile.model,messages=[{"role":"system","content":system},{"role":"user","content":user}],timeout=profile.timeout_seconds,stream=False)
    raw=response.choices[0].message.content.strip()
    if raw.startswith("```"):
        lines=raw.splitlines()[1:]
        if lines and lines[-1].strip()=="```": lines=lines[:-1]
        raw="\n".join(lines)
    data=json.loads(raw)
    if not isinstance(data,dict): raise RuntimeError("model returned non-object JSON")
    return data

@dataclass
class ModelProfile:
    id: str; name: str; base_url: str; model: str; api_key_env: str
    timeout_seconds: int = 120; max_retries: int = 3; enabled: bool = True

@dataclass
class TaskRoute:
    stage: str; primary_profile_id: str; fallback_profile_id: str = ""

def resolve_project_route(project_meta, store, stage):
    override=(project_meta or {}).get("route_overrides",{}).get(stage)
    if override:
        return TaskRoute(stage,override.get("primary_profile_id",""),override.get("fallback_profile_id", ""))
    try: return store.get_route(stage)
    except ValueError: return None

class ModelConfigStore:
    def __init__(self, root="config"):
        self.root=Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.profiles_path=self.root/"model_profiles.json"; self.routes_path=self.root/"task_routes.json"
    def save_profiles(self, items): self.profiles_path.write_text(json.dumps([asdict(x) for x in items], ensure_ascii=False, indent=2), encoding="utf-8")
    def load_profiles(self):
        if not self.profiles_path.exists(): return []
        return [ModelProfile(**x) for x in json.loads(self.profiles_path.read_text(encoding="utf-8"))]
    def save_routes(self, items): self.routes_path.write_text(json.dumps([asdict(x) for x in items], ensure_ascii=False, indent=2), encoding="utf-8")
    def load_routes(self):
        if not self.routes_path.exists(): return []
        return [TaskRoute(**x) for x in json.loads(self.routes_path.read_text(encoding="utf-8"))]
    def get_profile(self, profile_id):
        item=next((x for x in self.load_profiles() if x.id==profile_id and x.enabled), None)
        if not item: raise ValueError(f"unknown model profile: {profile_id}")
        return item
    def get_route(self, stage):
        item=next((x for x in self.load_routes() if x.stage==stage), None)
        if not item: raise ValueError(f"unknown task route: {stage}")
        return item
    def profile_status(self, profile_id):
        p=self.get_profile(profile_id)
        return {"id":p.id,"name":p.name,"base_url":p.base_url,"model":p.model,"api_key_env":p.api_key_env,"key_configured":bool(os.getenv(p.api_key_env))}

class RoutedChatJSON:
    def __init__(self, store, caller): self.store=store; self.caller=caller
    def call(self, stage, system, user, route=None):
        route=route or self.store.get_route(stage); primary=self.store.get_profile(route.primary_profile_id)
        try: return self.caller(primary, system, user, stage)
        except json.JSONDecodeError:
            if not route.fallback_profile_id: raise
            return self.caller(self.store.get_profile(route.fallback_profile_id), system, user, stage)
        except ValueError: raise
        except (TimeoutError, ConnectionError, RuntimeError):
            if not route.fallback_profile_id: raise
            return self.caller(self.store.get_profile(route.fallback_profile_id), system, user, stage)
