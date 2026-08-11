import requests
from typing import List, Dict
from config import config
from utils.logger import log
from utils.helpers import extract_json_from_text

class LLMRouter:
    def __init__(self):
        self.providers = self._parse_providers()
        if not self.providers:
            log.warning("⚠️ No LLM providers configured.")

    def _parse_providers(self) -> List[Dict]:
        if not config.llm_providers: return []
        providers = []
        for p in config.llm_providers.split(","):
            try:
                name, base_url, api_key, model, priority = p.split("|")
                providers.append({"name": name, "base_url": base_url, "api_key": api_key, "model": model, "priority": int(priority)})
            except ValueError:
                log.error(f"❌ Invalid LLM provider format: {p}")
        return sorted(providers, key=lambda x: x["priority"])

    def query(self, system_prompt: str, user_prompt: str) -> dict | None:
        if not self.providers: return None
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": "",
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": config.llm_temperature,
            "max_tokens": config.llm_max_tokens,
            "response_format": {"type": "json_object"}
        }

        for p in self.providers:
            try:
                headers["Authorization"] = f"Bearer {p['api_key']}"
                payload["model"] = p["model"]
                log.debug(f"🧠 Querying LLM [{p['name']}] model={p['model']}...")
                r = requests.post(f"{p['base_url']}/chat/completions", headers=headers, json=payload, timeout=config.llm_timeout)

                if r.status_code == 200:
                    content = r.json()["choices"][0]["message"]["content"]
                    parsed = extract_json_from_text(content)
                    if parsed:
                        log.info(f"✅ LLM [{p['name']}] responded.")
                        return parsed
                    log.warning(f"⚠️ LLM [{p['name']}] returned invalid JSON. Trying fallback...")
                else:
                    log.warning(f"⚠️ LLM [{p['name']}] error {r.status_code}. Trying fallback...")
            except Exception as e:
                log.warning(f"❌ LLM [{p['name']}] failed: {e}. Trying fallback...")
        log.error("🚨 All LLM providers failed!")
        return None

llm_router = LLMRouter()
