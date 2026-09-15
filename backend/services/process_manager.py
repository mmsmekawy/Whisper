import threading
import time
import uuid

from config import PROCESS_TIMEOUT


class ProcessManager:
    def __init__(self):
        self.active_processes = {}
        self.lock = threading.Lock()

    def generate_session_id(self):
        return str(uuid.uuid4())

    def register(self, session_id, process_type):
        with self.lock:
            self.active_processes[session_id] = {
                "type": process_type,
                "start_time": time.time(),
                "cancelled": False,
            }

    def remove(self, session_id):
        with self.lock:
            self.active_processes.pop(session_id, None)

    def cancel(self, session_id):
        with self.lock:
            if session_id not in self.active_processes:
                return False

            self.active_processes[session_id]["cancelled"] = True
            return True

    def is_cancelled(self, session_id):
        with self.lock:
            if session_id not in self.active_processes:
                return False

            return self.active_processes[session_id]["cancelled"]

    def cleanup_expired(self):
        current = time.time()

        with self.lock:
            expired = [
                sid
                for sid, info in self.active_processes.items()
                if current - info["start_time"] > PROCESS_TIMEOUT
            ]

            for sid in expired:
                del self.active_processes[sid]
                print(f"Cleaned expired process: {sid}")

    def get_active_processes(self):
        with self.lock:
            return dict(self.active_processes)

    def count(self):
        with self.lock:
            return len(self.active_processes)


process_manager = ProcessManager()