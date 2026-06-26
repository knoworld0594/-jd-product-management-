# -*- coding: utf-8 -*-
"""
线报商品服务
- 解析京东短链获取商品信息
- 线报文案的增删改查
"""

import re
import json
import requests
from database import get_db


def parse_jd_short_url(short_url):
    """
    解析京东短链，返回商品信息
    短链格式：https://u.jd.com/xxx 或 https://u.jd.com/xxx?v=1 等
    返回：item_id, sku_id, material_url
    """
    if not short_url:
        return None

    try:
        # 提取短链路径
        match = re.search(r'u\.jd\.com/([A-Za-z0-9_-]+)', short_url)
        if not match:
            return None

        code = match.group(1)

        # 调用京东短链解析接口
        # 使用京东联盟的短链解析
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.jd.com/'
        }

        # 尝试直接访问短链获取重定向信息
        resp = requests.get(short_url, headers=headers, timeout=10, allow_redirects=True)
        final_url = resp.url

        # 从最终URL中提取item_id
        item_id = None
        sku_id = None

        # 匹配 https://item.jd.com/123456.html
        item_match = re.search(r'item\.jd\.com/(\d+)\.html', final_url)
        if item_match:
            sku_id = item_match.group(1)
            # item_id 和 sku_id 相同
            item_id = sku_id

        # 匹配 https://券/link.jd.com/?target=xxx
        if not item_id:
            target_match = re.search(r'target=([^&]+)', final_url)
            if target_match:
                target_url = requests.utils.unquote(target_match.group(1))
                item_match = re.search(r'item\.jd\.com/(\d+)\.html', target_url)
                if item_match:
                    sku_id = item_match.group(1)
                    item_id = sku_id

        if item_id:
            return {
                'item_id': item_id,
                'sku_id': sku_id,
                'material_url': final_url,
                'original_url': short_url
            }

    except Exception as e:
        print(f"解析短链失败: {e}")

    return None


def get_goods_by_item_id(item_id):
    """根据item_id获取商品信息"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT g.*,
               (SELECT MAX(c.commission_share) FROM goods_pid_commission c WHERE c.item_id = g.item_id) as max_commission,
               (SELECT MIN(c.commission_share) FROM goods_pid_commission c WHERE c.item_id = g.item_id) as min_commission
        FROM goods g
        WHERE g.item_id = ?
    ''', (item_id,))

    row = cursor.fetchone()
    conn.close()

    if row:
        return dict(row)
    return None


def search_goods_for_promotion(keyword='', page=1, page_size=20):
    """
    搜索商品用于线报选品
    返回商品列表及其佣金信息
    """
    conn = get_db()
    cursor = conn.cursor()

    where = []
    params = []

    if keyword:
        where.append('(g.sku_name LIKE ? OR g.item_id LIKE ? OR g.sku_id LIKE ?)')
        params.extend([f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'])

    where_sql = ' AND '.join(where) if where else '1=1'

    # 获取总数
    cursor.execute(f'''
        SELECT COUNT(*) as cnt
        FROM goods g
        WHERE {where_sql}
    ''', params)
    total = cursor.fetchone()['cnt']

    # 分页查询
    offset = (page - 1) * page_size
    cursor.execute(f'''
        SELECT g.*,
               (SELECT MAX(c.commission_share) FROM goods_pid_commission c WHERE c.item_id = g.item_id) as max_commission,
               (SELECT MIN(c.commission_share) FROM goods_pid_commission c WHERE c.item_id = g.item_id) as min_commission,
               (SELECT COUNT(*) FROM promotion_posts p WHERE p.item_id = g.item_id) as post_count
        FROM goods g
        WHERE {where_sql}
        ORDER BY g.updated_at DESC
        LIMIT ? OFFSET ?
    ''', params + [page_size, offset])

    rows = cursor.fetchall()
    conn.close()

    return [dict(row) for row in rows], total


def get_promotion_posts(page=1, page_size=20, keyword='', item_id='', status=''):
    """
    获取线报文列表
    """
    conn = get_db()
    cursor = conn.cursor()

    where = []
    params = []

    if keyword:
        where.append('(p.sku_name LIKE ? OR p.content LIKE ? OR p.short_url LIKE ?)')
        params.extend([f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'])

    if item_id:
        where.append('p.item_id = ?')
        params.append(item_id)

    if status:
        where.append('p.status = ?')
        params.append(status)

    where_sql = ' AND '.join(where) if where else '1=1'

    # 获取总数
    cursor.execute(f'''
        SELECT COUNT(*) as cnt
        FROM promotion_posts p
        WHERE {where_sql}
    ''', params)
    total = cursor.fetchone()['cnt']

    # 分页查询
    offset = (page - 1) * page_size
    cursor.execute(f'''
        SELECT p.*, u.username as creator_name
        FROM promotion_posts p
        LEFT JOIN users u ON p.creator_id = u.id
        WHERE {where_sql}
        ORDER BY p.updated_at DESC
        LIMIT ? OFFSET ?
    ''', params + [page_size, offset])

    rows = cursor.fetchall()

    # 为每个文案获取前3个关联商品
    posts = []
    for row in rows:
        post = dict(row)
        post['goods_list'] = get_post_goods_preview(post['id'], 3)
        posts.append(post)

    conn.close()

    return posts, total


def get_post_goods_preview(post_id, limit=3):
    """获取文案关联的商品（前N个，用于列表预览）"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT pg.*, g.white_image, g.image_list, g.price,
               g.lowest_coupon_price, g.commission_share,
               g.shop_name
        FROM promotion_post_goods pg
        LEFT JOIN goods g ON pg.item_id = g.item_id
        WHERE pg.post_id = ?
        ORDER BY pg.sort_order ASC
        LIMIT ?
    ''', (post_id, limit))

    rows = cursor.fetchall()
    conn.close()

    return [dict(row) for row in rows]


def get_promotion_post(post_id):
    """获取单个线报文案"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT p.*, u.username as creator_name
        FROM promotion_posts p
        LEFT JOIN users u ON p.creator_id = u.id
        WHERE p.id = ?
    ''', (post_id,))

    row = cursor.fetchone()
    conn.close()

    if row:
        return dict(row)
    return None


