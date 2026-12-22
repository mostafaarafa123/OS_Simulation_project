"""Ibrahim Desouky - AI bonus for the ipc service.

Idea:  Classifier picks the fastest method (queue, pipe or shared memory) from message size and frequency
Proof: Average transfer time (AI off vs AI on, shown as a bar chart in the GUI tab)

How:   a decision tree learns from simulated costs (_cost). With the AI on, IPCManager.send()
       asks predict([size, frequency]) and sends the message with that method.

    python -m ai.ipc_model        # train, save ai/models/ipc.joblib, print the results
"""
import random

try:
    from ai.common import load_model, save_model
except Exception:  # ai.common missing -> no saving, predict() uses the rule below
    def load_model(name):
        return None

    def save_model(model, name):
        pass

MODEL_NAME = "ipc"
METHODS = ["queue", "pipe", "shm"]

_model = None   # loaded once; False means "no model available, use the rule"


def _cost(method, size, freq, noise=1.0):
    """Simulated delivery time in ms for one message (size in bytes, freq = messages/second).

    pipe:  tiny start-up cost, but slow per byte        -> best for small, rare messages
    queue: medium start-up (amortised when busy), cheap  -> best for medium, frequent messages
           per byte
    shm:   big set-up cost (amortised when busy), almost -> best for big or very frequent messages
           free per byte
    """
    if method == "pipe":
        base = 0.10 + 0.00006 * size
    elif method == "queue":
        base = 0.15 + 0.00001 * size + 2.0 / (1 + freq)
    else:  # shm
        base = 0.02 + 0.000002 * size + 6.0 / (1 + freq)
    return base * noise


def _best(size, freq):
    """The truly fastest method without noise (also used as the fallback rule)."""
    return min(METHODS, key=lambda m: _cost(m, size, freq))


def _to_list(features):
    """Accept [size, freq] or {"size": ..., "freq": ...}."""
    if isinstance(features, dict):
        return [features["size"], features["freq"]]
    return [features[0], features[1]]


def _random_message(rng):
    size = int(10 ** rng.uniform(1, 5))            # 10 bytes .. 100 KB
    freq = round(10 ** rng.uniform(0, 2.5), 1)     # 1 .. ~300 messages per second
    return size, freq


def generate_dataset(n=1000):
    """Make n rows: X = [size, freq], y = the fastest method for that message."""
    rng = random.Random(0)      # fixed seed -> same data every time
    X, y = [], []
    for _ in range(n):
        size, freq = _random_message(rng)
        costs = {m: _cost(m, size, freq, rng.uniform(0.9, 1.1)) for m in METHODS}   # 10% noise
        X.append([size, freq])
        y.append(min(costs, key=costs.get))
    return X, y


def train():
    """Fit a decision tree on the generated data and save it. Returns None if sklearn is missing."""
    try:
        from sklearn.tree import DecisionTreeClassifier
    except Exception:
        return None
    X, y = generate_dataset()
    model = DecisionTreeClassifier(max_depth=5).fit(X, y)
    save_model(model, MODEL_NAME)
    return model


def predict(features):
    """Return "queue", "pipe" or "shm" for [size, freq] (or a dict with those keys)."""
    global _model
    size, freq = _to_list(features)
    if _model is None:
        try:
            _model = load_model(MODEL_NAME) or train() or False   # trains the first time
        except Exception:
            _model = False
    if _model is False:
        return _best(size, freq)            # no model -> use the rule
    try:
        return str(_model.predict([[size, freq]])[0])
    except Exception:
        return _best(size, freq)


def compare():
    """Same 200 messages: always queue (off) vs the method predict() picks (on)."""
    rng = random.Random(42)     # fixed seed so the chart does not change on every click
    total_off = 0.0
    total_on = 0.0
    count = 200
    for _ in range(count):
        size, freq = _random_message(rng)
        noise = {m: rng.uniform(0.9, 1.1) for m in METHODS}     # same noise for both runs
        total_off += _cost("queue", size, freq, noise["queue"])
        chosen = predict([size, freq])
        total_on += _cost(chosen, size, freq, noise[chosen])
    return {"metric": "avg delivery time (ms)",
            "off": round(total_off / count, 3),
            "on": round(total_on / count, 3)}


if __name__ == "__main__":
    _model = train()
    print(compare())
