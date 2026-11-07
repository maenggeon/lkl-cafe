"""PyMySQL 기반 DB 헬퍼. 수업 특성상 ORM 없이 SQL 을 직접 작성한다."""
import pymysql
import pymysql.cursors
from functools import wraps
from flask import current_app, g, session

from .validation import APIError


def _connect(user=None, password=None):
    c = current_app.config
    return pymysql.connect(
        host=c["DB_HOST"],
        port=c["DB_PORT"],
        user=user or c["DB_USER"],
        password=password if password is not None else c["DB_PASSWORD"],
        database=c["DB_NAME"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
        init_command="SET time_zone = '+09:00', transaction_isolation = 'READ-COMMITTED'",
    )


def get_db():
    if "db" not in g:
        g.db = _connect()
    return g.db


def get_readonly_db():
    """NL2SQL 실행 전용 (SELECT 권한만 있는 계정)."""
    c = current_app.config
    return _connect(c["NL2SQL_DB_USER"], c["NL2SQL_DB_PASSWORD"])


def close_db(_=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.rollback()
        conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query_all(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def query_one(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def execute(sql, args=None, commit=True):
    """INSERT/UPDATE/DELETE 실행. lastrowid 반환."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(sql, args)
        last_id = cur.lastrowid
    if commit:
        conn.commit()
    return last_id


def transaction(fn):
    """동일 회원의 장바구니/배송지/주문 변경을 직렬화한다."""
    @wraps(fn)
    def wrapped(*args, **kwargs):
        conn = get_db()
        try:
            if session.get('member_id'):
                member = query_one('SELECT id, member_type, status FROM Member WHERE id=%s FOR UPDATE',
                                   (session['member_id'],))
                if not member or member['status'] != 'ACTIVE':
                    session.clear()
                    raise APIError('사용할 수 없는 계정입니다.', 403)
                g.member = member
            result = fn(*args, **kwargs)
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
    return wrapped
