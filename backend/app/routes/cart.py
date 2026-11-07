from decimal import Decimal

from flask import Blueprint, jsonify, session

from ..auth_utils import login_required, wholesale_allowed
from ..db import execute, query_all, query_one, transaction
from ..validation import APIError, body, integer
from .pricing import quote

bp = Blueprint('cart', __name__)


@bp.get('/cart')
@login_required
def get_cart():
    items = query_all('SELECT * FROM Cart WHERE member_id=%s ORDER BY id',(session['member_id'],))
    wholesale = wholesale_allowed()
    total = Decimal('0')
    for row in items:
        try:
            row.update(quote(session['member_id'], row['recipe_id'],row['weight_id'],row['grind_id'],wholesale))
            row['subtotal'] = row['unit_price']*row['quantity']
            row['available'] = True
            total += row['subtotal']
        except APIError as error:
            row.update(available=False,error=error.message,subtotal=None)
    return jsonify(items=items,total_amount=total)


@bp.post('/cart')
@login_required
@transaction
def add_cart():
    d = body()
    recipe,weight,grind = [integer(d.get(k),k) for k in ('recipe_id','weight_id','grind_id')]
    qty = integer(d.get('quantity',1),'quantity',1,999)
    quote(session['member_id'],recipe,weight,grind,lock=True)
    row = query_one('SELECT * FROM Cart WHERE member_id=%s AND recipe_id=%s AND weight_id=%s FOR UPDATE',
                    (session['member_id'],recipe,weight))
    if row:
        if row['grind_id'] != grind:
            raise APIError('동일 레시피·무게에는 한 분쇄도만 담을 수 있습니다. 기존 항목의 분쇄도를 변경해 주세요.',409)
        qty = integer(row['quantity']+qty,'quantity',1,999)
        execute('UPDATE Cart SET quantity=%s WHERE id=%s',(qty,row['id']),commit=False)
        return jsonify(id=row['id'],quantity=qty),200
    cid = execute('INSERT INTO Cart (member_id,recipe_id,weight_id,grind_id,quantity) VALUES (%s,%s,%s,%s,%s)',
                  (session['member_id'],recipe,weight,grind,qty),commit=False)
    return jsonify(id=cid,quantity=qty),201


def owned(cid):
    row = query_one('SELECT * FROM Cart WHERE id=%s AND member_id=%s FOR UPDATE',(cid,session['member_id']))
    if not row: raise APIError('장바구니 항목을 찾을 수 없습니다.',404)
    return row


@bp.patch('/cart/<int:cart_id>')
@login_required
@transaction
def update_cart(cart_id):
    row,d = owned(cart_id),body()
    if not any(k in d for k in ('quantity','grind_id')): raise APIError('quantity 또는 grind_id가 필요합니다.')
    qty = integer(d.get('quantity',row['quantity']),'quantity',1,999)
    grind = integer(d.get('grind_id',row['grind_id']),'grind_id')
    quote(session['member_id'],row['recipe_id'],row['weight_id'],grind,lock=True)
    execute('UPDATE Cart SET quantity=%s,grind_id=%s WHERE id=%s',(qty,grind,cart_id),commit=False)
    return jsonify(ok=True)


@bp.delete('/cart/<int:cart_id>')
@login_required
@transaction
def delete_cart(cart_id):
    owned(cart_id)
    execute('DELETE FROM Cart WHERE id=%s',(cart_id,),commit=False)
    return jsonify(ok=True)
