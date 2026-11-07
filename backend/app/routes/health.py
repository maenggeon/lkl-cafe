from flask import Blueprint, current_app, jsonify

from ..db import query_one

bp = Blueprint("health", __name__)


@bp.get("/health")
def health():
    row = query_one("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema = DATABASE() AND table_type='BASE TABLE'")
    return jsonify(status="ok", tables=row["n"], features={"nl2sql":bool(current_app.config['LLM_API_KEY'])})
