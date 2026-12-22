"""List of available system calls.

Write the names of the system calls you add here, so the GUI owner knows how
to call them:  kernel.syscall(<service>, <call>, **args)
"""

# Handled by Service.handle for every service. Only scheduler and ipc have an AI module;
# the others answer "has no AI module".
COMMON_CALLS = {
    "set_ai": "on: bool -> turn the service's AI module on/off",
    "ai_compare": "-> {metric, off, on}: the same work with AI off and on (for the GUI chart)",
}

SYSCALLS = {
    # Johnny Emad - CPU Scheduling + AI
    "scheduler": {
        "create_process": "name, burst_time, priority=0, arrival_time=0, memory_needed=0 -> pid",
        "run": "algorithm ('SJF'|'SRTF'|'RR'), quantum=2 -> gantt + stats",
        "kill": "pid",
        "list_processes": "-> list of PCB dicts",
        "compare": "-> comparison table of all algorithms on the same workload",
    },
    # Hamza Ahmed - Process Synchronization
    "sync": {
        "run_demo": "name ('race'|'race_locked'|'producer_consumer'|'readers_writers'|'deadlock'|'deadlock_prevented')",
        "acquire": "resource, pid",
        "release": "resource, pid",
        "status": "-> locks held / waited on",
    },
    # Ibrahim Desouky - IPC
    "ipc": {
        "send": "sender, receiver, message",
        "receive": "pid -> message or None",
        "shm_write": "name, data",
        "shm_read": "name -> data",
        "pipe_send": "message -> echoed reply from the other process",
        "message_log": "-> list of {from, to, method, content, time}",
    },
    # Abdallah Ahmed - Memory Management
    "memory": {
        "allocate": "pid, size, strategy=None ('first'|'best'|'worst')",
        "free": "pid",
        "memory_map": "-> list of (start, size, pid)",
        "stats": "-> used, free, external fragmentation",
    },
    # Abdallah Hesham - File Management
    "files": {
        "create": "path, content=''",
        "read": "path -> content",
        "write": "path, content, append=False",
        "rename": "path, new_name",
        "copy": "src, dst",
        "move": "src, dst",
        "delete": "path",
        "mkdir": "path",
        "ls": "path='.' -> entries",
        "info": "path -> size, created, modified",
    },
    # Ali Saed - I/O Management
    "io": {
        "request_io": "pid, device ('printer'|'disk'|'keyboard'), duration",
        "device_status": "-> busy/free + queue per device",
        "io_log": "-> list of requests with wait time",
    },
}


def calls_for(service):
    return list(SYSCALLS.get(service, {})) + list(COMMON_CALLS)
