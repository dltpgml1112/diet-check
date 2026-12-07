"""검토 흐름. 근거 검색과 검토 판단을 다른 에이전트가 맡고 코드가 사이에서 확인한다.

    multi   research → retrieve → judge → verify ┬→ 끝
                ↑__________ 근거가 모자람 ________┤
                             ↑__ 답이 어긋남 _____┘   (한 번만)
    single  retrieve → judge → verify → 끝
    rules   judge → verify → 끝

`single` 은 광고 문구를 그대로 검색어로 쓰고 모델을 한 번 부른다. 같은 문단 색인, 같은 판단
프롬프트, 같은 코드 검사를 쓰므로 차이는 검색어를 바꾸는 단계와 돌려보내기에서만 나온다.
"""

from __future__ import annotations

import operator
import time
from collections.abc import Iterator
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from . import baseline, gate, llm, prompts, types
from .retrieval import PassageRetriever

MAX_ATTEMPTS = 2


class State(TypedDict, total=False):
    attempt: int
    pending: list[int]
    queries: dict[int, list[str]]
    evidence: dict[int, list[int]]
    feedback: dict[int, str]
    pinned: dict[int, list[int]]
    next: str
    judged: dict[int, types.Judgement]
    raw: dict[int, types.Judgement]
    settled: Annotated[dict[int, types.Judgement], operator.or_]
    steps: Annotated[list[types.Step], operator.add]
    error: str


