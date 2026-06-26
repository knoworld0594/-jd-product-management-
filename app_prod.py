import json
import os
from flask import Flask, render_template, request, jsonify
from huajuanyun_client import HuajuanYunClient
from jd_client import JDJuTuanClient
from database import init_db
from goods_service import (
    save_goods_list, add_sync_log, get_goods_list,
    get_sync_logs, get_stats
)

app = Flask(__name__)

init_db()

HUANJUANYUN_APP_KEY = int(os.environ.get('HJY_APP_KEY', 78112401))
HUANJUANYUN_APP_SECRET = os.environ.get('HJY_APP_SECRET', '83b5e4d5d4e75234772510a1f22b4a54')
HUANJUANYUN_AUTH_ID = os.environ.get('HJY_AUTH_ID', '2033957566')

JD_APP_KEY = os.environ.get('JD_APP_KEY', 'a7983258ccd8cab6a4c68b1986029c8a')
JD_APP_SECRET = os.environ.get('JD_APP_SECRET', 'a09a688744e541c0a30c6864dce0606a')

hjy_client = HuajuanYunClient(HUANJUANYUN_APP_KEY, HUANJUANYUN_APP_SECRET)
jd_client = JDJuTuanClient(JD_APP_KEY, JD_APP_SECRET)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/library")
def library():
    return render_template("library.html")


@app.route("/api/goods/query", methods=["POST"])
def goods_query():
    data = request.json or {}

    source = data.get("source", "huajuanyun")

    keyword = data.get("keyword", "")
    page_index = int(data.get("pageIndex", 1))
    page_size = int(data.get("pageSize", 20))
    sort_name = data.get("sortName", "")
    sort = data.get("sort", "desc")
    is_coupon = data.get("isCoupon", 0)
    pricelower = data.get("pricelower", "")
    priceupper = data.get("priceupper", "")
    commission_share_start = data.get("commissionShareStart", "")
    commission_share_end = data.get("commissionShareEnd", "")
    owner = data.get("owner", "")
    cid1 = data.get("cid1", "")
    cid2 = data.get("cid2", "")
    cid3 = data.get("cid3", "")
    union_id = data.get("unionId", "")

    try:
        if source == "jd":
            raw_result = jd_client.goods_query(
                keyword=keyword,
                page_index=page_index,
                page_size=page_size,
                cid1=int(cid1) if cid1 else 0,
                cid2=int(cid2) if cid2 else 0,
                cid3=int(cid3) if cid3 else 0,
                sort_name=sort_name,
                sort=sort,
                is_coupon=is_coupon,
                pricelower=float(pricelower) if pricelower else 0,
                priceupper=float(priceupper) if priceupper else 0,
                commission_share_start=float(commission_share_start) if commission_share_start else 0,
                commission_share_end=float(commission_share_end) if commission_share_end else 100,
                owner=owner,
                pid=union_id,
            )
            resp = raw_result.get("jd_union_open_goods_query_response", {})
            if "result" in resp and "queryResult" not in resp:
                resp["queryResult"] = resp["result"]
            result = {
                "code": 0 if resp else -1,
                "msg": "成功" if resp else "失败",
                "data": {
                    "jd_union_open_goods_query_responce": resp
                }
            }
        else:
            goods_req = {
                "keyword": keyword,
                "pageIndex": page_index,
                "pageSize": page_size,
            }

            if sort_name:
                goods_req["sortName"] = sort_name
            if sort:
                goods_req["sort"] = sort
            if is_coupon:
                goods_req["isCoupon"] = is_coupon
            if pricelower:
                goods_req["pricelower"] = float(pricelower)
            if priceupper:
                goods_req["priceupper"] = float(priceupper)
            if commission_share_start:
                goods_req["commissionShareStart"] = float(commission_share_start)
            if commission_share_end:
                goods_req["commissionShareEnd"] = float(commission_share_end)
            if owner:
                goods_req["owner"] = owner
            if cid1:
                goods_req["cid1"] = int(cid1)
            if cid2:
                goods_req["cid2"] = int(cid2)
            if cid3:
                goods_req["cid3"] = int(cid3)
            if union_id:
                goods_req["unionId"] = union_id

            req_data = {
                "goodsReqDTO": goods_req,
                "auth_id": HUANJUANYUN_AUTH_ID,
            }

            result = hjy_client.call_api("dhcc.jd.union.open.goods.query", req_data)

        return jsonify(result)
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None}), 500


