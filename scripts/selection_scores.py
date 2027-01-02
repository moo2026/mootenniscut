"""Rank takes and measure leave-one-match-out errors. Never edit a cut list."""
import argparse
import json
import math
import sys
from collections import Counter

from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def metrics(counts):
    """Compare on the same labelled takes. Missing denominators stay unknown."""
    kept = counts.get("correct_keep", 0) + counts.get("false_drop", 0)
    dropped = counts.get("correct_drop", 0) + counts.get("false_keep", 0)
    n = kept + dropped
    correct = counts.get("correct_keep", 0) + counts.get("correct_drop", 0)
    return dict(labelled=n, kept=kept, dropped=dropped, accuracy=correct/n if n else None,
                keep_all_accuracy=kept/n if n else None,
                keep_recall=counts.get("correct_keep", 0)/kept if kept else None,
                drop_recall=counts.get("correct_drop", 0)/dropped if dropped else None)


def score(rows):
    seen, labelled, pending = set(), [], []
    features = None
    for row in rows:
        key = row["match"], row["take"]
        if not all(isinstance(v, str) and v.strip() == v and v for v in key) or key in seen:
            raise ValueError("Expected unique canonical string match/take IDs")
        seen.add(key)
        x = row["features"]
        if not isinstance(x, dict) or not x or not all(
            type(v) in (float, int) and math.isfinite(v) for v in x.values()
        ):
            raise ValueError("Expected finite numeric features")
        if features is None:
            features = sorted(x)
        if sorted(x) != features:
            raise ValueError("Feature names changed")
        if row["origin"] == "user" and type(row.get("keep")) is bool:
            labelled.append(row)
        elif row["origin"] in ("automatic", "pending"):
            pending.append(row)
        else:
            raise ValueError("Expected user + boolean keep, automatic, or pending")

    matches = sorted({r["match"] for r in labelled})
    if len(matches) < 2:
        raise ValueError("Need at least two user-labelled matches for holdout")

    def predict(train, test):
        y = [int(r["keep"]) for r in train]
        if len(set(y)) != 2:
            raise ValueError("Each training fold needs both keep and drop labels")
        def matrix(group):
            return [[r["features"][k] for k in features] for r in group]
        a, b = matrix(train), matrix(test)
        models = [
            make_pipeline(StandardScaler(), LogisticRegression(C=.22)),
            ExtraTreesClassifier(n_estimators=240, min_samples_leaf=3, random_state=25),
            RandomForestClassifier(n_estimators=240, min_samples_leaf=3, random_state=19),
        ]
        return sum(m.fit(a, y).predict_proba(b)[:, 1] for m in models) / len(models)

    records, folds = [], {}
    total = Counter(correct_keep=0, correct_drop=0, false_keep=0, false_drop=0)
    for match in sorted({r["match"] for r in rows}):
        test = [r for r in rows if r["match"] == match]
        train = [r for r in labelled if r["match"] != match]
        counts = Counter()
        for row, value in zip(test, predict(train, test)):
            record = dict(match=match, take=row["take"], origin="automatic", score=float(value))
            if row["origin"] == "user":
                decision = "keep" if value >= .5 else "drop"
                result = ("correct_" if (value >= .5) == row["keep"] else "false_") + decision
                record["holdout"] = result
                counts[result] += 1
            records.append(record)
        if counts:
            folds[match] = dict(counts)
            total.update(counts)
    return dict(labelled=len(labelled), unlabelled=len(pending), totals=dict(total),
                by_match=folds, scores=records, metrics=metrics(total),
                metrics_by_match={k: metrics(v) for k,v in folds.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, epilog="Read a JSON array from standard input.")
    parser.parse_args()
    try:
        print(json.dumps(score(json.load(sys.stdin)), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
