# B站达人带货监控统计系统 - 设计规格

- **状态**: Draft
- **创建日期**: 2026-08-01
- **作者**: brainstorming 协作产出
- **目标读者**: 实施开发者
- **关联项目**: `/workspace` 京东联盟商品库系统

---

## 0. 背景与目标

### 0.1 需求来源

用户需要统计 B站目前带货达人数量、增量数量、历史带货内容统计、增量统计、达人的京东联盟账号（根据蓝链的落地链接解析），做达人的监控统计系统。

### 0.2 关键领域认知（影响设计的前提）

1. **B站没有官方"带货达人名单"接口**。"抓全部带货达人"在工程上是开放集合问题，只能靠持续发现。
2. **B站接口为野生 API**（前端 XHR 逆向），无官方授权。需 WBI 签名（`w_rid`/`wts`）+ Cookie 登录态（`SESSDATA`/`bili_jct`/`buvid3`）+ 风控应对。同 IP 5-8 次/分钟即触发 `-412`/`-352`。
3. **蓝链落地解析原理**：蓝链是 B站中转短链（`https://b23.tv/xxxxx`），经 302 跳到电商落地页。京东通常落到 `https://u.jd.com/xxxx` 再跳商品页，URL 带 `unionId`/`subUnionId`/`position`/`pid` 等参数。**`unionId` 即达人（或其所属联盟账号）的京东联盟推广位标识**，是"达人的京东联盟账号"数据的载体。`unionId` 通常在 `u.jd.com` 这一跳的 query 里，最终落地页可能丢掉，故解析需记录整条跳转链路。
4. **阿里云出口 IP 被 B站重点标记**，频控更严。需保守限流。
5. **合规边界**：野生接口无官方授权。控制在"合理使用、低频、不二次分发数据"范围内风险可控，不能做成对外公开服务。

### 0.3 已确认的关键决策

| 决策点 | 选择 | 备注 |
|---|---|---|
| 达人发现策略 | 种子广度爬取 + 滚动增量 | 放弃"全量"幻想，持续发现 |
| 发现入口 | 关键词搜索驱动 | 调 `/x/web-interface/wbi/search/type` |
| 落地页范围 | 每个达人自己的带货落地页（1对N） | 不做"自己名下 unionId 被盗用"维权追踪 |
| 规模与风控 | 轻量单机 | 沿用现有阿里云单机部署，进程内限流，不上队列/代理池 |
| 技术方案 | 方案 A：B站官方接口(WBI签名) + requests 跟链解析 | 与现有系统同栈 |
| "达人的京东联盟账号"定义 | 蓝链落地URL里的 `unionId` 参数 | 不反查到具体账号名（可选富化表预留） |
| 增量统计口径 | 以 `first_seen_at`（首次入库时间）为准 | 反映"我们何时发现"，区别于视频发布时间 `pubdate` |

### 0.4 不做的事（YAGNI）

- 不抓视频正文/弹幕/评论/标签/分P
- 不做实时推送（全靠刷新页面读库）
- 不做断点续传（重跑幂等即可）
- 不做自动登录续期（人工每月换 cookie）
- 不做对外公开服务
- 不上 MySQL/Redis/队列/代理池
- 不做评论区置顶/起飞卡片抓取（后续可扩展）
- 不做 unionId → 账号名自动反查（仅预留可选富化表）

---

## 1. 整体架构与模块划分

### 1.1 定位

作为现有京东联盟商品库系统（`/workspace`）的**新模块**叠加，不另起项目。复用：Flask app、登录鉴权（`login_required`/`admin_required`）、SQLite（`goods.db`）、scheduler、阿里云部署、`promotion_service.parse_jd_short_url` 的短链解析思路。

### 1.2 新增/改动文件

```
/workspace
├── bilibili_client.py        # 【新】WBI签名 + cookie池 + 限流 + 风控降级
├── bilibili_service.py       # 【新】业务服务层：达人/视频/蓝链CRUD与统计查询
├── bilibili_link_parser.py   # 【新】蓝链(b23.tv)→落地URL→联盟参数解析
├── bilibili_discovery.py     # 【新】发现引擎：关键词搜索→视频→达人→蓝链
├── scheduler.py              # 【改】加4个带货定时任务
├── app.py                    # 【改】加 /bilibili 路由组
├── database.py               # 【改】加8张带货表 init
├── config.py.example         # 【改】加 BILI_* 配置项
└── templates/
    └── bilibili.html         # 【新】带货监控看板页面
```

### 1.3 分层与数据流

```
前台看板 templates/bilibili.html (登录后访问)
  - 达人总览/增量趋势 / 视频带货内容 / unionId映射 / 告警
        │ /api/bilibili/* (JSON)
app.py 路由层 (复用 login_required/admin_required)
        │
bilibili_service.py  业务服务层
  - 达人/视频/蓝链 CRUD  - 增量统计  - 看板聚合查询
        │                       │
        │              bilibili_discovery.py  发现引擎
        │              关键词→搜视频→入库→提蓝链→解析落地
        │              - 滚动增量 - 失败重试 - 去重
        │                       │
        │              bilibili_link_parser.py
        │              b23.tv→302→落地 →unionId/pid
        │                       │
        │              bilibili_client.py  抓取地基
        │              WBI签名 - cookie池轮换 - 令牌桶限流 - 412/-352退避降级
        │                       │
SQLite (goods.db)
  新增8张表: bilibili_keywords / _ups / _videos / _promo_links /
            _union_id_map / _discovery_logs / _link_parse_logs / _daily_stats
```

