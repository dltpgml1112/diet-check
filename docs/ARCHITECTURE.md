# 구조

## 시스템 구성

실선은 지금 로컬에서 도는 것, 점선은 AWS 에 올릴 때 붙일 것이다. AWS 자원은 아직 만들지 않았다.

```mermaid
flowchart TB
    USER["브라우저"]

    subgraph WEB["web (Next.js)"]
        PAGE["검토 화면<br/>src/components/review-screen.tsx"]
        CAMERA["촬영과 문구 고르기<br/>src/components/capture.tsx"]
        PROXY["프록시<br/>next.config.ts"]
    end

    subgraph API["api (Django, DRF)"]
        VIEWS["검수 API<br/>reviews/views.py"]
        SERVICE["저장과 중복 방지<br/>reviews/services.py"]
        ADMIN["로그인과 관리 화면<br/>/accounts, /admin"]
        subgraph ENGINE["engine (Django 를 모르는 파이썬)"]
            OCR["글자 인식과 문구 나누기<br/>ocr, photo.py"]
            IDENTIFY["제품 식별<br/>identify.py"]
            GRAPH["검토 흐름, LangGraph<br/>graph.py"]
            RETRIEVER["문단 검색, LangChain 검색기<br/>retrieval.py"]
            GATE["코드 검사<br/>gate.py"]
        end
    end

    DB[("PostgreSQL")]
    MODEL["Gemini<br/>LangChain 채팅 모델"]
    SAMPLE["샘플 모델<br/>sample_model.py"]
    FILES["data/sample, data/regulation"]
    C003["식약처 C003 API"]

    USER --> CAMERA
    USER --> PAGE
    CAMERA -->|"사진"| PROXY
    PAGE --> PROXY
    PROXY -->|"/api/v1, /accounts, /admin"| VIEWS
    PROXY --> ADMIN
    VIEWS --> SERVICE
    SERVICE --> OCR
    SERVICE --> IDENTIFY
    SERVICE --> GRAPH
    GRAPH --> RETRIEVER
    GRAPH --> GATE
    SERVICE --> DB
    ADMIN --> DB
    GRAPH -->|"LLM_PROVIDER=gemini"| MODEL
    GRAPH -->|"LLM_PROVIDER=sample"| SAMPLE
    FILES -->|"load_catalog"| DB
    C003 -->|"fetch_c003"| FILES

    S3["S3<br/>전체 데이터 파일"]
    CW["CloudWatch Logs"]
    S3 -.->|"예정"| FILES
    API -.->|"예정: 로그"| CW
```

| 자리 | 하는 일 | 고른 이유 |
|---|---|---|
| Next.js | 화면과 같은 주소 프록시 | 브라우저가 한 주소만 보므로 Django 세션 쿠키와 CSRF 를 그대로 쓴다. 로그인을 두 벌 만들지 않는다 |
| Django, DRF | 검수 이력, 사람의 판정, 로그인, 관리 화면 | 이력이 이 서비스의 본체다. 제약 조건, 마이그레이션, 관리 화면을 직접 만들지 않아도 된다 |
| RapidOCR, PP-OCR 한국어 모델 | 광고 사진에서 글자와 자리를 읽는다 | 서버 CPU 에서 2~3초에 끝나고 키가 필요 없다. 사진을 외부로 보내지 않아도 된다 |
| LangChain | 채팅 모델과 검색기의 공통 꼴 | 실제 모델과 샘플 모델이 같은 자리에 끼워져서 CI 가 같은 흐름을 키 없이 돈다 |
| LangGraph | 검색, 판단, 검사, 되돌리기의 순서 | 되돌림이 한 번뿐인 조건 분기를 그래프로 적어 두면 단계 기록이 저절로 남는다 |
| BM25(글자 조각) | 근거 문단 검색 | 확정된 제품의 문단만 뒤지므로 한 번에 10개 안팎이다. 벡터 DB 를 둘 크기가 아니고, 조사가 붙는 한국어는 글자 두세 개 조각이 낱말보다 잘 맞는다 |
| PostgreSQL | 저장 | 부분 고유 제약과 CHECK 로 잘못된 상태를 막는다. 로컬 개발과 시험은 SQLite 로도 된다 |

`engine/` 은 Django 를 불러오지 않는다. 그래서 평가 명령, 서비스, 시험이 같은 코드를 부르고, 화면에서 본 판정과 평가표의 판정이 같은 길로 나온다.

## 요청 순서

