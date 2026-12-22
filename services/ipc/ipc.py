import multiprocessing
import pickle
import queue
import threading
import time
from collections import deque
from multiprocessing import shared_memory

from kernel.service import Service, ok, fail

try:
    from services.sync.sync import SharedResource  # Phase 2: protect shared memory with it
except Exception:  # Hamza Ahmed has not finished it yet -> use a normal lock
    SharedResource = None


def child_echo(conn):
    """Runs in the child process. Must be a TOP-LEVEL function (Windows needs that)."""
    while True:
        msg = conn.recv()
        if msg is None:
            break
        conn.send(f"child got: {msg}")


def is_pickleable(obj):
    try:
        pickle.dumps(obj)
        return True
    except Exception:
        return False


# A pipe has little space (8 KB on Windows) and send() must never block, so the AI may only
# use it while the unread messages in it stay below this. Otherwise the message uses the queue.
PIPE_LIMIT = 4096       # bytes
LOG_SIZE = 200      # message_log() returns the newest messages, so the GUI table stays fast


class IPCManager(Service):
    name = "ipc"
    has_ai = True

    def __init__(self, kernel):
        super().__init__(kernel)
        self.mailboxes = {}        # pid -> multiprocessing.Queue
        self.order = {}            # pid -> deque of (method, bytes) of the unread messages, oldest first
        self.message_pipes = {}    # pid -> (read end, write end), only used when the AI picks "pipe"
        self.message_shm = {}      # pid -> deque of (SharedMemory, size), when the AI picks "shm"
        self.sent_at = {}          # (sender, receiver) -> times of the sends in the last second
        self.log_entries = []      # dicts: from, to, method, content, time
        self.shm_blocks = {}       # name -> SharedMemory
        self.shm_sizes = {}        # name -> number of bytes really stored
        self.parent_conn = None    # our end of the pipe
        self.child = None          # the child process behind the pipe

        # lock for shared memory: Hamza Ahmed's SharedResource if it works, else a normal lock
        try:
            self.shm_lock = SharedResource("shm")
        except Exception:
            self.shm_lock = threading.Lock()

        self.calls = {
            "send": self.send,
            "receive": self.receive,
            "shm_write": self.shm_write,
            "shm_read": self.shm_read,
            "pipe_send": self.pipe_send,
            "message_log": self.message_log,
        }

    def start(self):
        """Start the child process that answers pipe messages."""
        super().start()
        try:
            self.parent_conn, child_conn = multiprocessing.Pipe()
            self.child = multiprocessing.Process(target=child_echo, args=(child_conn,), daemon=True)
            self.child.start()
        except Exception as e:
            self.child = None
            self.log.warning("pipe child could not start: %s", e)

    def stop(self):
        """Stop the child process and free all shared memory."""
        if self.child is not None:
            try:
                self.parent_conn.send(None)
                self.child.join(1)
                if self.child.is_alive():
                    self.child.terminate()
            except Exception:
                pass
            self.child = None
        for block in list(self.shm_blocks.values()):
            self.free_block(block)
        self.shm_blocks.clear()
        self.shm_sizes.clear()
        for box in self.mailboxes.values():
            box.cancel_join_thread()    # do not wait for unread messages at exit
        for ends in self.message_pipes.values():
            for end in ends:
                end.close()
        for blocks in self.message_shm.values():
            for block, _ in blocks:
                self.free_block(block)
        for table in (self.mailboxes, self.order, self.message_pipes, self.message_shm, self.sent_at):
            table.clear()               # unread messages are gone
        super().stop()

    def status(self):
        """The dashboard shows this dict."""
        base = super().status()
        base["mailboxes"] = len(self.mailboxes)
        base["shm_blocks"] = len(self.shm_blocks)
        base["messages_logged"] = len(self.log_entries)
        return base

    def ai_compare(self):
        """AI off: always the queue. AI on: the method that ai/ipc_model.py picks (simulated times)."""
        from ai import ipc_model
        return ok(ipc_model.compare())

    # ----- system calls -----
    def send(self, sender, receiver, message):
        if sender is None or receiver is None:
            return fail("sender and receiver are required")
        if not is_pickleable(message):
            return fail("message is not pickleable")
        entry = {"from": sender, "content": message}
        raw = pickle.dumps(entry)
        box = self.mailboxes.setdefault(receiver, multiprocessing.Queue())
        method = self.pick_method(sender, receiver, len(raw)) if self.ai_enabled else "queue"
        if method == "queue":
            box.put(entry)
        elif method == "pipe":
            self.message_pipes[receiver][1].send_bytes(raw)
        else:
            block = shared_memory.SharedMemory(create=True, size=len(raw))
            block.buf[:len(raw)] = raw
            self.message_shm.setdefault(receiver, deque()).append((block, len(raw)))
        self.order.setdefault(receiver, deque()).append((method, len(raw)))
        self.add_log(sender, receiver, method, message)
        return ok({"delivered": True, "method": method})

    def receive(self, pid):
        """The oldest unread message of pid, whatever method brought it. None if there is none."""
        order = self.order.get(pid)
        if not order:
            return ok(None)
        method = order[0][0]
        if method == "queue":
            try:
                entry = self.mailboxes[pid].get(timeout=0.1)    # short timeout: never freeze the GUI
            except queue.Empty:
                return ok(None)                                 # still on its way, ask again
        elif method == "pipe":
            entry = pickle.loads(self.message_pipes[pid][0].recv_bytes())
        else:
            block, size = self.message_shm[pid].popleft()
            entry = pickle.loads(bytes(block.buf[:size]))
            self.free_block(block)
        order.popleft()
        return ok(entry)

    def shm_write(self, name, data):
        if not name:
            return fail("name is required")
        raw = str(data).encode()
        try:
            with self.shm_lock:
                block = self.shm_blocks.get(name)
                if block is None or block.size < len(raw):
                    if block is not None:           # too small -> replace it
                        self.free_block(block)
                    block = shared_memory.SharedMemory(create=True, size=max(len(raw), 1))
                    self.shm_blocks[name] = block
                block.buf[:len(raw)] = raw
                self.shm_sizes[name] = len(raw)
        except Exception as e:
            return fail("shm_write failed: %s" % e)
        self.add_log("-", name, "shm", data)
        return ok({"name": name})

    def shm_read(self, name):
        block = self.shm_blocks.get(name)
        if block is None:
            return fail("no shared memory called %s" % name)
        try:
            with self.shm_lock:
                text = bytes(block.buf[:self.shm_sizes[name]]).decode()
        except Exception as e:
            return fail("shm_read failed: %s" % e)
        self.add_log(name, "-", "shm", text)
        return ok(text)

    def pipe_send(self, message):
        if self.child is None or not self.child.is_alive():
            return fail("pipe child process is not running")
        if not is_pickleable(message):
            return fail("message is not pickleable")
        try:
            self.parent_conn.send(message)
            if not self.parent_conn.poll(2):
                return fail("no reply from the child process")
            reply = self.parent_conn.recv()
        except Exception as e:
            return fail("pipe_send failed: %s" % e)
        self.add_log("parent", "child", "pipe", message)
        return ok(reply)

    def message_log(self):
        return ok(self.log_entries[-LOG_SIZE:])

    # ----- AI: which method for this message? -----
    def pick_method(self, sender, receiver, size):
        """Ask ai/ipc_model.py, with the size of the message and how often this pair sends."""
        now = time.time()
        recent = [t for t in self.sent_at.get((sender, receiver), []) if now - t < 1] + [now]
        self.sent_at[sender, receiver] = recent
        try:
            from ai import ipc_model
            method = ipc_model.predict([size, len(recent)])     # len(recent) = messages per second
        except Exception as e:              # the AI is a bonus: never break the service
            self.log.warning("AI prediction failed (%s), using the queue", e)
            return "queue"
        if method == "pipe":
            unread = sum(n for used, n in self.order.get(receiver, []) if used == "pipe")
            if unread + size > PIPE_LIMIT:
                self.log.info("AI picked the pipe, but it is almost full: using the queue")
                return "queue"
            if receiver not in self.message_pipes:
                self.message_pipes[receiver] = multiprocessing.Pipe(duplex=False)
        self.log.info("AI picked %s for %d bytes, %d messages per second", method, size, len(recent))
        return method

    # ----- small helpers -----
    def add_log(self, sender, receiver, method, content):
        self.log_entries.append({"from": sender, "to": receiver, "method": method,
                                 "content": content, "time": time.strftime("%H:%M:%S")})
        text = str(content)
        self.log.info("%s: %s -> %s: %s", method, sender, receiver, text if len(text) <= 80 else text[:80] + "...")

    def free_block(self, block):
        """Close and delete one shared memory block (safe to call twice)."""
        try:
            block.close()
            block.unlink()
        except Exception:
            pass    # Windows frees it on close; Linux may say it is already gone
