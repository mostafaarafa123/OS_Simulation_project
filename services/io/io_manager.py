"""Ali Saed - I/O Management.

What this service does
  * 3 devices (printer, disk, keyboard). Each one has its own request queue and its own
    worker thread, started in start() and stopped in stop().
  * request_io() returns right away. The worker thread serves the request later and
    simulates the device with a delay (the "duration").
  * The requesting process goes to WAITING when it asks for I/O and back to READY when
    its I/O is done (kernel.set_state).
  * Every request is logged with its wait time (time between asking and being served).

Rule: no print() here - use self.log (the shared logger).
"""
import threading
import time

from kernel.process import State
from kernel.service import Service, ok, fail

DEVICES = ("printer", "disk", "keyboard")
LOG_SIZE = 200          # io_log() returns the newest requests, so the GUI table stays fast


class IOManager(Service):
    name = "io"

    def __init__(self, kernel):
        super().__init__(kernel)
        # "queue" is a plain list of waiting requests (a queue.Queue cannot be read without
        # taking items out, and device_status and process_ended need to look inside).
        self.devices = {name: {"queue": [], "busy": False, "current": None, "thread": None}
                        for name in DEVICES}
        self.log_entries = []
        self.running = False
        self.cond = threading.Condition()       # protects devices / log_entries
        self.stop_event = threading.Event()     # lets stop() interrupt a simulated I/O sleep
        self.calls = {
            "request_io": self.request_io,
            "device_status": self.device_status,
            "io_log": self.io_log,
        }

    # ----- start / stop -----
    def start(self):
        if self.running:
            return
        self.running = True
        self.stop_event.clear()
        for name, dev in self.devices.items():
            dev["current"] = None
            dev["thread"] = threading.Thread(target=self.worker, args=(name,),
                                             daemon=True, name=f"io-{name}")
            dev["thread"].start()
        self.log.info("I/O service started (%d devices)", len(self.devices))

    def stop(self):
        self.running = False
        self.stop_event.set()
        with self.cond:
            self.cond.notify_all()
        for dev in self.devices.values():
            if dev["thread"] is not None:
                dev["thread"].join(1)
                dev["thread"] = None

    # ----- the worker thread of each device -----
    def worker(self, name):
        dev = self.devices[name]
        while self.running:
            with self.cond:
                if not dev["queue"]:
                    self.cond.wait(timeout=0.5)         # timeout so the thread can stop
                if not dev["queue"] or not self.running:
                    continue
                req = dev["queue"].pop(0)               # FIFO: first come, first served
                dev["busy"], dev["current"] = True, req["pid"]
                req["wait_time"] = round(time.time() - req["asked_at"], 2)
                req["status"] = "serving"
            self.log.info("%s serving pid %d (%.2fs)", name, req["pid"], req["duration"])
            self.stop_event.wait(req["duration"])        # the simulated I/O (an interruptible sleep)
            with self.cond:
                req["status"] = "done"
                dev["busy"], dev["current"] = False, None
                # READY only if this pid has no other request still waiting or being served
                still_waiting = any(r["pid"] == req["pid"] and r["status"] in ("waiting", "serving")
                                    for r in self.log_entries)
                if not still_waiting:
                    self.set_state_safe(req["pid"], State.READY, only_if=State.WAITING)
            self.log.info("%s finished pid %d", name, req["pid"])

    def process_ended(self, pid):
        """A process finished or was killed: cancel its requests that are still in a queue."""
        with self.cond:
            for dev in self.devices.values():
                for req in [r for r in dev["queue"] if r["pid"] == pid]:
                    dev["queue"].remove(req)
                    req["status"] = "cancelled"

    def set_state_safe(self, pid, state, only_if=None):
        try:
            if only_if is not None and self.kernel.get_process(pid).state != only_if:
                return          # e.g. the process was killed meanwhile: do not bring it back
            self.kernel.set_state(pid, state)
        except KeyError:
            pass                # the pid is not in the process table (e.g. typed by hand in the CLI)

    # ----- dashboard -----
    def status(self):
        base = super().status()
        with self.cond:
            base["busy_devices"] = sum(1 for d in self.devices.values() if d["busy"])
            base["queued_requests"] = sum(len(d["queue"]) for d in self.devices.values())
            done = [r for r in self.log_entries if r["status"] == "done"]
            base["completed"] = len(done)
            base["avg_wait_s"] = round(sum(r["wait_time"] for r in done) / len(done), 2) if done else 0
        return base

    # ----- system calls -----
    def request_io(self, pid, device, duration=1.0):
        if device not in self.devices:
            return fail(f"unknown device {device}")
        try:
            duration = float(duration)
        except (TypeError, ValueError):
            return fail("duration must be a number")
        if duration <= 0:
            return fail("duration must be > 0")
        if self.kernel.is_terminated(pid):
            return fail(f"pid {pid} is terminated")
        req = {"pid": pid, "device": device, "duration": duration, "wait_time": None,
               "status": "waiting", "asked_at": time.time()}
        with self.cond:         # WAITING first: a very short request could finish before we set it
            self.set_state_safe(pid, State.WAITING)
            self.log_entries.append(req)
            self.devices[device]["queue"].append(req)
            self.cond.notify_all()
        self.log.info("pid %d asked %s for %.2fs", pid, device, duration)
        return ok({"pid": pid, "device": device, "queued": True})      # do NOT wait here

    def device_status(self):
        with self.cond:
            return ok({name: {"busy": dev["busy"], "current": dev["current"],
                              "queue": [r["pid"] for r in dev["queue"]]}
                       for name, dev in self.devices.items()})

    def io_log(self):
        with self.cond:
            return ok([{k: v for k, v in r.items() if k != "asked_at"}
                       for r in self.log_entries[-LOG_SIZE:]])
