"""The checks behind the "Service tests" tab (Mostafa Tayel).

Every test is a small function that does system calls and compares the answer with the
answer we expect. The expected numbers were worked out by hand, not copied from the code.

    @service_test("memory", "free joins the holes next to each other")
    def memory_free(t):
        t.do("memory", "allocate", pid=1, size=100)
        t.equal("used KB", t.do("memory", "stats")["used"], 100)

Each test gets its own new kernel with new services, so it never touches the processes,
the memory or the files that are open in the GUI.
"""
import logging
import tempfile
import time
from pathlib import Path

from kernel import Kernel
from ui.common import time_text

SERVICE_TESTS = []      # (service, title, function, boot), in the order they are written here


def service_test(service, title, boot=None):
    """Put the function in SERVICE_TESTS. boot=0 also starts the threads / child process of the
    service, boot=1 then waits 1 second before the test (this second is not in the time)."""
    def add(function):
        SERVICE_TESTS.append((service, title, function, boot))
        return function
    return add


class Tester:
    """Given to every test: does the system calls and writes down every step."""

    def __init__(self, kernel):
        self.kernel = kernel
        self.steps = []         # text lines for the details box
        self.good = self.bad = 0

    def equal(self, what, got, expected):
        if got == expected:
            self.good += 1
            self.steps.append(f"  PASS  {what}: {got}")
        else:
            self.bad += 1
            self.steps.append(f"  FAIL  {what}: expected {expected}, got {got}")

    def syscall(self, service, call, args):
        start = time.perf_counter()
        res = self.kernel.syscall(service, call, **args)
        ms = (time.perf_counter() - start) * 1000
        text = ", ".join(f"{k}={v!r}" for k, v in args.items())[:150]
        answer = str(res["data"]) if res["ok"] else f"ERROR {res['error']}"
        self.steps.append(f"{service}.{call}({text}) -> {answer[:150]}  [{time_text(ms)}]")
        return res

    def do(self, service, call, **args):
        """A call that must work. Returns its data."""
        res = self.syscall(service, call, args)
        if not res["ok"]:
            raise RuntimeError(f"{service}.{call} must work, but: {res['error']}")
        return res["data"]

    def refused(self, service, call, **args):
        """A call that must give an error."""
        res = self.syscall(service, call, args)
        self.equal(f"{call} is refused", not res["ok"], True)

    def wait_until(self, condition, seconds=3):
        """For work that is done by threads: ask again and again until it is ready."""
        end = time.time() + seconds
        while not condition() and time.time() < end:
            time.sleep(0.02)


def run_service_test(test, service_classes):
    """Run one test on new services. Returns a dict for the table; it never raises."""
    service, title, function, boot = test
    logger = logging.getLogger("os")
    old_level = logger.level
    logger.setLevel(logging.CRITICAL)       # the steps show everything, keep the log bar clean
    start = time.perf_counter()
    kernel = Kernel()
    t = Tester(kernel)
    ms = 0
    try:
        with tempfile.TemporaryDirectory() as folder:
            for cls in service_classes:
                kernel.register(cls(kernel))
            if "files" in kernel.services:
                kernel.services["files"].root = Path(folder).resolve()
            try:
                if boot is not None:
                    kernel.services[service].start()
                    time.sleep(boot)
                start = time.perf_counter()     # only the test itself is timed
                function(t)
            finally:
                ms = (time.perf_counter() - start) * 1000
                kernel.shutdown()
    except Exception as e:
        t.bad += 1
        t.steps.append(f"  FAIL  the test stopped: {type(e).__name__}: {e}")
    finally:
        logger.setLevel(old_level)
    return {"service": service, "test": title, "result": "FAIL" if t.bad else "PASS",
            "checks": f"{t.good}/{t.good + t.bad}", "ms": ms,
            "steps": t.steps}


# ---------------------------------------------------------------------------
# CPU scheduling. The example workload (also used by the scheduler tab):
# name, burst, priority (lower = more important), arrival
# ---------------------------------------------------------------------------
WORKLOAD = [("P1", 8, 3, 0), ("P2", 4, 1, 1), ("P3", 9, 4, 2), ("P4", 5, 2, 3)]


def create_all(t, workload):
    for name, burst, priority, arrival in workload:
        t.do("scheduler", "create_process", name=name, burst_time=burst, priority=priority, arrival_time=arrival)


def check_algorithm(t, algorithm, waiting, turnaround):
    create_all(t, WORKLOAD)
    data = t.do("scheduler", "run", algorithm=algorithm, quantum=2)
    t.equal("avg waiting", data["avg_waiting"], waiting)
    t.equal("avg turnaround", data["avg_turnaround"], turnaround)


