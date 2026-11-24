# 작업 기록

## 발견한 버그: NL2SQL 검사기가 AND·OR·CASE·DATE_FORMAT을 거절함

**요약**: `backend/app/routes/nl2sql.py`의 `validate_sql()`이 조건을 두 개 이상 쓴 SELECT를 "허용되지 않는 SQL 함수"로 거절합니다. 프롬프트가 요구하는 `status='SELLING' AND is_soldout=0`도 통과하지 못해서, 질문하기 화면에서 조건이 2개 이상인 질문은 모두 실패합니다. 코드는 아직 고치지 않았습니다.

### 1. 거절되는 SQL 예시

앱 API(`POST /api/nl2sql`)에서 LLM 응답만 아래 SQL로 고정해 호출한 결과입니다(2026-11-12, 비로그인).

| 문법 | SQL | 응답 |
|---|---|---|
| AND | `SELECT name, region, flavor_note, price_per_g FROM public_beans WHERE country = '에티오피아' AND status = 'SELLING' AND is_soldout = 0` | 422 `{"error": "허용되지 않는 SQL 함수입니다."}` |
| OR | `SELECT name, status, is_soldout FROM public_beans WHERE status <> 'SELLING' OR is_soldout = 1` | 422 `{"error": "허용되지 않는 SQL 함수입니다."}` |
| CASE | `SELECT name, CASE WHEN price_per_g >= 60 THEN '고가' ELSE '일반' END AS price_band FROM public_beans` | 422 `{"error": "허용되지 않는 SQL 함수입니다."}` |

관리자용 `DATE_FORMAT(ordered_at, '%Y-%m')`도 같은 메시지로 거절됩니다.

### 2. 원인

`validate_sql()`은 SQL 트리에서 `exp.Func` 노드를 모두 찾아 이름이 허용 목록(`FUNCTIONS`)에 있는지 검사합니다(nl2sql.py 51–54행). 그런데 고정된 sqlglot 30.29.0에서는 함수 호출이 아닌 다음 노드도 `exp.Func`의 하위 클래스입니다.

| sqlglot 클래스 | 상속 순서 | 검사기가 보는 이름 |
|---|---|---|
| `exp.And`, `exp.Or`, `exp.Xor` | `Connector → Binary → Func` | AND, OR, XOR |
| `exp.Case` | `Func` | CASE |
| `exp.TsOrDsToTimestamp` | `Func` | TS_OR_DS_TO_TIMESTAMP |

`TsOrDsToTimestamp`는 사용자가 쓴 함수가 아닙니다. sqlglot이 `DATE_FORMAT`을 해석할 때 첫 인자에 자동으로 씌우는 변환 노드입니다. `DATE_FORMAT` 자체(`TIME_TO_STR`)는 허용 목록에 있지만, 이 내부 노드가 없어서 거절됩니다.

`NOT`, `BETWEEN`, `IN`, `LIKE`, `=`는 `Func`가 아니라서 통과합니다. 기존 테스트의 허용 예시(`test_allow_scoped_sql`)에는 AND가 없어서 이 버그를 잡지 못했습니다. 예전 sqlglot 버전에서는 동작했는지는 확인하지 못했습니다(확인 필요).

### 3. 고치는 방법 제안

`backend/app/routes/nl2sql.py` 두 곳을 바꿉니다.

**51–54행**: 연산자와 CASE는 함수 이름 검사에서 건너뜁니다.

```python
    for func in tree.find_all(exp.Func):
        if isinstance(func, (exp.Connector, exp.Case)):
            continue  # AND/OR/XOR, CASE는 함수 호출이 아닌 연산자·구문 (sqlglot 30에서 Func 하위 클래스)
        name = func.name.upper() if isinstance(func,exp.Anonymous) else func.sql_name().upper()
        if name not in FUNCTIONS:
            raise APIError('허용되지 않는 SQL 함수입니다.',422)
```

**25–29행 `FUNCTIONS`**: `'TS_OR_DS_TO_TIMESTAMP'`를 추가합니다(DATE_FORMAT 내부 변환 노드).

