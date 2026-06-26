import json
import re
import time
import datetime
from database import get_db
from huajuanyun_client import HuajuanYunClient
from jd_client import JDJuTuanClient

HUANJUANYUN_APP_KEY = 78112401
HUANJUANYUN_APP_SECRET = "83b5e4d5d4e75234772510a1f22b4a54"
DEFAULT_AUTH_ID = "2033957566"

JD_APP_KEY = "a7983258ccd8cab6a4c68b1986029c8a"
JD_APP_SECRET = "a09a688744e541c0a30c6864dce0606a"

hjy_client = HuajuanYunClient(HUANJUANYUN_APP_KEY, HUANJUANYUN_APP_SECRET)
jd_client = JDJuTuanClient(JD_APP_KEY, JD_APP_SECRET)


def get_pid_list(keyword='', page=1, page_size=20):
    conn = get_db()
    cursor = conn.cursor()
    where = []
    params = []
    if keyword:
        where.append('(name LIKE ? OR pid LIKE ?)')
        params.extend([f'%{keyword}%', f'%{keyword}%'])
    where_sql = ' AND '.join(where) if where else '1=1'
    offset = (page - 1) * page_size
    cursor.execute(f'''
        SELECT * FROM pids WHERE {where_sql}
        ORDER BY id DESC LIMIT ? OFFSET ?
    ''', params + [page_size, offset])
    pids = [dict(row) for row in cursor.fetchall()]
    cursor.execute(f'SELECT COUNT(*) as total FROM pids WHERE {where_sql}', params)
    total = cursor.fetchone()['total']
    conn.close()
    return pids, total


