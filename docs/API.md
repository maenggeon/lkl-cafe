# 백엔드 API

기본 경로는 `/api`입니다. 요청은 JSON 객체, 응답은 JSON이며 로그인 세션 쿠키를 사용합니다. 원두·레시피 목록은 배열, 회원 정보는 객체로 반환합니다. 인증이 필요한 API는 401, 관리자 권한 부족은 403, 없는 데이터와 다른 회원의 주문·배송지는 404, 충돌은 409, 입력 오류는 400을 반환합니다. 오류 응답은 `{"error":"설명"}`입니다.

목록은 `limit=1~100`(기본 20), `offset=0~`을 사용합니다. 페이지로 나누는 목록(`/beans`, `/recipes`, `/orders`, `/admin/members`, `/admin/business-members`, `/admin/beans`, `/admin/recipes`, `/admin/orders`)은 기존 JSON 배열과 함께 필터 적용 후 전체 건수를 `X-Total-Count` 응답 헤더로 반환합니다. 날짜 필터는 `start_date`, `end_date`의 YYYY-MM-DD이며 종료일까지 포함합니다. 금액은 원 단위 숫자, 할인율과 배합 비율은 퍼센트입니다. 계산은 Decimal로 하고 단위 가격을 소수 둘째 자리에서 반올림합니다.

## 회원과 배송지

| 메서드 | 경로 | 내용 |
|---|---|---|
| POST | /auth/register | 일반/사업자 회원가입 |
| POST | /auth/login | login_id, password로 로그인 |
| POST | /auth/logout | 로그아웃 |
| GET/PATCH/DELETE | /auth/me | 내 정보 조회·수정·탈퇴 |
| PATCH | /auth/business | 사업자 정보 수정 후 PENDING으로 재신청 |
| GET/POST | /addresses | 내 배송지 조회·등록 |
| PATCH/DELETE | /addresses/{id} | 내 배송지 수정·삭제 |

가입 예시:

```json
{"login_id":"cafe01","password":"password123!","name":"회원","phone":"010-1234-5678","email":"cafe@example.com","member_type":"BUSINESS","business":{"biz_reg_no":"123-45-67890","biz_name":"카페","ceo_name":"대표"}}
```

일반 회원은 `member_type: GENERAL` 또는 생략하고 business를 생략합니다. ADMIN 가입은 허용하지 않습니다. 비밀번호는 8~128자이며 로그인 ID 20자, 이름 20자, 연락처 20자, 이메일 50자까지 허용합니다.

내 정보 PATCH는 name, phone, email 중 변경할 항목을 받습니다. 비밀번호 변경은 current_password와 새 password가 필요합니다. 탈퇴 DELETE는 password를 받으며 회원 상태를 WITHDRAWN으로 바꾸고 공개 레시피를 PRIVATE으로 전환합니다. 주문·좋아요 이력은 보존합니다. 사업자 정보 PATCH는 biz_reg_no, biz_name, ceo_name 전체를 받으며 승인 혜택은 재승인 전까지 해제됩니다.

배송지 POST 예시:

```json
{"name":"집","receiver":"수령인","phone":"010-1234-5678","postcode":"12345","road_address":"서울시 예시로 1","detail_address":"101호","is_default":true}
```

추가 필드는 jibun_address, extra_address입니다. PATCH는 일부 필드만 전달합니다. addr는 서버가 도로명과 상세 주소를 합쳐 생성합니다. 첫 배송지는 자동으로 기본값이며 회원별 기본값은 최대 하나입니다. 기본 배송지를 삭제하면 남은 배송지 중 가장 작은 ID를 기본값으로 지정합니다.

## 상품과 레시피

