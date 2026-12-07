"""첫 화면과 시연에 쓰는 예시 광고 사진을 만든다.

poster.html 을 그림으로 떠서 매장 사진(scene.jpg, 생성 이미지)의 빈 종이에 얹는다.
광고 문구는 지어낸 것이고 사진 안에도 그렇게 적혀 있다.

    cd server && uv run python ../web/tools/sample-ad/make.py <poster.png> ../web/public/samples/banaba.jpg
"""

import sys

import cv2
import numpy as np

PAPER = np.float32([[100, 167], [849, 168], [841, 1217], [108, 1219]])
SCALE = 1.2

scene = cv2.imdecode(np.fromfile(__file__.replace("make.py", "scene.jpg"), np.uint8), cv2.IMREAD_COLOR)
poster = cv2.imdecode(np.fromfile(sys.argv[1], np.uint8), cv2.IMREAD_COLOR)
scene = cv2.resize(scene, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
size = (scene.shape[1], scene.shape[0])
h, w = poster.shape[:2]
to_paper = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), PAPER * SCALE)
laid = cv2.warpPerspective(poster, to_paper, size, flags=cv2.INTER_AREA).astype(np.float32)
mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), to_paper, size, flags=cv2.INTER_AREA)
mask = cv2.GaussianBlur(mask, (3, 3), 0).astype(np.float32)[..., None] / 255

# 종이에 떨어지는 매장 조명: 왼쪽 위가 밝고 오른쪽 아래가 조금 어둡다.
ys, xs = np.mgrid[0 : size[1], 0 : size[0]].astype(np.float32)
light = 1.0 - 0.13 * (xs / size[0] * 0.5 + ys / size[1] * 0.5)
printed = laid * light[..., None] * np.float32([0.95, 0.975, 0.985])
printed = cv2.GaussianBlur(printed, (3, 3), 0.7)
out = scene.astype(np.float32) * (1 - mask) + printed * mask
out += np.random.default_rng(7).normal(0, 2.2, out.shape)
ok, data = cv2.imencode(".jpg", np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 86])
data.tofile(sys.argv[2])
