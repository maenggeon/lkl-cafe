from flask import Blueprint, jsonify, session

from ..auth_utils import login_required
from ..db import execute, query_all, query_one, transaction
from ..validation import APIError, body, boolean, text

bp = Blueprint('addresses', __name__)
FIELDS = {'name':20, 'receiver':20, 'phone':20, 'postcode':10, 'road_address':255,
          'jibun_address':255, 'detail_address':255, 'extra_address':100}
REQUIRED = {'name','receiver','phone','postcode','road_address'}


def owned(address_id, lock=False):
    row = query_one('SELECT * FROM Address WHERE id=%s AND member_id=%s' + (' FOR UPDATE' if lock else ''),
                    (address_id, session['member_id']))
    if not row:
        raise APIError('배송지를 찾을 수 없습니다.', 404)
    return row


@bp.get('/addresses')
@login_required
def list_addresses():
    return jsonify(query_all('SELECT * FROM Address WHERE member_id=%s ORDER BY is_default DESC,id', (session['member_id'],)))


@bp.post('/addresses')
@login_required
@transaction
def create_address():
    return save(None)


@bp.patch('/addresses/<int:address_id>')
@login_required
@transaction
def update_address(address_id):
    return save(address_id)


def save(address_id):
    d = body()
    row = owned(address_id, True) if address_id else {}
    for key, size in FIELDS.items():
        if not address_id or key in d:
            row[key] = text(d, key, size, key in REQUIRED)
    default = boolean(d['is_default'], 'is_default') if 'is_default' in d else bool(row.get('is_default', False))
    if not address_id and not query_one('SELECT id FROM Address WHERE member_id=%s LIMIT 1', (session['member_id'],)):
        default = True
    row['addr'] = ' '.join(v for v in (row['road_address'], row['detail_address']) if v)
    if len(row['addr']) > 255:
        raise APIError('합친 주소는 255자 이하여야 합니다.')
    if default:
        execute('UPDATE Address SET is_default=FALSE WHERE member_id=%s', (session['member_id'],), commit=False)
    row['is_default'] = default
    keys = [*FIELDS, 'addr', 'is_default']
    if address_id:
        execute('UPDATE Address SET '+','.join(f'{k}=%s' for k in keys)+' WHERE id=%s',
                (*[row[k] for k in keys], address_id), commit=False)
    else:
        address_id = execute('INSERT INTO Address (member_id,'+','.join(keys)+') VALUES ('+','.join(['%s']*(len(keys)+1))+')',
                             (session['member_id'], *[row[k] for k in keys]), commit=False)
    return jsonify(id=address_id), 200 if row.get('id') else 201


@bp.delete('/addresses/<int:address_id>')
@login_required
@transaction
def delete_address(address_id):
    row = owned(address_id, True)
    execute('DELETE FROM Address WHERE id=%s', (address_id,), commit=False)
    if row['is_default']:
        execute('UPDATE Address SET is_default=TRUE WHERE member_id=%s ORDER BY id LIMIT 1', (session['member_id'],), commit=False)
    return jsonify(ok=True)
