from web3 import Web3
from config import config
from utils.logger import log
from utils.helpers import to_wei

class HoneypotChecker:
    def check(self, token: str) -> dict:
        from core.dex import dex as dex_inst
        token = Web3.to_checksum_address(token)
        base = dex_inst.base_token_addr
        res = {"is_honeypot": False, "buy_tax": 0.0, "sell_tax": 0.0, "reason": "ok"}

        if token.lower() == base.lower():
            return {"is_honeypot": True, "buy_tax": 0, "sell_tax": 0, "reason": "token_is_base"}

        test_amount = to_wei(0.01, 18)
        try:
            amounts_out = dex_inst.get_amounts_out(test_amount, [base, token])
            if len(amounts_out) < 2 or amounts_out[1] == 0:
                return {"is_honeypot": True, "buy_tax": 0, "sell_tax": 0, "reason": "buy_returns_zero"}

            amounts_back = dex_inst.get_amounts_out(amounts_out[1], [token, base])
            if len(amounts_back) < 2 or amounts_back[1] == 0:
                return {"is_honeypot": True, "buy_tax": 0, "sell_tax": 0, "reason": "sell_returns_zero"}

            round_trip_loss = (test_amount - amounts_back[1]) / test_amount * 100
            if round_trip_loss >= 50:
                return {"is_honeypot": True, "buy_tax": 0, "sell_tax": 0, "reason": f"round_trip_loss_{round_trip_loss:.1f}%"}

            res["buy_tax"] = round_trip_loss / 2
            res["sell_tax"] = round_trip_loss / 2
            if res["buy_tax"] > config.max_buy_tax_pct or res["sell_tax"] > config.max_sell_tax_pct:
                return {"is_honeypot": True, "buy_tax": res["buy_tax"], "sell_tax": res["sell_tax"], "reason": "tax_too_high"}
        except Exception as e:
            return {"is_honeypot": True, "buy_tax": 0, "sell_tax": 0, "reason": f"sim_error: {e}"}
        return res

honeypot = HoneypotChecker()
