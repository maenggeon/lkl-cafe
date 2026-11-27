from decimal import Decimal

from flask import Blueprint, jsonify, request, session

from ..auth_utils import current_member, login_required
from ..db import execute, get_db, query_all, query_one, transaction
from ..validation import APIError, body, choice, decimal, integer, paginated, pagination, text

bp = Blueprint('recipes', __name__)
SORTS = {'popular':'popularity_score DESC,r.id DESC', 'likes':'like_count DESC,r.id DESC',
         'latest':'r.created_at DESC,r.id DESC', 'views':'r.view_count DESC,r.id DESC'}
SELECT = """SELECT r.*,m.name AS author,
            (SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id) AS like_count,
            (10*(SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id)+r.view_count) AS popularity_score
            FROM Recipe r JOIN Member m ON m.id=r.member_id"""


def mark_liked(rows):
    member = current_member()
    liked = set()
    if member and rows:
        ids = [row['id'] for row in rows]
        marks = ','.join(['%s'] * len(ids))
        liked = {row['recipe_id'] for row in query_all(
            f'SELECT recipe_id FROM RecipeLike WHERE member_id=%s AND recipe_id IN ({marks})',
            (member['id'], *ids))}
    for row in rows:
        row['liked_by_me'] = row['id'] in liked
    return rows


def accessible(recipe_id, lock=False):
    r = query_one('SELECT * FROM Recipe WHERE id=%s'+(' FOR UPDATE' if lock else ''), (recipe_id,))
    m = current_member()
    privileged = m and (m['id'] == (r or {}).get('member_id') or m['member_type'] == 'ADMIN')
    if not r or (r['visibility'] != 'PUBLIC' and not privileged):
        raise APIError('레시피를 찾을 수 없습니다.',404)
    return r


@bp.get('/recipes')
def list_recipes():
    sort = choice(request.args.get('sort','popular'),'sort',SORTS)
    limit, offset = pagination()
    where, args = ["r.visibility='PUBLIC'"], []
    if request.args.get('mine') == 'true':
        m = current_member()
        if not m: raise APIError('로그인이 필요합니다.',401)
        where, args = ['r.member_id=%s'], [m['id']]
    if request.args.get('q'):
        where.append('(r.title LIKE %s OR r.description LIKE %s)')
        args.extend(['%'+request.args['q']+'%']*2)
    condition = ' WHERE '+' AND '.join(where)
    rows = mark_liked(query_all(SELECT+condition+f' ORDER BY {SORTS[sort]} LIMIT %s OFFSET %s',
                                (*args,limit,offset)))
    total = query_one('SELECT COUNT(*) AS total FROM Recipe r'+condition,args)['total']
    return paginated(rows,total)


@bp.get('/recipes/<int:recipe_id>')
@transaction
def get_recipe(recipe_id):
    r = accessible(recipe_id,True)
    if r['visibility'] == 'PUBLIC':
        execute('UPDATE Recipe SET view_count=view_count+1 WHERE id=%s', (recipe_id,),commit=False)
    r = query_one(SELECT+' WHERE r.id=%s', (recipe_id,))
    r['beans'] = query_all('''SELECT b.id AS bean_id,b.name,b.country,b.price_per_g,rc.ratio
                             FROM RecipeComposition rc JOIN Bean b ON b.id=rc.bean_id
                             WHERE rc.recipe_id=%s ORDER BY b.id''', (recipe_id,))
    return jsonify(mark_liked([r])[0])


def validate_recipe(d, existing=None):
    row = dict(existing or {})
    for key, size in [('title',100),('description',16000),('brew_method',50)]:
        if not existing or key in d:
            row[key] = text(d,key,size,key=='title')
    row['visibility'] = choice(d.get('visibility',row.get('visibility','PUBLIC')), 'visibility', ('PUBLIC','PRIVATE'))
    composition = None
    if not existing or 'beans' in d:
        items = d.get('beans')
        if not isinstance(items,list) or not 2 <= len(items) <= 100:
            raise APIError('레시피는 2~100개 원두로 구성해야 합니다.')
        composition = []
        for item in items:
            if not isinstance(item,dict): raise APIError('beans 항목은 객체여야 합니다.')
            bid = integer(item.get('bean_id'),'bean_id')
            ratio = decimal(item.get('ratio'),'ratio',Decimal('100'))
            if ratio <= 0: raise APIError('비율은 0 초과여야 합니다.')
            composition.append((bid,ratio))
        if len({bid for bid,_ in composition}) != len(composition) or sum(r for _,r in composition) != Decimal('100'):
            raise APIError('원두는 중복될 수 없으며 비율 합계는 100%여야 합니다.')
        composition.sort()
        placeholders = ','.join(['%s']*len(composition))
        beans = query_all(f'SELECT id FROM Bean WHERE id IN ({placeholders}) ORDER BY id FOR SHARE',
                          tuple(b for b,_ in composition))
        if len(beans) != len(composition): raise APIError('등록된 원두만 사용할 수 있습니다.')
    return row,composition


