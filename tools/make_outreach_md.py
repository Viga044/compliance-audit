#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""清洗 contacts.csv 并生成人工可读的收件人清单。

- 丢弃误命中的资源文件名邮箱（如 box-logo@2x.png）
- 按「有邮箱 / 只有官网与电话 / 无公开联系方式」三组呈现
- 每行带缺失项数与核对函草稿路径，便于发函登记
"""
import csv
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "outreach")
BAD = re.compile(r"\.(png|jpe?g|gif|svg|webp|ico|css|js|json|woff2?|ttf|mp4|webm)$", re.I)


def clean(e):
    e = (e or "").strip().lower()
    if not e or "@" not in e or BAD.search(e) or "@2x" in e:
        return ""
    if e.count("@") != 1:
        return ""
    dom = e.split("@")[1]
    if "." not in dom or len(dom.split(".")[-1]) < 2:
        return ""
    return e


def main():
    src = os.path.join(OUT, "contacts.csv")
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    for r in rows:
        allm = [clean(x) for x in (r["email_all"] or "").split(";")]
        allm = [x for x in allm if x]
        r["email_all"] = ";".join(allm)
        r["email_primary"] = allm[0] if allm else ""
        if not r["email_primary"] and r["email_source"]:
            r["email_source"] = ""
    with open(src, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    g1 = [r for r in rows if r["email_primary"]]
    g2 = [r for r in rows if not r["email_primary"] and (r["homepage"] or r["phone"])]
    g3 = [r for r in rows if not r["email_primary"] and not (r["homepage"] or r["phone"])]

    L = ["# 7 日核对函 · 收件人清单", "",
         f"> 高风险（点名）样本 {len(rows)} 个；有邮箱 **{len(g1)}**，"
         f"仅官网/电话 **{len(g2)}**，无公开联系方式 **{len(g3)}**。",
         f"> 同一主体多应用已合并发函，实际待发 **{len({r['letter'] for r in g1})} 封**；"
         f"合并行在「状态」列标为「待发（合并）」，共用一封函（`letters/merged_*.md`）。",
         "> 数据源：`data/outreach/contacts.csv`（由 `tools/contacts.py` 从隐私政策正文与官网公开页面提取）。",
         "> 邮箱仅来自公开页面，未做猜测或拼接；同名域下的 support/kf/business 邮箱按「优先可处理合规请求」排序取第一个。",
         "> 发函后在本表「状态」列登记：待发 / 已发(日期) / 已回(日期) / 退信 / 拒收。", ""]

    def table(title, items, note):
        L.append(f"## {title}")
        L.append("")
        L.append(note)
        L.append("")
        L.append("| # | 应用 | 开发者 | 邮箱 | 电话 | 官网 | 缺失项 | 状态 | 核对函 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for i, r in enumerate(items, 1):
            st = "待发（合并）" if "merged_" in r["letter"] else "待发"
            L.append("| {i} | {n} | {d} | {e} | {p} | {h} | {f} | {s} | [{l}]({l}) |".format(
                i=i, n=r["name"].replace("|", "/"), d=(r["developer"] or "—").replace("|", "/")[:36],
                e=r["email_primary"] or "—", p=r["phone"] or "—",
                h=(r["homepage"] or "—").replace("|", "/"), f=r["fail_count"],
                s=st, l=r["letter"]))
        L.append("")

    table("第一组 · 直接发邮件（有公开邮箱）", g1,
          "优先发这一组：主题带「7 日回应窗口」，正文用 `letters/{app_id}.md`，附报告目录页链接。")
    table("第二组 · 走官网表单或客服电话", g2,
          "无邮箱但有官网/电话：优先官网「联系我们/商务合作/投诉」表单；电话仅用于确认收件邮箱，不在电话里陈述结论。")
    table("第三组 · 仅 App 内客服", g3,
          "无任何公开联系方式：在报告附录标注「未能送达核对函（未找到公开联系方式）」，并在应用内客服渠道提交一次文字版核对请求（保留截图）。")

    L += ["## 发函纪律", "",
          "1. 一封邮件只谈一个应用；缺失项控制在 8–12 条，全部用「未查询到 / 未发现」句式。",
          "2. 不写「违法」「不合规」「侵权」；不承诺整改后必定「通过」或「移出名单」。",
          "3. 明确回应窗口 7 个自然日、回应原样收录、逾期按现有证据发布。",
          "4. 退信立即换第二顺位邮箱或转官网表单，并在状态列记「退信」。",
          "5. 所有发函与回应邮件归档到 `data/outreach/sent/`（.eml 或截图），作为「已给予回应权」的证据。", ""]
    md = "\n".join(L)
    open(os.path.join(OUT, "收件人清单.md"), "w", encoding="utf-8").write(md)
    print(f"[outreach] 邮箱 {len(g1)} / 官网或电话 {len(g2)} / 无联系方式 {len(g3)}")
    print(f"[outreach] {os.path.join(OUT, '收件人清单.md')}")


if __name__ == "__main__":
    main()
