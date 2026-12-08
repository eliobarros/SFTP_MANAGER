"""Fila persistente para downloads que podem sobreviver ao fechamento do app."""

import json
import os
import tempfile
import threading


class PersistentDownloadQueue:
    def __init__(self, path=None):
        base = os.path.dirname(os.path.abspath(__file__))
        self.path = path or os.path.join(base, "download_queue.json")
        self._lock = threading.RLock()

    def _read(self):
        try:
            with open(self.path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
            return data if isinstance(data, list) else []
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return []

    def _write(self, records):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="download_queue_", suffix=".tmp", dir=os.path.dirname(self.path) or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(records, stream, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)

    def enqueue(self, remote_paths, destination, max_connections, segments_per_file=4):
        with self._lock:
            records = self._read()
            existing = {(item.get("remote_path"), item.get("destination")) for item in records}
            for remote_path in remote_paths:
                key = (remote_path, destination)
                if key not in existing:
                    records.append({
                        "remote_path": remote_path,
                        "destination": destination,
                        "max_connections": int(max_connections),
                        "segments_per_file": int(segments_per_file),
                        "status": "pending",
                    })
                    existing.add(key)
            self._write(records)

    def pending(self):
        with self._lock:
            return [item for item in self._read() if item.get("status") != "completed"]

    def mark_completed(self, remote_paths, destination):
        completed = set(remote_paths)
        with self._lock:
            records = [
                item for item in self._read()
                if not (item.get("destination") == destination and item.get("remote_path") in completed)
            ]
            self._write(records)