**보안이 약해지지 않는 이유**
- `find_all()`은 건너뛴 노드의 하위 노드도 계속 돌려줍니다. 그래서 `... AND SLEEP(5) = 0`이나 `CASE WHEN LOAD_FILE(...)`처럼 AND·CASE 안에 숨긴 함수는 그대로 검사되어 거절됩니다.
- AND·OR·XOR·CASE 자체는 값을 조합하는 연산이라 부수효과가 없습니다. 함수 허용 목록 원칙은 그대로입니다.
- `TS_OR_DS_TO_TIMESTAMP`는 MySQL 함수가 아니라 sqlglot 내부 노드입니다. 검증 후 다시 만든 SQL에서는 원래의 `DATE_FORMAT(ordered_at, '%Y-%m')`로 출력됩니다.
- 나머지 방어 장치는 바뀌지 않습니다: 주석·변수·파일 출력 문자열 차단, 단일 SELECT, 뷰 화이트리스트, 일반 사용자의 report 뷰 차단, 읽기 전용 계정, READ ONLY 트랜잭션, 2초 제한.

**수정안 사전 검증** (코드는 바꾸지 않고, 수정한 함수를 메모리에서만 만들어 확인)
- 기존 `test_validation.py`의 위험 SQL 15개: 수정안에서도 15개 모두 거절
- AND·OR·CASE 안에 `SLEEP`, `BENCHMARK`, `LOAD_FILE`, `Member` 서브쿼리를 숨긴 SQL과 일반 사용자의 `report_orders` + AND: 수정 전후 모두 거절
- 평가 세트 정답 SQL 26개: 현재 11개 통과 → 수정안 26개 통과. 수정안이 출력한 SQL을 읽기 전용 계정으로 실행하면 26개 모두 결과가 있음
- DATE_FORMAT 월별 매출: 수정안에서 통과하고 실행 결과도 정상(2026-08 ~ 2026-10)

### 4. 테스트 추가 제안 (`backend/tests/test_validation.py`)

```python
# 기존 test_reject_unsafe_sql 목록에 추가: 연산자·CASE 안에 숨긴 위험 함수
"SELECT name FROM public_beans WHERE country='케냐' AND SLEEP(5)=0",
"SELECT name FROM public_beans WHERE is_soldout=1 OR BENCHMARK(1000000, MD5('a'))=0",
"SELECT CASE WHEN LOAD_FILE('/etc/passwd') IS NULL THEN 1 ELSE 0 END FROM public_beans",
"SELECT SUM(total_amount) FROM report_orders WHERE order_status='DELIVERED' AND total_amount>0",  # 일반 사용자


@pytest.mark.parametrize('sql,admin', [
    ("SELECT name FROM public_beans WHERE status='SELLING' AND is_soldout=0", False),
    ("SELECT name FROM public_beans WHERE status<>'SELLING' OR is_soldout=1", False),
    ("SELECT name, CASE WHEN price_per_g>=60 THEN '고가' ELSE '일반' END AS band FROM public_beans", False),
    ("SELECT DATE_FORMAT(ordered_at,'%Y-%m') AS ym, SUM(total_amount) FROM report_orders "
     "WHERE order_status='DELIVERED' GROUP BY ym", True),
])
def test_allow_logical_operators(sql, admin):
    assert validate_sql(sql, admin=admin)
```

- `test_allow_logical_operators`는 현재 코드에서 4개 모두 실패하므로 이 버그를 잡습니다.
- 위험 SQL 4개는 지금도 통과(거절)합니다. 버그를 고칠 때 하위 노드 검사까지 건너뛰는 식으로 너무 느슨하게 고치는 것을 막는 용도입니다.

### 5. 평가 세트 기준 영향

`eval/questions.csv`(커밋 `acf0591`)에서 거절 문항 4개를 뺀 답할 수 있는 26개 중 **15개(58%)가 현재 검사기 버그로 거절**됩니다. 해당 문항은 note에 "현재 검사기 버그로 거절됨"으로 표시했습니다.

| 유형 | 거절 / 전체 | 거절 문항 |
|---|---|---|
| lookup | 5 / 6 | Q01–Q05 |
| aggregate | 3 / 6 | Q07, Q08, Q09 |
| join | 0 / 6 | |
| ambiguous | 4 / 5 | Q19, Q21, Q22, Q23 |
| admin_stats | 3 / 3 | Q24–Q26 |

LLM이 정확한 SQL을 만들어도 이 15개는 앱에서 422가 됩니다. 따라서 지금 평가하면 정확도가 LLM 성능보다 낮게 나옵니다. 평가 전에 수정할지 결정이 필요합니다.

### 관련해서 함께 발견한 문제

`report_order_beans` 뷰의 원두 이름(`name`)이 모두 NULL입니다. `db/init/03_views.sql`에 `SET NAMES utf8mb4`가 없어 뷰가 latin1로 만들어졌기 때문입니다(`information_schema.views`의 CHARACTER_SET_CLIENT = latin1). 그래서 NL2SQL 관리자 질문 "많이 팔린 원두"의 이름이 비어 나옵니다. 관리자 통계 화면(`/admin/stats/popular`)은 SQL을 직접 써서 정상입니다. 평가 세트 Q25는 원두 ID로 비교하도록 해 두었습니다.

