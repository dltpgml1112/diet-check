"""모델 준비와 호출. 시간 초과와 재시도, 답의 형식 확인을 여기서 끝낸다."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from pydantic import BaseModel, ValidationError

TIMEOUT = "LLM_TIMEOUT"
RATE_LIMITED = "LLM_RATE_LIMITED"
REJECTED = "LLM_REJECTED"
UNAVAILABLE = "LLM_UNAVAILABLE"
BAD_OUTPUT = "LLM_BAD_OUTPUT"

_FENCE = re.compile(r"\A```(?:json)?\s*|\s*```\Z")


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Reply[T: BaseModel]:
    value: T
    latency_ms: int
    input_tokens: int
    output_tokens: int
    calls: int


def gemini(model: str, api_key: str, timeout: float, max_retries: int) -> BaseChatModel:
    # 샘플 모드에서는 이 패키지를 읽지 않는다. 첫 응답이 느려지고 메모리를 쓴다.
    from langchain_google_genai import ChatGoogleGenerativeAI

    # 온도는 넘기지 않는다. 이 모델은 값을 받지 않고 경고만 낸다.
    return ChatGoogleGenerativeAI(model=model, google_api_key=api_key, timeout=timeout, max_retries=max_retries)


def ask[T: BaseModel](model: BaseChatModel, messages: list[BaseMessage], schema: type[T]) -> Reply[T]:
    """형식에 맞는 답을 받는다. 형식이 틀리면 한 번 더 묻는다."""
    started = time.perf_counter()
    bound = model
    if model._llm_type != "dietcheck-sample":
        bound = model.bind(response_mime_type="application/json", response_schema=schema.model_json_schema())
    tokens_in = tokens_out = 0
    problem = ""
    for call in (1, 2):
        try:
            message = bound.invoke(messages)
        except Exception as error:  # noqa: BLE001 - 제공자마다 예외가 달라 여기서 한 이름으로 모은다
            raise classify(error) from error
        usage = message.usage_metadata or {}
        tokens_in += usage.get("input_tokens", 0)
        tokens_out += usage.get("output_tokens", 0)
        try:
            value = schema.model_validate(json.loads(_FENCE.sub("", str(message.text).strip())))
        except (json.JSONDecodeError, ValidationError) as error:
            problem = type(error).__name__
            continue
        elapsed = round((time.perf_counter() - started) * 1000)
        return Reply(value, elapsed, tokens_in, tokens_out, call)
    raise LLMError(BAD_OUTPUT, f"모델 답이 정해진 형식이 아니다({problem}).")


def classify(error: Exception) -> LLMError:
    """오류 문구에는 요청 주소나 키가 섞일 수 있어 그대로 남기지 않는다."""
    if isinstance(error, LLMError):
        return error
    chain: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and len(chain) < 6:
        chain.append(current)
        current = current.__cause__ or current.__context__
    names = " ".join(type(e).__name__ for e in chain)
    text = " ".join(str(e) for e in chain)
    code = next((int(c) for e in chain if isinstance(c := getattr(e, "code", None), int)), None)
    if "Timeout" in names or code == 504 or "DEADLINE_EXCEEDED" in text:
        return LLMError(TIMEOUT, "모델이 제한 시간 안에 답하지 않았다.")
    if code == 429 or "RESOURCE_EXHAUSTED" in text:
        return LLMError(RATE_LIMITED, "모델 호출 한도를 넘었다.")
    if code in (400, 401, 403, 404):
        return LLMError(REJECTED, f"모델이 요청을 받지 않았다(HTTP {code}). 키와 모델 이름을 확인한다.")
    return LLMError(UNAVAILABLE, f"모델을 부르지 못했다({type(error).__name__}).")
