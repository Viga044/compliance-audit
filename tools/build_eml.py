#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 27 封核对函生成 .eml 文件（供 163 邮箱发送或 SMTP 脚本使用）。

- 发件人：Viga044 <13276822090@163.com>
- 每个收件邮箱一封；合并函只生成一封
- 同时把 letters/*.md 里的 〔你的名字〕/〔你的邮箱〕 占位符替换为真实信息
- 只写文件，不发送
"""
import csv
import os
import re
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "outreach")
LET = os.path.join(OUT, "letters")
EML = os.path.join(OUT, "eml")
SENDER_NAME = "Viga044"
SENDER_MAIL = "13276822090@163.com"
SUBJECT = "关于《AI 陪伴类产品合规达标率实测报告》拟点名事实的核对请求（7 日回应窗口）"


def fill_md(text):
    return (text.replace("〔你的名字〕", SENDER_NAME)
                .replace("〔你的邮箱〕", SENDER_MAIL)
                .replace("〔YYYY-MM-DD〕", "2026-12-16"))


def md_to_text(md):
    t = fill_md(md)
    t = re.sub(r"(?m)^#{1,6}\s*", "", t)
    t = t.replace("**", "").replace("`", "")
    t = re.sub(r"(?m)^\s*[-*]\s+", "· ", t)
    return t.strip() + "\n"


def main():
    os.makedirs(EML, exist_ok=True)
    rows = list(csv.DictReader(open(os.path.join(OUT, "contacts.csv"), encoding="utf-8-sig")))

    # 先把所有 letters/*.md 的占位符替换掉
    for fn in os.listdir(LET):
        if fn.endswith(".md"):
            p = os.path.join(LET, fn)
            s = open(p, encoding="utf-8").read()
            open(p, "w", encoding="utf-8").write(fill_md(s))

    done, index = set(), []
    for r in rows:
        email = r["email_primary"]
        if not email:
            continue
        letter_rel = r["letter"]
        lp = os.path.join(OUT, letter_rel)
        if not os.path.exists(lp):
            print("[eml] MISSING letter", letter_rel)
            continue
        key = (email.lower(), letter_rel)
        if key in done:
            continue
        done.add(key)
        md = open(lp, encoding="utf-8").read()
        # 主题里的应用名：单封用应用名，合并函用「2 个应用」
        if "merged_" in letter_rel:
            subj = SUBJECT + " — 2 个应用"
        else:
            subj = SUBJECT + " — " + r["name"]
        msg = EmailMessage()
        msg["From"] = f"{SENDER_NAME} <{SENDER_MAIL}>"
        msg["To"] = email
        msg["Subject"] = subj
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain="163.com")
        msg["Reply-To"] = SENDER_MAIL
        msg.set_content(md_to_text(md), subtype="plain", charset="utf-8")
        fn = re.sub(r"[^a-z0-9._-]+", "_", email.split("@")[0])[:40] + "_" + re.sub(r"[^a-z0-9]+", "_", letter_rel)[-28:] + ".eml"
        fn = re.sub(r"_+", "_", fn)
        open(os.path.join(EML, fn), "wb").write(bytes(msg))
        index.append({"to": email, "subject": subj, "file": fn})
        print(f"[eml] {len(index):02d} -> {email:45s} {fn}")

    with open(os.path.join(EML, "index.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["to", "subject", "file"])
        w.writeheader()
        w.writerows(index)
    print(f"[eml] 共 {len(index)} 封 -> {EML}")


if __name__ == "__main__":
    main()
