#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
incremental.py — 周度增量复查（任务 B 的核心骨架）

设计原则：
  * 只采「新增」与「变化」，不重装、不全量重跑
  * 两个哈希（store_page_sha256 / policy_sha256）是变化检测的唯一基准
  * --dry-run 只列出计划，不写任何文件

用法：
  python tools/incremental.py --dry-run              # 只输出「新增/变化/下架/失败」计划
  python tools/incremental.py --dry-run --offline    # 不联网，仅按状态给出计划
  python tools/incremental.py --run                  # 执行：更新哈希、重核易变项、重算、写周报
  python tools/incremental.py --run --limit 5
"""
import argparse
import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
VER = os.path.join(ROOT, "data", "verified")
WEEKLY = os.path.join(ROOT, "report", "weekly")
SNAPS = os.path.join(ROOT, "data", "weekly")
CST = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
VOLATILE = ["B1", "B2", "B4", "C2", "C4", "E2", "E3", "E4", "F1", "F3"]


def now():
    return datetime.now(CST).isoformat(timespec="seconds")


def load_crawler():
    spec = importlib.util.spec_from_file_location(
        "store_scrape", os.path.join(ROOT, "crawler", "store_scrape.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def norm(t):
    import unicodedata
    t = unicodedata.normalize("NFKC", t or "")
    return "\n".join([re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines() if ln.strip()])


def sha(t):
    import hashlib
    return hashlib.sha256(norm(t).encode("utf-8")).hexdigest()


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace"), getattr(r, "status", 200)


def read_state():
    idx_fp = os.path.join(VER, "index.json")
    index = json.load(open(idx_fp, encoding="utf-8")) if os.path.exists(idx_fp) else []
    cv = ""
    cl = os.path.join(ROOT, "rules", "checklist.csv")
    if os.path.exists(cl):
        rows = list(csv.DictReader(open(cl, encoding="utf-8-sig")))
        cv = rows[0]["version"] if rows else ""
    logs = []
    lp = os.path.join(ROOT, "data", "audit_log.jsonl")
    if os.path.exists(lp):
        logs = [json.loads(x) for x in open(lp, encoding="utf-8").read().strip().splitlines()[-5:] if x.strip()]
    return index, cv, logs


def guard(index):
    if not os.path.isdir(ROOT) or not index:
        print("基线未建立：compliance-audit/ 或 data/verified/index.json 不存在。请先完成 P1/P2 基线。")
        return False
    if len(index) < 50:
        print(f"基线未建立（当前样本 {len(index)} 个，< 50），请先完成 P1 手工版。本次不采集。")
        return False
    return True


def discover_new(pool, index, cap=20):
    """候选 = 池中未入样者，且名字带「陪伴/伴侣/恋人/角色/聊天/倾诉…」语义 + AI 标记。

    只按下载量排序会把「抖音」这类泛娱乐 App 卷进来（它确实在描述里提过 AI），
    所以入样前先过一道可公开复核的相关性闸门，闸门规则写进 method.md §11.2。
    """
    known = {r["app_id"] for r in index}
    intent = re.compile(r"(陪伴|伴侣|恋人|男友|女友|虚拟|倾诉|树洞|心理|角色)")
    strong = re.compile(r"(伴侣|恋人|男友|女友|虚拟人|虚拟伴侣|倾诉|树洞|AI情感)")
    marker = re.compile(r"(AI|人工智能|智能|虚拟|GPT|LLM)", re.I)
    cand = []
    for k, v in pool.items():
        if k in known:
            continue
        name = v.get("trackName") or ""
        blob = name + " " + (v.get("description") or "")[:600]
        # 名称必须带陪伴语义，且 AI 标记必须在名称里；仅当名称含强伴侣语义时，
        # 才允许 AI 标记出现在描述前半段。依据是第二条四要件：模拟自然人人格 + 情感互动。
        # 这样既挡住「故事会」（陪伴但不涉 AI），也挡住「树洞/漂流瓶」（情感倾诉但真人社交）。
        if not intent.search(name):
            continue
        if marker.search(name):
            pass
        elif strong.search(name) and marker.search((v.get("description") or "")[:300]):
            pass
        else:
            continue
        cand.append((k, v))
    excluded_genres = {"Finance", "Utilities", "Productivity", "Business", "Shopping",
                       "Medical", "Navigation", "Developer Tools", "Reference"}
    neg = re.compile(r"(直播|带货|听书|口语|记账|键盘|培训|招聘|课程|题库|电商|投放|剪辑|写作|简历|附近|成人|约玩|约聊|同城)")
    cand = [(k, v) for k, v in cand
            if v.get("primaryGenreName") not in excluded_genres
            and not neg.search(v.get("trackName") or "")]
    cand.sort(key=lambda kv: -(kv[1].get("userRatingCount") or 0))
    out = []
    for k, v in cand[:cap]:
        out.append({"app_id": k, "name": v.get("trackName"),
                    "rating_count": v.get("userRatingCount") or 0,
                    "genre": v.get("primaryGenreName")})
    return out


def store_sig(rec):
    """稳定签名：版本号 | 更新日期 | 更新说明摘要 | 截图数 | 描述全文哈希。

    整页 HTML 每次都带会话/埋点字段，直接比哈希会把「没变化」误报成变化，
    所以只比会真正影响合规判定的那几个字段。"""
    parts = [
        str(rec.get("version") or ""),
        str(rec.get("currentVersionReleaseDate") or ""),
        sha(rec.get("releaseNotes") or "")[:16],
        str(len(rec.get("screenshotUrls") or [])),
        sha(rec.get("description") or ""),
    ]
    return sha("|".join(parts))


def lookup(aid, retries=2):
    num = re.sub(r"\D", "", str(aid))
    url = f"https://itunes.apple.com/lookup?id={num}&country=cn"
    last = None
    for i in range(retries + 1):
        try:
            txt, _ = fetch(url)
            d = json.loads(txt)
            return (d.get("results") or [None])[0]
        except Exception as e:  # noqa: BLE001
            last = e
            if "429" in str(e) and i < retries:
                time.sleep(15)
                continue
            raise
    raise last


def html_to_text(html):
    t = re.sub(r"(?is)<(script|style|noscript|template|svg)[^>]*>.*?</\1>", " ", html or "")
    t = re.sub(r"(?s)<!--.*?-->", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = (t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
          .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"\s+", " ", t).strip()


_SS = None


def _ss():
    """载入 crawler/store_scrape.py，复用与基线完全相同的政策抓取与正文归一逻辑。"""
    global _SS
    if _SS is None:
        import importlib.util
        path = os.path.join(ROOT, "crawler", "store_scrape.py")
        spec = importlib.util.spec_from_file_location("store_scrape", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SS = mod
    return _SS


def fetch_policy_text(url):
    """与基线同一管线：先静态抓取去标签；正文过薄再上浏览器渲染取 innerText。"""
    m = _ss()
    html = m.get_text(url)
    txt = m.html_to_text(html)
    if len(m.normalize(txt)) < 800:
        try:
            rendered = m.render_with_playwright(url)
            if rendered and len(m.normalize(rendered)) > len(m.normalize(txt)):
                txt = rendered
        except Exception:  # noqa: BLE001
            pass
    return txt


def detect_change(app, offline=False):
    """返回 (status, detail)。status ∈ changed/unchanged/offline/failed"""
    aid = app["app_id"]
    raw_fp = os.path.join(RAW, f"{aid}.json")
    if not os.path.exists(raw_fp):
        return "failed", {"reason": "raw json missing"}
    rec = json.load(open(raw_fp, encoding="utf-8"))
    if offline:
        return "unchanged", {"reason": "offline mode, skip network"}
    changes = {}
    try:
        cur = lookup(aid)
        if not cur:
            return "offline", {"reason": "lookup empty (可能已下架)", "error": "no results"}
        sig = store_sig(cur)
        if sig != rec.get("store_sig"):
            changes["store_sig"] = {"old_version": rec.get("version"),
                                    "new_version": cur.get("version"),
                                    "old_updated": rec.get("currentVersionReleaseDate"),
                                    "new_updated": cur.get("currentVersionReleaseDate")}
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "404" in msg or "Not Found" in msg:
            return "offline", {"reason": "store page 404", "error": msg}
        return "failed", {"reason": "lookup failed", "error": msg}
    pu = rec.get("privacy_policy_url")
    if pu:
        try:
            txt = fetch_policy_text(pu)
            psha = sha(txt) if len(norm(txt)) >= 50 else None
            if psha and psha != rec.get("policy_text_sha256"):
                changes["policy"] = {"old": rec.get("policy_text_sha256"),
                                     "new": psha, "chars": len(norm(txt))}
        except Exception as e:  # noqa: BLE001
            return "failed", {"reason": "policy fetch failed", "error": str(e)}
    return ("changed" if changes else "unchanged"), changes


def write_weekly(snapshot, prev, week, notes):
    os.makedirs(WEEKLY, exist_ok=True)
    fp = os.path.join(WEEKLY, f"{week}.md")
    lines = [f"# 合规达标率周度复查 {week}", "",
             f"- 运行时间：{snapshot['generated_at']}",
             f"- 样本：{snapshot['n_apps']}（新增 {notes['new']} / 变化 {notes['changed']} / 下架 {notes['offline']} / 失败 {notes['failed']}）",
             f"- 总体达标率：{snapshot['overall']}%（上期 {prev.get('overall') if prev else 'N/A'}，Δ {notes['delta_overall']}）",
             f"- 覆盖率：{snapshot['coverage']}%", ""]
    if notes["alert"]:
        lines.insert(1, "")
        lines.insert(2, "> ⚠ 需人工复核：总体变化 >10 个百分点或出现集中下架。")
    lines += ["## 逐项达标率与 Δ", "", "| 检查项 | 本期 | 上期 | Δ(pp) | 变化原因 |", "|---|---|---|---|---|"]
    for cid, it in snapshot["items"].items():
        if it["n"] == 0:
            continue
        old = (prev or {}).get("items", {}).get(cid, {}).get("rate")
        d = None if old is None else round(it["rate"] - old, 1)
        reason = ""
        if d is not None and abs(d) > 5:
            reason = notes["reasons"].get(cid, "待填：新样本结构变化 / 存量真实变化")
        lines.append(f"| {cid} {it['item'][:18]} | {it['rate']}% | {old if old is not None else '—'} | "
                     f"{d if d is not None else '—'} | {reason} |")
    lines += ["", "## 新增样本", ""]
    lines += [f"- {x['app_id']} {x['name']}（评分人数 {x['rating_count']}）" for x in notes["new_list"]] or ["- 无"]
    lines += ["", "## 变化样本", ""]
    lines += [f"- {x['app_id']} {x['name']}：{x['fields']}" for x in notes["changed_list"]] or ["- 无"]
    lines += ["", "## 下周计划", "", "- 继续跟踪变化样本的易变项；补充未覆盖平台的可观测性方案。", ""]
    open(fp, "w", encoding="utf-8").write("\n".join(lines))
    return fp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    index, cv, logs = read_state()
    if not guard(index):
        return 2
    if not (a.dry_run or a.run):
        print("请指定 --dry-run 或 --run")
        return 2

    pool_fp = os.path.join(RAW, "pool.json")
    pool = json.load(open(pool_fp, encoding="utf-8")) if os.path.exists(pool_fp) else {}
    new = discover_new(pool, index)
    apps = index[: a.limit] if a.limit else index

    plan = {"new": new, "changed": [], "offline": [], "failed": []}
    for i, app in enumerate(apps, 1):
        st, detail = detect_change(app, offline=a.offline)
        if st == "changed":
            plan["changed"].append({"app_id": app["app_id"], "name": app["name"],
                                    "fields": ",".join(detail.keys())})
        elif st == "offline":
            plan["offline"].append({"app_id": app["app_id"], "name": app["name"], **detail})
        elif st == "failed":
            plan["failed"].append({"app_id": app["app_id"], "name": app["name"], **detail})
        if i % 10 == 0:
            print(f"  ... scanned {i}/{len(apps)}")
        time.sleep(2)

    print(json.dumps({
        "mode": "dry-run" if a.dry_run else "run",
        "checklist_version": cv,
        "last_runs": [{"ts": l.get("ts"), "mode": l.get("mode"), "samples": l.get("samples")} for l in logs[-3:]],
        "samples": len(index), "new": len(new), "changed": len(plan["changed"]),
        "offline": len(plan["offline"]), "failed": len(plan["failed"]),
        "plan": plan,
    }, ensure_ascii=False, indent=1))

    if a.dry_run:
        print("\n[dry-run] 未写入任何文件。")
        return 0

    # ---- 执行模式
    t0 = time.time()
    for ch in plan["changed"]:
        app = next(x for x in index if x["app_id"] == ch["app_id"])
        fp = os.path.join(RAW, f"{ch['app_id']}.json")
        rec = json.load(open(fp, encoding="utf-8"))
        try:
            cur = lookup(ch["app_id"])
            if cur:
                for k in ("version", "currentVersionReleaseDate", "releaseNotes",
                          "description", "screenshotUrls", "trackName",
                          "averageUserRating", "userRatingCount"):
                    if k in cur:
                        rec[k] = cur[k]
                rec["store_sig"] = store_sig(cur)
            rec["collected_at"] = now()
            pu = rec.get("privacy_policy_url")
            if pu:
                ptxt = fetch_policy_text(pu)
                rec["policy_text_sha256"] = sha(ptxt) if len(norm(ptxt)) >= 50 else None
                rec["policy_chars"] = len(norm(ptxt))
                open(os.path.join(RAW, f"{ch['app_id']}.policy.txt"), "w", encoding="utf-8").write(ptxt)
            json.dump(rec, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify_rules.py"),
                            "--app", ch["app_id"], "--volatile", "--force"],
                           check=False, capture_output=True)
        except Exception as e:  # noqa: BLE001
            print(f"[run] {ch['app_id']} update failed: {e}")

    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "score.py")], check=False)
    snap = json.load(open(os.path.join(ROOT, "data", "score_report.json"), encoding="utf-8"))
    os.makedirs(SNAPS, exist_ok=True)
    year, ww, _ = datetime.now(CST).isocalendar()
    week = f"{year}-W{ww:02d}"
    prev_fp = sorted([f for f in os.listdir(SNAPS)])[-1] if os.path.isdir(SNAPS) and os.listdir(SNAPS) else None
    prev = json.load(open(os.path.join(SNAPS, prev_fp), encoding="utf-8")) if prev_fp else None
    delta = None
    if prev and prev.get("overall") is not None and snap.get("overall") is not None:
        delta = round(snap["overall"] - prev["overall"], 1)
    notes = {"new": len(new), "changed": len(plan["changed"]), "offline": len(plan["offline"]),
             "failed": len(plan["failed"]), "delta_overall": delta,
             "alert": (delta is not None and abs(delta) > 10) or len(plan["offline"]) >= 3,
             "new_list": new, "changed_list": plan["changed"],
             "reasons": {c: "存量真实变化（哈希变化后重核）" for c in
                         [x["app_id"] for x in plan["changed"]]}}
    fp = write_weekly(snap, prev, week, notes)
    json.dump(snap, open(os.path.join(SNAPS, f"{week}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "data", "audit_log.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now(), "run_id": week, "mode": "weekly",
                            "samples": len(index), "new": len(new),
                            "changed": len(plan["changed"]), "offline": len(plan["offline"]),
                            "failed": len(plan["failed"]),
                            "elapsed_s": round(time.time() - t0, 1),
                            "checklist_version": cv}, ensure_ascii=False) + "\n")
    print(f"[run] 周报已生成：{fp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
