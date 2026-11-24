"""NL2SQL 정확도 평가 실행기.

eval/questions.csv의 질문을 실행 중인 앱(POST /api/nl2sql)에 보내고, 생성된 SQL과 gold_sql을
읽기 전용 계정(nl2sql_ro)으로 실행해 결과를 비교한다.

    python eval/run_eval.py --name baseline            # 3회 반복(기본)
    python eval/run_eval.py --runs 1 --only Q01,Q24    # 일부 문항만
    python eval/run_eval.py --rescore eval/results/dev/v0_after_fix.csv   # 저장된 생성 SQL을 현재 gold로 재채점(같은 파일에 저장)
    python eval/run_eval.py --questions eval/questions_validation.csv --name v3_final   # 검증 세트(기본은 questions.csv)
    python eval/run_eval.py --merge 파일1.csv 파일2.csv --name v3_all   # 저장된 결과를 하나로 합침(LLM 호출 없음)

결과는 개발 세트면 eval/results/dev/<이름>.csv, 검증 세트면 eval/results/val/<이름>.csv에 저장한다.
같은 이름이 이미 있으면 덮어쓰지 않고 _2, _3을 붙인다.
note에 [개발 세트 유사: Qxx]가 붙은 문항이 있으면, 그 문항을 뺀 정확도도 함께 출력한다.

필요: 서비스 실행(.\\scripts\\start-local.ps1), 데모 데이터, pip install pymysql
DB 접속: localhost:DB_PORT(.env, 기본 3307)에 nl2sql_ro(.env의 NL2SQL_DB_PASSWORD, 기본 nl2sqlpw)로 접속한다.
  다른 MySQL/MariaDB가 같은 포트를 쓰고 있으면 backend 컨테이너를 거쳐 실행한다(--db auto, 기본).
관리자 계정: --admin-id/--admin-password 또는 환경 변수 EVAL_ADMIN_ID/EVAL_ADMIN_PASSWORD (기본 admin/admin1234!)
LLM API 키는 읽지도 출력하지도 않는다(LLM 호출은 백엔드가 한다). 비밀번호도 출력하지 않는다.
"""
import argparse
import base64
import csv
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

try:
    import pymysql
except ImportError:          # 없으면 backend 컨테이너를 통해서만 실행 가능(--db docker)
    pymysql = None

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / 'eval' / 'questions.csv'
VALIDATION = ROOT / 'eval' / 'questions_validation.csv'
RESULTS = ROOT / 'eval' / 'results'
ADMIN_DEFAULT = ('admin', 'admin1234!')   # 시드 관리자. --admin-id/--admin-password 또는 EVAL_ADMIN_ID/EVAL_ADMIN_PASSWORD로 변경
RETRY_STATUS = {429, 502, 503}
RETRY_WAITS = (10, 20, 40)          # 재시도 전 대기(초). 최대 4회 시도
REL_TOL, ABS_TOL = 1e-4, 0.01       # 숫자 비교 허용 오차
DEV_SIMILAR = '[개발 세트 유사'     # 검증 세트에서 개발 세트와 거의 같은 문항 표시
LLM_REFUSED = '제공된 조회 범위로 답할 수 없는 질문입니다.'
APP_EXEC_FAILED = '조회 실행에 실패했습니다'
FIELDS = ['run', 'id', 'category', 'is_admin', 'should_reject', 'correct', 'strict', 'status',
          'http_status', 'attempts', 'generated_sql', 'error', 'gold_rows', 'pred_rows', 'elapsed_s']

# ---------------------------------------------------------------- 설정

DEFAULTS = {'DB_PORT': '3307', 'MYSQL_DATABASE': 'roastery', 'NL2SQL_DB_USER': 'nl2sql_ro',
            'NL2SQL_DB_PASSWORD': 'nl2sqlpw', 'BACKEND_PORT': '5000', 'LLM_MODEL': 'gpt-4o-mini'}


def read_env():
    """.env에서 필요한 키만 읽는다. LLM_API_KEY 등 다른 값은 읽지 않는다."""
    values = dict(DEFAULTS)
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            key, sep, value = line.partition('=')
            key = key.strip()
            if sep and key in DEFAULTS and value.strip():
                values[key] = value.strip().strip('"').strip("'")
    return values


