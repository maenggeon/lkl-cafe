from datetime import date, datetime
from decimal import Decimal

from flask import Flask, jsonify
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException
import pymysql

from . import db
from .config import Config
from .validation import APIError


class JSONProvider(DefaultJSONProvider):
    """Decimal -> float, datetime -> ISO 문자열, 한글은 그대로 출력."""
    ensure_ascii = False

    @staticmethod
    def default(o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (datetime, date)):
            return o.isoformat(sep=" ") if isinstance(o, datetime) else o.isoformat()
        return DefaultJSONProvider.default(o)


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    app.json = JSONProvider(app)

    db.init_app(app)

    from .routes import register_blueprints
    register_blueprints(app)

    @app.before_request
    def verify_origin():
        from flask import request
        if request.method in ('POST', 'PATCH', 'PUT', 'DELETE'):
            origin = request.headers.get('Origin')
            allowed = set(app.config['TRUSTED_ORIGINS']) | {request.host_url.rstrip('/')}
            if origin and origin not in allowed:
                raise APIError('동일 출처 요청만 허용됩니다.', 403)

    @app.errorhandler(APIError)
    def api_error(error):
        return jsonify({**error.extra, 'error':error.message}), error.status

    @app.errorhandler(pymysql.MySQLError)
    def database_error(error):
        if isinstance(error, pymysql.IntegrityError):
            return jsonify(error='중복되거나 참조 중인 데이터입니다. 입력값을 확인해 주세요.'), 409
        app.logger.exception('Database operation failed')
        return jsonify(error='DB 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.'), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(404)
    def not_found(_):
        return jsonify(error="not found"), 404

    @app.errorhandler(500)
    def server_error(_):
        return jsonify(error="internal server error"), 500

    return app