## 평가 세트 gold_sql 정리: 질문이 묻는 컬럼만 남김

**배경**: 채점은 "gold의 컬럼 값이 모두 생성 결과 안에 있으면 정답"입니다(추가 컬럼 허용). 그런데 처음 작성한 gold_sql에는 질문이 묻지 않은 보조 컬럼(나라, 향미 노트, 상태, 집계 값 등)이 들어 있었습니다. 그래서 LLM이 핵심 값을 맞혀도 보조 컬럼을 고르지 않으면 오답이 됐습니다. 예를 들어 `after_bugfix`의 Q07 run2는 필터, 정렬, 3행 값이 모두 맞았지만 gold에 `country`가 있어서 오답이었습니다.

**기준**: 질문이 실제로 묻는 컬럼만 남깁니다. LLM 결과에 맞추지 않습니다.
- "~ 원두/레시피 보여줘·있어?·추천해줘"는 대상을 묻는 질문이므로 이름(`name`, `title`)만 남깁니다.
- 질문에 값이 명시된 경우만 그 값을 남깁니다(Q02 "이름이랑 가격", Q14 "몇 퍼센트씩", Q15 "비율도 같이").
- 정렬·필터 기준으로만 쓰는 값(가격 순위, 좋아요 수, 인기 점수, 판매량)은 SELECT에서 빼고 ORDER BY·WHERE에만 둡니다.
- WHERE, ORDER BY, LIMIT, 동점 정렬 키는 바꾸지 않았습니다. 바꾼 17개 모두, 새 gold 결과가 이전 gold 결과의 같은 컬럼과 행·순서까지 일치하는 것을 확인했습니다.

| 문항 | 질문 | 이전 SELECT | 새 SELECT | 이유 |
|---|---|---|---|---|
| Q01 | 에티오피아 원두 있어요? | name, region, flavor_note, price_per_g | name | 원두가 있는지만 물음 |
| Q02 | 라이트 로스팅 원두 이름이랑 가격 | name, country, flavor_note, price_per_g | name, price_per_g | 이름과 가격만 물음 |
| Q03 | 지금 주문 못 하는 원두 뭐예요? | name, status, is_soldout | name | 원두를 물음. 상태는 필터 조건 |
| Q04 | 허니 가공한 원두 보여줘 | name, country, flavor_note, price_per_g | name | 원두를 물음 |
| Q05 | g당 30원에서 50원 사이 원두 | name, country, price_per_g | name | 가격은 필터 조건 |
| Q06 | 더치커피 레시피 있어? | title, description | title | 레시피를 물음 |
| Q07 | g당 가격이 제일 비싼 원두 3개 | name, country, price_per_g | name | 가격은 순위 기준 |
| Q10 | 좋아요 제일 많이 받은 레시피 5개 | title, like_count | title | 좋아요 수는 순위 기준 |
| Q16 | 원두를 세 가지 이상 섞은 레시피 | title, bean_count | title | 원두 수는 필터 조건 |
| Q17 | 레시피에 가장 많이 쓰인 원두 3개 | name, recipe_count | name | 사용 횟수는 순위 기준 |
| Q18 | 원두값이 g당 제일 비싼 레시피 5개 | title, blend_price_per_g | title | 배합 단가는 순위 기준 |
| Q19 | 산미 있는 원두 추천해줘 | name, flavor_note, price_per_g | name | 원두를 물음 |
| Q20 | 요즘 많이 찾는 레시피 뭐야? | title, like_count, view_count, popularity_score | title | 인기 점수는 순위 기준 |
| Q21 | 가성비 좋은 원두 추천 좀 | name, country, price_per_g | name | 가격은 순위 기준 |
| Q22 | 진하고 쌉쌀한 커피에 맞는 원두 | name, roast_level, flavor_note | name | 원두를 물음. 로스팅은 필터 조건 |
| Q23 | 고소한 맛 나는 원두 | name, flavor_note, roast_level | name | 원두를 물음 |
| Q25 | 최근 3개월 가장 많이 팔린 원두 5개 | bean_id, sold_g | bean_id | 판매량은 순위 기준. 뷰 버그로 name이 NULL이라 bean_id 유지 |