def create_promotion_post(data):
    """创建线报文案"""
    conn = get_db()
    cursor = conn.cursor()

    content = data.get('content', '')
    # 从文案中提取第一个商品作为主商品
    first_goods = data.get('first_goods') or {}

    cursor.execute('''
        INSERT INTO promotion_posts (
            item_id, sku_id, sku_name, short_url, material_url,
            content, cover_image, status, creator_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        first_goods.get('item_id', data.get('item_id')),
        first_goods.get('sku_id', data.get('sku_id')),
        first_goods.get('sku_name', data.get('sku_name')),
        first_goods.get('short_url', data.get('short_url')),
        first_goods.get('material_url', data.get('material_url')),
        content,
        first_goods.get('cover_image', data.get('cover_image')),
        data.get('status', 'draft'),
        data.get('creator_id')
    ))

    post_id = cursor.lastrowid
    conn.commit()
    conn.close()

    # 后台异步解析文案中的所有短链并保存关联商品
    import threading
    def _parse_and_save():
        try:
            goods_list = parse_urls_from_content(content)
            if goods_list:
                add_post_goods(post_id, goods_list)
        except Exception as e:
            print(f"解析文案短链失败: {e}")

    threading.Thread(target=_parse_and_save, daemon=True).start()

    return post_id


def update_promotion_post(post_id, data):
    """更新线报文案"""
    conn = get_db()
    cursor = conn.cursor()

    content = data.get('content', '')

    cursor.execute('''
        UPDATE promotion_posts SET
            content = ?,
            status = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (
        content,
        data.get('status', 'draft'),
        post_id
    ))

    conn.commit()
    affected = cursor.rowcount
    conn.close()

    # 后台异步重新解析文案中的所有短链
    import threading
    def _parse_and_save():
        try:
            goods_list = parse_urls_from_content(content)
            if goods_list:
                add_post_goods(post_id, goods_list)
        except Exception as e:
            print(f"解析文案短链失败: {e}")

    if affected > 0:
        threading.Thread(target=_parse_and_save, daemon=True).start()

    return affected > 0


