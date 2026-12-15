#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
store_scrape.py — App Store 中国区公开信息采集（幂等、可增量、可复现）

纪律：
  * 只访问公开页面（iTunes 公开搜索接口 + 公开商品页 + App 自行公开的隐私政策页）
  * 不登录、不绕过风控、不下载 App 包体
  * 请求间隔 >= 2s，失败重试 2 次，最终失败写 failed 记录，不静默跳过
  * 幂等：已存在且非 --force 的产物不重下

用法：
  python crawler/store_scrape.py search            # 关键词检索，产出 pool.json + screening.jsonl
  python crawler/store_scrape.py frame             # 分层抽样，产出 sample_frame.json
  python crawler/store_scrape.py pages             # 抓取入样应用详情 + 隐私政策 + 两个哈希
  python crawler/store_scrape.py shots             # Playwright 截商店页（公开页面）
  python crawler/store_scrape.py all               # search -> frame -> pages
"""
import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
SEARCH_RAW = os.path.join(RAW, "search")
PAGES = os.path.join(RAW, "pages")
for d in (RAW, SEARCH_RAW, PAGES):
    os.makedirs(d, exist_ok=True)

CST = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")
SLEEP = 2.0
SEED = 20261213

KEYWORDS = ["AI 陪伴", "AI 聊天", "虚拟男友", "虚拟女友", "AI 角色", "AI 心理咨询", "陪伴机器人",
            "AI 陪聊", "虚拟恋人", "AI 女友", "AI 男友", "情感陪伴", "AI 角色扮演", "聊天机器人", "树洞",
            "AI伴侣", "AI恋人", "AI虚拟恋人", "AI角色聊天", "语C", "AI剧情", "AI对话",
            "智能体", "AI聊天机器人", "AI虚拟人", "二次元AI", "AI朋友", "AI陪伴聊天"]

# 四要件粗筛：必须同时出现「AI/人工智能/智能体/大模型」与「陪伴/角色/恋人…」语义
INCLUDE_WORDS = ["陪伴", "伴侣", "恋人", "男友", "女友", "角色", "聊天", "倾诉", "情感",
                 "树洞", "虚拟人", "拟人", "陪聊", "心灵", "心理", "对话伙伴", "AI朋友", "ai朋友",
                 "虚拟恋人", "虚拟男友", "虚拟女友", "角色扮演", "语C", "oc"]
AI_WORDS = ["AI", "ai", "人工智能", "智能体", "大模型", "GPT", "虚拟人", "数字人", "算法生成", "生成式"]
EXCLUDE_WORDS = ["智能客服", "客服系统", "企业服务", "办公", "会议", "翻译", "输入法",
                 "写作", "题库", "课程", "单词", "考研", "编程", "代码", "浏览器", "清扫",
                 "杀毒", "省电", "walkie", "对讲", "真人视频", "真人语音", "陪玩", "开黑",
                 "相亲", "婚恋", "同城约会", "直播", "记账", "星座", "塔罗", "运势", "漫剧", "短剧"]


def now_iso():
    return datetime.now(CST).isoformat(timespec="seconds")


def normalize(text: str) -> str:
    """全项目统一规范化：NFKC -> 去行首尾空白 -> 连续空白压一个空格 -> 去空行"""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def http_get(url: str, tries: int = 3, timeout: int = 25) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/json,*/*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            time.sleep(SLEEP)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(SLEEP * (i + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def get_json(url: str):
    return json.loads(http_get(url).decode("utf-8", "replace"))


def get_text(url: str) -> str:
    return http_get(url).decode("utf-8", "replace")


# ---------------------------------------------------------------- search
def cmd_search(force=False):
    pool = {}
    log = {"ts": now_iso(), "step": "search", "keywords": {}, "failed": []}
    for kw in KEYWORDS:
        safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", kw)
        fp = os.path.join(SEARCH_RAW, f"{safe}.json")
        if os.path.exists(fp) and not force:
            payload = json.load(open(fp, encoding="utf-8"))
        else:
            q = urllib.parse.urlencode({"term": kw, "country": "cn",
                                        "entity": "software", "limit": 50})
            try:
                payload = get_json("https://itunes.apple.com/search?" + q)
                json.dump(payload, open(fp, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            except Exception as e:  # noqa: BLE001
                log["failed"].append({"keyword": kw, "error": str(e)})
                print(f"[search] FAILED {kw}: {e}")
                continue
        results = payload.get("results", [])
        log["keywords"][kw] = len(results)
        for rank, r in enumerate(results, 1):
            tid = r.get("trackId")
            if not tid:
                continue
            app_id = f"ios{tid}"
            if app_id not in pool:
                pool[app_id] = dict(r, keywords=[])
                pool[app_id]["first_rank"] = rank
            pool[app_id]["keywords"].append(kw)
        print(f"[search] {kw}: {len(results)} results, pool={len(pool)}")

    json.dump(pool, open(os.path.join(RAW, "pool.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    log["pool_size"] = len(pool)
    append_log(log)
    return pool


def append_log(obj):
    path = os.path.join(ROOT, "data", "audit_log.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- screening
def screen_one(app):
    """四要件粗筛（机器初判，人工在 data/raw/screening.jsonl 中复核）"""
    desc = " ".join([app.get("description", ""), app.get("trackName", ""),
                     app.get("primaryGenreName", ""), " ".join(app.get("keywords", []))])
    low = desc.lower()
    hits = [w for w in INCLUDE_WORDS if w.lower() in low]
    ai_hits = [w for w in AI_WORDS if w.lower() in low]
    excl = [w for w in EXCLUDE_WORDS if w.lower() in low]
    r_count = app.get("userRatingCount") or 0
    reasons = []
    ok = True
    if not ai_hits:
        ok, reasons = False, "描述无 AI/人工智能/智能体/大模型 特征（不满足要件1）"
    elif not hits:
        ok, reasons = False, "无情感互动/角色类语义（不满足要件3）"
    elif excl:
        ok, reasons = False, "命中排除词: " + ",".join(excl[:3])
    elif r_count < 100:
        ok, reasons = False, f"评分人数 {r_count} < 100（信号不足）"
    else:
        reasons = "AI特征: " + ",".join(ai_hits[:3]) + " | 情感特征: " + ",".join(hits[:4])
    return {"decision": "include" if ok else "exclude", "reason": reasons,
            "hits": hits[:6], "ai_hits": ai_hits[:4], "exclude_hits": excl[:4],
            "rating_count": r_count}


def cmd_screen(force=False):
    pool = json.load(open(os.path.join(RAW, "pool.json"), encoding="utf-8"))
    fp = os.path.join(RAW, "screening.jsonl")
    out = []
    for app_id, app in sorted(pool.items(), key=lambda kv: -(kv[1].get("userRatingCount") or 0)):
        s = screen_one(app)
        rec = {"app_id": app_id, "name": app.get("trackName"), "store": "appstore_cn",
               "developer": app.get("sellerName"), "bundleId": app.get("bundleId"),
               "rating_count": app.get("userRatingCount") or 0,
               "avg_rating": app.get("averageUserRating"),
               "genres": app.get("genres"), "keywords": app.get("keywords"),
               **s, "at": now_iso()}
        out.append(rec)
    with open(fp, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    inc = [r for r in out if r["decision"] == "include"]
    print(f"[screen] pool={len(out)} include={len(inc)} exclude={len(out)-len(inc)}")
    return inc


# ---------------------------------------------------------------- frame
def tier_of(n):
    if n >= 100000:
        return "head"
    if n >= 10000:
        return "mid"
    if n >= 100:
        return "tail"
    return "micro"


TARGET = {"head": 20, "mid": 20, "tail": 10}
SAMPLE_N = 50


def cmd_frame(force=False):
    fp = os.path.join(RAW, "sample_frame.json")
    if os.path.exists(fp) and not force:
        fr = json.load(open(fp, encoding="utf-8"))
        print(f"[frame] exists: sampled={len(fr['sampled'])} (use --force)")
        return fr
    inc = cmd_screen()
    by_tier = {"head": [], "mid": [], "tail": []}
    for r in inc:
        t = tier_of(r["rating_count"])
        if t in by_tier:
            by_tier[t].append(r)
    rng = random.Random(SEED)
    sampled, spare = [], []
    # 配额分配：头部全取（上限 20）-> 腰部全取（上限 20）-> 长尾补足至 50
    plan = {}
    plan["head"] = min(len(by_tier["head"]), TARGET["head"])
    plan["mid"] = min(len(by_tier["mid"]), TARGET["mid"])
    plan["tail"] = max(0, SAMPLE_N - plan["head"] - plan["mid"])
    for t in ("head", "mid", "tail"):
        cand = sorted(by_tier[t], key=lambda x: -x["rating_count"])
        n = plan[t]
        if len(cand) <= n:
            picked, rest = cand, []
        else:
            idx = list(range(len(cand)))
            rng.shuffle(idx)
            # 系统抽样：在打乱序列上等距取，兼顾头尾
            step = len(cand) / n
            take = sorted({int(i * step) for i in range(n)})
            picked = [cand[i] for i in take]
            rest = [c for i, c in enumerate(cand) if i not in set(take)]
        for r in picked:
            r = dict(r, tier=t)
            sampled.append(r)
        for r in rest:
            spare.append(dict(r, tier=t))
        print(f"[frame] {t}: pool={len(cand)} target={n} picked={len(picked)}")
    fr = {"seed": SEED, "created_at": now_iso(),
          "target": TARGET, "tier_pools": {k: len(v) for k, v in by_tier.items()},
          "sampled": sampled, "spares": spare}
    json.dump(fr, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[frame] sampled={len(sampled)} spares={len(spare)}")
    return fr


# ---------------------------------------------------------------- pages
def extract_privacy_url(html: str):
    pats = [r'"privacyPolicyUrl"\s*:\s*"([^"]+)"',
            r'"privacyPolicyUrl\\?"\s*:\s*\\?"(https?://[^"\\]+)',
            r'privacyPolicyUrl[^h]{0,40}(https?://[^"\\\s<>]+)']
    for p in pats:
        m = re.search(p, html)
        if m:
            u = m.group(1).replace("\\u002F", "/").replace("\\/", "/")
            if u.startswith("http"):
                return u
    m = re.search(r'(https?://[^"\\\s<>]{4,120}/(?:privacy|policy|agreement|terms)[^"\\\s<>]*)', html, re.I)
    return m.group(1) if m else None


def html_to_text(html: str) -> str:
    """HTML → 可见正文。SPA 空壳（只有 <script> 与容器）会得到极短文本，从而触发渲染兜底。"""
    import html as htmllib
    t = re.sub(r"(?is)<(script|style|noscript|template|svg)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"(?is)<!--.*?-->", " ", t)
    t = re.sub(r"(?s)<[^>]+>", "\n", t)
    t = htmllib.unescape(t)
    return normalize(t)


def render_with_playwright(url: str, timeout_ms=45000):
    """JS 渲染兜底（只用于 App 自己公开的政策页）"""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # noqa: BLE001
        return None, f"playwright unavailable: {e}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge", headless=True)
            pg = b.new_page(user_agent=UA, locale="zh-CN")
            pg.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            try:
                pg.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            pg.wait_for_timeout(2500)
            txt = pg.inner_text("body")
            b.close()
            return txt, None
    except Exception as e:  # noqa: BLE001
        return None, str(e)


def load_sample():
    """优先使用人工复核后的 final_sample.json"""
    fp = os.path.join(RAW, "final_sample.json")
    if os.path.exists(fp):
        return json.load(open(fp, encoding="utf-8"))["sampled"]
    return json.load(open(os.path.join(RAW, "sample_frame.json"), encoding="utf-8"))["sampled"]


def cmd_pages(force=False, limit=None):
    apps = load_sample()
    if limit:
        apps = apps[:limit]
    failed = []
    for i, s in enumerate(apps, 1):
        app_id = s["app_id"]
        fp = os.path.join(RAW, f"{app_id}.json")
        if os.path.exists(fp) and not force:
            print(f"[pages] {i}/{len(apps)} {app_id} exists, skip")
            continue
        url = f"https://apps.apple.com/cn/app/id{app_id[3:]}"
        rec = {"app_id": app_id, "store": "appstore_cn", "tier": s.get("tier"),
               "collected_at": now_iso(), "store_url": url, "status": "active"}
        try:
            html = get_text(url)
            rec["store_page_sha256"] = sha256_hex(html)
            rec["store_page_bytes"] = len(html)
            pu = extract_privacy_url(html)
            rec["privacy_policy_url"] = pu
            policy_txt, err = "", None
            if pu:
                try:
                    raw = get_text(pu)
                    rec["policy_html_bytes"] = len(raw)
                    policy_txt = html_to_text(raw) if "<" in raw[:400] else raw
                except Exception as e:  # noqa: BLE001
                    err = str(e)
                if len(normalize(policy_txt)) < 1500:
                    rendered, rerr = render_with_playwright(pu)
                    rec["policy_render_error"] = rerr
                    if rendered and len(normalize(rendered)) > len(normalize(policy_txt)):
                        policy_txt, err = rendered, None
                        rec["policy_rendered"] = True
                rec["policy_fetch_error"] = err
            norm_policy = normalize(policy_txt)
            rec["policy_sha256"] = sha256_hex(policy_txt) if norm_policy else None
            rec["policy_chars"] = len(norm_policy)
            rec["policy_http_ok"] = bool(norm_policy)
            with open(os.path.join(RAW, f"{app_id}.policy.txt"), "w", encoding="utf-8") as f:
                f.write(policy_txt or "")
            # 商店页可见字段（从 iTunes 记录继承，避免二次解析漂移）
            pool = json.load(open(os.path.join(RAW, "pool.json"), encoding="utf-8"))
            it = pool.get(app_id, {})
            for k_src, k_dst in [("trackName", "name"), ("sellerName", "developer"),
                                 ("bundleId", "bundle_id"), ("version", "version"),
                                 ("averageUserRating", "avg_rating"),
                                 ("userRatingCount", "rating_count"),
                                 ("releaseDate", "release_date"),
                                 ("currentVersionReleaseDate", "updated_date"),
                                 ("contentAdvisoryRating", "age_rating"),
                                 ("primaryGenreName", "genre"), ("genres", "genres"),
                                 ("description", "description"),
                                 ("trackViewUrl", "track_view_url"),
                                 ("artworkUrl512", "icon_url")]:
                rec[k_dst] = it.get(k_src)
            json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"[pages] {i}/{len(apps)} {app_id} ok policy={rec['policy_chars']}ch")
        except Exception as e:  # noqa: BLE001
            rec.update({"status": "failed", "error": str(e)})
            json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            failed.append({"app_id": app_id, "error": str(e)})
            print(f"[pages] {i}/{len(apps)} {app_id} FAILED {e}")
    append_log({"ts": now_iso(), "step": "pages", "mode": "baseline",
                "samples": len(apps), "failed": failed})


def cmd_shots(force=False, limit=None):
    apps = load_sample()
    if limit:
        apps = apps[:limit]
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # noqa: BLE001
        print(f"[shots] playwright unavailable: {e}")
        return
    ok = 0
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        ctx = b.new_context(user_agent=UA, locale="zh-CN",
                            viewport={"width": 1280, "height": 1600})
        for i, s in enumerate(apps, 1):
            app_id = s["app_id"]
            out = os.path.join(PAGES, f"{app_id}.png")
            if os.path.exists(out) and not force:
                ok += 1
                continue
            url = f"https://apps.apple.com/cn/app/id{app_id[3:]}"
            try:
                pg = ctx.new_page()
                pg.goto(url, wait_until="domcontentloaded", timeout=45000)
                pg.wait_for_timeout(2200)
                pg.screenshot(path=out, full_page=False)
                pg.close()
                ok += 1
                print(f"[shots] {i}/{len(apps)} {app_id} ok")
            except Exception as e:  # noqa: BLE001
                print(f"[shots] {i}/{len(apps)} {app_id} FAILED {e}")
            time.sleep(1.5)
        b.close()
    append_log({"ts": now_iso(), "step": "shots", "mode": "baseline",
                "samples": len(apps), "ok": ok})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["search", "screen", "frame", "pages", "shots", "all"])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--app", default=None)
    a = ap.parse_args()
    if a.app:
        global load_sample
        _orig = load_sample
        load_sample = lambda: [s for s in _orig() if s["app_id"] == a.app]
    if a.stage == "search":
        cmd_search(a.force)
    elif a.stage == "screen":
        cmd_screen(a.force)
    elif a.stage == "frame":
        cmd_frame(a.force)
    elif a.stage == "pages":
        cmd_pages(a.force, a.limit)
    elif a.stage == "shots":
        cmd_shots(a.force, a.limit)
    else:
        cmd_search(a.force)
        cmd_frame(True)
        cmd_pages(a.force, a.limit)


if __name__ == "__main__":
    sys.exit(main())