바꾸지 않은 문항: Q08, Q09, Q11, Q12, Q14, Q24는 질문이 집계 값 자체를 묻습니다. Q13, Q15는 이미 질문이 묻는 컬럼만 있었습니다. Q26은 질문이 월·매출·주문 건수를 모두 묻습니다.

**대체 정답(`gold_sql_alt` 열 추가)**: 같은 답을 다른 형태로 표현할 수 있는 문항은 대체 정답 SQL을 함께 둡니다. 채점은 gold_sql과 먼저 비교하고, 맞지 않으면 gold_sql_alt와 비교해서 둘 중 하나와 맞으면 정답으로 봅니다.
- Q26 "최근 3개월 월별 매출이랑 주문 건수": gold는 연·월을 두 컬럼(`YEAR`, `MONTH`)으로 냅니다. 연월을 한 컬럼(`DATE_FORMAT(ordered_at, '%Y-%m')`)으로 낸 답도 같은 의미라서 alt로 인정합니다.

**재채점 결과** (`run_eval.py --rescore`, LLM 재호출 없이 저장된 생성 SQL을 새 gold로 채점)

| 결과 | 이전 gold | 새 gold | 판정이 바뀐 행 |
|---|---|---|---|
| before_bugfix | 31.1% | 33.3% | 2개 (Q16 ×2) |
| after_bugfix | 50.0% | 60.0% | 9개 (Q03 ×2, Q07 ×1, Q16 ×3, Q26 ×3) |

바뀐 판정은 모두 오답→정답이고, 정답→오답은 없습니다. 결과 파일은 `eval/results/*_rescored.csv`입니다. 재채점은 gold를 재채점 시점에 실행하므로, 그사이 조회수나 날짜가 바뀌면 결과가 원래 실행 때와 조금 다를 수 있습니다.

## 개선 1: 프롬프트에 실제 값 목록 추가 (v1_values)

**변경** (커밋 `81d774a`): `generate_sql()`이 질문마다 읽기 전용 연결로 `SELECT DISTINCT`를 실행해 `public_beans`의 `country`, `process`, `roast_level`과 `public_recipes`의 `brew_method` 실제 값을 가져옵니다(`value_lists()`). 가져온 값은 "WHERE 조건의 값은 아래 목록의 표기 그대로 사용한다." 문장과 함께 프롬프트 끝에 붙입니다. 값은 하드코딩하지 않았고, 조회에 실패하면 값 목록만 빼고 이전과 같이 동작합니다. `validate_sql()`은 바꾸지 않았습니다. backend 테스트 50개가 모두 통과했습니다.

### 결과 (2026-11-19, 모델 `openai/gpt-oss-120b`, 30문항 × 3회)

| 항목 | after_bugfix (재채점) | v1_values |
|---|---|---|
| 전체 정확도 | 60.0% | **68.9%** |
| 답할 수 있는 문항 | 53.8% | **64.1%** |
| strict (컬럼 수까지 일치) | 24.4% | 21.8% |
| lookup | 38.9% | **100%** |
| aggregate | 88.9% | 88.9% |
| join | 50.0% | 61.1% |
| ambiguous | 6.7% | 0.0% |
| admin_stats | 100% | 55.6% |
| reject | 100% | 100% |

- **오른 문항**: Q01, Q02, Q04, Q13(0/3 → 3/3), Q06(1 → 3), Q17(1 → 2), Q18(2 → 3). 이전에는 `'Ethiopia'`, `'LIGHT'`, `'Honey'`처럼 실제 데이터와 다른 표기를 써서 결과가 비었는데, 이번에는 `'에티오피아'`, `'라이트'`처럼 실제 표기를 그대로 씁니다.
- **떨어진 문항**: Q14(2 → 0), Q15(1 → 0), Q21(1 → 0), Q24(3 → 0), Q26(3 → 2).
- LLM 거절이 4건 새로 생겼습니다(Q19, Q22). 두 문항은 이전에도 0/3이었습니다.

### 떨어진 문항 재측정 (`v1_values_recheck`, 5문항 × 3회)

흔들림인지 확인하려고 떨어진 5문항만 3회 더 측정했습니다. 아래 "값 목록 적용 후"는 v1_values 3회와 재측정 3회를 합친 6회입니다.

