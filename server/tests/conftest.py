"""시험은 저장소에 든 샘플 데이터로 돈다. 외부 호출은 하지 않는다."""

from __future__ import annotations

import json
import uuid

import pytest
from django.core.management import call_command
from django.test import Client

from catalog import services as catalog_services
from engine import types
from reviews import services


@pytest.fixture(autouse=True)
def _local_settings(settings):
    settings.LLM_PROVIDER = "sample"
    settings.DEMO_MODE = True
    settings.ALLOWED_HOSTS = ["testserver", "localhost"]
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}
    chat_model = services.chat_model
    chat_model.cache_clear()
    yield
    chat_model.cache_clear()


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        call_command("load_catalog", verbosity=0)
        catalog_services.name_index()


@pytest.fixture
def api(client):
    return Api(client)


@pytest.fixture
def other_api():
    return Api(Client())


class Api:
    """화면이 하는 것과 같은 순서로 API 를 부른다."""

    def __init__(self, client: Client):
        self.client = client

    def post(self, path: str, body: dict):
        return self.client.post(f"/api/v1/{path}", body, content_type="application/json")

    def get(self, path: str):
        return self.client.get(f"/api/v1/{path}")

    def create(self, query: str, ad_text: str, company: str = "", key: str = ""):
        return self.post(
            "reviews",
            {
                "idempotency_key": key or uuid.uuid4().hex,
                "product_query": query,
                "company": company,
                "ad_text": ad_text,
            },
        )

    def run(self, review_id: str, method: str = "multi") -> list[dict]:
        response = self.post(f"reviews/{review_id}/runs", {"method": method})
        assert response.status_code == 200, response.content
        body = b"".join(response.streaming_content).decode()
        return [json.loads(line) for line in body.splitlines()]


def context(*passages: tuple[str, str], name: str = "시험 제품") -> types.ProductContext:
    """(항목, 글) 목록으로 만든 제품 하나."""
    items = tuple(types.Passage(i, section, "", text) for i, (section, text) in enumerate(passages, start=1))
    functions = "\n".join(p.text for p in items if p.section == types.SECTION_FUNCTION)
    return types.ProductContext(name, "시험 회사", functions, items)
