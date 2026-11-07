"""공통 가격 산정. 주문에서는 관련 행을 잠가 일관된 스냅샷을 만든다."""
from decimal import Decimal, ROUND_HALF_UP

from ..auth_utils import wholesale_allowed
from ..db import query_all, query_one
from ..validation import APIError


def quote(member_id, recipe_id, weight_id, grind_id, wholesale=None, lock=False):
    suffix = ' FOR SHARE' if lock else ''
    recipe = query_one('SELECT * FROM Recipe WHERE id=%s'+suffix,(recipe_id,))
    if not recipe or recipe['visibility'] == 'BLOCKED' or (recipe['visibility'] == 'PRIVATE' and recipe['member_id'] != member_id):
        raise APIError('구매할 수 없는 레시피입니다.',409)
    weight = query_one('SELECT * FROM WeightOption WHERE id=%s'+suffix,(weight_id,))
    grind = query_one('SELECT * FROM GrindOption WHERE id=%s'+suffix,(grind_id,))
    if not weight or not grind or not weight['is_active'] or not grind['is_active']:
        raise APIError('사용할 수 없는 무게/분쇄도 옵션입니다.',409)
    beans = query_all('''SELECT b.id AS bean_id,b.name,b.price_per_g,b.biz_price_per_g,b.status,b.is_soldout,rc.ratio
                         FROM RecipeComposition rc JOIN Bean b ON b.id=rc.bean_id
                         WHERE rc.recipe_id=%s ORDER BY b.id'''+suffix,(recipe_id,))
    if len(beans) < 2 or sum(b['ratio'] for b in beans) != Decimal('100'):
        raise APIError('레시피 배합 정보가 유효하지 않습니다.',409)
    if any(b['status'] != 'SELLING' or b['is_soldout'] for b in beans):
        raise APIError('판매 중지 또는 품절된 원두가 포함되어 있습니다.',409)
    if wholesale is None:
        wholesale = wholesale_allowed(lock)
    composition = []
    per_g = Decimal('0')
    for b in beans:
        price = b['biz_price_per_g'] if wholesale else b['price_per_g']
        per_g += b['ratio']/100*price
        composition.append({'bean_id':b['bean_id'],'name':b['name'],'ratio':str(b['ratio']), 'price_per_g':str(price)})
    unit = (Decimal(weight['weight_g'])*per_g*(1-weight['discount_rate']/100)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    if unit > Decimal('99999999.99'):
        raise APIError('주문 가능한 금액을 초과했습니다.',409)
    return {'recipe_id':recipe_id,'recipe_title':recipe['title'],'weight_g':weight['weight_g'],
            'grind_name':grind['name'],'discount_rate':weight['discount_rate'],
            'unit_price':unit,'price_type':'BUSINESS' if wholesale else 'GENERAL','recipe_composition':composition}