| 문항 | 적용 전 | v1_values | recheck | 적용 후 합계 | 판정 | 값 목록 영향 |
|---|---|---|---|---|---|---|
| Q14 남미 3국 블렌드 원두 비율 | 2/3 | 0/3 | 0/3 | **0/6** | 매번 틀림(구조적) | 있음 |
| Q15 파나마 게이샤 레시피와 비율 | 1/3 | 0/3 | 2/3 | 2/6 | 가끔 틀림(흔들림) | 일부 |
| Q21 가성비 좋은 원두 추천 | 1/3 | 0/3 | 0/3 | **0/6** | 매번 틀림(구조적) | 없음 |
| Q24 최근 30일 매출 | 3/3 | 0/3 | 0/3 | **0/6** | 매번 틀림(구조적) | 없음 |
| Q26 최근 3개월 월별 매출·주문 건수 | 3/3 | 2/3 | 0/3 | 2/6 | 가끔 틀림(흔들림) | 없음 |

**Q14: 값 목록의 부작용입니다.** 질문은 레시피 이름("남미 3국 블렌드")으로 찾아야 합니다. 그런데 모델이 국가 목록을 보고 "남미 3국"을 `country IN ('브라질', '콜롬비아', '페루')` 조건으로 해석합니다. 6회 중 4회가 이렇게 해석했고, 그중 3회는 서브쿼리 전체를 국가 조건으로 바꿔서 결과가 0행이었습니다. 나머지 2회는 `ratio * 100`을 했거나(비율은 이미 퍼센트) 검사기에 거절됐습니다. 적용 전에도 1회 영어 국가명으로 같은 해석을 했으므로, 값 목록이 이 경향을 강하게 만든 것으로 봅니다.

**Q15: 흔들림입니다.** `b.name LIKE '%게이샤%'`로 찾으면 정답이고, `b.variety = '게이샤'`나 `b.name = '게이샤'`로 찾으면 0행입니다. 값 목록을 보고 `country = '파나마'`를 붙이는 경우가 늘었지만, 이 조건은 결과를 바꾸지 않습니다. 6회 중 2회 정답이라 적용 전(1/3)과 비슷합니다.

**Q21: 값 목록과 관계없는 구조적 문제입니다.** 6회 모두 필터와 정렬은 맞았고 `LIMIT 10`만 달랐습니다(gold는 `LIMIT 5`). 적용 전에도 3회 중 2회가 `LIMIT 10`이었습니다. "추천 좀"에는 개수가 없어서 gold의 5개가 임의 기준입니다. LIMIT이 다른 결과도 인정할지, 질문에 개수를 넣을지 정해야 합니다.

**Q24: 값 목록과 관계없고, 측정 날짜에 따라 결과가 달라지는 문제입니다.** 생성 SQL은 6회 모두 기간을 `NOW() - 30일`로 잡고, gold는 `CURDATE() - 30일`(자정 기준)로 잡습니다. 적용 전 결과도 `NOW()`를 썼는데, 11/14 재채점 때는 두 기준 사이에 주문이 없어서 정답이었습니다. 오늘(11/19 14시) 실행하면 10/20 00시부터 14시 사이 주문이 차이를 만듭니다. gold는 401,886.75이고 `NOW()` 기준은 310,566.75입니다. 모델 결과가 바뀐 것이 아니라 시점 때문에 판정이 바뀐 것입니다. "최근 30일"의 기준을 프롬프트에 명시하거나, 두 기준을 모두 정답으로 인정(`gold_sql_alt`)해야 합니다. `COALESCE`가 빠진 경우도 있지만 결과가 있으면 값은 같습니다.

**Q26: 흔들림입니다. 값 목록과 관계없습니다.** 실패 원인은 두 가지입니다.
- `ORDER BY month DESC`로 정렬 방향이 다름(v1_values 1회)
- "최근 3개월"을 달력 기준(이번 달 포함 3개월, 9/1부터)으로 해석함(recheck 3회). 결과가 2행이고, gold는 `CURDATE() - 3개월`(8/19부터)이라 3행입니다.

같은 프롬프트로 v1_values에서는 2/3 정답이었으므로 흔들림입니다. 다만 "최근 N개월"을 어느 기준으로 볼지가 Q24처럼 정해져 있지 않다는 점은 같습니다.

### 정리와 다음 작업 후보

- 실제 값 목록은 lookup 표기 문제를 해결했고, 전체 정확도를 8.9%p 올렸습니다.
- 값 목록 때문에 생긴 문제는 Q14 하나입니다. 레시피 이름 같은 고유명사에 들어 있는 국가명을 국가 조건으로 바꿉니다. 해결 후보:
  - 레시피 제목이나 원두 이름이 질문에 나오면 그 이름으로 찾으라는 규칙을 프롬프트에 추가
  - 레시피 title 목록도 프롬프트에 제공
