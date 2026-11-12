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
