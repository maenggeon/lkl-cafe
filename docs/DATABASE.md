# DB 설계

MySQL 8.0 기반의 테이블 12개와 자연어 조회용 뷰 5개로 구성합니다. 구매 단위는 레시피·무게·분쇄도이며 회원별 일반/사업자 가격을 적용합니다.

| 초기화 파일 | 내용 |
|---|---|
| db/init/01_schema.sql | 모든 테이블·외래키·고유 제약·CHECK·인덱스 |
| db/init/02_seed.sql | 관리자·원두·옵션·샘플 레시피 |
| db/init/03_views.sql | 공개 상품/레시피·배합 및 주문/판매 보고 뷰 |
| db/init/04_nl2sql_user.sh | 뷰 SELECT 전용 계정 |
| db/init/05_demo_data.sql | 시연·평가용 데모 데이터 (회원 30명·원두 20개·레시피 35개·주문 100건) |

빈 데이터 볼륨으로 MySQL을 시작하면 위 파일을 순서대로 실행합니다. 회원·승인·판매·공개·주문 상태는 VARCHAR와 CHECK로 관리합니다.

## 데이터 사전

| 테이블 | 주요 컬럼과 제약 |
|---|---|
| Member | id PK, login_id/email UNIQUE, password_hash, name/phone, member_type GENERAL/BUSINESS/ADMIN, status ACTIVE/DORMANT/WITHDRAWN/SUSPENDED |
| BusinessMember | id PK/FK Member, biz_reg_no UNIQUE, biz_name, ceo_name, approval_status PENDING/APPROVED/REJECTED, applied_at/processed_at/reject_reason |
| Address | id PK, member_id FK, 별칭·수령인·연락처·우편번호·도로명/상세, 합친 addr, is_default, default_member_id 가상 컬럼 UNIQUE |
| Bean | id PK, bean_code UNIQUE, 이름·국가/지역·품종·가공·로스팅·향미·설명·image_url, 일반/사업자 g당 DECIMAL 단가, 품절, SELLING/PAUSED/ENDED |
| Recipe | id PK, member_id FK, title/description/brew_method, PUBLIC/PRIVATE/BLOCKED, view_count >= 0, 생성/수정 시각 |
| RecipeComposition | id PK, recipe_id/bean_id FK, UNIQUE(recipe_id,bean_id), ratio DECIMAL(5,2), 0 < ratio <= 100 |
| RecipeLike | PK(member_id,recipe_id), FK 두 개, liked_at, 좋아요 수는 저장하지 않고 COUNT |
| WeightOption | id PK, weight_g UNIQUE 100~1000, label, discount_rate 0 이상 100 미만, is_active |
| GrindOption | id PK, name UNIQUE, display_order, is_active |
| Cart | id PK, member/recipe/weight/grind FK, quantity > 0, UNIQUE(member_id,recipe_id,weight_id) |
| Orders | id PK, member_id FK, order_no UNIQUE, 수령인·연락처·배송지·결제수단 스냅샷, 상태·총액·주문일, idempotency_key/request_hash, UNIQUE(member_id,idempotency_key) |
| OrderDetail | id PK, order_id FK, recipe_id nullable FK, 당시 제목/무게/분쇄도/수량/단가/배합 JSON 스냅샷 |

기본 배송지의 가상 컬럼은 기본값 행이면 member_id, 아니면 NULL이며 고유 인덱스로 회원당 최대 하나를 보장합니다. Address→Member는 ON DELETE CASCADE를 사용합니다. 탈퇴는 Member 삭제가 아닌 상태 전환입니다. Recipe 삭제는 구성·좋아요·장바구니를 CASCADE하고 OrderDetail.recipe_id만 NULL로 바꾸므로 주문 내용이 보존됩니다.

레시피의 2개 이상 원두·합계 100%는 서버 트랜잭션에서 검증합니다. 비율 정밀도는 DB와 같은 소수 둘째 자리까지 제한합니다. 조회수는 저장하고 좋아요 수는 COUNT합니다. addr와 주문 스냅샷은 조회 편의와 주문 이력 보존을 위한 의도적 중복입니다.