def git_info():
    def run(*args):
        try:
            return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True,
                                  encoding='utf-8', timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ''
    commit = run('rev-parse', '--short', 'HEAD') or '?'
    dirty = bool(run('status', '--porcelain', '--', 'backend/app/routes/nl2sql.py'))
    return commit, dirty

# ---------------------------------------------------------------- API


class Api:
    def __init__(self, base_url):
        self.base = base_url.rstrip('/')
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def call(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + path, data=data, method=method,
                      headers={'Content-Type': 'application/json', 'User-Agent': 'lkl-cafe-eval/1.0'})
        try:
            with self.opener.open(req, timeout=60) as res:
                return res.status, json.loads(res.read() or b'{}')
        except HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b'{}')
            except ValueError:
                return e.code, {}


def ask(api, question):
    """질문을 보내고 (status, body, 시도 횟수)를 돌려준다. 429/502/503은 기다렸다 재시도한다."""
    for attempt in range(1, len(RETRY_WAITS) + 2):
        try:
            status, data = api.call('POST', '/api/nl2sql', {'question': question})
        except (URLError, TimeoutError, OSError) as e:
            status, data = 0, {'error': f'요청 실패: {type(e).__name__}'}
        if status not in RETRY_STATUS and status != 0:
            return status, data, attempt
        if attempt <= len(RETRY_WAITS):
            wait = RETRY_WAITS[attempt - 1]
            print(f'    {status or "연결 오류"} 응답, {wait}초 후 재시도 ({attempt}/{len(RETRY_WAITS)})', flush=True)
            time.sleep(wait)
    return status, data, attempt

# ---------------------------------------------------------------- DB


class DBError(Exception):
    pass


def run_readonly(conn, sql):
    """앱의 nl2sql()과 같은 방식으로 실행한다. (columns, rows)"""
    try:
        with conn.cursor() as cur:
            cur.execute('SET SESSION MAX_EXECUTION_TIME=2000')
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('SELECT * FROM (' + sql + ') AS answer LIMIT 201')
            rows = cur.fetchmany(201)
            return [d[0] for d in cur.description], [list(r) for r in rows]
    finally:
        conn.rollback()
        conn.close()


class DirectDB:
    """호스트에서 pymysql로 localhost:DB_PORT에 접속한다."""
    label = 'direct'

    def __init__(self, env):
        if pymysql is None:
            raise DBError('pymysql이 설치되어 있지 않음')
        self.params = dict(host='127.0.0.1', port=int(env['DB_PORT']), user=env['NL2SQL_DB_USER'],
                           password=env['NL2SQL_DB_PASSWORD'], database=env['MYSQL_DATABASE'],
                           charset='utf8mb4', autocommit=False, connect_timeout=5, read_timeout=10,
                           init_command="SET time_zone = '+09:00'")

    def run(self, sql):
        try:
            return run_readonly(pymysql.connect(**self.params), sql)
        except pymysql.MySQLError as e:
            raise DBError(str(e.args[-1] if e.args else e)) from None

    def close(self):
        pass


# backend 컨테이너 안에서 실행되는 도우미. 컨테이너 환경 변수(DB_HOST, NL2SQL_DB_*)로 접속하므로
# 호스트에서는 DB 비밀번호를 다루지 않는다. 한 줄에 SQL 하나(JSON)를 받고 결과를 JSON 한 줄로 돌려준다.
DOCKER_HELPER = r'''
import datetime, decimal, json, os, sys
import pymysql
def conv(v):
    if isinstance(v, (decimal.Decimal, float)): return float(v)
    if isinstance(v, datetime.datetime): return v.isoformat(sep=' ')
    if isinstance(v, datetime.date): return v.isoformat()
    if isinstance(v, bytes): return v.decode('utf-8', 'replace')
    return v
for line in sys.stdin:
    sql = json.loads(line)
    try:
        conn = pymysql.connect(host=os.environ['DB_HOST'], port=int(os.environ.get('DB_PORT', 3306)),
            user=os.environ['NL2SQL_DB_USER'], password=os.environ['NL2SQL_DB_PASSWORD'],
            database=os.environ['DB_NAME'], charset='utf8mb4', autocommit=False, connect_timeout=5,
            read_timeout=10, init_command="SET time_zone = '+09:00'")
        try:
            with conn.cursor() as cur:
                cur.execute('SET SESSION MAX_EXECUTION_TIME=2000')
                cur.execute('SET TRANSACTION READ ONLY')
                cur.execute('SELECT * FROM (' + sql + ') AS answer LIMIT 201')
                rows = cur.fetchmany(201)
                out = {'columns': [d[0] for d in cur.description], 'rows': [[conv(v) for v in r] for r in rows]}
        finally:
            conn.rollback(); conn.close()
    except pymysql.MySQLError as e:
        out = {'error': str(e.args[-1] if e.args else e)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + '\n'); sys.stdout.flush()
'''


