from flask import Blueprint, jsonify, request, session

from ..auth_utils import admin_required
from ..db import execute, query_all, query_one, transaction
from ..validation import APIError, body, boolean, choice, date_filter, decimal, integer, paginated, pagination, text
from .orders import order_detail

bp = Blueprint('admin', __name__)
BEAN_TEXT = {'bean_code':20,'name':50,'country':30,'region':50,'variety':30,'process':30,
             'roast_level':30,'flavor_note':255,'description':16000,'image_url':500}
TRANSITIONS = {'ORDERED':('PREPARING','CANCELED'),'PREPARING':('SHIPPING','CANCELED'),
               'SHIPPING':('DELIVERED',),'DELIVERED':(),'CANCELED':()}


@bp.get('/admin/ping')
@admin_required
def ping():
    return jsonify(ok=True)


@bp.get('/admin/members')
@admin_required
def members():
    limit,offset = pagination()
    clauses,args = [],[]
    if 'status' in request.args:
        clauses.append('status=%s')
        args.append(choice(request.args['status'],'status',('ACTIVE','DORMANT','SUSPENDED','WITHDRAWN')))
    where = ' WHERE '+' AND '.join(clauses) if clauses else ''
    rows = query_all('SELECT id,login_id,name,member_type,status,created_at FROM Member'+where+
                     ' ORDER BY id DESC LIMIT %s OFFSET %s',(*args,limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM Member'+where,args)['total']
    return paginated(rows,total)


@bp.patch('/admin/members/<int:member_id>/status')
@admin_required
@transaction
def member_status(member_id):
    status = choice(body().get('status'),'status',('ACTIVE','SUSPENDED'))
    if member_id == session['member_id']: raise APIError('본인의 관리자 상태는 변경할 수 없습니다.',409)
    row = query_one('SELECT status,member_type FROM Member WHERE id=%s FOR UPDATE',(member_id,))
    if not row: raise APIError('회원을 찾을 수 없습니다.',404)
    if row['status'] == 'WITHDRAWN' or row['member_type'] == 'ADMIN':
        raise APIError('탈퇴 회원이나 관리자 상태는 변경할 수 없습니다.',409)
    execute('UPDATE Member SET status=%s WHERE id=%s',(status,member_id),commit=False)
    return jsonify(ok=True)


@bp.get('/admin/business-members')
@admin_required
def businesses():
    status = choice(request.args.get('status','PENDING'),'status',('PENDING','APPROVED','REJECTED'))
    limit,offset = pagination()
    rows = query_all('''SELECT b.*,m.login_id,m.name,m.status FROM BusinessMember b JOIN Member m ON m.id=b.id
                        WHERE b.approval_status=%s ORDER BY b.applied_at,b.id LIMIT %s OFFSET %s''',(status,limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM BusinessMember WHERE approval_status=%s',(status,))['total']
    return paginated(rows,total)


@bp.patch('/admin/business-members/<int:member_id>')
@admin_required
@transaction
def approve_business(member_id):
    d = body()
    status = choice(d.get('approval_status',d.get('status')),'approval_status',('APPROVED','REJECTED'))
    reason = text(d,'reject_reason',255,status=='REJECTED') if status=='REJECTED' else None
    row = query_one('SELECT status FROM Member WHERE id=%s FOR UPDATE',(member_id,))
    biz = query_one('SELECT id FROM BusinessMember WHERE id=%s FOR UPDATE',(member_id,))
    if not row or not biz: raise APIError('사업자 회원을 찾을 수 없습니다.',404)
    if row['status'] != 'ACTIVE': raise APIError('활성 회원만 승인/반려할 수 있습니다.',409)
    execute('UPDATE BusinessMember SET approval_status=%s,processed_at=NOW(),reject_reason=%s WHERE id=%s',
            (status,reason,member_id),commit=False)
    return jsonify(ok=True)


@bp.get('/admin/beans')
@admin_required
def beans():
    limit,offset = pagination()
    rows = query_all('SELECT * FROM Bean ORDER BY id DESC LIMIT %s OFFSET %s',(limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM Bean')['total']
    return paginated(rows,total)


def bean_values(d, create):
    values = {}
    for key,size in BEAN_TEXT.items():
        if key in d or (create and key=='name'):
            values[key] = text(d,key,size,key=='name')
    for key in ('price_per_g','biz_price_per_g'):
        if create or key in d: values[key] = decimal(d.get(key),key)
    if 'status' in d: values['status'] = choice(d['status'],'status',('SELLING','PAUSED','ENDED'))
    if 'is_soldout' in d: values['is_soldout'] = boolean(d['is_soldout'],'is_soldout')
    if values.get('image_url') and not values['image_url'].startswith(('https://','http://','/')):
        raise APIError('image_url은 웹 URL 또는 /로 시작하는 경로여야 합니다.')
    if not values: raise APIError('변경할 상품 정보가 필요합니다.')
    return values


@bp.post('/admin/beans')
@admin_required
@transaction
def create_bean():
    values = bean_values(body(),True)
    bid = execute('INSERT INTO Bean ('+','.join(values)+') VALUES ('+','.join(['%s']*len(values))+')',tuple(values.values()),commit=False)
    return jsonify(id=bid),201


@bp.patch('/admin/beans/<int:bean_id>')
@admin_required
@transaction
def update_bean(bean_id):
    values = bean_values(body(),False)
    if not query_one('SELECT id FROM Bean WHERE id=%s FOR UPDATE',(bean_id,)): raise APIError('원두를 찾을 수 없습니다.',404)
    execute('UPDATE Bean SET '+','.join(f'{k}=%s' for k in values)+' WHERE id=%s',(*values.values(),bean_id),commit=False)
    return jsonify(ok=True)


@bp.post('/admin/options/<kind>')
@bp.patch('/admin/options/<kind>/<int:option_id>')
@admin_required
@transaction
def save_option(kind, option_id=None):
    choice(kind,'kind',('weights','grinds'))
    d,values = body(),{}
    table = 'WeightOption' if kind=='weights' else 'GrindOption'
    if kind == 'weights':
        if not option_id or 'weight_g' in d: values['weight_g'] = integer(d.get('weight_g'),'weight_g',100,1000)
        if not option_id or 'label' in d: values['label'] = text(d,'label',20)
        if not option_id or 'discount_rate' in d:
            values['discount_rate'] = decimal(d.get('discount_rate',0),'discount_rate')
            if values['discount_rate'] >= 100: raise APIError('할인율은 100% 미만이어야 합니다.')
    else:
        if not option_id or 'name' in d: values['name'] = text(d,'name',30)
        if not option_id or 'display_order' in d: values['display_order'] = integer(d.get('display_order',0),'display_order',0,10000)
    if 'is_active' in d: values['is_active'] = boolean(d['is_active'],'is_active')
    if not values: raise APIError('변경할 옵션 정보가 필요합니다.')
    if option_id:
        if not query_one(f'SELECT id FROM {table} WHERE id=%s FOR UPDATE',(option_id,)): raise APIError('옵션이 없습니다.',404)
        execute(f'UPDATE {table} SET '+','.join(f'{k}=%s' for k in values)+' WHERE id=%s',(*values.values(),option_id),commit=False)
    else:
        option_id = execute(f'INSERT INTO {table} ('+','.join(values)+') VALUES ('+','.join(['%s']*len(values))+')',tuple(values.values()),commit=False)
    return jsonify(id=option_id),200 if request.method=='PATCH' else 201


@bp.get('/admin/options')
@admin_required
def list_options():
    return jsonify(
        weights=query_all('SELECT * FROM WeightOption ORDER BY weight_g,id'),
        grinds=query_all('SELECT * FROM GrindOption ORDER BY display_order,id'),
    )


@bp.get('/admin/recipes')
@admin_required
def recipes():
    limit,offset = pagination()
    clauses,args = [],[]
    if 'visibility' in request.args:
        clauses.append('visibility=%s')
        args.append(choice(request.args['visibility'],'visibility',('PUBLIC','PRIVATE','BLOCKED')))
    where = ' WHERE '+' AND '.join(clauses) if clauses else ''
    rows = query_all('SELECT * FROM Recipe'+where+' ORDER BY id DESC LIMIT %s OFFSET %s',(*args,limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM Recipe'+where,args)['total']
    return paginated(rows,total)


@bp.patch('/admin/recipes/<int:recipe_id>/block')
@admin_required
@transaction
def block_recipe(recipe_id):
    if not query_one('SELECT id FROM Recipe WHERE id=%s FOR UPDATE',(recipe_id,)): raise APIError('레시피가 없습니다.',404)
    execute("UPDATE Recipe SET visibility='BLOCKED' WHERE id=%s",(recipe_id,),commit=False)
    return jsonify(ok=True)


@bp.delete('/admin/recipes/<int:recipe_id>')
@admin_required
@transaction
def delete_recipe(recipe_id):
    if not query_one('SELECT id FROM Recipe WHERE id=%s FOR UPDATE',(recipe_id,)): raise APIError('레시피가 없습니다.',404)
    execute('DELETE FROM Recipe WHERE id=%s',(recipe_id,),commit=False)
    return jsonify(ok=True)


@bp.get('/admin/orders')
@admin_required
def orders():
    clauses,args = date_filter('ordered_at')
    if 'status' in request.args:
        clauses.append('order_status=%s')
        args.append(choice(request.args['status'],'status',TRANSITIONS))
    limit,offset = pagination()
    where = ' WHERE '+' AND '.join(clauses) if clauses else ''
    rows = query_all('SELECT id,member_id,order_no,order_status,total_amount,pay_method,ordered_at FROM Orders'+
                     where+' ORDER BY ordered_at DESC,id DESC LIMIT %s OFFSET %s',(*args,limit,offset))
    total = query_one('SELECT COUNT(*) AS total FROM Orders'+where,args)['total']
    return paginated(rows,total)


@bp.get('/admin/orders/<int:order_id>')
@admin_required
def get_order(order_id):
    return jsonify(order_detail(order_id,True))


@bp.patch('/admin/orders/<int:order_id>/status')
@admin_required
@transaction
def order_status(order_id):
    d = body()
    target = choice(d.get('order_status',d.get('status')),'order_status',TRANSITIONS)
    row = query_one('SELECT order_status FROM Orders WHERE id=%s FOR UPDATE',(order_id,))
    if not row: raise APIError('주문을 찾을 수 없습니다.',404)
    if target != row['order_status'] and target not in TRANSITIONS[row['order_status']]:
        raise APIError('허용되지 않는 주문 상태 전환입니다.',409)
    execute('UPDATE Orders SET order_status=%s WHERE id=%s',(target,order_id),commit=False)
    return jsonify(ok=True)


@bp.get('/admin/stats/sales')
@admin_required
def sales():
    clauses,args = date_filter('ordered_at')
    where = "order_status='DELIVERED'"+(' AND '+' AND '.join(clauses) if clauses else '')
    totals = query_one(f'SELECT COUNT(*) AS order_count,COALESCE(SUM(total_amount),0) AS total_amount FROM Orders WHERE {where}',args)
    totals['daily'] = query_all(f'''SELECT DATE(ordered_at) AS date,COUNT(*) AS order_count,SUM(total_amount) AS total_amount
                                   FROM Orders WHERE {where} GROUP BY DATE(ordered_at) ORDER BY date''',args)
    return jsonify(totals)


@bp.get('/admin/stats/popular')
@admin_required
def popular():
    clauses,args = date_filter('o.ordered_at')
    limit,_ = pagination()
    where = "o.order_status='DELIVERED'"+(' AND '+' AND '.join(clauses) if clauses else '')
    # 현재 레시피 대신 주문 당시 JSON 배합을 사용한다.
    return jsonify(query_all(f'''SELECT jt.bean_id,jt.name,
        SUM(od.weight_g*od.quantity*jt.ratio/100) AS sold_weight_g
        FROM Orders o JOIN OrderDetail od ON od.order_id=o.id
        JOIN JSON_TABLE(od.recipe_composition,'$[*]' COLUMNS (
          bean_id INT PATH '$.bean_id',name VARCHAR(50) PATH '$.name',ratio DECIMAL(5,2) PATH '$.ratio'
        )) AS jt ON TRUE WHERE {where}
        GROUP BY jt.bean_id,jt.name ORDER BY sold_weight_g DESC,jt.bean_id LIMIT %s''',(*args,limit)))
