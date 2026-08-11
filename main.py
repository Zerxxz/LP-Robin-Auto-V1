import signal
import sys
import time
from core.agent import agent
from core.notifier import notifier
from utils.logger import log
from config import config
from core.chain import chain

def shutdown(signum, frame):
    log.info("Shutting down...")
    sys.exit(0)

def main():
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    log.info("="*60)
    log.info("  Robinhood Chain LP Agent v1.0 (AI-Powered)")
    log.info("="*60)

    bal = chain.get_balance() / 10**18
    log.info(f"Wallet balance: {bal:.4f} ETH")
    if bal < 0.05:
        notifier.send("⚠️ Wallet balance low!")

    if config.dry_run:
        log.warning("🟡 DRY-RUN MODE ACTIVE")

    while True:
        try:
            agent.start()
        except Exception as e:
            log.error(f"Agent crashed, restarting in 10s: {e}")
            time.sleep(10)

if __name__ == "__main__":
    main()
