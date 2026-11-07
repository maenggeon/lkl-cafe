import re

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from ..auth_utils import login_required
from ..db import execute, query_one, transaction
from ..validation import APIError, body, choice, text

bp = Blueprint('auth', __name__)


def profile_fields(d):
    values = {k: text(d, k, n) for k, n in [('name', 20), ('phone', 20), ('email', 50)] if k in d}
    if 'email' in values and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', values['email']):
        raise APIError('이메일 형식을 확인해 주세요.')
    return values


def password(d, key='password'):
    value = text(d, key, 128)
    if len(value) < 8:
        raise APIError('비밀번호는 8자 이상이어야 합니다.')
    return generate_password_hash(value)


def business_fields(d):
    return {k: text(d, k, n) for k, n in [('biz_reg_no', 20), ('biz_name', 100), ('ceo_name', 50)]}


@bp.post('/auth/register')
@transaction
def register():
    d = body()
    login_id = text(d, 'login_id', 20)
    values = profile_fields(d)
    if len(values) != 3:
        raise APIError('name, phone, email이 필요합니다.')
    kind = choice(d.get('member_type', 'GENERAL'), 'member_type', ('GENERAL', 'BUSINESS'))
    hashed = password(d)
    business = None
    if kind == 'BUSINESS':
        if not isinstance(d.get('business'), dict):
            raise APIError('business 객체가 필요합니다.')
        business = business_fields(d['business'])
    mid = execute('INSERT INTO Member (login_id,password_hash,name,phone,email,member_type) VALUES (%s,%s,%s,%s,%s,%s)',
                  (login_id, hashed, values['name'], values['phone'], values['email'], kind), commit=False)
    if business:
        execute('INSERT INTO BusinessMember (id,biz_reg_no,biz_name,ceo_name) VALUES (%s,%s,%s,%s)',
                (mid, business['biz_reg_no'], business['biz_name'], business['ceo_name']), commit=False)
    return jsonify(id=mid), 201


@bp.post('/auth/login')
def login():
    d = body()
    login_id = text(d, 'login_id', 20)
    supplied = text(d, 'password', 128)
    m = query_one('SELECT * FROM Member WHERE login_id=%s', (login_id,))
    if not m or not check_password_hash(m['password_hash'], supplied):
        raise APIError('아이디 또는 비밀번호가 올바르지 않습니다.', 401)
    if m['status'] != 'ACTIVE':
        raise APIError('로그인할 수 없는 계정입니다.', 403)
    session.clear()
    session['member_id'] = m['id']
    return jsonify(id=m['id'], name=m['name'], member_type=m['member_type'])


@bp.post('/auth/logout')
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get('/auth/me')
@login_required
def me():
    m = query_one('SELECT id,login_id,name,phone,email,member_type,status FROM Member WHERE id=%s', (session['member_id'],))
    m['business'] = query_one('SELECT * FROM BusinessMember WHERE id=%s', (m['id'],))
    return jsonify(m)


@bp.patch('/auth/me')
@login_required
@transaction
def update_me():
    d = body()
    values = profile_fields(d)
    if 'password' in d:
        m = query_one('SELECT password_hash FROM Member WHERE id=%s', (session['member_id'],))
        if not check_password_hash(m['password_hash'], text(d, 'current_password', 128)):
            raise APIError('현재 비밀번호가 올바르지 않습니다.', 403)
        values['password_hash'] = password(d)
    if not values:
        raise APIError('변경할 회원 정보를 입력해 주세요.')
    execute('UPDATE Member SET ' + ','.join(f'{k}=%s' for k in values) + ' WHERE id=%s',
            (*values.values(), session['member_id']), commit=False)
    return jsonify(ok=True)


@bp.delete('/auth/me')
@login_required
@transaction
def withdraw():
    mid = session['member_id']
    m = query_one('SELECT password_hash FROM Member WHERE id=%s', (mid,))
    if not check_password_hash(m['password_hash'], text(body(), 'password', 128)):
        raise APIError('비밀번호가 올바르지 않습니다.', 403)
    execute("UPDATE Member SET status='WITHDRAWN' WHERE id=%s", (mid,), commit=False)
    execute("UPDATE Recipe SET visibility='PRIVATE' WHERE member_id=%s AND visibility='PUBLIC'", (mid,), commit=False)
    execute('DELETE FROM Cart WHERE member_id=%s', (mid,), commit=False)
    session.clear()
    return jsonify(ok=True)


@bp.patch('/auth/business')
@login_required
@transaction
def update_business():
    d = business_fields(body())
    mid = session['member_id']
    if not query_one('SELECT id FROM BusinessMember WHERE id=%s FOR UPDATE', (mid,)):
        raise APIError('사업자 회원 정보가 없습니다.', 404)
    execute("""UPDATE BusinessMember SET biz_reg_no=%s,biz_name=%s,ceo_name=%s,
               approval_status='PENDING',applied_at=NOW(),processed_at=NULL,reject_reason=NULL WHERE id=%s""",
            (d['biz_reg_no'], d['biz_name'], d['ceo_name'], mid), commit=False)
    return jsonify(ok=True, approval_status='PENDING')