| 메서드 | 경로 | 내용 |
|---|---|---|
| GET | /health | DB 연결·기본 테이블 수와 features.nl2sql 키 설정 여부 |
| GET | /beans | q, country, roast_level, process, min_price, max_price, sort 필터 |
| GET | /beans/{id} | 단종 제외 상품 상세 |
| GET | /options | 활성 weights, grinds 배열 |
| GET | /recipes | 공개 목록, mine=true이면 로그인한 본인 목록 |
| POST | /recipes | 레시피 작성 |
| GET/PATCH/DELETE | /recipes/{id} | 레시피 조회·수정·삭제 |
| POST/DELETE | /recipes/{id}/like | 공개 레시피 좋아요·취소 |
| GET | /stats/recipe-beans | 공개 레시피에서 자주 사용한 원두 순위 |

원두 sort는 latest, price_asc, price_desc, name입니다. 가격 필터·정렬은 일반 g당 단가 기준입니다. 승인된 활성 사업자 회원에게만 biz_price_per_g가 추가됩니다. 일반가 price_per_g는 함께 유지합니다.

레시피 sort는 popular, likes, latest, views입니다. popular는 `좋아요 수*10+조회수` 내림차순입니다. 동점이면 최신 ID가 우선합니다. 공개 상세만 조회수를 증가시키며 비공개/차단 상세는 작성자·관리자만 조회합니다. 수정은 작성자만, 삭제는 작성자 또는 관리자가 할 수 있습니다. 차단 레시피는 작성자가 수정하거나 공개 전환할 수 없습니다.

```json
{"title":"하우스 블렌드","description":"균형 잡힌 블렌드","brew_method":"핸드드립","visibility":"PUBLIC","beans":[{"bean_id":1,"ratio":40},{"bean_id":2,"ratio":60}]}
```

2~100개 서로 다른 등록 원두, 각 비율 0 초과 100 이하, 소수 둘째 자리까지, 합계 100%가 필요합니다. visibility는 PUBLIC 또는 PRIVATE입니다. PATCH는 일부 필드만 받으며 beans를 보내면 전체 배합을 교체합니다. 구성 검증과 저장은 한 트랜잭션입니다.

레시피 목록과 상세 응답에는 현재 로그인 회원의 좋아요 상태 `liked_by_me`가 포함됩니다. 비로그인은 false입니다.

## 장바구니와 주문

| 메서드 | 경로 | 내용 |
|---|---|---|
| GET/POST | /cart | 내 장바구니와 예상 금액·담기 |
| PATCH/DELETE | /cart/{id} | quantity/grind_id 변경·삭제 |
| GET/POST | /orders | 내 주문 목록·장바구니 전체 주문 |
| GET | /orders/{id} | 내 주문 및 항목 스냅샷 |

장바구니 POST:

```json
{"recipe_id":1,"weight_id":1,"grind_id":1,"quantity":2}
```

quantity는 1~999입니다. 동일 회원·레시피·무게는 기존 수량에 합산합니다. 다른 분쇄도로 다시 담으면 409이며 기존 항목의 grind_id를 PATCH로 변경할 수 있습니다. GET은 `{"items":[...],"total_amount":17920}` 형식입니다. 항목마다 unit_price, subtotal, available, price_type을 제공합니다. 판매 불가 항목은 available=false, subtotal=null, error를 표시하고 예상 합계에서 제외하며 주문 시 전체를 거부합니다.

단위 가격 = 무게(g) × Σ(원두별 비율/100 × 해당 회원에게 적용되는 g당 단가) × (1 − 할인율/100). 주문 시 승인 상태·판매 상태·품절·옵션 활성 상태·레시피 공개 권한·배합을 재검증합니다. 주문 당시 배합 JSON은 bean_id, name, ratio, price_per_g 배열입니다.

주문 POST:

```json
{"address_id":1,"pay_method":"CARD","ship_memo":"문 앞에 놓아 주세요"}
```

pay_method는 CARD, BANK_TRANSFER, CASH 중 하나입니다. 본인의 배송지만 사용할 수 있으며 주문번호·id·total_amount를 반환합니다. 주문·주문상세 저장과 장바구니 삭제는 하나의 트랜잭션입니다.