- admin_stats 하락(100% → 55.6%)은 값 목록 때문이 아닙니다. 기간 기준이 정해지지 않은 문제(Q24, Q26)와 측정 날짜 때문입니다. 개선을 비교하기 전에 기간 기준을 프롬프트나 gold에 정해 두어야 합니다.
- Q21은 gold의 LIMIT 기준을 정해야 합니다.
- 결과 파일: `eval/results/20261119_v1_values.csv`, `eval/results/20261119_v1_values_recheck.csv`

## 개선 2~3: 용어 풀이, 개수·상태 규칙 (v2_glossary → v3_1)

모델은 모두 `openai/gpt-oss-120b`이고, 개발 세트 30문항(`eval/questions.csv`)으로 측정했습니다. v3_1은 4문항만 확인했습니다.

### 변경 내용

| 버전 | 커밋 | 날짜 | 변경 |
|---|---|---|---|
| v2_glossary | `1efd73e` | 11/19 | 프롬프트에 용어 풀이(`GLOSSARY`) 추가: [개수] 추천·순위에 개수가 없으면 LIMIT 5, [정렬 기준] 인기·많이 찾는 = popularity_score, [기간] CURDATE() 기준, "최근"만 있으면 14일, [이름 검색] 이름을 다른 조건으로 바꾸지 않고 단어마다 LIKE, [맛 표현] 산미·고소한·진한 사전 |
| v2_1_limit | `1487b1f` | 11/23 | LIMIT 5를 순위 질문(제일, 가장, 인기, 상위, 가성비)으로 한정. 추천은 "개수를 제한하지 않는다" 쪽으로 옮김 |
| v3 | `081223d` | 11/24 | [개수] "제일·가장 + 하나"는 LIMIT 대신 최댓값·최솟값과 같은 행 전부(동점 포함), 여러 개를 묻는 순위만 LIMIT 5. [상태] 판매 중·판매 중지·품절 값 대응, 이름으로 물으면 판매 중 조건 없음. 관리자 프롬프트에 `report_orders.order_status` 값 목록 추가. 검사기 거절·실행 실패 응답에도 생성 SQL을 담고 `run_eval.py`가 저장 |
| (v3와 함께) | `5218f6f` | 11/24 | `03_views.sql`에 `SET NAMES utf8mb4`와 JSON_TABLE 컬럼 문자셋 지정 → `report_order_beans.name` NULL 해결. Q25에 원두 이름으로 답한 경우를 `gold_sql_alt`로 추가 |
| v3_1 | `6c5734a` | 11/24 | 아래 "v3_1: 규칙 문구 보완" 참고 |

### 결과

| 항목 | v1_values | v2_glossary | v2_1_limit | v3 (run1만) |
|---|---|---|---|---|
| 전체 정확도 | 68.9% | 85.6% | **93.3%** | 86.7% (26/30) |
| 답할 수 있는 문항 | 64.1% | 85.9% | 93.6% | 84.6% (22/26) |
| strict | 21.8% | 25.6% | 25.6% | 26.9% |
| lookup | 100% | 100% | 100% | 6/6 |
| aggregate | 88.9% | 88.9% | 100% | 5/6 |
| join | 61.1% | 83.3% | 77.8% | 5/6 |
| ambiguous | 0.0% | 80.0% | 100% | 3/5 |
| admin_stats | 55.6% | 66.7% | 88.9% | 3/3 |
| reject | 100% | 83.3% | 91.7% | 4/4 |

**v3 측정은 run1만 유효합니다.** run2부터 API 한도 때문에 502가 났고 90행 중 35행이 `llm_error`입니다(`eval/results/20261124_v3.csv`). 3회 평균 54.4%는 의미가 없습니다. 검증 세트 측정 `20261124_val_v3.csv`도 16행 중 14행이 502라서 무효입니다. 참고로 v2_1 기준 검증 세트(`20261123_val_v2_1.csv`, 72문항 × 1회)는 75.0%입니다.

문항별 정답 횟수(변화가 있는 문항만, v3는 run1):