```mermaid
sequenceDiagram
    actor U as 검토자
    participant W as 화면
    participant A as Django API
    participant I as 제품 식별
    participant G as 검토 흐름
    participant D as DB

    U->>W: 광고 촬영
    W->>A: POST /api/v1/photos (긴 변 1600px 로 줄인 사진)
    A-->>W: 문구, 사진 속 자리, 제품명 후보
    U->>W: 문구를 넣고 빼고 글자를 고침
    W->>A: POST /api/v1/reviews (중복 방지 키)
    A->>I: 이름으로 신고 제품 찾기
    alt 하나로 확정
        I-->>A: 신고번호
        A->>D: 검수 저장 (검토 전)
    else 후보가 여럿이거나 없음
        I-->>A: 후보 목록 또는 미식별
        A->>D: 검수 저장 (제품 확인 필요)
        W-->>U: 후보를 보여 주고 멈춘다
        U->>W: 제품 고르기
        W->>A: POST /reviews/{id}/product
    end
    W->>A: POST /reviews/{id}/runs
    A->>G: 제품 문단과 문구 목록
    loop 단계가 끝날 때마다
        G-->>A: 단계 기록
        A-->>W: NDJSON 한 줄
    end
    A->>D: 실행, 단계, 문구별 결과, 인용
    U->>W: 문구를 눌러 근거 확인
    U->>W: 판정 확정 또는 수정
    W->>A: POST /claims/{id}/decisions
    A->>D: 사람 검토 기록 추가
```

## 사진

- 화면이 사진을 긴 변 1600px 로 줄여 보낸다. 서버는 8MB 가 넘는 요청을 풀지 않고 거절한다. 거절할 때도 본문은 끝까지 읽어서 버린다. 남긴 채 답하면 앞의 프록시가 그 답 대신 502 를 낸다. 서버는 글자를 읽고 버린다. 2.5MB 가 넘는 파일은 받는 동안 임시 파일을 거치지만 요청이 끝나면 지워지고, DB 에는 사진을 넣지 않는다.
- 한 프로세스는 사진을 한 장씩 풀어 읽는다. 20초 안에 차례가 오지 않으면 503 으로 돌려보낸다. 풀어 놓은 사진이 메모리에 쌓이지 않게 하려는 것이다.
- 사진은 찍은 기기의 IndexedDB 에만 최근 30건까지 남는다. 로그아웃하거나 검토 이력에서 지우면 없어진다. 같은 검토를 다른 기기에서 열면 사진 대신 글로 나온다.
- 기운 사진은 긴 줄의 각도로 바로 세운 뒤 줄을 묶는다(`engine/photo.py`). 크기가 비슷하고 붙어 있는 줄만 한 문구로 잇고, 조금 떨어진 줄은 앞 줄이 "낮추는 데"처럼 덜 끝났을 때만 잇는다.
- 효능을 말하는 문구를 먼저 골라 둔다. 가격이나 "하루 한 알" 같은 글은 빼 두고, 사람이 눌러서 바꾼다.
- 제품명은 읽은 줄 가운데 신고된 이름과 맞는 것을 찾아 채운다. 확정은 다음 단계에서 사람이 한다.

## 검토 흐름

같은 문구, 같은 문단 색인, 같은 판단 프롬프트, 같은 코드 검사를 세 방식이 나눠 쓴다. `multi` 에만 검색어 작성과 되돌림이 더 붙는다. 비교표의 차이는 이 둘과 늘어난 모델 호출이 함께 낸 것이고, 하나씩 떼어 재지는 않았다.

```mermaid
flowchart LR
    subgraph M["multi"]
        direction LR
        R["근거 검색 에이전트<br/>검색어를 쓴다"] --> T["검색기"] --> J["검토 판단 에이전트<br/>판정과 인용을 낸다"] --> V{"코드 검사"}
        V -->|"통과"| S["확정"]
        V -->|"근거가 모자람, 한 번만"| R
        V -->|"답이 어긋남, 한 번만"| J
        V -->|"두 번째도 실패"| H["보류"]
    end
```

| 방식 | 거치는 단계 | 모델 호출 |
|---|---|---|
| `rules` | 규칙 판정, 코드 검사 | 없음 |
| `single` | 검색(광고 문구 그대로), 판단, 코드 검사 | 1번 |
| `multi` | 검색어 작성, 검색, 판단, 코드 검사, 필요하면 한 번 되돌림 | 2~4번 |

**코드 검사가 보는 것.** 모델에게 맞는지 다시 묻지 않고 글자로 확인되는 것만 본다(`engine/gate.py`).

