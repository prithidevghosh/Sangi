"""Per-device booking interlock and explicitly taught YouTube preferences."""

from datetime import datetime, timezone
import json
import sqlite3
from contextlib import closing


class BookingStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS bookings (device TEXT PRIMARY KEY, operation TEXT NOT NULL)"
            )

            db.execute(
                "CREATE TABLE IF NOT EXISTS youtube_routines (device TEXT, phrase TEXT, routine TEXT NOT NULL, "
                "PRIMARY KEY(device, phrase))"
            )

            db.execute("CREATE TABLE IF NOT EXISTS trusted_checks (id TEXT PRIMARY KEY, owner TEXT NOT NULL, "
                       "token_hash TEXT NOT NULL UNIQUE, topic TEXT NOT NULL, expires REAL NOT NULL, answer TEXT)")

    def create_check(self, ident, owner, token_hash, topic, expires):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO trusted_checks VALUES (?, ?, ?, ?, ?, NULL)",
                       (ident, owner, token_hash, topic, expires.timestamp()))

    def _check_row(self, query, args):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(query, args).fetchone()
        if row:
            return {"topic": row[0], "expires": datetime.fromtimestamp(row[1], timezone.utc), "answer": row[2]}

    def owned_check(self, ident, owner):
        return self._check_row("SELECT topic, expires, answer FROM trusted_checks WHERE id=? AND owner=?", (ident, owner))

    def linked_check(self, token_hash):
        return self._check_row("SELECT topic, expires, answer FROM trusted_checks WHERE token_hash=?", (token_hash,))

    def answer_check(self, token_hash, answer, now):
        with closing(sqlite3.connect(self.path)) as db, db:
            result = db.execute("UPDATE trusted_checks SET answer=? WHERE token_hash=? AND answer IS NULL AND expires>?",
                                (answer, token_hash, now.timestamp()))
            return result.rowcount == 1

    def youtube_routines(self, device):
        with closing(sqlite3.connect(self.path)) as db:
            return {key: json.loads(data) for key, data in db.execute(
                "SELECT phrase, routine FROM youtube_routines WHERE device=?", (device,))}

    def add_youtube_routine(self, device, key, routine):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("INSERT OR IGNORE INTO youtube_routines VALUES (?, ?, ?)",
                              (device, key, json.dumps(routine))).rowcount == 1

    def remove_youtube_routine(self, device, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM youtube_routines WHERE device=? AND phrase=?", (device, key))

    def operation(self, device):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT operation FROM bookings WHERE device=?", (device,)
            ).fetchone()
            return row[0] if row else None

    def pending(self, device):
        return self.operation(device) is not None

    def reserve(self, device, operation):
        with closing(sqlite3.connect(self.path)) as db, db:
            return (
                db.execute(
                    "INSERT OR IGNORE INTO bookings VALUES (?,?)", (device, operation)
                ).rowcount
                == 1
            )

    def release(self, device, operation=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            if operation is None:
                return db.execute("DELETE FROM bookings WHERE device=?", (device,)).rowcount == 1
            else:
                return db.execute(
                    "DELETE FROM bookings WHERE device=? AND operation=?",
                    (device, operation),
                ).rowcount == 1
