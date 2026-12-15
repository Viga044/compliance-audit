#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
repair_policies.py — 政策链接缺失/正文过短时的补采（可审计，不猜）

三类情形：
  1. 商店页没给 privacyPolicyUrl（常被误抓成 apple.com 的通用页）→ 置空，改用开发者站点探测
  2. 开发者站点有 sellerUrl → 只试探 /privacy、/privacy-policy、/policy、/privacy.html 四个公开路径
  3. 拿到 URL 但正文过短（SPA/登录墙）→ Playwright 渲染，滚动后再取 innerText

判定「这是不是一份隐私政策」的标准：正文 ≥800 字且包含「隐私」。
任何一步失败都写 policy_status，绝不静默当成通过。
"""
import json
import os
import sys
import time
from urllib.parse import urljoin, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store_scrape as S  # noqa: E402

RAW = S.RAW
PATHS = ["/privacy", "/privacy-policy", "/policy", "/privacy.html"]
APPLE = ("apple.com",)


def fetch_text(url):
    raw = S.get_text(url)
    txt = S.html_to_text(raw) if "<" in raw[:400] else raw
    return txt


def render(url):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:  # noqa: BLE001
        return None
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        pg = b.new_page(user_agent=S.UA, locale="zh-CN")
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(3000)
            for _ in range(3):
                pg.mouse.wheel(0, 2000)
                pg.wait_for_timeout(800)
            txt = pg.inner_text("body")
        finally:
            b.close()
    return txt


def looks_policy(txt):
    return bool(txt) and len(S.normalize(txt)) >= 800 and "隐私" in txt


def repair(app_id, force_render=False):
    fp = os.path.join(RAW, f"{app_id}.json")
    rec = json.load(open(fp, encoding="utf-8"))
    out = {"app_id": app_id, "action": [], "url": rec.get("privacy_policy_url")}
    u = rec.get("privacy_policy_url") or ""
    if any(h in urlparse(u).netloc for h in APPLE):
        rec["privacy_policy_url"] = None
        rec["policy_url_source"] = "store_page_absent"
        out["action"].append("drop_apple_generic")
        u = ""

    txt = ""
    if u:
        try:
            txt = fetch_text(u)
        except Exception as e:  # noqa: BLE001
            out["err"] = str(e)[:80]
        if not looks_policy(txt):
            r = render(u)
            if r and len(S.normalize(r)) > len(S.normalize(txt)):
                txt = r
                out["action"].append("rendered")
    elif not u:
        pool = json.load(open(os.path.join(RAW, "pool.json"), encoding="utf-8"))
        seller = (pool.get(app_id) or {}).get("sellerUrl")
        if seller:
            for path in PATHS:
                cand = urljoin(seller, path.lstrip("/"))
                try:
                    t = fetch_text(cand)
                except Exception:  # noqa: BLE001
                    time.sleep(S.SLEEP)
                    continue
                time.sleep(S.SLEEP)
                if looks_policy(t):
                    txt, u = t, cand
                    rec["policy_url_source"] = "seller_probe"
                    out["action"].append("seller_probe_hit")
                    break
        if not txt and seller:
            r = render(seller)
            if r and looks_policy(r):
                txt, u = r, seller
                rec["policy_url_source"] = "seller_render"
                out["action"].append("seller_render_hit")

    if not txt:
        # 最后一路：描述里的公开文档链接（腾讯文档/金山文档等），只读、不登录
        import re
        desc = rec.get("description") or ""
        cands = re.findall(r"https?://[A-Za-z0-9.\-/_?=&#%]+", desc)[:3]
        for cand in cands:
            try:
                t = fetch_text(cand)
            except Exception:  # noqa: BLE001
                t = ""
            if not looks_policy(t):
                t = render(cand) or t
            time.sleep(S.SLEEP)
            if looks_policy(t):
                txt, u = t, cand
                rec["policy_url_source"] = "description_doc"
                out["action"].append("description_doc_hit")
                break

    norm = S.normalize(txt)
    if norm:
        rec["privacy_policy_url"] = u or rec.get("privacy_policy_url")
        rec["policy_chars"] = len(norm)
        rec["policy_sha256"] = S.sha256_hex(txt)
        rec["policy_status"] = "ok" if len(norm) >= 800 else "thin"
        with open(os.path.join(RAW, f"{app_id}.policy.txt"), "w", encoding="utf-8") as f:
            f.write(txt)
    else:
        rec["policy_status"] = "no_public_policy"
        rec["policy_chars"] = len(norm)
        rec["policy_sha256"] = None
        open(os.path.join(RAW, f"{app_id}.policy.txt"), "w", encoding="utf-8").write("")
    json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    out["chars"] = rec["policy_chars"]
    out["status"] = rec["policy_status"]
    return out


def main():
    apps = S.load_sample()
    ids = [a["app_id"] for a in apps]
    if len(sys.argv) > 1 and sys.argv[1] != "all":
        only = set(sys.argv[1:])
        ids = [i for i in ids if i in only]
    fixed = 0
    for i, aid in enumerate(ids, 1):
        fp = os.path.join(RAW, f"{aid}.json")
        if not os.path.exists(fp):
            continue
        rec = json.load(open(fp, encoding="utf-8"))
        u = rec.get("privacy_policy_url") or ""
        bad = (not u) or any(h in urlparse(u).netloc for h in APPLE) or (rec.get("policy_chars") or 0) < 1500
        if not bad:
            continue
        r = repair(aid)
        fixed += 1
        print(f"[repair] {i}/{len(ids)} {aid} {r['status']} {r['chars']}ch {'/'.join(r['action'])}")
        time.sleep(S.SLEEP)
    print(f"[repair] done, touched={fixed}")


if __name__ == "__main__":
    main()
