# DIET:CHECK

건강기능식품 광고를 폰으로 찍으면, 식약처가 그 제품에 인정한 기능성보다 세게 말한 문구를 사진 위에 표시하는 웹앱이다. 표시를 누르면 식약처 신고 원문이 같이 열린다.

<p>
  <img src="docs/images/demo.gif" width="265" alt="광고 사진을 읽어 문구를 고르고, 이름이 같은 신고 제품 가운데 하나를 선택하고, 사진 위 표시를 눌러 판정과 근거를 보는 25초 시연">
  <img src="docs/images/phone-result.png" width="265" alt="광고 사진 위에 넓음 3개, 범위 안 1개, 보류 1개가 표시된 화면">
  <img src="docs/images/phone-evidence.png" width="265" alt="'혈당을 낮추는 데 도움을 줄 수 있어요'를 눌러 '식후' 조건이 빠졌다는 판정과 신고 원문을 보는 화면">
</p>

1. 광고를 찍거나 앨범에서 고른다. 서버가 글자를 읽고 효능을 말하는 문구를 골라 둔다.
2. 사진에서 문구를 눌러 넣거나 뺀다. 잘못 읽은 글자는 고친다.
3. 이름이 같은 신고 제품이 여럿이면 하나를 고른다.
4. 사진 위 표시를 눌러 판정, 신고 원문, 수정 제안을 본다. 판정은 고쳐서 이력에 남길 수 있다.

사진은 글자를 읽으려고 서버로 보내지만 저장하지 않는다. 결과 화면에 쓰는 사진은 찍은 폰의 브라우저에 최근 30건까지 두고, 검토 이력에서 지울 수 있다. 예시 사진의 광고는 시연하려고 지어낸 것이고 실제 제품의 광고가 아니다.

## 실행 방법

```bash
git clone https://github.com/dltpgml1112/diet-check.git
cd diet-check
docker compose up --build
```

http://localhost:3000 을 열고 '예시 사진으로 해 보기'를 누르면 된다. 폰에서 쓰려면 컴퓨터와 같은 와이파이에서 `http://컴퓨터IP:3000` 을 연다.

판정 규칙, 프롬프트, 정답셋은 `core.locked` 에 잠가 두었다. 열쇠가 없어도 예시 사진과 샘플 사례는 미리 돌려 저장해 둔 샘플 모드 결과를 다시 보여 준다. 이때 모델과 판정 코드는 돌지 않는다. 직접 찍은 광고는 글자까지 읽고 판정은 하지 않는다. 무엇을 왜 잠갔는지와 여는 법은 [잠근 부분](docs/LOCKED.md)에 있다.

아래 설명은 열쇠로 연 판 기준이다.

API 키가 없으면 샘플 모드로 돈다. 글자 인식은 실제로 하고, 판정은 모델 대신 정해진 규칙이 한다. 실제 모델을 쓰려면 `.env.example` 을 `.env` 로 복사해 `LLM_PROVIDER=gemini` 와 `GEMINI_API_KEY` 를 채운다. 위의 화면은 전부 샘플 모드로 찍었고 회사 이름은 가렸다.

저장소에는 신고 제품 723건이 들어 있다. 전체 46,714건을 받는 방법은 [데이터 문서](docs/DATA.md), 도커 없이 실행하는 방법은 [운영 문서](docs/OPERATIONS.md)에 있다.

## 처리 흐름

예시 사진의 문구 하나가 판정되기까지 실제로 남은 기록이다.

<picture>
  <source media="(max-width: 700px)" srcset="docs/images/flow-mobile.png">
  <img src="docs/images/flow.png" alt="사진에서 '혈당을 낮추는 데 도움을 줄 수 있어요'를 읽고 사람이 제품을 고른다. 모델이 검색어를 만들고 코드가 그 제품의 신고 문서에서 문단을 찾는다. 모델이 인정받지 않은 기능이라고 판정하자 코드가 돌려보낸다. 모델이 다시 찾아 '식후' 조건이 빠졌다고 판정하고 코드 검사를 통과한다.">
</picture>

모델이 낸 판정은 코드 검사를 통과해야 화면에 나온다. 검사 항목은 다음과 같다.

- 인용한 구절이 그 제품의 신고 원문에 글자 그대로 있는지
- 인정받은 기능을 없다고 하지 않았는지
- 인정 문구의 조건('식후', '어두운 곳에서', '자외선에 의한' 등 여덟 가지)을 빼거나 반대로 말한 문구를 통과시키지 않았는지
- 목록에 있는 질병 이름, 인정 문구에 없는 수치와 기간('2주 만에', '두 배')이 든 문구를 통과시키지 않았는지