def save_composition(rid, composition):
    if composition is not None:
        execute('DELETE FROM RecipeComposition WHERE recipe_id=%s',(rid,),commit=False)
        with get_db().cursor() as cur:
            cur.executemany('INSERT INTO RecipeComposition (recipe_id,bean_id,ratio) VALUES (%s,%s,%s)',
                            [(rid,b,r) for b,r in composition])


@bp.post('/recipes')
@login_required
@transaction
def create_recipe():
    r,composition = validate_recipe(body())
    rid = execute('INSERT INTO Recipe (member_id,title,description,brew_method,visibility) VALUES (%s,%s,%s,%s,%s)',
                  (session['member_id'],r['title'],r['description'],r['brew_method'],r['visibility']),commit=False)
    save_composition(rid,composition)
    return jsonify(id=rid),201


@bp.patch('/recipes/<int:recipe_id>')
@login_required
@transaction
def update_recipe(recipe_id):
    r = accessible(recipe_id,True)
    if r['member_id'] != session['member_id']: raise APIError('작성자만 수정할 수 있습니다.',403)
    if r['visibility'] == 'BLOCKED': raise APIError('차단된 레시피는 수정할 수 없습니다.',403)
    r,composition = validate_recipe(body(),r)
    execute('UPDATE Recipe SET title=%s,description=%s,brew_method=%s,visibility=%s WHERE id=%s',
            (r['title'],r['description'],r['brew_method'],r['visibility'],recipe_id),commit=False)
    save_composition(recipe_id,composition)
    return jsonify(ok=True)


@bp.delete('/recipes/<int:recipe_id>')
@login_required
@transaction
def delete_recipe(recipe_id):
    r = accessible(recipe_id,True)
    if r['member_id'] != session['member_id'] and current_member()['member_type'] != 'ADMIN':
        raise APIError('삭제 권한이 없습니다.',403)
    execute('DELETE FROM Recipe WHERE id=%s',(recipe_id,),commit=False)
    return jsonify(ok=True)


@bp.post('/recipes/<int:recipe_id>/like')
@login_required
@transaction
def like(recipe_id):
    r = accessible(recipe_id,True)
    if r['visibility'] != 'PUBLIC': raise APIError('공개 레시피에만 좋아요를 할 수 있습니다.',403)
    if query_one('SELECT member_id FROM RecipeLike WHERE member_id=%s AND recipe_id=%s',(session['member_id'],recipe_id)):
        raise APIError('이미 좋아요한 레시피입니다.',409)
    execute('INSERT INTO RecipeLike (member_id,recipe_id) VALUES (%s,%s)',(session['member_id'],recipe_id),commit=False)
    return jsonify(ok=True),201


@bp.delete('/recipes/<int:recipe_id>/like')
@login_required
@transaction
def unlike(recipe_id):
    execute('DELETE FROM RecipeLike WHERE member_id=%s AND recipe_id=%s',(session['member_id'],recipe_id),commit=False)
    return jsonify(ok=True)


@bp.get('/stats/recipe-beans')
def recipe_beans():
    limit,_ = pagination()
    return jsonify(query_all('''SELECT b.id,b.name,COUNT(*) AS recipe_count FROM RecipeComposition rc
                               JOIN Recipe r ON r.id=rc.recipe_id JOIN Bean b ON b.id=rc.bean_id
                               WHERE r.visibility='PUBLIC' GROUP BY b.id,b.name
                               ORDER BY recipe_count DESC,b.id LIMIT %s''',(limit,)))
