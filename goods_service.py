import json
import threading
from database import get_db


def save_goods_list(goods_list, source='jd'):
    """
    保存商品列表到数据库
    :param goods_list: 商品数据列表（来自接口返回的 data 数组）
    :param source: 数据来源 jd / huajuanyun
    :return: (成功数量, 失败数量)
    """
    conn = get_db()
    cursor = conn.cursor()
    success_count = 0
    fail_count = 0
    new_item_ids = []

    for goods in goods_list:
        try:
            item_id = goods.get('itemId', '')
            if not item_id:
                fail_count += 1
                continue

            category = goods.get('categoryInfo', {}) or {}
            commission = goods.get('commissionInfo', {}) or {}
            coupon = goods.get('couponInfo', {}) or {}
            price = goods.get('priceInfo', {}) or {}
            shop = goods.get('shopInfo', {}) or {}
            image = goods.get('imageInfo', {}) or {}
            pin_gou = goods.get('pinGouInfo', {}) or goods.get('pingouInfo', {}) or {}

            image_list = json.dumps(image.get('imageList', []), ensure_ascii=False) if image.get('imageList') else None
            white_image = ''
            if image.get('whiteImage'):
                white_image = image['whiteImage'].get('url', '') if isinstance(image['whiteImage'], dict) else image['whiteImage']

            coupon_list = json.dumps(coupon.get('couponList', []), ensure_ascii=False) if coupon.get('couponList') else None

            elite_type = json.dumps(goods.get('eliteType', []), ensure_ascii=False) if goods.get('eliteType') else None
            forbid_types = json.dumps(goods.get('forbidTypes', []), ensure_ascii=False) if goods.get('forbidTypes') else None
            jx_flags = json.dumps(goods.get('jxFlags', []), ensure_ascii=False) if goods.get('jxFlags') else None
            sku_tag_list = json.dumps(goods.get('skuTagList', []), ensure_ascii=False) if goods.get('skuTagList') else None

            video_info = json.dumps(goods.get('videoInfo', {}), ensure_ascii=False) if goods.get('videoInfo') else None
            pin_gou_info = json.dumps(pin_gou, ensure_ascii=False) if pin_gou else None

            cursor.execute('SELECT id FROM goods WHERE item_id = ?', (item_id,))
            existing = cursor.fetchone()

            if existing:
                cursor.execute('''
                    UPDATE goods SET
                        sku_name = ?, spu_id = ?, brand_code = ?, brand_name = ?,
                        owner = ?, cid1 = ?, cid1_name = ?, cid2 = ?, cid2_name = ?,
                        cid3 = ?, cid3_name = ?, price = ?, lowest_price = ?,
                        lowest_price_type = ?, lowest_coupon_price = ?, commission = ?,
                        commission_share = ?, coupon_commission = ?, plus_commission_share = ?,
                        commission_start_time = ?, commission_end_time = ?, is_lock_commission = ?,
                        good_comments_share = ?, comments = ?, in_order_count_30_days = ?,
                        in_order_comm_30_days = ?, in_order_count_30_days_sku = ?,
                        material_url = ?, shop_id = ?, shop_name = ?, shop_level = ?,
                        shop_label = ?, is_jd_sale = ?, is_hot = ?, is_oversea = ?,
                        delivery_type = ?, image_list = ?, white_image = ?,
                        coupon_list = ?, elite_type = ?, forbid_types = ?, jx_flags = ?,
                        sku_tag_list = ?, video_info = ?, pin_gou_info = ?,
                        source = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE item_id = ?
                ''', (
                    goods.get('skuName', ''),
                    goods.get('spuid', ''),
                    goods.get('brandCode', ''),
                    goods.get('brandName', ''),
                    goods.get('owner', ''),
                    category.get('cid1', 0),
                    category.get('cid1Name', ''),
                    category.get('cid2', 0),
                    category.get('cid2Name', ''),
                    category.get('cid3', 0),
                    category.get('cid3Name', ''),
                    price.get('price', 0),
                    price.get('lowestPrice', 0),
                    price.get('lowestPriceType', 0),
                    price.get('lowestCouponPrice', 0),
                    commission.get('commission', 0),
                    commission.get('commissionShare', 0),
                    commission.get('couponCommission', 0),
                    commission.get('plusCommissionShare', 0),
                    commission.get('startTime', 0),
                    commission.get('endTime', 0),
                    commission.get('isLock', 0),
                    goods.get('goodCommentsShare', 0),
                    goods.get('comments', 0),
                    goods.get('inOrderCount30Days', 0),
                    goods.get('inOrderComm30Days', 0),
                    goods.get('inOrderCount30DaysSku', 0),
                    goods.get('materialUrl', ''),
                    shop.get('shopId', 0),
                    shop.get('shopName', ''),
                    shop.get('shopLevel', 0),
                    shop.get('shopLabel', ''),
                    goods.get('isJdSale', 0),
                    goods.get('isHot', 0),
                    goods.get('isOversea', 0),
                    goods.get('deliveryType', 0),
                    image_list,
                    white_image,
                    coupon_list,
                    elite_type,
                    forbid_types,
                    jx_flags,
                    sku_tag_list,
                    video_info,
                    pin_gou_info,
                    source,
                    item_id
                ))
            else:
                cursor.execute('''
                    INSERT INTO goods (
                        item_id, sku_name, spu_id, brand_code, brand_name,
                        owner, cid1, cid1_name, cid2, cid2_name, cid3, cid3_name,
                        price, lowest_price, lowest_price_type, lowest_coupon_price,
                        commission, commission_share, coupon_commission, plus_commission_share,
                        commission_start_time, commission_end_time, is_lock_commission,
                        good_comments_share, comments, in_order_count_30_days,
                        in_order_comm_30_days, in_order_count_30_days_sku,
                        material_url, shop_id, shop_name, shop_level, shop_label,
                        is_jd_sale, is_hot, is_oversea, delivery_type,
                        image_list, white_image, coupon_list, elite_type, forbid_types,
                        jx_flags, sku_tag_list, video_info, pin_gou_info, source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    item_id,
                    goods.get('skuName', ''),
                    goods.get('spuid', ''),
                    goods.get('brandCode', ''),
                    goods.get('brandName', ''),
                    goods.get('owner', ''),
                    category.get('cid1', 0),
                    category.get('cid1Name', ''),
                    category.get('cid2', 0),
                    category.get('cid2Name', ''),
                    category.get('cid3', 0),
                    category.get('cid3Name', ''),
                    price.get('price', 0),
                    price.get('lowestPrice', 0),
                    price.get('lowestPriceType', 0),
                    price.get('lowestCouponPrice', 0),
                    commission.get('commission', 0),
                    commission.get('commissionShare', 0),
                    commission.get('couponCommission', 0),
                    commission.get('plusCommissionShare', 0),
                    commission.get('startTime', 0),
                    commission.get('endTime', 0),
                    commission.get('isLock', 0),
                    goods.get('goodCommentsShare', 0),
                    goods.get('comments', 0),
                    goods.get('inOrderCount30Days', 0),
                    goods.get('inOrderComm30Days', 0),
                    goods.get('inOrderCount30DaysSku', 0),
                    goods.get('materialUrl', ''),
                    shop.get('shopId', 0),
                    shop.get('shopName', ''),
                    shop.get('shopLevel', 0),
                    shop.get('shopLabel', ''),
                    goods.get('isJdSale', 0),
                    goods.get('isHot', 0),
                    goods.get('isOversea', 0),
                    goods.get('deliveryType', 0),
                    image_list,
                    white_image,
                    coupon_list,
                    elite_type,
                    forbid_types,
                    jx_flags,
                    sku_tag_list,
                    video_info,
                    pin_gou_info,
                    source
                ))
                new_item_ids.append(item_id)

            success_count += 1
        except Exception as e:
            print(f"保存商品失败: {e}")
            fail_count += 1

    conn.commit()
    conn.close()

    if new_item_ids:
        try:
            from pid_service import sync_commission_for_new_goods
            # 异步执行佣金同步，避免阻塞入库请求导致 gunicorn worker timeout
            _ids = list(new_item_ids)

            def _async_sync():
                try:
                    result = sync_commission_for_new_goods(_ids)
                    print(f"[async] 新商品佣金同步完成: {result}")
                except Exception as e:
                    print(f"[async] 新商品佣金同步失败: {e}")

            t = threading.Thread(target=_async_sync, daemon=True)
            t.start()
            print(f"已启动后台佣金同步线程，共{len(new_item_ids)}个新商品")
        except Exception as e:
            print(f"启动佣金同步线程失败: {e}")

    return success_count, fail_count


def add_sync_log(source, keyword, total_count, success_count, fail_count, status, error_msg=''):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO sync_log (source, keyword, total_count, success_count, fail_count, status, error_msg)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (source, keyword, total_count, success_count, fail_count, status, error_msg))
    conn.commit()
    conn.close()


def get_goods_list(keyword='', cid1=0, cid2=0, cid3=0, min_price=0, max_price=0,
                   min_commission_share=0, sort_by='updated_at', sort_order='desc',
                   page=1, page_size=20):
    conn = get_db()
    cursor = conn.cursor()

    where = []
    params = []

    if keyword:
        where.append('sku_name LIKE ?')
        params.append(f'%{keyword}%')
    if cid1:
        where.append('cid1 = ?')
        params.append(int(cid1))
    if cid2:
        where.append('cid2 = ?')
        params.append(int(cid2))
    if cid3:
        where.append('cid3 = ?')
        params.append(int(cid3))
    if min_price:
        where.append('lowest_coupon_price >= ?')
        params.append(min_price)
    if max_price:
        where.append('lowest_coupon_price <= ?')
        params.append(max_price)
    if min_commission_share:
        where.append('commission_share >= ?')
        params.append(min_commission_share)

    where_sql = ' AND '.join(where) if where else '1=1'

    if sort_by not in ['price', 'lowest_coupon_price', 'commission_share', 'commission',
                       'in_order_count_30_days', 'updated_at', 'created_at']:
        sort_by = 'updated_at'
    if sort_order not in ['asc', 'desc']:
        sort_order = 'desc'

    offset = (page - 1) * page_size

    cursor.execute(f'''
        SELECT * FROM goods WHERE {where_sql}
        ORDER BY {sort_by} {sort_order}
        LIMIT ? OFFSET ?
    ''', params + [page_size, offset])

    goods = [dict(row) for row in cursor.fetchall()]

    cursor.execute(f'SELECT COUNT(*) as total FROM goods WHERE {where_sql}', params)
    total = cursor.fetchone()['total']

    conn.close()
    return goods, total


def get_sync_logs(page=1, page_size=20):
    conn = get_db()
    cursor = conn.cursor()
    offset = (page - 1) * page_size
    cursor.execute('''
        SELECT * FROM sync_log ORDER BY created_at DESC LIMIT ? OFFSET ?
    ''', (page_size, offset))
    logs = [dict(row) for row in cursor.fetchall()]
    cursor.execute('SELECT COUNT(*) as total FROM sync_log')
    total = cursor.fetchone()['total']
    conn.close()
    return logs, total


def get_stats():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) as total FROM goods')
    total = cursor.fetchone()['total']
    cursor.execute('SELECT COUNT(DISTINCT cid3) as categories FROM goods')
    categories = cursor.fetchone()['categories']
    cursor.execute('SELECT COUNT(DISTINCT source) as sources FROM goods')
    sources = cursor.fetchone()['sources']
    cursor.execute('SELECT MAX(updated_at) as last_sync FROM goods')
    last_sync = cursor.fetchone()['last_sync']
    conn.close()
    return {
        'total': total,
        'categories': categories,
        'sources': sources,
        'last_sync': last_sync
    }
