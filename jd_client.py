import time
import hashlib
import hmac
import json
import requests


class JDJuTuanClient:
    """京东联盟直连接口客户端"""

    def __init__(self, app_key: str, app_secret: str, gateway: str = "https://router.jd.com/api"):
        self.app_key = app_key
        self.app_secret = app_secret
        self.gateway = gateway

    def _generate_sign(self, params: dict) -> str:
        """
        生成京东API签名（MD5方式）
        签名规则：
        1. 将所有参数（除sign外）按key字母顺序排序
        2. 用 app_secret 开头和结尾，中间拼接所有参数
        3. 格式：app_secret + key1 + value1 + key2 + value2 + ... + app_secret
        4. 对整个字符串进行 MD5 签名，结果转为大写
        """
        sorted_keys = sorted(params.keys())
        sign_str = self.app_secret
        for key in sorted_keys:
            if key not in ('sign', 'logo'):
                value = params[key]
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False)
                sign_str += f"{key}{value}"
        sign_str += self.app_secret

        sign = hashlib.md5(sign_str.encode('utf-8')).hexdigest().upper()
        return sign

    def call_api(self, api_name: str, params: dict) -> dict:
        """调用京东API"""
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        request_params = {
            'app_key': self.app_key,
            'method': api_name,
            'timestamp': timestamp,
            'format': 'json',
            'v': '1.0',
            'sign_method': 'md5',
            'param_json': json.dumps(params, ensure_ascii=False),
        }

        sign = self._generate_sign(request_params)
        request_params['sign'] = sign

        print(f"\n[DEBUG] 签名字符串预览:")
        sorted_keys = sorted([k for k in request_params.keys() if k != 'sign'])
        sign_parts = []
        for k in sorted_keys:
            v = request_params[k]
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            sign_parts.append(f"{k}{v}")
        print(self.app_secret + ''.join(sign_parts) + self.app_secret)
        print(f"\n[DEBUG] 签名结果: {sign}")

        response = requests.post(
            self.gateway,
            data=request_params,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        response.raise_for_status()
        return response.json()

    def goods_query(self, keyword: str = '', page_index: int = 1, page_size: int = 20,
                    cid1: int = 0, cid2: int = 0, cid3: int = 0,
                    sort_name: str = '', sort: str = 'desc',
                    is_coupon: int = 0, pricelower: float = 0, priceupper: float = 0,
                    commission_share_start: float = 0, commission_share_end: float = 100,
                    owner: str = '', pid: str = '', sku_ids: str = '',
                    item_ids: list = None, scene_id: int = 0) -> dict:
        """
        京东联盟关键词商品查询
        方法名: jd.union.open.goods.query
        sceneId=1: 支持itemIds（联盟商品ID集合，最多20个）
        sceneId=2: 支持skuIds（SKU ID集合，最多20个，需申请权限）
        """
        params = {
            'goodsReqDTO': {
                'keyword': keyword,
                'pageIndex': page_index,
                'pageSize': page_size,
            }
        }

        goods_req = params['goodsReqDTO']

        if cid1:
            goods_req['cid1'] = cid1
        if cid2:
            goods_req['cid2'] = cid2
        if cid3:
            goods_req['cid3'] = cid3
        if sort_name:
            goods_req['sortName'] = sort_name
        if sort:
            goods_req['sort'] = sort
        if is_coupon:
            goods_req['isCoupon'] = is_coupon
        if pricelower:
            goods_req['pricelower'] = pricelower
        if priceupper:
            goods_req['priceupper'] = priceupper
        if commission_share_start:
            goods_req['commissionShareStart'] = commission_share_start
        if commission_share_end and commission_share_end != 100:
            goods_req['commissionShareEnd'] = commission_share_end
        if owner:
            goods_req['owner'] = owner
        if pid:
            goods_req['pid'] = pid
        if sku_ids:
            goods_req['skuIds'] = sku_ids
        if item_ids:
            goods_req['itemIds'] = item_ids
        if scene_id:
            goods_req['sceneId'] = scene_id

        return self.call_api('jd.union.open.goods.query', params)

    def category_goods_get(self, grade: int = 0, parent_id: int = 0) -> dict:
        """
        京东联盟商品类目查询
        方法名: jd.union.open.category.goods.get
        grade: 0=一级类目, 1=二级类目, 2=三级类目
        parentId: 父类目ID (一级主类目为0)
        """
        params = {
            'req': {
                'grade': grade,
                'parentId': parent_id,
            }
        }
        return self.call_api('jd.union.open.category.goods.get', params)


if __name__ == '__main__':
    APP_KEY = 'a7983258ccd8cab6a4c68b1986029c8a'
    APP_SECRET = 'a09a688744e541c0a30c6864dce0606a'

    client = JDJuTuanClient(APP_KEY, APP_SECRET)

    print("=" * 70)
    print("  京东联盟直连接口测试")
    print("=" * 70)

    result = client.goods_query(keyword='女装', page_index=1, page_size=3)

    print(f"\n响应状态码: {result.get('code')}")
    print(f"响应消息: {result.get('msg')}")

    if result.get('code') == 0:
        data = result.get('data', {})
        query_result = data.get('jd_union_open_goods_query_responce', {})
        qr = query_result.get('queryResult', '')
        if qr:
            parsed = json.loads(qr) if isinstance(qr, str) else qr
            print(f"\n✅ 接口调用成功！")
            print(f"   返回商品数量: {len(parsed.get('data', []))}")
            print(f"   总数: {parsed.get('totalCount', 0)}")
    else:
        print(f"\n完整响应: {json.dumps(result, ensure_ascii=False, indent=2)[:2000]}")
