from flask import Blueprint, jsonify, request

from ..auth_utils import wholesale_allowed
from ..db import query_all, query_one
from ..validation import APIError, choice, decimal, paginated, pagination

bp = Blueprint('beans', __name__)
PUBLIC_COLS = ['id','bean_code','name','country','region','variety','process','roast_level',
               'flavor_note','description','image_url','price_per_g','is_soldout','status','created_at']
SORTS = {'latest':'id DESC','price_asc':'price_per_g ASC,id','price_desc':'price_per_g DESC,id','name':'name,id'}


@bp.get('/beans/filters')
def bean_filters():
    rows = query_all("SELECT DISTINCT roast_level,process FROM Bean WHERE status <> 'ENDED'")
    return jsonify(
        roast_levels=sorted({row['roast_level'] for row in rows if row['roast_level']}),
        processes=sorted({row['process'] for row in rows if row['process']}),
    )


@bp.get('/beans')
def list_beans():
    clauses, args = ["status <> 'ENDED'"], []
    for key in ('country','roast_level','process'):
        if request.args.get(key):
            clauses.append(f'{key}=%s')
            args.append(request.args[key])
    if request.args.get('q'):
        clauses.append('(name LIKE %s OR flavor_note LIKE %s)')
        args.extend(['%'+request.args['q']+'%']*2)
    low = high = None
    for key, op in [('min_price','>='), ('max_price','<=')]:
        if key in request.args:
            value = decimal(request.args[key], key)
            clauses.append(f'price_per_g {op} %s')
            args.append(value)
            if key == 'min_price': low = value
            else: high = value
    if low is not None and high is not None and low > high:
        raise APIError('최소 가격은 최대 가격 이하여야 합니다.')
    sort = choice(request.args.get('sort','latest'),'sort',SORTS)
    cols = PUBLIC_COLS + (['biz_price_per_g'] if wholesale_allowed() else [])
    limit, offset = pagination()
    where = ' WHERE '+' AND '.join(clauses)
    rows = query_all('SELECT '+','.join(cols)+' FROM Bean'+where+f' ORDER BY {SORTS[sort]} LIMIT %s OFFSET %s',
                     (*args, limit, offset))
    total = query_one('SELECT COUNT(*) AS total FROM Bean'+where,args)['total']
    return paginated(rows,total)


@bp.get('/beans/<int:bean_id>')
def get_bean(bean_id):
    cols = PUBLIC_COLS + (['biz_price_per_g'] if wholesale_allowed() else [])
    row = query_one('SELECT '+','.join(cols)+" FROM Bean WHERE id=%s AND status <> 'ENDED'", (bean_id,))
    if not row:
        raise APIError('원두를 찾을 수 없습니다.', 404)
    return jsonify(row)
