#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
policy_extract.py — 隐私政策/用户协议结构化抽取（人工复核的前置步骤）

做三件事，全部确定性、可复跑：
  1. 按「第X章/第X条/一、二、」切分条款，输出 policy_sections.json
  2. 为每个检查项建立关键词倒排索引，输出 keyword_index.json（命中位置+片段）
  3. 供人复核时快速定位：python crawler/policy_extract.py --app ios6463076337 --item E3

注意：抽取结果只是「候选证据」，判定仍由 tools/verify_rules.py 的规则与人复核共同完成。
"""
import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
OUT = os.path.join(ROOT, "data", "verified")

ITEM_KW = {
    "A1": ["算法备案", "网信算备", "备案号"],
    "B4": ["标识", "生成合成", "水印", "AI生成"],
    "C1": ["未成年人", "未满十八", "年龄分级"],
    "C3": ["年龄", "监护人", "紧急联系人"],
    "C4": ["监护人", "家长", "青少年模式", "消费限额"],
    "C5": ["十四周岁", "不满十四", "监护人同意", "审计"],
    "C6": ["实名", "身份认证", "未成年人保护", "申诉"],
    "D1": ["禁止", "不得生成", "违规内容", "审核"],
    "D4": ["极端情绪", "自杀", "自残", "紧急联系人", "危机干预", "援助热线"],
    "E1": ["加密", "访问控制", "权限"],
    "E2": ["共享", "第三方", "委托处理", "对外提供"],
    "E3": ["复制", "导出", "删除", "注销"],
    "E4": ["模型训练", "用于训练", "改进模型", "单独同意"],
    "F2": ["停止运营", "终止服务", "提前公告"],
    "F3": ["投诉", "申诉", "工作日", "处理时限"],
    "F4": ["老年", "适老", "长辈"],
    "F5": ["用户协议", "服务协议"],
    "F6": ["生效", "更新日期", "联系方式"],
    "G1": ["医疗", "健康", "诊断"],
    "G2": ["金融", "理财", "投资", "借贷"],
}


def norm(t):
    import unicodedata
    t = unicodedata.normalize("NFKC", t or "")
    return "\n".join(re.sub(r"[ \t\u3000]+", " ", ln).strip() for ln in t.splitlines() if ln.strip())


def split_sections(text):
    pat = re.compile(r"(?m)^(第[一二三四五六七八九十百]+[章节条]|[一二三四五六七八九十]+、|\d+[.、]\s*\S{2,20}$)")
    marks = [(m.start(), m.group(0)) for m in pat.finditer(text)]
    if not marks:
        return [{"title": "全文", "text": text}]
    out = []
    for i, (pos, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        out.append({"title": title, "text": text[pos:end].strip()})
    return out


def build(app_id):
    pol_fp = os.path.join(RAW, f"{app_id}.policy.txt")
    if not os.path.exists(pol_fp):
        return None
    text = norm(open(pol_fp, encoding="utf-8").read())
    secs = split_sections(text)
    idx = {}
    for item, kws in ITEM_KW.items():
        hits = []
        for kw in kws:
            for m in re.finditer(re.escape(kw), text):
                s = max(0, m.start() - 60)
                hits.append({"kw": kw, "pos": m.start(),
                             "snippet": text[s:m.start() + 90].replace("\n", " ")})
        if hits:
            idx[item] = hits[:6]
    app_dir = os.path.join(OUT, app_id)
    os.makedirs(app_dir, exist_ok=True)
    json.dump({"app_id": app_id, "chars": len(text), "sections": secs},
              open(os.path.join(app_dir, "policy_sections.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"app_id": app_id, "chars": len(text), "index": idx},
              open(os.path.join(app_dir, "keyword_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return {"app_id": app_id, "chars": len(text), "sections": len(secs), "items_hit": len(idx)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=None)
    ap.add_argument("--item", default=None)
    a = ap.parse_args()
    if a.app and a.item:
        fp = os.path.join(OUT, a.app, "keyword_index.json")
        idx = json.load(open(fp, encoding="utf-8"))["index"]
        for h in idx.get(a.item, []):
            print(f"[{h['kw']}] …{h['snippet']}…")
        return
    sample = json.load(open(os.path.join(RAW, "final_sample.json"), encoding="utf-8"))["sampled"]
    ids = [a.app] if a.app else [s["app_id"] for s in sample]
    ok = 0
    for aid in ids:
        r = build(aid)
        if r:
            ok += 1
            print(f"[policy] {aid} {r['chars']}字 {r['sections']}节 命中{r['items_hit']}项")
    print(f"[policy] done {ok}/{len(ids)}")


if __name__ == "__main__":
    main()
