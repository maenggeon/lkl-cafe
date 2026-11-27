# lkl cafe

로스터리 원두 주문 및 블렌딩 레시피 공유 플랫폼 · 김상엽 / 이명건 / 이준

Flask + PyMySQL + MySQL 8 + nginx 기반 웹서비스입니다. 원두를 조합해 레시피를 공유하고, 무게·분쇄도를 선택해 블렌드를 주문할 수 있습니다.

## 실행

Docker Desktop의 Linux 엔진을 시작하고 프로젝트 루트에서 실행합니다.

```powershell
.\scripts\start-local.ps1
```

`.env`가 없으면 예시 설정을 복사하고, 컨테이너 빌드·시작 후 프론트에서 API 연결을 확인합니다. 이미 빌드한 이미지를 사용하려면 `-NoBuild` 옵션을 지정합니다.

Docker Compose로 직접 실행할 수도 있습니다.

```powershell
Copy-Item .env.example .env  # .env가 없는 경우에만
docker compose up --build -d
```

| 서비스 | 주소 |
|---|---|
| 웹 화면 | http://localhost:8080 |
| 프론트 경유 API 상태 | http://localhost:8080/api/health |
| 백엔드 API 상태 | http://localhost:5000/api/health |
| MySQL | 127.0.0.1:3307, roastery / roasterypw |

개발 관리자 계정은 **admin / admin1234!**입니다. 데모 회원(`demo_user01`, `demo_biz01` 등)의 비밀번호는 모두 **demo1234!**이며, 목록은 [데모 데이터](db/demo/README.md)에 있습니다. 두 계정 모두 개발·시연용이므로 실제 서비스에는 사용하지 않습니다. 비밀번호를 변경했다면 변경한 비밀번호를 사용합니다. 종료는 `docker compose stop`, 재시작은 `docker compose up -d`입니다. 데이터는 Docker 볼륨에 보관됩니다.

## 기능

- **원두**: 검색·정렬·로스팅/가공/가격 상세 검색·상세·승인 사업자 가격 표시
- **레시피**: 공개/내 레시피·인기/좋아요/조회/최신 정렬·배합 작성/수정/삭제·좋아요/취소·원두 사용 순위
- **마이페이지**: 내 정보·비밀번호·사업자 재신청·카카오 우편번호 검색을 통한 배송지 등록/수정/삭제/기본값·탈퇴
- **장바구니·주문**: 레시피의 무게/분쇄도/수량 선택, 수량·분쇄도 변경, 배송지·결제수단 선택, 주문 접수
- **주문 내역**: 주문 당시 가격·배합·배송지 스냅샷 조회
- **관리자**: 회원 상태·사업자 승인·원두/옵션·레시피 차단/삭제·주문 상태·매출/판매 통계
- **자연어 조회**: 원두·공개 레시피 질문, 관리자용 매출·주문 통계 질문, 결과 표·실행 SQL 조회

구매 단위는 **서로 다른 원두 2개 이상으로 구성한 레시피**입니다. 배합 비율의 합계는 100%여야 합니다. 같은 레시피·무게에 다른 분쇄도를 적용하려면 장바구니 항목의 분쇄도를 변경합니다.

