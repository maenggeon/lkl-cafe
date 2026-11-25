import io
import json
from urllib.error import URLError

import pytest

from app import create_app
from app.routes import nl2sql
from app.validation import APIError


@pytest.fixture(autouse=True)
def no_value_db(monkeypatch):
    # 값 목록 조회가 실제 DB에 접속하지 않도록 기본은 빈 목록으로 대체한다.
    monkeypatch.setattr(nl2sql,'value_lists',lambda admin=False:{})


def capture_prompt(monkeypatch):
    captured = {}
    def fake_open(request,timeout):
        captured.update(json.loads(request.data))
        return io.BytesIO(json.dumps({'choices':[{'message':{'content':json.dumps({'sql':'SELECT 1'})}}]}).encode())
    monkeypatch.setattr(nl2sql,'urlopen',fake_open)
    return captured


def get_prompt(monkeypatch):
    captured = capture_prompt(monkeypatch)
    with create_app({'LLM_API_KEY':'test-key'}).app_context():
        nl2sql.generate_sql('질문',False)
    return captured['messages'][0]['content']


def test_prompt_includes_value_lists(monkeypatch):
    monkeypatch.setattr(nl2sql,'value_lists',lambda admin=False:{'public_beans.country':['에티오피아','콜롬비아']})
    prompt = get_prompt(monkeypatch)
    assert 'WHERE 조건의 값은 아래 JSON 데이터의 표기 그대로 사용한다.' in prompt
    assert '"public_beans.country": ["에티오피아", "콜롬비아"]' in prompt


def test_prompt_includes_glossary(monkeypatch):
    prompt = get_prompt(monkeypatch)
    for rule in ('DATE_SUB(CURDATE(), INTERVAL 30 DAY)','INTERVAL 14 DAY',
                 "name LIKE '%파나마%' AND name LIKE '%게이샤%'",'베르가못','헤이즐넛','미디엄다크'):
        assert rule in prompt
    assert prompt.index('[개수]') < prompt.index('스키마:')
    assert '"제일", "가장"으로 하나를 묻는데 개수가 없으면 LIMIT 대신 최댓값·최솟값과 같은 행을 전부' in prompt
    assert 'SELECT MIN(price_per_g)' in prompt
    assert '"많이 찾는", "인기", "가성비 좋은"' in prompt
    assert '"추천", "뭐야"가 붙어도 같다' in prompt
    assert '요즘 많이 찾는 레시피 뭐야? → ORDER BY popularity_score DESC LIMIT 5' in prompt
    assert '가성비 좋은 원두 추천 → 판매 중 조건 + ORDER BY price_per_g LIMIT 5' in prompt
    assert '순위 기준이 없는 추천, 목록, 검색, 집계 질문은 개수를 제한하지 않는다' in prompt
    assert "판매 중지 → status = 'PAUSED'" in prompt
    assert '품절 → is_soldout = 1' in prompt
    assert '판매 중 조건은 원두 목록을 직접 조회하는 질문에만 붙인다' in prompt
    assert '레시피 질문, 레시피 배합 집계, 조인 통계에는 판매 중 조건을 붙이지 않는다' in prompt
    assert '"많이 쓰인 원두"는 그 원두를 사용한 레시피 수(COUNT) 기준' in prompt
    assert '특정 원두·레시피 이름이 직접 나올 때만 판매 중 조건을 붙이지 않는다' in prompt
    assert '판매 중이 아닌 원두를 직접 묻는 질문은 판매 중 조건을 붙이지 않는다' in prompt
    assert "WHERE status <> 'SELLING' OR is_soldout = 1" in prompt
    assert prompt.index('[상태]') < prompt.index('스키마:')


def test_prompt_rejects_business_price(monkeypatch):
    prompt = get_prompt(monkeypatch)
    assert '"사업자 가격", "사업자가", "도매가", "업체 가격"' in prompt
    assert '무조건 {"sql":null}을 반환한다' in prompt
    assert prompt.index('사업자 가격') < prompt.index('[개수]')


