def register_blueprints(app):
    from .health import bp as health_bp
    from .auth import bp as auth_bp
    from .beans import bp as beans_bp
    from .options import bp as options_bp
    from .recipes import bp as recipes_bp
    from .cart import bp as cart_bp
    from .orders import bp as orders_bp
    from .admin import bp as admin_bp
    from .nl2sql import bp as nl2sql_bp
    from .addresses import bp as addresses_bp

    for bp in (health_bp, auth_bp, beans_bp, options_bp, recipes_bp,
               cart_bp, orders_bp, admin_bp, nl2sql_bp, addresses_bp):
        app.register_blueprint(bp, url_prefix="/api")
