from concurrent.futures import ThreadPoolExecutor
import json
import uuid

import pymysql
import pytest

from conftest import address,cart,member,recipe
from app import db


def test_full_order_snapshots_and_statistics(app,admin):
    c,mid = member(app)
    aid = address(c)
    rid = recipe(c)
    cid = cart(c,rid,2,2)
    assert c.get('/api/cart').json['total_amount']==43456
    assert c.patch(f'/api/cart/{cid}',json={'quantity':3}).status_code==200
    original = c.get('/api/cart').json['total_amount']
    payload = {'address_id':aid,'pay_method':'CARD'}
    headers = {'Idempotency-Key':uuid.uuid4().hex}
    response = c.post('/api/orders',json=payload,headers=headers)
    assert response.status_code==201,response.json
    oid = response.json['id']
    assert response.json['total_amount']==original
    assert c.get('/api/cart').json['items']==[]
    retry = c.post('/api/orders',json=payload,headers=headers)
    assert retry.status_code==200 and retry.json['id']==oid
    assert c.post('/api/orders',json={**payload,'pay_method':'CASH'},headers=headers).status_code==409
    before = c.get(f'/api/orders/{oid}').json
    assert c.patch(f'/api/addresses/{aid}',json={'road_address':'변경된 주소'}).status_code==200
    assert admin.patch('/api/admin/beans/1',json={'price_per_g':99}).status_code==200
    assert c.patch(f'/api/recipes/{rid}',json={'title':'변경된 제목','beans':[{'bean_id':1,'ratio':50},{'bean_id':3,'ratio':50}]}).status_code==200
    assert c.delete(f'/api/recipes/{rid}').status_code==200
    after = c.get(f'/api/orders/{oid}').json
    assert after['ship_addr']==before['ship_addr']
    assert after['items'][0]['recipe_composition']==before['items'][0]['recipe_composition']
    assert after['items'][0]['recipe_title']==before['items'][0]['recipe_title']
    assert after['items'][0]['recipe_id'] is None
    assert after['total_amount']==original
    assert admin.patch(f'/api/admin/orders/{oid}/status',json={'status':'DELIVERED'}).status_code==409
    for status in ('PREPARING','SHIPPING','DELIVERED'):
        assert admin.patch(f'/api/admin/orders/{oid}/status',json={'status':status}).status_code==200
    assert admin.get('/api/admin/stats/sales').json['total_amount']>=original
    popular = admin.get('/api/admin/stats/popular').json
    by_id = {r['bean_id']:r['sold_weight_g'] for r in popular}
    assert by_id[1]>=600 and by_id[2]>=900
    assert admin.patch('/api/admin/beans/1',json={'price_per_g':55}).status_code==200


def test_business_price_and_live_authorization(app,admin):
    c,mid = member(app,'BUSINESS')
    assert 'biz_price_per_g' not in c.get('/api/beans/1').json
    aid,rid = address(c),recipe(c)
    cart(c,rid)
    assert c.get('/api/cart').json['total_amount']==8960
    assert admin.patch(f'/api/admin/business-members/{mid}',json={'approval_status':'REJECTED'}).status_code==400
    assert admin.patch(f'/api/admin/business-members/{mid}',json={'approval_status':'APPROVED'}).status_code==200
    assert c.get('/api/beans/1').json['biz_price_per_g']==45
    assert c.get('/api/cart').json['total_amount']==7200
    assert c.patch('/api/auth/business',json={'biz_reg_no':str(uuid.uuid4())[:20],'biz_name':'새 상호','ceo_name':'대표'}).status_code==200
    assert 'biz_price_per_g' not in c.get('/api/beans/1').json
    assert admin.patch(f'/api/admin/members/{mid}/status',json={'status':'SUSPENDED'}).status_code==200
    assert c.get('/api/cart').status_code==401


