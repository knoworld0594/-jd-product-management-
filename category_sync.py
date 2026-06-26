import json
import time
from database import get_db, init_db
from goods_service import save_goods_list, add_sync_log

init_db()

JIADIAN_CID1 = 737


def get_category_service():
    from jd_client import JDJuTuanClient
    JD_APP_KEY = "a7983258ccd8cab6a4c68b1986029c8a"
    JD_APP_SECRET = "a09a688744e541c0a30c6864dce0606a"
    return JDJuTuanClient(JD_APP_KEY, JD_APP_SECRET)


def _parse_category_result(result):
    """解析京东直连接口返回的类目数据"""
    resp = result.get('jd_union_open_category_goods_get_response', {})
    r = resp.get('result', '')
    if isinstance(r, str):
        try:
            r = json.loads(r)
        except:
            return []
    if r.get('code') != 200:
        return []
    return r.get('data', [])


def sync_all_categories():
    """
    从京东直连接口同步所有三级类目到 categories 表
    返回: (一级类目数, 二级类目数, 三级类目数)
    """
    client = get_category_service()

    print("正在拉取一级类目...")
    cid1_list = _parse_category_result(client.category_goods_get(grade=0, parent_id=0))
    print(f"一级类目: {len(cid1_list)} 个")

    conn = get_db()
    cursor = conn.cursor()

    total_cid1 = 0
    total_cid2 = 0
    total_cid3 = 0

    for cid1 in cid1_list:
        cid1_id = cid1['id']
        cid1_name = cid1['name']

        cursor.execute('SELECT id FROM categories WHERE cid = ?', (cid1_id,))
        if cursor.fetchone():
            cursor.execute('''
                UPDATE categories SET name = ?, grade = 0, parent_id = 0,
                    cid1 = ?, cid1_name = ?, updated_at = CURRENT_TIMESTAMP
                WHERE cid = ?
            ''', (cid1_name, cid1_id, cid1_name, cid1_id))
        else:
            cursor.execute('''
                INSERT INTO categories (cid, name, grade, parent_id, cid1, cid1_name)
                VALUES (?, ?, 0, 0, ?, ?)
            ''', (cid1_id, cid1_name, cid1_id, cid1_name))
        total_cid1 += 1

        print(f"  [{cid1_name}] 正在拉取二级类目...")
        try:
            cid2_list = _parse_category_result(client.category_goods_get(grade=1, parent_id=cid1_id))
        except Exception as e:
            print(f"    二级类目拉取失败: {e}")
            continue
        time.sleep(0.1)

        for cid2 in cid2_list:
            cid2_id = cid2['id']
            cid2_name = cid2['name']

            cursor.execute('SELECT id FROM categories WHERE cid = ?', (cid2_id,))
            if cursor.fetchone():
                cursor.execute('''
                    UPDATE categories SET name = ?, grade = 1, parent_id = ?,
                        cid1 = ?, cid1_name = ?, cid2 = ?, cid2_name = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE cid = ?
                ''', (cid2_name, cid1_id, cid1_id, cid1_name, cid2_id, cid2_name, cid2_id))
            else:
                cursor.execute('''
                    INSERT INTO categories (cid, name, grade, parent_id, cid1, cid1_name, cid2, cid2_name)
                    VALUES (?, ?, 1, ?, ?, ?, ?, ?)
                ''', (cid2_id, cid2_name, cid1_id, cid1_id, cid1_name, cid2_id, cid2_name))
            total_cid2 += 1

            print(f"    [{cid2_name}] 正在拉取三级类目...")
            try:
                cid3_list = _parse_category_result(client.category_goods_get(grade=2, parent_id=cid2_id))
            except Exception as e:
                print(f"      三级类目拉取失败: {e}")
                continue
            time.sleep(0.1)

            for cid3 in cid3_list:
                cid3_id = cid3['id']
                cid3_name = cid3['name']

                cursor.execute('SELECT id FROM categories WHERE cid = ?', (cid3_id,))
                if cursor.fetchone():
                    cursor.execute('''
                        UPDATE categories SET name = ?, grade = 2, parent_id = ?,
                            cid1 = ?, cid1_name = ?, cid2 = ?, cid2_name = ?,
                            cid3 = ?, cid3_name = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE cid = ?
                    ''', (cid3_name, cid2_id, cid1_id, cid1_name, cid2_id, cid2_name,
                          cid3_id, cid3_name, cid3_id))
                else:
                    cursor.execute('''
                        INSERT INTO categories (cid, name, grade, parent_id,
                            cid1, cid1_name, cid2, cid2_name, cid3, cid3_name)
                        VALUES (?, ?, 2, ?, ?, ?, ?, ?, ?, ?)
                    ''', (cid3_id, cid3_name, cid2_id, cid1_id, cid1_name,
                          cid2_id, cid2_name, cid3_id, cid3_name))
                total_cid3 += 1

            print(f"      三级类目: {len(cid3_list)} 个")

    conn.commit()
    conn.close()
    print(f"\n类目同步完成: 一级{total_cid1}, 二级{total_cid2}, 三级{total_cid3}")
    return total_cid1, total_cid2, total_cid3


