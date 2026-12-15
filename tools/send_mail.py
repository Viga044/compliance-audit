#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""通过 163 邮箱 SMTP 发送 data/outreach/eml/ 下的核对函。

准备（只需一次）：
  1) 登录 https://mail.163.com → 设置 → POP3/SMTP/IMAP → 开启「SMTP 服务」→ 获取「授权码」
     （授权码不是登录密码，是一串 16 位左右的独立密码，可随时在设置里关闭）
  2) 在本终端设置环境变量后运行：
       $env:MAIL_CODE = "你的授权码"
       python tools\send_mail.py --check          # 只测试登录与发一封给自己
       python tools\send_mail.py --send           # 正式发送（默认间隔 45 秒）

安全提醒：授权码等价于发信权限，用完可在 163 设置里关闭「SMTP 服务」重置；
本脚本不保存授权码，只从环境变量读取，不写入任何文件。
"""
import argparse
import csv
import os
import smtplib
import time
from email import policy as email_policy
from email.parser import BytesParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "outreach")
EML = os.path.join(OUT, "eml")
LOG = os.path.join(OUT, "send_log.csv")
MAIL_USER = "13276822090@163.com"
SMTP_HOST = "smtp.163.com"
SMTP_PORT = 465


def load_eml(fn):
    with open(os.path.join(EML, fn), "rb") as f:
        return BytesParser(policy=email_policy.default).parse(f)


def sent_set():
    if not os.path.exists(LOG):
        return set()
    return {r["file"] for r in csv.DictReader(open(LOG, encoding="utf-8-sig")) if r["status"] == "sent"}


def log_row(row):
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ts", "to", "subject", "file", "status", "error"])
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="登录并只发一封测试邮件给发件人自己")
    ap.add_argument("--send", action="store_true", help="正式发送")
    ap.add_argument("--limit", type=int, default=0, help="最多发多少封（0=全部）")
    ap.add_argument("--interval", type=float, default=45.0, help="每封间隔秒数")
    ap.add_argument("--only", default="", help="只发给这个邮箱")
    a = ap.parse_args()

    code = os.environ.get("MAIL_CODE", "").strip()
    if not code:
        print("未设置环境变量 MAIL_CODE（163 SMTP 授权码）。\n"
              "先登录 mail.163.com → 设置 → POP3/SMTP/IMAP → 开启 SMTP 并获取授权码，然后：\n"
              '  $env:MAIL_CODE = "你的授权码"\n'
              "  python tools\\send_mail.py --check")
        return
    if not (a.check or a.send):
        print("请加 --check（测试发一封给自己）或 --send（正式发送）"); return

    rows = list(csv.DictReader(open(os.path.join(EML, "index.csv"), encoding="utf-8-sig")))
    if a.only:
        rows = [r for r in rows if r["to"].lower() == a.only.lower()]
    log = sent_set()

    def connect():
        s = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30)
        s.login(MAIL_USER, code)
        return s

    if a.check:
        s = connect()
        try:
            msg = load_eml(rows[0]["file"])
            if msg["To"]:
                msg.replace_header("To", MAIL_USER)
            else:
                msg["To"] = MAIL_USER
            msg.replace_header("Subject", "[测试] " + msg["Subject"])
            s.send_message(msg)
        finally:
            try:
                s.quit()
            except Exception:
                pass
        print(f"[smtp] 登录成功 {MAIL_USER}（仅确认能发信，不打印授权码）")
        print("[smtp] 测试邮件已发到", MAIL_USER, "，请去收件箱确认排版与链接")
        return

    todo = [r for r in rows if r["file"] not in log]
    if a.limit:
        todo = todo[:a.limit]
    print(f"[smtp] 待发 {len(todo)} 封（已发 {len(rows)-len(todo)} 封，日志 {LOG}）")
    for i, r in enumerate(todo, 1):
        msg = load_eml(r["file"])
        st, err = "failed", ""
        # 163 会在空闲/异常后关闭连接：每封邮件新建连接，失败重试一次
        for attempt in (1, 2):
            s = None
            try:
                s = connect()
                s.send_message(msg)
                st, err = "sent", ""
                print(f"[smtp] {i}/{len(todo)} OK -> {r['to']}", flush=True)
                break
            except Exception as e:
                st, err = "failed", f"{type(e).__name__}: {e}"
                print(f"[smtp] {i}/{len(todo)} 尝试 {attempt} FAIL -> {r['to']} : {err}", flush=True)
                if attempt == 1:
                    time.sleep(10)
            finally:
                if s is not None:
                    try:
                        s.quit()
                    except Exception:
                        pass
        log_row({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "to": r["to"],
                 "subject": r["subject"], "file": r["file"], "status": st, "error": err})
        time.sleep(a.interval if st == "sent" else 5)


if __name__ == "__main__":
    main()
