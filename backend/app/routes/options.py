from flask import Blueprint, jsonify

from ..db import query_all

bp = Blueprint("options", __name__)


@bp.get("/options")
def options():
    """장바구니 화면용 무게/분쇄도 옵션."""
    return jsonify(
        weights=query_all("SELECT id, weight_g, label, discount_rate FROM WeightOption WHERE is_active ORDER BY weight_g"),
        grinds=query_all("SELECT id, name FROM GrindOption WHERE is_active ORDER BY display_order"),
    )
