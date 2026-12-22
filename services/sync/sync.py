"""Hamza Ahmed - Process Synchronization.

Three parts:
  1. SharedResource  - a safe lock that other services can reuse (Ibrahim Desouky uses it)
  2. SyncManager     - system calls acquire / release / status, like a lock table in an OS
  3. Six demos       - race, race_locked, producer_consumer, readers_writers,
                       deadlock, deadlock_prevented

System calls are registered in kernel/syscalls.py under "sync".
Rule: no print() here - use self.log (the shared logger).
"""
import threading
import time

from kernel.service import Service, ok, fail


class SharedResource:
    """A lock with a name, an owner and a timeout.

        res = SharedResource("shm")
        with res:
            ...critical section...

    If the lock is not free within `timeout` seconds, `with` raises TimeoutError,
    so a deadlock can never freeze the program. It protects threads of ONE process.
    """

    def __init__(self, name, timeout=5):
        self.name = name
        self.timeout = timeout          # None = wait forever
        self._lock = threading.Lock()
        self.owner = None               # pid (if given) or thread name, None = free

    def acquire(self, pid=None):
        """True if we got the lock, False if the timeout passed."""
        got = self._lock.acquire(timeout=-1 if self.timeout is None else self.timeout)
        if got:
            self.owner = pid if pid is not None else threading.current_thread().name
        return got

    def release(self):
        self.owner = None               # clear it first: after release() someone else may own it
        self._lock.release()

    def __enter__(self):
        if not self.acquire():
            raise TimeoutError(f"{self.name} is still held by {self.owner} after {self.timeout}s")
        return self

    def __exit__(self, *exc):
        self.release()


