import json
import time
import secrets
from functools import wraps
from flask import Flask, render_template, request, jsonify, make_response
from database import init_db, get_db, verify_password, hash_password
from goods_service import (
    save_goods_list, add_sync_log, get_goods_list,
    get_sync_logs, get_stats
)
from category_sync import (
    sync_all_jiadian_categories, get_category_sync_logs,
    get_categories_in_db, JIADIAN_CID1, sync_all_categories,
    get_category_list
)
from pid_service import (
    get_pid_list, add_pid, update_pid, delete_pid, get_pid_by_id,
    sync_commission_for_pid, sync_commission_all_pids,
    get_pid_commission_stats, get_commission_compare,
    get_commission_pivot, fix_missing_commissions, find_missing_commission_items,
    sync_commission_for_new_goods
)
from promotion_service import (
    parse_jd_short_url, get_goods_by_item_id, search_goods_for_promotion,
    get_promotion_posts, get_promotion_post, create_promotion_post,
    update_promotion_post, delete_promotion_post, get_posts_by_item_id,
    search_goods_by_short_code, get_post_goods
)
import config

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
SESSION_DAYS = 7

# 从config中获取配置常量
HUANJUANYUN_AUTH_ID = config.HUANJUANYUN_AUTH_ID

init_db()
config.init_clients()
jd_client = config.jd_client
hjy_client = config.hjy_client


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
            # 京东直连接口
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
            # 京东直连返回格式转换为统一格式
            resp = raw_result.get("jd_union_open_goods_query_response", {})
            # 京东直连用 result 字段，花卷云用 queryResult 字段，统一为 queryResult
            if "result" in resp and "queryResult" not in resp:
                resp["queryResult"] = resp["result"]
            # 统一为花卷云的字段名（拼写一致），方便前端统一处理
            result = {
                "code": 0 if resp else -1,
                "msg": "成功" if resp else "失败",
                "data": {
                    "jd_union_open_goods_query_responce": resp
                }
            }
        else:
            # 花卷云接口（默认）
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
    cid1_str = data.get("cid1", "")
    cid1 = int(cid1_str) if cid1_str and str(cid1_str).isdigit() else 0
    cid2_str = data.get("cid2", "")
    cid2 = int(cid2_str) if cid2_str and str(cid2_str).isdigit() else 0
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
        keyword=keyword, cid1=cid1, cid2=cid2, cid3=cid3,
        min_price=min_price, max_price=max_price,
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