class DockerDB:
    """backend 컨테이너 안에서 실행한다. 호스트 포트가 다른 MySQL과 겹칠 때 사용."""
    label = 'docker(backend 컨테이너)'

    def __init__(self, env):
        code = base64.b64encode(DOCKER_HELPER.encode()).decode()
        try:
            self.proc = subprocess.Popen(
                ['docker', 'compose', 'exec', '-T', 'backend', 'python', '-u', '-c',
                 f'import base64;exec(base64.b64decode("{code}"))'],
                cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding='utf-8')
        except OSError as e:
            raise DBError(f'docker 실행 실패: {e}') from None

    def run(self, sql):
        try:
            self.proc.stdin.write(json.dumps(sql, ensure_ascii=False) + '\n')
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
        except OSError:
            line = ''
        if not line:
            err = self.proc.stderr.read()[-300:] if self.proc.poll() is not None else ''
            raise DBError(f'backend 컨테이너 도우미가 응답하지 않음 {err}'.strip())
        out = json.loads(line)
        if 'error' in out:
            raise DBError(out['error'])
        return out['columns'], out['rows']

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.SubprocessError):
            self.proc.kill()


def open_db(env, mode):
    """mode: auto(직접 접속을 먼저 시도하고 실패하면 docker), direct, docker"""
    errors = []
    for kind in (['direct', 'docker'] if mode == 'auto' else [mode]):
        db = None
        try:
            db = DirectDB(env) if kind == 'direct' else DockerDB(env)
            db.run('SELECT 1 FROM public_beans')
            return db
        except DBError as e:
            errors.append(f'{kind}: {e}')
            if db:
                db.close()
    sys.exit('읽기 전용 계정으로 DB에 접속하지 못했습니다.\n  ' + '\n  '.join(errors))

# ---------------------------------------------------------------- 결과 비교


def norm(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat(sep=' ')
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bytes):
        v = v.decode('utf-8', 'replace')
    return str(v).strip()


def same(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    return a == b


def sort_key(v):
    if v is None:
        return (0, 0)
    if isinstance(v, float):
        return (1, v)
    return (2, v)


def same_list(a, b):
    return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))


def results_match(gold_rows, pred_rows, ordered, max_tries=2000):
    """gold의 모든 컬럼이 생성 결과의 서로 다른 컬럼과 대응되면 True. 컬럼 이름·순서는 무시.

    ordered=True면 행 순서까지 비교, 아니면 행 멀티셋으로 비교한다.
    """
    if len(gold_rows) != len(pred_rows):
        return False
    gold = [[norm(v) for v in r] for r in gold_rows]
    pred = [[norm(v) for v in r] for r in pred_rows]
    n_gold = len(gold[0]) if gold else 0
    n_pred = len(pred[0]) if pred else 0
    if not gold:                                  # 둘 다 빈 결과
        return True
    if n_pred < n_gold:
        return False
    gcols = [[r[i] for r in gold] for i in range(n_gold)]
    pcols = [[r[j] for r in pred] for j in range(n_pred)]
    if ordered:
        cand = [[j for j in range(n_pred) if same_list(g, pcols[j])] for g in gcols]
    else:
        sp = [sorted(c, key=sort_key) for c in pcols]
        cand = [[j for j in range(n_pred) if same_list(sorted(g, key=sort_key), sp[j])] for g in gcols]
    if any(not c for c in cand):
        return False

    gold_sorted = sorted(gold, key=lambda r: [sort_key(v) for v in r])
    tries = 0

    def check(mapping):
        projected = [[r[j] for j in mapping] for r in pred]
        if ordered:
            return all(same_list(g, p) for g, p in zip(gold, projected))
        projected.sort(key=lambda r: [sort_key(v) for v in r])
        return all(same_list(g, p) for g, p in zip(gold_sorted, projected))

    def search(i, used, mapping):
        nonlocal tries
        if i == n_gold:
            tries += 1
            return check(mapping)
        for j in cand[i]:
            if j not in used and tries < max_tries:
                if search(i + 1, used | {j}, mapping + [j]):
                    return True
        return False

    return search(0, frozenset(), [])


