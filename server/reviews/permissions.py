from __future__ import annotations

import uuid

from django.conf import settings
from rest_framework.permissions import BasePermission


class DemoOrLoggedIn(BasePermission):
    """데모 모드면 누구나, 아니면 로그인한 사람만."""

    def has_permission(self, request, view) -> bool:
        return settings.DEMO_MODE or request.user.is_authenticated


def workspace_of(request) -> str:
    """이력을 나누는 단위. 로그인했으면 계정, 데모면 브라우저 세션이다.

    세션 키를 쓰지 않고 임의값을 세션에 담는다. 로그인할 때 세션 키가 바뀌기 때문이다.
    """
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    if "workspace" not in request.session:
        request.session["workspace"] = uuid.uuid4().hex
    return f"demo:{request.session['workspace']}"
