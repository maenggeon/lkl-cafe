from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from flask import jsonify, request


class APIError(Exception):
    def __init__(self, message, status=400, extra=None):
        self.message, self.status, self.extra = message, status, extra or {}


def body():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise APIError('JSON 객체를 입력해 주세요.')
    return value


def text(data, key, maximum, required=True):
    value = data.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or (required and not value.strip()) or len(value) > maximum:
        raise APIError(f'{key}: 최대 {maximum}자 문자열이 필요합니다.')
    return value.strip()


def integer(value, name, minimum=1, maximum=2147483647):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise APIError(f'{name}: 정수를 입력해 주세요.')
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise APIError(f'{name}: 정수를 입력해 주세요.') from None
    if not minimum <= result <= maximum:
        raise APIError(f'{name}: {minimum}~{maximum} 범위여야 합니다.')
    return result


def decimal(value, name, maximum=Decimal('99999999.99')):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0 or result > maximum or result != result.quantize(Decimal('.01')):
            raise ValueError
        return result
    except (InvalidOperation, ValueError):
        raise APIError(f'{name}: 음수가 아닌 소수 둘째 자리까지의 값을 입력해 주세요.') from None


def choice(value, name, options):
    if not isinstance(value, str) or value not in options:
        raise APIError(f"{name}: {', '.join(options)} 중 하나를 입력해 주세요.")
    return value


def boolean(value, name):
    if not isinstance(value, bool):
        raise APIError(f'{name}: true 또는 false를 입력해 주세요.')
    return value


def pagination():
    return (integer(request.args.get('limit', '20'), 'limit', 1, 100),
            integer(request.args.get('offset', '0'), 'offset', 0))


def paginated(rows, total):
    response = jsonify(rows)
    response.headers['X-Total-Count'] = str(total)
    return response


def date_filter(column):
    clauses, args = [], []
    start, end = request.args.get('start_date'), request.args.get('end_date')
    try:
        lo = date.fromisoformat(start) if start else None
        hi = date.fromisoformat(end) if end else None
        if lo and hi and lo > hi:
            raise ValueError
        if lo:
            clauses.append(f'{column} >= %s')
            args.append(lo)
        if hi:
            clauses.append(f'{column} < %s')
            args.append(hi + timedelta(days=1))
    except (ValueError, OverflowError):
        raise APIError('기간은 YYYY-MM-DD 형식이며 시작일이 종료일보다 늦을 수 없습니다.') from None
    return clauses, args
