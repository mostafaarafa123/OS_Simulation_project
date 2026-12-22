"""Tests for the CPU Scheduling + AI service (Johnny Emad)."""
import unittest
from unittest import mock

from kernel import Kernel
from kernel.syscalls import SYSCALLS
from services.scheduler import Scheduler


class TestScheduler(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel()
        self.service = Scheduler(self.kernel)
        self.kernel.register(self.service)

    def test_every_registered_syscall_is_wired(self):
        self.assertEqual(set(self.service.calls), set(SYSCALLS["scheduler"]))

    def test_unknown_call_returns_error(self):
        res = self.kernel.syscall("scheduler", "no_such_call")
        self.assertFalse(res["ok"])

    def add(self, *procs):
        """procs: (burst, arrival, priority)"""
        for i, (burst, arrival, prio) in enumerate(procs, 1):
            self.assertTrue(self.kernel.syscall("scheduler", "create_process", name=f"P{i}",
                                                burst_time=burst, arrival_time=arrival, priority=prio)["ok"])

    def run_algo(self, algorithm, quantum=2):
        res = self.kernel.syscall("scheduler", "run", algorithm=algorithm, quantum=quantum)
        self.assertTrue(res["ok"], res)
        return res["data"]

    def test_srtf_textbook(self):
        self.add((8, 0, 0), (4, 1, 0), (9, 2, 0), (5, 3, 0))
        data = self.run_algo("SRTF")
        self.assertEqual(data["avg_waiting"], 6.5)
        self.assertEqual(data["avg_turnaround"], 13.0)
        self.assertEqual([(g["pid"], g["start"], g["end"]) for g in data["gantt"]],
                         [(1, 0, 1), (2, 1, 5), (4, 5, 10), (1, 10, 17), (3, 17, 26)])

    def test_round_robin_textbook(self):
        self.add((24, 0, 0), (3, 0, 0), (3, 0, 0))
        data = self.run_algo("RR", quantum=4)
        self.assertEqual(data["avg_waiting"], 5.67)
        self.assertEqual(data["gantt"][-1], {"pid": 1, "start": 10, "end": 30})   # slices merged

    def test_round_robin_new_arrival_goes_before_preempted(self):
        self.add((4, 0, 0), (2, 1, 0))
        data = self.run_algo("RR", quantum=2)
        self.assertEqual([g["pid"] for g in data["gantt"]], [1, 2, 1])

    def test_sjf_textbook(self):
        self.add((6, 0, 0), (8, 0, 0), (7, 0, 0), (3, 0, 0))
        data = self.run_algo("SJF")
        self.assertEqual(data["avg_waiting"], 7.0)
        self.assertEqual([g["pid"] for g in data["gantt"]], [4, 1, 3, 2])

    def test_sjf_never_stops_a_running_process(self):
        self.add((5, 0, 0), (2, 1, 0))
        data = self.run_algo("SJF")
        self.assertEqual([(g["pid"], g["start"], g["end"]) for g in data["gantt"]], [(1, 0, 5), (2, 5, 7)])

    def test_idle_cpu_jumps_to_next_arrival(self):
        self.add((2, 5, 0))
        data = self.run_algo("SRTF")
        self.assertEqual(data["gantt"], [{"pid": 1, "start": 5, "end": 7}])
        self.assertEqual(data["avg_waiting"], 0)

    def test_run_terminates_processes(self):
        self.add((3, 0, 0))
        self.run_algo("SJF")
        self.assertEqual(self.kernel.get_process(1).state, "TERMINATED")
        self.assertFalse(self.kernel.syscall("scheduler", "run", algorithm="SJF")["ok"])

    def test_compare_does_not_change_processes(self):
        self.add((8, 0, 2), (4, 1, 1), (9, 2, 3))
        res = self.kernel.syscall("scheduler", "compare", quantum=2)
        self.assertTrue(res["ok"])
        self.assertEqual(list(res["data"]), ["SJF", "SRTF", "RR"])
        self.assertTrue(all(p["state"] == "READY" for p in self.kernel.list_processes()))

    def test_kill_removes_from_ready_queue(self):
        self.add((3, 0, 0), (4, 0, 0))
        self.assertTrue(self.kernel.syscall("scheduler", "kill", pid=1)["ok"])
        self.assertEqual([r["pid"] for r in self.run_algo("SJF")["processes"]], [2])
        self.assertFalse(self.kernel.syscall("scheduler", "kill", pid=99)["ok"])

    def test_bad_input(self):
        self.assertFalse(self.kernel.syscall("scheduler", "create_process", name="x", burst_time=0)["ok"])
        self.add((3, 0, 0))
        self.assertFalse(self.kernel.syscall("scheduler", "run", algorithm="NOPE")["ok"])
        self.assertFalse(self.kernel.syscall("scheduler", "run", algorithm="FCFS")["ok"])     # removed
        self.assertFalse(self.kernel.syscall("scheduler", "run", algorithm="RR", quantum=0)["ok"])

    # ----- AI -----
    BURSTS = ((8, 0, 0), (4, 1, 0), (9, 2, 0), (5, 3, 0))

    def test_ai_learns_from_past_runs(self):
        self.kernel.syscall("scheduler", "set_ai", on=True)
        for expected in (8.75, 7.75):       # knows nothing: arrival order. Second time: the SJF order
            self.add(*self.BURSTS)
            self.assertEqual(self.run_algo("SJF")["avg_waiting"], expected)

    def test_ai_shows_its_guess_and_never_changes_the_real_burst(self):
        self.add(*self.BURSTS)
        self.assertNotIn("predicted_burst", self.run_algo("SJF")["processes"][0])       # AI off
        self.kernel.syscall("scheduler", "set_ai", on=True)
        for algorithm in ("SJF", "SRTF"):
            self.add(*self.BURSTS)
            data = self.run_algo(algorithm)
            for row in data["processes"]:
                self.assertAlmostEqual(row["predicted_burst"], row["burst_time"], delta=2)
                ran = sum(g["end"] - g["start"] for g in data["gantt"] if g["pid"] == row["pid"])
                self.assertEqual(ran, row["burst_time"])
        self.add(*self.BURSTS)
        self.assertNotIn("predicted_burst", self.run_algo("RR")["processes"][0])        # RR needs no burst

    def test_srtf_with_a_wrong_guess_still_finishes_everything(self):
        self.service.history = {"P1": [2, 2, 2], "P2": [30, 30, 30]}
        self.kernel.syscall("scheduler", "set_ai", on=True)
        self.add((20, 0, 0), (1, 1, 0))
        data = self.run_algo("SRTF")
        self.assertEqual([(g["pid"], g["start"], g["end"]) for g in data["gantt"]], [(1, 0, 20), (2, 20, 21)])

    def test_scheduler_works_without_a_model(self):
        self.service.history = {"P1": [9, 9], "P2": [2, 2]}
        self.kernel.syscall("scheduler", "set_ai", on=True)
        self.add((9, 0, 0), (2, 0, 0))
        with mock.patch("ai.burst_predictor.get_model", side_effect=ImportError("no sklearn")):
            self.assertEqual([g["pid"] for g in self.run_algo("SJF")["gantt"]], [2, 1])

    def test_ai_compare_is_better_and_stays_the_same(self):
        data = self.kernel.syscall("scheduler", "ai_compare")["data"]
        self.assertLess(data["on"], data["off"])
        self.assertEqual(data, self.kernel.syscall("scheduler", "ai_compare")["data"])

    def test_history_keeps_only_the_newest_bursts(self):
        for burst in range(1, 16):
            self.add((burst, 0, 0))
            self.run_algo("SJF")
        self.assertEqual(self.service.history["P1"], list(range(6, 16)))


if __name__ == "__main__":
    unittest.main()