글자로 확인되는 것만 보는 검사라서, 말을 바꿔 쓴 문구의 뜻까지 맞는지는 보장하지 못한다.

걸리면 사유를 붙여 한 번 다시 시키고, 또 걸리면 보류한다. 제품을 하나로 정하지 못했을 때도 보류한다. 단계별 입력, 출력, 시간은 화면의 '검토 과정'에 나온다.

## 구조

### 시스템 구성

```mermaid
flowchart TB
    USER["브라우저, 폰"]

    subgraph WEB["web (Next.js)"]
        CAMERA["촬영과 문구 고르기<br/>capture.tsx"]
        PAGE["검토 화면<br/>review-screen.tsx"]
        PROXY["같은 주소 프록시<br/>next.config.ts"]
    end

    subgraph API["server (Django, DRF)"]
        VIEWS["검수 API<br/>reviews/views.py"]
        SERVICE["저장과 중복 방지<br/>reviews/services.py"]
        subgraph ENGINE["engine (순수 파이썬)"]
            OCR["글자 인식, 문구 나누기<br/>ocr, photo.py"]
            IDENTIFY["제품 식별<br/>identify.py"]
            GRAPH["검토 흐름, LangGraph<br/>graph.py"]
            RETRIEVER["문단 검색, BM25<br/>retrieval.py"]
            GATE["코드 검사<br/>gate.py"]
        end
    end

    DB[("PostgreSQL")]
    subgraph LLM["채팅 모델 (LLM_PROVIDER)"]
        MODEL["Gemini<br/>gemini"]
        SAMPLE["샘플 모델, 기본값<br/>sample"]
    end
    C003["식약처 C003 API"]

    USER --> CAMERA
    USER --> PAGE
    CAMERA -->|"사진"| PROXY
    PAGE --> PROXY
    PROXY -->|"/api/v1"| VIEWS
    VIEWS --> SERVICE
    SERVICE --> OCR
    SERVICE --> IDENTIFY
    SERVICE --> GRAPH
    GRAPH --> RETRIEVER
    GRAPH --> GATE
    GRAPH --> LLM
    SERVICE --> DB
    C003 -->|"fetch_c003, load_catalog"| DB
```

`engine/` 은 Django 를 불러오지 않는다. 서비스, 평가 명령, 시험이 같은 코드를 부르므로 화면의 판정과 평가표의 판정이 같은 길로 나온다.

### 요청 순서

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
        A->>D: 검수 저장 (READY)
    else 후보가 여럿이거나 없음
        I-->>A: 후보 목록 또는 미식별
        A->>D: 검수 저장 (NEEDS_PRODUCT)
        U->>W: 제품 고르기
        W->>A: POST /api/v1/reviews/{id}/product
    end
    W->>A: POST /api/v1/reviews/{id}/runs
    A->>G: 제품 문단과 문구 목록
    loop 단계가 끝날 때마다
        G-->>A: 단계 기록
        A-->>W: NDJSON 한 줄
    end
    A->>D: 실행, 단계, 문구별 결과, 인용
    U->>W: 판정 확정 또는 수정
    W->>A: POST /api/v1/claims/{id}/decisions
    A->>D: 사람 검토 기록 추가