`Idempotency-Key` 헤더에 공백 없는 ASCII 1~64자를 지정하면 같은 회원·키·요청 본문으로 재시도할 때 기존 주문을 200과 replayed=true로 반환합니다. 처음 생성은 201입니다. 같은 키에 다른 본문은 409입니다. 키가 없어도 회원별 잠금으로 동일 장바구니의 동시 중복 주문을 막으며 후속 요청은 빈 장바구니 409가 됩니다.

## 관리자

모든 `/admin` API는 DB에서 매 요청마다 관리자 권한을 확인합니다.

| 메서드 | 경로 | 내용 |
|---|---|---|
| GET | /admin/ping | 관리자 권한 확인 |
| GET | /admin/members | 회원 목록, status 필터 |
| PATCH | /admin/members/{id}/status | status: ACTIVE 또는 SUSPENDED |
| GET | /admin/business-members | status: PENDING/APPROVED/REJECTED, 기본 PENDING |
| PATCH | /admin/business-members/{id} | approval_status: APPROVED/REJECTED, 반려 시 reject_reason 필수 |
| GET/POST | /admin/beans | 전체 상품 목록·등록 |
| PATCH | /admin/beans/{id} | 상품 정보·판매 상태·품절·가격 수정 |
| GET | /admin/options | 활성/비활성 전체 무게·분쇄도 옵션 |
| POST | /admin/options/weights | 무게 옵션 등록 |
| PATCH | /admin/options/weights/{id} | 무게 옵션 수정·비활성화 |
| POST | /admin/options/grinds | 분쇄도 옵션 등록 |
| PATCH | /admin/options/grinds/{id} | 분쇄도 옵션 수정·비활성화 |
| GET | /admin/recipes | 전체 레시피, visibility 필터 |
| PATCH | /admin/recipes/{id}/block | BLOCKED 전환 |
| DELETE | /admin/recipes/{id} | 삭제, 주문 스냅샷 유지 |
| GET | /admin/orders | 전체 주문, status·날짜 필터 |
| GET | /admin/orders/{id} | 주문 상세 |
| PATCH | /admin/orders/{id}/status | order_status 변경 |
| GET | /admin/stats/sales | 배송완료 주문의 총액·건수·일별 매출 |
| GET | /admin/stats/popular | 배송완료 주문 당시 배합 기준 원두 판매 중량 순위 |

상품 등록 필수값은 name, price_per_g, biz_price_per_g입니다. 추가값은 bean_code, country, region, variety, process, roast_level, flavor_note, description, image_url, is_soldout, status입니다. status는 SELLING/PAUSED/ENDED입니다.

무게 옵션은 weight_g(100~1000), label, discount_rate(0 이상 100 미만), is_active를 받습니다. 분쇄도 옵션은 name, display_order(0~10000), is_active를 받습니다. PATCH는 일부 필드만 전달합니다.

주문은 ORDERED → PREPARING → SHIPPING → DELIVERED 순서입니다. ORDERED/PREPARING에서만 CANCELED로 변경할 수 있습니다. 이전 상태로 돌아가거나 단계 건너뛰기는 409입니다. 같은 상태 요청은 성공합니다. 통계 기간은 주문일 ordered_at 기준이며 판매량은 레시피 판매 수량을 배합 비율과 무게로 환산한 sold_weight_g입니다.

## 자연어 조회

`POST /nl2sql`은 `{"question":"인기 레시피 5개 알려줘"}`를 받고 `{sql,columns,rows,truncated}`를 반환합니다. 공개 조회는 비로그인도 가능하며 매출/주문 통계는 관리자만 가능합니다. 클라이언트가 직접 SQL을 전달해 실행하는 API는 없습니다.

단일 SELECT, 허용된 조회 뷰와 함수만 실행합니다. CTE·주석·변수·원본 테이블·스키마 지정·파일 출력·잠금·변경문은 금지합니다. 생성/검증 실패는 422, 공급자 응답 오류는 502, 키 미설정은 503입니다.

LLM 연동 형식: [OpenAI Chat Completions 공식 API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).
