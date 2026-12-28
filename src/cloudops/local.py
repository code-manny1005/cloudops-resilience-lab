"""SQLite-backed OFFLINE lab; deliberately not a full AWS emulator."""
import json
import sqlite3
from .core import canonical, EventConflict

class Local:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'ready');
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY, service TEXT NOT NULL,
            service_time TEXT NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_service ON events(service, service_time DESC);
        """)
    def close(self):
        self.db.close()
    def enqueue(self, event):
        self.raw_enqueue(canonical(event))
    def raw_enqueue(self, body):
        with self.db:
            self.db.execute("INSERT INTO queue(body) VALUES(?)", (body,))
    def put(self, record):
        with self.db:
            cursor = self.db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?)",
                (record["event_id"], record["service"], record["service_time"],
                 record["fingerprint"], canonical(record)))
            if cursor.rowcount:
                return "inserted"
            existing = self.get(record["event_id"])
            if existing["fingerprint"] == record["fingerprint"]:
                return "duplicate"
            raise EventConflict("event_id already exists with different payload")
    def get(self, event_id):
        row = self.db.execute("SELECT body FROM events WHERE event_id=?", (event_id,)).fetchone()
        return json.loads(row["body"]) if row else None
    def recent(self, service, limit=20):
        rows = self.db.execute("SELECT body FROM events WHERE service=? ORDER BY service_time DESC LIMIT ?",
                               (service, limit))
        return [json.loads(row["body"]) for row in rows]
    def stats(self):
        states = {r[0]: r[1] for r in self.db.execute("SELECT state, COUNT(*) FROM queue GROUP BY state")}
        rows = [json.loads(row[0]) for row in self.db.execute("SELECT body FROM events")]
        counts = {}
        for row in rows:
            counts[row["severity"]] = counts.get(row["severity"], 0) + 1
        return {"stored_events": len(rows), "severities": counts,
                "ready": states.get("ready", 0), "done": states.get("done", 0),
                "dead_letter": states.get("dead", 0)}
    def drain(self, max_attempts=5):
        """One deterministic receive per message per round; retry only failures."""
        from .handlers import batch
        items = list(self.db.execute("SELECT * FROM queue WHERE state='ready' ORDER BY id"))
        # Match the AWS mapping's batch size, but no visibility timing or parallelism.
        for start in range(0, len(items), 10):
            group = items[start:start+10]
            result = batch({"Records": [{"messageId": str(r["id"]), "body": r["body"]}
                                        for r in group]}, self)
            failures = {x["itemIdentifier"] for x in result["batchItemFailures"]}
            with self.db:
                for row in group:
                    n = row["attempts"] + 1
                    failed = str(row["id"]) in failures
                    state = ("dead" if n >= max_attempts else "ready") if failed else "done"
                    self.db.execute("UPDATE queue SET attempts=?, state=? WHERE id=?",
                                    (n, state, row["id"]))
        return self.stats()
