"""핵심이 잠긴 공개본에서도 준비된 예시가 끝까지 열리는지 본다."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageDraw

from engine import replay, types
from reviews import samples
from reviews.models import ReviewRun

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(not replay.LOCKED, reason="핵심을 연 판에서는 저장된 결과를 쓰지 않는다"),
]
SAMPLE = Path(__file__).parents[2] / "web/public/samples/banaba.jpg"


def read(api, image: Image.Image, quality: int = 88) -> dict:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    response = api.client.post("/api/v1/photos", {"photo": SimpleUploadedFile("ad.jpg", out.getvalue(), "image/jpeg")})
    assert response.status_code == 200, response.content
    return response.json()


def opened(api, case: dict) -> list[dict]:
    """예시를 열고, 후보가 여럿이면 보여 준 것을 하나씩 고른다."""
    review = api.create(case["product_query"], case["ad_text"], case["company"]).json()
    if review["product"]:
        return [review]
    out = []
    for candidate in review["candidates"]:
        fresh = api.create(case["product_query"], case["ad_text"], case["company"]).json()
        picked = api.post(f"reviews/{fresh['id']}/product", {"report_no": candidate["report_no"]})
        assert picked.status_code == 200, picked.content
        out.append(picked.json())
    return out


@pytest.mark.parametrize("method", types.METHODS)
def test_every_demo_case_is_reviewed(api, method):
    reviewed = 0
    for case in samples.load():
        for review in opened(api, case):
            last = api.run(review["id"], method)[-1]["review"]
            assert last["status"] == "DONE", case["id"]
            assert last["runs"][0]["claims"]
            reviewed += 1
    assert reviewed >= 4


def test_own_text_is_refused_with_a_reason(api):
    case = samples.load()[0]
    review = api.create(case["product_query"], "직접 써 본 문구입니다", case["company"]).json()
    response = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert (response.status_code, response.json()["error"]["code"]) == (503, "CORE_LOCKED")
    assert ReviewRun.objects.count() == 0


def test_real_model_does_not_show_saved_results(api, settings):
    settings.LLM_PROVIDER, settings.GEMINI_API_KEY = "gemini", "test"
    case = samples.load()[0]
    review = api.create(case["product_query"], case["ad_text"], case["company"]).json()
    response = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert response.json()["error"]["code"] == "CORE_LOCKED"


@pytest.mark.parametrize("edge", [1738, 1600, 1280])
def test_sample_photo_is_read_and_reviewed_at_any_size(api, edge):
    """화면은 사진을 줄이고 다시 압축해서 보낸다."""
    image = Image.open(SAMPLE)
    image.thumbnail((edge, edge))
    body = read(api, image)
    picked = [p["text"] for p in body["phrases"] if p["picked"]]
    assert len(picked) == 5
    for texts in (picked, picked[:2], picked[3:]):
        case = {"product_query": body["product_query"], "company": body["company"], "ad_text": "\n".join(texts)}
        for review in opened(api, case):
            last = api.run(review["id"])[-1]["review"]
            assert (last["status"], len(last["runs"][0]["claims"])) == ("DONE", len(texts))


def test_other_photos_are_read_but_nothing_is_picked(api):
    image = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 80), "BODY FAT DOWN", fill="black", font_size=72)
    draw.text((60, 300), "VITAMIN C 500", fill="black", font_size=72)
    body = read(api, image)
    assert len(body["phrases"]) == 2
    assert not any(p["picked"] for p in body["phrases"])
    assert body["product_query"] == ""


def test_the_same_layout_with_another_number_is_another_ad():
    from dataclasses import replace

    from engine import ocr, photo

    lines = ocr.read(SAMPLE.read_bytes())
    assert sum(p.picked for p in photo.phrases(lines)) == 5
    changed = [replace(x, text=x.text.replace("2", "3")) for x in lines]
    assert not any(p.picked for p in photo.phrases(changed))


def test_saved_results_are_tied_to_the_settings(api, settings):
    case = samples.load()[0]
    review = api.create(case["product_query"], case["ad_text"], case["company"]).json()
    settings.RETRIEVAL_TOP_K += 1
    response = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert response.json()["error"]["code"] == "CORE_LOCKED"