def test_ownership_visibility_and_block(app,admin):
    owner,mid = member(app)
    other,_ = member(app)
    aid = address(owner)
    rid = recipe(owner,'PRIVATE')
    assert other.get(f'/api/recipes/{rid}').status_code==404
    assert other.post(f'/api/recipes/{rid}/like').status_code==404
    assert other.post('/api/cart',json={'recipe_id':rid,'weight_id':1,'grind_id':1}).status_code==409
    assert other.patch(f'/api/addresses/{aid}',json={'name':'침입'}).status_code==404
    assert owner.get(f'/api/recipes/{rid}').json['view_count']==0
    assert owner.patch(f'/api/recipes/{rid}',json={'visibility':'PUBLIC'}).status_code==200
    assert other.post(f'/api/recipes/{rid}/like').status_code==201
    assert other.post(f'/api/recipes/{rid}/like').status_code==409
    assert admin.patch(f'/api/admin/recipes/{rid}/block').status_code==200
    assert owner.patch(f'/api/recipes/{rid}',json={'visibility':'PUBLIC'}).status_code==403
    assert other.get(f'/api/recipes/{rid}').status_code==404
    assert other.get('/api/admin/members').status_code==403


def test_defaults_and_withdrawal(app):
    c,mid = member(app)
    one,two = address(c),address(c)
    assert c.patch(f'/api/addresses/{two}',json={'is_default':True}).status_code==200
    assert sum(a['is_default'] for a in c.get('/api/addresses').json)==1
    assert c.delete(f'/api/addresses/{two}').status_code==200
    assert c.get('/api/addresses').json[0]['is_default']==1
    rid = recipe(c)
    cart(c,rid)
    result = c.post('/api/orders',json={'address_id':one,'pay_method':'CARD'})
    assert result.status_code==201,result.json
    oid = result.json['id']
    assert c.post(f'/api/recipes/{rid}/like').status_code==201
    assert c.delete('/api/auth/me',json={'password':'password123!'}).status_code==200
    assert c.get('/api/auth/me').status_code==401
    with app.app_context():
        assert db.query_one('SELECT order_status FROM Orders WHERE id=%s',(oid,))
        assert db.query_one('SELECT visibility FROM Recipe WHERE id=%s',(rid,))['visibility']=='PRIVATE'
        assert db.query_one('SELECT member_id FROM RecipeLike WHERE member_id=%s AND recipe_id=%s',(mid,rid))


def test_checkout_rollback_and_soldout_recheck(app,admin,monkeypatch):
    c,mid = member(app)
    aid,rid = address(c),recipe(c)
    cart(c,rid)
    admin.patch('/api/admin/beans/1',json={'is_soldout':True})
    assert c.post('/api/orders',json={'address_id':aid,'pay_method':'CARD'}).status_code==409
    assert len(c.get('/api/cart').json['items'])==1
    admin.patch('/api/admin/beans/1',json={'is_soldout':False})
    from app.routes import orders
    original = orders.execute
    def failing(sql,*args,**kwargs):
        if 'INSERT INTO OrderDetail' in sql: raise RuntimeError('simulated storage failure')
        return original(sql,*args,**kwargs)
    monkeypatch.setattr(orders,'execute',failing)
    with pytest.raises(RuntimeError): c.post('/api/orders',json={'address_id':aid,'pay_method':'CARD'})
    with app.app_context():
        assert not db.query_all('SELECT id FROM Orders WHERE member_id=%s',(mid,))
        assert len(db.query_all('SELECT id FROM Cart WHERE member_id=%s',(mid,)))==1


def test_duplicate_cart_and_concurrent_checkout(app):
    c,mid = member(app)
    aid,rid = address(c),recipe(c)
    cid = cart(c,rid)
    assert cart(c,rid)==cid
    assert c.get('/api/cart').json['items'][0]['quantity']==2
    assert c.post('/api/cart',json={'recipe_id':rid,'weight_id':1,'grind_id':2}).status_code==409
    cookie = c.get_cookie('session').value
    key = uuid.uuid4().hex
    def checkout(_):
        with app.test_client() as parallel:
            parallel.set_cookie('session',cookie)
            return parallel.post('/api/orders',json={'address_id':aid,'pay_method':'CARD'},headers={'Idempotency-Key':key})
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(checkout,range(4)))
    assert sorted(r.status_code for r in results)==[200,200,200,201],[(r.status_code,r.json) for r in results]
    assert len({r.json['id'] for r in results})==1


