import time
import sqlite3
import math
import os
import threading
from dataclasses import dataclass, asdict
from typing import Optional
from config import config
from core.chain import chain
from core.dex import dex
from utils.logger import log
from utils.helpers import from_wei, pct_change, short_addr

@dataclass
class Position:
    pair: str; token: str; entry_lp: int; entry_reserve0: int; entry_reserve1: int
    entry_price: float; entry_time: int; size_eth: float; status: str = "open"
    exit_time: Optional[int] = None; exit_price: Optional[float] = None
    pnl_pct: float = 0.0; exit_reason: str = ""

class RiskManager:
    def __init__(self):
        self.positions: list[Position] = []
        self._lock = threading.RLock()  # FIX DEEP-1: RLock biar nested acquire aman (_save dipanggil dari dalam lock)
        os.makedirs(os.path.dirname(config.db_path), exist_ok=True)
        self.db = sqlite3.connect(config.db_path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS positions (
            pair TEXT, token TEXT, entry_lp INTEGER, entry_reserve0 INTEGER, entry_reserve1 INTEGER,
            entry_price REAL, entry_time INTEGER, size_eth REAL, status TEXT, exit_time INTEGER,
            exit_price REAL, pnl_pct REAL, exit_reason TEXT, PRIMARY KEY (pair, entry_time))""")
        self.db.execute("CREATE TABLE IF NOT EXISTS blacklist (token TEXT PRIMARY KEY, reason TEXT)")
        self.db.commit()
        self._load_open()

    def _load_open(self):
        with self._lock:
            cur = self.db.execute("SELECT pair, token, entry_lp, entry_reserve0, entry_reserve1, entry_price, entry_time, size_eth, status, exit_time, exit_price, pnl_pct, exit_reason FROM positions WHERE status='open'")
            for row in cur.fetchall():
                self.positions.append(Position(*row))
            log.info(f"📂 Loaded {len(self.positions)} open positions")

    def _snapshot_open(self) -> list[Position]:
        with self._lock:
            return [p for p in self.positions if p.status == "open"]

    def _save(self, pos: Position):
        with self._lock:
            d = asdict(pos)
            self.db.execute("INSERT OR REPLACE INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", tuple(d.values()))
            self.db.commit()

    def blacklist(self, token: str, reason: str):
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO blacklist VALUES (?,?)", (token, reason))
            self.db.commit()

    def is_blacklisted(self, token: str) -> bool:
        with self._lock:
            return self.db.execute("SELECT 1 FROM blacklist WHERE token=?", (token,)).fetchone() is not None

    def calculate_size(self, pair_addr: str) -> float:
        try:
            info = dex.get_pool_info(pair_addr)
            base = dex.base_token_addr
            base_reserve = info["reserve1"] if info["token1"].lower() == base.lower() else info["reserve0"]
            base_decimals = info["decimals1"] if info["token1"].lower() == base.lower() else info["decimals0"]
            pool_eth = from_wei(base_reserve, base_decimals)
            max_by_pool = pool_eth * 0.20
            with self._lock:
                current_exp = sum(p.size_eth for p in self.positions if p.status == "open")
            max_by_rem = max(0, config.max_total_exposure_eth - current_exp)
            size = min(max_by_pool, config.max_position_size_eth, max_by_rem)
            return round(max(size, 0.0), 4)
        except Exception:
            return 0.0

    def can_open(self) -> bool:
        with self._lock:
            open_count = sum(1 for p in self.positions if p.status == "open")
            total_exp = sum(p.size_eth for p in self.positions if p.status == "open")
        if open_count >= config.max_open_positions: return False
        if total_exp >= config.max_total_exposure_eth: return False
        return True

    def open_pos(self, pair: str, token: str, size: float, info: dict, status: str = "open") -> Position:
        base = dex.base_token_addr
        price = dex._spot_price(info, base)
        r0 = info["reserve0"] if info["token1"].lower() == base.lower() else info["reserve1"]
        r1 = info["reserve1"] if info["token1"].lower() == base.lower() else info["reserve0"]
        pos = Position(pair, token, 0, r0, r1, price, int(time.time()), size, status=status)
        with self._lock:
            self.positions.append(pos)
        self._save(pos)
        return pos

    def monitor(self, notifier):
        # DEEP-2: snapshot under lock — see consistent view, avoid mid-iteration mutation by evaluate()
        for pos in self._snapshot_open():
            if pos.status != "open": continue
            try:
                if pos.pair not in pool_cache:
                    pool_cache[pos.pair] = dex.get_pool_info(pos.pair)
                info = pool_cache[pos.pair]
                cur_price = dex._spot_price(info, dex.base_token_addr)

                age_h = (time.time() - pos.entry_time) / 3600
                if age_h >= config.max_position_time_hours:
                    self._exit(pos, cur_price, "max_time", notifier); continue

                chg = pct_change(pos.entry_price, cur_price)
                if chg <= -config.stop_loss_pct:
                    self._exit(pos, cur_price, f"stop_loss {chg:.1f}%", notifier); continue
                if chg >= config.take_profit_pct:
                    self._exit(pos, cur_price, f"take_profit {chg:.1f}%", notifier); continue

                # IL Calculation
                pr_now = info["reserve1"]/info["reserve0"] if info["reserve0"]>0 else 0
                pr_ent = pos.entry_reserve1/pos.entry_reserve0 if pos.entry_reserve0>0 else 0
                if pr_ent > 0:
                    il = abs((2 * math.sqrt(pr_now/pr_ent) / (1 + pr_now/pr_ent) - 1) * 100)
                    if il >= config.impermanent_loss_exit_pct:
                        self._exit(pos, cur_price, f"il_exit {il:.1f}%", notifier); continue

                # Rug check: Liquidity drain
                cur_base_res = info["reserve1"] if info["token1"].lower() == dex.base_token_addr.lower() else info["reserve0"]
                if pos.entry_reserve1 > 0 and (1 - cur_base_res / pos.entry_reserve1) * 100 >= 50:
                    self._emergency_exit(pos, cur_price, "liq_drain_rug", notifier)
            except Exception as e:
                log.error(f"monitor err {short_addr(pos.pair)}: {e}")

    def _exit(self, pos: Position, price: float, reason: str, notifier):
        log.warning(f"🚪 EXIT {short_addr(pos.pair)} reason={reason}")
        # FIX H2: kalau live mode dan TX gagal, jangan update pos (akan di-retry next tick,
        # monitor loop udah handle). Cegah notifikasi spam kalau remove_liquidity gagal terus.
        if not config.dry_run:
            tx = dex.remove_liquidity(pos.pair)
            if not tx:
                log.error(f"❌ remove_liquidity TX failed for {short_addr(pos.pair)} — will retry next tick")
                return  # leave pos.status="open", monitor will retry
            tx_hash = tx
        else:
            tx_hash = "0x_dry_run"
        pos.status = "closed"; pos.exit_time = int(time.time()); pos.exit_price = price
        pos.exit_reason = reason; pos.pnl_pct = pct_change(pos.entry_price, price)
        self._save(pos)
        notifier.send(f"🚪 CLOSED\nToken: {pos.token}\nReason: {reason}\nPnL: {pos.pnl_pct:+.2f}%\nTX: <code>{tx_hash}</code>")

    def _emergency_exit(self, pos: Position, price: float, reason: str, notifier):
        log.error(f"🚨 EMERGENCY {short_addr(pos.pair)} reason={reason}")
        notifier.send(f"🚨 EMERGENCY EXIT\nToken: {pos.token}\nReason: {reason}")
        success = False
        for attempt in range(3):
            if config.dry_run or dex.remove_liquidity(pos.pair):
                success = True
                break
            log.warning(f"emergency retry {attempt+1}/3 for {short_addr(pos.pair)}")
            time.sleep(2)
        if success:
            pos.status = "emergency"; pos.exit_time = int(time.time()); pos.exit_price = price
            pos.exit_reason = reason; pos.pnl_pct = pct_change(pos.entry_price, price)
            self._save(pos); self.blacklist(pos.token, reason)
        else:
            # FIX C4: kalau 3x gagal, flag position supaya gak di-monitor terus
            pos.status = "emergency_failed"
            pos.exit_reason = f"{reason}|all_attempts_failed"
            self._save(pos)
            self.blacklist(pos.token, reason)
            log.error(f"🚨 All emergency attempts failed for {short_addr(pos.pair)} — manually intervene")

risk = RiskManager()
