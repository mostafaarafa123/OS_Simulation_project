"""The parent class of every service.

Every system call returns a dict: {"ok": True, "data": ...} or
{"ok": False, "error": "..."}. Use ok() and fail() to make them.
"""
from kernel.logger import get_logger


def ok(data=None):
    return {"ok": True, "data": data}


def fail(error):
    return {"ok": False, "error": str(error)}


class Service:
    name = "base"
    has_ai = False      # True only in the services that have an AI module (scheduler and ipc)

    def __init__(self, kernel):
        self.kernel = kernel
        self.log = get_logger(self.name)
        self.ai_enabled = False
        # call name -> method. Each service fills this in its __init__
        # with the names in kernel/syscalls.py.
        self.calls = {}

    def start(self):
        """Called by kernel.boot(). Start worker threads here if you need them."""

    def stop(self):
        """Called by kernel.shutdown(). Stop your worker threads here."""

    def process_ended(self, pid):
        """Called by the kernel when a process becomes TERMINATED. Free what it still holds here."""

    def handle(self, call, **args):
        """Every system call comes here and goes to the method in self.calls."""
        if call == "set_ai":
            on = bool(args.get("on", True))
            if on and not self.has_ai:
                return fail(f"{self.name} has no AI module")
            self.ai_enabled = on
            self.log.info("AI %s", "on" if self.ai_enabled else "off")
            return ok({"ai_enabled": self.ai_enabled})
        if call == "ai_compare":
            return self.ai_compare() if self.has_ai else fail(f"{self.name} has no AI module")
        if call not in self.calls:
            return fail(f"unknown call {call} for service {self.name}")
        result = self.calls[call](**args)
        if isinstance(result, dict) and "ok" in result:
            return result
        return ok(result)          # a method may also return plain data

    def ai_compare(self):
        """A service with has_ai = True overrides this: same work with AI off and on, for the GUI chart.
        Return ok({"metric": "avg waiting time", "off": 6.5, "on": 4.2})."""
        raise NotImplementedError("ai_compare")

    def status(self):
        """The dashboard shows this dict."""
        base = {"service": self.name}
        if self.has_ai:
            base["ai_enabled"] = self.ai_enabled
        return base
