import os
from threading import Thread

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()


# 글자 인식 모델을 올리는 데 몇 초가 걸린다. 첫 사진을 찍은 사람이 그 시간을 기다리지 않게 켤 때 올려 둔다.
from engine.ocr import warm_up  # noqa: E402

Thread(target=warm_up, name="ocr-warm-up", daemon=True).start()
