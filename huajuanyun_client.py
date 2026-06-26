import time
import hashlib
import hmac
import json
import requests


class HuajuanYunClient:
    def __init__(self, app_key: int, app_secret: str, gateway: str = "https://gw-api.huajuanyun.com/"):
        self.app_key = app_key
        self.app_secret = app_secret
        self.gateway = gateway

    def _generate_sign(self, api_name: str, req_json: str, timestamp: int, sign_type: str = "hmac-sha256") -> str:
        sign_string = f"{self.app_key}{api_name}{req_json}{timestamp}{sign_type}{self.app_secret}"
        return hmac.new(
            self.app_secret.encode("utf-8"),
            sign_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

    def call_api(self, api_name: str, req_data: dict) -> dict:
        timestamp = int(time.time())
        req_json = json.dumps(req_data, ensure_ascii=False, separators=(",", ":"))
        sign_type = "hmac-sha256"
        sign = self._generate_sign(api_name, req_json, timestamp, sign_type)

        payload = {
            "app_key": self.app_key,
            "api_name": api_name,
            "req_json": req_json,
            "timestamp": timestamp,
            "sign_type": sign_type,
            "sign": sign,
        }

        headers = {"Content-Type": "application/json; charset=utf-8"}
        response = requests.post(self.gateway, data=json.dumps(payload), headers=headers)
        response.raise_for_status()
        return response.json()

    def jd_goods_query(self, keyword: str = "", page: int = 1, page_size: int = 10,
                       auth_id: str = "", pid: str = "", item_ids: list = None,
                       scene_id: int = 0, sku_ids: str = "",
                       sort_name: str = "", sort: str = "desc",
                       cid1: int = 0, cid2: int = 0, cid3: int = 0) -> dict:
        req_data = {
            "goodsReqDTO": {
                "keyword": keyword,
                "pageIndex": page,
                "pageSize": page_size,
            }
        }
        if auth_id:
            req_data["auth_id"] = auth_id
        if pid:
            req_data["goodsReqDTO"]["pid"] = pid
        if item_ids:
            req_data["goodsReqDTO"]["itemIds"] = item_ids
        if scene_id:
            req_data["goodsReqDTO"]["sceneId"] = scene_id
        if sku_ids:
            req_data["goodsReqDTO"]["skuIds"] = sku_ids
        if sort_name:
            req_data["goodsReqDTO"]["sortName"] = sort_name
        if sort:
            req_data["goodsReqDTO"]["sort"] = sort
        if cid1:
            req_data["goodsReqDTO"]["cid1"] = cid1
        if cid2:
            req_data["goodsReqDTO"]["cid2"] = cid2
        if cid3:
            req_data["goodsReqDTO"]["cid3"] = cid3
        return self.call_api("dhcc.jd.union.open.goods.query", req_data)


if __name__ == "__main__":
    APP_KEY = 78112401
    APP_SECRET = "83b5e4d5d4e75234772510a1f22b4a54"

    client = HuajuanYunClient(APP_KEY, APP_SECRET)

    print("=" * 60)
    print("测试：京东联盟关键词查询")
    print("=" * 60)

    keyword = "女装"
    result = client.jd_goods_query(keyword=keyword, page=1, page_size=5)

    print(f"\n请求关键词: {keyword}")
    print(f"响应状态码: {result.get('code')}")
    print(f"响应消息: {result.get('msg')}")

    data = result.get("data")
    if data:
        print(f"\n返回数据类型: {type(data).__name__}")
        if isinstance(data, str):
            try:
                parsed = json.loads(data)
                print(f"解析后数据: {json.dumps(parsed, ensure_ascii=False, indent=2)[:2000]}")
            except Exception:
                print(f"数据内容: {data[:2000]}")
        elif isinstance(data, dict):
            print(f"数据内容: {json.dumps(data, ensure_ascii=False, indent=2)[:2000]}")
        else:
            print(f"数据内容: {data}")
    else:
        print(f"\n完整响应: {json.dumps(result, ensure_ascii=False, indent=2)}")
