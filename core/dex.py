import time
from web3 import Web3
from config import config
from core.chain import chain
from utils.logger import log
from utils.helpers import from_wei, to_wei

class DEXManager:
    def __init__(self):
        self.factory = chain.contract(config.factory_v2, "factory")
        self.router = chain.contract(config.router_v2, "router")
        self.base_token_addr = config.weth if config.base_token == "WETH" else config.usdc

    def get_pair_address(self, token_a: str, token_b: str) -> str | None:
        try:
            addr = self.factory.functions.getPair(Web3.to_checksum_address(token_a), Web3.to_checksum_address(token_b)).call()
            return addr if addr != "0x0000000000000000000000000000000000000000" else None
        except: return None

    def listen_new_pairs(self, callback):
        log.info("👂 Listening for new pairs...")
        event = self.factory.events.PairCreated
        last_block = chain.w3.eth.block_number
        while True:
            try:
                current = chain.w3.eth.block_number
                if current <= last_block:
                    time.sleep(2); continue
                logs = event.get_logs(fromBlock=last_block + 1, toBlock=current)
                for log_entry in logs:
                    callback(log_entry["args"]["token0"], log_entry["args"]["token1"], log_entry["args"]["pair"], log_entry["blockNumber"])
                last_block = current
            except Exception as e:
                log.error(f"listen_new_pairs err: {e}")
                time.sleep(5)

    def get_pool_reserves(self, pair_addr: str):
        pair = chain.contract(pair_addr, "pair")
        t0, t1 = pair.functions.token0().call(), pair.functions.token1().call()
        r0, r1 = pair.functions.getReserves().call()[0:2]
        return r0, r1, t0, t1

    def get_pool_info(self, pair_addr: str) -> dict:
        pair = chain.contract(pair_addr, "pair")
        r0, r1, t0, t1 = self.get_pool_reserves(pair_addr)
        d0 = chain.contract(t0, "erc20").functions.decimals().call()
        d1 = chain.contract(t1, "erc20").functions.decimals().call()
        return {"pair": pair_addr, "token0": t0, "token1": t1, "reserve0": r0, "reserve1": r1, "decimals0": d0, "decimals1": d1, "total_supply": pair.functions.totalSupply().call()}

    def get_amounts_out(self, amount_in: int, path: list[str]) -> list[int]:
        return self.router.functions.getAmountsOut(amount_in, [Web3.to_checksum_address(p) for p in path]).call()

    def _spot_price(self, info: dict, base: str) -> float:
        if info["token1"].lower() == base.lower():
            return from_wei(info["reserve1"], info["decimals1"]) / max(from_wei(info["reserve0"], info["decimals0"]), 1e-12)
        return from_wei(info["reserve0"], info["decimals0"]) / max(from_wei(info["reserve1"], info["decimals1"]), 1e-12)

    def get_price_impact(self, pair_addr: str, token_in: str) -> float:
        try:
            info = self.get_pool_info(pair_addr)
            base = self.base_token_addr
            other = info["token0"] if info["token1"].lower() == base.lower() else info["token1"]
            amount_in = to_wei(0.5, 18)
            amounts = self.get_amounts_out(amount_in, [token_in if token_in else other, base])
            if len(amounts) < 2 or amounts[1] == 0: return 100.0
            spot = self._spot_price(info, base)
            execution = amounts[1] / amounts[0] if amounts[0] > 0 else 0
            return abs((spot - execution) / spot) * 100 if spot else 100.0
        except: return 100.0

    def add_liquidity(self, token_a: str, token_b: str, amount_a: int, amount_b: int, slippage_pct: float = 5) -> str | None:
        if config.dry_run:
            log.info(f"[DRY-RUN] Add LP: {token_a}={amount_a}, {token_b}={amount_b}")
            return "0x_dry_run"
        if not chain.approve(token_a, config.router_v2): return None
        if not chain.approve(token_b, config.router_v2): return None

        deadline = chain.w3.eth.get_block("latest")["timestamp"] + 600
        tx = self.router.functions.addLiquidity(
            Web3.to_checksum_address(token_a), Web3.to_checksum_address(token_b),
            amount_a, amount_b,
            int(amount_a * (100 - slippage_pct) / 100), int(amount_b * (100 - slippage_pct) / 100),
            chain.wallet, deadline
        ).build_transaction({"from": chain.wallet, "gas": 600000})
        return chain.send_tx(tx)

    def remove_liquidity(self, pair_addr: str, lp_amount: int | None = None) -> str | None:
        pair = chain.contract(pair_addr, "pair")
        if lp_amount is None: lp_amount = pair.functions.balanceOf(chain.wallet).call()
        if lp_amount == 0: return None
        if config.dry_run: return "0x_dry_run"

        if not chain.approve(pair_addr, config.router_v2, lp_amount): return None
        token0, token1 = pair.functions.token0().call(), pair.functions.token1().call()
        deadline = chain.w3.eth.get_block("latest")["timestamp"] + 600

        tx = self.router.functions.removeLiquidity(
            Web3.to_checksum_address(token0), Web3.to_checksum_address(token1),
            lp_amount, 0, 0, chain.wallet, deadline
        ).build_transaction({"from": chain.wallet, "gas": 500000})
        return chain.send_tx(tx)

dex = DEXManager()
