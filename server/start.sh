#!/bin/sh
# 마이그레이션과 데이터 적재는 여러 번 돌려도 결과가 같다.
set -e
python manage.py migrate --noinput
python manage.py load_catalog
# 검토 한 건이 모델 응답을 기다리며 스레드 하나를 쓴다.
# keep-alive 는 앞단 프록시가 연결을 붙들고 있는 시간보다 길어야 끊긴 연결로 요청이 가지 않는다.
exec gunicorn config.wsgi --bind 0.0.0.0:8000 \
  --workers "${WEB_WORKERS:-2}" --threads "${WEB_THREADS:-4}" \
  --timeout 120 --keep-alive 75