@service_test("scheduler", "SJF: average times")
def scheduler_sjf(t):
    check_algorithm(t, "SJF", 7.75, 14.25)


@service_test("scheduler", "SRTF: average times")
def scheduler_srtf(t):
    check_algorithm(t, "SRTF", 6.5, 13.0)


@service_test("scheduler", "RR with quantum 2: average times")
def scheduler_rr(t):
    check_algorithm(t, "RR", 12.75, 19.25)


@service_test("scheduler", "SRTF stops a running process, SJF does not")
def scheduler_preemption(t):
    workload = [("long", 5, 0, 0), ("short", 2, 0, 1)]
    for algorithm, expected in (("SRTF", [(1, 0, 1), (2, 1, 3), (1, 3, 7)]),
                                ("SJF", [(1, 0, 5), (2, 5, 7)])):
        create_all(t, workload)
        gantt = t.do("scheduler", "run", algorithm=algorithm)["gantt"]
        first = min(g["pid"] for g in gantt)        # the second round has pids 3 and 4
        t.equal(f"{algorithm} gantt", [(g["pid"] - first + 1, g["start"], g["end"]) for g in gantt], expected)


@service_test("scheduler", "AI on: SJF learns the bursts from the first run")
def scheduler_ai(t):
    t.do("scheduler", "set_ai", on=True)
    # nothing is known yet, so every guess is the same: first come, first served
    check_algorithm(t, "SJF", 8.75, 15.25)
    # the same programs again: now the model puts them in the right order
    check_algorithm(t, "SJF", 7.75, 14.25)


@service_test("scheduler", "wrong input is refused")
def scheduler_errors(t):
    t.refused("scheduler", "run", algorithm="SJF")          # no processes yet
    t.refused("scheduler", "create_process", name="bad", burst_time=0)
    t.refused("scheduler", "kill", pid=99)
    t.do("scheduler", "create_process", name="P1", burst_time=3)
    t.refused("scheduler", "run", algorithm="NOPE")


@service_test("scheduler", "a process gets its memory and gives it back at the end")
def scheduler_memory(t):
    t.do("scheduler", "create_process", name="big", burst_time=2, memory_needed=1000)
    t.equal("used KB", t.do("memory", "stats")["used"], 1000)
    t.do("scheduler", "create_process", name="late", burst_time=2, memory_needed=500)
    t.equal("state while the memory is full", t.do("scheduler", "list_processes")[1]["state"], "NEW")
    t.do("scheduler", "run", algorithm="SJF")
    t.equal("state after big has finished", t.do("scheduler", "list_processes")[1]["state"], "READY")
    t.equal("used KB", t.do("memory", "stats")["used"], 500)


# ---------------------------------------------------------------------------
# Synchronization
# ---------------------------------------------------------------------------
@service_test("sync", "race: updates lost only without a lock")
def sync_race(t):
    t.equal("no lock gives 40000", "got 40000" in t.do("sync", "run_demo", name="race")["result"], False)
    t.equal("with a lock gives 40000", "got 40000" in t.do("sync", "run_demo", name="race_locked")["result"], True)


@service_test("sync", "producer / consumer: no item is lost")
def sync_producer_consumer(t):
    result = t.do("sync", "run_demo", name="producer_consumer")["result"]
    t.equal("20 items consumed", "20 consumed" in result, True)


@service_test("sync", "readers / writers: both writers finish")
def sync_readers_writers(t):
    result = t.do("sync", "run_demo", name="readers_writers")["result"]
    t.equal("final value is 2", "final value 2 " in result, True)


@service_test("sync", "deadlock demo: detected and prevented")
def sync_deadlock_demo(t):
    t.equal("deadlock detected", "DEADLOCK detected" in t.do("sync", "run_demo", name="deadlock")["result"], True)
    result = t.do("sync", "run_demo", name="deadlock_prevented")["result"]
    t.equal("both threads finished", "2 of 2" in result, True)


@service_test("sync", "a lock goes to the first pid that waits")
def sync_lock_order(t):
    t.equal("pid 1 gets the lock", t.do("sync", "acquire", resource="printer", pid=1)["acquired"], True)
    t.equal("pid 2 gets the lock", t.do("sync", "acquire", resource="printer", pid=2)["acquired"], False)
    t.do("sync", "acquire", resource="printer", pid=3)
    t.refused("sync", "release", resource="printer", pid=3)
    t.equal("next holder", t.do("sync", "release", resource="printer", pid=1)["holder"], 2)
    t.equal("next holder", t.do("sync", "release", resource="printer", pid=2)["holder"], 3)


