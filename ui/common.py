"""Small helper functions used by both the CLI and the GUI (Mostafa Tayel)."""

# ---------------------------------------------------------------------------
# Names the GUI/CLI show in their drop-down lists. They are copied from
# kernel/syscalls.py. If a teammate changes a name in their service, change it
# here too (this is the only place in ui/ that has them).
# ---------------------------------------------------------------------------
ALGORITHMS = ["SJF", "SRTF", "RR"]   # must match scheduler.run(algorithm=...)
SYNC_DEMOS = ["race", "race_locked", "producer_consumer",            # TODO Hamza Ahmed: must match sync.run_demo(name=...)
              "readers_writers", "deadlock", "deadlock_prevented"]
MEMORY_STRATEGIES = ["auto", "first", "best", "worst"]               # TODO Abdallah Ahmed: must match memory.allocate(strategy=...); auto = None
IO_DEVICES = ["printer", "disk", "keyboard"]                         # TODO Ali Saed: must match DEVICES in io_manager.py


def time_text(ms):
    """0.1234 -> '0.12 ms', 1500 -> '1.50 s'"""
    return f"{ms / 1000:.2f} s" if ms >= 1000 else f"{ms:.2f} ms"


def to_value(text):
    """Turn a string into int / float / bool if possible: '3' -> 3, 'true' -> True."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    return text


def parse_args(tokens):
    """['pid=3', 'size=200'] -> {'pid': 3, 'size': 200}"""
    args = {}
    for tok in tokens:
        if "=" not in tok:
            raise ValueError(f"expected key=value, got {tok!r}")
        key, value = tok.split("=", 1)
        args[key] = to_value(value)
    return args


def format_response(res):
    """Response dict from kernel.syscall -> 'OK: ...' or 'ERROR: ...'."""
    if res.get("ok"):
        return f"OK: {res.get('data')}"
    return f"ERROR: {res.get('error')}"


def to_table(data):
    """Turn any answer into (columns, rows) so it can be shown as a table.

    list of dicts -> one column per key
    dict          -> two columns: key, value
    anything else -> one column
    """
    if isinstance(data, dict):
        return ["key", "value"], [[k, v] for k, v in data.items()]
    if isinstance(data, list) and data and all(isinstance(x, dict) for x in data):
        columns = []
        for row in data:
            for key in row:
                if key not in columns:
                    columns.append(key)
        return columns, [[row.get(c, "") for c in columns] for row in data]
    if isinstance(data, list):
        return ["value"], [[x] for x in data]
    return ["value"], [[data]]


def text_table(columns, rows):
    """Plain text table for the CLI."""
    if not rows:
        return "(empty)"
    rows = [["-" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(c)) for c in columns]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    lines = ["  ".join(str(c).ljust(widths[i]) for i, c in enumerate(columns)),
             "  ".join("-" * w for w in widths)]
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    return "\n".join(lines)


def show_data(data):
    """Any answer -> readable text (strings stay strings, the rest becomes a table)."""
    if isinstance(data, str):
        return data
    return text_table(*to_table(data))


def memory_blocks(data):
    """memory_map answer [[start, size, pid], ...] -> list of (start, size, pid) tuples."""
    return [(b[0], b[1], b[2]) for b in data or []]


def gantt_items(data):
    """run answer {"gantt": [{"pid", "start", "end"}, ...]} -> list of (pid, start, end)."""
    return [(g["pid"], g["start"], g["end"]) for g in data.get("gantt", [])]
