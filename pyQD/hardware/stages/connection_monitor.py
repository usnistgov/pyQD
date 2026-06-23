import time
from threading import Thread, Event, current_thread

class ConnectionMonitor():
    def __init__(self, timeout, disconnect_callback, reconnect_callback):
        self.timeout = timeout
        self.disconnect_callback = disconnect_callback
        self.reconnect_callback = reconnect_callback
        self.last_activity = time.time()
        self.monitor_thread = None
        self.stop_monitor = Event()

    def update_activity(self):
        self.last_activity = time.time()
        self.reconnect_callback()


    def start(self):
        if self.monitor_thread is None or not self.monitor_thread.is_alive():
            self.stop_monitor.clear()
            self.monitor_thread = Thread(target=self._monitor_connection)
            self.monitor_thread.daemon = True
            self.monitor_thread.start()

    def stop(self):
        if self.monitor_thread is not None:
            self.stop_monitor.set()
            # Check if the current thread is not the monitor thread before joining
            if current_thread() != self.monitor_thread:
                self.monitor_thread.join()
            self.monitor_thread = None

    def _monitor_connection(self):
        while not self.stop_monitor.is_set():
            if time.time() - self.last_activity > self.timeout:
                self.disconnect_callback()
                break  # Exit the thread after disconnecting
            time.sleep(1)
