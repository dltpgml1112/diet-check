# ERD

Django 모델 열 개다. 시험(`server/tests/test_docs.py`)이 아래 그림의 표, 필드, 관계를 실제 모델과 대조하고,
CI 가 모델과 마이그레이션이 맞는지 따로 본다. 로그인 계정은 Django 기본 `auth_user` 를 그대로 쓴다.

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
        varchar source_name
        varchar dataset_page
        varchar license
        date data_date "기준일"
        datetime collected_at
        int row_count "적재 건수"
        int official_total "API 총건수"
        bool is_sample
        varchar content_hash
        datetime loaded_at
    }
    Product {
        bigint id PK
        varchar report_no UK "신고번호"
        varchar name
        varchar name_norm "비교용 이름"
        varchar company
        date reported_on
        text primary_function "인정 기능성"
        text intake
        text standard
        text raw_materials
        text caution
        varchar content_hash
        bigint snapshot FK
    }
    EvidenceDocument {
        bigint id PK
        varchar kind "PRODUCT 또는 REGULATION"
        bigint product FK "광고 기준이면 비어 있다"
        varchar title
        varchar source_name
        varchar source_url
        date as_of "기준일"
        varchar content_hash
        bool is_current
        datetime created_at
    }
    EvidencePassage {
        bigint id PK
        bigint document FK
        int order
        varchar section
        varchar heading
        text text "원문 그대로"
    }
    ReviewRequest {
        uuid id PK
        varchar workspace "user:번호 또는 demo:세션값"
        int owner FK
        varchar idempotency_key "작업공간 안에서 하나"
        varchar product_query
        varchar company_hint
        text ad_text "광고 원문"
        bigint product FK "확인 전에는 비어 있다"
        varchar match_status
        varchar match_evidence
        varchar status
        datetime created_at
        datetime updated_at
    }
    ReviewRun {
        bigint id PK
        uuid review FK
        varchar method "rules, single, multi"
        varchar provider "sample, gemini"
        varchar model
        varchar prompt_version
        varchar status
        varchar error_code
        datetime started_at
        int latency_ms
        int input_tokens
        int output_tokens
    }
    AgentStep {
        bigint id PK
        bigint run FK
        int order
        varchar role
        int attempt
        varchar status
        json input
        json output
        varchar failure_reason
        int latency_ms
        int input_tokens
        int output_tokens
    }
    ClaimResult {
        bigint id PK
        bigint run FK
        int order
        varchar text
        int start "광고 원문 안 위치"
        int end
        varchar phrase "걸린 구절"
        varchar verdict "ALIGNED, OVERREACH, HOLD"
        json issues "벗어난 방향"
        varchar hold_reason
        varchar expression_type
        text rationale
        text suggestion
    }
    Citation {
        bigint id PK
        bigint claim FK
        bigint passage FK
        text quote
        int start "문단 안 위치"
        int end
    }
    HumanDecision {
        bigint id PK
        bigint claim FK
        int reviewer FK
        varchar idempotency_key "문구 안에서 하나"
        varchar verdict
        text suggestion
        varchar note
        datetime created_at
    }
```

## DB 가 직접 막는 것

코드가 실수해도 남으면 안 되는 상태는 제약 조건으로 막았다.

| 제약 | 막는 것 |
|---|---|
| `review_waits_until_product_is_confirmed` | 제품을 확인하지 않은 채 검토가 시작되는 것 |
| `hold_has_reason` | 사유 없는 보류, 사유가 달린 확정 판정 |
| `review_once_per_key`, `decision_once_per_key` | 저장 버튼을 두 번 누르거나 다시 보냈을 때 이력이 겹치는 것 |
| `document_kind_matches_product` | 제품 없는 신고 자료, 제품에 붙은 광고 기준 |
| `document_once_per_product_version`, `regulation_once_per_version` | 같은 내용의 문서가 두 벌 생기는 것 |
| `citation_once_per_place` | 같은 자리의 인용이 두 번 적히는 것 |

## 지난 검수가 바뀌지 않게 한 것

- 신고 자료의 내용이 바뀌면 `EvidenceDocument` 를 새로 만들고 옛 문서는 `is_current` 만 끈다. 지난 인용은 그때의 문단을 계속 가리킨다.
- 인용된 문단과 검수에 쓰인 제품은 지울 수 없다(`PROTECT`).
- 사람의 판정은 고치지 않고 쌓는다. 마지막 것이 지금 판정이고, 모델이 낸 판정은 `ClaimResult` 에 그대로 남는다.