class FakeValueDB:
    def __init__(self, items=None): self.queries, self.items = [], items
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self,sql): self.queries.append(sql)
    def fetchall(self):
        if self.items is not None: return [{'v':item} for item in self.items]
        return [{'v':'DELIVERED' if 'order_status' in self.queries[-1] else '값'}]
    def rollback(self): pass
    def close(self): pass


@pytest.mark.parametrize('admin',[False,True])
def test_value_lists_order_status_only_for_admin(monkeypatch,admin):
    monkeypatch.undo()
    fake = FakeValueDB()
    monkeypatch.setattr(nl2sql,'get_readonly_db',lambda:fake)
    values = nl2sql.value_lists(admin)
    assert ('report_orders.order_status' in values)==admin
    assert any('report_orders' in q for q in fake.queries)==admin
    assert all('public_recipes' not in q for q in fake.queries)
    assert all(f'LIMIT {nl2sql.MAX_VALUE_ITEMS + 1}' in q for q in fake.queries if q.startswith('SELECT'))
    assert 'public_beans.country' in values
    if admin: assert values['report_orders.order_status']==['DELIVERED']


@pytest.mark.parametrize('items',[
    [f'국가{i}' for i in range(31)],
    ['한줄\n다른 지시'],
    ['가'*51],
])
def test_value_lists_omits_oversized_or_multiline_columns(monkeypatch,items):
    monkeypatch.undo()
    fake = FakeValueDB(items)
    monkeypatch.setattr(nl2sql,'get_readonly_db',lambda:fake)
    assert nl2sql.value_lists()=={}


def test_generate_sql_passes_admin_to_value_lists(monkeypatch):
    seen = []
    monkeypatch.setattr(nl2sql,'value_lists',lambda admin=False:seen.append(admin) or {})
    capture_prompt(monkeypatch)
    with create_app({'LLM_API_KEY':'test-key'}).app_context():
        nl2sql.generate_sql('질문',False)
        nl2sql.generate_sql('질문',True)
    assert seen==[False,True]


def test_value_lists_db_error_is_ignored(monkeypatch):
    monkeypatch.undo()
    def fail(): raise nl2sql.pymysql.err.OperationalError(2003,'down')
    monkeypatch.setattr(nl2sql,'get_readonly_db',fail)
    captured = capture_prompt(monkeypatch)
    with create_app({'LLM_API_KEY':'test-key'}).app_context():
        assert nl2sql.value_lists()=={}
        assert nl2sql.generate_sql('질문',False)=='SELECT 1'
    assert '표기 그대로' not in captured['messages'][0]['content']


def test_llm_request_and_response(monkeypatch):
    captured = {}
    def fake_open(request,timeout):
        captured.update(json.loads(request.data))
        return io.BytesIO(json.dumps({'choices':[{'message':{'content':json.dumps({'sql':'SELECT name FROM public_beans'})}}]}).encode())
    monkeypatch.setattr(nl2sql,'urlopen',fake_open)
    app = create_app({'LLM_API_KEY':'test-key'})
    with app.app_context():
        assert nl2sql.generate_sql('원두 목록',False)=='SELECT name FROM public_beans'
    assert captured['response_format']=={'type':'json_object'}
    assert captured['messages'][1]['content']=='원두 목록'
    assert 'report_orders' not in captured['messages'][0]['content']
    assert 'password_hash' not in captured['messages'][0]['content']


@pytest.mark.parametrize('response',[
    b'not json',b'{}',b'{"choices":[]}',
    b'{"choices":[{"message":{"content":"not json"}}]}',
    b'{"choices":[{"message":{"content":"null"}}]}',
])
def test_llm_bad_response(monkeypatch,response):
    monkeypatch.setattr(nl2sql,'urlopen',lambda *args,**kwargs:io.BytesIO(response))
    with create_app({'LLM_API_KEY':'test-key'}).app_context():
        with pytest.raises(APIError) as error:
            nl2sql.generate_sql('질문',False)
        assert error.value.status==502


def test_llm_timeout(monkeypatch):
    def fail(*args,**kwargs): raise URLError('timeout')
    monkeypatch.setattr(nl2sql,'urlopen',fail)
    with create_app({'LLM_API_KEY':'test-key'}).app_context():
        with pytest.raises(APIError) as error:
            nl2sql.generate_sql('질문',True)
        assert error.value.status==502
