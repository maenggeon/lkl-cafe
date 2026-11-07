from functools import wraps

from flask import g, session

from .db import query_one
from .validation import APIError


def current_member():
    if 'member' not in g:
        g.member = None
        if session.get('member_id'):
            g.member = query_one('SELECT id, member_type, status FROM Member WHERE id=%s', (session['member_id'],))
            if not g.member or g.member['status'] != 'ACTIVE':
                session.clear()
                g.member = None
    return g.member


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_member():
            raise APIError('로그인이 필요합니다.', 401)
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_member()['member_type'] != 'ADMIN':
            raise APIError('관리자 권한이 필요합니다.', 403)
        return fn(*args, **kwargs)
    return wrapper


def wholesale_allowed(lock=False):
    member = current_member()
    if not member or member['member_type'] != 'BUSINESS':
        return False
    business = query_one('SELECT approval_status FROM BusinessMember WHERE id=%s' +
                         (' FOR SHARE' if lock else ''), (member['id'],))
    return bool(business and business['approval_status'] == 'APPROVED')