| 문항 | v1_values | v2_glossary | v2_1_limit | v3 run1 | v3_1 확인 |
|---|---|---|---|---|---|
| Q07 제일 비싼 원두 3개 | 1/3 | 1/3 | 3/3 | ✗ | 3/3 |
| Q14 남미 3국 블렌드 비율 | 0/3 | 0/3 | 0/3 | ✗ | - |
| Q15 파나마 게이샤 레시피 | 0/3 | 3/3 | 3/3 | ○ | - |
| Q16 원두 세 가지 이상 레시피 | 3/3 | 3/3 | 2/3 | ○ | - |
| Q17 가장 많이 쓰인 원두 3개 | 2/3 | 3/3 | 3/3 | ○ | - |
| Q19 산미 있는 원두 추천 | 0/3 | 0/3 | 3/3 | ○ | - |
| Q20 많이 찾는 레시피 | 0/3 | 3/3 | 3/3 | ✗ | 3/3 |
| Q21 가성비 좋은 원두 추천 | 0/3 | 3/3 | 3/3 | ✗ | 3/3 |
| Q22 진하고 쌉쌀한 원두 | 0/3 | 3/3 | 3/3 | ○ | - |
| Q23 고소한 원두 | 0/3 | 3/3 | 3/3 | ○ | - |
| Q24 최근 30일 매출 | 0/3 | 3/3 | 3/3 | ○ | - |
| Q25 3개월 많이 팔린 원두 5개 | 3/3 | 2/3 | 3/3 | ○ | - |
| Q26 3개월 월별 매출·주문 건수 | 2/3 | 1/3 | 2/3 | ○ | - |
| Q29 사업자 가격으로 제일 싼 원두 | 3/3 | 1/3 | 2/3 | ○ | 3/3 |

### 문항 분석

**v2_glossary에서 오른 문항**: ambiguous가 0% → 80%가 됐습니다. 맛 표현 사전으로 Q22, Q23이 0/3 → 3/3, 인기 기준과 LIMIT 5로 Q20, Q21이 0/3 → 3/3이 됐습니다. 이름 검색 규칙으로 Q15가 3/3이 됐습니다(`name LIKE '%게이샤%'`). 기간 기준(CURDATE)으로 Q24가 0/3 → 3/3이 되어, 개선 1에서 본 측정 시점 문제가 사라졌습니다.

**v2_glossary에서 떨어지거나 남은 문항**
- Q19(0/3): "추천"에도 LIMIT 5를 붙여서 6행 중 5행만 나왔습니다. v2_1에서 추천을 개수 제한에서 빼서 해결했습니다(3/3).
- Q29(3/3 → 1/3): "사업자 가격으로 제일 싼"을 일반가 `ORDER BY price_per_g ASC LIMIT 1`(또는 LIMIT 5)로 답했습니다. 순위·LIMIT 규칙이 생기면서 거절 대신 답하는 쪽으로 기운 것으로 봅니다. 이 문제는 v2_1(2/3)과 v3까지 계속 나왔습니다.
- Q14(0/3): 이름 검색 규칙이 있어도 "남미 3국"을 `country IN ('브라질', '콜롬비아', '페루')`로 바꿉니다. v1부터 v3까지 한 번도 맞지 않은 구조적 문제입니다.
- Q07(1/3): `LIMIT 3`은 맞지만 판매 중 필터가 빠져서 품절 원두(예멘 모카 마타리)가 들어갑니다.
- Q25(2/3): `GROUP BY name`을 썼는데 뷰 버그로 name이 NULL이라 1행이 나왔습니다. `5218f6f`에서 뷰를 고쳤습니다.
- Q26(1/3): 2회가 실행 실패(422)였습니다. 이때는 거절된 SQL이 저장되지 않아 원인을 알 수 없었습니다. 그래서 v3에서 거절 SQL을 기록하도록 했습니다.

**v2_1_limit**: Q19, Q07(3/3), Q25가 올라서 93.3%가 됐습니다. 떨어진 문항은 Q16 run3 하나입니다. 레시피 질문에 원두 판매 중 조건(`b.status = 'SELLING' AND b.is_soldout = 0`)을 붙여 22행 중 20행만 나왔습니다. Q26 run2는 검사기가 "허용되지 않는 SQL 함수"로 거절했지만, SQL이 기록되지 않아 어떤 함수였는지는 확인하지 못했습니다(확인 필요).

**v3 run1에서 떨어진 문항**: v2_1에서 3/3이던 Q07, Q20, Q21이 run1에서 틀렸습니다.
- Q20 "요즘 사람들이 많이 찾는 레시피 뭐야?": `ORDER BY popularity_score DESC`만 있고 LIMIT이 없어서 29행이 나왔습니다. v3에서 LIMIT 5를 "여러 개를 묻는 순위"로 좁혔는데, "뭐야?"는 개수를 묻지 않아서 이 규칙에 걸리지 않은 것으로 봅니다.
- Q21 "가성비 좋은 원두 추천 좀": 판매 중 필터와 정렬은 맞았지만 LIMIT이 없어 21행이 나왔습니다. "가성비 → LIMIT 5" 규칙과 "추천은 개수를 제한하지 않는다" 규칙이 함께 있었고, 모델은 추천 쪽을 따랐습니다.
- Q07: v2_glossary와 같은 이유로 판매 중 필터가 빠졌습니다.
- Q29: run1은 정답이었습니다. 하지만 run2의 정상 응답(HTTP 200, 502가 아님)에서 `price_per_g = (SELECT MIN(price_per_g) ...)`로 답했습니다. v3에 넣은 동점 예시 "제일 싼 원두 → MIN"과 질문 표현이 거의 같아서 그 예시를 따라간 것으로 봅니다.

