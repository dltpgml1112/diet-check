# 운영

로컬 실행과 배포용 구성까지 검증했다. AWS 계정과 자원은 아직 만들지 않았고, 아래 AWS 절은 계정을 연 뒤 따라 할 순서다.

| 범위 | 상태 |
|---|---|
| `docker compose up --build` | GitHub Actions 리눅스 러너에서 커밋마다 띄우고 화면 시험까지 돌린다 |
| 배포용 구성(`compose.prod.yml`, HTTPS 프록시) | 같은 러너에서 자체 서명 인증서로 띄워 헬스체크와 보안 쿠키를 확인한다 |
| EC2, S3, IAM, CloudWatch | 예정. 구성 파일과 절차만 있다 |

## 로컬 실행

### 도커

```bash
docker compose up --build
```

DB 를 만들고 마이그레이션한 뒤 샘플 데이터를 넣고 화면을 띄운다. http://localhost:3000 으로 연다. 끄려면 `docker compose down`, 이력까지 지우려면 `docker compose down -v`.

### 도커 없이

Python 3.12 이상, [uv](https://docs.astral.sh/uv/), Node 24 가 있으면 된다. DB 는 SQLite 로 돈다.

```bash
# 터미널 1
cd server
uv sync
uv run python manage.py migrate
uv run python manage.py load_catalog
uv run python manage.py runserver

# 터미널 2
cd web
npm ci
npm run dev
```

### 폰에서 열기

컴퓨터와 폰을 같은 와이파이에 두고 폰 브라우저로 `http://컴퓨터IP:3000` 을 연다. 데모 모드는 다른 설정이 필요 없다. 로그인해서 쓰려면 `.env` 의 `DJANGO_TRUSTED_ORIGINS` 에 그 주소를 더한다. 사진은 폰의 카메라 앱으로 찍어 넘기므로 HTTPS 가 아니어도 된다.

### 계정

데모 모드(`DEMO_MODE=1`)에서는 로그인 없이 쓰고 이력은 브라우저마다 나뉜다. 여러 사람이 이력을 남겨야 하면 계정을 만든다.

```bash
docker compose exec api python manage.py createsuperuser
```

`/accounts/login/` 으로 로그인하면 이력이 계정에 쌓이고, `/admin/` 에서 검수와 근거 데이터를 본다. `DEMO_MODE=0` 이면 로그인한 사람만 검수할 수 있다.

## 환경 변수

`.env.example` 을 `.env` 로 복사해 고친다. 전부 비워 두면 API 키 없이 샘플 모드로 돈다.

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `LLM_PROVIDER` | `sample` | `gemini` 로 바꾸면 실제 모델을 부른다 |
| `GEMINI_API_KEY` | | `gemini` 일 때 필요하다. 사진에서 글자를 읽는 데는 쓰지 않는다 |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | |
| `DEFAULT_METHOD` | `multi` | `rules`, `single`, `multi` |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | 30, 2 | 모델 호출 한 번의 시간 제한과 재시도 |
| `DEMO_MODE` | `1` | 로그인 없이 체험하게 할지 |
| `DJANGO_SECRET_KEY` | 로컬용 값 | `HTTPS_ONLY=1` 인데 로컬용 값이면 서버가 시작하지 않는다 |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_TRUSTED_ORIGINS` | localhost | 밖에 띄울 때 주소에 맞춘다 |
| `HTTPS_ONLY` | `0` | 쿠키를 HTTPS 에서만 보낸다 |
| `POSTGRES_HOST`, `POSTGRES_PASSWORD` | | 비어 있으면 SQLite 를 쓴다 |
| `CATALOG_DIR` | `data/sample` | 적재할 데이터 폴더 |
| `REVIEW_RATE`, `PHOTO_RATE`, `IDENTIFY_RATE` | `20/min`, `20/min`, `60/min` | 한 주소에서 부를 수 있는 횟수 |
| `WEB_WORKERS`, `WEB_THREADS` | 2, 4 | gunicorn. 동시에 돌 수 있는 검토는 둘의 곱이다 |

## 사진 읽기에 드는 자원

글자 인식 모델은 서버가 켜질 때 프로세스마다 한 번 올린다. 사진을 읽는 동안 프로세스 하나가 메모리를 최대 430MB 쯤 쓴다(`WEB_WORKERS=2` 면 두 배). JPEG 는 줄여서 풀고, 줄여 풀 수 없는 PNG 같은 사진은 2,400만 화소를 넘으면 받지 않는다. 한 프로세스는 사진을 한 장씩 읽고, 노트북 CPU 에서 한 장에 2~3초, 다른 일을 같이 하면 6초쯤 걸린다. 사진은 저장하지 않으므로 백업에 들어가지 않는다. 2.5MB 가 넘는 파일은 받는 동안 컨테이너의 임시 폴더를 거치고 요청이 끝나면 지워진다.

배포용 구성의 프록시(`deploy/Caddyfile`)는 본문을 9MB, 본문을 받는 시간을 60초로 막는다. 주소마다 세는 호출 한도는 프로세스마다 따로 세므로 `WEB_WORKERS=2` 면 실제로는 두 배까지 들어온다.

## 헬스체크

`GET /api/v1/health` 가 DB 에 닿고 데이터가 들어 있을 때만 200 을 준다. 아니면 503 이다. compose 는 이 값을 보고 db, api, web 순서로 띄운다.

```bash
curl -fsS http://localhost:3000/api/v1/health
docker compose ps
```

## 로그

한 줄에 JSON 하나씩 표준 출력으로 나온다. 광고 문구, 쿠키, API 키는 남기지 않는다.

```bash
docker compose logs -f api
docker compose logs api --no-log-prefix | grep '"agent_step"'
```

| 줄 | 필드 |
|---|---|
| 요청 | `method`, `path`, `status`, `ms`, `request_id` |
| 에이전트 단계(`agent_step`) | `run_id`, `role`, `attempt`, `status`, `ms`, `input_tokens`, `output_tokens`, `failure_reason` |

검수 하나가 왜 그렇게 나왔는지는 DB 에도 있다. 관리 화면의 검토 실행에서 단계별 입력, 출력, 실패 사유를 볼 수 있다.

## DB 마이그레이션

`server/start.sh` 가 컨테이너를 켤 때 `migrate` 와 `load_catalog` 를 돌린다. 둘 다 몇 번을 돌려도 결과가 같다. 모델을 고치고 마이그레이션을 빠뜨리면 CI 가 막는다.

```bash
docker compose exec api python manage.py migrate --plan       # 적용할 것 미리 보기
docker compose exec api python manage.py showmigrations
```

열을 지우는 마이그레이션은 두 번에 나눠 배포한다. 먼저 코드가 그 열을 안 쓰게 하고, 다음 배포에서 지운다.

## AWS 에 올리는 순서 (예정)

한 대에 전부 올리는 구성이다. 쓰는 사람이 적은 동안은 이걸로 충분하고, DB 를 따로 떼고 싶어지면 `POSTGRES_HOST` 만 RDS 주소로 바꾼다.

```mermaid
flowchart LR
    U["브라우저"] -->|"443"| C
    subgraph EC2["EC2 한 대 (예정)"]
        C["caddy<br/>인증서"] --> W["web"] --> A["api"] --> P[("PostgreSQL")]
    end
    S3["S3 (예정)<br/>전체 데이터, DB 백업"] -.-> EC2
    EC2 -.->|"awslogs"| CW["CloudWatch Logs (예정)"]
    IAM["IAM 인스턴스 역할 (예정)"] -.-> EC2
```

### 1. 준비

- 리전은 서울(`ap-northeast-2`). 계정을 열면 먼저 루트 계정에 MFA 를 걸고, 예산 알림을 만든다.
- S3 버킷 하나. 퍼블릭 액세스 차단, 버전 관리, 기본 암호화를 켠다. `aws s3 sync data/full s3://버킷/catalog/full --exclude ".raw/*"` 로 전체 데이터를 올린다.
- IAM 역할 하나를 만들어 EC2 에 붙인다. 권한은 [`deploy/aws/instance-policy.json`](../deploy/aws/instance-policy.json) 이 전부다. 정해진 폴더 읽기, 백업 쓰기, 로그 쓰기만 열려 있다. 서버에 액세스 키를 두지 않는다.
- 로그 그룹 `/dietcheck/api`, `/dietcheck/web`, `/dietcheck/caddy` 를 만들고 보관 기간을 14일로 둔다.
- 보안 그룹은 80 과 443 만 연다. 접속은 SSH 대신 Session Manager 로 한다(역할에 `AmazonSSMManagedInstanceCore` 를 더 붙인다).

### 2. 서버

Amazon Linux 2023, 메모리 4GB 이상. Next.js 빌드와 글자 인식이 메모리를 많이 쓴다. 디스크는 30GB, 인스턴스 메타데이터는 IMDSv2 만 허용한다. 도커와 compose 플러그인을 깔고 저장소를 받는다.

```bash
aws s3 sync s3://버킷/catalog/full data/full
cp .env.example .env
python3 -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50)); print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(24))"
```

나온 두 줄과 `SITE_DOMAIN`, 실제 모델을 쓰면 `LLM_PROVIDER=gemini` 와 `GEMINI_API_KEY` 를 `.env` 에 적고 `chmod 600 .env` 한다. 도메인의 A 레코드를 서버의 탄력적 IP 로 돌린다.

```bash
docker compose -f compose.yml -f compose.prod.yml -f deploy/aws/compose.aws.yml up --build -d --wait
docker compose exec api python manage.py createsuperuser
```

### 3. 올린 뒤 확인

| 확인 | 방법 | 기대 |
|---|---|---|
| 헬스체크 | `curl -fsS https://도메인/api/v1/health` | `{"status":"ok","database":true}` |
| 데이터 | `docker compose exec api python manage.py data_report` | 제품 46,714건 안팎과 기준일 |
| 화면 | 폰으로 광고를 찍어 근거 확인까지 | 근거 문단이 열리고 원문 링크가 열린다 |
| 화면 시험 | 내 컴퓨터에서 `BASE_URL=https://도메인 npm run e2e` | 통과 |
| 쿠키 | `curl -sI https://도메인/accounts/login/` | `csrftoken` 에 `Secure` |
| S3 권한 | 서버에서 `aws s3 ls s3://버킷/catalog/full/` 와 `aws s3 ls s3://버킷/` | 앞은 되고 뒤는 `AccessDenied` |
| 로그 | CloudWatch Logs Insights 에서 아래 조회 | 방금 돌린 검토의 단계가 나온다 |
| 포트 | 밖에서 `curl http://도메인:3000` | 연결되지 않는다 |

```
fields @timestamp, role, attempt, status, ms, failure_reason
| filter message = "agent_step"
| sort @timestamp desc
| limit 50
```

### 4. 다시 배포하기

```bash
docker compose exec -T db pg_dump -U dietcheck -Fc dietcheck > backup.dump
aws s3 cp backup.dump s3://버킷/backup/$(date +%Y%m%d-%H%M).dump
git pull
docker compose -f compose.yml -f compose.prod.yml -f deploy/aws/compose.aws.yml up --build -d --wait
curl -fsS https://도메인/api/v1/health
```

이미지를 새로 만드는 동안 옛 컨테이너가 계속 응답하고, 바꿔 끼우는 몇 초만 끊긴다. 잘못됐으면 `git checkout 이전커밋` 뒤 같은 명령을 다시 돌린다. 마이그레이션까지 되돌려야 하면 백업을 `pg_restore --clean` 으로 넣는다.

### 5. 끄기

시험이 끝나면 EC2 인스턴스, 탄력적 IP, 남은 EBS 볼륨을 지운다. 탄력적 IP 와 볼륨은 인스턴스를 멈춰도 요금이 나간다.