class Reviewer:
    """제품 하나와 문구 목록을 받아 검토한다. `stream` 은 단계가 끝날 때마다 기록을 낸다."""

    def __init__(
        self,
        method: str,
        context: types.ProductContext,
        claims: list[types.Claim],
        model: BaseChatModel | None = None,
        k: int = 5,
    ):
        if method not in types.METHODS:
            raise ValueError(f"모르는 방식: {method}")
        if method != types.RULES and model is None:
            raise ValueError("모델이 필요한 방식이다.")
        self.method = method
        self.context = context
        self.claims = {c.id: c for c in claims}
        self.model = model
        self.retriever = PassageRetriever(passages=context.passages, k=k)
        self.result = types.RunResult([], [])

    def run(self) -> types.RunResult:
        for _ in self.stream():
            pass
        return self.result

    def stream(self) -> Iterator[types.Step]:
        state: State = {
            "attempt": 1,
            "pending": list(self.claims),
            "queries": {},
            "evidence": {},
            "feedback": {},
            "pinned": {},
            "settled": {},
            "steps": [],
            "error": "",
        }
        for update in self._graph().stream(state, stream_mode="updates"):
            for change in update.values():
                self._collect(change)
                yield from change.get("steps", [])
        if not self.result.error_code:
            self.result.judgements.sort(key=lambda j: j.claim_id)

    def _collect(self, change: State) -> None:
        self.result.steps.extend(change.get("steps", []))
        self.result.evidence.update(change.get("evidence", {}))
        self.result.judgements.extend(change.get("settled", {}).values())
        for claim_id, judgement in change.get("raw", {}).items():
            self.result.raw.setdefault(claim_id, judgement)
        self.result.error_code = change.get("error") or self.result.error_code

    # --- 그래프 ---------------------------------------------------------------

    def _graph(self):
        builder = StateGraph(State)
        first = {types.MULTI: "research", types.SINGLE: "retrieve", types.RULES: "judge"}[self.method]
        builder.add_edge(START, first)
        builder.add_node("judge", self._judge_by_rules if self.method == types.RULES else self._judge)
        builder.add_node("verify", self._verify)
        if self.method == types.MULTI:
            builder.add_node("research", self._research)
            builder.add_conditional_edges("research", _unless_error("retrieve"), ["retrieve", END])
        if self.method != types.RULES:
            builder.add_node("retrieve", self._retrieve)
            builder.add_edge("retrieve", "judge")
        builder.add_conditional_edges("judge", _unless_error("verify"), ["verify", END])
        if self.method == types.MULTI:
            builder.add_conditional_edges("verify", lambda s: s["next"], ["research", "judge", END])
        else:
            builder.add_edge("verify", END)
        return builder.compile()

    def _pending(self, state: State) -> list[types.Claim]:
        return [self.claims[i] for i in state["pending"]]

    # --- 에이전트 1: 근거 검색 --------------------------------------------------

    def _research(self, state: State) -> State:
        claims = self._pending(state)
        step = types.Step(
            "research",
            attempt=state["attempt"],
            input={"claims": [c.id for c in claims], "feedback": _keys(state["feedback"])},
        )
        try:
            reply = llm.ask(
                self.model,
                prompts.research_messages(self.context, claims, state["feedback"]),
                prompts.ResearchOutput,
            )
        except llm.LLMError as error:
            return _failed(step, error)
        _measure(step, reply)
        planned = {c.claim_id: c.queries for c in reply.value.claims if c.claim_id in state["pending"]}
        queries = {**state["queries"], **{c.id: planned.get(c.id, [c.text]) for c in claims}}
        step.output = {"queries": {str(c.id): queries[c.id] for c in claims}}
        return {"queries": queries, "steps": [step]}

    def _retrieve(self, state: State) -> State:
        """코드가 한다. 에이전트가 쓴 검색어와 광고 원문을 함께 넣어 문단을 고른다."""
        started = time.perf_counter()
        found: dict[int, list[int]] = {}
        for claim in self._pending(state):
            queries = [claim.text, *state["queries"].get(claim.id, [])]
            hits = [d.metadata["passage_id"] for d in self.retriever.invoke("\n".join(queries))]
            # 다시 찾을 때는 앞서 찾은 것과 검사가 짚어 준 문단을 잃지 않는다.
            kept = [*state["pinned"].get(claim.id, []), *hits, *state["evidence"].get(claim.id, [])]
            found[claim.id] = list(dict.fromkeys(kept))
        step = types.Step(
            "retrieve",
            attempt=state["attempt"],
            input={"claims": list(found), "top_k": self.retriever.k},
            output={"passages": _keys(found)},
            latency_ms=_since(started),
        )
        return {"evidence": {**state["evidence"], **found}, "steps": [step]}

    # --- 에이전트 2: 검토 판단 --------------------------------------------------

    def _judge(self, state: State) -> State:
        claims = self._pending(state)
        step = types.Step(
            "judge",
            attempt=state["attempt"],
            input={
                "claims": [c.id for c in claims],
                "passages": _keys({c.id: state["evidence"][c.id] for c in claims}),
                "feedback": _keys(state["feedback"]),
            },
        )
        try:
            reply = llm.ask(
                self.model,
                prompts.judge_messages(self.context, claims, state["evidence"], state["feedback"]),
                prompts.JudgeOutput,
            )
        except llm.LLMError as error:
            return _failed(step, error)
        _measure(step, reply)
        judged = {r.claim_id: r.to_judgement() for r in reply.value.results if r.claim_id in state["pending"]}
        step.output = {"verdicts": {str(i): j.verdict for i, j in judged.items()}}
        return {"judged": judged, "raw": judged, "steps": [step]}

    def _judge_by_rules(self, state: State) -> State:
        started = time.perf_counter()
        functions = baseline.functions_from(self.context.passages)
        judged = {c.id: baseline.judge_claim(c, functions, self.context.passages) for c in self._pending(state)}
        everything = [p.id for p in self.context.functions]
        step = types.Step(
            "judge",
            input={"claims": list(judged)},
            output={"verdicts": {str(i): j.verdict for i, j in judged.items()}},
            latency_ms=_since(started),
        )
        return {
            "judged": judged,
            "raw": judged,
            "evidence": {i: everything for i in judged},
            "steps": [step],
        }

    # --- 코드 검사 -------------------------------------------------------------

    def _verify(self, state: State) -> State:
        started = time.perf_counter()
        settled: dict[int, types.Judgement] = {}
        problems: dict[int, gate.Problem] = {}
        for claim in self._pending(state):
            judgement = state["judged"].get(claim.id)
            allowed = state["evidence"].get(claim.id, [])
            problem = gate.check(claim, judgement, self.context, allowed)
            if problem:
                problems[claim.id] = problem
            else:
                settled[claim.id] = gate.settle(claim, judgement, self.context, allowed)

        retry = bool(problems) and self.method == types.MULTI and state["attempt"] < MAX_ATTEMPTS
        if not retry:
            settled.update({i: gate.hold(self.claims[i], p) for i, p in problems.items()})
        step = types.Step(
            "verify",
            status="RETRY" if retry else "OK",
            attempt=state["attempt"],
            input={"claims": state["pending"]},
            output={
                "confirmed": [i for i, j in settled.items() if j.verdict != types.HOLD],
                "held": [i for i, j in settled.items() if j.verdict == types.HOLD],
                "returned": {str(i): p.message for i, p in problems.items()},
            },
            failure_reason=next(iter(problems.values())).message if problems else "",
            latency_ms=_since(started),
        )
        change: State = {"settled": settled, "steps": [step], "next": END}
        if retry:
            needs_evidence = any(p.kind == gate.EVIDENCE for p in problems.values())
            change |= {
                "next": "research" if needs_evidence else "judge",
                "attempt": state["attempt"] + 1,
                "pending": list(problems),
                "feedback": {i: p.message for i, p in problems.items()},
                "pinned": {i: list(p.passage_ids) for i, p in problems.items()},
            }
        return change


def _unless_error(target: str):
    return lambda state: END if state.get("error") else target


def _failed(step: types.Step, error: llm.LLMError) -> State:
    step.status, step.failure_reason = "FAILED", str(error)
    return {"steps": [step], "error": error.code}


def _measure(step: types.Step, reply: llm.Reply) -> None:
    step.latency_ms, step.calls = reply.latency_ms, reply.calls
    step.input_tokens, step.output_tokens = reply.input_tokens, reply.output_tokens


def _keys(values: dict) -> dict[str, object]:
    return {str(key): value for key, value in values.items()}


def _since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
