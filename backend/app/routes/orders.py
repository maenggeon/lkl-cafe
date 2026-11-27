from decimal import Decimal
import hashlib
import json
import re
import uuid

from flask import Blueprint, jsonify, request, session

from ..auth_utils import login_required, wholesale_allowed
from ..db import execute, query_all, query_one, transaction
from ..validation import APIError, body, choice, integer, paginated, pagination, text
from .pricing import quote

bp = Blueprint('orders', __name__)
PAY_METHODS = ('CARD','BANK_TRANSFER','CASH')


@bp.post('/orders')
@login_required
@transaction
def create_order():
    d = body()
    mid = session['member_id']
    key = request.headers.get('Idempotency-Key')
    if key is not None and not re.fullmatch(r'[\x21-\x7e]{1,64}',key):
        raise APIError('Idempotency-Key는 공백 없는 ASCII 1~64자여야 합니다.')
    fingerprint = hashlib.sha256(json.dumps(d,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if key:
        previous = query_one('SELECT id,order_no,total_amount,request_hash FROM Orders WHERE member_id=%s AND idempotency_key=%s FOR UPDATE',(mid,key))
        if previous:
            if previous.pop('request_hash') != fingerprint:
                raise APIError('동일 Idempotency-Key에 다른 주문 요청을 사용할 수 없습니다.',409)
            return jsonify(**previous,replayed=True),200
    address_id = integer(d.get('address_id'),'address_id')
    pay = choice(d.get('pay_method'),'pay_method',PAY_METHODS)
    memo = text(d,'ship_memo',255,False)
    address = query_one('SELECT * FROM Address WHERE id=%s AND member_id=%s FOR SHARE',(address_id,mid))
    if not address: raise APIError('본인의 배송지를 선택해 주세요.',404)
    carts = query_all('SELECT * FROM Cart WHERE member_id=%s ORDER BY recipe_id,weight_id,id FOR UPDATE',(mid,))
    if not carts: raise APIError('장바구니가 비어 있습니다.',409)
    wholesale = wholesale_allowed(True)
    lines,total = [],Decimal('0')
    for cart in carts:
        line = quote(mid,cart['recipe_id'],cart['weight_id'],cart['grind_id'],wholesale,True)
        line['quantity'] = cart['quantity']
        total += line['unit_price']*cart['quantity']
        lines.append(line)
    if total > Decimal('9999999999.99'): raise APIError('주문 총액 한도를 초과했습니다.',409)
    order_no = 'LKL'+uuid.uuid4().hex[:26].upper()
    oid = execute('''INSERT INTO Orders (member_id,order_no,receiver,receiver_phone,postcode,ship_addr,ship_memo,
                     pay_method,total_amount,idempotency_key,request_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                  (mid,order_no,address['receiver'],address['phone'],address['postcode'],address['addr'],memo,pay,total,key,fingerprint),commit=False)
    for line in lines:
        execute('''INSERT INTO OrderDetail (order_id,recipe_id,recipe_title,weight_g,grind_name,quantity,recipe_composition,unit_price)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                (oid,line['recipe_id'],line['recipe_title'],line['weight_g'],line['grind_name'],line['quantity'],
                 json.dumps(line['recipe_composition'],ensure_ascii=False),line['unit_price']),commit=False)
    execute('DELETE FROM Cart WHERE member_id=%s',(mid,),commit=False)
    return jsonify(id=oid,order_no=order_no,total_amount=total),201


@bp.get('/orders')
@login_required
def list_orders():
    limit,offset = pagination()
    rows = query_all('''SELECT id,order_no,order_status,total_amount,pay_method,ordered_at
                                FROM Orders WHERE member_id=%s ORDER BY ordered_at DESC,id DESC LIMIT %s OFFSET %s''',
                     (session['member_id'],limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM Orders WHERE member_id=%s',(session['member_id'],))['total']
    return paginated(rows,total)


def order_detail(order_id, admin=False):
    sql,args = 'SELECT * FROM Orders WHERE id=%s',[order_id]
    if not admin:
        sql += ' AND member_id=%s'
        args.append(session['member_id'])
    row = query_one(sql,args)
    if not row: raise APIError('주문을 찾을 수 없습니다.',404)
    row.pop('idempotency_key',None)
    row.pop('request_hash',None)
    row['items'] = query_all('SELECT * FROM OrderDetail WHERE order_id=%s ORDER BY id',(order_id,))
    for item in row['items']:
        if isinstance(item['recipe_composition'],str):
            item['recipe_composition'] = json.loads(item['recipe_composition'])
        item['subtotal'] = item['unit_price']*item['quantity']
    return row


@bp.get('/orders/<int:order_id>')
@login_required
def get_order(order_id):
    return jsonify(order_detail(order_id))
