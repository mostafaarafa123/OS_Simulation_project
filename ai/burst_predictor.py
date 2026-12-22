"""Johnny Emad - AI bonus for the scheduler service.

Idea:  SJF and SRTF need the burst time of every process, but a real OS does not know it.
       A regression model predicts the next burst of a program from its past bursts.
Model: Random Forest. All bursts are divided by the average of the past bursts, so the model
       learns the shape (steady, growing, short-long-short...) and works for any size.
Proof: average waiting time of SJF on the same simulated work (compare()):
       AI off = the textbook guess, exponential averaging. AI on = this model.

    python -m ai.burst_predictor        # train, save ai/models/scheduler.joblib, print the results
"""
import random

from ai.common import load_model, save_model

MODEL_NAME = "scheduler"
FIRST_GUESS = 10        # for a program that never ran before
KINDS = ("steady", "growing", "alternating", "random")


def program_bursts(kind, n, rng):
    """n bursts in a row of one simulated program. This is made-up data, not measured programs."""
    base = rng.uniform(3, 40)
    other = base * rng.uniform(1.5, 5)          # alternating: the long half
    growth = rng.uniform(1.05, 1.15)            # growing: 5 to 15 % more every time
    bursts = []
    for i in range(n):
        if kind == "steady":
            value = base
        elif kind == "growing":
            value = base * growth ** i
        elif kind == "alternating":
            value = base if i % 2 else other
        else:
            value = rng.uniform(3, 40)
        bursts.append(max(1, round(value * rng.uniform(0.9, 1.1))))         # 10 % noise
    return bursts


def features(past):
    """Past bursts -> the last 4 of them / their average, and how many we know."""
    average = sum(past) / len(past)
    last = [past[-min(i, len(past))] / average for i in (1, 2, 3, 4)]
    return last + [min(len(past), 10)]


def generate_dataset(n=3000):
    """X = features of the past bursts, y = the next burst / the average of the past ones."""
    rng = random.Random(0)          # fixed seed -> same data every time
    X, y = [], []
    for _ in range(n):
        bursts = program_bursts(rng.choice(KINDS), rng.randint(2, 11), rng)
        past, following = bursts[:-1], bursts[-1]
        X.append(features(past))
        y.append(following * len(past) / sum(past))
    return X, y


def train():
    from sklearn.ensemble import RandomForestRegressor
    X, y = generate_dataset()
    model = RandomForestRegressor(n_estimators=20, min_samples_leaf=5, random_state=0).fit(X, y)
    save_model(model, MODEL_NAME)
    return model


_model = None


def get_model():
    """Load the saved model once (train it the first time)."""
    global _model
    if _model is None:
        _model = load_model(MODEL_NAME) or train()
    return _model


def predict(past):
    """[10, 12, 14, 17] -> about 18: the next burst of a program with these past bursts."""
    if not past:
        return float(FIRST_GUESS)
    return float(get_model().predict([features(past)])[0]) * sum(past) / len(past)


def exponential_average(past, alpha=0.5):
    """The textbook guess without AI: guess = alpha * last burst + (1 - alpha) * old guess."""
    if not past:
        return float(FIRST_GUESS)
    guess = past[0]
    for burst in past[1:]:
        guess = alpha * burst + (1 - alpha) * guess
    return float(guess)


def average_waiting(guess, workloads=100):
    """Average waiting time of SJF when it orders the processes by guess(past, real burst)."""
    from services.scheduler.scheduler import Job, schedule
    rng = random.Random(42)         # not the training seed: the model never saw these programs
    total = 0
    for _ in range(workloads):
        jobs = []
        for pid in range(1, 9):     # 8 processes that arrive close to each other
            bursts = program_bursts(rng.choice(KINDS), rng.randint(3, 11), rng)
            jobs.append(Job(pid, f"P{pid}", rng.randint(0, 10), bursts[-1], 0,
                            guess(bursts[:-1], bursts[-1])))
        total += schedule(jobs, "SJF")["avg_waiting"]
    return round(total / workloads, 2)


def compare():
    """The same 100 workloads with the textbook guess (off) and with the model (on)."""
    return {"metric": "avg waiting time (SJF)",
            "off": average_waiting(lambda past, real: exponential_average(past)),
            "on": average_waiting(lambda past, real: predict(past))}


if __name__ == "__main__":
    _model = train()
    print(compare())
    print("if SJF knew every burst exactly:", average_waiting(lambda past, real: real))
