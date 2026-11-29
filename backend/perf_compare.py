"""Isolated lkl-perf DB fixture and SQL round-trip benchmark.

Run only against the separate lkl-perf Docker Compose project.
"""
import argparse
import json
import os
import statistics
import time
from datetime import date, timedelta

import pymysql


def connect():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "db"),
        user=os.environ.get("DB_USER", "roastery"),
        password=os.environ.get("DB_PASSWORD", "roasterypw"),
        database=os.environ.get("DB_NAME", "roastery"),
        charset="utf8mb4", autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
    )


def setup(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM Recipe WHERE title LIKE 'PERF-%'")
        if cur.fetchone()["n"]:
            raise RuntimeError("Performance fixture already exists; refusing to add duplicates")
        cur.execute("CREATE TEMPORARY TABLE perf_1000 (n INT PRIMARY KEY)")
        cur.executemany("INSERT INTO perf_1000 (n) VALUES (%s)", [(i,) for i in range(1000)])
        cur.execute("CREATE TEMPORARY TABLE perf_200 (n INT PRIMARY KEY)")
        cur.executemany("INSERT INTO perf_200 (n) VALUES (%s)", [(i,) for i in range(200)])
        started = time.perf_counter()
        cur.execute("""INSERT INTO Recipe
            (member_id,title,description,brew_method,visibility,view_count,created_at)
            SELECT 1,CONCAT('PERF-',LPAD(a.n*1000+b.n,6,'0')),
                   '성능 테스트용 블렌드','핸드드립','PUBLIC',MOD(a.n*1000+b.n,2000),
                   CURRENT_DATE() - INTERVAL MOD(a.n*1000+b.n,365) DAY
            FROM perf_200 a JOIN perf_1000 b WHERE a.n < 50""")
        print("recipes_inserted", cur.rowcount, "seconds", round(time.perf_counter()-started,2), flush=True)
        started = time.perf_counter()
        for bean_id, ratio in [(1, 50), (2, 50)]:
            cur.execute("""INSERT INTO RecipeComposition (recipe_id,bean_id,ratio)
                SELECT id,%s,%s FROM Recipe WHERE title LIKE 'PERF-%%'""", (bean_id,ratio))
        print("compositions_inserted", 100000, "seconds", round(time.perf_counter()-started,2), flush=True)
        started = time.perf_counter()
        cur.execute("""INSERT INTO Orders
            (member_id,order_no,receiver,receiver_phone,postcode,ship_addr,
             pay_method,order_status,total_amount,ordered_at)
            SELECT 1+MOD(a.n*1000+b.n,20),
                   CONCAT('PERF-',LPAD(a.n*1000+b.n,10,'0')),
                   '성능검증','010-0000-0000','00000','테스트 주소',
                   'CARD',IF(MOD(a.n*1000+b.n,2)=0,'DELIVERED','CANCELED'),
                   15000.00,
                   CURRENT_DATE() - INTERVAL MOD(a.n*1000+b.n,365) DAY
            FROM perf_200 a JOIN perf_1000 b""")
        print("orders_inserted",cur.rowcount,"seconds",round(time.perf_counter()-started,2),flush=True)
        started = time.perf_counter()
        cur.execute("""INSERT INTO OrderDetail
            (order_id,recipe_id,recipe_title,weight_g,grind_name,quantity,
             recipe_composition,unit_price)
            SELECT id,NULL,'성능 테스트용 블렌드',200,'홀빈',1,
                   JSON_ARRAY(JSON_OBJECT('bean_id',1,'name','원두 1','ratio',100)),
                   15000.00
            FROM Orders WHERE order_no LIKE 'PERF-%%'""")
        print("details_inserted",cur.rowcount,"seconds",round(time.perf_counter()-started,2),flush=True)
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("ANALYZE TABLE Recipe, Orders")
    print("fixture_ready", flush=True)


def toggle(conn, mode):
    visibility = "VISIBLE" if mode == "on" else "INVISIBLE"
    with conn.cursor() as cur:
        cur.execute(f"ALTER TABLE Recipe ALTER INDEX idx_recipe_latest {visibility}")
        cur.execute(f"ALTER TABLE Orders ALTER INDEX idx_orders_sales {visibility}")
        cur.execute("SELECT TABLE_NAME,INDEX_NAME,IS_VISIBLE FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND INDEX_NAME IN ('idx_recipe_latest','idx_orders_sales') GROUP BY TABLE_NAME,INDEX_NAME,IS_VISIBLE")
        print(json.dumps(cur.fetchall(),ensure_ascii=False,default=str),flush=True)
    conn.commit()


def queries():
    lo=date.today()-timedelta(days=29)
    hi=date.today()+timedelta(days=1)
    recipe_list="""SELECT r.*,m.name AS author,
        (SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id) AS like_count,
        (10*(SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id)+r.view_count) AS popularity_score
        FROM Recipe r JOIN Member m ON m.id=r.member_id
        WHERE r.visibility='PUBLIC' ORDER BY r.created_at DESC,r.id DESC LIMIT %s OFFSET %s"""
    return {
        "recipe_list":(recipe_list,(12,0)),
        "recipe_count":("SELECT COUNT(*) AS total FROM Recipe r WHERE r.visibility='PUBLIC'",()),
        "sales_total":("SELECT COUNT(*) AS order_count,COALESCE(SUM(total_amount),0) AS total_amount FROM Orders WHERE order_status='DELIVERED' AND ordered_at >= %s AND ordered_at < %s",(lo,hi)),
        "sales_daily":("SELECT DATE(ordered_at) AS date,COUNT(*) AS order_count,SUM(total_amount) AS total_amount FROM Orders WHERE order_status='DELIVERED' AND ordered_at >= %s AND ordered_at < %s GROUP BY DATE(ordered_at) ORDER BY date",(lo,hi)),
        "sales_popular":("""SELECT jt.bean_id,jt.name,
            SUM(od.weight_g*od.quantity*jt.ratio/100) AS sold_weight_g
            FROM Orders o JOIN OrderDetail od ON od.order_id=o.id
            JOIN JSON_TABLE(od.recipe_composition,'$[*]' COLUMNS (
              bean_id INT PATH '$.bean_id',name VARCHAR(50) PATH '$.name',ratio DECIMAL(5,2) PATH '$.ratio'
            )) AS jt ON TRUE
            WHERE o.order_status='DELIVERED' AND o.ordered_at >= %s AND o.ordered_at < %s
            GROUP BY jt.bean_id,jt.name ORDER BY sold_weight_g DESC,jt.bean_id LIMIT %s""",(lo,hi,20)),
    }


def sample(conn, repetitions=30, only=None):
    q=queries()
    if only:
        q={only:q[only]}
    result={name:[] for name in q}
    with conn.cursor() as cur:
        for _ in range(5):
            for sql,args in q.values():
                cur.execute(sql,args);cur.fetchall()
        for _ in range(repetitions):
            for name,(sql,args) in q.items():
                start=time.perf_counter_ns()
                cur.execute(sql,args)
                rows=cur.fetchall()
                elapsed=(time.perf_counter_ns()-start)/1e6
                result[name].append(elapsed)
    payload={"samples_ms":result,"repetitions":repetitions}
    output=os.environ.get("PERF_OUTPUT")
    if output:
        with open(output,"w",encoding="utf-8") as file:
            json.dump(payload,file,ensure_ascii=False,indent=2)
    print(json.dumps({name:{"median_ms":round(statistics.median(v),3),"min_ms":round(min(v),3),"max_ms":round(max(v),3)} for name,v in result.items()},ensure_ascii=False),flush=True)


def explain(conn):
    q=queries()
    with conn.cursor() as cur:
        for name in ["recipe_list","sales_total","sales_daily","sales_popular"]:
            sql,args=q[name]
            cur.execute("EXPLAIN ANALYZE "+sql,args)
            print("EXPLAIN",name,cur.fetchone(),flush=True)


def verify(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION() AS mysql_version")
        version=cur.fetchone()["mysql_version"]
        counts={}
        for table,condition in [
            ("Recipe","1=1"),("Recipe","visibility='PUBLIC'"),
            ("Recipe","title LIKE 'PERF-%'"),
            ("RecipeComposition","1=1"),
            ("Orders","1=1"),("Orders","order_no LIKE 'PERF-%'"),
            ("OrderDetail","1=1"),
        ]:
            cur.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {condition}")
            counts[f"{table}:{condition}"]=cur.fetchone()["n"]
        for name,(sql,args) in queries().items():
            cur.execute(sql,args)
            rows=cur.fetchall()
            counts[name+":rows"]=len(rows)
            if name in ("recipe_count","sales_total"):
                counts[name+":value"]=rows[0]
        cur.execute("SELECT TABLE_NAME,INDEX_NAME,IS_VISIBLE FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND INDEX_NAME IN ('idx_recipe_latest','idx_orders_sales') GROUP BY TABLE_NAME,INDEX_NAME,IS_VISIBLE")
        print(json.dumps({"mysql_version":version,"counts":counts,"indexes":cur.fetchall()},ensure_ascii=False,default=str,indent=2),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["setup","on","off","sample","explain","verify"])
    parser.add_argument("--repetitions",type=int,default=30)
    parser.add_argument("--only",choices=list(queries()))
    args=parser.parse_args()
    if args.action in ("setup","on","off") and os.environ.get("PERF_ALLOW_MUTATION") != "isolated-lkl-perf":
        parser.error("setup/index changes require PERF_ALLOW_MUTATION=isolated-lkl-perf")
    conn=connect()
    try:
        if args.action=="setup": setup(conn)
        elif args.action in ("on","off"): toggle(conn,args.action)
        elif args.action=="sample": sample(conn,args.repetitions,args.only)
        elif args.action=="explain": explain(conn)
        else: verify(conn)
    finally:
        conn.close()
