"""Shared PCB (Process Control Block).

Written on day one; nobody changes it without telling the team.
"""
from dataclasses import dataclass, field


class State:
    """Allowed values for Process.state."""
    NEW = "NEW"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING = "WAITING"
    TERMINATED = "TERMINATED"

    ALL = (NEW, READY, RUNNING, WAITING, TERMINATED)


@dataclass
class Process:
    pid: int
    name: str
    arrival_time: int = 0
    burst_time: int = 0
    priority: int = 0
    memory_needed: int = 0      # KB
    state: str = "NEW"          # NEW, READY, RUNNING, WAITING, TERMINATED
    waiting_time: int = 0
    turnaround_time: int = 0
    history: list = field(default_factory=list)  # free for notes, not used now

    def to_dict(self):
        """Plain dict for the GUI / CLI (ps)."""
        return {
            "pid": self.pid,
            "name": self.name,
            "arrival_time": self.arrival_time,
            "burst_time": self.burst_time,
            "priority": self.priority,
            "memory_needed": self.memory_needed,
            "state": self.state,
            "waiting_time": self.waiting_time,
            "turnaround_time": self.turnaround_time,
        }