def get_current_user():
    token = request.cookies.get('auth_token') or request.headers.get('Authorization', '').replace('Bearer ', '')
    if not token:
        return None
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT u.* FROM users u
        JOIN user_sessions s ON u.id = s.user_id
        WHERE s.token = ? AND s.expires_at > datetime('now')
    ''', (token,))
    user = cursor.fetchone()
    conn.close()
    return dict(user) if user else None


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"code": 401, "msg": "未登录", "data": None}), 401
        request.current_user = user
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """管理员权限装饰器：仅 role=admin 可访问"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"code": 401, "msg": "未登录", "data": None}), 401
        if user.get('role') != 'admin':
            return jsonify({"code": 403, "msg": "无权限，仅管理员可访问", "data": None}), 403
        request.current_user = user
        return f(*args, **kwargs)
    return decorated_function


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.json or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"code": -1, "msg": "用户名和密码不能为空", "data": None})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return jsonify({"code": -1, "msg": "用户名或密码错误", "data": None})

    if not verify_password(password, user['salt'], user['password_hash']):
        conn.close()
        return jsonify({"code": -1, "msg": "用户名或密码错误", "data": None})

    token = secrets.token_hex(32)
    expires_at = int(time.time()) + SESSION_DAYS * 86400
    cursor.execute('''
        INSERT INTO user_sessions (user_id, token, expires_at)
        VALUES (?, ?, datetime(?, 'unixepoch'))
    ''', (user['id'], token, expires_at))

    cursor.execute('''
        UPDATE users SET last_login = datetime('now') WHERE id = ?
    ''', (user['id'],))
    conn.commit()
    conn.close()

    resp = make_response(jsonify({
        "code": 0,
        "msg": "登录成功",
        "data": {
            "token": token,
            "user": {
                "id": user['id'],
                "username": user['username'],
                "role": user['role']
            }
        }
    }))
    resp.set_cookie('auth_token', token, max_age=SESSION_DAYS * 86400, httponly=True, samesite='Lax')
    return resp


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    token = request.cookies.get('auth_token') or request.headers.get('Authorization', '').replace('Bearer ', '')
    if token:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM user_sessions WHERE token = ?', (token,))
        conn.commit()
        conn.close()
    resp = make_response(jsonify({"code": 0, "msg": "退出成功", "data": None}))
    resp.delete_cookie('auth_token')
    return resp


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    user = get_current_user()
    if not user:
        return jsonify({"code": 401, "msg": "未登录", "data": None}), 401
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {
            "id": user['id'],
            "username": user['username'],
            "role": user['role']
        }
    })


@app.route("/api/auth/change-password", methods=["POST"])
@login_required
def auth_change_password():
    data = request.json or {}
    old_password = data.get("oldPassword", "")
    new_password = data.get("newPassword", "")

    if not old_password or not new_password:
        return jsonify({"code": -1, "msg": "原密码和新密码不能为空", "data": None})

    if len(new_password) < 6:
        return jsonify({"code": -1, "msg": "新密码长度不能少于6位", "data": None})

    user_id = request.current_user['id']
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()

    if not verify_password(old_password, user['salt'], user['password_hash']):
        conn.close()
        return jsonify({"code": -1, "msg": "原密码错误", "data": None})

    salt, pwd_hash = hash_password(new_password)
    cursor.execute('''
        UPDATE users SET password_hash = ?, salt = ? WHERE id = ?
    ''', (pwd_hash, salt, user_id))
    conn.commit()
    conn.close()

    return jsonify({"code": 0, "msg": "密码修改成功", "data": None})


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/api/category/sync-all", methods=["POST"])
@login_required
def category_sync_all():
    data = request.json or {}
    top_n = int(data.get("topN", 300))

    try:
        total, success, fail = sync_all_jiadian_categories(top_n_per_category=top_n)
        return jsonify({
            "code": 0,
            "msg": "同步完成",
            "data": {
                "total": total,
                "success": success,
                "fail": fail
            }
        })
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None}), 500


@app.route("/api/category/logs", methods=["GET"])
@login_required
def category_logs():
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))
    logs, total = get_category_sync_logs(page=page, page_size=page_size)
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {"list": logs, "total": total, "page": page, "pageSize": page_size}
    })


@app.route("/api/category/list", methods=["GET"])
@login_required
def category_list():
    cats = get_categories_in_db()
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": cats
    })


@app.route("/api/category/all", methods=["GET"])
@login_required
def category_all():
    """获取京东全类目（从本地categories表读取，支持按级别和父类目筛选）"""
    grade = request.args.get("grade")
    parent_id = request.args.get("parentId")
    grade_int = int(grade) if grade and grade.isdigit() else None
    parent_int = int(parent_id) if parent_id and parent_id.isdigit() else None
    cats = get_category_list(grade=grade_int, parent_id=parent_int)
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": cats
    })


@app.route("/api/category/sync", methods=["POST"])
@login_required
def category_sync():
    """同步京东所有三级类目到本地 categories 表"""
    import threading
    def _async_sync():
        try:
            c1, c2, c3 = sync_all_categories()
            print(f"[async] 类目同步完成: 一级{c1}, 二级{c2}, 三级{c3}")
        except Exception as e:
            print(f"[async] 类目同步失败: {e}")
    t = threading.Thread(target=_async_sync, daemon=True)
    t.start()
    return jsonify({
        "code": 0,
        "msg": "已开始同步京东类目，请稍后刷新查看",
        "data": {"async": True}
    })


@app.route("/pids")
@login_required
def pid_manage_page():
    return render_template("pids.html")


@app.route("/api/pids/list", methods=["GET"])
@login_required
def pids_list():
    keyword = request.args.get("keyword", "")
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))
    pids, total = get_pid_list(keyword=keyword, page=page, page_size=page_size)
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {"list": pids, "total": total, "page": page, "pageSize": page_size}
    })


@app.route("/api/pids/all", methods=["GET"])
@login_required
def pids_all():
    pids, _ = get_pid_list(page_size=1000)
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": pids
    })


@app.route("/api/pids/add", methods=["POST"])
@login_required
def pids_add():
    data = request.json or {}
    name = data.get("name", "").strip()
    pid = data.get("pid", "").strip()
    source = data.get("source", "huajuanyun")
    auth_id = data.get("authId", "")
    remark = data.get("remark", "")

    if not name or not pid:
        return jsonify({"code": -1, "msg": "名称和PID不能为空", "data": None})

    try:
        pid_id = add_pid(name, pid, source=source, auth_id=auth_id, remark=remark)
        return jsonify({"code": 0, "msg": "添加成功", "data": {"id": pid_id}})
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None})


@app.route("/api/pids/update", methods=["POST"])
@login_required
def pids_update():
    data = request.json or {}
    pid_id = data.get("id")
    if not pid_id:
        return jsonify({"code": -1, "msg": "ID不能为空", "data": None})

    try:
        update_pid(
            pid_id,
            name=data.get("name"),
            pid=data.get("pid"),
            status=data.get("status"),
            auth_id=data.get("authId"),
            remark=data.get("remark"),
        )
        return jsonify({"code": 0, "msg": "更新成功", "data": None})
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None})


@app.route("/api/pids/delete", methods=["POST"])
@login_required
def pids_delete():
    data = request.json or {}
    pid_id = data.get("id")
    if not pid_id:
        return jsonify({"code": -1, "msg": "ID不能为空", "data": None})
    delete_pid(pid_id)
    return jsonify({"code": 0, "msg": "删除成功", "data": None})


@app.route("/api/pids/sync-commission", methods=["POST"])
@login_required
def pids_sync_commission():
    data = request.json or {}
    pid_id = data.get("pidId")

    try:
        if pid_id:
            total, success, fail = sync_commission_for_pid(pid_id)
            return jsonify({
                "code": 0,
                "msg": "同步完成",
                "data": {"total": total, "success": success, "fail": fail}
            })
        else:
            results = sync_commission_all_pids()
            return jsonify({
                "code": 0,
                "msg": "全部同步完成",
                "data": results
            })
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None})


@app.route("/api/pids/fix-missing-commissions", methods=["POST"])
@login_required
def pids_fix_missing_commissions():
    try:
        import threading
        # 先快速查出缺失数量（仅查DB，不调外部API，速度快）
        missing_list = find_missing_commission_items()
        if not missing_list:
            return jsonify({
                "code": 0,
                "msg": "无缺失佣金数据，所有商品佣金均已同步",
                "data": {"total": 0, "fixed": 0, "fail": 0}
            })

        total = len(missing_list)
        # 异步执行补查，避免阻塞请求导致 gunicorn worker timeout
        _ids = list(missing_list)

        def _async_fix():
            try:
                result = sync_commission_for_new_goods(_ids)
                print(f"[async] 补查缺失佣金完成: {result}")
            except Exception as e:
                print(f"[async] 补查缺失佣金失败: {e}")

        t = threading.Thread(target=_async_fix, daemon=True)
        t.start()
        print(f"已启动后台补查线程，共{total}个商品待补查")

        return jsonify({
            "code": 0,
            "msg": f"已开始补查{total}个商品的佣金数据，请稍后刷新页面查看结果",
            "data": {"total": total, "fixed": 0, "fail": 0, "async": True}
        })
    except Exception as e:
        return jsonify({"code": -1, "msg": str(e), "data": None}), 500


@app.route("/api/pids/commission-list", methods=["GET"])
@login_required
def pids_commission_list():
    pid_id = request.args.get("pidId", "")
    keyword = request.args.get("keyword", "")
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))
    sort_by = request.args.get("sortBy", "commission_share")
    sort_order = request.args.get("sortOrder", "desc")
    min_share = float(request.args.get("minShare", 0) or 0)

    records, total = get_pid_commission_stats(
        pid_id=int(pid_id) if pid_id else None,
        page=page,
        page_size=page_size,
        keyword=keyword,
        min_commission_share=min_share,
        sort_by=sort_by,
        sort_order=sort_order
    )
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {"list": records, "total": total, "page": page, "pageSize": page_size}
    })


@app.route("/api/pids/commission-compare", methods=["GET"])
@login_required
def pids_commission_compare():
    item_id = request.args.get("itemId", "")
    if not item_id:
        return jsonify({"code": -1, "msg": "商品ID不能为空", "data": None})
    records = get_commission_compare(item_id)
    return jsonify({"code": 0, "msg": "成功", "data": records})


@app.route("/api/pids/commission-pivot", methods=["GET"])
@login_required
def pids_commission_pivot():
    keyword = request.args.get("keyword", "")
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))
    sort_by = request.args.get("sortBy", "max_share")
    sort_order = request.args.get("sortOrder", "desc")
    has_diff = request.args.get("hasDiff", "false") == "true"
    cid1_str = request.args.get("cid1", "")
    cid1 = int(cid1_str) if cid1_str and str(cid1_str).isdigit() else 0
    cid2_str = request.args.get("cid2", "")
    cid2 = int(cid2_str) if cid2_str and str(cid2_str).isdigit() else 0
    cid3_str = request.args.get("cid3", "")
    cid3 = int(cid3_str) if cid3_str and str(cid3_str).isdigit() else 0

    records, total, pid_list = get_commission_pivot(
        page=page,
        page_size=page_size,
        keyword=keyword,
        sort_by=sort_by,
        sort_order=sort_order,
        has_diff=has_diff,
        cid1=cid1,
        cid2=cid2,
        cid3=cid3
    )
    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {
            "list": records,
            "total": total,
            "page": page,
            "pageSize": page_size,
            "pidList": pid_list
        }
    })


# ==================== 子账号管理（仅管理员） ====================

@app.route("/users")
@admin_required
def user_manage_page():
    return render_template("users.html")


@app.route("/api/users/list", methods=["GET"])
@admin_required
def users_list():
    keyword = request.args.get("keyword", "")
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("pageSize", 20))

    conn = get_db()
    cursor = conn.cursor()
    where = "WHERE 1=1"
    params = []
    if keyword:
        where += " AND username LIKE ?"
        params.append(f"%{keyword}%")
    params.append((page - 1) * page_size)
    params.append(page_size)

    cursor.execute(f"SELECT id, username, role, created_at, last_login FROM users {where} ORDER BY id ASC LIMIT ?, ?", params)
    rows = [dict(r) for r in cursor.fetchall()]
    cursor.execute(f"SELECT COUNT(*) as cnt FROM users {where}", params[:-2])
    total = cursor.fetchone()['cnt']
    conn.close()

    return jsonify({
        "code": 0,
        "msg": "成功",
        "data": {"list": rows, "total": total, "page": page, "pageSize": page_size}
    })


@app.route("/api/users/add", methods=["POST"])
@admin_required
def users_add():
    from database import hash_password
    data = request.json or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    role = data.get("role", "user")

    if not username or not password:
        return jsonify({"code": -1, "msg": "用户名和密码不能为空", "data": None})
    if role not in ('admin', 'user'):
        role = 'user'
    if len(password) < 6:
        return jsonify({"code": -1, "msg": "密码长度不能少于6位", "data": None})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM users WHERE username = ?', (username,))
    if cursor.fetchone():
        conn.close()
        return jsonify({"code": -1, "msg": "用户名已存在", "data": None})

    salt, pwd_hash = hash_password(password)
    cursor.execute('''
        INSERT INTO users (username, password_hash, salt, role)
        VALUES (?, ?, ?, ?)
    ''', (username, pwd_hash, salt, role))
    conn.commit()
    conn.close()
    return jsonify({"code": 0, "msg": f"账号 {username} 创建成功", "data": None})


@app.route("/api/users/reset-password", methods=["POST"])
@admin_required
def users_reset_password():
    from database import hash_password
    data = request.json or {}
    user_id = int(data.get("id", 0))
    new_password = data.get("password", "")

    if not user_id or not new_password:
        return jsonify({"code": -1, "msg": "参数错误", "data": None})
    if len(new_password) < 6:
        return jsonify({"code": -1, "msg": "新密码长度不能少于6位", "data": None})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, username, role FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return jsonify({"code": -1, "msg": "用户不存在", "data": None})

    # 不允许管理员重置自己的密码（避免误操作，自己改密码走 change-password 接口）
    if user['id'] == request.current_user['id']:
        conn.close()
        return jsonify({"code": -1, "msg": "不能重置自己的密码，请使用修改密码功能", "data": None})

    salt, pwd_hash = hash_password(new_password)
    cursor.execute('UPDATE users SET password_hash = ?, salt = ? WHERE id = ?', (pwd_hash, salt, user_id))
    # 重置密码后清除该用户所有会话，强制重新登录
    cursor.execute('DELETE FROM user_sessions WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()
    return jsonify({"code": 0, "msg": f"账号 {user['username']} 密码已重置，需重新登录", "data": None})


@app.route("/api/users/delete", methods=["POST"])
@admin_required
def users_delete():
    data = request.json or {}
    user_id = int(data.get("id", 0))

    if not user_id:
        return jsonify({"code": -1, "msg": "参数错误", "data": None})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, username, role FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return jsonify({"code": -1, "msg": "用户不存在", "data": None})

    # 保护：不能删除自己，不能删除初始 admin 账号
    if user['id'] == request.current_user['id']:
        conn.close()
        return jsonify({"code": -1, "msg": "不能删除当前登录账号", "data": None})
    if user['username'] == 'admin':
        conn.close()
        return jsonify({"code": -1, "msg": "不能删除初始管理员账号", "data": None})

    cursor.execute('DELETE FROM user_sessions WHERE user_id = ?', (user_id,))
    cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    return jsonify({"code": 0, "msg": f"账号 {user['username']} 已删除", "data": None})


@app.route("/api/users/toggle-status", methods=["POST"])
@admin_required
def users_toggle_status():
    """启用/禁用账号（禁用通过删除会话实现强制下线）"""
    data = request.json or {}
    user_id = int(data.get("id", 0))
    if not user_id:
        return jsonify({"code": -1, "msg": "参数错误", "data": None})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, username, role FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return jsonify({"code": -1, "msg": "用户不存在", "data": None})
    if user['id'] == request.current_user['id']:
        conn.close()
        return jsonify({"code": -1, "msg": "不能禁用当前登录账号", "data": None})

    # 清除该用户所有会话，强制下线
    cursor.execute('DELETE FROM user_sessions WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()
    return jsonify({"code": 0, "msg": f"账号 {user['username']} 已强制下线", "data": None})


# ============= 线报商品模块 =============

@app.route("/promotion")
@login_required
def promotion_page():
    """线报商品管理页面"""
    return render_template("promotion.html")


@app.route("/api/promotion/parse-url", methods=["POST"])
@login_required
def api_parse_url():
    """解析京东短链并搜索商品"""
    data = request.get_json()
    short_url = data.get('url', '')

    # 使用新的搜索函数，通过京东联盟接口搜索商品
    result = search_goods_by_short_code(short_url)

    if result.get('success'):
        return jsonify({
            "code": 0,
            "msg": result.get('message'),
            "data": {
                "goods": result.get('goods', []),
                "new_count": result.get('new_count', 0),
                "existing_count": result.get('existing_count', 0),
                "short_url": result.get('short_url', '')
            }
        })
    else:
        return jsonify({"code": -1, "msg": result.get('message', '解析失败'), "data": None})


@app.route("/api/promotion/goods/search", methods=["GET"])
@login_required
def api_promotion_goods_search():
    """搜索商品用于线报选品"""
    keyword = request.args.get('keyword', '')
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    goods_list, total = search_goods_for_promotion(keyword, page, page_size)

    # 处理图片数据
    for g in goods_list:
        try:
            if g.get('image_list'):
                imgs = json.loads(g['image_list'])
                if imgs:
                    g['first_image'] = imgs[0].get('url') if isinstance(imgs[0], dict) else imgs[0]
        except:
            pass

    return jsonify({
        "code": 0,
        "msg": "success",
        "data": {
            "list": goods_list,
            "total": total,
            "page": page,
            "pageSize": page_size
        }
    })


@app.route("/api/promotion/posts", methods=["GET"])
@login_required
def api_promotion_posts():
    """获取线报文列表"""
    keyword = request.args.get('keyword', '')
    item_id = request.args.get('itemId', '')
    status = request.args.get('status', '')
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    posts, total = get_promotion_posts(page, page_size, keyword, item_id, status)

    return jsonify({
        "code": 0,
        "msg": "success",
        "data": {
            "list": posts,
            "total": total,
            "page": page,
            "pageSize": page_size
        }
    })


@app.route("/api/promotion/post/<int:post_id>", methods=["GET"])
@login_required
def api_promotion_post_get(post_id):
    """获取单个线报文案"""
    post = get_promotion_post(post_id)

    if post:
        # 获取关联的商品列表
        goods_list = get_post_goods(post_id)
        post['goods_list'] = goods_list
        # 获取该商品的历史线报
        history = get_posts_by_item_id(post['item_id'])
        post['history'] = history
        return jsonify({"code": 0, "msg": "success", "data": post})
    else:
        return jsonify({"code": -1, "msg": "文案不存在", "data": None})


@app.route("/api/promotion/post/create", methods=["POST"])
@login_required
def api_promotion_post_create():
    """创建线报文案"""
    data = request.get_json()

    post_id = create_promotion_post({
        'content': data.get('content'),
        'status': data.get('status', 'draft'),
        'creator_id': request.current_user['id']
    })

    return jsonify({"code": 0, "msg": "创建成功", "data": {"id": post_id}})


@app.route("/api/promotion/post/<int:post_id>", methods=["PUT"])
@login_required
def api_promotion_post_update(post_id):
    """更新线报文案"""
    data = request.get_json()

    success = update_promotion_post(post_id, {
        'content': data.get('content'),
        'status': data.get('status', 'draft')
    })

    if success:
        return jsonify({"code": 0, "msg": "更新成功", "data": None})
    else:
        return jsonify({"code": -1, "msg": "更新失败", "data": None})


@app.route("/api/promotion/post/<int:post_id>", methods=["DELETE"])
@login_required
def api_promotion_post_delete(post_id):
    """删除线报文案"""
    success = delete_promotion_post(post_id)

    if success:
        return jsonify({"code": 0, "msg": "删除成功", "data": None})
    else:
        return jsonify({"code": -1, "msg": "删除失败", "data": None})


@app.route("/api/promotion/posts/by-item/<item_id>", methods=["GET"])
@login_required
def api_promotion_posts_by_item(item_id):
    """获取某商品的所有线报文案"""
    posts = get_posts_by_item_id(item_id)
    return jsonify({"code": 0, "msg": "success", "data": posts})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
