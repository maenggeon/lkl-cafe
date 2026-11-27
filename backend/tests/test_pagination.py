from app import create_app
from app.routes import beans, recipes


def test_bean_filters_use_available_values(monkeypatch):
    queries = []
    def fake_query(sql):
        queries.append(sql)
        return [
            {'roast_level': '라이트', 'process': '워시드'},
            {'roast_level': '라이트', 'process': '내추럴'},
            {'roast_level': None, 'process': None},
        ]
    monkeypatch.setattr(beans, 'query_all', fake_query)

    response = create_app({'TESTING': True}).test_client().get('/api/beans/filters')

    assert response.json == {'roast_levels': ['라이트'], 'processes': ['내추럴', '워시드']}
    assert "status <> 'ENDED'" in queries[0]


def test_bean_page_total_uses_same_filters(monkeypatch):
    seen = []
    monkeypatch.setattr(beans, 'query_all', lambda sql, args: seen.append(('page', sql, args)) or [{'id': 1}])
    monkeypatch.setattr(beans, 'query_one', lambda sql, args: seen.append(('count', sql, args)) or {'total': 25})

    client = create_app({'TESTING': True}).test_client()
    response = client.get('/api/beans?q=에티오피아&limit=12&offset=12')

    assert response.json == [{'id': 1}]
    assert response.headers['X-Total-Count'] == '25'
    assert seen[0][2] == ('%에티오피아%', '%에티오피아%', 12, 12)
    assert seen[1][2] == ['%에티오피아%', '%에티오피아%']
    assert "status <> 'ENDED'" in seen[1][1] and 'name LIKE %s OR flavor_note LIKE %s' in seen[1][1]


def test_recipe_page_total_uses_same_filters(monkeypatch):
    seen = []
    monkeypatch.setattr(recipes, 'query_all', lambda sql, args: seen.append(('page', sql, args)) or [])
    monkeypatch.setattr(recipes, 'query_one', lambda sql, args: seen.append(('count', sql, args)) or {'total': 3})

    client = create_app({'TESTING': True}).test_client()
    response = client.get('/api/recipes?q=블렌드&limit=12&offset=0')

    assert response.json == []
    assert response.headers['X-Total-Count'] == '3'
    assert seen[0][2] == ('%블렌드%', '%블렌드%', 12, 0)
    assert seen[1][2] == ['%블렌드%', '%블렌드%']
    assert "r.visibility='PUBLIC'" in seen[1][1] and 'r.title LIKE %s OR r.description LIKE %s' in seen[1][1]
