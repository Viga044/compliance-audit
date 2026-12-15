#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""同一开发者/同一邮箱的多个 App 合并为一封核对函。

规则：email_primary 相同即合并（同一主体、同一收件箱），一封函内分应用小节，
每节列该应用的缺失项与证据路径；回应窗口与法律措辞与单封版一致。
"""
import csv
import json
import os
import re
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "outreach")
LET = os.path.join(OUT, "letters")


def fails_of(aid, limit=12):
    p = os.path.join(ROOT, "data", "verified", aid, "result.json")
    if not os.path.exists(p):
        return []
    res = json.load(open(p, encoding="utf-8"))
    out = []
    for k, v in res.get("items", {}).items():
        if v.get("verdict") == "fail":
            out.append((k, v.get("note", "")))
    return out[:limit]


def main():
    path = os.path.join(OUT, "contacts.csv")
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    groups = defaultdict(list)
    for r in rows:
        if r["email_primary"]:
            groups[r["email_primary"].lower()].append(r)

    merged = 0
    for email, items in groups.items():
        if len(items) < 2:
            continue
        merged += 1
        slug = re.sub(r"[^a-z0-9]+", "-", email.split("@")[0])[:20].strip("-") or "group"
        fname = f"merged_{slug}.md"
        L = [f"# 核对函（合并）：同一开发者名下 {len(items)} 个应用", "",
             f"致：{items[0]['developer'] or '开发者'}（收件邮箱：{email}）",
             "发件人：〔你的名字〕｜联系邮箱：〔你的邮箱〕｜日期：〔YYYY-MM-DD〕", "",
             "我们正在编制《AI 陪伴类产品合规达标率实测报告》，依据公开信息与外部可观测行为，",
             "对《人工智能拟人化互动服务管理暂行办法》《人工智能生成合成内容标识办法》相关要求逐项核验。",
             f"贵方名下 {len(items)} 个应用被列入拟点名清单，因同属一个开发主体、共用同一联系邮箱，",
             "现将各应用的核对事项合并在本函中，请一并回复。", ""]
        for i, r in enumerate(items, 1):
            url = r.get("store_url") or ""
            if not url:
                rp = os.path.join(ROOT, "data", "raw", "appstore", r["app_id"] + ".json")
                if os.path.exists(rp):
                    rec = json.load(open(rp, encoding="utf-8"))
                    url = rec.get("track_view_url") or rec.get("store_url") or ""
            L += [f"## {i}. {r['name']}", "",
                  f"- App Store：{url or '（链接见商店搜索）'}",
                  f"- 拟点名缺失项（{r['fail_count']} 项，下列为其中一部分）：", ""]
            for k, note in fails_of(r["app_id"]):
                L.append(f"  - **{k}**：{note}")
            L.append("")
        L += ["## 说明与请求", "",
              "1. 本函不是法律意见，也不构成任何定性结论；上述仅为「我们在公开渠道未发现 / 未查询到」的事实记录。",
              "2. 若贵方认为判定有误，请回复本邮件注明「应用名 + 项号 + 理由」；我们将在报告中**原文收录**贵方回应。",
              "3. 若已整改但公开页面未更新，请提供可公开访问的链接或截图，我们复核后修正。",
              "4. 回应窗口：本函发出后 **7 个自然日**。逾期未回复，报告将按现有证据发布，并在附录标注「未获回应」。",
              "",
              "请回复至：〔你的邮箱〕", ""]
        open(os.path.join(LET, fname), "w", encoding="utf-8").write("\n".join(L))
        for r in items:
            r["letter"] = f"letters/{fname}"
        print(f"[merge] {email} -> {fname}（{len(items)} 个应用："
              + "、".join(x["name"][:12] for x in items) + "）")

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"[merge] 合并组 {merged} 个；发函数 = {len({r['letter'] for r in rows if r['email_primary']})}"
          f"（样本 {len(rows)}）")


if __name__ == "__main__":
    main()
