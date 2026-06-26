import json
import time
import threading
import schedule
from jd_client import JDJuTuanClient
from huajuanyun_client import HuajuanYunClient
from goods_service import save_goods_list, add_sync_log
from database import init_db

JD_APP_KEY = "a7983258ccd8cab6a4c68b1986029c8a"
JD_APP_SECRET = "a09a688744e541c0a30c6864dce0606a"

HUANJUANYUN_APP_KEY = 78112401
HUANJUANYUN_APP_SECRET = "83b5e4d5d4e75234772510a1f22b4a54"
HUANJUANYUN_AUTH_ID = "2033957566"

jd_client = JDJuTuanClient(JD_APP_KEY, JD_APP_SECRET)
hjy_client = HuajuanYunClient(HUANJUANYUN_APP_KEY, HUANJUANYUN_APP_SECRET)

SYNC_TASKS = [
    {"source": "jd", "keyword": "女装", "max_pages": 5, "pid": ""},
    {"source": "jd", "keyword": "手机", "max_pages": 5, "pid": ""},
    {"source": "jd", "keyword": "家电", "max_pages": 5, "pid": ""},
    {"source": "jd", "keyword": "食品", "max_pages": 5, "pid": ""},
    {"source": "jd", "keyword": "美妆", "max_pages": 5, "pid": ""},
    {"source": "huajuanyun", "keyword": "女装", "max_pages": 5, "pid": ""},
    {"source": "huajuanyun", "keyword": "手机", "max_pages": 5, "pid": ""},
]


def sync_task(task):
    source = task["source"]
    keyword = task["keyword"]
    max_pages = task.get("max_pages", 10)
    pid = task.get("pid", "")
    page_size = 30

    total_count = 0
    success_count = 0
    fail_count = 0

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 开始同步 - 来源:{source} 关键词:{keyword}")

    try:
        for page in range(1, max_pages + 1):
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
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 同步完成 - 总数:{total_count} 成功:{success_count} 失败:{fail_count}")
    except Exception as e:
        add_sync_log(source, keyword, total_count, success_count, fail_count, "failed", str(e))
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 同步失败 - {e}")


def run_all_tasks():
    print(f"\n{'=' * 60}")
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 开始执行定时同步任务")
    print(f"{'=' * 60}")
    for task in SYNC_TASKS:
        sync_task(task)
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 全部同步任务完成\n")


def run_scheduler():
    init_db()

    schedule.every(2).hours.do(run_all_tasks)

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 定时同步任务已启动")
    print(f"  - 同步频率: 每2小时")
    print(f"  - 任务数量: {len(SYNC_TASKS)}")
    print(f"  - 下次执行: {schedule.next_run()}")
    print()

    while True:
        schedule.run_pending()
        time.sleep(60)


def start_scheduler_thread():
    thread = threading.Thread(target=run_scheduler, daemon=True)
    thread.start()


if __name__ == "__main__":
    init_db()
    print("=" * 60)
    print("  商品库定时同步服务")
    print("=" * 60)
    print()
    print("1. 立即执行一次同步")
    print("2. 启动定时同步（每2小时）")
    print()
    choice = input("请选择 (1/2): ").strip()

    if choice == "1":
        run_all_tasks()
    elif choice == "2":
        run_scheduler()
    else:
        print("无效选择")
