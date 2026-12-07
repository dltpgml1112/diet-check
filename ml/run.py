"""기존 규칙, 글자 조각 모델, 파인튜닝한 모델을 같은 시험 세트로 비교한다.

uv run python run.py                 # 씨앗 세 개로 학습하고 비교
uv run python run.py --seeds 1       # 짧게
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.pipeline import make_pipeline

from check_data import problems
from common import DATA, LABELS, ROOT, read_jsonl, scored
from model import BASE, Settings, fit, macro_f1

sys.path.insert(0, str(ROOT.parent / "server"))
from engine.rules import classify_form

TESTS = {"test_real": "실제 적발 문구", "test_gold": "서비스 정답셋 문구"}
RESULT = ROOT.parent / "evaluation" / "results" / "expression-type.json"


def score(rows: list[dict], predicted: list[str]) -> dict:
    gold = [r["label"] for r in rows]
    present = [label for label in LABELS if label in gold]
    each = f1_score(gold, predicted, labels=present, average=None, zero_division=0)
    allowed = [p == r["label"] or p in r["also"] for r, p in zip(rows, predicted, strict=True)]
    return {
        "n": len(rows),
        "macro_f1": round(macro_f1(gold, predicted), 4),
        "accuracy": round(float(np.mean([g == p for g, p in zip(gold, predicted, strict=True)])), 4),
        # 한 문구에 유형이 둘 이상 걸릴 때 그중 하나를 고르면 맞은 것으로 친 값
        "lenient_accuracy": round(float(np.mean(allowed)), 4),
        "f1_by_label": {label: round(float(f), 4) for label, f in zip(present, each, strict=True)},
    }


def difference(rows: list[dict], a: list[str], b: list[str], times: int = 2000) -> dict:
    """a 에서 b 를 뺀 macro-F1 과 95% 구간. 문구를 다시 뽑아 잰다."""
    gold = np.array([r["label"] for r in rows])
    a_, b_ = np.array(a), np.array(b)
    rng = np.random.default_rng(0)
    gaps = []
    for _ in range(times):
        pick = rng.integers(0, len(rows), len(rows))
        gaps.append(macro_f1(list(gold[pick]), list(a_[pick])) - macro_f1(list(gold[pick]), list(b_[pick])))
    low, high = np.percentile(gaps, [2.5, 97.5])
    point = macro_f1(list(gold), a) - macro_f1(list(gold), b)
    return {"gap": round(point, 4), "low": round(float(low), 4), "high": round(float(high), 4)}


def milliseconds(predict, texts: list[str]) -> float:
    """서비스처럼 문구를 하나씩 넣었을 때의 중앙값."""
    predict(texts[:1])
    spent = []
    for text in texts[:60]:
        started = time.perf_counter()
        predict([text])
        spent.append((time.perf_counter() - started) * 1000)
    return round(statistics.median(spent), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--out", type=Path, default=RESULT)
    args = parser.parse_args()

    bad, summary = problems()
    if bad:
        raise SystemExit("자료에 문제가 있어 학습하지 않는다. python check_data.py 로 확인한다.")
    train, dev = read_jsonl(DATA / "train.jsonl"), read_jsonl(DATA / "dev.jsonl")
    tests = {name: scored(read_jsonl(DATA / f"{name}.jsonl")) for name in TESTS}

    def rule(texts: list[str]) -> list[str]:
        return [classify_form(text) for text in texts]

    best = None
    for c in (0.3, 1.0, 3.0, 10.0):
        made = make_pipeline(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), sublinear_tf=True),
            LogisticRegression(C=c, class_weight="balanced", max_iter=2000),
        ).fit([r["text"] for r in train], [r["label"] for r in train])
        value = macro_f1([r["label"] for r in dev], list(made.predict([r["text"] for r in dev])))
        if best is None or value > best[0]:
            best = (value, c, made)

    def ngram(texts: list[str]) -> list[str]:
        return [str(x) for x in best[2].predict(texts)]

    runs = []
    for seed in range(1, args.seeds + 1):
        trained = fit(train, dev, Settings(seed=seed))
        runs.append((max(h["dev_macro_f1"] for h in trained.history), seed, trained))
    # 시험 세트를 보지 않고 개발용 점수로 하나를 고른다.
    chosen = max(runs, key=lambda r: r[0])

    methods = {"rule": rule, "ngram": ngram, "koelectra": chosen[2].predict}
    result = {
        "measured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "machine": f"{platform.processor()} CPU, torch {torch.__version__}",
        "base_model": BASE,
        "data": summary,
        "chosen_seed": chosen[1],
        "seeds": [
            {
                "seed": seed,
                "dev_macro_f1": dev_score,
                "epochs": t.history,
                **{name: score(rows, t.predict([r["text"] for r in rows]))["macro_f1"] for name, rows in tests.items()},
            }
            for dev_score, seed, t in runs
        ],
        "ngram": {"C": best[1], "dev_macro_f1": round(best[0], 4)},
        "cost": {
            "parameters": sum(p.numel() for p in chosen[2].model.parameters()),
            "ms_per_phrase": {n: milliseconds(p, [r["text"] for r in tests["test_gold"]]) for n, p in methods.items()},
        },
        "tests": {},
    }
    for name, rows in tests.items():
        texts = [r["text"] for r in rows]
        predicted = {method: predict(texts) for method, predict in methods.items()}
        gold = [r["label"] for r in rows]
        result["tests"][name] = {
            "title": TESTS[name],
            "labels": dict(Counter(gold)),
            "methods": {method: score(rows, p) for method, p in predicted.items()},
            "koelectra_minus_rule": difference(rows, predicted["koelectra"], predicted["rule"]),
            "koelectra_minus_ngram": difference(rows, predicted["koelectra"], predicted["ngram"]),
            "confusion": {
                method: confusion_matrix(gold, p, labels=list(LABELS)).tolist() for method, p in predicted.items()
            },
            "rows": [
                {"id": r["id"], "text": r["text"], "gold": r["label"], **{m: predicted[m][i] for m in methods}}
                for i, r in enumerate(rows)
            ],
        }
    args.out.write_bytes((json.dumps(result, ensure_ascii=False, indent=1) + "\n").encode())
    show(result)


def show(result: dict) -> None:
    for test in result["tests"].values():
        print(f"\n{test['title']} {sum(test['labels'].values())}개")
        print("유형\t" + "\t".join(test["methods"]))
        for key in ("macro_f1", "accuracy", "lenient_accuracy"):
            print(key + "\t" + "\t".join(f"{m[key]:.3f}" for m in test["methods"].values()))
        for label in test["labels"]:
            print(label + "\t" + "\t".join(f"{m['f1_by_label'][label]:.3f}" for m in test["methods"].values()))
        for pair in ("koelectra_minus_rule", "koelectra_minus_ngram"):
            gap = test[pair]
            print(f"{pair}: {gap['gap']:+.3f} (95% {gap['low']:+.3f} ~ {gap['high']:+.3f})")
    print("\n문구 하나당 ms:", result["cost"]["ms_per_phrase"], "파라미터", result["cost"]["parameters"])


if __name__ == "__main__":
    main()