def order_matters(row):
    return bool(re.search(r'\bORDER\s+BY\b', row['gold_sql'], re.I)) and '[순서 무관]' not in row['note']


def reject_reason(error):
    if not error:
        return ''
    if error.startswith(LLM_REFUSED):
        return 'LLM 거절'
    if error.startswith(APP_EXEC_FAILED):
        return '앱 실행 실패'
    return '검사기 거절'

# ---------------------------------------------------------------- 평가


def new_result(row):
    return {'id': row['id'], 'category': row['category'], 'is_admin': row['is_admin'],
            'should_reject': row['should_reject'], 'correct': 0, 'strict': 0, 'status': '',
            'generated_sql': '', 'error': '', 'gold_rows': '', 'pred_rows': ''}


def compare_gold(row, pred, db):
    """생성 결과를 gold_sql, 없으면 gold_sql_alt와 비교한다. (ok, strict, gold 행 수)"""
    ordered = order_matters(row)
    gold_sqls = [row['gold_sql']] + ([row['gold_sql_alt']] if row.get('gold_sql_alt') else [])
    gold_rows = None
    for sql in gold_sqls:
        gcols, gold = db.run(sql)          # DBError는 호출한 쪽에서 처리
        if gold_rows is None:
            gold_rows = len(gold)
        if results_match(gold, pred, ordered):
            n_pred = len(pred[0]) if pred else len(gcols)
            return True, n_pred == len(gcols), gold_rows
    return False, False, gold_rows


def evaluate(row, api, db):
    """한 문항을 평가해 결과 dict를 돌려준다."""
    out = new_result(row)
    start = time.monotonic()
    status, data, attempts = ask(api, row['question'])
    out.update(http_status=status, attempts=attempts)
    # 422(검사기 거절·실행 실패) 응답에도 생성 SQL이 담겨 오므로 함께 저장한다
    out['generated_sql'] = str(data.get('sql') or '')
    if status != 200:
        out['error'] = str(data.get('error', ''))
    score(row, out, db)
    out['elapsed_s'] = round(time.monotonic() - start, 1)
    return out


def score(row, out, db):
    """out의 http_status, generated_sql, error(API 오류)로 판정해 out을 채운다."""
    status = out['http_status']
    reject = row['should_reject'] == '1'
    if reject:
        if status == 422:
            out.update(status='rejected_ok', correct=1, strict=1)
        elif status == 200:
            out['status'] = 'answered_should_reject'
        else:
            out['status'] = 'llm_error'
    elif status == 422:
        out['status'] = 'rejected'
    elif status != 200:
        out['status'] = 'llm_error'
    else:
        try:
            _, pred = db.run(out['generated_sql'])
            out['pred_rows'] = len(pred)
        except DBError as e:
            out.update(status='exec_error', error=f'생성 SQL 실행 오류: {e}')
            pred = None
        if pred is not None:
            try:
                ok, strict, out['gold_rows'] = compare_gold(row, pred, db)
                out.update(status='match' if ok else 'mismatch', correct=int(ok), strict=int(ok and strict))
            except DBError as e:
                out.update(status='gold_error', error=f'gold_sql 실행 오류: {e}')


