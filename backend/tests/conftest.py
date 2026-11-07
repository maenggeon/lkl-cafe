import os
from pathlib import Path
import sys
import uuid

import pymysql
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_app


@pytest.fixture(scope='session')
def database():
    if not os.getenv('TEST_DB_PORT'):
        pytest.skip('실제 MySQL 테스트는 TEST_DB_PORT 설정 후 실행합니다.')
    settings = dict(host=os.getenv('TEST_DB_HOST','127.0.0.1'),port=int(os.environ['TEST_DB_PORT']),
                    user=os.getenv('TEST_DB_USER','root'),password=os.getenv('TEST_DB_PASSWORD',''),charset='utf8mb4',autocommit=True)
    conn = pymysql.connect(**settings)
    name = 'lkl_test_'+uuid.uuid4().hex[:12]
    reader = 'lkl_ro_'+uuid.uuid4().hex[:12]
    with conn.cursor() as cur:
        cur.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
        cur.execute(f'USE `{name}`')
        for source in sorted((Path(__file__).resolve().parents[2]/'db'/'init').glob('*.sql')):
            # Init SQL files contain no procedures or string literals containing semicolons.
            sql = '\n'.join(line for line in source.read_text(encoding='utf-8-sig').splitlines() if not line.lstrip().startswith('--'))
            for statement in sql.split(';'):
                if statement.strip():
                    try:
                        cur.execute(statement)
                    except pymysql.MySQLError as error:
                        raise RuntimeError(f'{source.name}: {statement[:500]}') from error
        cur.execute(f"CREATE USER '{reader}'@'%' IDENTIFIED BY 'test-reader-pw'")
        for view in ('public_beans','public_recipes','public_compositions','report_orders','report_order_beans'):
            cur.execute(f"GRANT SELECT ON `{name}`.{view} TO '{reader}'@'%'")
    yield {**settings,'database':name,'reader':reader}
    with conn.cursor() as cur:
        cur.execute(f'DROP DATABASE `{name}`')
        cur.execute(f"DROP USER '{reader}'@'%'")
    conn.close()


@pytest.fixture
def app(database):
    return create_app({'TESTING':True,'SECRET_KEY':'test-secret','DB_HOST':database['host'],
                       'DB_PORT':database['port'],'DB_USER':database['user'],'DB_PASSWORD':database['password'],
                       'DB_NAME':database['database'],'NL2SQL_DB_USER':database['reader'],
                       'NL2SQL_DB_PASSWORD':'test-reader-pw','LLM_API_KEY':''})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin(app):
    c = app.test_client()
    assert c.post('/api/auth/login',json={'login_id':'admin','password':'admin1234!'}).status_code==200
    return c


def member(app, kind='GENERAL'):
    c = app.test_client()
    token = uuid.uuid4().hex[:10]
    data = {'login_id':token,'password':'password123!','name':'테스터','phone':'010-1234-5678',
            'email':token+'@example.com','member_type':kind}
    if kind=='BUSINESS':
        data['business']={'biz_reg_no':token,'biz_name':'테스트 카페','ceo_name':'대표'}
    result = c.post('/api/auth/register',json=data)
    assert result.status_code==201,result.json
    mid = result.json['id']
    assert c.post('/api/auth/login',json={'login_id':token,'password':'password123!'}).status_code==200
    return c,mid


def address(client):
    response = client.post('/api/addresses',json={'name':'집','receiver':'수령인','phone':'010-1234-5678',
                           'postcode':'12345','road_address':'서울시 테스트로','detail_address':'101호'})
    assert response.status_code==201,response.json
    return response.json['id']


def recipe(client, visibility='PUBLIC'):
    result = client.post('/api/recipes',json={'title':'테스트 블렌드','visibility':visibility,
                         'beans':[{'bean_id':1,'ratio':40},{'bean_id':2,'ratio':60}]})
    assert result.status_code==201,result.json
    return result.json['id']


def cart(client,rid,qty=1,weight=1):
    result = client.post('/api/cart',json={'recipe_id':rid,'weight_id':weight,'grind_id':1,'quantity':qty})
    assert result.status_code in (200,201),result.json
    return result.json['id']