### 1.4 关键设计取舍

- **单库不拆**：带货数据与现有商品库同存 `goods.db`，达人带到的京东商品可按 `item_id` 关联现有 `goods` 表。不引入 MySQL/Redis。
- **发现与监控分离**：`discovery` 找新达人/新视频；`monitor` 对已知达人做周期性增量跟踪。两者都是 scheduler 定时任务，串行不并发。
- **解析可重跑**：蓝链解析结果带 `parsed_at`，落地URL可能失效，支持周期性重解析标记 `link_status`。
- **不抓视频正文/弹幕/评论**，只取视频元信息 + 简介里的蓝链。
- **不做实时**：全量离线批跑，看板读库。无 WebSocket。

### 1.5 与现有模块的复用点

| 现有能力 | 复用方式 |
|---|---|
| `login_required`/`admin_required` | 看板与配置接口鉴权 |
| `scheduler.py` | 加 4 个定时任务 |
| `promotion_service.parse_jd_short_url` | 思路复用，新写 `bilibili_link_parser` 处理 b23.tv 多跳 |
| `goods` 表的 `item_id` | 达人带到的京东商品可反查商品库详情 |
| `pid_service` 的 PID 概念 | unionId 作为"达人侧 PID" |

---

## 2. 数据模型

沿用 SQLite，新表加 `bilibili_` 前缀。共 8 张表。

### 2.1 关键词表 `bilibili_keywords`

发现引擎的输入源。

```sql
CREATE TABLE IF NOT EXISTS bilibili_keywords (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword       TEXT UNIQUE NOT NULL,
    category      TEXT,
    priority      INTEGER DEFAULT 50,
    search_order  TEXT DEFAULT 'pubdate',  -- pubdate最新 / click综合
    enabled       INTEGER DEFAULT 1,
    last_searched_at TIMESTAMP,
    search_count  INTEGER DEFAULT 0,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_bili_keywords_enabled ON bilibili_keywords(enabled, priority DESC);
```

### 2.2 达人表 `bilibili_ups`

每个带货 UP 主一行。`mid` 全局唯一主键。

```sql
CREATE TABLE IF NOT EXISTS bilibili_ups (
    mid             TEXT PRIMARY KEY,
    name            TEXT,
    face            TEXT,
    sign            TEXT,
    level           INTEGER,
    fans            INTEGER,
    following       INTEGER,
    archive_count   INTEGER,
    is_vip          INTEGER DEFAULT 0,
    official_title  TEXT,
    monitor_status  TEXT DEFAULT 'discovered',  -- discovered/monitoring/paused/excluded
    monitor_priority INTEGER DEFAULT 50,
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 算增量核心字段
    last_video_at   TIMESTAMP,
    last_crawled_at TIMESTAMP,
    profile_updated_at TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_bili_ups_monitor ON bilibili_ups(monitor_status, monitor_priority DESC);
CREATE INDEX IF NOT EXISTS idx_bili_ups_first_seen ON bilibili_ups(first_seen_at);
```

### 2.3 视频表 `bilibili_videos`

每条带货视频一行。`bvid` 全局唯一主键。

```sql
CREATE TABLE IF NOT EXISTS bilibili_videos (
    bvid            TEXT PRIMARY KEY,
    aid             INTEGER,
    mid             TEXT NOT NULL,
    title           TEXT,
    desc_text       TEXT,
    pic             TEXT,
    duration        INTEGER,
    pubdate         INTEGER,
    pubdate_str     TEXT,
    tid             INTEGER,
    tname           TEXT,
    view            INTEGER,
    danmaku         INTEGER,
    reply           INTEGER,
    favorite        INTEGER,
    coin            INTEGER,
    share           INTEGER,
    like            INTEGER,
    has_promo_link  INTEGER DEFAULT 0,
    promo_link_count INTEGER DEFAULT 0,
    source_keyword  TEXT,
    discovered_via  TEXT,   -- search/up_space/manual
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    stats_updated_at TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (mid) REFERENCES bilibili_ups(mid)
);
CREATE INDEX IF NOT EXISTS idx_bili_videos_mid ON bilibili_videos(mid, pubdate DESC);
CREATE INDEX IF NOT EXISTS idx_bili_videos_pubdate ON bilibili_videos(pubdate);
CREATE INDEX IF NOT EXISTS idx_bili_videos_has_promo ON bilibili_videos(has_promo_link);
CREATE INDEX IF NOT EXISTS idx_bili_videos_first_seen ON bilibili_videos(first_seen_at);
```

### 2.4 蓝链与解析结果表 `bilibili_promo_links`

**核心表**。一条蓝链一行，"达人的京东联盟账号"数据载体。

