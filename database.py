import sqlite3
import json
import os
import hashlib
import secrets

DB_PATH = os.path.join(os.path.dirname(__file__), 'goods.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.sha256((password + salt).encode('utf-8')).hexdigest()
    return salt, pwd_hash


def verify_password(password, salt, pwd_hash):
    _, computed_hash = hash_password(password, salt)
    return computed_hash == pwd_hash


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pids (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            pid TEXT UNIQUE NOT NULL,
            source TEXT DEFAULT 'huajuanyun',
            auth_id TEXT,
            status INTEGER DEFAULT 1,
            remark TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS goods_pid_commission (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT NOT NULL,
            pid_id INTEGER NOT NULL,
            pid_value TEXT NOT NULL,
            sku_name TEXT,
            price REAL,
            lowest_coupon_price REAL,
            commission REAL,
            commission_share REAL,
            coupon_commission REAL,
            plus_commission_share REAL,
            commission_start_time INTEGER,
            commission_end_time INTEGER,
            is_lock_commission INTEGER,
            query_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('CREATE INDEX IF NOT EXISTS idx_pids_pid ON pids(pid)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_goods_pid_commission_item_pid ON goods_pid_commission(item_id, pid_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_goods_pid_commission_pid ON goods_pid_commission(pid_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_goods_pid_commission_date ON goods_pid_commission(query_date)')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS goods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku_id TEXT,
            item_id TEXT UNIQUE,
            sku_name TEXT,
            spu_id TEXT,
            brand_code TEXT,
            brand_name TEXT,
            owner TEXT,
            cid1 INTEGER,
            cid1_name TEXT,
            cid2 INTEGER,
            cid2_name TEXT,
            cid3 INTEGER,
            cid3_name TEXT,
            price REAL,
            lowest_price REAL,
            lowest_price_type INTEGER,
            lowest_coupon_price REAL,
            commission REAL,
            commission_share REAL,
            coupon_commission REAL,
            plus_commission_share REAL,
            commission_start_time INTEGER,
            commission_end_time INTEGER,
            is_lock_commission INTEGER,
            good_comments_share REAL,
            comments INTEGER,
            in_order_count_30_days INTEGER,
            in_order_comm_30_days REAL,
            in_order_count_30_days_sku INTEGER,
            material_url TEXT,
            shop_id INTEGER,
            shop_name TEXT,
            shop_level REAL,
            shop_label TEXT,
            is_jd_sale INTEGER,
            is_hot INTEGER,
            is_oversea INTEGER,
            delivery_type INTEGER,
            is_pingou INTEGER,
            pingou_price REAL,
            image_list TEXT,
            white_image TEXT,
            coupon_list TEXT,
            elite_type TEXT,
            forbid_types TEXT,
            jx_flags TEXT,
            sku_tag_list TEXT,
            video_info TEXT,
            pin_gou_info TEXT,
            book_info TEXT,
            promotion_label_info TEXT,
            stock_state INTEGER,
            free_shipping INTEGER,
            is_seckill INTEGER,
            is_presale INTEGER,
            is_reserve INTEGER,
            bonus_id TEXT,
            area_price TEXT,
            is_global INTEGER,
            content_info TEXT,
            document_info TEXT,
            similar_goods TEXT,
            hot_words TEXT,
            search_position TEXT,
            source TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 添加 sku_id_second 字段（如果不存在）
    try:
        cursor.execute('ALTER TABLE goods ADD COLUMN sku_id_second TEXT')
    except:
        pass

    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sku_id ON goods(sku_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_item_id ON goods(item_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sku_id_second ON goods(sku_id_second)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cid3 ON goods(cid3)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_price ON goods(lowest_coupon_price)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_commission_share ON goods(commission_share)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_updated_at ON goods(updated_at)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_source ON goods(source)')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sync_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT,
            keyword TEXT,
            total_count INTEGER,
            success_count INTEGER,
            fail_count INTEGER,
            status TEXT,
            error_msg TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cid INTEGER UNIQUE NOT NULL,
            name TEXT NOT NULL,
            grade INTEGER NOT NULL,
            parent_id INTEGER DEFAULT 0,
            cid1 INTEGER,
            cid1_name TEXT,
            cid2 INTEGER,
            cid2_name TEXT,
            cid3 INTEGER,
            cid3_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_grade ON categories(grade)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_parent ON categories(parent_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_cid ON categories(cid)')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS category_sync_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cid3 INTEGER,
            cid3_name TEXT,
            total_count INTEGER,
            success_count INTEGER,
            fail_count INTEGER,
            status TEXT,
            error_msg TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 线报文文案表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promotion_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT,
            sku_id TEXT,
            sku_name TEXT,
            short_url TEXT,
            material_url TEXT,
            content TEXT,
            cover_image TEXT,
            status TEXT DEFAULT 'draft',
            creator_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_promotion_posts_item ON promotion_posts(item_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_promotion_posts_status ON promotion_posts(status)')

    # 线报文案-商品关联表（一个文案可关联多个商品）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promotion_post_goods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            item_id TEXT,
            sku_id TEXT,
            sku_name TEXT,
            short_url TEXT,
            material_url TEXT,
            sort_order INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_promotion_post_goods_post ON promotion_post_goods(post_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_promotion_post_goods_item ON promotion_post_goods(item_id)')

    cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_sessions_token ON user_sessions(token)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions(user_id)')

    cursor.execute("SELECT COUNT(*) as cnt FROM users WHERE username = 'admin'")
    admin_exists = cursor.fetchone()['cnt']
    if admin_exists == 0:
        default_pwd = 'admin123'
        salt, pwd_hash = hash_password(default_pwd)
        cursor.execute('''
            INSERT INTO users (username, password_hash, salt, role)
            VALUES (?, ?, ?, 'admin')
        ''', ('admin', pwd_hash, salt))
        print(f"默认管理员账户已创建: admin / {default_pwd}")

    conn.commit()
    conn.close()
    print("数据库初始化完成")


if __name__ == '__main__':
    init_db()
