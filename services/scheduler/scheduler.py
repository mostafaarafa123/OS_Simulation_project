"""Johnny Emad - CPU Scheduling.

Algorithms (pass the name to run(algorithm=...)):
  SJF   shortest job first (non-preemptive)
  SRTF  shortest remaining time first (preemptive SJF)
  RR    round robin with a configurable quantum

AI bonus (ai/burst_predictor.py): a real OS does not know how long a process will need the
CPU. With the AI on, SJF and SRTF do not look at the burst time of the waiting processes.
They order them by a burst that a model predicts from the past runs of the same program
(same name). RR does not use burst times, so the AI changes nothing there.

Every algorithm is an event-driven simulation: time jumps straight to the next
arrival or completion instead of ticking one unit at a time, so it stays fast
for long bursts. Ties are broken by arrival time, then pid.

System calls are registered in kernel/syscalls.py under "scheduler".
Rule: no print() here - use self.log (the shared logger).
"""
import heapq
from collections import deque, namedtuple

from kernel.process import State
from kernel.service import Service, ok, fail

# Errors that mean Abdallah Ahmed's memory service is not there: processes then run without memory.
NO_MEMORY_SERVICE = ("not implemented", "unknown service")

HISTORY_SIZE = 10       # how many past bursts we keep for each program name

# expected = the burst that SJF and SRTF order by: the real one, or the predicted one (AI on)
Job = namedtuple("Job", "pid name arrival burst priority expected")


# ---------------------------------------------------------------------------
# Pure scheduling functions: list of Job -> (gantt, finish_times)
# gantt = [(pid, start, end), ...], finish_times = {pid: time}
# ---------------------------------------------------------------------------
def _add_slice(gantt, pid, start, end):
    """Append a slice, merging it with the previous one if the same process keeps running."""
    if gantt and gantt[-1][0] == pid and gantt[-1][2] == start:
        gantt[-1] = (pid, gantt[-1][1], end)
    else:
        gantt.append((pid, start, end))


def _key_scheduler(jobs, key, preemptive):
    """Shared engine for SJF and SRTF.

    key(job, remaining) -> the value to minimise when choosing the next job.
    Preemptive: a job only runs until the next arrival, then the choice is made again.
    """
    jobs = sorted(jobs, key=lambda j: (j.arrival, j.pid))
    by_pid = {j.pid: j for j in jobs}
    remaining = {j.pid: j.burst for j in jobs}
    ready, gantt, finish = [], [], {}
    i, t, n = 0, 0, len(jobs)

    while len(finish) < n:
        while i < n and jobs[i].arrival <= t:                  # admit new arrivals
            j = jobs[i]
            heapq.heappush(ready, (key(j, j.burst), j.arrival, j.pid))
            i += 1
        if not ready:                                          # CPU idle: jump ahead
            t = jobs[i].arrival
            continue

        _, _, pid = heapq.heappop(ready)
        run = remaining[pid]
        if preemptive and i < n:
            run = min(run, jobs[i].arrival - t)                # stop at the next arrival
        _add_slice(gantt, pid, t, t + run)
        t += run
        remaining[pid] -= run
        if remaining[pid] == 0:
            finish[pid] = t
        else:
            j = by_pid[pid]
            heapq.heappush(ready, (key(j, remaining[pid]), j.arrival, pid))
    return gantt, finish


def _round_robin(jobs, quantum):
    jobs = sorted(jobs, key=lambda j: (j.arrival, j.pid))
    remaining = {j.pid: j.burst for j in jobs}
    queue, gantt, finish = deque(), [], {}
    i, t, n = 0, 0, len(jobs)

    def admit():
        nonlocal i
        while i < n and jobs[i].arrival <= t:
            queue.append(jobs[i].pid)
            i += 1

    while len(finish) < n:
        admit()
        if not queue:                                          # CPU idle: jump ahead
            t = jobs[i].arrival
            continue
        pid = queue.popleft()
        run = min(quantum, remaining[pid])
        _add_slice(gantt, pid, t, t + run)
        t += run
        remaining[pid] -= run
        admit()                     # jobs that arrived during the slice go before the preempted one
        if remaining[pid]:
            queue.append(pid)
        else:
            finish[pid] = t
    return gantt, finish


