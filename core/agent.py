import time
import threading
from web3 import Web3
from config import config
from core.chain import chain
from core.dex import dex
from core.filters import filters
from core.risk import risk
from core.notifier import notifier
from utils.logger import log
from utils.helpers import from_wei, to_wei, short_addr

class LPAgent:
    def __init__(self):
        self.processing: set[str] = set()
        self._proc_lock = threading.Lock()
        self.stats = {"seen": 0, "passed": 0, "opened": 0}
        self._stop = False
        self._stats_lock = threading.Lock()
        self.start_time = time.time()

    def start(self):
        log.info("🚀 Starting Agent")
        notifier.send(f"🚀 <b>Agent Started</b>\nWallet: <code>{short_addr(chain.wallet)}</code>\nMode: {'DRY-RUN' if config.dry_run else 'LIVE'}")
        threading.Thread(target=self._monitor_loop, daemon=True).start()
        threading.Thread(target=self._health_server, daemon=True).start()
        # FIX H1: removed recursive self.start() — outer while in main.py handles restart,
        # raising here lets caller decide backoff policy. Catches its own errors.
        try:
            dex.listen_new_pairs(self._on_new_pair)
        except Exception as e:
            log.error(f"Agent crashed: {e}")
            notifier.send(f"💥 CRASHED: {e}")
            raise  # main.py loop will restart with backoff

    def _on_new_pair(self, t0, t1, pair, block):
        self.stats["seen"] += 1
        base = dex.base_token_addr.lower()
        if t0.lower() != base and t1.lower() != base: return
        alt = t1 if t0.lower() == base else t0
        if pair in self.processing or risk.is_blacklisted(alt): return

        self.processing.add(pair)
        threading.Thread(target=self._eval, args=(pair, alt), daemon=True).start()

    def _eval(self, pair, alt):
        try:
            time.sleep(5)
            log.info(f"🔍 Evaluating {short_addr(alt)}")
            rep = filters.evaluate(alt, pair)
            if not rep["passed"]:
                log.info(f"❌ Rejected {short_addr(alt)}: {', '.join(rep['rejection_reasons'])}")
                return
            self.stats["passed"] += 1
            if not risk.can_open(): return

            size = risk.calculate_size(pair)
            if size < config.min_position_size_eth: return

            self._execute(pair, alt, size, rep)
        except Exception as e:
            log.error(f"eval err: {e}")
        finally:
            self.processing.discard(pair)

    def _execute(self, pair, token, size, rep):
        log.info(f"💰 Adding LP: {short_addr(token)} size={size}")
        try:
            info = dex.get_pool_info(pair)
            base = dex.base_token_addr
            base_res = info["reserve1"] if info["token1"].lower() == base.lower() else info["reserve0"]
            alt_res = info["reserve0"] if info["token1"].lower() == base.lower() else info["reserve1"]
            base_dec = info["decimals1"] if info["token1"].lower() == base.lower() else info["decimals0"]

            # FIX C3 / C4: explicit zero checks sebelum math
            if base_res == 0 or alt_res == 0:
                log.warning(f"⚠️ Skip {short_addr(token)}: zero reserves")
                return
            base_human = from_wei(base_res, base_dec)
            if base_human == 0:
                log.warning(f"⚠️ Skip {short_addr(token)}: zero base liquidity")
                return

            amt_base = to_wei(size, base_dec)
            amt_token = int(alt_res * size / base_human)

            # FIX C2: open as PENDING first; only flip to OPEN after TX confirmed + LP received
            pos = risk.open_pos(pair, token, size, info, status="pending")
            tx = dex.add_liquidity(token, base, amt_token, amt_base, config.max_slippage_pct)

            if tx:
                if config.dry_run:
                    pos.status = "open"
                    pos.entry_lp = 0  # unknown in dry-run
                else:
                    lp_bal = chain.contract(pair, "pair").functions.balanceOf(chain.wallet).call()
                    if lp_bal == 0:
                        # TX reported success but no LP — likely reverted silently or approval trick
                        log.error(f"❌ TX ok but LP=0 for {short_addr(token)} — marking failed")
                        pos.status = "failed"
                        risk._save(pos)
                        risk.blacklist(token, "add_lp_returned_zero")
                        return
                    pos.entry_lp = lp_bal
                    pos.status = "open"
                self.stats["opened"] += 1
                risk._save(pos)
                notifier.send(f"✅ <b>NEW LP</b>\nToken: <code>{token}</code>\nSize: {size} ETH\nScore: {rep['score']}\nTX: <code>{tx}</code>")
            else:
                pos.status = "failed"; risk._save(pos)
                risk.blacklist(token, "add_liquidity_tx_failed")
        except Exception as e:
            log.error(f"exec err: {e}")

    def _monitor_loop(self):
        while not self._stop:
            try:
                if risk.positions: risk.monitor(notifier)
            except Exception as e:
                log.error(f"monitor loop err: {e}")
            time.sleep(30)

    def _health_server(self):
        from http.server import HTTPServer, BaseHTTPRequestHandler
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/health":
                    op = [p for p in risk.positions if p.status == "open"]
                    body = f'{{"status":"ok","uptime":{time.time()-agent.start_time},"open":{len(op)}}}'
                    self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                    self.wfile.write(body.encode())
                else:
                    self.send_response(404); self.end_headers()
            def log_message(self, *args): pass
        try:
            HTTPServer(("0.0.0.0", config.health_port), H).serve_forever()
        except Exception as e:
            log.error(f"health server err: {e}")

agent = LPAgent()
