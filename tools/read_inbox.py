r"""查看 13276822090@163.com 收件箱（POP3，pop.163.com:995），把邮件落盘到 data/outreach/inbox/。

用法:
  $env:MAIL_CODE = "163 授权码"
  python tools/read_inbox.py            # 列出最近 40 封邮件头
  python tools/read_inbox.py --save     # 同时保存 .eml 与 list.json
  python tools/read_inbox.py --only-replies   # 只看非己方发件人（疑似回函）
"""
import argparse
import csv
import email
import email.utils
import json
import os
import poplib
import re
import time
from email import policy as email_policy
from email.header import decode_header, make_header
from email.parser import BytesParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(ROOT, "data", "outreach", "inbox")
USER = "13276822090@163.com"


def _dec(s):
    try:
        return str(make_header(decode_header(s)))
    except Exception:
        return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--only-replies", action="store_true")
    ap.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()

    code = os.environ.get("MAIL_CODE", "").strip()
    if not code:
        cf = os.path.join(ROOT, "data", "outreach", ".mail_code")
        if os.path.exists(cf):
            code = open(cf, encoding="utf-8").read().strip()
    if not code:
        print("未设置 MAIL_CODE")
        return
    os.makedirs(INBOX, exist_ok=True)

    # 已发收件人（用于识别回函）
    sent_to = set()
    try:
        for r in csv.DictReader(open(os.path.join(ROOT, "data", "outreach", "eml", "index.csv"),
                                     encoding="utf-8-sig")):
            sent_to.add(r["to"].lower())
    except Exception:
        pass

    p = poplib.POP3_SSL("pop.163.com", 995, timeout=30)
    p.user(USER)
    p.pass_(code)
    count, size = p.stat()
    ids = list(range(max(1, count - a.limit + 1), count + 1))
    print(f"[pop3] inbox total {count}, showing last {len(ids)}")

    rows = []
    for idx in reversed(ids):
        typ, lines, octets = p.retr(idx)
        raw = b"\r\n".join(lines)
        msg = BytesParser(policy=email_policy.default).parsebytes(raw)
        frm = _dec(msg.get("From", ""))
        subj = _dec(msg.get("Subject", ""))
        date = msg.get("Date", "")
        addr = email.utils.parseaddr(frm)[1].lower()
        is_reply = addr in sent_to
        body = ""
        try:
            part = msg.get_body(preferencelist=("plain", "html"))
            body = part.get_content() if part else ""
        except Exception:
            body = ""
        body1 = re.sub(r"\s+", " ", body)[:500]
        row = {"seq": idx, "from": frm, "addr": addr, "subject": subj, "date": date,
               "is_reply_to_letter": is_reply, "body_preview": body1}
        rel = is_reply or ("退信" in subj) or ("核对请求" in subj)
        if rel:
            rows.append(row)
        if not rel:
            continue
        print("-" * 70)
        print(f"#{idx} From: {frm}")
        print("Subj:", subj)
        print("Date:", date, "| reply-to-letter:", is_reply)
        print("Body:", body1[:220])
        if a.save:
            fn = os.path.join(INBOX, f"{time.strftime('%Y%m%d')}_seq{idx}.eml")
            open(fn, "wb").write(raw)

    if a.save:
        json.dump(rows, open(os.path.join(INBOX, "list.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"[saved] {len(rows)} relevant mails -> {INBOX}")
    try:
        p.quit()
    except Exception:
        pass


if __name__ == "__main__":
    main()
