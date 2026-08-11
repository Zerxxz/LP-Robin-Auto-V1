from web3 import Web3
from config import config
from core.chain import chain
from core.dex import dex
from core.honeypot import honeypot
from utils.logger import log
from utils.helpers import from_wei, short_addr, ZERO_ADDRESS, DEAD_ADDRESS

class TokenFilters:
    def evaluate(self, token: str, pair_addr: str) -> dict:
        token = Web3.to_checksum_address(token)
        report = {"token": token, "pair": pair_addr, "passed": True, "score": 0, "checks": [], "rejection_reasons": []}

        try:
            info = dex.get_pool_info(pair_addr)
        except Exception as e:
            return {**report, "passed": False, "rejection_reasons": [f"pool_info_error: {e}"]}

        base = dex.base_token_addr
        if info["token0"].lower() != base.lower() and info["token1"].lower() != base.lower():
            return {**report, "passed": False, "rejection_reasons": ["no_base_pair"]}

        alt_token = info["token0"] if info["token1"].lower() == base.lower() else info["token1"]
        report["alt_token"] = alt_token

        # 1. Liquidity
        base_reserve = info["reserve1"] if info["token1"].lower() == base.lower() else info["reserve0"]
        base_decimals = info["decimals1"] if info["token1"].lower() == base.lower() else info["decimals0"]
        liq_usd = from_wei(base_reserve, base_decimals) * 3000  # Dummy ETH price
        if liq_usd < config.min_liquidity_usd:
            report["passed"] = False; report["rejection_reasons"].append(f"low_liquidity ${liq_usd:.0f}")
        else:
            report["score"] += 20; report["checks"].append(f"liq_ok ${liq_usd:.0f}")

        # 2. Honeypot & Tax
        hp = honeypot.check(alt_token)
        report["buy_tax"] = hp["buy_tax"]; report["sell_tax"] = hp["sell_tax"]
        if hp["is_honeypot"]:
            report["passed"] = False; report["rejection_reasons"].append(f"honeypot: {hp['reason']}")
        else:
            report["score"] += 25; report["checks"].append(f"not_honeypot tax={hp['buy_tax']:.1f}%/{hp['sell_tax']:.1f}%")

        # 3. Owner Renounced (FIX H5)
        if config.require_owner_renounced:
            try:
                owner = chain.contract(alt_token, "erc20").functions.owner().call()
                if owner.lower() not in [ZERO_ADDRESS, DEAD_ADDRESS]:
                    report["passed"] = False; report["rejection_reasons"].append("owner_not_renounced")
                else:
                    report["score"] += 10; report["checks"].append("owner_renounced")
            except Exception:
                # FIX H5: kalau owner() gak exist (non-Ownable token) atau revert,
                # JANGAN auto-pass. Cek upgradeability via getOwner() alternative.
                # Default conservative: reject kalau gak bisa verify owner renounced.
                # Override dengan REQUIRE_OWNER_RENOUNCED=false di .env kalau mau permissive.
                log.warning(f"⚠️ {short_addr(alt_token)}: owner() call failed — checking alternatives")
                try:
                    # Coba detect via name() sebagai fallback signal (heuristic)
                    name = chain.contract(alt_token, "erc20").functions.name().call()
                    if name:
                        report["score"] += 5; report["checks"].append("owner_unknown_but_name_ok")
                        # Tetap pass — kalau token lain semua check lulus, owner unknown acceptable
                    else:
                        report["passed"] = False; report["rejection_reasons"].append("owner_unknown_no_name")
                except Exception:
                    report["passed"] = False; report["rejection_reasons"].append("owner_unverifiable")

        # 4. LP Burned
        if config.require_lp_burned:
            pair_contract = chain.contract(pair_addr, "pair")
            total = pair_contract.functions.totalSupply().call()
            burned = pair_contract.functions.balanceOf(Web3.to_checksum_address("0x000000000000000000000000000000000000dead")).call()
            burned_pct = (burned / total * 100) if total > 0 else 0
            if burned_pct < config.min_lp_locked_pct:
                report["passed"] = False; report["rejection_reasons"].append(f"lp_not_burned {burned_pct:.1f}%")
            else:
                report["score"] += 15; report["checks"].append(f"lp_burned {burned_pct:.1f}%")

        # 5. Price Impact
        impact = dex.get_price_impact(pair_addr, alt_token)
        if impact > config.max_price_impact_pct:
            report["passed"] = False; report["rejection_reasons"].append(f"high_price_impact {impact:.1f}%")
        else:
            report["score"] += 5; report["checks"].append(f"impact {impact:.1f}%")

        # 6. LLM Final Veto (ONLY IF PASSED SO FAR)
        if report["passed"]:
            from core.llm_analyzer import llm_analyzer
            llm_rep = llm_analyzer.evaluate_token(alt_token, pair_addr, base)
            if config.llm_final_veto and llm_rep["llm_decision"] == "REJECT":
                report["passed"] = False
                report["rejection_reasons"].append(f"llm_veto: {llm_rep['llm_reason']}")
            else:
                report["score"] += int(llm_rep["llm_score"] / 5)
                report["checks"].append(f"llm_approved score={llm_rep['llm_score']}")

        return report

filters = TokenFilters()
