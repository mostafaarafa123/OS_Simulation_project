"""All services. main.py registers everything in ALL_SERVICES with the kernel.

Each member owns exactly one folder here; nobody edits someone else's files.
"""
from services.scheduler import Scheduler      # Johnny Emad
from services.sync import SyncManager         # Hamza Ahmed
from services.ipc import IPCManager           # Ibrahim Desouky
from services.memory import MemoryManager     # Abdallah Ahmed
from services.files import FileManager        # Abdallah Hesham
from services.io import IOManager             # Ali Saed

# Registration order = order of the GUI tabs.
ALL_SERVICES = [Scheduler, SyncManager, IPCManager, MemoryManager, FileManager, IOManager]


def register_all(kernel):
    """Create one instance of every service and register it with the kernel."""
    for cls in ALL_SERVICES:
        kernel.register(cls(kernel))
    return kernel
