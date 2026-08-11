from web3 import Web3, HTTPProvider
from web3.middleware import geth_poa_middleware
from tenacity import retry, stop_after_attempt, wait_exponential
from config import config
from utils.logger import log
from utils.helpers import load_abi

class ChainManager:
    def __init__(self):
        self.w3 = Web3(HTTPProvider(config.rpc_url, request_kwargs={"timeout": 30}))
        self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)
        if not self.w3.is_connected():
            raise ConnectionError(f"Cannot connect to RPC: {config.rpc_url}")

        self.account = self.w3.eth.account.from_key(config.private_key)
        self.wallet = self.account.address
        log.info(f"✅ Connected | ChainID={self.w3.eth.chain_id} | Wallet={self.wallet}")

        self._last_nonce = self.w3.eth.get_transaction_count(self.wallet, "pending")
        self.abis = {
            "erc20": load_abi("erc20"), "pair": load_abi("pair"),
            "factory": load_abi("factory"), "router": load_abi("router"),
        }

    @retry(stop=stop_after_attempt(5), wait=wait_exponential(min=1, max=15))
    def get_gas_price(self, priority: bool = False) -> int:
        try:
            base = self.w3.eth.gas_price
            if priority:
                boost = self.w3.to_wei(config.priority_gas_gwei, "gwei")
                return min(base + boost, self.w3.to_wei(config.max_gas_price_gwei, "gwei"))
            return min(base, self.w3.to_wei(config.max_gas_price_gwei, "gwei"))
        except Exception:
            return self.w3.to_wei(config.default_gas_price_gwei, "gwei")

    def next_nonce(self) -> int:
        try:
            chain_nonce = self.w3.eth.get_transaction_count(self.wallet, "pending")
            self._last_nonce = max(self._last_nonce + 1, chain_nonce)
        except Exception:
            self._last_nonce += 1
        return self._last_nonce

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def send_tx(self, tx_dict: dict, wait_receipt: bool = True, timeout: int = 180) -> str | None:
        tx_dict["nonce"] = self.next_nonce()
        tx_dict["chainId"] = config.chain_id
        tx_dict.setdefault("gas", config.gas_limit)
        tx_dict.setdefault("gasPrice", self.get_gas_price(priority=True))
        if "from" not in tx_dict: tx_dict["from"] = self.wallet

        signed = self.account.sign_transaction(tx_dict)
        try:
            tx_hash = self.w3.eth.send_raw_transaction(signed.rawTransaction)
            log.info(f"📤 TX sent: {tx_hash.hex()}")
            if wait_receipt:
                receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
                if receipt.get("status", 0) != 1:
                    log.error(f"❌ TX reverted: {tx_hash.hex()}")
                    return None
                log.info(f"✅ TX confirmed block={receipt['blockNumber']}")
            return tx_hash.hex()
        except Exception as e:
            log.error(f"send_tx failed: {e}")
            return None

    def get_balance(self, token_addr: str | None = None) -> int:
        if token_addr is None: return self.w3.eth.get_balance(self.wallet)
        contract = self.w3.eth.contract(address=Web3.to_checksum_address(token_addr), abi=self.abis["erc20"])
        return contract.functions.balanceOf(self.wallet).call()

    def approve(self, token: str, spender: str, amount: int | None = None) -> bool:
        token = Web3.to_checksum_address(token)
        spender = Web3.to_checksum_address(spender)
        contract = self.w3.eth.contract(address=token, abi=self.abis["erc20"])
        if amount is None: amount = 2**256 - 1
        current = contract.functions.allowance(self.wallet, spender).call()
        if current >= amount: return True
        # FIX M3: USDT-style tokens reject approve(non-zero → non-zero).
        # Kalau current > 0, reset ke 0 dulu, baru approve target.
        if current > 0:
            log.info(f"🔐 Resetting allowance {token} (current={current}) → 0")
            tx0 = contract.functions.approve(spender, 0).build_transaction({"from": self.wallet})
            if not self.send_tx(tx0):
                log.error(f"❌ Failed to reset allowance for {token}")
                return False
        log.info(f"🔐 Approving {token} -> {spender} amount={amount}")
        tx = contract.functions.approve(spender, amount).build_transaction({"from": self.wallet})
        return self.send_tx(tx) is not None

    def contract(self, addr: str, abi_name: str):
        return self.w3.eth.contract(address=Web3.to_checksum_address(addr), abi=self.abis[abi_name])

chain = ChainManager()