class SyncManager(Service):
    name = "sync"

    def __init__(self, kernel):
        super().__init__(kernel)
        self.holders = {}               # resource name -> pid that holds it
        self.waiting = {}               # resource name -> [pids waiting, first come first served]
        self.table_lock = threading.RLock()     # protects the two tables above
        self.calls = {
            "run_demo": self.run_demo,
            "acquire": self.acquire,
            "release": self.release,
            "status": self.sync_status,
        }

    def status(self):
        """The dashboard shows this dict."""
        base = super().status()
        with self.table_lock:
            base["locks_held"] = len(self.holders)
            base["waiting"] = sum(len(pids) for pids in self.waiting.values())
            base["deadlocked_pids"] = self.find_deadlock()
        return base

    # ----- system calls: the lock table -----
    def acquire(self, resource, pid):
        """Give the resource to pid, or put pid in the waiting list. Never blocks."""
        if not resource:
            return fail("resource name is empty")
        if self.kernel.is_terminated(pid):
            return fail(f"pid {pid} is terminated")
        with self.table_lock:
            holder = self.holders.get(resource)
            if holder == pid:
                return fail(f"pid {pid} already holds {resource}")
            if pid in self.waiting.get(resource, []):
                return fail(f"pid {pid} is already waiting for {resource}")

            if holder is None:
                self.holders[resource] = pid
                self.log.info("pid %s acquired %s", pid, resource)
                return ok({"resource": resource, "acquired": True})

            self.waiting.setdefault(resource, []).append(pid)
            self.log.info("pid %s waits for %s (held by pid %s)", pid, resource, holder)
            answer = {"resource": resource, "acquired": False, "holder": holder}
            stuck = self.find_deadlock()
            if stuck:
                self.log.warning("DEADLOCK between pids %s", stuck)
                answer["deadlock"] = stuck
            return ok(answer)

    def release(self, resource, pid):
        """Free the resource and hand it to the first waiting pid."""
        with self.table_lock:
            if resource not in self.holders or self.holders[resource] != pid:
                return fail(f"pid {pid} does not hold {resource}")
            queue = self.waiting.get(resource, [])
            if queue:
                self.holders[resource] = queue.pop(0)
            else:
                del self.holders[resource]
            if not queue:
                self.waiting.pop(resource, None)
            new_holder = self.holders.get(resource)
            self.log.info("pid %s released %s, next holder: %s", pid, resource, new_holder)
            return ok({"resource": resource, "holder": new_holder})

    def process_ended(self, pid):
        """A process finished or was killed: free its locks and take it out of the waiting lists."""
        with self.table_lock:
            for resource in list(self.waiting):
                self.waiting[resource] = [p for p in self.waiting[resource] if p != pid]
                if not self.waiting[resource]:
                    del self.waiting[resource]
            for resource in [r for r, holder in self.holders.items() if holder == pid]:
                self.release(resource, pid)

    def sync_status(self):
        with self.table_lock:
            return ok({"holders": dict(self.holders),
                       "waiting": {res: list(pids) for res, pids in self.waiting.items()},
                       "deadlock": self.find_deadlock()})

    def find_deadlock(self):
        """Return the pids that wait for each other in a circle, or [].

        Wait-for graph: an arrow pid -> holder for every resource pid waits for.
        A circle in this graph is a deadlock.
        """
        waits_for = {}
        for resource, pids in self.waiting.items():
            for pid in pids:
                waits_for.setdefault(pid, []).append(self.holders[resource])

        def follow(pid, path):
            if pid in path:
                return path[path.index(pid):]       # we came back: this is the circle
            for holder in waits_for.get(pid, []):
                circle = follow(holder, path + [pid])
                if circle:
                    return circle
            return []

        for pid in waits_for:
            circle = follow(pid, [])
            if circle:
                return circle
        return []

    # ----- demos -----
    def run_demo(self, name):
        demos = {
            "race": lambda say: self.race(say, use_lock=False),
            "race_locked": lambda say: self.race(say, use_lock=True),
            "producer_consumer": self.producer_consumer,
            "readers_writers": self.readers_writers,
            "deadlock": self.deadlock,
            "deadlock_prevented": self.deadlock_prevented,
        }
        if name not in demos:
            return fail(f"unknown demo {name}")
        steps = []

        def say(text):              # every step goes to the GUI (steps) and to the log
            steps.append(text)
            self.log.info("[%s] %s", name, text)

        result = demos[name](say)
        self.log.info("[%s] result: %s", name, result)
        return ok({"demo": name, "steps": steps, "result": result})

    @staticmethod
    def run_threads(*threads):
        """Start all threads, then wait until all of them finish."""
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def race(self, say, use_lock):
        """4 threads add to the same counter. counter += 1 is really read, add, write."""
        counter = 0
        lock = threading.Lock()

        def worker():
            nonlocal counter
            for _ in range(10000):
                if use_lock:
                    with lock:              # only one thread at a time in here
                        value = counter
                        counter = value + 1
                else:
                    value = counter         # read
                    time.sleep(0)           # another thread may run here and read the SAME value
                    counter = value + 1     # write: the other thread's update is lost

        say(f"4 threads add 10000 each, {'with a Lock' if use_lock else 'no lock'}")
        self.run_threads(*[threading.Thread(target=worker) for _ in range(4)])
        say(f"lost updates: {40000 - counter}")
        return f"expected 40000, got {counter}"

    def producer_consumer(self, say):
        """2 producers and 2 consumers share a buffer with 5 places."""
        size = 5
        buffer, consumed = [], []
        biggest = 0
        empty = threading.Semaphore(size)   # free places: a producer waits when it is 0
        full = threading.Semaphore(0)       # items ready: a consumer waits when it is 0
        mutex = threading.Lock()            # one thread at a time touches the buffer

        def producer(number):
            nonlocal biggest
            for i in range(10):
                item = f"P{number}-{i + 1}"
                empty.acquire()
                with mutex:
                    buffer.append(item)
                    biggest = max(biggest, len(buffer))
                    say(f"P{number} produced {item} (buffer {len(buffer)}/{size})")
                full.release()

        def consumer(number):
            for _ in range(10):
                full.acquire()
                with mutex:
                    item = buffer.pop(0)
                    consumed.append(item)
                    say(f"C{number} consumed {item} (buffer {len(buffer)}/{size})")
                empty.release()
                time.sleep(0.01)            # consumers are slower, so the buffer fills up

        say(f"buffer size {size}, 2 producers, 2 consumers, 20 items")
        self.run_threads(*[threading.Thread(target=producer, args=(n,)) for n in (1, 2)],
                         *[threading.Thread(target=consumer, args=(n,)) for n in (1, 2)])
        return f"20 produced, {len(set(consumed))} consumed, buffer never above {biggest}/{size}"

    def readers_writers(self, say):
        """Many readers may read together, but a writer must be alone."""
        condition = threading.Condition()
        readers = 0             # how many are reading now
        writing = False
        value = 0
        most_readers = 0

        def reader(name):
            nonlocal readers, most_readers
            with condition:
                if writing:
                    say(f"{name} waits, a writer is working")
                condition.wait_for(lambda: not writing)
                readers += 1
                most_readers = max(most_readers, readers)
                say(f"{name} reads value {value} (readers now: {readers})")
            time.sleep(0.1)     # reading happens outside the condition, so others can join
            with condition:
                readers -= 1
                say(f"{name} finished")
                condition.notify_all()

        def writer(name):
            nonlocal writing, value
            with condition:
                if writing or readers:
                    say(f"{name} waits, readers: {readers}, writer working: {writing}")
                condition.wait_for(lambda: not writing and readers == 0)
                writing = True
                say(f"{name} starts writing, alone")
            time.sleep(0.1)
            with condition:
                value += 1
                writing = False
                say(f"{name} wrote value {value}")
                condition.notify_all()      # wake everybody, they check their condition again

        threads = [threading.Thread(target=reader, args=("R1",)),
                   threading.Thread(target=reader, args=("R2",)),
                   threading.Thread(target=writer, args=("W1",)),
                   threading.Thread(target=writer, args=("W2",)),
                   threading.Thread(target=reader, args=("R3",))]
        for t in threads:
            t.start()
            time.sleep(0.02)    # arrive one after the other
        for t in threads:
            t.join()
        return f"final value {value} after 2 writers, up to {most_readers} readers at the same time"

    def deadlock(self, say):
        """T1 takes A then B, T2 takes B then A. A timeout detects it and T1 gives up."""
        a = SharedResource("A", timeout=1)      # T2 waits for A
        b = SharedResource("B", timeout=0.5)    # T1 waits for B, gives up first
        both_ready = threading.Barrier(2)       # makes sure each thread holds its first lock
        detected = []

        def task(name, first, second):
            with first:
                say(f"{name} holds {first.name}, wants {second.name}")
                both_ready.wait()
                if second.acquire():
                    say(f"{name} got {second.name} and finished")
                    second.release()
                else:
                    detected.append(name)
                    say(f"{name} waited {second.timeout}s for {second.name}: DEADLOCK detected, "
                        f"{name} gives up and releases {first.name}")

        self.run_threads(threading.Thread(target=task, args=("T1", a, b)),
                         threading.Thread(target=task, args=("T2", b, a)))
        return f"DEADLOCK detected by timeout, {' and '.join(detected)} gave up to break it"

    def deadlock_prevented(self, say):
        """Same two locks, but both threads take A first, then B. A circle is impossible."""
        a, b = SharedResource("A"), SharedResource("B")
        done = []

        def task(name):
            say(f"{name} wants A")
            with a:
                say(f"{name} holds A, wants B")
                time.sleep(0.05)
                with b:
                    say(f"{name} holds A and B")
            done.append(name)
            say(f"{name} done")

        say("rule: always lock A before B")
        self.run_threads(threading.Thread(target=task, args=("T1",)),
                         threading.Thread(target=task, args=("T2",)))
        return f"no deadlock, {len(done)} of 2 threads finished"