@service_test("sync", "a circle in the lock table is a deadlock")
def sync_lock_deadlock(t):
    t.do("sync", "acquire", resource="A", pid=1)
    t.do("sync", "acquire", resource="B", pid=2)
    t.equal("deadlock after one waits", t.do("sync", "acquire", resource="B", pid=1).get("deadlock"), None)
    t.equal("deadlock pids", sorted(t.do("sync", "acquire", resource="A", pid=2).get("deadlock") or []), [1, 2])


# ---------------------------------------------------------------------------
# IPC
# ---------------------------------------------------------------------------
def receive(t, pid):
    """The queue needs a moment to deliver, so ask again if it is still empty."""
    for _ in range(10):
        message = t.do("ipc", "receive", pid=pid)
        if message is not None:
            return message
    return None


@service_test("ipc", "messages arrive in the order they were sent")
def ipc_order(t):
    for text in ("first", "second", "third"):
        t.do("ipc", "send", sender=1, receiver=2, message=text)
    for text in ("first", "second", "third"):
        t.equal("message", receive(t, 2), {"from": 1, "content": text})
    t.equal("empty mailbox", t.do("ipc", "receive", pid=2), None)


@service_test("ipc", "a message only reaches its receiver")
def ipc_receiver(t):
    t.do("ipc", "send", sender=1, receiver=2, message="for P2")
    t.equal("P3 receives", t.do("ipc", "receive", pid=3), None)
    t.equal("P2 receives", receive(t, 2), {"from": 1, "content": "for P2"})


@service_test("ipc", "AI on: small message by pipe, big one by queue, order stays")
def ipc_ai(t):
    t.do("ipc", "set_ai", on=True)
    t.equal("method of a small message", t.do("ipc", "send", sender=1, receiver=2, message="small")["method"], "pipe")
    big = "x" * 60000
    t.equal("method of a big message", t.do("ipc", "send", sender=1, receiver=2, message=big)["method"], "queue")
    t.do("ipc", "send", sender=1, receiver=2, message="last")
    t.equal("first message", receive(t, 2), {"from": 1, "content": "small"})
    t.equal("second message has 60000 letters", receive(t, 2)["content"] == big, True)
    t.equal("third message", receive(t, 2), {"from": 1, "content": "last"})


@service_test("ipc", "shared memory keeps the newest value")
def ipc_shared_memory(t):
    t.do("ipc", "shm_write", name="seg", data="short")
    t.equal("first value", t.do("ipc", "shm_read", name="seg"), "short")
    t.do("ipc", "shm_write", name="seg", data="a much longer value " * 3)
    t.do("ipc", "shm_write", name="seg", data="end")
    t.equal("last value", t.do("ipc", "shm_read", name="seg"), "end")
    t.refused("ipc", "shm_read", name="missing")


@service_test("ipc", "the pipe reaches the child process and comes back", boot=1)
def ipc_pipe(t):        # boot=1: on Windows the child process needs a moment to start
    t.equal("reply", t.do("ipc", "pipe_send", message="ping"), "child got: ping")
    t.equal("messages in the log", len(t.do("ipc", "message_log")), 1)


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------
def make_holes(allocate, free):
    """Leave holes of 300, 120 and 504 KB (at 0, 350 and 520). The memory tab uses it too."""
    for pid, size in ((101, 300), (102, 50), (103, 120), (104, 50)):
        allocate(pid, size)
    free(101)
    free(103)


def holes_test(t):
    make_holes(lambda pid, size: t.do("memory", "allocate", pid=pid, size=size, strategy="first"),
               lambda pid: t.do("memory", "free", pid=pid))


@service_test("memory", "first, best and worst fit choose the right hole")
def memory_strategies(t):
    holes_test(t)
    for strategy, start in (("first", 0), ("best", 350), ("worst", 520)):
        t.equal(f"{strategy} fit starts at",
                t.do("memory", "allocate", pid=5, size=100, strategy=strategy)["start"], start)
        t.do("memory", "free", pid=5)


@service_test("memory", "external fragmentation: free memory, but no big hole")
def memory_fragmentation(t):
    holes_test(t)
    t.equal("free KB", t.do("memory", "stats")["free"], 924)
    t.equal("fragmentation %", t.do("memory", "stats")["external_fragmentation"], 45.5)
    t.refused("memory", "allocate", pid=5, size=600)


