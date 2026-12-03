import logging
from datetime import datetime
from threading import Event, Thread

from .booking import BookingClient
from .config import Config
from .storage import Subscribers
from .telegram import Telegram

logger = logging.getLogger(__name__)


class SlotChanges:
    def __init__(self):
        self.previous = ()

    def message(self, dates):
        changed = dates != self.previous
        self.previous = dates
        if dates and changed:
            return "Появились свободные даты для бронирования: " + ", ".join(
                value.strftime("%d.%m.%Y") for value in dates
            )
        return None


def monitor(config, telegram, stop):
    booking = BookingClient(config)
    changes = SlotChanges()
    try:
        while not stop.is_set():
            delay = config.retry_interval
            try:
                if booking.driver is None:
                    booking.open()
                dates = booking.available_dates()
                logger.info("Проверка завершена. Доступных дат: %s", len(dates))
                message = changes.message(dates)
                if message:
                    telegram.broadcast(message)
                delay = config.interval_at(datetime.now(config.timezone))
            except Exception as error:
                # Selenium/HTTP exception text can contain private page data or URLs.
                logger.error("Ошибка мониторинга (%s); повтор через %s с", type(error).__name__, delay)
                try:
                    booking.close()
                except Exception:
                    logger.warning("Не удалось корректно закрыть браузер")
            stop.wait(delay)
    finally:
        try:
            booking.close()
        except Exception:
            logger.warning("Не удалось корректно закрыть браузер")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        config = Config.from_env()
    except (ValueError, KeyError) as error:
        raise SystemExit(f"Ошибка конфигурации: {error}") from None
    subscribers = Subscribers(config.database_path)
    for chat_id in config.chat_ids:
        subscribers.add(chat_id)
    telegram = Telegram(config.telegram_token, subscribers)
    stop = Event()
    polling = Thread(target=telegram.poll, args=(stop,), name="telegram-polling", daemon=True)
    polling.start()
    try:
        monitor(config, telegram, stop)
    except KeyboardInterrupt:
        logger.info("Остановка бота")
    finally:
        stop.set()
        polling.join(timeout=45)