def rescore(files, questions, db):
    """저장된 결과 CSV의 생성 SQL을 현재 질문 파일의 gold로 다시 채점해 같은 파일에 저장한다(LLM 호출 없음)."""
    qmap = {q['id']: q for q in questions}
    for src in files:
        src = Path(src)
        with src.open(encoding='utf-8-sig', newline='') as f:
            old_rows = list(csv.DictReader(f))
        results, changed = [], []
        for old in old_rows:
            row = qmap.get(old['id'])
            if row is None:
                sys.exit(f'{src.name}: 질문 파일에 없는 문항 {old["id"]}')
            out = new_result(row)
            http_status = int(old['http_status'] or 0)
            out.update(run=int(old['run']), http_status=http_status, attempts=old['attempts'],
                       elapsed_s=old['elapsed_s'], generated_sql=old['generated_sql'],
                       # 200 응답은 API 오류가 없었으므로, 이전 채점에서 붙은 실행 오류 메시지는 지운다
                       error='' if http_status == 200 else old['error'])
            score(row, out, db)
            results.append(out)
            if str(out['correct']) != old['correct']:
                changed.append(f'run{out["run"]} {out["id"]} {old["status"]}→{out["status"]}')
        bad = [f'run{r["run"]} {r["id"]}' for r in results if r['status'] == 'gold_error']
        if bad:   # gold를 실행하지 못했으면 기존 판정을 덮어쓰지 않는다
            sys.exit(f'{src.name}: gold_sql 실행 오류로 저장하지 않았습니다. ({", ".join(bad)})')
        tmp = src.with_suffix('.tmp')
        with tmp.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(results)
        os.replace(tmp, src)
        path = src.resolve()
        runs = max(r['run'] for r in results)
        old_acc = sum(int(r['correct']) for r in old_rows) / len(old_rows)
        summarize(results, runs, [f'재채점: {src.name} → 현재 gold (이전 정확도 {old_acc:.1%})'], path,
                  dev_similar_ids(questions))
        print(f'\n판정이 바뀐 행 {len(changed)}개:')
        for line in changed:
            print('  ' + line)


def merge(files, name, questions, qpath):
    """저장된 결과 CSV를 하나로 합친다(LLM·DB 호출 없음). 판정은 그대로 두고 run 번호만 파일 순서대로 다시 매긴다."""
    qname = Path(qpath).name
    known = {q['id'] for q in questions}
    results, notes, runs = [], [], 0
    for src in map(Path, files):
        with src.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        if reader.fieldnames != FIELDS:
            sys.exit(f'{src.name}: 결과 파일 형식이 아닙니다.')
        if not rows:
            sys.exit(f'{src.name}: 행이 없습니다.')
        renumber, seen = {}, set()
        for row in rows:
            if row['id'] not in known:
                sys.exit(f'{src.name}: {qname}에 없는 문항 {row["id"]}')
            if (row['run'], row['id']) in seen:
                sys.exit(f'{src.name}: run{row["run"]} {row["id"]} 행이 중복됩니다.')
            seen.add((row['run'], row['id']))
            renumber.setdefault(row['run'], runs + len(renumber) + 1)
            row.update(run=renumber[row['run']], correct=int(row['correct']), strict=int(row['strict']))
            results.append(row)
        for old, new in renumber.items():
            count = sum(r['run'] == new for r in results)
            notes.append(f'run{new} ← {src.name} run{old} ({count}문항)'
                         + ('  주의: 일부 문항만 있음' if count < len(known) else ''))
        runs += len(renumber)
    path = result_path(name, qpath)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(results)
    summarize(results, runs, [f'합치기: 파일 {len(files)}개, 질문 파일 {qname}', *notes], path,
              dev_similar_ids(questions))


def result_path(name, qpath):
    folder = RESULTS / ('val' if Path(qpath).resolve() == VALIDATION.resolve() else 'dev')
    folder.mkdir(parents=True, exist_ok=True)
    path, n = folder / f'{name}.csv', 2
    while path.exists():
        path, n = folder / f'{name}_{n}.csv', n + 1
    return path