def add_pid(name, pid, source='huajuanyun', auth_id=None, remark=''):
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO pids (name, pid, source, auth_id, remark)
            VALUES (?, ?, ?, ?, ?)
        ''', (name, pid, source, auth_id or DEFAULT_AUTH_ID, remark))
        conn.commit()
        return cursor.lastrowid
    except Exception as e:
        conn.close()
        raise e
    finally:
        conn.close()


def update_pid(pid_id, name=None, pid=None, status=None, auth_id=None, remark=None):
    conn = get_db()
    cursor = conn.cursor()
    fields = []
    params = []
    if name is not None:
        fields.append('name = ?')
        params.append(name)
    if pid is not None:
        fields.append('pid = ?')
        params.append(pid)
    if status is not None:
        fields.append('status = ?')
        params.append(status)
    if auth_id is not None:
        fields.append('auth_id = ?')
        params.append(auth_id)
    if remark is not None:
        fields.append('remark = ?')
        params.append(remark)
    if fields:
        fields.append('updated_at = CURRENT_TIMESTAMP')
        params.append(pid_id)
        cursor.execute(f'''
            UPDATE pids SET {', '.join(fields)} WHERE id = ?
        ''', params)
        conn.commit()
    conn.close()
    return True


def delete_pid(pid_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM pids WHERE id = ?', (pid_id,))
    cursor.execute('DELETE FROM goods_pid_commission WHERE pid_id = ?', (pid_id,))
    conn.commit()
    conn.close()
    return True


def get_pid_by_id(pid_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM pids WHERE id = ?', (pid_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def query_goods_commission_by_pid(item_ids, pid_obj):
    pid_value = pid_obj['pid']
    result_list = []

    for i in range(0, len(item_ids), 20):
        batch = item_ids[i:i+20]
        try:
            result = jd_client.goods_query(
                item_ids=batch,
                scene_id=1,
                page_index=1,
                page_size=len(batch),
                pid=pid_value
            )
            resp = result.get("jd_union_open_goods_query_response", {})
            query_result = resp.get("result", "")
            if not query_result:
                query_result = resp.get("queryResult", "")
            if not query_result:
                resp2 = result.get("jd_union_open_goods_query_responce", {})
                query_result = resp2.get("result", "")
            if not query_result:
                query_result = resp2.get("queryResult", "")
            if query_result:
                parsed = json.loads(query_result) if isinstance(query_result, str) else query_result
                goods_list = parsed.get("data", [])
                result_list.extend(goods_list)
            time.sleep(0.3)
        except Exception as e:
            print(f"批量查询失败: {e}")
            continue

    return result_list


def save_pid_commission(pid_obj, goods_list):
    pid_id = pid_obj['id']
    pid_value = pid_obj['pid']
    today = datetime.date.today().strftime('%Y-%m-%d')

    conn = get_db()
    cursor = conn.cursor()
    success = 0
    fail = 0

    for goods in goods_list:
        try:
            item_id = goods.get('oriItemId', '') or goods.get('itemId', '')
            if not item_id:
                fail += 1
                continue

            commission = goods.get('commissionInfo', {}) or {}
            price = goods.get('priceInfo', {}) or {}

            cursor.execute('''
                SELECT id FROM goods_pid_commission
                WHERE item_id = ? AND pid_id = ? AND query_date = ?
            ''', (item_id, pid_id, today))
            existing = cursor.fetchone()

            if existing:
                cursor.execute('''
                    UPDATE goods_pid_commission SET
                        sku_name = ?, price = ?, lowest_coupon_price = ?,
                        commission = ?, commission_share = ?, coupon_commission = ?,
                        plus_commission_share = ?, commission_start_time = ?,
                        commission_end_time = ?, is_lock_commission = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (
                    goods.get('skuName', ''),
                    price.get('price', 0),
                    price.get('lowestCouponPrice', 0),
                    commission.get('commission', 0),
                    commission.get('commissionShare', 0),
                    commission.get('couponCommission', 0),
                    commission.get('plusCommissionShare', 0),
                    commission.get('startTime', 0),
                    commission.get('endTime', 0),
                    commission.get('isLock', 0),
                    existing['id']
                ))
            else:
                cursor.execute('''
                    INSERT INTO goods_pid_commission (
                        item_id, pid_id, pid_value, sku_name, price,
                        lowest_coupon_price, commission, commission_share,
                        coupon_commission, plus_commission_share,
                        commission_start_time, commission_end_time,
                        is_lock_commission, query_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    item_id, pid_id, pid_value,
                    goods.get('skuName', ''),
                    price.get('price', 0),
                    price.get('lowestCouponPrice', 0),
                    commission.get('commission', 0),
                    commission.get('commissionShare', 0),
                    commission.get('couponCommission', 0),
                    commission.get('plusCommissionShare', 0),
                    commission.get('startTime', 0),
                    commission.get('endTime', 0),
                    commission.get('isLock', 0),
                    today
                ))
            success += 1
        except Exception as e:
            print(f"保存佣金失败: {e}")
            fail += 1

    conn.commit()
    conn.close()
    return success, fail


def sync_commission_for_pid(pid_id, batch_size=20):
    pid_obj = get_pid_by_id(pid_id)
    if not pid_obj:
        return 0, 0, 0

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT item_id, sku_name FROM goods ORDER BY id')
    all_goods = [dict(row) for row in cursor.fetchall()]
    conn.close()

    total = len(all_goods)
    all_success = 0
    all_fail = 0

    for i in range(0, total, batch_size):
        batch = all_goods[i:i+batch_size]
        item_ids = [g['item_id'] for g in batch]
        goods_list = query_goods_commission_by_pid(item_ids, pid_obj)
        s, f = save_pid_commission(pid_obj, goods_list)
        all_success += s
        all_fail += f
        print(f"进度: {min(i+batch_size, total)}/{total}, 成功{s}, 失败{f}")

    return total, all_success, all_fail


def sync_commission_all_pids():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM pids WHERE status = 1')
    pid_ids = [row['id'] for row in cursor.fetchall()]
    conn.close()

    results = []
    for pid_id in pid_ids:
        pid_obj = get_pid_by_id(pid_id)
        total, success, fail = sync_commission_for_pid(pid_id)
        results.append({
            'pid_id': pid_id,
            'pid_name': pid_obj['name'] if pid_obj else '',
            'total': total,
            'success': success,
            'fail': fail
        })

    return results


def sync_commission_for_new_goods(item_ids):
    """对新增商品用所有启用的PID查询佣金并入库"""
    if not item_ids:
        return {'total': 0, 'success': 0, 'fail': 0}

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM pids WHERE status = 1')
    pid_ids = [row['id'] for row in cursor.fetchall()]
    conn.close()

    if not pid_ids:
        return {'total': 0, 'success': 0, 'fail': 0}

    total = len(item_ids)
    all_success = 0
    all_fail = 0

    for pid_id in pid_ids:
        pid_obj = get_pid_by_id(pid_id)
        if not pid_obj:
            continue
        try:
            for i in range(0, total, 20):
                batch = item_ids[i:i+20]
                goods_list = query_goods_commission_by_pid(batch, pid_obj)
                s, f = save_pid_commission(pid_obj, goods_list)
                all_success += s
                all_fail += f
        except Exception as e:
            print(f"新商品佣金同步失败(pid={pid_obj['name']}): {e}")

    return {'total': total, 'success': all_success, 'fail': all_fail}


def find_missing_commission_items():
    """查找缺失佣金数据的商品：goods表中有但goods_pid_commission表中缺少某PID记录的商品"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT id FROM pids WHERE status = 1')
    pid_ids = [row['id'] for row in cursor.fetchall()]

    if not pid_ids:
        conn.close()
        return []

    missing_item_ids = set()
    for pid_id in pid_ids:
        cursor.execute('''
            SELECT g.item_id FROM goods g
            WHERE g.item_id NOT IN (
                SELECT item_id FROM goods_pid_commission WHERE pid_id = ?
            )
        ''', (pid_id,))
        for row in cursor.fetchall():
            missing_item_ids.add(row['item_id'])

    conn.close()
    return list(missing_item_ids)


def fix_missing_commissions():
    """补查缺失的佣金数据（同步执行，可能较慢）"""
    missing_list = find_missing_commission_items()
    if not missing_list:
        return {'total': 0, 'fixed': 0, 'fail': 0}

    print(f"发现{len(missing_list)}个商品缺少佣金数据，开始补查...")
    result = sync_commission_for_new_goods(missing_list)
    return {'total': result['total'], 'fixed': result['success'], 'fail': result['fail']}


def get_pid_commission_stats(pid_id=None, page=1, page_size=20, keyword='', min_commission_share=0, sort_by='commission_share', sort_order='desc'):
    conn = get_db()
    cursor = conn.cursor()
    where = []
    params = []
    if pid_id:
        where.append('pid_id = ?')
        params.append(pid_id)
    if keyword:
        where.append('sku_name LIKE ?')
        params.append(f'%{keyword}%')
    if min_commission_share:
        where.append('commission_share >= ?')
        params.append(min_commission_share)
    where_sql = ' AND '.join(where) if where else '1=1'

    if sort_by not in ['commission_share', 'commission', 'price', 'lowest_coupon_price', 'updated_at']:
        sort_by = 'commission_share'
    if sort_order not in ['asc', 'desc']:
        sort_order = 'desc'

    offset = (page - 1) * page_size
    cursor.execute(f'''
        SELECT * FROM goods_pid_commission WHERE {where_sql}
        ORDER BY {sort_by} {sort_order}
        LIMIT ? OFFSET ?
    ''', params + [page_size, offset])
    records = [dict(row) for row in cursor.fetchall()]
    cursor.execute(f'SELECT COUNT(*) as total FROM goods_pid_commission WHERE {where_sql}', params)
    total = cursor.fetchone()['total']
    conn.close()
    return records, total


def get_commission_compare(item_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT gpc.*, p.name as pid_name
        FROM goods_pid_commission gpc
        JOIN pids p ON gpc.pid_id = p.id
        WHERE gpc.item_id = ?
        ORDER BY gpc.commission_share DESC
    ''', (item_id,))
    records = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return records


