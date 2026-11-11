import time
import threading
import collections

class Metrics:
    def __init__(self):
        self.total = 0
        self.lock = threading.Lock()
        self.timestamps = collections.deque()

    def add(self):
        now = time.time()
        with self.lock:
            self.total += 1
            self.timestamps.append(now)
            while self.timestamps and now - self.timestamps[0] > 2:
                self.timestamps.popleft()

    def rate(self):
        with self.lock:
            return len(self.timestamps) / 2