- 인용이 이 제품의 문단이고, 모델에게 넘긴 문단이며, 원문에 글자 그대로 있는가
- 인정 기능성 문단을 하나라도 인용했는가
- 인정 범위 안이라면서 인정 문구의 조건을 빼거나 반대로 말하지 않았는가
- 인정 범위 안이라면서 목록에 있는 질병 이름, 인정 문구에 없는 수치와 기간·배수, 입증됐다는 말이 들어 있지 않은가. 골다공증처럼 인정 문구에 나오는 질병 이름은 막지 않는다
- 인정 범위 안이라면서 인용한 문단과 겹치는 말이 하나도 없지 않은가
- 인정 목록에 있는 기능을 없다고 하거나, 인정 문구를 그대로 옮긴 문구를 넓다고 하지 않았는가
- 고른 유형 가운데 글자로 아니라고 확인되는 것이 있는가. 숫자나 기간이 없는 문구의 '수치'는 뺀다
- 판정이 빠진 문구가 없는가

이 검사는 뜻이 맞는지까지는 모른다. 인용이 원문에 있고 겹치는 말도 있지만 판정이 틀린 경우는 남는다. 설명 글은 모델이 쓴 것이라 따옴표로 옮긴 말이 문구나 신고 자료에 없을 때만 걸러 낸다.

통과하지 못한 판정은 화면에 결과로 나가지 않는다. 두 번째에도 통과하지 못하면 보류하고 사유를 적는다.

## 검수 상태

```mermaid
stateDiagram-v2
    [*] --> NEEDS_PRODUCT: 후보가 여럿이거나 미식별
    [*] --> READY: 제품이 하나로 확정
    NEEDS_PRODUCT --> READY: 사람이 제품을 고름
    READY --> RUNNING: 검토 시작
    RUNNING --> DONE: 결과 저장
    RUNNING --> FAILED: 시간 초과, 한도, 형식 오류
    FAILED --> RUNNING: 다시 시도
    DONE --> RUNNING: 다른 방식으로 한 번 더
```

서버가 중간에 멈춰 `RUNNING` 으로 남은 검수는 5분이 지나면 다시 돌릴 수 있다. 판정 저장과 실행 완료는 한 트랜잭션이라 판정이 반만 남지 않고, 자리를 넘겨준 옛 실행이 늦게 끝나면 그 판정은 저장하지 않는다.

![실제 모델로 돌린 검토 과정. 문구 5개 가운데 2개가 코드 검사에 걸려 사유와 함께 돌아갔고 두 번째에 통과했다](images/trace.png)

## 실패 처리

| 실패 | 처리 |
|---|---|
| 사진이 한꺼번에 몰림 | 20초를 기다리고, 그래도 차례가 안 오면 잠시 뒤 다시 찍으라고 알린다 |
| 사진에서 글자를 못 읽음 | 이유를 보이고 다시 찍거나 글로 넣게 한다 |
| 제품을 하나로 못 정함 | 후보를 보여 주거나 미식별로 멈춘다. DB 제약이 검토 시작을 막는다 |
| 근거가 없음 | 보류하고 사유를 적는다 |
| 모델 시간 초과(30초) | 두 번까지 다시 부르고, 그래도 안 되면 실행을 실패로 남긴다. 화면에 다시 시도 단추가 나온다 |
| 모델 답이 형식에 안 맞음 | 무엇이 틀렸는지 알려 한 번 더 묻는다 |
| 저장 단추를 두 번 누름 | 화면이 만든 중복 방지 키가 같으면 처음 것을 돌려준다 |
| 같은 방식으로 다시 돌림 | 모델과 프롬프트가 그대로면 끝난 실행을 보여 주고 모델을 다시 부르지 않는다 |
| 브라우저가 중간에 끊김 | 그 실행은 실패로 닫고 검수는 남긴다. 이력에서 다시 시도한다 |

## API

| 주소 | 하는 일 |
|---|---|
| `GET /api/v1/health` | DB 와 데이터가 준비됐는지 |
| `GET /api/v1/meta` | 모드, 모델, 데이터 건수와 기준일 |
| `GET /api/v1/samples` | 샘플 사례 |
| `POST /api/v1/photos` | 사진에서 문구, 자리, 제품명을 읽는다. 저장하지 않는다 |
| `POST /api/v1/products/identify` | 제품 식별만 |
| `GET, POST /api/v1/reviews` | 검수 이력, 새 검수 |
| `GET /api/v1/reviews/{id}` | 검수 하나와 마지막 결과 |
| `POST /api/v1/reviews/{id}/product` | 후보 가운데 제품 확정 |
| `POST /api/v1/reviews/{id}/runs` | 검토 실행. 단계마다 한 줄씩 NDJSON 으로 흘려보낸다 |
| `POST /api/v1/claims/{id}/decisions` | 사람의 판정 저장 |
