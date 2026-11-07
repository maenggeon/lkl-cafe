import pytest
from flask import Flask

from app.routes.nl2sql import validate_sql
from app.validation import APIError, decimal, integer


@pytest.mark.parametrize('sql',[
    'SELECT password_hash FROM Member', 'SELECT * FROM public_beans; DROP TABLE Bean',
    'SELECT SLEEP(1) FROM public_beans','SELECT LOAD_FILE("/etc/passwd") FROM public_beans',
    'SELECT * FROM information_schema.tables','SELECT * FROM public_beans FOR UPDATE',
    'SELECT * FROM public_beans INTO OUTFILE "/tmp/a"','SELECT @@version FROM public_beans',
    'SELECT * FROM public_beans /*!50000 FOR UPDATE */','WITH RECURSIVE a AS (SELECT 1) SELECT * FROM a',
    'SELECT * FROM report_orders','SELECT * FROM mysql.public_beans','SELECT GET_LOCK("x",1) FROM public_beans',
    'DELETE FROM public_beans','SELECT * FROM public_beans UNION SELECT * FROM public_beans',
])
def test_reject_unsafe_sql(sql):
    with pytest.raises(APIError): validate_sql(sql)


def test_allow_scoped_sql():
    assert validate_sql('SELECT country, COUNT(*) AS n FROM public_beans GROUP BY country ORDER BY n DESC LIMIT 5')
    assert validate_sql("SELECT SUM(total_amount) FROM report_orders WHERE order_status='DELIVERED'",admin=True)


@pytest.mark.parametrize('value',[True,1.2,{},[],None,'1.2',0,-1])
def test_invalid_integer(value):
    with pytest.raises(APIError): integer(value,'quantity')


@pytest.mark.parametrize('value',['NaN','Infinity','-1','1.234',{},None])
def test_invalid_money(value):
    with pytest.raises(APIError): decimal(value,'price')
