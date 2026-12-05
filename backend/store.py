"""Persist only the booking interlock; no audio, addresses, or transcripts."""
import sqlite3
from contextlib import closing

class BookingStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS bookings (device TEXT PRIMARY KEY, operation TEXT NOT NULL)")

    def pending(self, device):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT operation FROM bookings WHERE device=?", (device,)).fetchone() is not None

    def reserve(self, device, operation):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("INSERT OR IGNORE INTO bookings VALUES (?,?)", (device, operation)).rowcount == 1

    def release(self, device, operation=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            if operation is None:
                db.execute("DELETE FROM bookings WHERE device=?", (device,))
            else:
                db.execute("DELETE FROM bookings WHERE device=? AND operation=?", (device, operation))
