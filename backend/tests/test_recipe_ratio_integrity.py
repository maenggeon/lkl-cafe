from decimal import Decimal

import pytest

from app import db
from conftest import member


def payload(title, first, second):
    return {
        'title': title,
        'beans': [
            {'bean_id': 1, 'ratio': first},
            {'bean_id': 2, 'ratio': second},
        ],
    }


def test_recipe_ratio_total_100_is_saved(app):
    client, member_id = member(app)
    response = client.post('/api/recipes', json=payload('정상 배합', 40, 60))
    assert response.status_code == 201, response.json

    with app.app_context():
        rows = db.query_all(
            '''SELECT rc.ratio FROM RecipeComposition rc
               JOIN Recipe r ON r.id = rc.recipe_id
               WHERE r.id = %s AND r.member_id = %s''',
            (response.json['id'], member_id),
        )
    assert len(rows) == 2
    assert sum((row['ratio'] for row in rows), Decimal('0')) == Decimal('100')


@pytest.mark.parametrize('total,second', [(90, 50), (110, 70)])
def test_recipe_ratio_invalid_total_creates_no_rows(app, total, second):
    client, member_id = member(app)
    title = f'잘못된 배합 {total}'
    response = client.post('/api/recipes', json=payload(title, 40, second))
    assert response.status_code == 400, response.json
    assert '비율 합계는 100%' in response.json['error']

    with app.app_context():
        recipes = db.query_all(
            'SELECT id FROM Recipe WHERE member_id = %s AND title = %s',
            (member_id, title),
        )
        compositions = db.query_all(
            '''SELECT rc.id FROM RecipeComposition rc
               JOIN Recipe r ON r.id = rc.recipe_id
               WHERE r.member_id = %s''',
            (member_id,),
        )
    assert not recipes
    assert not compositions


def test_recipe_ratio_invalid_update_preserves_previous_values(app):
    client, member_id = member(app)
    created = client.post('/api/recipes', json=payload('수정 전 배합', 40, 60))
    assert created.status_code == 201, created.json
    recipe_id = created.json['id']

    response = client.patch(
        f'/api/recipes/{recipe_id}', json=payload('수정 후 배합', 40, 50)
    )
    assert response.status_code == 400, response.json

    with app.app_context():
        recipe = db.query_one(
            'SELECT title FROM Recipe WHERE id = %s AND member_id = %s',
            (recipe_id, member_id),
        )
        rows = db.query_all(
            '''SELECT bean_id, ratio FROM RecipeComposition
               WHERE recipe_id = %s ORDER BY bean_id''',
            (recipe_id,),
        )
    assert recipe['title'] == '수정 전 배합'
    assert [(row['bean_id'], row['ratio']) for row in rows] == [
        (1, Decimal('40.00')),
        (2, Decimal('60.00')),
    ]
