import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import requests

from border_bot.app import SlotChanges, monitor
from border_bot.booking import BookingClient, calendar_date
from border_bot.config import Config
from border_bot.storage import Subscribers
from border_bot.telegram import Telegram, TelegramError


class BotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Subscribers(Path(self.temp.name) / "users.db")
        self.telegram = Telegram("fake-token", self.store)
        self.telegram.send = Mock()
        self.config = Config("fake", "email", "password", Path(self.temp.name) / "users.db",
                             (), ZoneInfo("Europe/Moscow"))

    def test_subscriptions_and_non_text_messages(self):
        self.store.add(2)
        for _ in range(2):
            self.telegram.handle_update({"message": {"chat": {"id": 1}, "text": "/start"}})
        self.assertEqual(self.store.all(), ["1", "2"])
        self.telegram.send.assert_called_with(1, unittest.mock.ANY)
        self.assertEqual(self.telegram.send.call_count, 2)
        self.telegram.handle_update({"message": {"chat": {"id": 1}, "photo": []}})
        self.telegram.handle_update({"message": {"chat": {"id": 1}, "text": "  "}})
        self.telegram.handle_update({"message": {"chat": {"id": 1}, "text": "/stop"}})
        self.assertEqual(self.store.all(), ["2"])
        self.assertEqual(Subscribers(self.store.path).all(), ["2"])

    def test_dates_follow_calendar_including_new_year(self):
        self.assertEqual(calendar_date("январь 2027", "2"), date(2027, 1, 2))
        self.assertEqual(calendar_date("December 2026", "31"), date(2026, 12, 31))
        with self.assertRaises(ValueError):
            calendar_date("unknown", "1")

    def test_notifications_only_when_available_dates_change(self):
        changes = SlotChanges()
        self.assertIsNone(changes.message(()))
        dates = (date(2027, 1, 2),)
        self.assertIn("02.01.2027", changes.message(dates))
        self.assertIsNone(changes.message(dates))
        self.assertIsNone(changes.message(()))
        self.assertIsNotNone(changes.message(dates))

    def test_interval_uses_configured_timezone(self):
        fast = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
        self.assertEqual(self.config.interval_at(fast), 10)
        self.assertEqual(self.config.interval_at(fast.replace(hour=10)), 60)

    @patch("border_bot.telegram.requests.post")
    def test_http_failure_does_not_expose_token(self, post):
        post.side_effect = requests.RequestException("https://api.telegram.org/botSECRET")
        with self.assertRaises(TelegramError) as caught:
            self.telegram._call("getUpdates", {})
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 40))

    def test_poll_processes_first_update_and_advances_offset(self):
        stop = Event()
        calls = []

        def call(method, payload):
            calls.append(payload["offset"])
            if len(calls) == 1:
                return [{"update_id": 7, "message": {"chat": {"id": 3}, "text": "/start"}}]
            stop.set()
            return []

        self.telegram._call = Mock(side_effect=call)
        self.telegram.poll(stop)
        self.assertEqual(calls, [0, 8])
        self.assertEqual(self.store.all(), ["3"])

    def test_calendar_skips_disabled_and_adjacent_month_days(self):
        client = BookingClient(self.config)
        client.navigate = Mock()
        client.driver = Mock()
        container = Mock()
        container.find_element.return_value.text = "декабрь 2026"

        def day(text, classes):
            element = Mock()
            element.text = text
            element.get_attribute.side_effect = lambda name: classes if name == "class" else None
            return element

        container.find_elements.return_value = [
            day("3", "react-datepicker__day"),
            day("4", "react-datepicker__day react-datepicker__day--disabled"),
            day("1", "react-datepicker__day react-datepicker__day--outside-month"),
        ]
        client.driver.find_elements.return_value = [container]
        with patch("border_bot.booking.WebDriverWait"):
            self.assertEqual(client.available_dates(), (date(2026, 12, 3),))
        client.navigate.assert_called_once()

    @patch("border_bot.app.BookingClient")
    def test_monitor_closes_browser_after_failure(self, factory):
        stop = Event()
        booking = factory.return_value
        booking.available_dates.side_effect = ValueError("bad calendar")
        booking.close.side_effect = stop.set
        monitor(self.config, self.telegram, stop)
        self.assertTrue(booking.close.called)
        self.telegram.send.assert_not_called()

    def test_browser_cleanup_after_quit_failure(self):
        client = BookingClient(self.config)
        client.driver = Mock()
        client.driver.quit.side_effect = RuntimeError("crashed")
        with self.assertRaises(RuntimeError):
            client.close()
        self.assertIsNone(client.driver)


if __name__ == "__main__":
    unittest.main()
