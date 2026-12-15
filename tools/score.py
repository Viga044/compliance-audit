#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
score.py — 重算达标率、覆盖率、一致率，生成 index.json

用法：
  python tools/score.py                 # 打印 + 写 data/verified/index.json、data/score_report.json
  python tools/score.py --json          # 只输出 JSON（供 report_gen 使用）
"""
import argparse
import csv
import json
import os
import statistics
import sys
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
VER = os.path.join(ROOT, "data", "verified")
CST = timezone(timedelta(hours=8))
W = {"pass": 1.0, "partial": 0.5, "fail": 0.0}


def now():
    return datetime.now(CST).isoformat(timespec="seconds")


def load_checklist():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "rules", "checklist.csv"),
                                    encoding="utf-8-sig")))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    checklist = load_checklist()
    meta = {r["id"]: r for r in checklist}
    obs_ids = [r["id"] for r in checklist if r["外部可观测性"].startswith("可观测")]
    sample = json.load(open(os.path.join(RAW, "final_sample.json"), encoding="utf-8"))["sampled"]

    apps = []
    for s in sample:
        fp = os.path.join(VER, s["app_id"], "result.json")
        if not os.path.exists(fp):
            continue
        apps.append(json.load(open(fp, encoding="utf-8")))

    # ---------------- per item
    items = {}
    for cid in meta:
        cnt = {"pass": 0, "partial": 0, "fail": 0, "unobservable": 0, "na": 0}
        for a in apps:
            v = a["items"].get(cid, {}).get("verdict", "unobservable")
            cnt[v] = cnt.get(v, 0) + 1
        n = cnt["pass"] + cnt["partial"] + cnt["fail"]
        rate = (cnt["pass"] + 0.5 * cnt["partial"]) / n if n else None
        items[cid] = {**cnt, "n": n, "rate": round(rate * 100, 1) if rate is not None else None,
                      "observable": meta[cid]["外部可观测性"].startswith("可观测"),
                      "volatile": meta[cid]["是否易变项"] == "是",
                      "category": meta[cid]["类别"], "item": meta[cid]["检查项"],
                      "article": meta[cid]["法条"]}

    # ---------------- overall
    rates = [items[c]["rate"] for c in obs_ids if items[c]["n"] and items[c]["rate"] is not None]
    overall = round(sum(rates) / len(rates), 1) if rates else None

    # coverage: 观测项里至少有一个非 unobservable 判定的比例
    covered = 0
    for cid in obs_ids:
        if items[cid]["n"] > 0:
            covered += 1
    coverage = round(covered / len(obs_ids) * 100, 1)

    # ---------------- per app
    tiers = {"完全达标": 0, "部分达标": 0, "高风险": 0, "证据不足": 0}
    app_rows = []
    for a in apps:
        vals, fails = [], 0
        for cid, it in a["items"].items():
            v = it["verdict"]
            if v in W:
                vals.append(W[v])
                if v == "fail":
                    fails += 1
        score = round(sum(vals) / len(vals) * 100, 1) if vals else 0.0
        # 单应用覆盖率：判到的可观测项 / 全部可观测项。
        # 政策拿不到时判到的项很少，若照常算分会把「没披露」算成「得分高」，
        # 所以覆盖率 <50% 的样本单列「证据不足」，不参与三档分档。
        cov = round(len(vals) / len(obs_ids) * 100, 1) if obs_ids else 0.0
        if cov < 50:
            t = "证据不足"
        elif fails >= 3 or score < 60:
            t = "高风险"
        elif fails == 0 and score >= 90:
            t = "完全达标"
        else:
            t = "部分达标"
        tiers[t] += 1
        a["score"] = score
        a["fails"] = fails
        a["app_coverage"] = cov
        a["risk_tier"] = t
        app_rows.append({"app_id": a["app_id"], "name": a["name"], "tier": a.get("tier"),
                         "score": score, "fails": fails, "risk_tier": t, "app_coverage": cov,
                         "policy_url": a.get("policy_url"),
                         "policy_chars": a.get("policy_chars")})
        # index 条目
        idx_fp = os.path.join(VER, "index.json")
    # ---------------- consistency (pass1 vs pass2)
    consistency = {}
    for cid in meta:
        pair, agree = 0, 0
        for a in apps:
            p2fp = os.path.join(VER, a["app_id"], "result_p2.json")
            if not os.path.exists(p2fp):
                continue
            p2 = json.load(open(p2fp, encoding="utf-8"))
            v1 = a["items"].get(cid, {}).get("verdict")
            v2 = p2["items"].get(cid, {}).get("verdict")
            if v1 and v2:
                pair += 1
                agree += int(v1 == v2)
        if pair:
            consistency[cid] = round(agree / pair, 3)

    # ---------------- write index.json
    index = []
    prev = {}
    idx_fp = os.path.join(VER, "index.json")
    if os.path.exists(idx_fp):
        for r in json.load(open(idx_fp, encoding="utf-8")):
            prev[r["app_id"]] = r
    for a in apps:
        old = prev.get(a["app_id"], {})
        index.append({
            "app_id": a["app_id"], "name": a["name"], "store": "appstore_cn",
            "added_at": old.get("added_at") or a["checked_at"],
            "last_verified_at": a["checked_at"],
            "store_page_sha256": a.get("store_page_sha256"),
            "policy_sha256": a.get("policy_sha256"),
            "risk_tier": a["risk_tier"], "score": a["score"],
            "status": "active",
        })
    json.dump(index, open(idx_fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    report = {"generated_at": now(), "n_apps": len(apps), "overall": overall,
              "coverage": coverage, "n_observable": len(obs_ids),
              "covered": covered, "tiers": tiers, "items": items,
              "consistency": consistency,
              "avg_consistency": round(statistics.mean(consistency.values()), 3) if consistency else None,
              "apps": app_rows}
    json.dump(report, open(os.path.join(ROOT, "data", "score_report.json"), "w",
                           encoding="utf-8"), ensure_ascii=False, indent=1)

    if args.json:
        print(json.dumps(report, ensure_ascii=False))
        return

    print(f"样本 {len(apps)}  总体达标率 {overall}%  覆盖率 {coverage}% ({covered}/{len(obs_ids)})")
    print(f"分档: {tiers}")
    if consistency:
        print(f"双次一致率均值 {report['avg_consistency']}")
    print(f"{'id':4} {'rate':>6} {'n':>3} {'pass':>4} {'part':>4} {'fail':>4}  检查项")
    for cid in [r["id"] for r in checklist]:
        it = items[cid]
        if it["n"] == 0:
            print(f"{cid:4} {'--':>6} {it['unobservable']:>3} unobs   {it['item'][:34]}")
            continue
        print(f"{cid:4} {it['rate']:>6} {it['n']:>3} {it['pass']:>4} {it['partial']:>4} {it['fail']:>4}  {it['item'][:34]}")


if __name__ == "__main__":
    sys.exit(main())
