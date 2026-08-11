"""
Regression tests for rh-lp-agent audit fixes.
Run from project root: PYTHONPATH=. python tests/test_audit_fixes.py
"""
import os
import sys
import time
from unittest.mock import MagicMock

# --- Stub env BEFORE any project imports ---
os.environ['PRIVATE_KEY']     = '0x' + '11'*32
os.environ['WALLET_ADDRESS']  = '0x' + '22'*20
os.environ['FACTORY_V2']      = '0x' + '33'*20
os.environ['ROUTER_V2']       = '0x' + '44'*20
os.environ['WETH']            = '0x' + '55'*20
os.environ['USDC']            = '0x' + '66'*20
os.environ['TELEGRAM_BOT_TOKEN'] = ''
os.environ['TG_ENABLED']      = 'false'
os.environ['DRY_RUN']         = 'true'
os.environ['RH_RPC_URL']      = 'http://127.0.0.1:1'
os.environ['RH_EXPLORER']     = 'https://explorer.robinhoodchain.com'

# Stub Web3 BEFORE any project module loads (core/chain auto-instantiates at import)
from web3 import Web3
fake_w3_instance = MagicMock()
fake_w3_instance.is_connected.return_value = True
fake_w3_instance.eth.chain_id = 2025
fake_w3_instance.eth.account.from_key.return_value = MagicMock(address='0x'+'aa'*20)
fake_w3_instance.eth.get_transaction_count.return_value = 0
fake_w3_instance.eth.gas_price = Web3.to_wei(3, 'gwei')
fake_w3_instance.to_wei = Web3.to_wei
fake_w3_instance.from_wei = Web3.from_wei
fake_w3_instance.middleware_onion.inject = MagicMock()

# Build a fake Web3 callable that returns our mock instance, with real to_wei/from_wei methods
class FakeWeb3:
    def __init__(self, *a, **kw):
        self._mock = fake_w3_instance
    def __getattr__(self, name):
        return getattr(self._mock, name)
    # class methods
    @staticmethod
    def to_wei(*a, **kw): return Web3.to_wei(*a, **kw)
    @staticmethod
    def from_wei(*a, **kw): return Web3.from_wei(*a, **kw)
    @staticmethod
    def to_checksum_address(addr): return Web3.to_checksum_address(addr)

# Pre-inject fake_web3 into web3 namespace so `from web3 import Web3` returns our fake
import web3 as _w3_module
_w3_module.Web3 = FakeWeb3
sys.modules['web3'].Web3 = FakeWeb3

# Also pre-stub HTTPProvider and geth_poa_middleware
fake_http = MagicMock()
sys.modules['web3'].HTTPProvider = fake_http
fake_poa = MagicMock()
_w3_module.middleware = MagicMock()
_w3_module.middleware.geth_poa_middleware = fake_poa
sys.modules['web3.middleware'] = _w3_module.middleware

# Now safe to import project modules

# Tests
passed, failed = 0, 0
def assert_eq(name, got, want):
    global passed, failed
    if got == want:
        print(f"  ✅ {name}")
        passed += 1
    else:
        print(f"  ❌ {name}: got={got!r} want={want!r}")
        failed += 1

def assert_true(name, cond):
    global passed, failed
    if cond:
        print(f"  ✅ {name}")
        passed += 1
    else:
        print(f"  ❌ {name}")
        failed += 1

# ========================
# Test 1: helpers constants
# ========================
print("\n[TEST] helpers constants")
from utils.helpers import ZERO_ADDRESS, DEAD_ADDRESS, to_wei, from_wei, short_addr, extract_json_from_text, pct_change
assert_eq("ZERO_ADDRESS", ZERO_ADDRESS, "0x0000000000000000000000000000000000000000")
assert_eq("DEAD_ADDRESS", DEAD_ADDRESS, "0x000000000000000000000000000000000000dead")
assert_eq("to_wei(1.5)", to_wei(1.5), 1500000000000000000)
assert_eq("from_wei roundtrip", from_wei(to_wei(2.5)), 2.5)
assert_eq("pct_change +50%", pct_change(100, 150), 50.0)
assert_eq("pct_change -25%", pct_change(100, 75), -25.0)
assert_eq("short_addr 0x", short_addr("0x1234567890abcdef1234567890abcdef12345678"), "0x1234...5678")
assert_eq("extract_json clean", extract_json_from_text('{"a":1}'), {"a":1})
assert_eq("extract_json md", extract_json_from_text('```json\n{"x":2}\n```'), {"x":2})
assert_eq("extract_json invalid", extract_json_from_text("not json"), {})

# ========================
# Test 2: config explorer trailing slash
# ========================
print("\n[TEST] config explorer strip slash")
os.environ['RH_EXPLORER'] = 'https://explorer.robinhoodchain.com/'
from config import Config
c = Config()
assert_eq("explorer stripped", c.explorer, "https://explorer.robinhoodchain.com")
os.environ['RH_EXPLORER'] = 'https://explorer.robinhoodchain.com'
c = Config()
assert_eq("explorer no slash kept", c.explorer, "https://explorer.robinhoodchain.com")

