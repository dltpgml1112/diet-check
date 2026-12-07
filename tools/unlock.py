"""잠근 핵심을 열고 다시 잠근다.

    uv run --with cryptography tools/unlock.py            열쇠를 물어본다
    DIETCHECK_CORE_KEY=... uv run --with cryptography tools/unlock.py
    uv run --with cryptography tools/unlock.py --lock     풀린 파일을 지우고 대체 파일을 되돌린다

`core.locked` 는 첫 줄이 머리말(JSON), 나머지가 AES-256-GCM 으로 잠근 tar.gz 다. 머리말도 함께 인증하므로
한 글자라도 바뀌면 열리지 않는다. 방식 이름과 열쇠 번호를 머리말에 적어 두어 나중에 다른 방식으로 바꿀 수 있다.
"""

from __future__ import annotations

import base64
import getpass
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPENED = ROOT / ".unlocked"
PREFIX = "dck1_"


def unlock() -> int:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    header, _, body = (ROOT / "core.locked").read_bytes().partition(b"\n")
    info = json.loads(header)
    if info["alg"] != "AES-256-GCM":
        print(f"모르는 방식입니다: {info['alg']}")
        return 2
    text = os.environ.get("DIETCHECK_CORE_KEY") or getpass.getpass(f"열쇠({info['kid']}): ")
    try:
        key = base64.urlsafe_b64decode(text.strip().removeprefix(PREFIX) + "=")
        plain = AESGCM(key).decrypt(base64.b64decode(info["nonce"]), body, header)
    except (ValueError, InvalidTag):
        print("열쇠가 맞지 않거나 파일이 바뀌었습니다.")
        return 1
    with tarfile.open(fileobj=io.BytesIO(plain), mode="r:gz") as bundle:
        names = bundle.getnames()
        # 중간에 끊겨도 다시 잠글 수 있게 목록부터 적는다.
        OPENED.write_text(json.dumps(names), encoding="utf-8")
        bundle.extractall(ROOT, filter="data")
    print(f"{info['files']}개 파일을 제자리에 풀었습니다. 커밋하기 전에 --lock 으로 다시 잠그세요.")
    return 0


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def lock() -> int:
    if not OPENED.exists():
        print("열린 적이 없습니다.")
        return 0
    names = json.loads(OPENED.read_text(encoding="utf-8"))
    committed = set(git("-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", "HEAD").splitlines())
    for name in names:
        if name in committed:
            git("restore", "--source=HEAD", "--staged", "--worktree", "--", name)
        else:
            git("rm", "--cached", "-q", "--ignore-unmatch", "--", name)
            (ROOT / name).unlink(missing_ok=True)
    left = git("status", "--porcelain", "--ignored", "--", *names)
    if left:
        print("남은 파일이 있습니다. 직접 확인해 주세요.\n" + left)
        return 1
    OPENED.unlink()
    print(f"{len(names)}개 파일을 다시 잠갔습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(lock() if "--lock" in sys.argv[1:] else unlock())