@app.route("/api/goods/sync", methods=["POST"])
def goods_sync():
    data = request.json or {}
    source = data.get("source", "huajuanyun")
    keyword = data.get("keyword", "")
    page_index = int(data.get("pageIndex", 1))
    page_size = int(data.get("pageSize", 30))
    max_pages = int(data.get("maxPages", 10))
    pid = data.get("pid", "")

    total_count = 0
    success_count = 0
    fail_count = 0
    error_msg = ""

    try:
        for page in range(page_index, page_index + max_pages):
            if source == "jd":
                raw_result = jd_client.goods_query(
                    keyword=keyword,
                    page_index=page,
                    page_size=page_size,
                    pid=pid,
                )
                resp = raw_result.get("jd_union_open_goods_query_response", {})
                result_str = resp.get("result", "")
            else:
                goods_req = {"keyword": keyword, "pageIndex": page, "pageSize": page_size}
                if pid:
                    goods_req["unionId"] = pid
                req_data = {"goodsReqDTO": goods_req, "auth_id": HUANJUANYUN_AUTH_ID}
                result = hjy_client.call_api("dhcc.jd.union.open.goods.query", req_data)
                resp = result.get("data", {}).get("jd_union_open_goods_query_responce", {})
                result_str = resp.get("queryResult", "")

            if not result_str:
                break

            parsed = json.loads(result_str) if isinstance(result_str, str) else result_str
            goods_list = parsed.get("data", [])

            if not goods_list:
                break

            total_count += len(goods_list)
            s, f = save_goods_list(goods_list, source=source)
            success_count += s
            fail_count += f

            if len(goods_list) < page_size:
                break

        add_sync_log(source, keyword, total_count, success_count, fail_count, "success")
        return jsonify({
            "code": 0,
            "msg": "同步成功",
            "data": {
                "total": total_count,
                "success": success_count,
                "fail": fail_count
            }
        })
    except Exception as e:
        error_msg = str(e)
        add_sync_log(source, keyword, total_count, success_count, fail_count, "failed", error_msg)
        return jsonify({"code": -1, "msg": error_msg, "data": None}), 500


@app.route("/api/library/list", methods=["POST"])
def library_list():
    data = request.json or {}
    keyword = data.get("keyword", "")
    cid3_str = data.get("cid3", "")
    cid3 = int(cid3_str) if cid3_str and str(cid3_str).isdigit() else 0
    min_price_str = data.get("minPrice", "")
    min_price = float(min_price_str) if min_price_str else 0
    max_price_str = data.get("maxPrice", "")
    max_price = float(max_price_str) if max_price_str else 0
    min_commission_share_str = data.get("minCommissionShare", "")
    min_commission_share = float(min_commission_share_str) if min_commission_share_str else 0
    sort_by = data.get("sortBy", "updated_at")
    sort_order = data.get("sortOrder", "desc")
    page = int(data.get("page", 1) or 1)
    page_size = int(data.get("pageSize", 20) or 20)

    goods, total = get_goods_list(
        keyword=keyword, cid3=cid3, min_price=min_price, max_price=max_price,
        min_commission_share=min_commission_share, sort_by=sort_by,
        sort_order=sort_order, page=page, page_size=page_size
    )

    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {
            "list": goods,
            "total": total,
            "page": page,
            "pageSize": page_size
        }
    })


@app.route("/api/library/stats", methods=["GET"])
def library_stats():
    stats = get_stats()
    return jsonify({"code": 0, "msg": "成功", "data": stats})


@app.route("/api/library/sync-logs", methods=["GET"])
def library_sync_logs():
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))
    logs, total = get_sync_logs(page=page, page_size=page_size)
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {"list": logs, "total": total, "page": page, "pageSize": page_size}
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