```sql
CREATE TABLE IF NOT EXISTS bilibili_promo_links (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid            TEXT NOT NULL,
    mid             TEXT NOT NULL,
    raw_url         TEXT NOT NULL,
    link_text       TEXT,
    position        TEXT,   -- desc/comment_card/jump_card
    final_url       TEXT,
    platform        TEXT,   -- jd/taobao/pdd/dewu/youzan/other
    union_id        TEXT,
    sub_union_id    TEXT,
    pid             TEXT,
    position_tag    TEXT,
    custom_parameters TEXT,
    relation_id     TEXT,
    item_id         TEXT,
    item_url        TEXT,
    parse_status    TEXT DEFAULT 'pending',  -- pending/success/failed/redirect_loop
    parse_error     TEXT,
    link_status     TEXT DEFAULT 'unknown',  -- active/expired/blocked/unknown
    parsed_at       TIMESTAMP,
    reparsed_count  INTEGER DEFAULT 0,
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bvid) REFERENCES bilibili_videos(bvid)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_bili_links_unique ON bilibili_promo_links(bvid, raw_url);
CREATE INDEX IF NOT EXISTS idx_bili_links_bvid ON bilibili_promo_links(bvid);
CREATE INDEX IF NOT EXISTS idx_bili_links_mid ON bilibili_promo_links(mid);
CREATE INDEX IF NOT EXISTS idx_bili_links_union ON bilibili_promo_links(union_id);
CREATE INDEX IF NOT EXISTS idx_bili_links_platform ON bilibili_promo_links(platform);
CREATE INDEX IF NOT EXISTS idx_bili_links_parse_status ON bilibili_promo_links(parse_status);
CREATE INDEX IF NOT EXISTS idx_bili_links_item ON bilibili_promo_links(item_id);
CREATE INDEX IF NOT EXISTS idx_bili_links_first_seen ON bilibili_promo_links(first_seen_at);
```

### 2.5 unionId 归属表 `bilibili_union_id_map`（可选富化）

将 unionId 反查到具体京东联盟账号名（若京东联盟后台能查到或人工标注）。无此数据时表为空，不影响主流程。

```sql
CREATE TABLE IF NOT EXISTS bilibili_union_id_map (
    union_id        TEXT PRIMARY KEY,
    account_name    TEXT,
    owner_type      TEXT,   -- self/competitor/unknown
    remark          TEXT,
    confirmed_at    TIMESTAMP,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 2.6 调度与日志表

```sql
CREATE TABLE IF NOT EXISTS bilibili_discovery_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_type       TEXT NOT NULL,  -- keyword_search/up_monitor/reparse_links/risk_alert
    keyword         TEXT,
    mid             TEXT,
    status          TEXT,           -- running/success/failed/partial
    videos_found    INTEGER DEFAULT 0,
    new_videos      INTEGER DEFAULT 0,
    new_ups         INTEGER DEFAULT 0,
    new_links       INTEGER DEFAULT 0,
    error_msg       TEXT,
    duration_sec    INTEGER,
    started_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finished_at     TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_bili_disc_logs_type ON bilibili_discovery_logs(task_type, started_at DESC);

CREATE TABLE IF NOT EXISTS bilibili_link_parse_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    promo_link_id   INTEGER,
    raw_url         TEXT,
    redirect_chain  TEXT,   -- JSON: 跳转全过程URL列表
    final_url       TEXT,
    final_status    INTEGER,
    error_msg       TEXT,
    parsed_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (promo_link_id) REFERENCES bilibili_promo_links(id)
);
CREATE INDEX IF NOT EXISTS idx_bili_parse_logs_link ON bilibili_link_parse_logs(promo_link_id);