# ========================
# Test 3: agent recursive start removed
# ========================
print("\n[TEST] agent start() raises (no recursive call)")
import core.agent as ag
import inspect
src = inspect.getsource(ag.LPAgent.start)
# Exclude comment lines, look for actual `self.start()` call (with parens)
code_lines = [l for l in src.splitlines() if not l.strip().startswith('#') and not l.strip().startswith('"""')]
code_no_comments = '\n'.join(code_lines)
assert_true("no recursive self.start() call", "self.start()" not in code_no_comments)
assert_true("uses raise after crash", "raise" in src)
assert_true("uses raise", "raise" in src)

# ========================
# Test 4: risk pool_cache implemented
# ========================
print("\n[TEST] risk monitor() has pool cache")
from core.risk import RiskManager, Position
import core.risk as rm
src = inspect.getsource(RiskManager.monitor)
assert_true("pool_cache exists", "pool_cache" in src)

# ========================
# Test 5: Position.status supports "pending" via open_pos param
# ========================
print("\n[TEST] risk open_pos accepts status param")
import inspect
sig = inspect.signature(RiskManager.open_pos)
params = list(sig.parameters.keys())
assert_true("open_pos has status param", "status" in params)
# Default is "open"
assert_eq("default status", sig.parameters['status'].default, "open")

# ========================
# Test 6: asdict used (no pos.to_dict)
# ========================
print("\n[TEST] risk _save uses asdict not to_dict")
src = inspect.getsource(RiskManager._save)
assert_true("_save uses asdict", "asdict(pos)" in src)
# Should NOT have runtime hasattr check for to_dict
assert_true("_save no hasattr to_dict check", "hasattr(pos, 'to_dict')" not in src)

# ========================
# Test 7: filters H5 — owner() rejection logic present
# ========================
print("\n[TEST] filters owner renounce logic")
from core.filters import TokenFilters
src = inspect.getsource(TokenFilters.evaluate)
assert_true("owner ZERO_ADDRESS used", "ZERO_ADDRESS" in src)
assert_true("owner DEAD_ADDRESS used", "DEAD_ADDRESS" in src)
assert_true("owner_unverifiable rejection exists", "owner_unverifiable" in src)

# ========================
# Test 8: chain approve resets USDT-style (FIX M3)
# ========================
print("\n[TEST] chain.approve resets existing allowance")
from core.chain import ChainManager
src = inspect.getsource(ChainManager.approve)
assert_true("approve has reset path", "current > 0" in src)
assert_true("approve resets to 0", "approve(spender, 0)" in src)

# ========================
# Test 9: emergency_exit flags failed attempts (FIX C4)
# ========================
print("\n[TEST] risk _emergency_exit flags failure")
src = inspect.getsource(RiskManager._emergency_exit)
assert_true("emergency_failed status", "emergency_failed" in src)

# ========================
# Test 10: exit doesn't update pos when TX fails live (FIX H2)
# ========================
print("\n[TEST] risk _exit handles TX failure")
src = inspect.getsource(RiskManager._exit)
assert_true("exit returns on TX fail", "return" in src and "leave pos.status" in src)

# ========================
# Test 11: agent._execute has pending state + LP balance check (FIX C2)
# ========================
print("\n[TEST] agent._execute pending state + LP check")
from core.agent import LPAgent
src = inspect.getsource(LPAgent._execute)
assert_true("open as pending", 'status="pending"' in src)
assert_true("zero reserves check", "zero reserves" in src)
assert_true("LP=0 detection", "LP=0" in src or "lp_bal == 0" in src)

# ========================
# Test 12: dead imports removed
# ========================
print("\n[TEST] dead imports cleaned")
import core.llm_router as lr
src = inspect.getsource(lr)
assert_true("no json import in llm_router", "import json" not in src)
import core.chain as cm2
src2 = inspect.getsource(cm2)
assert_true("no time import in chain", "import time" not in src2)

# ========================
# Test 13: LLM provider parsing edge cases
# ========================
print("\n[TEST] llm_router provider parsing")
from core.llm_router import LLMRouter
# Invalid format (priority not int) — module-level config captured at import time,
# so test via direct _parse_providers override
class FakeConfig:
    llm_providers = 'groq|url|key|model|bad_int'
r = LLMRouter.__new__(LLMRouter)  # bypass __init__
r.providers = r._parse_providers() if hasattr(LLMRouter._parse_providers, '__wrapped__') else None
# easier: just call _parse_providers with overridden config
from core import llm_router as lr_mod
orig_providers = lr_mod.config.llm_providers
try:
    lr_mod.config.llm_providers = 'groq|url|key|model|bad_int'
    r2 = LLMRouter()
    assert_eq("invalid priority rejected", len(r2.providers), 0)

    lr_mod.config.llm_providers = 'a|h1|k1|m1|2,b|h2|k2|m2|1'
    r3 = LLMRouter()
    assert_eq("2 providers parsed", len(r3.providers), 2)
    assert_eq("sorted by priority (b first)", r3.providers[0]['name'], 'b')
finally:
    lr_mod.config.llm_providers = orig_providers

print(f"\n{'='*50}")
print(f"RESULTS: {passed} passed, {failed} failed")
print(f"{'='*50}")
sys.exit(0 if failed == 0 else 1)
