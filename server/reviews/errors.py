"""오류 응답의 모양을 하나로 맞춘다: `{"error": {"code", "message", ...}}`."""

from __future__ import annotations

from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response


class ReviewError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, extra


def body(code: str, message: str, **extra) -> dict:
    return {"error": {"code": code, "message": message, **extra}}


def handle(error: Exception, context: dict) -> Response | None:
    if isinstance(error, ReviewError):
        return Response(body(error.code, error.message, **error.extra), status=error.status)
    if isinstance(error, (Http404, exceptions.NotFound)):
        return Response(body("NOT_FOUND", "찾을 수 없습니다."), status=404)
    if isinstance(error, exceptions.ValidationError):
        return Response(body("INVALID_INPUT", _first(error.detail), fields=error.detail), status=400)
    if isinstance(error, exceptions.Throttled):
        wait = int(error.wait or 60)
        response = Response(
            body("TOO_MANY_REQUESTS", f"요청이 많습니다. {wait}초 뒤에 다시 시도해 주세요.", retry_after=wait),
            status=429,
        )
        response["Retry-After"] = str(wait)
        return response
    if isinstance(error, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return Response(body("LOGIN_REQUIRED", "로그인이 필요합니다."), status=401)
    if isinstance(error, exceptions.PermissionDenied):
        return Response(body("FORBIDDEN", "이 작업을 할 권한이 없습니다."), status=403)
    if isinstance(error, exceptions.APIException):
        return Response(body("BAD_REQUEST", str(error.detail)), status=error.status_code)
    return None


def _first(detail) -> str:
    """필드별 오류 가운데 첫 문장. 화면에는 이 한 줄을 보인다."""
    while isinstance(detail, (dict, list)) and detail:
        detail = next(iter(detail.values())) if isinstance(detail, dict) else detail[0]
    return str(detail) if detail else "입력을 확인해 주세요."
