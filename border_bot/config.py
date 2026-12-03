import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    telegram_token: str
    booking_email: str
    booking_password: str
    database_path: Path
    chat_ids: tuple
    timezone: ZoneInfo
    check_interval: int = 60
    fast_interval: int = 10
    retry_interval: int = 30
    headless: bool = True
    chromedriver_path: Optional[str] = None

    @classmethod
    def from_env(cls):
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        required = ("TELEGRAM_TOKEN", "BOOKING_EMAIL", "BOOKING_PASSWORD")
        missing = [key for key in required if not os.getenv(key, "").strip()]
        if missing:
            raise ValueError("Заполните настройки: " + ", ".join(missing))
        intervals = {}
        for key, default in (("CHECK_INTERVAL", "60"), ("FAST_INTERVAL", "10"), ("RETRY_INTERVAL", "30")):
            value = int(os.getenv(key, default))
            if value <= 0:
                raise ValueError(f"{key} должен быть положительным числом")
            intervals[key.lower()] = value
        chat_ids = tuple(x.strip() for x in os.getenv("TELEGRAM_CHAT_IDS", "").split(",") if x.strip())
        if any(not x.lstrip("-").isdigit() for x in chat_ids):
            raise ValueError("TELEGRAM_CHAT_IDS должен содержать числовые ID через запятую")
        headless = os.getenv("HEADLESS", "true").lower()
        if headless not in {"true", "false"}:
            raise ValueError("HEADLESS должен быть true или false")
        return cls(
            telegram_token=os.environ["TELEGRAM_TOKEN"],
            booking_email=os.environ["BOOKING_EMAIL"],
            booking_password=os.environ["BOOKING_PASSWORD"],
            database_path=ROOT / os.getenv("DATABASE_PATH", "users.db"),
            chat_ids=chat_ids,
            timezone=ZoneInfo(os.getenv("TIMEZONE", "Europe/Moscow")),
            headless=headless == "true",
            chromedriver_path=os.getenv("CHROMEDRIVER_PATH") or None,
            **intervals,
        )

    def interval_at(self, now: datetime) -> int:
        local_time = now.astimezone(self.timezone).time()
        if time(11, 59, 45) <= local_time <= time(12, 0, 55):
            return self.fast_interval
        return self.check_interval
