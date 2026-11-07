import pymysql
import pytest

from app import db


def test_fresh_schema_and_seed(app):
    with app.app_context():
        tables=db.query_all("SELECT TABLE_NAME FROM information_schema.tables WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'")
        views=db.query_all("SELECT TABLE_NAME FROM information_schema.tables WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='VIEW'")
        assert len(tables)==12
        assert len(views)==5
        assert db.query_one('SELECT id FROM WeightOption WHERE weight_g=100')
        columns={row['COLUMN_NAME'] for row in db.query_all("SELECT COLUMN_NAME FROM information_schema.columns WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='Orders'")}
        assert {'idempotency_key','request_hash'} <= columns
        assert 'image_url' in db.query_one('SELECT * FROM Bean LIMIT 1')
        indexes={row['INDEX_NAME'] for row in db.query_all('SELECT INDEX_NAME FROM information_schema.statistics WHERE TABLE_SCHEMA=DATABASE()')}
        assert {'idx_bean_filters','idx_recipe_latest','idx_orders_sales','uq_address_default','uq_orders_idempotency'} <= indexes


def test_default_address_uniqueness_in_database(app):
    with app.app_context():
        sql='''INSERT INTO Address (member_id,name,receiver,phone,postcode,road_address,addr,is_default)
               VALUES (1,%s,'테스트','010','12345','테스트 주소','테스트 주소',TRUE)'''
        try:
            db.execute(sql,('기본 배송지',),commit=False)
            with pytest.raises(pymysql.IntegrityError) as error:
                db.execute(sql,('중복 기본 배송지',),commit=False)
            assert error.value.args[0]==1062
        finally:
            db.get_db().rollback()