def delete_promotion_post(post_id):
    """删除线报文案"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('DELETE FROM promotion_posts WHERE id = ?', (post_id,))
    cursor.execute('DELETE FROM promotion_post_goods WHERE post_id = ?', (post_id,))

    conn.commit()
    affected = cursor.rowcount
    conn.close()

    return affected > 0


def get_posts_by_item_id(item_id):
    """获取某商品的所有历史线报文案"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT p.*, u.username as creator_name
        FROM promotion_posts p
        LEFT JOIN users u ON p.creator_id = u.id
        WHERE p.item_id = ?
        ORDER BY p.updated_at DESC
    ''', (item_id,))

    rows = cursor.fetchall()
    conn.close()

    return [dict(row) for row in rows]


def search_goods_by_short_code(short_url):
    """
    用京东短链作为关键词，通过京东联盟接口搜索商品
    京东联盟keyword参数支持直接传入cps短链接(https://u.jd.com/xxx)进行查询
    返回搜索到的商品列表，并自动入库（如果本地库没有）
    """
    if not short_url:
        return {'success': False, 'message': '请输入短链接', 'goods': []}

    # 从配置模块获取京东客户端
    import config
    if not config.jd_client:
        return {'success': False, 'message': '京东联盟接口未配置', 'goods': []}

    try:
        # 直接用短链URL作为关键词搜索
        result = config.jd_client.goods_query(keyword=short_url, page_index=1, page_size=20)

        # 解析返回数据 - 京东直连接口返回 jd_union_open_goods_query_response
        resp = result.get('jd_union_open_goods_query_response', {})
        result_str = resp.get('result', '')

        if not result_str:
            return {'success': False, 'message': '京东接口返回数据为空', 'goods': []}

        parsed = json.loads(result_str) if isinstance(result_str, str) else result_str

        # 检查京东接口返回的code
        jd_code = parsed.get('code')
        if jd_code and jd_code != 200:
            return {'success': False, 'message': f"京东接口错误: {parsed.get('message', '未知错误')}", 'goods': []}

        goods_list = parsed.get('data', [])

        if not goods_list:
            return {'success': False, 'message': '未找到匹配的商品', 'goods': []}

        # 处理每个商品
        conn = get_db()
        cursor = conn.cursor()
        new_count = 0
        existing_count = 0
        processed_goods = []

        for item in goods_list:
            # 京东返回的字段结构
            item_id = str(item.get('itemId', ''))  # 两段式itemId
            ori_item_id = str(item.get('oriItemId', ''))  # 原始itemId
            sku_id = ori_item_id  # 用原始itemId作为sku_id

            # 提取第二段作为 sku_id_second
            sku_id_second = None
            if item_id and '_' in item_id:
                sku_id_second = item_id.split('_')[-1]
            elif ori_item_id and '_' in ori_item_id:
                sku_id_second = ori_item_id.split('_')[-1]

            # 解析嵌套字段
            category_info = item.get('categoryInfo', {})
            commission_info = item.get('commissionInfo', {})
            price_info = item.get('priceInfo', {})
            image_info = item.get('imageInfo', {})

            # 尝试多种方式匹配本地库
            # 1. 先按 sku_id 精确匹配
            cursor.execute('SELECT id, item_id, sku_name FROM goods WHERE sku_id = ?', (sku_id,))
            existing = cursor.fetchone()

            # 2. 如果没找到，按 sku_id_second 匹配
            if not existing and sku_id_second:
                cursor.execute('SELECT id, item_id, sku_name FROM goods WHERE sku_id_second = ?', (sku_id_second,))
                existing = cursor.fetchone()

            # 3. 如果还没找到，按 item_id 匹配
            if not existing:
                cursor.execute('SELECT id, item_id, sku_name FROM goods WHERE item_id = ?', (item_id,))
                existing = cursor.fetchone()

            if existing:
                existing_count += 1
            else:
                # 插入新商品
                new_goods = {
                    'sku_id': sku_id,
                    'item_id': item_id,
                    'sku_id_second': sku_id_second,
                    'sku_name': item.get('skuName', ''),
                    'brand_name': item.get('brandName', ''),
                    'shop_name': item.get('shopName', ''),
                    'cid1': category_info.get('cid1', 0),
                    'cid2': category_info.get('cid2', 0),
                    'cid3': category_info.get('cid3', 0),
                    'cid1_name': category_info.get('cid1Name', ''),
                    'cid2_name': category_info.get('cid2Name', ''),
                    'cid3_name': category_info.get('cid3Name', ''),
                    'price': price_info.get('lowestPrice', 0),
                    'lowest_coupon_price': price_info.get('lowestCouponPrice', 0),
                    'commission_share': commission_info.get('commissionShare', 0),
                    'commission': commission_info.get('commission', 0),
                    'good_comments_share': item.get('goodCommentsShare', 0),
                    'comments': item.get('comments', 0),
                    'in_order_count_30_days': item.get('inOrderCount30Days', 0),
                    'in_order_comm_30_days': item.get('inOrderComm30Days', 0),
                    'material_url': item.get('materialUrl', ''),
                    'image_list': json.dumps(image_info.get('imageList', [])) if image_info.get('imageList') else '',
                    'white_image': image_info.get('whiteImage', ''),
                    'owner': item.get('owner', ''),
                    'source': 'short_url_search'
                }

                cursor.execute('''
                    INSERT INTO goods (
                        sku_id, item_id, sku_id_second, sku_name, brand_name, shop_name,
                        cid1, cid2, cid3, cid1_name, cid2_name, cid3_name,
                        price, lowest_coupon_price, commission_share, commission,
                        good_comments_share, comments, in_order_count_30_days,
                        in_order_comm_30_days, material_url, image_list, white_image,
                        owner, source, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (
                    new_goods['sku_id'], new_goods['item_id'], new_goods['sku_id_second'],
                    new_goods['sku_name'], new_goods['brand_name'], new_goods['shop_name'],
                    new_goods['cid1'], new_goods['cid2'], new_goods['cid3'],
                    new_goods['cid1_name'], new_goods['cid2_name'], new_goods['cid3_name'],
                    new_goods['price'], new_goods['lowest_coupon_price'], new_goods['commission_share'],
                    new_goods['commission'], new_goods['good_comments_share'], new_goods['comments'],
                    new_goods['in_order_count_30_days'], new_goods['in_order_comm_30_days'],
                    new_goods['material_url'], new_goods['image_list'], new_goods['white_image'],
                    new_goods['owner'], new_goods['source']
                ))
                new_count += 1

            # 获取完整的商品信息用于返回
            if existing:
                goods_id = existing['id']
                goods_item_id = existing['item_id']
            else:
                goods_id = cursor.lastrowid
                goods_item_id = sku_id

            cursor.execute('SELECT * FROM goods WHERE id = ?', (goods_id,))
            goods_row = cursor.fetchone()

            if goods_row:
                processed_goods.append(dict(goods_row))

        conn.commit()
        conn.close()

        return {
            'success': True,
            'message': f'搜索完成，新增{new_count}个商品，已存在{existing_count}个商品',
            'short_url': short_url,
            'new_count': new_count,
            'existing_count': existing_count,
            'goods': processed_goods
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {'success': False, 'message': f'搜索失败: {str(e)}', 'goods': []}


def get_goods_by_sku_second(sku_id_second):
    """根据skuId第二段获取商品"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM goods WHERE sku_id_second = ?', (sku_id_second,))
    row = cursor.fetchone()
    conn.close()

    if row:
        return dict(row)
    return None


def extract_jd_urls_from_content(content):
    """从文案内容中提取所有京东短链"""
    if not content:
        return []
    urls = re.findall(r'https?://u\.jd\.com/[A-Za-z0-9_-]+', content)
    # 去重并保持顺序
    seen = set()
    unique_urls = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique_urls.append(url)
    return unique_urls


def parse_urls_from_content(content):
    """
    从文案内容中提取所有京东短链并解析
    返回解析后的商品列表
    """
    urls = extract_jd_urls_from_content(content)
    if not urls:
        return []

    goods_list = []
    for url in urls:
        result = search_goods_by_short_code(url)
        if result.get('success') and result.get('goods'):
            # 取第一个匹配的商品
            goods_list.append({
                'short_url': url,
                'goods': result['goods'][0] if result['goods'] else None
            })

    return goods_list


def add_post_goods(post_id, goods_list):
    """为文案添加关联商品"""
    if not post_id or not goods_list:
        return

    conn = get_db()
    cursor = conn.cursor()

    # 先删除旧的关联
    cursor.execute('DELETE FROM promotion_post_goods WHERE post_id = ?', (post_id,))

    for idx, item in enumerate(goods_list):
        goods = item.get('goods', {}) if isinstance(item, dict) else item
        short_url = item.get('short_url', '') if isinstance(item, dict) else ''

        cursor.execute('''
            INSERT INTO promotion_post_goods (
                post_id, item_id, sku_id, sku_name, short_url,
                material_url, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            post_id,
            goods.get('item_id', ''),
            goods.get('sku_id', ''),
            goods.get('sku_name', ''),
            short_url,
            goods.get('material_url', ''),
            idx
        ))

    conn.commit()
    conn.close()


def get_post_goods(post_id):
    """获取文案关联的商品列表"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT pg.*, g.white_image, g.image_list, g.price,
               g.lowest_coupon_price, g.commission_share,
               g.shop_name, g.sku_id_second
        FROM promotion_post_goods pg
        LEFT JOIN goods g ON pg.item_id = g.item_id
        WHERE pg.post_id = ?
        ORDER BY pg.sort_order ASC
    ''', (post_id,))

    rows = cursor.fetchall()
    conn.close()

    return [dict(row) for row in rows]