@service_test("memory", "free joins the holes next to each other")
def memory_join(t):
    holes_test(t)
    t.do("memory", "free", pid=102)
    t.do("memory", "free", pid=104)
    t.equal("memory map", [tuple(b) for b in t.do("memory", "memory_map")], [(0, 1024, None)])


@service_test("memory", "wrong input is refused")
def memory_errors(t):
    t.refused("memory", "allocate", pid=1, size=0)
    t.refused("memory", "allocate", pid=1, size=5000)
    t.refused("memory", "free", pid=99)
    t.equal("used KB", t.do("memory", "stats")["used"], 0)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
@service_test("files", "create, write, append and read")
def files_write(t):
    t.do("files", "create", path="a.txt", content="one")
    t.equal("content", t.do("files", "read", path="a.txt"), "one")
    t.do("files", "write", path="a.txt", content="two")
    t.do("files", "write", path="a.txt", content=" three", append=True)
    t.equal("content", t.do("files", "read", path="a.txt"), "two three")


@service_test("files", "copy, move, rename and delete")
def files_move(t):
    t.do("files", "mkdir", path="docs")
    t.do("files", "create", path="a.txt", content="hello")
    t.do("files", "copy", src="a.txt", dst="docs/b.txt")
    t.do("files", "move", src="a.txt", dst="docs")
    t.do("files", "rename", path="docs/b.txt", new_name="c.txt")
    t.equal("files in docs", sorted(e["name"] for e in t.do("files", "ls", path="docs")), ["a.txt", "c.txt"])
    t.equal("content of the copy", t.do("files", "read", path="docs/c.txt"), "hello")
    t.do("files", "delete", path="docs/a.txt")
    t.equal("files in docs", [e["name"] for e in t.do("files", "ls", path="docs")], ["c.txt"])


@service_test("files", "no path can leave the simulated disk")
def files_outside(t):
    t.refused("files", "read", path="../secret.txt")
    t.refused("files", "create", path="../../new.txt", content="x")


@service_test("files", "wrong input is refused")
def files_errors(t):
    t.refused("files", "read", path="missing.txt")
    t.do("files", "create", path="a.txt")
    t.refused("files", "create", path="a.txt")
    t.refused("files", "delete", path="missing.txt")


# ---------------------------------------------------------------------------
# I/O (boot=0: the devices are threads)
# ---------------------------------------------------------------------------
def io_finished(t):
    t.wait_until(lambda: all(r["status"] != "waiting" and r["status"] != "serving"
                             for r in t.kernel.syscall("io", "io_log")["data"]))
    return t.do("io", "io_log")


@service_test("io", "one device serves one request at a time", boot=0)
def io_queue(t):
    for pid in (1, 2, 3):
        t.do("io", "request_io", pid=pid, device="printer", duration=0.2)
    log = io_finished(t)
    t.equal("status", [r["status"] for r in log], ["done"] * 3)
    waits = [r["wait_time"] for r in log]
    t.equal("each pid waited longer than the one before", waits[0] < waits[1] < waits[2], True)


@service_test("io", "two devices work at the same time", boot=0)
def io_parallel(t):
    t.do("io", "request_io", pid=1, device="printer", duration=0.4)
    t.do("io", "request_io", pid=2, device="disk", duration=0.4)

    def busy():
        devices = t.kernel.syscall("io", "device_status")["data"]
        return [name for name in ("printer", "disk") if devices[name]["busy"]]
    t.wait_until(lambda: len(busy()) == 2)
    t.equal("busy devices", busy(), ["printer", "disk"])


@service_test("io", "process is WAITING during I/O, then READY", boot=0)
def io_states(t):
    pid = t.do("scheduler", "create_process", name="P1", burst_time=3)["pid"]
    t.do("io", "request_io", pid=pid, device="disk", duration=0.2)
    t.equal("state during the I/O", t.do("scheduler", "list_processes")[0]["state"], "WAITING")
    io_finished(t)
    t.equal("state after the I/O", t.do("scheduler", "list_processes")[0]["state"], "READY")


@service_test("io", "killing a process cancels its request", boot=0)
def io_kill(t):
    for name in ("P1", "P2"):
        pid = t.do("scheduler", "create_process", name=name, burst_time=3)["pid"]
        t.do("io", "request_io", pid=pid, device="printer", duration=0.2)
    t.do("scheduler", "kill", pid=2)
    t.equal("status", [r["status"] for r in io_finished(t)], ["done", "cancelled"])


@service_test("io", "wrong input is refused")
def io_errors(t):
    t.refused("io", "request_io", pid=1, device="scanner", duration=1)
    t.refused("io", "request_io", pid=1, device="disk", duration=0)
