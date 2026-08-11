import requests
import threading
from queue import Queue
from config import config
from utils.logger import log

class TelegramNotifier:
    def __init__(self):
        self.queue = Queue()
        self.enabled = config.tg_enabled and config.tg_token and config.tg_chat_id
        if self.enabled:
            threading.Thread(target=self._worker, daemon=True).start()
            log.info("✅ Telegram notifier started")

    def _worker(self):
        while True:
            msg = self.queue.get()
            try:
                url = f"https://api.telegram.org/bot{config.tg_token}/sendMessage"
                r = requests.post(url, json={"chat_id": config.tg_chat_id, "text": msg, "parse_mode": "HTML"}, timeout=10)
                if r.status_code != 200: log.warning(f"TG err: {r.text}")
            except Exception as e:
                log.error(f"TG send err: {e}")
            self.queue.task_done()

    def send(self, text: str):
        log.info(f"📢 Alert: {text[:80]}")
        if self.enabled: self.queue.put(text)

notifier = TelegramNotifier()