CREATE TABLE IF NOT EXISTS bilibili_daily_stats (
    stat_date       TEXT PRIMARY KEY,  -- YYYY-MM-DD
    total_ups       INTEGER,
    new_ups         INTEGER,
    total_videos    INTEGER,
    new_videos      INTEGER,
    total_links     INTEGER,
    new_links       INTEGER,
    total_union_ids INTEGER,
    new_union_ids   INTEGER,
    snapshot_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 2.7 去重与幂等约定

| 表 | 唯一键 | 插入策略 |
|---|---|---|
| `bilibili_ups` | `mid` | `INSERT OR IGNORE`，已存在则更新快照字段 |
| `bilibili_videos` | `bvid` | `INSERT OR IGNORE`，已存在则更新统计字段 |
| `bilibili_promo_links` | `(bvid, raw_url)` | UNIQUE 约束，重复蓝链不重复入库 |
| `bilibili_keywords` | `keyword` | `INSERT OR IGNORE` |
| `bilibili_daily_stats` | `stat_date` | `INSERT OR REPLACE` |
| `bilibili_union_id_map` | `union_id` | `INSERT OR REPLACE` |

### 2.8 刻意不存的字段

视频标签、弹幕、评论、UP主关系链、视频分P列表——与"带货监控统计"目标无关，需要时再加。

---

## 3. bilibili_client.py 抓取层

整个系统的地基。封装 WBI 签名、cookie 池、限流、风控降级四件事，对上层只暴露业务方法。

### 3.1 配置项（追加到 `config.py.example`）

```python
# ===== B站带货监控配置 =====
BILI_COOKIE_POOL = ""           # 多账号: "sess|jct|buvid3, sess2|jct2|buvid3_2"
BILI_QPM = 5                    # 令牌桶每分钟请求数，云服务器建议≤6
BILI_REQUEST_TIMEOUT = 15
BILI_BACKOFF_BASE = 60          # 风控退避基础值(秒)
BILI_BACKOFF_MAX = 1800         # 最长暂停30分钟
BILI_COOKIE_FAIL_THRESHOLD = 3  # 连续失败阈值
BILI_WBI_KEY_TTL = 1800         # WBI密钥缓存(秒)
BILI_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
BILI_LINK_PARSE_QPS = 3
BILI_LINK_MAX_REDIRECTS = 8
BILI_LINK_REDIRECT_TIMEOUT = 8
BILI_DISCOVER_KEYWORDS_PER_RUN = 20
BILI_DISCOVER_PAGES_PER_KEYWORD = 5
BILI_MONITOR_UPS_PER_RUN = 30
BILI_MONITOR_PAGES_PER_UP = 10
BILI_REPARSE_LINKS_PER_RUN = 500
BILI_REPARSE_DAYS_OLD = 30
BILI_MONITOR_MIN_FANS = 1000
BILI_MONITOR_MAX_UPS = 500
```

### 3.2 模块结构

```python
# bilibili_client.py
import time, hashlib, urllib.parse, threading, requests
from datetime import datetime

class BiliCookie:
    """单个cookie凭证: 失效计数+自愈"""
    def __init__(self, sessdata, bili_jct, buvid3): ...
    @property
    def cookie_str(self): ...
    def is_available(self): ...   # 禁用1小时后自动恢复

class TokenBucket:
    """令牌桶限流器(线程安全)"""
    def __init__(self, qpm): ...
    def acquire(self, timeout=60): ...

# WBI签名重排表(固定,来自B站前端JS)
MIXIN_KEY_ENC_TAB = [46,47,18,2,53,8,...]  # 64个整数

class BiliWbiSigner:
    """WBI签名器: 缓存img_key/sub_key, 生成w_rid"""
    def __init__(self, http_getter, ttl=1800): ...
    def _get_mixin_key(self, img_key, sub_key): ...   # 重排取前32位
    def _refresh_keys(self): ...                       # 调 /x/web-interface/nav
    def sign(self, params: dict) -> dict: ...          # 加 wts + w_rid

class BiliClient:
    """B站客户端: 统一封装签名/cookie/限流/降级"""
    BASE = "https://api.bilibili.com"
    RISK_CODES = {-412, -352, -799}
    RISK_HTTP = {412, 403}
    def __init__(self, config): ...
    def _load_cookies(self, pool_str): ...
    def _next_cookie(self): ...      # 轮换+失效过滤
    def _raw_get(self, path, params, need_sign, cookie): ...  # 核心: 限流+签名+风控降级
    def _on_risk(self, cookie, http_status, code): ...        # cookie计错+全局退避
    # 业务方法
    def search_videos(self, keyword, page, page_size, order): ...   # /x/web-interface/wbi/search/type
    def get_video_info(self, bvid): ...                              # /x/web-interface/view
    def get_up_info(self, mid): ...                                  # /x/space/wbi/acc/info
    def get_up_videos(self, mid, page, page_size): ...              # /x/space/wbi/arc/search

class BiliApiError(Exception):
    """业务错误,可继续"""
class BiliRiskError(Exception):
    """风控触发,上层应暂停任务"""
```

### 3.3 关键设计点

| 关注点 | 处理 |
|---|---|
| WBI 签名 | `BiliWbiSigner` 单独类，`img_key/sub_key` 缓存 30 分钟，线程安全；只对 `wbi/` 路径接口签名 |
| cookie 池 | `BiliCookie` 轮换 + 失效自愈（禁用1小时后自动恢复）；连续失败 3 次标记失效；匿名降级 |
| 限流 | `TokenBucket` 令牌桶，默认 5 QPM，全局共享，线程安全；额外 1.5-3.5s 随机抖动 |
| 风控降级 | `BiliRiskError` 区分普通 API 错误；触发后全局冷却（指数退避 60s→120s→...→30min） |
| 请求头 | 强制 `Referer: bilibili.com` + `Origin` + 真实浏览器 UA |
| 错误分类 | `BiliApiError`（可继续）/ `BiliRiskError`（需暂停）——上层据此决定重试还是中止 |
| 依赖注入 | `BiliWbiSigner` 注入 `_raw_get`，避免循环依赖 |

### 3.4 单例初始化

`config.py` 的 `init_clients()` 里加 `bili_client = BiliClient(_BiliConfigProxy())`。`app.py` 已有 `config.init_clients()`，自动生效。`bili_client` 全局单例，scheduler 和路由共用。

### 3.5 风控告警

风控触发时写一条 `bilibili_discovery_logs`（task_type=`risk_alert`），看板首页置顶展示最近告警。不上邮件/钉钉。

---

## 4. 发现与调度引擎

`bilibili_discovery.py` 是发现新达人/新视频的业务引擎，`scheduler.py` 是定时调度入口。

### 4.1 三类任务

| 任务 | 入口函数 | 触发方式 | 作用 |
|---|---|---|---|
| 关键词搜索发现 | `discover_by_keyword(client, keyword_row)` | 定时(每日) + 看板手动 | 主发现入口 |
| 达人视频监控 | `monitor_up(client, mid)` | 定时(每日) + 看板手动 | 对已知达人拉最新视频 |
| 蓝链重解析 | `reparse_stale_links(days_old, limit)` | 定时(每周) + 看板手动 | 重解析过期蓝链更新有效性 |

### 4.2 关键词搜索发现流程

```python
def discover_by_keyword(client: BiliClient, keyword_row: dict):
    """主发现流程: 翻页搜索→取详情→入库→提蓝链"""
    # 1. 翻页搜索视频(最多5页×20=100条)
    for page in range(1, max_pages + 1):
        result = client.search_videos(keyword, page, ...)
        videos = result.get("result", [])
        if not videos: break
        for v in videos:
            if get_existing_bvids([v["bvid"]]): continue  # 去重
            # 2. 取视频详情(简介在这里)
            detail = client.get_video_info(v["bvid"])   # BiliRiskError→中止整批
            # 3. 入库视频+达人
            save_up(detail["owner"]); save_video(detail, keyword)
            # 4. 提取并解析蓝链
            _extract_and_parse_links(bvid, mid, detail.get("desc",""))
        if len(videos) < 20: break
```

### 4.3 达人视频监控流程

```python
def monitor_up(client: BiliClient, mid: str):
    """增量策略: 只拉 pubdate > last_video_at 的视频"""
    last_video_at = up.get("last_video_at")
    for page in range(1, 11):
        result = client.get_up_videos(mid, page, page_size=30)
        stop = False
        for v in vlist:
            if last_video_at and v["created"] <= last_video_at.timestamp():
                stop = True; break   # 增量停止(用break非return,保留touch_up_crawled)
            detail = client.get_video_info(v["bvid"])
            save_video(detail, discovered_via="up_space")
            _extract_and_parse_links(...)
        if stop or len(vlist) < 30: break
    touch_up_crawled(mid)  # 更新 last_crawled_at
```

### 4.4 蓝链重解析

```python
def reparse_stale_links(days_old=30, limit=500):
    """重解析N天前的蓝链,不消耗B站额度(独立requests)"""
    stale = get_stale_links(days_old, limit)
    for link_row in stale:
        result = parse_promo_link(link_row["raw_url"])  # 第5节
        update_promo_link_parse(link_row["id"], result)
```

### 4.5 蓝链提取（简介正则）

```python
BLUE_LINK_PATTERNS = [
    re.compile(r'https?://b23\.tv/[A-Za-z0-9]+'),
    re.compile(r'https?://(?:www\.)?bilibili\.com/opus/\d+'),
    re.compile(r'https?://u\.jd\.com/\S+'),         # 京东直链
    re.compile(r'https?://s\.click\.taobao\.com/\S+'),
]

def _extract_and_parse_links(bvid, mid, desc_text):
    """从简介提取蓝链并解析落地"""
    found = set()
    for pat in BLUE_LINK_PATTERNS:
        found.update(pat.findall(desc_text))
    if not found:
        mark_video_no_promo(bvid); return 0
    new_count = 0
    for raw_url in found:
        result = parse_promo_link(raw_url)   # 第5节
        saved = save_promo_link(bvid, mid, raw_url, link_text, "desc", result)
        if saved: new_count += 1
    mark_video_has_promo(bvid, new_count)
    return new_count
```

### 4.6 调度器改造（scheduler.py）

```python
def _job_discover_keywords():
    """每日02:00关键词发现(分批跑)"""
    keywords = get_enabled_keywords(limit=BILI_DISCOVER_KEYWORDS_PER_RUN)
    for kw in keywords:
        try: discover_by_keyword(client, kw)
        except: break   # 风控触发即整批停,等下个周期

def _job_monitor_ups():
    """每日04:00达人监控(优先级高优先)"""
    ups = get_ups_to_monitor(limit=BILI_MONITOR_UPS_PER_RUN)
    for up in ups:
        try: monitor_up(client, up["mid"])
        except: break

def _job_reparse_links():
    """每周一06:00蓝链重解析"""
    reparse_stale_links(BILI_REPARSE_DAYS_OLD, BILI_REPARSE_LINKS_PER_RUN)

def _job_daily_snapshot():
    """每日23:50统计快照"""
    snapshot_daily_stats()

# 调度注册
schedule.every().day.at("02:00").do(_run_in_thread, _job_discover_keywords)
schedule.every().day.at("04:00").do(_run_in_thread, _job_monitor_ups)
schedule.every().monday.at("06:00").do(_run_in_thread, _job_reparse_links)
schedule.every().day.at("23:50").do(_run_in_thread, _job_daily_snapshot)
```

### 4.7 调度时间窗

| 时间 | 任务 | 说明 |
|---|---|---|
| 02:00 | 关键词发现 | 凌晨B站流量低；20关键词×5页×~3s≈30min |
| 04:00 | 达人监控 | 错开发现任务；30达人×~10视频×3s≈15min |
| 06:00 周一 | 蓝链重解析 | 周度即可，不消耗B站额度 |
| 23:50 | 每日快照 | 收盘统计 |

**约束**：任务串行不并发（B站风控按IP计）；单次任务有 `limit`（避免一次跑太久）；风控触发即 `break` 整批等下个周期。

### 4.8 看板手动触发

异步起线程跑，立即返回：

```python
@app.route("/api/bilibili/discover/run", methods=["POST"])
@login_required
def bili_discover_run():
    keyword = request.json.get("keyword")
    kw_row = get_or_create_keyword(keyword)
    threading.Thread(target=discover_by_keyword,
                     args=(config.bili_client, kw_row), daemon=True).start()
    return jsonify({"code":0,"msg":"已开始发现"})
```

### 4.9 失败与恢复

- 任务中断→日志记 `partial`/`failed`，下次调度从列表继续，**不记断点续传**（重跑幂等）
- BiliClient 全局冷却期间所有任务自动 sleep
- scheduler 挂掉→systemd `Restart=always` 自动拉起

---

## 5. bilibili_link_parser.py 蓝链解析

把蓝链短链 follow 完所有 302，拿最终落地 URL，提取联盟参数。

### 5.1 解析链路

```
https://b23.tv/abc123 → 302 → https://u.jd.com/xyz?unionId=xxx → 302 → https://item.jd.com/100012345.html
                                                              └─ unionId 在这一跳的 query 里
```

**关键**：`unionId` 通常在 `u.jd.com` 这一跳，最终落地页可能丢掉。所以每跳 URL 都要记录，不能只看最后一跳。

### 5.2 模块结构

```python
# bilibili_link_parser.py
_PARSER_SESSION = requests.Session()  # 独立,不走BiliClient
MAX_REDIRECTS = 8
REDIRECT_TIMEOUT = 8
LINK_PARSE_QPS = 3

def parse_promo_link(raw_url: str) -> dict:
    """返回结构化结果"""
    _wait_rate_limit()
    try:
        chain = _follow_redirects(raw_url)        # 手动跟302,记录每跳
    except _RedirectLoopError as e:
        return _build_result(..., parse_status="redirect_loop")
    except requests.RequestException as e:
        return _build_result(..., parse_status="failed")
    params = _extract_params(chain)               # 遍历整条链提取
    params["final_url"] = chain[-1]
    params["redirect_chain"] = chain
    params["parse_status"] = "success"
    return params

def _follow_redirects(start_url) -> list[str]:
    """allow_redirects=False 手动跟,死循环检测"""
    chain = [start_url]; seen = {start_url}
    for _ in range(MAX_REDIRECTS):
        resp = _PARSER_SESSION.get(current, allow_redirects=False, stream=True, timeout=...)
        if resp.status_code in (301,302,303,307,308):
            location = resp.headers.get("Location")
            if location in seen: raise _RedirectLoopError(...)
            seen.add(location); chain.append(location)
        else: break
    return chain

def _extract_params(chain) -> dict:
    """平台识别(按域名) + 参数提取(后跳不覆盖前跳已找到值)"""
    # 京东: unionId/subUnionId/pid/position/custom_parameters
    # 淘宝: relationId/id
    # 京东商品id: 从最终URL path正则 /(\d{6,})\.html
```

### 5.3 关键设计点

| 关注点 | 处理 |
|---|---|
| 不消耗 B站额度 | 独立 `requests.Session`，与 `BiliClient` 完全隔离 |
| 手动 follow 302 | `allow_redirects=False` + 逐跳记录，保证 `u.jd.com` 的 query 不丢 |
| 死循环检测 | `seen` 集合 + `MAX_REDIRECTS=8` |
| `stream=True` | 中间跳只取 header 不下载 body |
| 独立限流 3 QPS | 电商侧也有风控 |
| 参数提取策略 | "后跳不覆盖前跳已找到的值"——`unionId` 在中间跳 |
| 平台识别 | 按域名匹配，京东优先 |
| 失败兜底 | 中间跳失败也保留已有链路标 `failed`；不抛异常打断批处理 |

### 5.4 边界情况

| 场景 | 处理 |
|---|---|
| 蓝链已失效（b23.tv 404） | `parse_status=failed`，仍入库 |
| 京东商品下架 | `link_status=expired`，`final_url` 记活动页 |
| 非电商落地 | `platform=other`，不提取联盟参数 |
| 多蓝链同 unionId | 正常入库多条，靠 `union_id` 索引聚合 |
| unionId 为空 | `union_id=None`，仍记录其他信息 |
| 跳转过深（>8） | 截断，标 `redirect_loop` |

---

## 6. 增量统计与看板

### 6.1 统计口径

| 指标 | 定义 |
|---|---|
| 累计达人 | `bilibili_ups` 总行数 |
| 当日新增达人 | `first_seen_at` 落在当日的行数 |
| 累计带货视频 | `has_promo_link=1` 的视频数 |
| 当日新增带货视频 | 视频 `first_seen_at` 当日 且 `has_promo_link=1` |
| 累计蓝链 | `bilibili_promo_links` 总行数 |
| 当日新增蓝链 | `first_seen_at` 当日 |
| 增量统计 | 各维度当日新增 vs 昨日/上周环比（`bilibili_daily_stats`） |
| 达人京东联盟账号 | 达人→unionId 映射，1达人可多unionId |

**约定**：所有"增量"以 `first_seen_at`（首次入库时间）为准，反映"我们何时发现"，区别于视频发布时间 `pubdate`。看板会区分这两个维度。

### 6.2 每日快照 `snapshot_daily_stats()`

每日 23:50 跑，把当日各维度累计/新增数写入 `bilibili_daily_stats`，包括：`total_ups`/`new_ups`/`total_videos`/`new_videos`/`total_links`/`new_links`/`total_union_ids`/`new_union_ids`。

`new_union_ids` 计算：当日出现的 unionId 中，之前没出现过的（NOT IN 子查询）。

### 6.3 看板聚合查询接口

`bilibili_service.py` 提供：

| 函数 | 用途 |
|---|---|
| `get_overview_stats()` | 顶部数字卡片：累计数 + 今日新增 + 昨日环比 |
| `get_trend(days=30)` | 趋势图：最近N天累计/新增曲线 |
| `get_ups_list(keyword, has_union_only, sort_by, ...)` | 达人列表（含聚合带货数/unionId数） |
| `get_up_union_ids(mid)` | ★单个达人的所有 unionId 映射（含富化账号名） |
| `get_union_id_ups(union_id, page)` | ★反查：某 unionId 被多少达人使用 |
| `get_videos_list(keyword, has_promo_only, mid, ...)` | 带货视频列表 |
| `get_discovery_logs(task_type, ...)` | 任务日志 |
| `get_recent_risk_alerts(limit)` | 最近风控告警（看板置顶） |

### 6.4 路由层（app.py 追加）

所有接口走 `@login_required`，关键词管理走 `@admin_required`：

```
/bilibili                          看板页面
/api/bilibili/overview             总览统计
/api/bilibili/trend                趋势图
/api/bilibili/risk-alerts          风控告警
/api/bilibili/ups                  达人列表
/api/bilibili/ups/<mid>/union-ids  达人的unionId映射 ★
/api/bilibili/union-ids/<uid>/ups  unionId反查达人 ★
/api/bilibili/ups/<mid>/toggle-monitor  切换监控状态
/api/bilibili/videos               带货视频列表
/api/bilibili/videos/<bvid>        视频详情+蓝链
/api/bilibili/keywords [GET/POST]  关键词管理
/api/bilibili/keywords/<id> [PUT/DELETE]
/api/bilibili/discover/run [POST] 手动触发发现
/api/bilibili/monitor/run [POST]  手动触发监控
/api/bilibili/logs                 任务日志
```

### 6.5 看板页面（templates/bilibili.html）

复用现有页面风格（参考 `library.html`/`promotion.html`）。单页应用，Tab 切换：

1. **顶部**：4 个数字卡片（累计达人/带货视频/蓝链总数/unionId数）+ 今日新增+环比；风控告警置顶
2. **趋势图**：近 30 天累计/新增曲线
3. **5 个 Tab**：
   - 达人列表（筛选+排序+详情入口）
   - 带货视频（点详情看蓝链解析）
   - unionId映射（★核心：输入unionId反查达人）
   - 关键词管理（增删改+启用/禁用+优先级）
   - 任务日志（发现/监控/重解析/风控告警）

### 6.6 达人详情

展示：达人基本信息 + 所有 unionId 映射（蓝链数/最早最近发现/商品数）+ 最近带货视频 + 操作（立即监控/暂停/排除）。

### 6.7 查询性能

- 趋势图：读 `bilibili_daily_stats`，O(30)，毫秒级
- 达人列表聚合：子查询而非 JOIN 聚合，`mid`/`union_id`/`first_seen_at` 都有索引
- unionId 反查：`union_id` 索引 + `GROUP BY mid`，万级蓝链下 <100ms
- 数据量到百万级再考虑 `(union_id, mid)` 复合索引

---

## 7. 配置与部署

### 7.1 文件改动清单

| 文件 | 操作 | 改动量 |
|---|---|---|
| `bilibili_client.py` | 新建 | ~250行 |
| `bilibili_link_parser.py` | 新建 | ~180行 |
| `bilibili_service.py` | 新建 | ~400行 |
| `bilibili_discovery.py` | 新建 | ~300行 |
| `templates/bilibili.html` | 新建 | ~600行 |
| `database.py` | 改 | +8张表 init (~150行) |
| `config.py.example` | 改 | +配置项 (~40行) |
| `app.py` | 改 | +路由组 (~150行) |
| `scheduler.py` | 改 | +4个定时任务 (~60行) |
| `requirements.txt` | 改 | 无新增 |

### 7.2 数据库迁移

`init_db()` 用 `CREATE TABLE IF NOT EXISTS`，对现有库无破坏。新增表自动建，现有表不动。**无需迁移脚本**，重启服务即生效。`bilibili_promo_links` 的 `(bvid, raw_url)` UNIQUE 索引用 `CREATE UNIQUE INDEX IF NOT EXISTS`。

### 7.3 部署步骤

```bash
cd /www/wwwroot/jd_goods
# 1. 上传新文件 + 修改文件
# 2. 编辑 config.py 填入 BILI_COOKIE_POOL
# 3. 重启服务(自动建新表)
systemctl restart jd-goods
systemctl restart jd-goods-scheduler
# 4. 验证
#    访问 http://118.178.254.79:5000/bilibili (登录后)
#    journalctl -u jd-goods-scheduler -f | grep bili
```

### 7.4 首次启动初始化

```bash
# 1. 添加种子关键词
sqlite3 goods.db << 'EOF'
INSERT OR IGNORE INTO bilibili_keywords (keyword, category, priority) VALUES
('数码好物推荐','数码',80),('开箱测评','数码',75),('开学季好物','校园',70),
('美妆好物','美妆',70),('桌面搭子','数码',65),('平价好物','综合',60);
EOF
# 2. 手动触发发现(看板按钮或curl)
# 3. 等待凌晨2点自动跑
```

### 7.5 systemd 服务

现有 `jd-goods.service`（gunicorn）+ `jd-goods-scheduler.service`（python scheduler.py）已覆盖，无需新增 unit。

### 7.6 运维监控

| 监控点 | 方式 |
|---|---|
| 服务存活 | `systemctl status` |
| 抓取日志 | `journalctl -u jd-goods-scheduler -f \| grep bili` |
| 风控告警 | 看板首页置顶 |
| cookie 健康度 | 看板任务日志 `risk_alert` |
| 数据增长 | 看板数字卡片 + 趋势图 |
| 数据库大小 | `ls -lh goods.db` |

### 7.7 cookie 续期

`SESSDATA` 约 30 天失效。失效后 `BiliCookie.disabled=True`，看板持续告警。**需人工每月更新一次**：浏览器登录B站→复制三个值→改 `config.py`→重启 scheduler。不做自动登录续期。

### 7.8 风险与应对

| 风险 | 应对 |
|---|---|
| B站改 WBI 算法 | `BiliWbiSigner` 独立封装，改一处；监控 `code:-352` 告警 |
| B站改接口路径 | 接口路径集中在 `BiliClient` 业务方法 |
| 阿里云IP被封 | 降 QPM 到 3；必要时换住宅代理（架构已留注入口） |
| 蓝链跳转链路变化 | `bilibili_link_parser` 独立模块，正则集中维护 |
| cookie 频繁失效 | 加 cookie 数量；看板告警及时换 |
| 数据量膨胀 | SQLite 百万级无压力；定期清理 `bilibili_link_parse_logs`（保留最近90天） |

### 7.9 后续可扩展（不在本期）

- 评论区置顶商品链接抓取
- 视频起飞卡片抓取
- unionId → 京东联盟账号名富化（接京东联盟/花卷云后台）
- 多机分布式抓取（代理池+多IP）
- 钉钉/企业微信告警推送

---

## 8. 验收标准

### 8.1 功能验收

1. **数据库**：重启服务后 `goods.db` 自动建出 8 张 `bilibili_*` 表，索引齐全
2. **配置**：`config.py.example` 含全部 `BILI_*` 配置项，留空可匿名跑部分接口
3. **抓取层**：`bilibili_client.py` 能成功调通 `search_videos`/`get_video_info`/`get_up_info`/`get_up_videos` 四个接口（需有效cookie）
4. **解析层**：`bilibili_link_parser.py` 给定一个 `b23.tv` 蓝链，能 follow 完跳转，正确提取 `union_id`（京东）或 `relation_id`（淘宝）
5. **发现引擎**：手动触发关键词发现，能入库达人+视频+蓝链，`bilibili_discovery_logs` 有成功记录
6. **监控引擎**：手动触发达人监控，能拉到该达人新视频
7. **重解析**：手动触发重解析，能更新 `link_status`
8. **统计**：`snapshot_daily_stats` 跑完后 `bilibili_daily_stats` 有当日记录
9. **看板**：
   - `/bilibili` 页面登录后可访问
   - 4 个数字卡片正确显示累计+今日新增
   - 趋势图能画出来
   - 达人列表能分页+筛选+排序
   - 达人详情能看到其所有 unionId
   - unionId 反查能列出使用该 unionId 的所有达人
   - 关键词管理能增删改
   - 任务日志能看
   - 风控告警能置顶展示
10. **调度**：scheduler 重启后 4 个定时任务注册成功（`schedule` 日志可见）

### 8.2 非功能验收

1. **风控**：触发 `-412`/`-352` 时自动退避，不雪崩；cookie 失效自动禁用
2. **幂等**：重复跑同一关键词/达人不会产生重复数据
3. **不破坏现有功能**：现有商品库/PID/线报/用户管理模块全部正常
4. **单库**：所有新表在 `goods.db`，不引入新数据库
5. **依赖**：`requirements.txt` 无新增（requests/flask 已有）

### 8.3 不验收的（明确排除）

- 不验收"抓到全部B站带货达人"（开放集合，无意义）
- 不验收实时性（离线批跑）
- 不验收自动登录续期
- 不验收评论区/起飞卡片抓取
- 不验收多平台参数提取完整性（京东完整，其他仅记 platform）

---

## 9. 实施顺序建议

1. `database.py` 加表 + `config.py.example` 加配置（地基）
2. `bilibili_client.py`（抓取地基，先调通一个接口）
3. `bilibili_link_parser.py`（解析层，可独立测试）
4. `bilibili_service.py` 的 CRUD 部分
5. `bilibili_discovery.py`（发现引擎，串起 1-4）
6. `scheduler.py` 加定时任务
7. `bilibili_service.py` 的统计查询部分
8. `app.py` 加路由
9. `templates/bilibili.html`（看板，最后做）
10. 端到端联调 + 首次启动初始化

每步可独立测试，避免大爆炸式集成。
