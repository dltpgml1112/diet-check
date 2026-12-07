"""정답셋으로 세 방식을 같은 조건에서 비교한다.

    python manage.py evaluate                                  키 없이 샘플 모드로
    LLM_PROVIDER=gemini python manage.py evaluate --out ...    실제 모델로

제품 식별은 세 방식이 같은 코드를 쓰므로 한 번만 잰다. 결과 파일에는 문구마다 정답, 판정, 인용이
그대로 들어가서 어떤 문구를 왜 틀렸는지 따라갈 수 있다.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from catalog.models import DataSnapshot, Product
from engine import gate, identify, llm, types
from engine.graph import Reviewer
from engine.metrics import ClaimRecord, latency, ratio, verdict_scores
from engine.prompts import PROMPT_VERSION
from engine.retrieval import PassageRetriever
from engine.text import find_span
from reviews import services

GOLD = settings.REPO_ROOT / "evaluation" / "gold"
TRANSIENT = (llm.TIMEOUT, llm.RATE_LIMITED, llm.UNAVAILABLE)
OUTCOME = {identify.EXACT: "CONFIRMED", identify.UNRESOLVED: "UNIDENTIFIED"}


class Command(BaseCommand):
    help = "정답셋으로 식별과 세 검토 방식을 평가한다."

    def add_arguments(self, parser):
        parser.add_argument("--methods", nargs="+", default=list(types.METHODS), choices=types.METHODS)
        parser.add_argument("--gold", type=Path, default=GOLD, help="identification.json 과 claims.json 이 있는 폴더")
        parser.add_argument("--out", type=Path, help="결과를 쓸 JSON 파일")
        parser.add_argument("--split", choices=["dev", "test", "all"], default="all", help="개발용이나 시험용 제품만")
        parser.add_argument("--limit", type=int, help="앞에서부터 이만큼의 제품만")
        parser.add_argument("--price", nargs=2, type=float, metavar=("IN", "OUT"), help="100만 토큰당 달러(입력 출력)")
        parser.add_argument("--delay", type=float, default=0, help="검토 사이에 쉬는 초. 호출 한도가 낮을 때 쓴다.")
        parser.add_argument("--min-accuracy", type=float, help="이보다 낮으면 실패로 끝낸다. CI 회귀 검사용")

    def handle(self, *args, **options):
        snapshot = DataSnapshot.objects.order_by("-id").first()
        if snapshot is None:
            raise CommandError("적재된 데이터가 없다. 먼저 `manage.py load_catalog` 을 돌린다.")
        report = {
            "measured_at": timezone.localtime().isoformat(timespec="seconds"),
            "commit": _commit(),
            "data": str(snapshot),
            "provider": settings.LLM_PROVIDER,
            "model": "" if settings.LLM_PROVIDER == "sample" else settings.GEMINI_MODEL,
            "prompt_version": PROMPT_VERSION,
            "top_k": settings.RETRIEVAL_TOP_K,
            "split": options["split"],
            "gold": {},
        }
        identification = self._gold(options["gold"] / "identification.json", report)
        if identification:
            report["identification"] = evaluate_identification(identification["cases"])
            self._show_identification(report["identification"])
        claims = self._gold(options["gold"] / "claims.json", report)
        if claims:
            cases = [c for c in claims["cases"] if options["split"] in ("all", c["split"])][: options["limit"]]
            report["products"], report["claims"] = len(cases), sum(len(c["claims"]) for c in cases)
            report["retrieval"] = evaluate_retrieval(cases)
            self._show_retrieval(report["retrieval"])
            report["methods"] = {}
            for method in options["methods"]:
                report["methods"][method] = self._evaluate_method(method, cases, options["delay"])
                if options["price"] and settings.LLM_PROVIDER != "sample":
                    report["price_per_million"] = options["price"]
                    _add_cost(report["methods"][method], options["price"], len(cases))
            self._show_methods(report["methods"])

        if options["out"]:
            options["out"].parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(report, ensure_ascii=False, indent=1, default=str) + "\n"
            options["out"].write_bytes(text.encode())
            self.stdout.write(f"\n결과: {options['out']}")
        self._check(report, options["min_accuracy"])

    def _gold(self, path: Path, report: dict) -> dict | None:
        if not path.exists():
            return None
        body = json.loads(path.read_text(encoding="utf-8"))
        report["gold"][path.name] = {"version": body["version"], "cases": len(body["cases"])}
        return body

    def _evaluate_method(self, method: str, cases: list[dict], delay: float) -> dict:
        records: list[ClaimRecord] = []
        times: list[int] = []
        failed: list[dict] = []
        tokens_in = tokens_out = calls = returned = recovered = retried = 0
        for case in cases:
            result, elapsed, context = run_case(method, case)
            # 제공자가 잠깐 막힌 것은 방식의 성적이 아니다. 쉬었다가 다시 돌리고 횟수를 남긴다.
            for wait in (15, 30, 60):
                if result.error_code not in TRANSIENT:
                    break
                retried += 1
                time.sleep(wait)
                result, elapsed, context = run_case(method, case)
            times.append(elapsed)
            calls += result.llm_calls if settings.LLM_PROVIDER != "sample" else 0
            tokens_in += sum(s.input_tokens for s in result.steps)
            tokens_out += sum(s.output_tokens for s in result.steps)
            first = next((s for s in result.steps if s.role == "verify"), None)
            sent_back = set(first.output["returned"]) if first else set()
            returned += len(sent_back)
            recovered += sum(
                1
                for j in result.judgements
                if str(j.claim_id) in sent_back
                and j.hold_reason not in (types.HOLD_CHECK_FAILED, types.HOLD_UNVERIFIED)
            )
            if result.error_code:
                failed.append({"case": case["id"], "error": result.error_code})
                self.stderr.write(f"{method} {case['id']}: {result.error_code}")
            else:
                records += [_record(case, claim, result, context) for claim in case["claims"]]
            if delay:
                time.sleep(delay)
        categories = sorted({r.category for r in records})
        return {
            "scores": verdict_scores(records),
            "by_category": {c: verdict_scores([r for r in records if r.category == c]) for c in categories},
            "latency_per_review": latency(times),
            "llm_calls": calls,
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "returned_by_check": returned,
            "recovered_after_return": recovered,
            "retried_after_provider_error": retried,
            "failed_cases": failed,
            "records": [asdict(r) for r in records],
        }

    # --- 화면 출력 --------------------------------------------------------------

    def _show_identification(self, result: dict) -> None:
        self.stdout.write(
            f"제품 식별 {result['correct']}/{result['total']} 일치, 잘못 확정 {result['wrong_confirmations']}건"
        )
        for miss in result["misses"]:
            self.stdout.write(f"  {miss['id']} {miss['product_query']}: 정답 {miss['expected']}, 결과 {miss['actual']}")

    def _show_retrieval(self, result: dict) -> None:
        recall = ", ".join(f"{k}위 안 {_percent(v)}" for k, v in result["recall_at"].items())
        self.stdout.write(f"문구 그대로 검색할 때 정답 근거 {result['evidence']}개: {recall}, MRR {result['mrr']}")

    def _show_methods(self, methods: dict) -> None:
        rows = [
            ("판정 정확도", lambda m: _percent(m["scores"]["accuracy"])),
            ("macro-F1", lambda m: m["scores"]["macro_f1"]),
            ("잘못된 지적", lambda m: f"{m['scores']['false_accusations']}건"),
            ("넓음 재현율", lambda m: _percent(m["scores"]["overreach_recall"])),
            ("보류 재현율", lambda m: _percent(m["scores"]["hold_recall"])),
            ("유형 일치", lambda m: _percent(m["scores"]["issue_match"])),
            ("정답 근거 검색률", lambda m: _percent(m["scores"]["evidence_recall"])),
            ("인용 정확도(검사 전)", lambda m: _percent(m["scores"]["citation_accuracy_before_check"])),
            ("검사가 돌려보냄", lambda m: f"{m['returned_by_check']}건"),
            ("검토당 중앙값", lambda m: f"{m['latency_per_review'].get('median_ms', 0):,}ms"),
            ("모델 호출", lambda m: f"{m['llm_calls']}회"),
            ("토큰 입력/출력", lambda m: f"{m['input_tokens']:,}/{m['output_tokens']:,}"),
            (
                "검토 1,000건 비용",
                lambda m: f"${m['usd_per_1000_reviews']:.2f}" if "usd_per_1000_reviews" in m else "-",
            ),
        ]
        self.stdout.write("\n" + "\t".join(["지표", *methods]))
        for label, value in rows:
            self.stdout.write("\t".join([label, *(str(value(m)) for m in methods.values())]))

    def _check(self, report: dict, minimum: float | None) -> None:
        if minimum is None:
            return
        problems = []
        if report.get("identification", {}).get("wrong_confirmations"):
            problems.append("다른 제품으로 확정한 식별이 있다")
        for method, result in report.get("methods", {}).items():
            accuracy = result["scores"]["accuracy"] or 0
            if accuracy < minimum or result["failed_cases"]:
                problems.append(f"{method}: 정확도 {accuracy}, 실패 {len(result['failed_cases'])}건")
        if problems:
            raise CommandError("; ".join(problems))


def evaluate_identification(cases: list[dict]) -> dict:
    misses, wrong = [], 0
    by_category: dict[str, list[bool]] = {}
    for case in cases:
        result = services.identify_product(case["product_query"], case["company"])
        actual = OUTCOME.get(result.status, "CANDIDATES")
        confirmed = result.best.row.report_no if actual == "CONFIRMED" else None
        shown = {c.row.report_no for c in result.candidates[: services.CANDIDATE_LIMIT]}
        right = actual == case["expected"]
        if actual == "CONFIRMED":
            right = right and confirmed == case.get("report_no")
            wrong += confirmed != case.get("report_no")
        elif actual == "CANDIDATES":
            right = right and set(case.get("candidates", [])) <= shown
        by_category.setdefault(case["category"], []).append(right)
        if not right:
            misses.append({**case, "actual": actual, "confirmed": confirmed})
    return {
        "total": len(cases),
        "correct": len(cases) - len(misses),
        "accuracy": ratio(len(cases) - len(misses), len(cases)),
        "wrong_confirmations": wrong,
        "by_category": {c: {"total": len(v), "correct": sum(v)} for c, v in by_category.items()},
        "misses": misses,
    }


def evaluate_retrieval(cases: list[dict]) -> dict:
    """검색기만 잰다. 질의는 광고 문구 그대로이고, 기능성 문단을 채워 넣는 단계는 뺀다."""
    ranks: list[int | None] = []
    sizes: list[int] = []
    for case in cases:
        context = services.context_for(Product.objects.get(report_no=case["report_no"]))
        retriever = PassageRetriever(passages=context.passages)
        for claim in case["claims"]:
            ranked = [passage for passage, _ in retriever.rank([claim["text"]])]
            for quote in claim["evidence"]:
                sizes.append(len(context.passages))
                ranks.append(next((i for i, p in enumerate(ranked, 1) if find_span(quote, p.text)), None))
    return {
        "evidence": len(ranks),
        "passages_per_product": round(sum(sizes) / len(sizes), 1) if sizes else 0,
        "recall_at": {k: ratio(sum(1 for r in ranks if r and r <= k), len(ranks)) for k in (1, 3, 5)},
        "mrr": ratio(sum(1 / r for r in ranks if r), len(ranks)),
    }


def run_case(method: str, case: dict) -> tuple[types.RunResult, int, types.ProductContext]:
    product = Product.objects.get(report_no=case["report_no"])
    context = services.context_for(product)
    claims = [types.Claim(c["id"], c["text"], 0, len(c["text"])) for c in case["claims"]]
    model = None if method == types.RULES else services.chat_model()
    started = time.perf_counter()
    result = Reviewer(method, context, claims, model, settings.RETRIEVAL_TOP_K).run()
    return result, round((time.perf_counter() - started) * 1000), context


def _record(case: dict, claim: dict, result: types.RunResult, context: types.ProductContext) -> ClaimRecord:
    final = next(j for j in result.judgements if j.claim_id == claim["id"])
    raw = result.raw.get(claim["id"])
    given = result.evidence.get(claim["id"], [])
    wanted = claim.get("evidence", [])
    found = [q for q in wanted if any(find_span(q, context.by_id[pid].text) for pid in given)]
    return ClaimRecord(
        case_id=case["id"],
        claim_id=claim["id"],
        text=claim["text"],
        category=claim["category"],
        gold_verdict=claim["verdict"],
        gold_issues=claim.get("issues", []),
        verdict=final.verdict,
        issues=final.issues,
        hold_reason=final.hold_reason,
        raw_verdict=raw.verdict if raw else "",
        evidence_needed=len(wanted),
        evidence_found=len(found),
        raw_citations=len(raw.citations) if raw else 0,
        raw_citations_verified=len(gate.verified_citations(raw, context, given)) if raw else 0,
        detail={
            "product": case["product"],
            "rationale": final.rationale,
            "suggestion": final.suggestion,
            "citations": [c.quote for c in final.citations],
        },
    )


def _add_cost(result: dict, price: list[float], reviews: int) -> None:
    usd = (result["input_tokens"] * price[0] + result["output_tokens"] * price[1]) / 1_000_000
    result["usd"] = round(usd, 5)
    result["usd_per_1000_reviews"] = round(usd / reviews * 1000, 3)


def _percent(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.1f}%"


def _commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=settings.BASE_DIR, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