def get_commission_pivot(page=1, page_size=20, keyword='', sort_by='max_share',
                        sort_order='desc', has_diff=False,
                        cid1=0, cid2=0, cid3=0):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT id, name, pid FROM pids WHERE status = 1 ORDER BY id')
    pid_list = [dict(row) for row in cursor.fetchall()]
    pid_ids = [p['id'] for p in pid_list]

    where = ['1=1']
    params = []

    # 支持关键字/SKU/商品链接搜索
    # 商品链接格式: https://item.jd.com/123456789.html 或 https://item.jd.com/123456789
    # 也支持直接输入SKU数字
    sku_from_url = None
    if keyword:
        # 尝试从URL中提取SKU
        m = re.search(r'jd\.com/(\d+)', keyword)
        if m:
            sku_from_url = int(m.group(1))
        elif keyword.isdigit():
            sku_from_url = int(keyword)

    if sku_from_url is not None:
        where.append('c.item_id = ?')
        params.append(sku_from_url)
    elif keyword:
        where.append('c.sku_name LIKE ?')
        params.append(f'%{keyword}%')

    # 类目筛选
    if cid1:
        where.append('g.cid1 = ?')
        params.append(int(cid1))
    if cid2:
        where.append('g.cid2 = ?')
        params.append(int(cid2))
    if cid3:
        where.append('g.cid3 = ?')
        params.append(int(cid3))
    where_sql = ' AND '.join(where)

    # 始终 LEFT JOIN goods 表，以获取30天引单量和30天支出佣金
    # 使用 LEFT JOIN 确保 goods_pid_commission 中的数据不会丢失
    cursor.execute(f'''
        SELECT c.item_id, c.sku_name, c.price, c.lowest_coupon_price,
               MAX(c.commission_share) as max_share,
               MIN(c.commission_share) as min_share,
               COUNT(DISTINCT c.pid_id) as pid_count,
               g.in_order_count_30_days,
               g.in_order_comm_30_days,
               g.image_list,
               g.white_image,
               g.shop_name,
               g.sku_id,
               g.material_url
        FROM goods_pid_commission c
        LEFT JOIN goods g ON c.item_id = g.item_id
        WHERE {where_sql}
        GROUP BY c.item_id, c.sku_name, c.price, c.lowest_coupon_price,
                 g.in_order_count_30_days, g.in_order_comm_30_days,
                 g.image_list, g.white_image, g.shop_name, g.sku_id,
                 g.material_url
    ''', params)
    all_items = [dict(row) for row in cursor.fetchall()]

    if has_diff:
        all_items = [item for item in all_items
                     if item['max_share'] is not None and item['min_share'] is not None
                     and item['max_share'] - item['min_share'] > 0.001]

    total = len(all_items)

    if sort_by not in ['max_share', 'min_share', 'price', 'lowest_coupon_price',
                       'pid_count', 'sku_name', 'diff',
                       'in_order_count_30_days', 'in_order_comm_30_days']:
        sort_by = 'max_share'
    if sort_order not in ['asc', 'desc']:
        sort_order = 'desc'

    if sort_by == 'diff':
        all_items.sort(key=lambda x: (x['max_share'] or 0) - (x['min_share'] or 0),
                       reverse=(sort_order == 'desc'))
    else:
        all_items.sort(key=lambda x: x[sort_by] if x[sort_by] is not None else 0,
                       reverse=(sort_order == 'desc'))

    offset = (page - 1) * page_size
    page_items = all_items[offset:offset + page_size]

    if page_items and pid_ids:
        item_ids = [item['item_id'] for item in page_items]
        placeholders = ','.join(['?'] * len(item_ids))
        cursor.execute(f'''
            SELECT item_id, pid_id, commission_share, commission, coupon_commission
            FROM goods_pid_commission
            WHERE item_id IN ({placeholders})
        ''', item_ids)
        commission_rows = [dict(row) for row in cursor.fetchall()]

        comm_map = {}
        for row in commission_rows:
            iid = row['item_id']
            pid = row['pid_id']
            if iid not in comm_map:
                comm_map[iid] = {}
            comm_map[iid][pid] = row

        for item in page_items:
            iid = item['item_id']
            item['pid_commissions'] = {}
            for pid in pid_list:
                pid_id = pid['id']
                comm = comm_map.get(iid, {}).get(pid_id, {})
                item['pid_commissions'][str(pid_id)] = {
                    'commission_share': comm.get('commission_share'),
                    'commission': comm.get('commission'),
                    'coupon_commission': comm.get('coupon_commission'),
                }

    conn.close()
    return page_items, total, pid_list


if __name__ == '__main__':
    print("PID 服务模块测试")
    pids, total = get_pid_list()
    print(f"PID数量: {total}")
