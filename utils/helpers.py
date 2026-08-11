import time
import json
import re
from pathlib import Path
from web3 import Web3

# Constants for address checks
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
DEAD_ADDRESS  = "0x000000000000000000000000000000000000dead"

def load_abi(name: str) -> list:
    path = Path(f"abi/{name}.json")
    if not path.exists():
        raise FileNotFoundError(f"ABI file not found: {path}")
    with open(path) as f:
        return json.load(f)

def to_wei(amount: float, decimals: int = 18) -> int:
    return int(amount * (10 ** decimals))

def from_wei(amount: int, decimals: int = 18) -> float:
    return amount / (10 ** decimals)

def now_ts() -> int:
    return int(time.time())

def short_addr(addr: str) -> str:
    if not addr or len(addr) < 12: return addr or ""
    return f"{addr[:6]}...{addr[-4:]}"

def safe_div(a: float, b: float) -> float:
    return a / b if b != 0 else 0.0

def pct_change(old: float, new: float) -> float:
    return safe_div((new - old), old) * 100

def extract_json_from_text(text: str) -> dict:
    """Clean markdown code blocks from LLM response and parse JSON."""
    try:
        text = re.sub(r"```json\s*|\s*```", "", text).strip()
        return json.loads(text)
    except Exception:
        return {}