def get_categories_tree():
    """
    获取类目树（一级 -> 二级 -> 三级）
    返回三级列表，每个含 cid1/cid2/cid3 信息
    """
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT cid3, cid3_name, cid2, cid2_name, cid1, cid1_name
        FROM categories
        WHERE grade = 2
        ORDER BY cid1, cid2, cid3
    ''')
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_category_list(grade=None, parent_id=None):
    """获取指定级别的类目列表"""
    conn = get_db()
    cursor = conn.cursor()
    where = []
    params = []
    if grade is not None:
        where.append('grade = ?')
        params.append(grade)
    if parent_id is not None:
        where.append('parent_id = ?')
        params.append(parent_id)
    sql = 'SELECT cid, name, grade, parent_id FROM categories'
    if where:
        sql += ' WHERE ' + ' AND '.join(where)
    sql += ' ORDER BY cid'
    cursor.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def sync_category_top_goods(cid3, cid3_name, cid1, top_n=300, page_size=50,
                            sort_name="inOrderComm30Days", sort="desc"):
    """同步某个三级类目下Top N的商品（京东直连）"""
    client = get_category_service()
    total_count = 0
    success_count = 0
    fail_count = 0
    pages = (top_n + page_size - 1) // page_size

    for page in range(1, pages + 1):
        try:
            raw_result = client.goods_query(
                keyword='',
                page_index=page,
                page_size=page_size,
                cid1=cid1,
                cid3=int(cid3),
                sort_name=sort_name,
                sort=sort,
            )
            resp = raw_result.get("jd_union_open_goods_query_response", {})
            result_str = resp.get("result", "")
            if not result_str:
                break
            parsed = json.loads(result_str) if isinstance(result_str, str) else result_str
            goods_list = parsed.get("data", [])
            if not goods_list:
                break
            total_count += len(goods_list)
            s, f = save_goods_list(goods_list, source="jd")
            success_count += s
            fail_count += f
            if len(goods_list) < page_size:
                break
        except Exception as e:
            print(f"  第{page}页抓取失败: {e}")
            fail_count += page_size
        time.sleep(0.3)

    return total_count, success_count, fail_count


def sync_all_jiadian_categories(top_n_per_category=300):
    """同步家电类目下所有三级类目的Top商品（京东直连版）"""
    client = get_category_service()

    # 确保 categories 表有数据
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) as cnt FROM categories WHERE grade = 2 AND cid1 = ?', (JIADIAN_CID1,))
    if cursor.fetchone()['cnt'] == 0:
        conn.close()
        print("categories 表无家电数据，先同步所有类目...")
        sync_all_categories()
        conn = get_db()
        cursor = conn.cursor()

    cursor.execute('''
        SELECT cid3, cid3_name, cid2, cid2_name, cid1, cid1_name
        FROM categories WHERE grade = 2 AND cid1 = ?
        ORDER BY cid2, cid3
    ''', (JIADIAN_CID1,))
    categories = [dict(r) for r in cursor.fetchall()]
    conn.close()

    print(f"\n家电类目共 {len(categories)} 个三级类目")

    total_all = 0
    success_all = 0
    fail_all = 0

    for i, cat in enumerate(categories, 1):
        cid3 = cat["cid3"]
        cid3_name = cat["cid3_name"]
        cid1 = cat["cid1"]
        print(f"\n[{i}/{len(categories)}] 正在抓取: {cid3_name} (cid3={cid3}) Top{top_n_per_category}")

        try:
            total, success, fail = sync_category_top_goods(
                cid3, cid3_name, cid1, top_n=top_n_per_category
            )
            total_all += total
            success_all += success
            fail_all += fail

            conn = get_db()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO category_sync_log (cid3, cid3_name, total_count, success_count, fail_count, status)
                VALUES (?, ?, ?, ?, ?, 'success')
            ''', (cid3, cid3_name, total, success, fail))
            conn.commit()
            conn.close()

            print(f"  完成: 总数{total}, 成功{success}, 失败{fail}")
        except Exception as e:
            fail_all += top_n_per_category
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO category_sync_log (cid3, cid3_name, total_count, success_count, fail_count, status, error_msg)
                VALUES (?, ?, 0, 0, ?, 'failed', ?)
            ''', (cid3, cid3_name, top_n_per_category, str(e)))
            conn.commit()
            conn.close()
            print(f"  失败: {e}")

    add_sync_log(
        source="jd",
        keyword=f"家电全类目Top{top_n_per_category}",
        total_count=total_all,
        success_count=success_all,
        fail_count=fail_all,
        status="success" if fail_all == 0 else "partial",
    )

    print(f"\n{'='*50}")
    print(f"全部完成! 总计: {total_all} 条, 成功: {success_all}, 失败: {fail_all}")
    return total_all, success_all, fail_all


def get_category_sync_logs(page=1, page_size=20):
    conn = get_db()
    cursor = conn.cursor()
    offset = (page - 1) * page_size
    cursor.execute('''
        SELECT * FROM category_sync_log ORDER BY created_at DESC LIMIT ? OFFSET ?
    ''', (page_size, offset))
    logs = [dict(row) for row in cursor.fetchall()]
    cursor.execute('SELECT COUNT(*) as total FROM category_sync_log')
    total = cursor.fetchone()['total']
    conn.close()
    return logs, total


def get_categories_in_db():
    """从goods表统计各三级类目商品数量"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT cid3, cid3_name, cid2, cid2_name, COUNT(*) as goods_count
        FROM goods
        WHERE cid1 = ?
        GROUP BY cid3
        ORDER BY goods_count DESC
    ''', (JIADIAN_CID1,))
    cats = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return cats


if __name__ == '__main__':
    print("开始同步京东所有三级类目...")
    c1, c2, c3 = sync_all_categories()
    print(f"完成: 一级{c1}, 二级{c2}, 三级{c3}")
