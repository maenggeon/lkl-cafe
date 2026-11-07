import io
import json
from urllib.error import URLError

import pytest

from app import create_app
from app.routes import nl2sql
from app.validation import APIError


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
