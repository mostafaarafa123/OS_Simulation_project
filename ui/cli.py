"""Mostafa Tayel - CLI console.

Built on Python's cmd module: every method called do_xxx becomes the command xxx,
and its docstring is the help text. Every command only calls kernel.syscall(...).

    python main.py --cli        (real services)
    python -m ui.demo --cli     (fake data)

AI: if a line is not a known command, the AI model (ai/cli_model.py) guesses
which command was meant ("show me the processes" -> ps). Turn it on/off with
`ai cli on` / `ai cli off`. With the AI off you still get "did you mean ...?".
"""
import cmd
import difflib
import shlex

from ui.common import ALGORITHMS, format_response, gantt_items, memory_blocks, parse_args, show_data, text_table


class OSShell(cmd.Cmd):
    intro = "OS Simulation CLI. Type help to list commands. Plain English works too (AI)."
    prompt = "os> "

    def __init__(self, kernel, ai=True, **kw):
        super().__init__(**kw)
        self.kernel = kernel
        self.ai_enabled = ai
        self.guessing = False   # True while we run a command that the AI guessed
        self.last = None    # last response (used by the tests)

    # ---------- helpers ----------
    def out(self, text=""):
        self.stdout.write(str(text) + "\n")

    def ask(self, service, call, **args):
        """Do a system call. Returns True if it worked, otherwise prints the error."""
        self.last = self.kernel.syscall(service, call, **args)
        if not self.last["ok"]:
            self.out("ERROR: " + str(self.last["error"]))
            return False
        return True

    def ask_and_show(self, service, call, empty="(nothing)", **args):
        """Do a system call and print the answer as a table / text."""
        if self.ask(service, call, **args):
            data = self.last["data"]
            self.out(empty if data in (None, [], {}, "") else show_data(data))

    def words(self, line, needed, usage):
        """Split the line into words (quotes keep spaces) and check there are enough."""
        parts = shlex.split(line)
        if len(parts) < needed:
            raise ValueError("usage: " + usage)
        return parts

    def onecmd(self, line):
        # a missing argument or a bad number must never crash the console
        try:
            return super().onecmd(line)
        except ValueError as e:
            command = self.sentence_to_command(line)
            if command is None:
                text = str(e)
                if "invalid literal" in text:       # int("abc")
                    text = "expected a number, got " + text.rsplit(": ", 1)[1]
                self.out(f"ERROR: {text}")
                return None
            self.guessing = True
            try:
                return self.onecmd(command)
            finally:
                self.guessing = False

    def sentence_to_command(self, line):
        """Some sentences start with a real command ('run round robin with quantum 3',
        'kill process 3'). If the command could not read the line, let the AI try."""
        if not self.ai_enabled or self.guessing or len(line.split()) < 3:
            return None
        from ai.cli_model import guess
        command, confidence = guess(line)
        if command is None or confidence < 0.5 or command.split()[0] != line.split()[0].lower():
            return None
        self.out(f"AI: understood as `{command}` ({confidence:.0%} sure)")
        return command

    def emptyline(self):
        pass

    # ---------- developer commands ----------
    def do_sys(self, line):
        """sys <service> <call> key=value ...   raw system call, e.g. sys memory allocate pid=1 size=200"""
        parts = self.words(line, 2, "sys <service> <call> key=value ...")
        self.last = self.kernel.syscall(parts[0], parts[1], **parse_args(parts[2:]))
        self.out(format_response(self.last))

    def do_status(self, line):
        """status   status of every service"""
        for name, st in self.kernel.status().items():
            self.out(f"{name:10} {st}")

    # ---------- CPU scheduling ----------
    def do_ps(self, line):
        """ps   list all processes"""
        res = self.kernel.syscall("scheduler", "list_processes")
        # if the scheduler is not ready yet, use the kernel's process table
        procs = res["data"] if res["ok"] else self.kernel.list_processes()
        columns = ["pid", "name", "state", "arrival_time", "burst_time", "priority", "memory_needed"]
        rows = [[p[c] for c in columns] for p in procs]
        self.out(text_table(columns, rows) if rows else "(no processes)")

    def do_new(self, line):
        """new <name> <burst> [priority] [arrival] [memory]   create a process, e.g. new editor 5 2"""
        p = self.words(line, 2, "new <name> <burst> [priority] [arrival] [memory]")
        n = [int(x) for x in p[1:]] + [0, 0, 0]
        if self.ask("scheduler", "create_process", name=p[0], burst_time=n[0], priority=n[1],
                    arrival_time=n[2], memory_needed=n[3]):
            self.out(f"created process {p[0]}: {self.last['data']}")

    def do_run(self, line):
        """run [algorithm] [quantum]   run the scheduler, e.g. run RR 2  (SJF SRTF RR)"""
        p = shlex.split(line)
        algo = p[0].upper() if p else "SRTF"
        if algo not in ALGORITHMS:
            raise ValueError(f"unknown algorithm {algo}, choose one of {' '.join(ALGORITHMS)}")
        quantum = int(p[1]) if len(p) > 1 else 2
        if not self.ask("scheduler", "run", algorithm=algo, quantum=quantum):
            return
        data = self.last["data"]
        self.out(algo + " gantt chart:")
        self.out(gantt_text(gantt_items(data)))
        self.out(show_data(data["processes"]))
        self.out(f"avg_waiting: {data['avg_waiting']}   avg_turnaround: {data['avg_turnaround']}")

    def do_compare(self, line):
        """compare [quantum]   compare all scheduling algorithms on the same processes"""
        quantum = int(line) if line.strip() else 2
        if self.ask("scheduler", "compare", quantum=quantum):
            data = self.last["data"]    # {"SJF": {"avg_waiting": .., "avg_turnaround": ..}, ...}
            metrics = list(next(iter(data.values())))
            rows = [[algo] + [values.get(m) for m in metrics] for algo, values in data.items()]
            self.out(text_table(["algorithm"] + metrics, rows))

    def do_kill(self, line):
        """kill <pid>   terminate a process"""
        pid = int(self.words(line, 1, "kill <pid>")[0])
        if self.ask("scheduler", "kill", pid=pid):
            self.out(f"killed process {pid}")

    # ---------- memory ----------
    def do_mem(self, line):
        """mem   show the memory map"""
        if self.ask("memory", "memory_map"):
            self.out(memory_text(memory_blocks(self.last["data"])))

    def do_memstats(self, line):
        """memstats   used / free memory and fragmentation"""
        self.ask_and_show("memory", "stats")

    def do_alloc(self, line):
        """alloc <pid> <size> [first|best|worst]   allocate memory (KB) to a process"""
        p = self.words(line, 2, "alloc <pid> <size> [first|best|worst]")
        args = {"pid": int(p[0]), "size": int(p[1])}
        if len(p) > 2:
            args["strategy"] = p[2]
        if self.ask("memory", "allocate", **args):
            self.out(f"allocated {args['size']} KB to pid {args['pid']}")

    def do_free(self, line):
        """free <pid>   free the memory of a process"""
        pid = int(self.words(line, 1, "free <pid>")[0])
        if self.ask("memory", "free", pid=pid):
            self.out(f"freed memory of pid {pid}")

    # ---------- files ----------
    def do_ls(self, line):
        """ls [path]   list a folder"""
        if self.ask("files", "ls", path=line.strip() or "."):
            entries = self.last["data"]
            if not entries:
                self.out("(empty folder)")
            for e in entries:
                name = e["name"] + ("/" if e["type"] == "dir" else "")
                self.out(f"{name:30} {e.get('size', '')}")

    def do_cat(self, line):
        """cat <path>   print a file"""
        if self.ask("files", "read", path=self.words(line, 1, "cat <path>")[0]):
            self.out(self.last["data"])

    def do_touch(self, line):
        """touch <path> [content]   create a file"""
        p = self.words(line, 1, "touch <path> [content]")
        if self.ask("files", "create", path=p[0], content=" ".join(p[1:])):
            self.out(f"created file {p[0]}")

    def do_write(self, line):
        """write <path> <text>   overwrite a file"""
        p = self.words(line, 2, "write <path> <text>")
        if self.ask("files", "write", path=p[0], content=" ".join(p[1:])):
            self.out(f"wrote {p[0]}")

    def do_append(self, line):
        """append <path> <text>   add text to the end of a file"""
        p = self.words(line, 2, "append <path> <text>")
        if self.ask("files", "write", path=p[0], content=" ".join(p[1:]), append=True):
            self.out(f"appended to {p[0]}")

    def do_mkdir(self, line):
        """mkdir <path>   create a folder"""
        path = self.words(line, 1, "mkdir <path>")[0]
        if self.ask("files", "mkdir", path=path):
            self.out(f"created folder {path}")

    def do_rm(self, line):
        """rm <path>   delete a file or folder"""
        path = self.words(line, 1, "rm <path>")[0]
        if self.ask("files", "delete", path=path):
            self.out(f"deleted {path}")

    def do_mv(self, line):
        """mv <src> <dst>   move a file or folder"""
        p = self.words(line, 2, "mv <src> <dst>")
        if self.ask("files", "move", src=p[0], dst=p[1]):
            self.out(f"moved {p[0]} -> {p[1]}")

    def do_cp(self, line):
        """cp <src> <dst>   copy a file"""
        p = self.words(line, 2, "cp <src> <dst>")
        if self.ask("files", "copy", src=p[0], dst=p[1]):
            self.out(f"copied {p[0]} -> {p[1]}")

    def do_rename(self, line):
        """rename <path> <new_name>   rename a file or folder"""
        p = self.words(line, 2, "rename <path> <new_name>")
        if self.ask("files", "rename", path=p[0], new_name=p[1]):
            self.out(f"renamed {p[0]} -> {p[1]}")

    def do_info(self, line):
        """info <path>   size and dates of a file"""
        self.ask_and_show("files", "info", path=self.words(line, 1, "info <path>")[0])

    # ---------- IPC ----------
    def do_send(self, line):
        """send <from_pid> <to_pid> <message>   send a message"""
        p = self.words(line, 3, "send <from_pid> <to_pid> <message>")
        if self.ask("ipc", "send", sender=int(p[0]), receiver=int(p[1]), message=" ".join(p[2:])):
            method = self.last["data"].get("method", "queue")
            self.out(f"sent to pid {p[1]}" + (f" ({method})" if method != "queue" else ""))

    def do_recv(self, line):
        """recv <pid>   receive the next message of a process"""
        if self.ask("ipc", "receive", pid=int(self.words(line, 1, "recv <pid>")[0])):
            msg = self.last["data"]
            self.out("(no messages)" if msg is None else f"from {msg['from']}: {msg['content']}")

    def do_shm(self, line):
        """shm write <name> <data> | shm read <name>   shared memory"""
        p = self.words(line, 2, "shm write <name> <data> | shm read <name>")
        if p[0] == "write" and len(p) > 2:
            if self.ask("ipc", "shm_write", name=p[1], data=" ".join(p[2:])):
                self.out(f"wrote shared memory {p[1]}")
        elif p[0] == "read":
            self.ask_and_show("ipc", "shm_read", name=p[1])
        else:
            raise ValueError("usage: shm write <name> <data> | shm read <name>")

    def do_pipe(self, line):
        """pipe <message>   send a message through a pipe and show the reply"""
        self.ask_and_show("ipc", "pipe_send", message=" ".join(self.words(line, 1, "pipe <message>")))

    def do_msgs(self, line):
        """msgs   IPC message log"""
        self.ask_and_show("ipc", "message_log", empty="(no messages yet)")

    # ---------- I/O ----------
    def do_io(self, line):
        """io <pid> <printer|disk|keyboard> [duration]   request a device"""
        p = self.words(line, 2, "io <pid> <device> [duration]")
        duration = float(p[2]) if len(p) > 2 else 1.0
        if self.ask("io", "request_io", pid=int(p[0]), device=p[1], duration=duration):
            self.out(f"pid {p[0]} queued on {p[1]}")

    def do_devices(self, line):
        """devices   busy/free and queue of every device"""
        if self.ask("io", "device_status"):
            rows = [[name, "BUSY" if d["busy"] else "free", d.get("current") or "-", d.get("queue", [])]
                    for name, d in self.last["data"].items()]
            self.out(text_table(["device", "state", "serving", "queue"], rows))

    def do_iolog(self, line):
        """iolog   I/O requests with their wait time"""
        self.ask_and_show("io", "io_log", empty="(no I/O requests yet)")

    # ---------- synchronization ----------
    def do_demo(self, line):
        """demo <name>   race | race_locked | producer_consumer | readers_writers | deadlock | deadlock_prevented"""
        if self.ask("sync", "run_demo", name=self.words(line, 1, "demo <name>")[0]):
            data = self.last["data"]
            for step in data.get("steps", []):
                self.out("  " + str(step))
            self.out(f"result: {data.get('result')}")

    def do_lock(self, line):
        """lock <resource> <pid>   acquire a resource"""
        p = self.words(line, 2, "lock <resource> <pid>")
        self.ask_and_show("sync", "acquire", resource=p[0], pid=int(p[1]))

    def do_unlock(self, line):
        """unlock <resource> <pid>   release a resource"""
        p = self.words(line, 2, "unlock <resource> <pid>")
        self.ask_and_show("sync", "release", resource=p[0], pid=int(p[1]))

    def do_locks(self, line):
        """locks   who holds / waits for each resource"""
        self.ask_and_show("sync", "status")

    # ---------- AI ----------
    def do_ai(self, line):
        """ai <service|cli> on|off   turn an AI module on or off, e.g. ai scheduler on"""
        p = self.words(line, 2, "ai <service|cli> on|off")
        if p[1] not in ("on", "off"):
            raise ValueError("usage: ai <service|cli> on|off")
        if p[0] == "cli":
            self.ai_enabled = p[1] == "on"
        elif not self.ask(p[0], "set_ai", on=p[1] == "on"):
            return
        self.out(f"{p[0]} AI {p[1]}")

    def do_aicompare(self, line):
        """aicompare <service|cli>   AI off vs AI on numbers"""
        name = self.words(line, 1, "aicompare <service|cli>")[0]
        if name == "cli":
            from ai.cli_model import compare
            data = compare()
        elif self.ask(name, "ai_compare"):
            data = self.last["data"]
        else:
            return
        self.out(f"{data['metric']}:  AI off = {data['off']}   AI on = {data['on']}")

    # ---------- other ----------
    def do_exit(self, line):
        """exit   quit"""
        return True

    do_EOF = do_exit    # Ctrl+Z / end of input also quits

    def default(self, line):
        """Called for unknown commands: let the AI guess, or suggest a close command name."""
        if self.ai_enabled:
            from ai.cli_model import guess
            command, confidence = guess(line)
            if command:   # always a real command, so this cannot loop
                self.out(f"AI: understood as `{command}` ({confidence:.0%} sure)")
                return self.onecmd(command)
        word = line.split()[0]
        names = [n[3:] for n in self.get_names() if n.startswith("do_")]
        close = difflib.get_close_matches(word, names, n=3)
        hint = " Did you mean: " + ", ".join(close) + "?" if close else " (type help)"
        self.out(f"unknown command: {word}.{hint}")


def gantt_text(gantt):
    """[(pid, start, end), ...] -> '| P1 | P2 |' and the times under it."""
    top = "|"
    bottom = str(gantt[0][1])
    for pid, start, end in gantt:
        box = f" P{pid} "
        top += box + "|"
        bottom += str(end).rjust(len(box) + 1)
    return top + "\n" + bottom


def memory_text(blocks, width=50):
    """[(start, size, pid), ...] -> a bar like [1111....333] and a table."""
    total = sum(size for _, size, _ in blocks) or 1
    bar = ""
    for start, size, pid in blocks:
        char = "." if pid is None else str(pid)[-1]
        bar += char * max(1, round(width * size / total))
    rows = [[start, size, "free" if pid is None else pid] for start, size, pid in blocks]
    return "[" + bar + "]\n" + text_table(["start", "size", "pid"], rows)


def run_cli(kernel):
    OSShell(kernel).cmdloop()
