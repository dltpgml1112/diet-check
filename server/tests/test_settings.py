"""밖에 띄울 때 위험한 설정으로는 시작하지 않는다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parent.parent


def start(**env: str) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "HTTPS_"))}
    return subprocess.run(
        [sys.executable, "-c", "import config.settings as s; print(s.DEBUG)"],
        cwd=SERVER,
        env=base | {"PYTHONUTF8": "1"} | env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_로컬_기본값으로는_시작한다():
    assert start().returncode == 0


@pytest.mark.parametrize(
    "env",
    [
        {"DJANGO_DEBUG": "0"},
        {"DJANGO_DEBUG": "0", "HTTPS_ONLY": "1", "DJANGO_SECRET_KEY": "local-only-change-before-deploying"},
    ],
    ids=["비밀키가 없다", "예시 비밀키 그대로다"],
)
def test_비밀키가_없거나_예시_그대로면_멈춘다(env):
    done = start(**env)
    assert done.returncode != 0
    assert "DJANGO_SECRET_KEY" in done.stderr
