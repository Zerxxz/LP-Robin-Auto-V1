from core.llm_router import llm_router
from config import config
from utils.logger import log
from utils.helpers import short_addr
import requests

class LLMAnalyzer:
    def __init__(self):
        self.system_prompt = """
        You are an elite Solidity Auditor and DeFi Alpha Analyst.
        Analyze token contracts to determine if it is SAFE for LP.
        STRICT RULES: Output STRICT JSON. Look for hidden rug-pulls (dynamic fees, hidden mint, pauses, blacklists).
        If any critical vulnerability is found, set "decision" to "REJECT".
        RESPONSE FORMAT: {"decision": "APPROVE" | "REJECT", "safety_score": <0-100>, "reasoning": "<brief explanation>", "red_flags": ["<flag1>"]}
        """

    def evaluate_token(self, token_addr: str, pair_addr: str, base_token: str) -> dict:
        report = {"llm_decision": "SKIP", "llm_score": 0, "llm_reason": "LLM skipped", "red_flags": []}
        source_code = self._fetch_source_code(token_addr)

        context = f"""
        Token Address: {token_addr}
        Paired With: {base_token}
        Smart Contract Source Code: {source_code if source_code else "UNVERIFIED CONTRACT"}
        """

        log.info(f"🤖 Sending {short_addr(token_addr)} to LLM...")
        response = llm_router.query(self.system_prompt, context)

        if response:
            report["llm_decision"] = response.get("decision", "REJECT").upper()
            report["llm_score"] = response.get("safety_score", 0)
            report["llm_reason"] = response.get("reasoning", "No reason")
            report["red_flags"] = response.get("red_flags", [])
        else:
            if config.llm_final_veto:
                report["llm_decision"] = "REJECT"
                report["llm_reason"] = "LLM unavailable, veto enabled"
        return report

    def _fetch_source_code(self, token: str) -> str:
        try:
            r = requests.get(f"{config.explorer}/api?module=contract&action=getsourcecode&address={token}", timeout=10)
            data = r.json()
            if data.get("status") == "1" and data.get("result"):
                return data["result"][0].get("SourceCode", "")
        except: pass
        return ""

llm_analyzer = LLMAnalyzer()
