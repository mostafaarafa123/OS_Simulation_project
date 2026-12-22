"""Mostafa Tayel - AI bonus for the CLI.

Idea:  a text classifier turns plain English into a CLI command
       ("show me all the processes" -> ps, "kil 3" -> kill 3).
Model: TF-IDF on character n-grams (so typos still match) + Logistic Regression.
Data:  ai/data/cli_dataset.csv (our sentences + real sentences from NL2Bash).
Proof: share of test sentences understood, AI off vs AI on (compare()).

    python -m ai.cli_model        # train, save ai/models/cli.joblib, print the results
Or use the notebook ai/train_cli_model.ipynb.
"""
import csv
import re
from pathlib import Path

from ai.common import load_model, save_model

MODEL_NAME = "cli"
DATA_CSV = Path(__file__).resolve().parent / "data" / "cli_dataset.csv"
MIN_CONFIDENCE = 0.25      # below this we do not run anything


def load_data():
    """Read the CSV -> list of dicts with text, label, source, split."""
    with open(DATA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def train(save=True):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    rows = [r for r in load_data() if r["split"] == "train"]
    model = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True),
                          LogisticRegression(max_iter=3000, C=3))
    model.fit([r["text"] for r in rows], [r["label"] for r in rows])
    if save:
        save_model(model, MODEL_NAME)
    return model


_model = None


def get_model():
    """Load the saved model once (train it the first time)."""
    global _model
    if _model is None:
        _model = load_model(MODEL_NAME) or train()
    return _model


def predict(text):
    """'show me the processes' -> ('ps', 0.93)"""
    model = get_model()
    probs = model.predict_proba([text.lower()])[0]
    best = probs.argmax()
    return str(model.classes_[best]), float(probs[best])


def to_command(text, intent):
    """Build the full command line from the words of the sentence, e.g.
    ('allocate 300 kb for process 2', 'alloc') -> 'alloc 2 300'. None if something is missing."""
    low = text.lower()
    numbers = re.findall(r"\d+", low)
    files = re.findall(r"[\w\-/]+\.\w+", low)     # words like notes.txt or data/a.txt

    if intent in ("kill", "free", "recv"):
        return f"{intent} {numbers[0]}" if numbers else None
    if intent == "alloc":
        pid = re.search(r"(?:process|pid|to|for) (\d+)", low)
        if pid and len(numbers) >= 2:
            size = [n for n in numbers if n != pid.group(1)] or numbers
            return f"alloc {pid.group(1)} {size[0]}"
        return f"alloc {numbers[0]} {numbers[1]}" if len(numbers) >= 2 else None
    if intent == "run":
        for word, algo in [("round robin", "RR"), ("rr", "RR"), ("srtf", "SRTF"),
                           ("shortest remaining", "SRTF"), ("sjf", "SJF"), ("shortest job", "SJF"),
                           ("fcfs", "FCFS"), ("priority", "PRIORITY")]:    # not supported: run says so
            if re.search(rf"\b{word}\b", low):
                return f"run {algo} {numbers[0]}" if algo == "RR" and numbers else f"run {algo}"
        return "run SRTF"
    if intent == "new":
        name = re.search(r"(?:called|named|process) ([a-z]\w*)", low)
        name = name.group(1) if name and name.group(1) not in ("with", "that", "burst") else "proc"
        return f"new {name} {numbers[0] if numbers else 5}"
    if intent in ("mv", "cp"):
        two = re.search(r"([\w\-./]+) (?:to|into|in|as|called|named) (?:folder )?([\w\-./]+)\s*$", low)
        return f"{intent} {two.group(1)} {two.group(2)}" if two else None
    if intent in ("cat", "mkdir", "touch", "rm"):
        if files:
            return f"{intent} {files[0]}"
        name = re.search(r"(?:folder|directory|file|called|named|delete|remove|mkdir|cat|rm|touch) ([\w\-./]+)\s*$", low)
        return f"{intent} {name.group(1)}" if name else None
    if intent == "ls":
        folder = re.search(r"\b(?:in|folder) ([\w\-./]+)", low)
        return f"ls {folder.group(1)}" if folder else "ls"
    if intent == "send":
        ids = re.search(r"from (\d+) to (\d+)", low)
        a, b = (ids.group(1), ids.group(2)) if ids else (numbers + [None, None])[:2]
        if b is None:
            return None
        words = [w for w in low.split() if not w.isdigit() and w not in ("send", "from", "to", "message", "a")]
        return f'send {a} {b} "{" ".join(words) or "hello"}"'
    if intent == "io":
        device = next((d for d in ("printer", "disk", "keyboard") if d in low), "disk")
        return f"io {numbers[0]} {device}" if numbers else None
    if intent == "demo":
        for key, demo in [("deadlock", "deadlock"), ("race", "race"), ("producer", "producer_consumer"),
                          ("consumer", "producer_consumer"), ("reader", "readers_writers"),
                          ("writer", "readers_writers")]:
            if key in low:
                return f"demo {demo}"
        return None
    return intent      # commands without arguments: ps, mem, help, ...


def guess(text):
    """Plain English -> (command line or None, confidence)."""
    intent, confidence = predict(text)
    if confidence < MIN_CONFIDENCE:
        return None, confidence
    return to_command(text, intent), confidence


def compare():
    """AI off vs AI on on the test sentences (the model never trained on them).

    AI off = the normal CLI: it only understands a sentence whose first word is the command.
    """
    rows = load_data()
    mine = [r for r in rows if r["split"] == "test" and r["source"] == "handwritten"]
    real = [r for r in rows if r["split"] == "test" and r["source"] == "nl2bash"]

    def percent(good, total):
        return round(100 * good / len(total), 1)

    off = sum(1 for r in mine if r["text"].split()[0] == r["label"])
    on = sum(1 for r in mine if predict(r["text"])[0] == r["label"])
    on_real = sum(1 for r in real if predict(r["text"])[0] == r["label"])
    return {"metric": "commands understood (%)", "off": percent(off, mine), "on": percent(on, mine),
            "real_sentences_on": percent(on_real, real)}


if __name__ == "__main__":
    _model = train()
    print(compare())
