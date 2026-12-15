#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成「7 日核对函」收件人清单。

输入：
  data/score_report.json（取 risk_tier == high 的样本）
  data/raw/appstore/{app_id}.json 与 .policy.txt（邮箱线索）
  data/verified/{app_id}/result.json（缺失项，用于核对函正文）

输出：
  data/outreach/contacts.csv        一行一个应用，邮箱/官网/客服三通道
  data/outreach/letters/{app_id}.md 逐应用核对函草稿（附缺失项与证据路径）

只抓公开页面（首页 / 联系页 / 关于页），间隔 2 秒；找不到就留空，绝不推测邮箱。
"""
import csv
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "outreach")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")
MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SKIP_DOM = ("apple.com", "qq.com", "gov.cn", "w3.org", "sentry.io", "example.com")
CONTACT_PATHS = ("", "/contact", "/contact-us", "/about", "/about-us",
                 "/support", "/help", "/privacy", "/terms")


def http(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(400000)
        return r.status, raw.decode("utf-8", "ignore")


def emails_in(text, limit=6):
    seen, out = set(), []
    for m in MAIL.findall(text or ""):
        e = m.strip(".,;:()[]<>").lower()
        if any(e.endswith("@" + d) or e.endswith("." + d) for d in SKIP_DOM):
            continue
        if e not in seen and len(e) < 60:
            seen.add(e)
            out.append(e)
        if len(out) >= limit:
            break
    return out


def tel_in(text):
    m = re.findall(r"(?:客服|电话|联系)[^0-9]{0,8}((?:0\d{2,3}-?\d{7,8})|(?:400-?\d{3}-?\d{4})|(?:1[3-9]\d{9})|(?:9\d{4}))", text or "")
    return m[0] if m else ""


def main():
    os.makedirs(os.path.join(OUT, "letters"), exist_ok=True)
    score = json.load(open(os.path.join(ROOT, "data", "score_report.json"), encoding="utf-8"))
    tiers = {t["app_id"]: t for t in score["tiers_list"]} if "tiers_list" in score else {}
    if not tiers:
        for t in score.get("tiers", []):
            pass
    idx = json.load(open(os.path.join(ROOT, "data", "verified", "index.json"), encoding="utf-8"))
    apps = idx if isinstance(idx, list) else idx["apps"]
    high = [a for a in apps if a.get("risk_tier") in ("high", "高风险")]
    print(f"[contacts] high-risk = {len(high)} / {len(apps)}")

    rows = []
    for i, a in enumerate(high, 1):
        aid = a["app_id"]
        rec_p = os.path.join(ROOT, "data", "raw", "appstore", aid + ".json")
        rec = json.load(open(rec_p, encoding="utf-8")) if os.path.exists(rec_p) else {}
        pol_p = os.path.join(ROOT, "data", "raw", "appstore", aid + ".policy.txt")
        pol = open(pol_p, encoding="utf-8", errors="ignore").read() if os.path.exists(pol_p) else ""

        mails, src = [], []
        mails += emails_in(pol)
        if mails:
            src.append("privacy_policy")
        # 官网候选：政策 URL 的主域 + 应用站内链接
        home = ""
        for u in [rec.get("privacy_policy_url", ""), rec.get("track_view_url", "")]:
            m = re.match(r"https?://([^/]+)", u or "")
            if m and not any(m.group(1).endswith(d) for d in ("apple.com", "itunes.apple.com")):
                home = "https://" + m.group(1)
                break
        tel = tel_in(pol)
        if home and len(mails) < 3:
            for path in CONTACT_PATHS:
                url = home.rstrip("/") + path
                try:
                    st, html = http(url)
                    time.sleep(2.0)
                except Exception as e:
                    time.sleep(2.0)
                    continue
                got = [x for x in emails_in(html) if x not in mails]
                if got:
                    mails += got
                    src.append(url)
                if not tel:
                    tel = tel_in(html)
                if len(mails) >= 3:
                    break

        vp = os.path.join(ROOT, "data", "verified", aid, "result.json")
        fails = []
        if os.path.exists(vp):
            res = json.load(open(vp, encoding="utf-8"))
            for k, v in res.get("items", {}).items():
                if v.get("verdict") == "fail":
                    fails.append((k, v.get("note", "")))
        rows.append({
            "app_id": aid,
            "name": a["name"],
            "developer": a.get("developer", rec.get("developer", "")),
            "store_url": a.get("store_url", ""),
            "homepage": home,
            "email_primary": mails[0] if mails else "",
            "email_all": ";".join(mails),
            "email_source": "|".join(src),
            "phone": tel,
            "fail_count": len(fails),
            "letter": f"letters/{aid}.md",
        })
        if mails or tel or home:
            write_letter(aid, a, rec, fails, mails, home, tel)
        print(f"[contacts] {i:02d}/{len(high)} {a['name'][:18]:20s} email={mails[:2]} tel={tel or '-'}")

    cols = ["app_id", "name", "developer", "store_url", "homepage",
            "email_primary", "email_all", "email_source", "phone", "fail_count", "letter"]
    with open(os.path.join(OUT, "contacts.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    n_mail = sum(1 for r in rows if r["email_primary"])
    print(f"[contacts] 有邮箱 {n_mail}/{len(rows)}；已写 data/outreach/contacts.csv")


def write_letter(aid, app, rec, fails, mails, home, tel):
    missing = "\n".join(f"- **{k}**：{note}" for k, note in fails[:12])
    body = f"""# 核对函（草稿）：{app['name']}

致：{app.get('developer') or rec.get('developer','（开发者名称未公开）')}（{app.get('store_url') or rec.get('store_url','')}）
发件人：〔你的名字〕｜联系邮箱：〔你的邮箱〕｜日期：〔YYYY-MM-DD〕

我们正在编制《AI 陪伴类产品合规达标率实测报告》，依据公开信息与外部可观测行为，对
《人工智能拟人化互动服务管理暂行办法》《人工智能生成合成内容标识办法》相关要求逐项核验。
贵方产品被列入拟点名清单，拟点名结论如下（每项均附证据路径，可在报告中复核）：

{missing}

**说明与请求**
1. 本函不是法律意见，也不构成任何定性结论；上述仅为「我们在公开渠道未发现 / 未查询到」的事实记录。
2. 若贵方认为判定有误，请回复本邮件，注明项号与异议理由；我们将在报告中**原文收录**贵方回应（含澄清与整改计划）。
3. 若贵方已完成整改但公开页面未更新，请提供可公开访问的链接或截图，我们复核后修正。
4. 回应窗口：本函发出后 **7 个自然日**。逾期未回复，报告将按现有证据发布，并在附录保留「未获回应」标注。

请回复至：〔你的邮箱〕
"""
    p = os.path.join(OUT, "letters", aid + ".md")
    open(p, "w", encoding="utf-8").write(body)


if __name__ == "__main__":
    main()