배송지의 **주소 검색**은 [카카오 우편번호 서비스](https://postcode.map.kakao.com/guide)를 사용하므로 인터넷 연결이 필요합니다. 검색 서비스를 사용할 수 없을 때도 우편번호와 주소를 직접 입력할 수 있습니다.

실제 결제·회원 주문 취소·환불·교환/반품·배송 추적·재고 입출고·소셜 로그인·이메일/SMS 인증·쿠폰/포인트는 서비스 범위에 포함하지 않습니다. 결제수단은 주문 정보에 기록하며 관리자 주문 취소 상태를 지원합니다. 회원 휴면은 상태값으로 관리하며 자동 전환 배치는 제공하지 않습니다.

## 구조

```text
db/init/
  01_schema.sql          테이블 12개·외래키·고유 제약·CHECK·인덱스
  02_seed.sql            원두·무게/분쇄도·관리자·샘플 레시피
  03_views.sql           자연어 조회용 공개·보고 뷰
  04_nl2sql_user.sh      조회 뷰 SELECT 전용 계정
  05_demo_data.sql       시연·평가용 데모 데이터 (generate_demo.py가 생성)
db/demo/
  generate_demo.py       데모 데이터 생성기
  verify_demo.sql        데모 데이터 검증 17개 항목
backend/
  app/                   Flask API·인증·DB 연결·입력 검증
  tests/                 단위·MySQL 통합 테스트
frontend/
  public/                HTML·CSS·JavaScript 모듈
  tests/e2e.cjs          브라우저 통합 테스트
scripts/start-local.ps1   로컬 실행·연결 확인
scripts/load-demo.ps1     데모 데이터 다시 넣기·검증
```

## 설정과 DB 초기화

`.env`에서 DB 이름·계정, 서비스 포트, SECRET_KEY, LLM_API_KEY 등을 설정합니다. 프론트 주소/포트를 바꾸면 TRUSTED_ORIGINS에도 실제 브라우저 주소를 입력합니다. HTTPS에서는 SESSION_COOKIE_SECURE=true를 사용합니다.

MySQL은 **빈 데이터 볼륨으로 처음 시작할 때** `db/init`의 파일을 순서대로 실행합니다. 이미 초기화된 볼륨으로 재시작하면 저장된 데이터를 그대로 사용합니다. 스키마 전체 정의는 `01_schema.sql`, 기본 데이터는 `02_seed.sql`, 시연·평가용 데모 데이터는 `05_demo_data.sql`에 있습니다.

데모 데이터를 넣기 전에 만든 볼륨을 쓰고 있거나 주문 날짜를 최근으로 다시 맞추려면 `.\scripts\load-demo.ps1`을 실행합니다. 데모 데이터만 지우고 다시 넣으며, 직접 만든 회원과 원두는 남습니다. 검증만 하려면 `-VerifyOnly`를 붙입니다.

## 자연어 조회

`.env`의 LLM_API_KEY를 설정하고 `docker compose up -d --force-recreate backend`를 실행합니다. 기본 LLM_BASE_URL은 `https://api.openai.com/v1`, LLM_MODEL은 `gpt-4o-mini`입니다. Chat Completions의 JSON 응답을 지원하는 모델을 지정할 수 있습니다. 키가 없으면 다른 기능은 동작하며 질문하기 화면에 설정 안내가 나옵니다.

공개 상품·레시피·배합과 관리자용 개인정보 없는 보고 뷰만 조회합니다. 질문과 허용 스키마를 공급자에게 보내며 DB 결과는 다시 보내지 않습니다. SQL 파서·읽기 전용 계정/트랜잭션·2초 실행·200행 반환 제한을 적용합니다.

## 테스트

Python 단위·통합 테스트:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

MySQL 통합 테스트는 테스트용 관리자의 TEST_DB_HOST, TEST_DB_PORT, TEST_DB_USER, TEST_DB_PASSWORD를 지정합니다. 무작위 `lkl_test_*` DB에 초기 스키마·데이터·뷰를 생성하며 종료 시 임시 DB와 읽기 계정을 삭제합니다.

```powershell
$env:TEST_DB_HOST = '127.0.0.1'
$env:TEST_DB_PORT = '3307'
$env:TEST_DB_USER = 'root'
$env:TEST_DB_PASSWORD = '테스트용 관리자 비밀번호'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

브라우저 테스트(로컬 서비스와 Node.js 필요):

```powershell
cd frontend
npm install
npx playwright install chromium
npm run test:e2e
```

설치된 Edge를 사용하려면 `$env:E2E_BROWSER_CHANNEL='msedge'`를 설정합니다. E2E_BASE_URL, E2E_ADMIN_PASSWORD로 주소와 관리자 비밀번호를 지정할 수 있습니다. 테스트는 `e2e*`/`biz*` 검증 계정과 주문 데이터를 남기며 스크린샷은 `frontend/test-results`에 저장합니다.

테스트 범위는 가입·승인·가격 제한·레시피·배송지·주문 스냅샷·롤백·동시 멱등 주문·DB 접근 권한과 브라우저 사용자 흐름입니다. 외부 LLM 응답은 모의 호출로 검증하며 실제 공급자 품질과 50명 동시 접속 성능은 별도 검증 대상입니다.

[API 명세](docs/API.md) · [DB 설계](docs/DATABASE.md)
