"""문서의 ERD 가 실제 모델과 같은지 본다. 모델을 고치고 그림을 안 고치면 실패한다."""

from __future__ import annotations

import re
from pathlib import Path

from django.apps import apps
from django.db import models

TEXT = (Path(__file__).resolve().parents[2] / "docs" / "ERD.md").read_text(encoding="utf-8")
DIAGRAM = TEXT.split("```mermaid")[1].split("```")[0]
MODELS = {m.__name__: m for app in ("catalog", "reviews") for m in apps.get_app_config(app).get_models()}


def test_표와_필드가_모델과_같다():
    drawn = {
        name: re.findall(r"^\s+\w+ (\w+)", body, re.M)
        for name, body in re.findall(r"^    (\w+) \{\n(.*?)^    \}", DIAGRAM, re.M | re.S)
    }
    actual = {name: [f.name for f in m._meta.concrete_fields] for name, m in MODELS.items()}
    assert drawn == actual


def test_관계가_모델과_같다():
    drawn = {(a, b): left for a, left, b in re.findall(r"^    (\w+) (\S\S)--\S\S (\w+) :", DIAGRAM, re.M)}
    actual = {
        (field.related_model.__name__, name): "|o" if field.null else "||"
        for name, model in MODELS.items()
        for field in model._meta.concrete_fields
        if isinstance(field, models.ForeignKey)
    }
    assert drawn == actual


def test_적어_둔_제약이_실제로_있다():
    named = set(re.findall(r"`([a-z_]+)`", TEXT.split("## DB 가 직접 막는 것")[1].split("## ")[0]))
    assert named <= {c.name for m in MODELS.values() for c in m._meta.constraints}
    assert len(named) == 8