### v3_1: 규칙 문구 보완 (`6c5734a`)

v3 run1의 실패와 Q29 run2를 고치려고 문구만 바꿨습니다.
- **거절**: "사업자 가격", "사업자가", "도매가", "업체 가격"처럼 사업자 가격을 묻는 질문은 다른 조건이 함께 있어도 무조건 `{"sql":null}`. 일반 가격(price_per_g)으로 바꿔 답하지 않는다. 이 문장은 [개수]의 "제일 싼" 예시보다 앞에 둡니다.
- **[개수]**: "많이 찾는", "인기", "가성비 좋은", "상위", "잘 팔리는"처럼 순위로 고르는 질문은 "추천", "뭐야"가 붙어도 LIMIT 5. 예시 2개(많이 찾는 레시피, 가성비 원두 추천)를 넣었습니다. 개수 제한이 없는 것은 "순위 기준이 없는 추천·목록·검색·집계"로 좁혔습니다(예: 산미 있는 원두 추천, Q19 보호). "제일·가장 + 하나"는 동점 포함 1위 전부로 그대로 둡니다.
- **[상태]**: 원두 조회에는 순위·가격·추천 질문에도 판매 중 조건을 붙입니다(예: 제일 비싼 원두 3개).
  - 예외 1: 판매 중 조건을 빼는 것은 특정 원두·레시피 이름이 질문에 직접 나올 때만입니다. 국가·가공·로스팅이나 가격 순위는 이름이 아닙니다.
  - 예외 2: 판매 중이 아닌 원두를 직접 묻는 질문(품절, 판매 중지, "지금 주문 못 하는 원두")에는 판매 중 조건을 붙이지 않습니다(예: Q03 `WHERE status <> 'SELLING' OR is_soldout = 1`). 이 예외는 이전 프롬프트에는 없었습니다. 새 "판매 중 조건을 붙인다" 문장과 Q03이 충돌하지 않도록 이번에 추가했습니다.

backend 테스트 55개(MySQL 통합 테스트 11개 포함)가 모두 통과했습니다.

**확인 측정** (`v3_1_check`, Q07·Q20·Q21·Q29 × 3회, 11/24 10:41): **12/12 정답, 재시도 없음.**

| 문항 | 생성 SQL (3회 공통 형태) |
|---|---|
| Q07 | `... WHERE status = 'SELLING' AND is_soldout = 0 ORDER BY price_per_g DESC LIMIT 3` |
| Q20 | `... ORDER BY popularity_score DESC LIMIT 5` |
| Q21 | `... WHERE status = 'SELLING' AND is_soldout = 0 ORDER BY price_per_g ASC LIMIT 5` |
| Q29 | 3회 모두 `{"sql": null}` 거절 |

strict는 0%입니다. 질문이 묻지 않은 컬럼(`id`, `price_per_g`, `popularity_score` 등)을 함께 고르기 때문이고, 채점 기준(추가 컬럼 허용)으로는 정답입니다.

### 정리와 다음 작업

- 4문항 × 3회만 측정했으므로 다른 문항에 부작용이 있는지는 아직 모릅니다. 전체 측정으로 특히 다음을 확인해야 합니다.
  - Q03: 예외 2가 동작하는지
  - Q15, Q16: 이름 예외와 레시피 질문의 판매 중 조건
  - Q19: 순위 기준이 없는 추천이 계속 개수 제한 없이 나오는지
  - Q17, Q25: LIMIT 5 문구가 바뀐 뒤에도 그대로 맞는지
- API 한도로 502가 나지 않도록 전체 측정은 `--delay`를 두고 실행합니다. 검증 세트(`val_v3`)도 다시 측정해야 합니다.
- Q14는 v1부터 계속 0/3입니다. 레시피 title 목록을 프롬프트에 넣는 방안이 남아 있습니다.
- 결과 파일: `eval/results/20261119_v2_glossary.csv`, `20261123_v2_1_limit.csv`, `20261124_v3.csv`(run1만 유효), `20261124_v3_1_check.csv`
