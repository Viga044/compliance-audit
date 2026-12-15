#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
backfill_sig.py — 为基线快照补「稳定签名」，让周度变化检测不再被动态 HTML 噪声干扰

背景：
  初版用整页 HTML 的 sha256 作为 store_page_sha256。App Store 页面含每次请求都会变的
  会话/埋点字段，导致同一页面两次抓取哈希不同，周度复查会把 36/50 误判为「变化」。
  本脚本改为两条稳定签名：
    * store_sig        = version | 更新日期 | 更新说明摘要 | 截图数 | 描述全文哈希
    * policy_text_sha256 = 隐私政策「纯文本」的哈希（与 verify_rules 读取的 .policy.txt 同源）

用法：python tools/backfill_sig.py            # 就地补字段（幂等，已有则覆盖）
      python tools/backfill_sig.py --dry-run  # 只报告将补多少条
"""
import argparse
import glob
import sys
import time
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")


sys.path.insert(0, os.path.join(ROOT, "tools"))
import incremental as I  # 与周度检测完全同一套归一与哈希，避免两套算法互不认账

norm = I.norm
sha = I.sha


def store_sig(rec):
    return I.store_sig(rec)


def net_backfill():
    """从 iTunes lookup 拉一次权威字段，补齐基线快照（版本/更新日期/更新说明/截图/描述）。

    原始记录只存了字段子集，导致 store_sig 无法复算。基线当天补一次是合法且必要的，
    否则第二周的比较基准是残缺的。"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import incremental as I
    files = sorted(glob.glob(os.path.join(RAW, "ios*.json")))
    ok = bad = 0
    for fp in files:
        rec = json.load(open(fp, encoding="utf-8"))
        aid = rec["app_id"]
        try:
            cur = I.lookup(aid)
        except Exception as e:  # noqa: BLE001
            print(f"  [net] {aid} lookup failed: {e}")
            bad += 1
            time.sleep(2)
            continue
        if not cur:
            print(f"  [net] {aid} lookup empty")
            bad += 1
            continue
        for k in ("version", "currentVersionReleaseDate", "releaseNotes", "description",
                  "screenshotUrls", "trackName", "averageUserRating", "userRatingCount",
                  "primaryGenreName"):
            if k in cur:
                rec[k] = cur[k]
        rec["store_sig"] = I.store_sig(cur)
        if not rec.get("store_page_sha256"):
            rec["store_page_sha256"] = rec["store_sig"]
        json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        ok += 1
        time.sleep(2)
    print(f"[backfill] network ok={ok} failed={bad}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--network", action="store_true", help="从 iTunes lookup 补齐权威字段并写 store_sig")
    a = ap.parse_args()
    if a.network:
        net_backfill()
        return
    files = sorted(glob.glob(os.path.join(RAW, "ios*.json")))
    filled_store = filled_policy = 0
    for fp in files:
        rec = json.load(open(fp, encoding="utf-8"))
        changed = False
        sig = store_sig(rec)
        if rec.get("store_sig") != sig:
            rec["store_sig"] = sig
            filled_store += 1
            changed = True
        ptxt_fp = fp.replace(".json", ".policy.txt")
        if os.path.exists(ptxt_fp):
            txt = open(ptxt_fp, encoding="utf-8").read()
            psha = sha(txt) if len(norm(txt)) >= 50 else None
            if rec.get("policy_text_sha256") != psha:
                rec["policy_text_sha256"] = psha
                filled_policy += 1
                changed = True
        if changed and not a.dry_run:
            json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[backfill] samples={len(files)} store_sig+={filled_store} policy_text_sha256+={filled_policy} dry_run={a.dry_run}")


if __name__ == "__main__":
    main()
