# OS Simulation

A small kernel in the middle connects everything. Each service lives in its own
folder and each member owns exactly one folder, so nobody edits someone else's files.

**Team members: start with [docs/PROJECT_EXPLAINED.md](docs/PROJECT_EXPLAINED.md)**. It explains how the
project works and what each member must understand about their own part.

## Run

```bash
pip install -r requirements.txt
python main.py            # GUI
python main.py --cli      # CLI console
python -m services.memory.demo     # run one service on its own (same for every service)
python -m unittest discover tests  # all tests
```

Run every command from this folder (the project root).

## Structure

```
os-simulation/
├── main.py                 # entry point: starts the kernel and the GUI
├── kernel/                 # SHARED - tell the team before changing anything here
│   ├── kernel.py           # registers services, dispatches system calls, process table
│   ├── process.py          # shared PCB class (Process) + State constants
│   ├── service.py          # Service base class + ok()/fail() response helpers
│   ├── syscalls.py         # list of available system calls
│   └── logger.py           # shared logging (+ log_queue for the GUI)
├── services/
│   ├── __init__.py         # ALL_SERVICES + register_all(kernel)
│   ├── scheduler/          # Johnny Emad: CPU Scheduling
│   ├── sync/               # Hamza Ahmed: Process Synchronization (+ SharedResource)
│   ├── ipc/                # Ibrahim Desouky: IPC
│   ├── memory/             # Abdallah Ahmed: Memory Management
│   ├── files/              # Abdallah Hesham: File Management (everything inside sim_disk/)
│   └── io/                 # Ali Saed: I/O Management
├── ui/                     # Mostafa Tayel: CLI + GUI
│   ├── cli.py              # the CLI (plain English works too, thanks to ai/cli_model.py)
│   ├── gui/                # the GUI: one tab per service + a dashboard
│   ├── mock_services.py    # fake services so the UI can be shown before the real ones are done
│   ├── service_tests.py    # the checks behind the GUI's "Service tests" tab
│   └── demo.py             # python -m ui.demo [--cli]  -> the UI on the fake services
├── ai/
│   ├── common.py           # shared save_model / load_model (joblib, ai/models/)
│   ├── burst_predictor.py  # Johnny Emad: predicts burst times for SJF and SRTF
│   ├── ipc_model.py        # Ibrahim Desouky: picks queue, pipe or shared memory
│   ├── cli_model.py        # Mostafa Tayel: plain English -> CLI command (+ train_cli_model.ipynb, data/)
│   └── models/             # trained models (not committed)
├── tests/                  # one test file per service + test_kernel.py, test_integration.py
├── requirements.txt
└── README.md
```

Every service folder has: `<service>.py` (the Service class), `demo.py`
(runs it on its own without the GUI) and `__init__.py`.

## How the pieces talk

```python
kernel.syscall("memory", "allocate", pid=3, size=200)
# -> {"ok": True, "data": ...}   or   {"ok": False, "error": "..."}
```

* The GUI and CLI only call `kernel.syscall(...)`, never a service directly.
* A service fills `self.calls = {"allocate": self.allocate, ...}`; the base
  `Service.handle` dispatches to it. Methods return `ok(data)` / `fail(msg)`
  (plain return values are wrapped in `ok` automatically).
* The kernel catches every exception, so the system never crashes. A stub that
  still raises `NotImplementedError` answers `"... is not implemented yet"`.
* The AI is a bonus. Only three parts have it: scheduler, ipc and the CLI. The two services set
  `has_ai = True` and answer `set_ai` (`on=True/False`) and `ai_compare` (the AI off/on chart).
* GUI: "Load example" tries a service with one click, "Run test" checks one ready test and
  "Run all" checks the whole service (PASS / FAIL + time). The Timing tab shows how long
  every system call took. Add your own check to `ui/service_tests.py` with `@service_test`.
* When a process ends, the kernel calls `process_ended(pid)` on every service, so its
  locks, I/O requests and memory are freed. A process that asks for memory stays `NEW`
  until it gets it.
* Shared process table: `kernel.add_process()`, `get_process()`,
  `set_state(pid, State.WAITING)`, `list_processes()`.
* No `print` inside services: use `self.log` (shared logger). The GUI shows it.
* Add any new system call name to `kernel/syscalls.py`.
* Dev shortcut in the CLI: `sys memory allocate pid=1 size=200`, `status`.

## Git workflow

Branch per service (`feature/memory`, `feature/scheduler`, ...), PR into
`main` reviewed by another member, `git pull` from main every day, never commit
to main directly.

## Who built what

| Name | ID | Part | Folder |
|---|---|---|---|
| Johnny Emad | - | CPU Scheduling + AI | services/scheduler, ai/burst_predictor.py |
| Hamza Ahmed | - | Process Synchronization | services/sync |
| Ibrahim Desouky | - | IPC + AI | services/ipc, ai/ipc_model.py |
| Abdallah Ahmed | - | Memory Management | services/memory |
| Abdallah Hesham | - | File Management | services/files |
| Ali Saed | - | I/O Management | services/io |
| Mostafa Tayel | - | CLI + GUI + AI | ui/, ai/cli_model.py |

TODO: one paragraph per member explaining what they built.