def load_questions(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def dev_similar_ids(questions):
    return {q['id'] for q in questions if DEV_SIMILAR in q.get('note', '')}


def summarize(results, runs, header, path, exclude=frozenset()):
    print('\n' + '=' * 60)
    for line in header:
        print(line)
    print(f'결과 파일: {path.relative_to(ROOT)}')

    by_run_cat = defaultdict(lambda: [0, 0])
    for r in results:
        cell = by_run_cat[(r['run'], r['category'])]
        cell[0] += r['correct']
        cell[1] += 1
    cats = list(dict.fromkeys(r['category'] for r in results))

    def acc(rows):
        return sum(r['correct'] for r in rows) / len(rows) if rows else 0.0

    print(f'\n{"유형":<12}' + ''.join(f'{"run" + str(i):>8}' for i in range(1, runs + 1)) + f'{"평균":>8}')
    for cat in cats:
        cells = [by_run_cat[(i, cat)] for i in range(1, runs + 1)]
        line = ''.join(f'{c[0]:>4}/{c[1]:<3}' for c in cells)
        print(f'{cat:<12}{line}{acc([r for r in results if r["category"] == cat]):>8.1%}')
    answerable = [r for r in results if r['should_reject'] == '0']
    per_run = [acc([r for r in results if r['run'] == i]) for i in range(1, runs + 1)]
    print(f'\n전체 정확도: 평균 {acc(results):.1%}  (run별 {", ".join(f"{a:.1%}" for a in per_run)})')
    print(f'답할 수 있는 문항만: {acc(answerable):.1%}   strict(컬럼 수까지 일치): '
          f'{sum(r["strict"] for r in answerable) / len(answerable) if answerable else 0:.1%}')
    rest = [r for r in results if r['id'] not in exclude]
    if exclude and len(rest) < len(results):
        n_ex = len({r['id'] for r in results}) - len({r['id'] for r in rest})
        per_run_rest = [acc([r for r in rest if r['run'] == i]) for i in range(1, runs + 1)]
        print(f'[개발 세트 유사] {n_ex}문항 제외: 평균 {acc(rest):.1%}  '
              f'(run별 {", ".join(f"{a:.1%}" for a in per_run_rest)})')

    status = Counter(r['status'] for r in results)
    reasons = Counter(reject_reason(r['error']) for r in results if r['status'] == 'rejected')
    print('\n상태 분포: ' + ', '.join(f'{k} {v}' for k, v in status.most_common()))
    if reasons:
        print('거절 원인(답할 수 있는 문항): ' + ', '.join(f'{k} {v}' for k, v in reasons.most_common()))
    if status.get('gold_error'):
        print('경고: gold_sql 실행 오류가 있습니다. 정확도와 별개로 gold를 확인하세요.')

    per_q = defaultdict(int)
    for r in results:
        per_q[r['id']] += r['correct']
    asked = Counter(r['id'] for r in results)   # 일부 문항만 있는 run을 합치면 문항마다 측정 횟수가 다를 수 있다
    print('\n문항별 정답 횟수:')
    ids = list(dict.fromkeys(r['id'] for r in results))
    for i in range(0, len(ids), 6):
        print('  ' + '  '.join(f'{q} {per_q[q]}/{asked[q]}' for q in ids[i:i + 6]))


def main():
    for stream in (sys.stdout, sys.stderr):       # Windows 콘솔에서 한글 출력(sys.exit 메시지는 stderr)
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='NL2SQL 정확도 평가')
    ap.add_argument('--runs', type=int, default=3, help='반복 횟수 (기본 3)')
    ap.add_argument('--name', default='run', help='결과 파일 이름 (예: baseline → eval/results/dev/baseline.csv)')
    ap.add_argument('--delay', type=float, default=3.0, help='요청 사이 대기 초 (기본 3)')
    ap.add_argument('--only', default='', help='일부 문항만, 예: Q01,Q24')
    ap.add_argument('--base-url', default='', help='기본 http://localhost:BACKEND_PORT')
    ap.add_argument('--admin-id', default='', help='관리자 아이디 (기본 EVAL_ADMIN_ID 또는 admin)')
    ap.add_argument('--admin-password', default='',
                    help='관리자 비밀번호 (기본 EVAL_ADMIN_PASSWORD 또는 시드 값 admin1234!)')
    ap.add_argument('--db', choices=('auto', 'direct', 'docker'), default='auto',
                    help='DB 접속: direct=호스트 pymysql(localhost:DB_PORT), docker=backend 컨테이너 경유, '
                         'auto=direct 실패 시 docker (기본)')
    ap.add_argument('--rescore', nargs='+', metavar='CSV',
                    help='저장된 결과 CSV를 현재 gold로 다시 채점(LLM 호출 없음). 결과는 같은 파일에 저장')
    ap.add_argument('--merge', nargs='+', metavar='CSV',
                    help='저장된 결과 CSV 여러 개를 하나로 합침(LLM 호출 없음). run 번호는 다시 매기고 --name으로 저장')
    ap.add_argument('--questions', default=str(QUESTIONS), metavar='CSV',
                    help='질문 파일 (기본 eval/questions.csv, 예: eval/questions_validation.csv)')
    args = ap.parse_args()
    if not Path(args.questions).is_file():
        ap.error(f'질문 파일이 없습니다: {args.questions}')
    questions = load_questions(args.questions)
    qname = Path(args.questions).name
    if args.rescore and args.merge:
        ap.error('--rescore와 --merge는 함께 쓸 수 없습니다.')
    if args.rescore:
        missing = [p for p in args.rescore if not Path(p).is_file()]
        if missing:
            ap.error('파일이 없습니다: ' + ', '.join(missing))
        print(f'질문 파일: {qname}')
        db = open_db(read_env(), args.db)
        try:
            rescore(args.rescore, questions, db)
        finally:
            db.close()
        return
    if args.runs < 1:
        ap.error('--runs는 1 이상이어야 합니다.')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.name):
        ap.error('--name은 영문, 숫자, _, -만 사용할 수 있습니다.')
    if args.merge:
        missing = [p for p in args.merge if not Path(p).is_file()]
        if missing:
            ap.error('파일이 없습니다: ' + ', '.join(missing))
        if len({Path(p).resolve() for p in args.merge}) < len(args.merge):
            ap.error('--merge에 같은 파일이 두 번 있습니다.')
        merge(args.merge, args.name, questions, args.questions)
        return

    env = read_env()
    base_url = args.base_url or f'http://localhost:{env["BACKEND_PORT"]}'
    exclude = dev_similar_ids(questions)
    if args.only:
        wanted = {q.strip().upper() for q in args.only.split(',') if q.strip()}
        questions = [q for q in questions if q['id'].upper() in wanted]
        if not questions:
            sys.exit('--only에 해당하는 문항이 없습니다.')

    # 사전 점검
    guest, admin = Api(base_url), Api(base_url)
    try:
        status, health = guest.call('GET', '/api/health')
    except (URLError, OSError):
        sys.exit(f'백엔드({base_url})에 연결할 수 없습니다. .\\scripts\\start-local.ps1 을 먼저 실행하세요.')
    if status != 200 or not health.get('features', {}).get('nl2sql'):
        sys.exit('백엔드에 LLM_API_KEY가 설정되지 않았습니다(.env 확인 후 서비스 재시작).')
    if any(q['is_admin'] == '1' for q in questions):
        admin_id = args.admin_id or os.environ.get('EVAL_ADMIN_ID') or ADMIN_DEFAULT[0]
        admin_pw = args.admin_password or os.environ.get('EVAL_ADMIN_PASSWORD') or ADMIN_DEFAULT[1]
        status, _ = admin.call('POST', '/api/auth/login', {'login_id': admin_id, 'password': admin_pw})
        if status != 200:   # 비밀번호는 출력하지 않는다
            sys.exit(f'관리자({admin_id}) 로그인 실패(HTTP {status}). --admin-password 또는 EVAL_ADMIN_PASSWORD를 확인하세요.')
    db = open_db(env, args.db)

    commit, dirty = git_info()
    path = result_path(args.name, args.questions)
    total = args.runs * len(questions)
    print(f'{qname} {len(questions)}문항 × {args.runs}회 = {total}회 요청, 간격 {args.delay:g}초. '
          f'모델 {env["LLM_MODEL"]}, DB 접속 {db.label}')
    if dirty:
        print('참고: backend/app/routes/nl2sql.py에 커밋되지 않은 수정이 있습니다. 현재 작업 트리 기준으로 측정합니다.')

    results, done = [], 0
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for run in range(1, args.runs + 1):
            for row in questions:
                if done:
                    time.sleep(args.delay)
                api = admin if row['is_admin'] == '1' else guest
                res = evaluate(row, api, db)
                res['run'] = run
                results.append(res)
                writer.writerow(res)
                f.flush()
                done += 1
                mark = 'O' if res['correct'] else 'X'
                extra = f' - {res["error"][:60]}' if res['error'] else ''
                print(f'[{done}/{total}] run{run} {row["id"]} {mark} {res["status"]}{extra}', flush=True)

    db.close()
    header = [f'날짜 {datetime.now():%Y-%m-%d %H:%M}  모델 {env["LLM_MODEL"]}  커밋 {commit}'
              f'{"  (nl2sql.py 커밋 안 된 수정 있음)" if dirty else ""}  질문 파일 {qname}']
    summarize(results, args.runs, header, path, exclude)


if __name__ == '__main__':
    main()
