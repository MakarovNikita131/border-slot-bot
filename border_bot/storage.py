import sqlite3
from contextlib import closing
from pathlib import Path


class Subscribers:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("CREATE TABLE IF NOT EXISTS users (chat_id TEXT PRIMARY KEY)")

    def add(self, chat_id):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("INSERT OR IGNORE INTO users (chat_id) VALUES (?)", (str(chat_id),))

    def remove(self, chat_id):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("DELETE FROM users WHERE chat_id = ?", (str(chat_id),))

    def all(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            return [row[0] for row in connection.execute("SELECT chat_id FROM users ORDER BY chat_id")]