ALGORITHMS = {
    "SJF":  lambda jobs, q: _key_scheduler(jobs, lambda j, r: j.expected, preemptive=False),
    # expected remaining time = expected burst - what already ran (never below 0)
    "SRTF": lambda jobs, q: _key_scheduler(jobs, lambda j, r: max(j.expected - (j.burst - r), 0),
                                           preemptive=True),
    "RR":   lambda jobs, q: _round_robin(jobs, q),
}


def schedule(jobs, algorithm, quantum=2):
    """Run one algorithm on a list of Job and return the result dict the GUI/CLI expect."""
    gantt, finish = ALGORITHMS[algorithm](jobs, quantum)
    rows = []
    for j in sorted(jobs, key=lambda j: j.pid):
        turnaround = finish[j.pid] - j.arrival
        rows.append({"pid": j.pid, "name": j.name, "arrival_time": j.arrival, "burst_time": j.burst,
                     "priority": j.priority, "completion_time": finish[j.pid],
                     "waiting_time": turnaround - j.burst, "turnaround_time": turnaround})
    n = len(rows)
    return {
        "algorithm": algorithm,
        "gantt": [{"pid": pid, "start": s, "end": e} for pid, s, e in gantt],
        "processes": rows,
        "avg_waiting": round(sum(r["waiting_time"] for r in rows) / n, 2),
        "avg_turnaround": round(sum(r["turnaround_time"] for r in rows) / n, 2),
    }


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------
class Scheduler(Service):
    name = "scheduler"
    has_ai = True

    def __init__(self, kernel):
        super().__init__(kernel)
        self.ready_queue = []       # Process objects waiting for the CPU (READY, or WAITING for I/O)
        self.no_memory = []         # Process objects that stay NEW until they get their memory
        self.has_memory = set()     # pids we allocated memory for, so we free it at the end
        self.gantt = []             # (pid, start, end) of the last run
        self.history = {}           # program name -> its last real bursts (the AI learns from them)
        self.last_run = None        # {"algorithm", "avg_waiting", "avg_turnaround"}
        self.calls = {
            "create_process": self.create_process,
            "run": self.run,
            "kill": self.kill,
            "list_processes": self.list_processes,
            "compare": self.compare,
        }

    def status(self):
        """The dashboard shows this dict."""
        base = super().status()
        base.update({
            "processes": len(self.kernel.processes),
            "ready": sum(1 for p in self.ready_queue if p.state == State.READY),
            "waiting_for_memory": len(self.no_memory),
            "algorithms": list(ALGORITHMS),
            "last_run": self.last_run,
        })
        return base

    def ai_compare(self):
        """SJF on the same simulated work: the textbook guess (off) or the model (on)."""
        from ai import burst_predictor
        return ok(burst_predictor.compare())

    # ----- helpers -----
    def _jobs(self):
        """The READY processes as Job tuples (a snapshot, so the algorithms never touch the PCBs)."""
        with self.kernel.lock:
            # a process that waits for I/O stays in the queue: it is READY again later
            self.ready_queue = [p for p in self.ready_queue
                                if p.pid in self.kernel.processes and p.state != State.TERMINATED]
            ready = [p for p in self.ready_queue if p.state == State.READY]
            return [Job(p.pid, p.name, p.arrival_time, p.burst_time, p.priority, self._expected_burst(p))
                    for p in ready]

    def _expected_burst(self, p):
        """AI off: the real burst. AI on: what the model predicts from the past runs of this program."""
        if not self.ai_enabled:
            return p.burst_time
        from ai import burst_predictor
        past = self.history.get(p.name, [])
        try:
            return burst_predictor.predict(past)
        except Exception as e:              # no model? use the textbook guess instead
            self.log.warning("AI prediction failed (%s), using the exponential average", e)
            return burst_predictor.exponential_average(past)

    def _get_memory(self, p):
        """Ask the memory service for the memory of p. Returns None if p may run, else the error."""
        if p.memory_needed <= 0:
            return None
        res = self.kernel.syscall("memory", "allocate", pid=p.pid, size=p.memory_needed)
        if res["ok"]:
            self.has_memory.add(p.pid)
            return None
        if any(text in res["error"] for text in NO_MEMORY_SERVICE):
            return None
        return res["error"]

    def _make_ready(self, p):
        self.kernel.set_state(p.pid, State.READY)
        self.ready_queue.append(p)

    def _retry_memory(self):
        """Some memory may be free now: let the processes that wait for it try again."""
        waiting, self.no_memory = self.no_memory, []
        for p in waiting:
            if p.state == State.TERMINATED:
                continue
            if self._get_memory(p) is None:
                self._make_ready(p)
            else:
                self.no_memory.append(p)

    def process_ended(self, pid):
        """A process finished or was killed: give its memory back."""
        self.ready_queue = [p for p in self.ready_queue if p.pid != pid]
        self.no_memory = [p for p in self.no_memory if p.pid != pid]
        if pid in self.has_memory:
            self.has_memory.discard(pid)
            self.kernel.syscall("memory", "free", pid=pid)
            self._retry_memory()

    @staticmethod
    def _check_algorithm(algorithm, quantum):
        algorithm = str(algorithm).upper()
        if algorithm not in ALGORITHMS:
            return None, fail(f"unknown algorithm {algorithm}, choose one of {', '.join(ALGORITHMS)}")
        if algorithm == "RR" and int(quantum) <= 0:
            return None, fail("quantum must be > 0")
        return algorithm, None

    # ----- system calls -----
    def create_process(self, name, burst_time, priority=0, arrival_time=0, memory_needed=0):
        burst_time, priority, arrival_time = int(burst_time), int(priority), int(arrival_time)
        memory_needed = int(memory_needed)
        if burst_time <= 0:
            return fail("burst_time must be > 0")
        if arrival_time < 0:
            return fail("arrival_time must be >= 0")
        if memory_needed < 0:
            return fail("memory_needed must be >= 0")
        p = self.kernel.add_process(str(name), burst_time=burst_time, priority=priority,
                                    arrival_time=arrival_time, memory_needed=memory_needed)
        error = self._get_memory(p)
        if error:                                           # it enters the ready queue later
            self.no_memory.append(p)
            self.log.warning("pid %d stays NEW: %s", p.pid, error)
            return ok({"pid": p.pid, "state": State.NEW, "note": error})
        self._make_ready(p)
        return ok({"pid": p.pid})

    def run(self, algorithm="SRTF", quantum=2):
        algorithm, error = self._check_algorithm(algorithm, quantum)
        if error:
            return error
        self._retry_memory()                                # memory may have been freed by hand
        jobs = self._jobs()
        if not jobs:
            return fail("no READY processes to schedule, create some first")

        result = schedule(jobs, algorithm, int(quantum))
        expected = {j.pid: j.expected for j in jobs}
        for row in result["processes"]:                     # write the results back to the PCBs
            p = self.kernel.get_process(row["pid"])
            if self.ai_enabled and algorithm != "RR":       # show what the AI believed
                row["predicted_burst"] = round(expected[p.pid], 1)
            past = self.history.setdefault(p.name, [])      # it has finished: now we know its burst
            past.append(p.burst_time)
            del past[:-HISTORY_SIZE]
            p.waiting_time, p.turnaround_time = row["waiting_time"], row["turnaround_time"]
            self.kernel.set_state(p.pid, State.TERMINATED)  # also takes it out of the ready queue
        self.gantt = [(g["pid"], g["start"], g["end"]) for g in result["gantt"]]
        self.last_run = {k: result[k] for k in ("algorithm", "avg_waiting", "avg_turnaround")}
        self.log.info("%s ran %d processes: avg waiting %s, avg turnaround %s",
                      algorithm, len(jobs), result["avg_waiting"], result["avg_turnaround"])
        return ok(result)

    def kill(self, pid):
        pid = int(pid)
        if pid not in self.kernel.processes:
            return fail(f"no process with pid {pid}")
        self.kernel.set_state(pid, State.TERMINATED)        # every service cleans up: process_ended()
        return ok({"pid": pid, "state": State.TERMINATED})

    def list_processes(self):
        return ok(self.kernel.list_processes())

    def compare(self, quantum=2):
        """Every algorithm on the same READY processes; nothing is changed."""
        if int(quantum) <= 0:
            return fail("quantum must be > 0")
        jobs = self._jobs()
        if not jobs:
            return fail("no processes to compare, create some first")
        table = {}
        for algorithm in ALGORITHMS:
            r = schedule(jobs, algorithm, int(quantum))
            table[algorithm] = {"avg_waiting": r["avg_waiting"], "avg_turnaround": r["avg_turnaround"]}
        return ok(table)