```

### 검수 상태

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

판정 저장과 실행 완료는 한 트랜잭션이다. 제품이 정해지지 않은 검수는 DB 제약이 검토 시작을 막는다.

### ERD

키와 자주 쓰는 열만 적었다. 전체 필드와 제약은 [ERD 문서](docs/ERD.md)에 있고, 시험(`server/tests/test_docs.py`)이 그 그림을 실제 모델과 대조한다.

```mermaid
erDiagram
    DataSnapshot ||--o{ Product : "적재"
    Product |o--o{ EvidenceDocument : "신고 자료의 판"
    EvidenceDocument ||--|{ EvidencePassage : "문단"
    Product |o--o{ ReviewRequest : "확정된 제품"
    User |o--o{ ReviewRequest : "작성자"
    ReviewRequest ||--o{ ReviewRun : "방식마다 한 번씩"
    ReviewRun ||--o{ AgentStep : "단계 기록"
    ReviewRun ||--o{ ClaimResult : "문구별 결과"
    ClaimResult ||--o{ Citation : "인용"
    EvidencePassage ||--o{ Citation : "인용된 문단"
    ClaimResult ||--o{ HumanDecision : "사람 검토 기록"
    User |o--o{ HumanDecision : "검토자"

    DataSnapshot {
        bigint id PK
        varchar service_id "C003"
        date data_date "기준일"
        int row_count "적재 건수"
    }
    Product {
        bigint id PK
        varchar report_no UK "신고번호"
        varchar name
        text primary_function "인정 기능성"
        bigint snapshot FK
    }
    EvidenceDocument {
        bigint id PK
        varchar kind "PRODUCT 또는 REGULATION"
        bigint product FK
        bool is_current
    }
    EvidencePassage {
        bigint id PK
        bigint document FK
        int order
        text text "원문 그대로"
    }
    ReviewRequest {
        uuid id PK
        int owner FK
        varchar idempotency_key "작업공간 안에서 하나"
        text ad_text "광고 원문"
        bigint product FK "확인 전에는 비어 있다"
        varchar status
    }
    ReviewRun {
        bigint id PK
        uuid review FK
        varchar method "rules, single, multi"
        varchar model
        varchar status
        int latency_ms
    }
    AgentStep {
        bigint id PK
        bigint run FK
        varchar role
        int attempt
        varchar failure_reason
    }
    ClaimResult {
        bigint id PK
        bigint run FK
        varchar text
        varchar verdict "ALIGNED, OVERREACH, HOLD"
        varchar hold_reason
    }
    Citation {
        bigint id PK
        bigint claim FK
        bigint passage FK
        text quote
    }
    HumanDecision {
        bigint id PK
        bigint claim FK
        int reviewer FK
        varchar verdict
        datetime created_at
    }
```

실패 처리와 API 목록은 [구조 문서](docs/ARCHITECTURE.md)에 있다.

## 기술 스택

| 부분 | 쓴 것 |
|---|---|
| 화면 | Next.js, TypeScript. 홈 화면에 추가할 수 있는 웹앱 |
| 서버 | Django, DRF, PostgreSQL |
| 글자 인식 | RapidOCR, PP-OCR 한국어 모델(ONNX). 서버 CPU 에서 돌고 사진을 외부로 보내지 않는다 |
| 검색 | LangChain 검색기, BM25. 제품 하나의 문단이 많아야 45개라 벡터 DB 는 쓰지 않았다 |
| 판정 | LangGraph. 검색어를 만드는 에이전트와 판정하는 에이전트를 나누고 코드 검사에 걸린 문구만 되돌린다 |
| 학습 실험 | PyTorch, KoELECTRA-small |
| 시험과 배포 | pytest, Vitest, Playwright, GitHub Actions, Docker Compose |

## 평가

이 절의 수치는 잠그지 않은 판으로 쟀다. 공개본이 보여 주는 저장된 결과의 점수가 아니다.

정답은 언어 모델 두 개로 따로 붙여 맞춘 것이고 심의 전문가가 검수하지 않았다. 정답셋, 틀린 문구, 재현 명령은 [평가 문서](docs/EVALUATION.md)에 있다.

### 사진 읽기

지어낸 광고 26장(문구 155개)을 그림으로 만들고, 폰으로 찍은 것처럼 기울이고 흐려서 쟀다. 띄어쓰기와 문장부호는 빼고 견줬다.

| | 그대로 읽은 문구 | 효능 문구를 알아서 고른 것 |
|---|---|---|
| 정면 | 150 / 155 | 126 / 135 |
| 비스듬히 | 147 / 155 | 123 / 135 |
| 어둡고 흔들림 | 124 / 155 | 126 / 135 |

처음 쟀을 때 비스듬한 사진은 49개였다. 기운 사진에서 위아래 줄이 한 문구로 붙는 문제를 고쳐서 올라갔다. 이 세트를 보고 고친 것이라 처음 보는 실제 사진에서는 더 낮을 수 있다.

### 판정

프롬프트와 규칙을 만들 때 보지 않은 17개 제품, 98개 문구로 세 방식을 비교했다(`gemini-3.5-flash-lite`, 2026-12-04). 코드 검사를 고칠 때는 이 세트의 '범위 안' 문구를 막지 않는지 확인하는 데 썼다.

| | 규칙 | 단일 LLM | Multi-Agent |
|---|---|---|---|
| 정확도 | 55.1% | 98.0% | 99.0% |
| macro-F1 | 0.547 | 0.980 | 0.991 |
| 괜찮은 문구 58개를 넓다고 한 것 | 8 | 0 | 0 |
| 광고 하나에 걸린 시간(중앙값) | 110ms | 5.8초 | 10.0초 |
| 광고 1,000건 비용 | $0 | $2.27 | $2.89 |

코드 검사를 고치며 세 번 쟀고 표는 마지막 값이다. 검사를 고칠 때 이 세트를 대 봤으므로 처음 보는 문구에 가까운 값은 첫 번째(단일 94.9%, Multi-Agent 98.0%)다. 그 뒤 조건, 질병 이름, 기간 검사를 넓혔다. 저장된 판정을 새 검사에 다시 대 보고 규칙 방식은 다시 쟀는데, 맞힌 수가 바뀐 곳은 없었다.

실제 광고에서 옮긴 55개 문구에서는 규칙 46개, 단일 48개, Multi-Agent 50개를 맞혔다. Multi-Agent 의 50개에는 이 세트를 보고 검사를 고친 뒤 맞힌 2개가 들어 있다. 단일과 Multi-Agent 의 차이는 이 크기로는 확실하지 않다.

### 제품 찾기

28건 중 27건이 맞았고, 다른 제품으로 잘못 정한 것은 없다.

### 파인튜닝

광고 표현의 유형을 나누는 KoELECTRA 모델을 학습했다. 식약처 적발 문구 75개에서 macro-F1 0.459 로 지금 쓰는 규칙(0.215)보다 높았지만, 훨씬 가벼운 로지스틱 회귀(0.492)를 넘지 못해 서비스에는 넣지 않았다.

## PC 화면

PC 에서는 광고, 판정, 신고 원문을 나란히 놓고 검토한다.

![왼쪽 광고 사진의 문구와 가운데 판정, 오른쪽 신고 원문이 선으로 이어진 화면](docs/images/workbench.png)

## 담당 역할

기획부터 검증까지 혼자 한 프로젝트다. 코드는 AI 코딩 도구로 작성했다.

- 서비스 기획: 폰으로 찍어 바로 확인하는 흐름, 후보 제품은 사람이 고르는 절차, 판정을 고쳐 이력으로 남기는 기능
- 판정 원칙: 모델의 답을 그대로 쓰지 않고 규칙으로 확인한다. 제품이 정해지지 않으면 보류한다
- 평가 설계: 정답과 기준을 먼저 정하고 세 방식을 같은 문구로 비교
- 검증: 직접 써 보며 잘못된 결과를 찾아 수정

2026년 9월 원티드 AI Championship 에 혼자 출품한 서비스가 이전 판이다. 이번 판에서 Django 서버, 사진 읽기, 근거 검색, Multi-Agent, 평가, 화면을 새로 만들었고 규칙 엔진은 이어서 쓴다.

## 테스트

```bash
cd server && uv sync && uv run pytest
cd web && npm ci && npm test
cd web && npx playwright test   # 서비스를 띄운 뒤 PC 와 폰 크기로
```

커밋할 때마다 GitHub Actions 가 위 시험과 `docker compose up --build`, 재시작 뒤 이력 보존, HTTPS 구성을 확인한다. API 키는 필요 없다. 열쇠가 없으면 판정 규칙, 코드 검사, 사진 문구 고르기를 보는 시험과 평가 명령은 돌지 않는다. 열면 전부 돈다.

## 폴더 구조

```
server/       Django 서버. catalog(신고 제품), reviews(검토와 이력), engine(글자 인식, 검색, 판정, 검사)
web/          Next.js 화면과 화면 시험
ml/           표현 유형 분류 자료와 학습 코드
evaluation/   판정 기준, 정답셋, 결과
data/         신고 제품 샘플과 광고 기준 조문
deploy/aws/   AWS 배포 구성과 권한 정책
docs/         구조, ERD, 데이터, 평가, 운영, 잠근 부분
core.locked   잠근 파일. tools/unlock.py 로 연다
```

## 한계와 남은 일

- 식약처 신고 내용과의 차이만 본다. 위법인지, 실제로 효과가 있는지는 판단하지 않는다.
- "풀어주는", "걱정 없이"처럼 센 말인지 애매한 문구를 놓친다. 같은 문구에 모델의 답이 달라질 때도 있다.
- 어둡거나 흔들린 사진에서는 글자를 틀리게 읽는다. 검토 전에 사람이 고칠 수 있다.
- 공개 배포는 아직이다. AWS 는 구성 파일과 절차까지 만들었고 서버는 띄우지 않았다.
- 심의 전문가가 검수한 정답셋과 다른 모델과의 비교가 남아 있다.

## 라이선스

[All rights reserved](LICENSE). 열람만 허용하며 복제, 수정, 재배포, 상업적 이용은 서면 허락이 필요하다. 신고 제품 자료는 식품의약품안전처 공공데이터다. 글꼴 Wanted Sans 는 [SIL Open Font License](web/src/fonts/OFL.txt), 글자 인식 모델은 [Apache License 2.0](server/engine/ocr/NOTICE.md)을 따른다.
