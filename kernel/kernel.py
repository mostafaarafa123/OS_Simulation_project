"""The kernel: registers services and dispatches system calls.

The GUI and CLI only talk to the kernel, never to a service directly:

    kernel.syscall("memory", "allocate", pid=3, size=200)

Every error is caught, so the system never crashes.
"""
import threading

from kernel.logger import get_logger
from kernel.process import Process, State

log = get_logger("kernel")


class Kernel:
    def __init__(self):
        self.services = {}              # name -> service
        self.processes = {}             # pid -> Process (the shared process table)
        self.lock = threading.RLock()   # services use threads, so protect the process table
        self.next_pid = 1

    # ----- services -----
    def register(self, service):
        self.services[service.name] = service
        log.info("registered service %s", service.name)

    def boot(self):
        for service in self.services.values():
            service.start()
        log.info("kernel booted with %d services", len(self.services))

    def shutdown(self):
        for service in self.services.values():
            service.stop()
        log.info("kernel shut down")

    def syscall(self, service_name, call, **args):
        if service_name not in self.services:
            return {"ok": False, "error": f"unknown service {service_name}"}
        try:
            return self.services[service_name].handle(call, **args)
        except NotImplementedError as e:
            msg = f"{service_name}.{call} is not implemented yet ({e})"
            log.warning(msg)
            return {"ok": False, "error": msg}
        except TypeError as e:          # usually a wrong or missing argument
            log.error("%s.%s: %s", service_name, call, e)
            return {"ok": False, "error": f"bad arguments for {service_name}.{call}: {e}"}
        except Exception as e:
            log.error("%s.%s: %s", service_name, call, e)
            return {"ok": False, "error": str(e)}

    def status(self):
        """For the dashboard: the status() dict of every service."""
        result = {}
        for name, service in self.services.items():
            try:
                result[name] = service.status()
            except Exception as e:      # one broken service must not stop the dashboard
                log.error("%s.status: %s", name, e)
                result[name] = {"service": name, "error": str(e)}
        return result

    # ----- shared process table (used by scheduler, memory, io, ...) -----
    def add_process(self, name, **fields):
        """Create a PCB in state NEW and put it in the process table."""
        with self.lock:
            p = Process(pid=self.next_pid, name=name, **fields)
            self.next_pid += 1
            self.processes[p.pid] = p
        log.info("created process %d (%s)", p.pid, name)
        return p

    def get_process(self, pid):
        if pid not in self.processes:
            raise KeyError(f"no process with pid {pid}")
        return self.processes[pid]

    def set_state(self, pid, state):
        """Change a process state, e.g. I/O moves it to WAITING and back to READY."""
        if state not in State.ALL:
            raise ValueError(f"invalid state {state}")
        with self.lock:
            p = self.get_process(pid)
            old = p.state
            p.state = state
        log.info("pid %d: %s -> %s", pid, old, state)
        if state == State.TERMINATED and old != State.TERMINATED:
            self.tell_services_ended(pid)
        return p

    def tell_services_ended(self, pid):
        """Every service cleans up after a finished process (locks, I/O requests, memory).
        Called without self.lock, because services have their own locks."""
        for service in list(self.services.values()):
            try:
                service.process_ended(pid)
            except Exception as e:
                log.error("%s.process_ended(%s): %s", service.name, pid, e)

    def is_terminated(self, pid):
        """True for a finished process. A pid that is not in the table gives False."""
        p = self.processes.get(pid)
        return p is not None and p.state == State.TERMINATED

    def remove_process(self, pid):
        with self.lock:
            return self.processes.pop(pid, None)

    def list_processes(self):
        with self.lock:
            return [p.to_dict() for p in self.processes.values()]
