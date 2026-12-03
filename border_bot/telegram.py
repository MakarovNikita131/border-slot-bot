import logging
import requests

logger = logging.getLogger(__name__)


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token, subscribers):
        self._base_url = f"https://api.telegram.org/bot{token}"
        self.subscribers = subscribers

    def _call(self, method, payload):
        try:
            response = requests.post(self._base_url + "/" + method, json=payload, timeout=(10, 40))
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError):
            raise TelegramError("Не удалось выполнить запрос Telegram") from None
        if not isinstance(data, dict) or not data.get("ok"):
            raise TelegramError("Telegram отклонил запрос")
        return data.get("result")

    def send(self, chat_id, message):
        self._call("sendMessage", {"chat_id": chat_id, "text": message})

    def broadcast(self, message):
        for chat_id in self.subscribers.all():
            try:
                self.send(chat_id, message)
            except TelegramError:
                logger.warning("Не удалось доставить уведомление одному из подписчиков")

    def handle_update(self, update):
        message = update.get("message", {})
        text = message.get("text", "")
        chat_id = message.get("chat", {}).get("id")
        if chat_id is None or not text.strip():
            return
        command = text.split()[0].split("@")[0]
        if command == "/start":
            self.subscribers.add(chat_id)
            self.send(chat_id, "Вы подписаны на уведомления о свободных датах. Отписаться: /stop")
        elif command == "/stop":
            self.subscribers.remove(chat_id)
            self.send(chat_id, "Подписка отключена.")
        elif command == "/help":
            self.send(chat_id, "/start — подписаться\n/stop — отписаться\n/help — помощь")

    def poll(self, stop):
        offset = 0
        while not stop.is_set():
            try:
                updates = self._call("getUpdates", {
                    "offset": offset, "timeout": 25, "allowed_updates": ["message"],
                })
                for update in updates:
                    try:
                        self.handle_update(update)
                    except TelegramError:
                        logger.warning("Не удалось отправить ответ на команду")
                    offset = update["update_id"] + 1
            except TelegramError:
                logger.warning("Ошибка получения команд Telegram; повтор через 5 секунд")
                stop.wait(5)
