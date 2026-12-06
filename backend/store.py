"""Per-device booking interlock and explicitly taught YouTube preferences."""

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