def test_input_errors(app,client):
    assert client.get('/api/beans?limit=-1').status_code==400
    assert client.post('/api/auth/register',json=[]).status_code==400
    assert client.post('/api/auth/register',json={'login_id':1}).status_code==400
    assert client.post('/api/auth/login',json={'login_id':'admin','password':{}}).status_code==400
    c,_ = member(app)
    for ratio in ('NaN','Infinity',40.001):
        assert c.post('/api/recipes',json={'title':'잘못된 비율','beans':[{'bean_id':1,'ratio':ratio},{'bean_id':2,'ratio':60}]}).status_code==400
    assert c.post('/api/cart',json={'recipe_id':1,'weight_id':1,'grind_id':1,'quantity':True}).status_code==400
    assert c.post('/api/orders',json={},headers={'Origin':'https://evil.example'}).status_code==403
    # nginx의 Host $host가 외부 포트를 제거한 경우에도 기존 프론트 요청은 동작한다.
    assert c.post('/api/cart',json={},headers={'Origin':'http://localhost:8080','Host':'localhost'}).status_code==400
    assert client.post('/api/nl2sql',json={'question':'원두 목록'}).status_code==503


def test_readonly_views_and_nl2sql(app,client,admin,monkeypatch):
    from app.routes import nl2sql
    with app.app_context():
        conn = db.get_readonly_db()
        with conn.cursor() as cur:
            cur.execute('SELECT * FROM public_beans')
            assert 'biz_price_per_g' not in cur.fetchone()
            with pytest.raises(pymysql.MySQLError): cur.execute('SELECT password_hash FROM Member')
            with pytest.raises(pymysql.MySQLError): cur.execute("UPDATE Bean SET status='ENDED' WHERE id=1")
        conn.close()
    monkeypatch.setattr(nl2sql,'generate_sql',lambda question,admin:'SELECT name,price_per_g FROM public_beans ORDER BY id')
    result = client.post('/api/nl2sql',json={'question':'원두 목록'})
    assert result.status_code==200,result.json
    assert result.json['columns']==['name','price_per_g']
    monkeypatch.setattr(nl2sql,'generate_sql',lambda question,admin:'SELECT SUM(total_amount) AS total FROM report_orders')
    rejected = client.post('/api/nl2sql',json={'question':'매출'})
    assert rejected.status_code==422
    # 검사기가 거절한 SQL도 응답에 담긴다
    assert rejected.json['sql']=='SELECT SUM(total_amount) AS total FROM report_orders' and rejected.json['error']
    assert admin.post('/api/nl2sql',json={'question':'매출'}).status_code==200
    # 실행에 실패한 SQL도 응답에 담긴다
    monkeypatch.setattr(nl2sql,'generate_sql',lambda question,admin:'SELECT no_such_column FROM public_beans')
    failed = client.post('/api/nl2sql',json={'question':'없는 컬럼'})
    assert failed.status_code==422 and 'no_such_column' in failed.json['sql']


def test_frontend_support_fields_and_admin_options(app,client,admin):
    c,mid = member(app)
    rid = recipe(c)
    assert c.get(f'/api/recipes/{rid}').json['liked_by_me'] is False
    assert c.post(f'/api/recipes/{rid}/like').status_code==201
    assert c.get(f'/api/recipes/{rid}').json['liked_by_me'] is True
    rows=c.get('/api/recipes?mine=true').json
    assert next(r for r in rows if r['id']==rid)['liked_by_me'] is True
    assert client.get(f'/api/recipes/{rid}').json['liked_by_me'] is False
    assert c.delete(f'/api/recipes/{rid}/like').status_code==200
    assert c.get(f'/api/recipes/{rid}').json['liked_by_me'] is False
    assert client.get('/api/admin/options').status_code==401
    assert c.get('/api/admin/options').status_code==403
    response=admin.post('/api/admin/options/grinds',json={'name':'비활성 검증 분쇄도','is_active':False})
    assert response.status_code==201,response.json
    oid=response.json['id']
    assert any(o['id']==oid and not o['is_active'] for o in admin.get('/api/admin/options').json['grinds'])
    assert all(o['id']!=oid for o in client.get('/api/options').json['grinds'])
    assert client.get('/api/health').json['features']['nl2sql'] is False
