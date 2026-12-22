# OS Simulation: what every member must understand

This file explains the finished project. It is for understanding and for the discussion, not for building.

- **Part 1 is for everyone.** It covers the shared code, how the project works and how the parts connect.
- **Part 2 has one section per member.** Read your own section well, and read the short "in one sentence" line of the others.

| Member | Part | Folder | Name in system calls |
|---|---|---|---|
| [Johnny Emad](#johnny-emad-cpu-scheduling) | CPU Scheduling | `services/scheduler/`, `ai/burst_predictor.py` | `scheduler` |
| [Hamza Ahmed](#hamza-ahmed-process-synchronization) | Process Synchronization | `services/sync/` | `sync` |
| [Ibrahim Desouky](#ibrahim-desouky-ipc) | IPC (communication between processes) | `services/ipc/`, `ai/ipc_model.py` | `ipc` |
| [Abdallah Ahmed](#abdallah-ahmed-memory-management) | Memory Management | `services/memory/` | `memory` |
| [Abdallah Hesham](#abdallah-hesham-file-management) | File Management | `services/files/` | `files` |
| [Ali Saed](#ali-saed-io-management) | I/O Management | `services/io/` | `io` |
| [Mostafa Tayel](#mostafa-tayel-gui--cli) | GUI + CLI | `ui/`, `ai/cli_model.py` | none (it calls all the others) |

---

# Part 1: what everyone must understand

## 1.1 The project in one minute

We built a small **simulation of an operating system** in Python. A real OS has a kernel in the middle, services around it, and programs that ask for things through **system calls**. Our project has the same shape:

- The **kernel** is in the middle. It knows all the services and keeps the list of processes.
- **Six services** do the work: scheduler, sync, ipc, memory, files and io.
- The **GUI and the CLI** are what the user sees. They never call a service directly. They only ask the kernel.

```
        User
          |
   GUI (tkinter)  or  CLI (terminal)
          |
          |   kernel.syscall("memory", "allocate", pid=3, size=200)
          v
   +--------------------------------------------------+
   |  KERNEL    services | process table | errors     |
   +--------------------------------------------------+
      |         |       |        |        |        |
  scheduler   sync     ipc    memory    files     io
```

**Why this design?** Everybody could work alone in one folder, and the parts still fit together, because every service has the same shape and every answer has the same form.

## 1.2 The journey of one system call

If you understand this, you understand the whole project. The user presses **Allocate** in the Memory tab:

1. The GUI calls `kernel.syscall("memory", "allocate", pid=3, size=200)`.
2. The **kernel** looks for the service called `"memory"`. If it does not exist, the answer is an error.
3. The kernel calls `handle("allocate", pid=3, size=200)` on that service.
4. `handle` is written once, in the parent class **`Service`**. It looks up `"allocate"` in the dictionary `self.calls` and finds the method `self.allocate`.
5. The method does the work and returns `ok(data)` or `fail("reason")`.
6. The answer goes back to the GUI, which shows it.

Every answer is a dictionary in one of two forms:

```python
{"ok": True,  "data": {"pid": 3, "start": 0, "size": 200, "strategy": "best"}}
{"ok": False, "error": "not enough memory for 500 KB (free 824 KB, biggest hole 324 KB)"}
```

If a method raises an error, the kernel catches it, writes it to the log and returns `ok: False`. So a mistake in one service does not close the program.

## 1.3 The shared pieces

These files belong to the whole team. **Nobody changes them without telling the others**, because a change here can break every part.

### `kernel/kernel.py`: the Kernel

| What | Meaning |
|---|---|
| `register(service)` | Adds a service to the dictionary `services` (name -> service). |
| `boot()` / `shutdown()` | Calls `start()` / `stop()` on every service. |
| `syscall(service, call, **args)` | The only door into a service. It also catches every error. |
| `processes` | The **process table**: pid -> `Process`. There is only one, shared by everyone. |
| `add_process(...)` | Makes a new process with the next free pid, in state `NEW`. |
| `set_state(pid, state)` | Changes the state of a process. |
| `is_terminated(pid)` | True if the process has finished. |
| `status()` | Collects the `status()` of every service for the Dashboard. |

**The clean-up rule:** when a process becomes `TERMINATED`, the kernel calls `process_ended(pid)` on **every** service. Each service then frees what that process still holds. This is how locks, I/O requests and memory are released, even if the process was killed.

### `kernel/process.py`: the PCB

`Process` is our **Process Control Block**: everything the system knows about one process. Its fields are `pid`, `name`, `arrival_time`, `burst_time`, `priority`, `memory_needed` (KB), `state`, `waiting_time`, `turnaround_time` and `history` (not used now).

`State` holds the five allowed states: `NEW`, `READY`, `RUNNING`, `WAITING`, `TERMINATED`.

```
        gets its memory             scheduler run
  NEW ------------------> READY ---------------------> TERMINATED
                          |   ^                             ^
              asks for I/O|   |I/O finished                 |
                          v   |            kill (any state) |
                         WAITING ---------------------------+
```

**Be careful with `RUNNING`.** It is a valid state, but no service sets it. The scheduler calculates the whole timeline at once, so a process goes straight from `READY` to `TERMINATED`. The Gantt chart shows when each process was running.

### `kernel/service.py`: the parent class of every service

All six services **inherit** from `Service`. They get these for free:

- `self.kernel`, to reach the process table and the other services.
- `self.log`, the shared logger with the name of the service.
- `self.calls`, the dictionary from call name to method. Each service fills it in `__init__`.
- `handle(...)`, which finds the right method.
- `set_ai` and `ai_compare`, the two AI calls. Only scheduler and ipc have an AI (`has_ai = True`). The others answer "has no AI module".

A service can **override** `start()`, `stop()`, `process_ended(pid)`, `status()` and `ai_compare()` when it needs them. `ok(data)` and `fail(error)` are also here.

### `kernel/syscalls.py`: the list of system calls

The names and arguments of every call, written in one place. It is the **agreement** between a service owner and the GUI owner. It is a list to read, not the code that runs the call: the real link is `self.calls`.

### `kernel/logger.py`: the shared log

Services never use `print()`. They write `self.log.info("...")`. Each message also goes into a **queue**, and the GUI takes messages from this queue to fill its log bar. The queue matters because messages can come from other threads, and only the main thread should touch the window.

### `services/__init__.py` and `main.py`: how it starts

`ALL_SERVICES` is the list of the six service classes. `main.py` does this:

1. Make a `Kernel`.
2. `register_all(kernel)` makes one object of each class and registers it.
3. `kernel.boot()` starts them.
4. Open the GUI, or the CLI with `--cli`. If tkinter is missing, the CLI opens by itself.
5. At the end, `kernel.shutdown()` stops threads and child processes.

### `ai/common.py`: saving and loading models

`save_model(model, name)` and `load_model(name)` keep trained models in `ai/models/`. The scheduler, ipc and CLI models use it.

## 1.4 How each member relates to the shared pieces

| Member | Process table and states | `process_ended` (clean-up) | Other shared pieces used |
|---|---|---|---|
| **Johnny** (scheduler) | The main user: creates processes, sets `READY` and `TERMINATED`, writes waiting and turnaround times | Removes the process from its queues, frees its memory | Calls the memory service through `kernel.syscall`; model with `ai/common.py` |
| **Hamza** (sync) | Only asks `is_terminated(pid)` | Releases its locks, removes it from waiting lists | Gives `SharedResource` to IPC |
| **Ibrahim** (ipc) | Does not use it | Nothing to clean: mailboxes stay | `start()` / `stop()` for the child process; uses Hamza's `SharedResource`; model with `ai/common.py` |
| **Abdallah Ahmed** (memory) | Only asks `is_terminated(pid)` | Frees every block of the process | Is called by the scheduler and by the UI |
| **Abdallah Hesham** (files) | Does not use it | Nothing to clean: files stay on disk | `ok` / `fail` in every method; own `status()` |
| **Ali** (io) | Sets `WAITING`, then `READY` again | Cancels its requests that are still in a queue | `start()` / `stop()` for the device threads |
| **Mostafa** (UI) | Reads it for the Dashboard and `ps` | Not a service, so it has none | Uses `syscall`, `status()`, the log queue and `ai/common.py` |

Everyone uses the kernel, `Service`, `ok` / `fail`, the logger and the list of system calls. The only exception is the UI: it is not a service, so it does not inherit from `Service`.

## 1.5 How the services connect to each other

There are only a few connections. Everyone should be able to say them:

| Connection | What happens |
|---|---|
| **Scheduler -> Memory** | A new process with `memory_needed` asks memory for space. If there is no space it stays `NEW`. When memory is free again, it becomes `READY`. |
| **I/O -> process states -> Scheduler** | A process that asks for a device becomes `WAITING`. The scheduler only runs `READY` processes, so it skips it until the I/O is done. |
| **IPC -> Sync** | IPC protects its shared memory with Hamza's `SharedResource` lock. |
| **Kernel -> all services** | `process_ended(pid)` when a process finishes or is killed. |
| **UI -> all services** | Always through `kernel.syscall`. |
| **Files** | Independent. No other service needs it. |

### One story that uses everything

1. Process A is created and needs 1000 KB. Memory has 1024 KB, so A gets it and becomes `READY`.
2. Process B needs 200 KB. Only 24 KB are free, so B stays `NEW`.
3. A asks for the printer. The io service makes A `WAITING`. When the printer finishes, A is `READY` again.
4. A takes the lock `printer_lock` in sync.
5. The scheduler runs. A is the only `READY` process. At the end it becomes `TERMINATED`.
6. The kernel calls `process_ended(A)` on every service. Sync releases the lock and the memory is freed.
7. Because memory is free, the scheduler tries B again. B gets its 200 KB and becomes `READY` for the next run.

## 1.6 What is real and what is simulated

A teacher will probably ask this. Be honest and exact:

| Part | Real | Simulated |
|---|---|---|
| Scheduler | The algorithms and the numbers | Time and the CPU. Our processes are records in a table, not running programs. |
| Sync | The six demos use real Python threads and locks | The lock table (acquire / release) is a table with pids |
| IPC | Real queue, real pipe to a real child process, real shared memory | The sender and receiver pids of messages are only numbers |
| Memory | The allocation algorithms | The 1024 KB are numbers in a list, not RAM |
| Files | Real files on your disk | The "disk" is one folder, `sim_disk/` |
| I/O | Real threads and real waiting | The devices. "Printing" is a delay. |

You may type a pid that is not in the process table (for example 201 in the Memory tab). The services accept it, so each one can be tried alone. A pid that has **finished** is refused by memory, sync and io.

## 1.7 Threads and locks

- **Thread:** several workers inside one program that share the same memory. The io service has one thread per device. The sync demos start threads too.
- **Child process:** a separate program with its own memory. The ipc service starts one for the pipe.
- **Lock:** lets only one thread at a time touch shared data. The kernel protects the process table with one. Memory, sync and io have their own.
- The kernel calls `process_ended` **without** holding its own lock, because the services have locks too. Holding one lock while waiting for another is how deadlocks start.

## 1.8 The AI parts

The AI is a **bonus**. Three parts have it, and the other four have none:

| Part | What the AI does | AI off | AI on |
|---|---|---|---|
| Scheduler (Johnny) | Random forest that predicts burst times for SJF and SRTF | 84.27 average waiting | 78.74 |
| IPC (Ibrahim) | Decision tree that picks queue, pipe or shared memory | 0.538 ms average delivery | 0.264 ms |
| CLI (Mostafa) | Text classifier: plain English to a command | 13.5 % understood | 91.9 % |

These numbers come from running the project's own comparisons. The scheduler and IPC results are on **simulated** work: made-up programs, and a cost formula for the message times. The CLI is tested on sentences. The scheduler and CLI numbers can change a little with another scikit-learn version.

The AI is off when the program starts, except in the CLI. Sync, memory, files and io have `has_ai = False`: the switch answers "has no AI module" and their tabs have no AI panel.

## 1.9 Run it and test it

Run everything from the folder that has `main.py`. On Windows write `py` instead of `python`.

```bash
python main.py                        # GUI
python main.py --cli                  # CLI
python -m services.memory.demo        # one service alone (same for the others)
python -m unittest discover tests     # all 121 tests
```

In the GUI, every service tab has **Load example** (fills the tab with known data), **Run test** (checks one thing) and **Run all**. There are 31 of these ready tests. They run on new copies of the services, so they do not change what you have open.

## 1.10 Questions anyone may be asked

**Why does the GUI not call the services directly?**
So there is one door. The kernel handles errors in one place, and a service can change inside without breaking the GUI.

**What happens if a service crashes?**
The kernel catches the error and returns `{"ok": False, "error": ...}`. The other services keep working.

**How do you add a new system call?**
Write the method, add its name to `self.calls`, write it in `kernel/syscalls.py`, and tell the UI owner.

**What is a PCB?**
The record the OS keeps for each process: pid, state, times, priority and memory. Ours is the `Process` class.

**What happens when I kill a process?**
Its state becomes `TERMINATED`, the kernel tells every service, and its locks, waiting I/O requests and memory are released.

---

# Part 2: what each member must understand

Each section has the same order: your part in one sentence, the ideas you must know, how your code works, your links to the shared pieces, what to show, and questions you may be asked.

## Johnny Emad: CPU Scheduling

**In one sentence:** the scheduler creates processes and decides which one gets the CPU, and when.

### Ideas you must know

- **Burst time:** how long a process needs the CPU. **Arrival time:** when it enters.
- **Turnaround time** = completion time - arrival time.
- **Waiting time** = turnaround time - burst time.
- **Preemptive:** the CPU can be taken from a running process. **Non-preemptive:** it runs until it finishes.
- **Quantum:** the longest turn a process gets in Round Robin.
- **Starvation:** a process waits for a very long time because others always go first.

| Algorithm | Who goes next | Preemptive | Good / bad |
|---|---|---|---|
| `SJF` | The shortest burst | No | Low average waiting, but long jobs can starve |
| `SRTF` | The shortest **remaining** time | Yes | The lowest average waiting, long jobs can starve |
| `RR` | Everyone in turn, one quantum each | Yes | Fair and responsive, but higher average times |

Ties go to the earlier arrival, then the smaller pid.

### How your code works

- `_key_scheduler` is one engine for SJF and SRTF. Only the **key** changes: the burst or the remaining time (with the AI on: the predicted ones). A **heap** always gives the smallest key.
- `_round_robin` uses a normal queue (`deque`). A process that arrives during a turn enters the queue **before** the process whose turn just ended.
- Time **jumps** to the next arrival or completion. It does not count 1, 2, 3...
- `schedule()` runs one algorithm and calculates the waiting and turnaround times and the averages.
- The algorithms work on `Job` copies, not on the real processes. That is why `compare` can try all three and change nothing.

| Call | What it does |
|---|---|
| `create_process` | Makes the process, asks for its memory, makes it `READY` |
| `run` | Runs one algorithm (SRTF if you do not choose) on the `READY` processes, then ends them |
| `compare` | All three algorithms on the same processes, changes nothing |
| `kill` | Ends one process |
| `list_processes` | The process table |

### Your links to the shared pieces

- **You are the main user of the process table.** You create processes with `kernel.add_process` and end them with `kernel.set_state(..., TERMINATED)`. That starts the clean-up in every service.
- **Memory (Abdallah Ahmed):** `_get_memory` calls `memory.allocate`. If it fails, the process goes into the list `no_memory` and stays `NEW`. `_retry_memory` tries again when memory is freed and at the start of every run.
- **I/O (Ali):** a process that is `WAITING` stays in your queue but is not scheduled until it is `READY` again.

### Your AI

A real OS does **not** know the burst time of a process before it runs. With the AI on, SJF and SRTF do not look at the real burst. They order the processes by a **predicted** burst (`ai/burst_predictor.py`).

- The scheduler keeps the last 10 real bursts of each program **name** in `history`. It learns them when a run ends, also when the AI is off.
- The features are the last 4 bursts divided by their average, and how many bursts are known. So the model learns the **shape** (steady, growing, short-long-short) and works for any size.
- The model is a **random forest**: many decision trees, take the average.
- A name that never ran gets the guess 10. If all names are new, all guesses are equal, so the order is first come, first served.
- The prediction only changes the **order**. The process still runs for its real burst. In SRTF, a process that runs longer than its prediction counts as "almost finished" and keeps the CPU.
- RR does not need burst times, so the AI changes nothing there.

The comparison runs SJF on 100 simulated workloads of 8 processes. AI off is the textbook method, **exponential averaging** (guess = half of the last burst + half of the old guess): 84.27 average waiting. With the model it is 78.74. If SJF knew every burst exactly, it would be 75.71.

### What to show

Press **Load example** in the CPU Scheduling tab. The processes are P1 (burst 8, arrival 0), P2 (4, 1), P3 (9, 2) and P4 (5, 3).

| | SJF | SRTF | RR (q=2) |
|---|---|---|---|
| Average waiting | 7.75 | **6.5** | 12.75 |
| Average turnaround | 14.25 | **13.0** | 19.25 |

**Then show the AI:** press **Run**, switch **AI on**, choose `SJF`, press **Same processes again** and **Run**. The column `AI burst` shows the predictions. They are near the real bursts, so the order is the same as before and the average is again 7.75.

Practise one by hand. SRTF gives: P1 (0-1), P2 (1-5), P4 (5-10), P1 (10-17), P3 (17-26). The waiting times are P1 = 9, P2 = 0, P3 = 15, P4 = 2, and the average is 26 / 4 = 6.5.

### Questions you may be asked

**Why these three algorithms, and not FCFS or priority?**
We tried six on 2000 random workloads of 10 processes. SRTF had the lowest average waiting (25.8) and SJF was second (27.3), against 38.6 for FCFS. RR had by far the shortest time until a process first gets the CPU (6.7, against 23.7 for SRTF). Priority helps only the important processes, not the average.

**What does the `priority` field do now?**
Nothing in the scheduling. It is still stored in the process and shown in the table, but SJF, SRTF and RR do not look at it.

**Why use Round Robin if its average is the worst here?**
It is about fairness. Every process starts early and nobody waits forever.

**What if the quantum is very big, or very small?**
Very big: RR becomes first come, first served. Very small: many switches. In a real CPU every switch costs time; we do not simulate that cost.

**Can a process starve?**
Yes, in SJF and SRTF, if short ones keep arriving. The usual fix is **aging** (old processes move forward in the queue). We do not have it.

**Can the AI be better than SJF without AI in the Run button?**
Normally no. With the AI off, our SJF knows the exact burst, which is the ideal case. The AI is for the real case, where nobody knows it. That is why the comparison uses exponential averaging as "AI off".

**What if the prediction is wrong?**
Every process still finishes, but the order is not the best one, so the average waiting time is higher.

**Are your processes real threads?**
No. It is a simulation that calculates the timeline.

## Hamza Ahmed: Process Synchronization

**In one sentence:** sync makes sure that processes sharing something do not damage it, and it finds deadlocks.

### Ideas you must know

- **Critical section:** the code that touches shared data. Only one thread should be inside.
- **Race condition:** the result depends on who is faster. `counter += 1` is really read, add, write. Two threads can read the same value, and one update is lost.
- **Lock (mutex):** one owner at a time. **Semaphore:** a counter of free places. **Condition:** sleep until something becomes true.
- **Deadlock:** processes wait for each other in a circle, forever. It needs four conditions together: **mutual exclusion, hold and wait, no preemption, circular wait**. Break one and it cannot happen.

### How your code works

Your file has three parts.

**1. `SharedResource`:** a lock with a name, an owner and a timeout. If the lock is not free in time, it raises `TimeoutError` instead of freezing.

**2. The lock table:** `holders` (resource -> pid) and `waiting` (resource -> list of pids).

- `acquire` never blocks. The pid gets the resource, or goes to the end of the waiting list.
- `release` gives the resource to the **first** pid that waits.
- `find_deadlock` draws an arrow from each waiting pid to the pid that holds what it wants (a **wait-for graph**) and looks for a **circle**. It **reports** the deadlock; it does not break it. A `release` or a `kill` breaks it.

**3. The six demos**, with real threads:

| Demo | What it proves | Result |
|---|---|---|
| `race` | Without a lock, updates are lost | Expected 40000, got much less. The number changes. |
| `race_locked` | A lock fixes it | Exactly 40000 |
| `producer_consumer` | Semaphores protect a buffer of 5 places | 20 produced, 20 consumed, never above 5 |
| `readers_writers` | Many readers together, a writer alone | Final value 2 after 2 writers |
| `deadlock` | T1 takes A then B, T2 takes B then A | Found by a timeout; T1 gives up |
| `deadlock_prevented` | Both take A first, then B | Both finish |

### Your links to the shared pieces

- **IPC (Ibrahim)** imports your `SharedResource` to protect shared memory. If you change that class, IPC can break.
- `process_ended(pid)` releases every lock of a finished process, and the next pid in line gets it.
- You ask `kernel.is_terminated(pid)`, because a finished process may not take a lock.
- Waiting for a lock does **not** change the state in the process table. Only io sets `WAITING`.

### What to show

Run `race`, then `race_locked`. Then press **Load example**: pid 101 holds A and wants B, pid 102 holds B and wants A. The tab shows the deadlock. Release A as pid 101 and it is gone.

### Questions you may be asked

**How do you detect a deadlock?**
In two ways. The lock table uses a circle in the wait-for graph. The demo uses a timeout.

**Why does "always A before B" prevent it?**
It removes the circular wait. Nobody can hold B while waiting for A.

**In producer-consumer, why take `empty` before the mutex?**
If a producer took the mutex first and the buffer was full, it would wait while holding the mutex. No consumer could enter to make space: a deadlock.

**Can a writer starve?**
Yes. New readers may join while others are reading, so a writer could wait a long time if readers never stop.

## Ibrahim Desouky: IPC

**In one sentence:** IPC lets processes exchange data in three ways: message queue, shared memory and pipe.

### Ideas you must know

Processes do **not** share memory, so they need help from the OS to talk.

| Method | How it works | Good for |
|---|---|---|
| **Message queue** | The sender puts a message in a mailbox, the receiver takes it later | Messages to a known receiver; both do not need to be ready together |
| **Shared memory** | One block that both can read and write | Big data, because it is not copied from one to the other. **Needs a lock.** |
| **Pipe** | A direct line with two ends | Talk between a parent and its child |

**Pickle** turns a Python object into bytes, so that it can travel to another process.

### How your code works

- **Queue:** `mailboxes` holds one `multiprocessing.Queue` per receiver pid. `send` puts a message in (with the AI on it may use another method, see below). `receive` takes the oldest one out, so a message can be read only once. It waits at most 0.1 second, so the GUI does not freeze, and answers `None` if there is nothing.
- **Shared memory:** `shm_write` makes a block or uses the old one again. If the new data is bigger, it makes a bigger block. `shm_sizes` remembers how many bytes are really used, so old bytes are not read after a shorter write.
- **Pipe:** `start()` creates a real **child process** that runs `child_echo`. You send `ping` and it answers `child got: ping`. If there is no answer in 2 seconds, the call returns an error.
- `message_log` returns the newest 200 entries.
- `stop()` ends the child (it sends `None`, which means "finish") and frees all shared memory.

`child_echo` is outside the class because Windows starts a new Python for the child, and it must be able to import the function by name.

### Your links to the shared pieces

- **Sync (Hamza):** the shared memory lock is `SharedResource("shm")`. If it cannot be loaded, the code uses a normal `threading.Lock`.
- You need `start()` and `stop()` from `Service`, because of the child process.
- You do not use the process table. The pids in `send` are just numbers, so you can send to a pid that does not exist.
- `process_ended` is not used here: unread messages stay in the mailbox.

### Your AI

A **decision tree** (`ai/ipc_model.py`) picks the method for each message from two numbers: its **size** in bytes, and the **frequency**, which is how many messages this sender sent to this receiver in the last second.

- With the AI on, `send` calls `pick_method` and uses the answer: queue, pipe or shared memory. The message log shows the method. With the AI off, `send` always uses the queue.
- `order` remembers which method each unread message used. That is why `receive` still gives them in the order they were sent, even if the methods are different.
- A pipe has little space, and writing to a full pipe would freeze the program. So at most 4096 unread bytes may be in it. After that the message uses the queue.
- If the model cannot be loaded, the service uses the queue.

In the comparison the average is 0.538 ms when always using the queue and 0.264 ms with the model. Those times come from a **formula** in `_cost`, not from real measurements. Say this clearly if you are asked.

### What to show

Press **Load example**: three messages go to P2, then shared memory and the pipe are used. Press **Receive** three times to see `first`, `second`, `third` in order. A fourth time says "no messages". Then switch **AI on** and press Load example again: the log now shows `pipe` for the three small messages.

### Questions you may be asked

**Which method is the fastest?**
Usually shared memory for big data, because the data is not copied through the OS. But you must protect it with a lock.

**What does the AI pick, and why?**
Small and rare messages: the pipe, because starting it is cheap. A big message now and then: the queue. Messages that come very often: shared memory. It learned this from the cost formula.

**What happens without the lock?**
A reader could read while a writer is halfway, and get half old and half new data.

**Does your lock work between two processes?**
No. `SharedResource` protects threads of **one** process. That is enough here, because only the main program touches the shared memory. Between real processes we would use `multiprocessing.Lock`.

**What is really a separate process here?**
The pipe child. The queue and the shared memory are real too, but in our project the main program uses both ends.

## Abdallah Ahmed: Memory Management

**In one sentence:** memory gives each process a place in 1024 KB, and takes it back when the process ends.

### Ideas you must know

- **Contiguous allocation:** each request gets one piece in one place.
- **Hole:** a free piece between used pieces.
- **External fragmentation:** there is enough free memory in total, but it is cut into pieces that are too small.
- **Internal fragmentation:** wasted space inside a given block. We have none, because we give exactly the size asked.
- **Coalescing:** joining holes that are next to each other.

| Strategy | Which hole | Idea |
|---|---|---|
| `first` | The first one that is big enough | Fast, it stops early |
| `best` | The smallest one that is big enough | Keeps big holes, but leaves tiny pieces |
| `worst` | The biggest one | The piece that is left is still useful, but big holes disappear |

### How your code works

Memory is **one list of blocks** in address order: `(start, size, pid)`. A block with pid `None` is a hole. At the beginning there is one hole: `(0, 1024, None)`.

- `allocate` finds a hole with `find_hole`, then cuts it in two: the used part and the rest.
- `free` walks over the list once, makes every block of that pid a hole, and joins it with a hole next to it. So two holes are **never** neighbours.
- `stats` gives used, free, the biggest hole and the fragmentation:

```
external fragmentation = 100 x (1 - biggest hole / total free)
```

- If no hole is big enough, the answer is an error that gives the free memory **and** the biggest hole, and `rejected` goes up by one.
- With no strategy (the GUI calls it `auto`) it uses **best fit**.

### Your links to the shared pieces

- **Scheduler (Johnny)** is your biggest customer. It calls `allocate` for every process with `memory_needed`, and `free` when it ends. Your "not enough memory" answer is what keeps a process in `NEW`.
- `process_ended(pid)` frees anything that is left, for example memory the user gave by hand in the Memory tab.
- `is_terminated(pid)`: a finished process gets no memory.
- `self.lock` protects the list, because calls can come from more than one thread.

### What to show

Press **Load example**. It leaves three holes: 300 KB at 0, 120 KB at 350 and 504 KB at 520. Now allocate **100 KB** (free it again before the next try):

| Strategy | Goes to | Why |
|---|---|---|
| first | 0 | The first hole that fits |
| best | 350 | 120 KB is the smallest that fits |
| worst | 520 | 504 KB is the biggest |

With these holes, 924 KB are free but the biggest hole is 504 KB, so fragmentation is **45.5 %**. A request for 600 KB is refused. This is the best way to explain external fragmentation.

### Questions you may be asked

**Which strategy is the best?**
It depends on the requests. We tried 200 random workloads and all three rejected almost the same number (about 154 to 156 of 300 requests), with best fit very slightly ahead. So we do not claim a big difference.

**How do you fix external fragmentation?**
Join neighbour holes (we do), move blocks together (**compaction**, we do not), or use **paging** (we do not).

**What if the same pid allocates twice?**
It gets two blocks. `free` releases all of them.

**How fast is it?**
Each call walks over the list once, so the time grows with the number of blocks: O(n).

**Do you have paging or virtual memory?**
No. This project shows contiguous allocation only.

## Abdallah Hesham: File Management

**In one sentence:** files gives the system a small, safe disk where you can create, read, change, copy, move and delete files and folders.

### Ideas you must know

- **File and directory:** a directory is a list of files and other directories, so together they form a tree.
- **Path:** the way to a file. In ours, `docs/a.txt` starts from the root of the simulated disk.
- **Metadata:** information about a file: type, size, dates.
- **Path traversal:** an attack with `../` to leave the allowed folder.

### How your code works

- Everything lives in the folder **`sim_disk/`** in the project. The files are real.
- `resolve(path)` is the most important method. It turns the path into a full real path and checks that it is still inside `sim_disk/`. If not, the call is refused.
- `@safe` is a **decorator** around every call. It turns file errors into `fail("...")`.
- `rename`, `copy` and `move` refuse to overwrite something that exists. If the destination is a folder, `copy` and `move` put the item inside it. You cannot copy or move a folder into itself, or delete the root.

| Call | Remember |
|---|---|
| `create` | Fails if the file exists or its folder does not |
| `read` / `write` | `write` replaces the text; `append=True` adds to it; the file must exist |
| `rename`, `copy`, `move`, `delete` | Work on files and folders. **Delete is permanent**, with everything inside a folder. |
| `mkdir` | Also makes missing parent folders |
| `ls` / `info` | Folders first / type, size, dates |

### Your links to the shared pieces

- You use `Service`, `ok`, `fail` and the logger like everyone else.
- **You are the most independent service.** You do not use the process table, and no service calls you. Only the UI does.
- `status()` counts files and folders for the Dashboard.
- Files stay after the program closes. Processes and memory do not.

### What to show

Press **Load example**, change the text and press **Save**. Then in the CLI try `cat ../../secret.txt`: it is refused with "leaves the simulated disk".

### Questions you may be asked

**Why not use the whole disk?**
Safety. A bug or a wrong path must not touch the user's real files.

**How do you stop `../`?**
We calculate the final path first, then check that `sim_disk` is one of its parents. Checking the text for `..` would not be enough.

## Ali Saed: I/O Management

**In one sentence:** io lets processes use slow devices without making the rest of the system wait.

### Ideas you must know

- Devices are much slower than the CPU, so a process should not hold the CPU while it waits. It becomes `WAITING`.
- **Device queue:** many processes want one printer, so requests wait in line.
- **Asynchronous:** the request returns at once and the work happens later.
- **FIFO:** first come, first served. This is the order of every device queue.
- **Worker thread:** a thread that waits for work and does it.

### How your code works

There are three devices: `printer`, `disk`, `keyboard`. Each has **its own queue and its own thread**, so two devices work at the same time, but one device serves one request at a time.

1. `request_io` checks the input, makes the process `WAITING`, puts the request in the queue and returns immediately.
2. The device thread takes the **oldest** request (FIFO) and saves how long it waited.
3. The thread sleeps for `duration` seconds. This is our "device working".
4. The request becomes `done`. The process becomes `READY`, but only if it has **no other** request open.

- A `threading.Condition` protects the queues and wakes the threads when there is work. The threads do not check again and again in a busy loop.
- The sleep is `stop_event.wait(duration)`, so closing the program can interrupt it.
- A request is `waiting`, `serving`, `done` or `cancelled`.

| Call | What it does |
|---|---|
| `request_io` | Asks for a device for some seconds |
| `device_status` | Busy or free, the current pid, and the queue |
| `io_log` | The newest 200 requests with their wait time |

### Your links to the shared pieces

- **You are the only service that moves a process to `WAITING`** and back to `READY`, with `kernel.set_state`.
- **Scheduler (Johnny)** only runs `READY` processes, so it skips yours while they do I/O. You never call each other: the process table connects you.
- `process_ended(pid)` cancels requests that are still in a queue. A request that is already being served finishes, but the dead process is **not** brought back to `READY`.
- You need `start()` and `stop()` for the threads.

### What to show

Press **Load example**: pids 101, 102 and 103 ask for the printer (4, 3 and 2 seconds) and 104 asks for the disk. The disk works at the same time as the printer, and the printer queue gets shorter. Then create a process in the CPU Scheduling tab, request I/O with its pid, and watch its state on the Dashboard: `WAITING`, then `READY`.

### Questions you may be asked

**Why one thread per device?**
So a slow printer does not block the disk.

**Why does the process not go directly from WAITING to RUNNING?**
The CPU may be busy with another process. It must go back to the ready queue and wait for its turn.

**Why FIFO and not the shortest request first?**
FIFO is fair: nobody can be passed again and again. Shortest first gives a lower average wait, but a long request can starve, and a real system does not know how long a request will take.

## Mostafa Tayel: GUI + CLI

**In one sentence:** the UI turns clicks and typed commands into system calls, and shows the answers.

### Ideas you must know

- **GUI** (windows and buttons) and **CLI / shell** (typed commands) are two ways into the same kernel.
- **Event loop:** `mainloop()` waits for events such as clicks and runs the right function. While a function runs, the window cannot redraw.
- **Thread safety:** only the main thread should touch tkinter widgets.
- **Separation:** the UI has no OS logic. It only asks and shows.

### How your code works

**CLI (`ui/cli.py`)** uses Python's `cmd` module. A method called `do_ps` becomes the command `ps`, and its docstring becomes the help text.

| Topic | Commands |
|---|---|
| Processes | `new`, `ps`, `run`, `compare`, `kill` |
| Memory | `alloc`, `free`, `mem`, `memstats` |
| Files | `ls`, `cat`, `touch`, `write`, `append`, `mkdir`, `rm`, `mv`, `cp`, `rename`, `info` |
| IPC | `send`, `recv`, `shm`, `pipe`, `msgs` |
| I/O | `io`, `devices`, `iolog` |
| Sync | `demo`, `lock`, `unlock`, `locks` |
| Other | `status`, `ai`, `aicompare`, `sys` (any raw system call), `help`, `exit` |

**GUI (`ui/gui/`)** uses tkinter and has nine tabs: Dashboard, one per service, Service tests and Timing.

- `app.py` is the main window. Its `call()` does the system call, measures the time and shows errors.
- `base_tab.py` is the parent of every tab: the Quick start row, the buttons and the AI panel. Each tab only writes `build()` and `refresh()`.
- `widgets.py` has the table and the charts (Gantt, bars, memory map), drawn by hand on a `Canvas`. No chart library is used.
- `update_loop` runs every 200 ms with `after()`. It takes new log messages from the queue, and refreshes the open tab every 2 seconds if that tab needs it.

**Other files:** `ui/service_tests.py` has the 31 ready tests. `ui/mock_services.py` has fake services, so the UI can run without the real ones (`python -m ui.demo`).

### Your links to the shared pieces

- **You depend on everyone, and no service depends on you.** Your contract with the team is `kernel/syscalls.py` and the form of each answer.
- `kernel.syscall` for every action, `kernel.status()` and `list_processes()` for the Dashboard, `drain()` for the log bar.
- The names in the drop-down lists are at the top of `ui/common.py`. If a member renames an algorithm, a demo or a device, change it there too.
- If tkinter is missing, `main.py` opens the CLI.

### Your AI

Plain English becomes a command: "show me all the processes" -> `ps`.

1. **TF-IDF on character pieces** (2 to 4 letters) turns the sentence into numbers. Small pieces still match when there is a typing mistake.
2. **Logistic regression** picks one of 27 commands and gives a confidence. Below 25 % nothing runs.
3. `to_command` finds the numbers and names with regular expressions: "allocate 300 kb for process 2" -> `alloc 2 300`.

The data is `ai/data/cli_dataset.csv`: 2037 sentences, 1891 for training and 146 for testing. On our own test sentences it understands 91.9 %, against 13.5 % without AI. On the real sentences (from the NL2Bash dataset) it gets 94.5 %.

### What to show

In the GUI, **Load example** in one tab, then **Service tests > all**. In the CLI, type `show me all the processes`, then `run round robin with quantum 3`.

### Questions you may be asked

**Why does the log go through a queue?**
Device threads also write to the log. If they changed the window themselves, tkinter could break. They put messages in the queue, and the main thread shows them.

**Does the window freeze during a long demo?**
For a short time, yes. System calls run on the main thread, so a demo of a few seconds blocks the window until it ends. I/O requests do not, because they return at once.

**How does the Dashboard know about every service?**
It asks `kernel.status()`, which collects the `status()` dictionary of each one.

**What if the AI guesses wrong?**
The CLI always prints what it understood and how sure it is before it runs the command. `ai cli off` turns it off.

---

# Before the discussion: a checklist

**Everyone**

- [ ] I can draw the picture in 1.1 and explain a system call step by step (1.2).
- [ ] I can say what the shared files do and how my part uses them (1.3, 1.4).
- [ ] I can name the connections between the services (1.5).
- [ ] I can say what is real and what is simulated in my part (1.6).
- [ ] I ran the project, my tab, and my own demo.

**My own part**

- [ ] I can explain my part in one sentence.
- [ ] I can open my file and explain every method in it.
- [ ] I can do the example in "What to show" without help.
- [ ] I can answer the questions in my section in my own words.
- [ ] I can say one thing my part does **not** do.
