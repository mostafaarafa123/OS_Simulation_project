"""Run the CPU Scheduling + AI service on its own, without the GUI (Johnny Emad).

    python -m services.scheduler.demo        (from the project root)
"""
import os
import sys

# so the file also runs with VS Code's Run button, not only with python -m
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from kernel import Kernel, get_logger
from services.scheduler import Scheduler

log = get_logger("demo.scheduler")


def main():
    kernel = Kernel()
    kernel.register(Scheduler(kernel))
    kernel.boot()
    try:
        # (name, burst, priority, arrival)
        workload = [("P1", 8, 3, 0), ("P2", 4, 1, 1), ("P3", 9, 4, 2), ("P4", 5, 2, 3)]

        def create_all():
            for name, burst, prio, arrival in workload:
                kernel.syscall("scheduler", "create_process", name=name, burst_time=burst,
                               priority=prio, arrival_time=arrival)

        create_all()
        log.info("list_processes -> %s", kernel.syscall("scheduler", "list_processes"))
        log.info("compare -> %s", kernel.syscall("scheduler", "compare", quantum=2))
        for algorithm in ["SJF", "SRTF", "RR"]:
            res = kernel.syscall("scheduler", "run", algorithm=algorithm, quantum=2)["data"]
            log.info("%s gantt -> %s", algorithm, [(g["pid"], g["start"], g["end"]) for g in res["gantt"]])
            log.info("%s avg waiting %s, avg turnaround %s",
                     algorithm, res["avg_waiting"], res["avg_turnaround"])
            create_all()            # run() terminates the processes, so make a fresh copy
        # AI on: SJF does not know the bursts, it predicts them from the runs above (same names)
        kernel.syscall("scheduler", "set_ai", on=True)
        res = kernel.syscall("scheduler", "run", algorithm="SJF")["data"]
        log.info("SJF with AI: predicted -> %s", {p["name"]: p["predicted_burst"] for p in res["processes"]})
        log.info("SJF with AI: avg waiting %s", res["avg_waiting"])
        log.info("AI compare -> %s", kernel.syscall("scheduler", "ai_compare"))
        create_all()
        log.info("kill -> %s", kernel.syscall("scheduler", "kill", pid=1))
    finally:
        kernel.shutdown()


if __name__ == "__main__":
    main()