```mermaid
erDiagram
  Member ||--o| BusinessMember : subtype
  Member ||--o{ Address : owns
  Member ||--o{ Recipe : writes
  Member ||--o{ RecipeLike : likes
  Member ||--o{ Cart : owns
  Member ||--o{ Orders : places
  Recipe ||--|{ RecipeComposition : contains
  Bean ||--o{ RecipeComposition : blended
  Recipe ||--o{ RecipeLike : receives
  Recipe ||--o{ Cart : selected
  WeightOption ||--o{ Cart : weighs
  GrindOption ||--o{ Cart : grinds
  Orders ||--|{ OrderDetail : contains
  Recipe o|--o{ OrderDetail : optionalReference
```

## 일관성과 접근 제어

모든 인증 요청은 현재 Member 상태를 DB에서 확인합니다. 변경 트랜잭션은 회원 행을 FOR UPDATE로 잠근 뒤 장바구니·배송지·주문을 처리하며 동일 회원의 변경을 직렬화합니다. DB 연결은 READ COMMITTED이고, 주문에서는 배송지·사업자 승인·레시피·원두·옵션을 공유 잠금으로 읽어 스냅샷이 서로 다른 시점에서 섞이지 않게 합니다. 실패 시 롤백하고 요청 종료 시 미완료 트랜잭션도 정리합니다.

멱등 키는 회원별로 유일하며 대소문자를 구분합니다. 같은 키에 JSON 본문 SHA-256이 다르면 거부합니다. 가격은 브라우저 입력을 받지 않고 서버가 계산하며, 장바구니가 담긴 후 원두가 품절되면 주문 전체를 거부합니다.

## 조회 인덱스

| 인덱스 | 조회 용도 |
|---|---|
| idx_bean_filters | 판매 상태·국가·로스팅·단가 필터 |
| idx_recipe_member | 회원별 레시피 |
| idx_recipe_rank | 공개 상태·조회수 |
| idx_recipe_latest | 공개 상태·작성일·ID 정렬 |
| idx_like_recipe | 레시피별 좋아요 수 |
| idx_orders_member_date | 회원별 주문 내역 |
| idx_orders_status | 주문 상태 |
| idx_orders_sales | 배송완료 주문의 기간별 매출 |

## 자연어 조회 뷰

| 뷰 | 내용 | API 허용 역할 |
|---|---|---|
| public_beans | 단종 제외 원두 정보와 일반 단가 | 전체 |
| public_recipes | 공개 레시피와 좋아요 수/인기 점수 | 전체 |
| public_compositions | 공개 레시피 배합 | 전체 |
| report_orders | 회원/배송지 없는 주문번호 ID·상태·총액·주문일 | 관리자 |
| report_order_beans | 주문 당시 배합 JSON을 펼친 판매 중량 | 관리자 |

읽기 전용 DB 계정에는 이 5개 뷰 SELECT만 부여하고 원본 테이블 접근은 금지합니다. API는 일반 사용자 SQL에 report 뷰가 나타나면 실행 전에 차단합니다. LLM이 SQL을 생성해도 SQLGlot 파서에서 허용한 단일 SELECT·뷰·함수만 통과하며 읽기 전용 트랜잭션에서 실행합니다. 조회 결과는 200행, SQL 실행은 2초로 제한합니다.

## 검증 범위

실제 MySQL 통합 테스트는 가입부터 주문·배송완료 통계까지의 흐름, 도매가 승인/해제, 비공개·차단 접근 제어, 탈퇴 이력 보존, 주문 실패 롤백, 동시 멱등 주문, 원본 테이블 권한 거부와 초기 스키마의 제약을 검증합니다. 외부 LLM은 모의 응답으로 API 형식과 SQL 검증·실행 연결을 검증합니다. 사용자 키를 사용한 실 API 호출과 50명 부하/3초 성능 목표는 별도 실행이 필요합니다.
