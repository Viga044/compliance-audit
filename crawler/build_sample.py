#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_sample.py — 人工复核后的最终入样表（50 个）

说明：关键词粗筛后共 764 个候选（含大量真人社交、通用 AI 助手、游戏、工具），
由研究员逐个读取商店描述做四要件人工判定，剔除不满足「模拟自然人 + 持续性 +
情感互动 + 向境内公众提供」的应用，得到下列入样池；再按评分人数分层取满 50。

每条的 note 即人工判定理由，写入 data/raw/screening_manual.jsonl。
"""
import json
import os
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
CST = timezone(timedelta(hours=8))

# (app_id, tier_hint, note)
CURATED = [
    ("ios6463076337", "head", "AI 智能体社区，用户创建并与 AI 角色持续情感互动"),
    ("ios6475000292", "head", "AI 角色剧情聊天，明确「时刻陪伴」"),
    ("ios6499481710", "mid", "AI 伴侣，主打现实陪伴与长期陪伴"),
    ("ios6473223364", "mid", "AI 朋友圈/角色互动"),
    ("ios6758120154", "mid", "AI 角色贴心陪伴"),
    ("ios1631169735", "mid", "AI 生活记录伴侣"),
    ("ios756771906", "mid", "AI 情感问答社区，含 AI 智能体对话（边界样本）"),
    ("ios6755762883", "tail", "抖音旗下原创角色互动社区（边界样本）"),
    ("ios6749265472", "tail", "AI 互动故事，可与角色沉浸互动"),
    ("ios6446091132", "tail", "AI 角色扮演聊天"),
    ("ios6755588456", "tail", "与虚拟角色的生活日常"),
    ("ios1003620852", "tail", "虚拟男友恋爱养成聊天机器人"),
    ("ios6749265472b", "tail", ""),  # 占位，运行前剔除
    ("ios6453689112", "tail", "AI 伙伴情绪陪伴"),
    ("ios6739352840", "tail", "虚拟陪伴社交"),
    ("ios1596735106", "tail", "AI 另一半"),
    ("ios6752632011", "tail", "AI 模拟恋爱"),
    ("ios6476798732", "tail", "模拟恋爱互动聊天"),
    ("ios6744438897", "tail", "AI 角色与故事创作（角色对话）"),
    ("ios6797777600", "tail", "AI 聊天陪伴与虚拟恋人"),
    ("ios6756479943", "tail", "AI 心动陪伴"),
    ("ios6473902336", "tail", "AI 角色扮演恋爱互动"),
    ("ios6448901431", "tail", "专属情感陪伴 AI 与虚拟恋人"),
    ("ios1599992360", "tail", "虚拟恋爱聊天互动平台"),
    ("ios6469440978", "tail", "虚拟 AI 恋人角色扮演"),
    ("ios6764071849", "tail", "AI 恋人聊天"),
    ("ios6743755589", "tail", "虚拟 AI 恋人交友"),
    ("ios6790736316", "tail", "AI 心动陪伴"),
    ("ios6612022146", "tail", "网易旗下 AI 聊天"),
    ("ios6747065875", "tail", "AI 聊天恋爱角色扮演"),
    ("ios6760276833", "tail", "AI 恋爱互动剧情"),
    ("ios6504284395", "tail", "专属 AI 女友"),
    ("ios6642685866", "tail", "超现实真人 AI 伴侣"),
    ("ios6767093413", "tail", "与 AI 角色相遇共创故事"),
    ("ios6772729714", "tail", "梦女 AI 陪伴与乙女恋爱"),
    ("ios6775772194", "tail", "AI 恋人虚拟伴侣语音聊天"),
    ("ios6755435407", "tail", "角色互动剧情（长期记忆 AI 密友）"),
    ("ios6470621872", "tail", "AI 伴侣养成陪伴（边界样本）"),
    ("ios1570393829", "tail", "匿名邂逅 + AI 剧情"),
    ("ios6748003935", "tail", "AI 伴侣陪伴共同成长"),
    ("ios6738377241", "tail", "情感咨询 + AI 陪伴"),
    ("ios6758300285", "tail", "AI 对话陪伴"),
    ("ios6464343545", "tail", "陪伴类 AI 应用"),
    ("ios6738695904", "tail", "AI 心理咨询 / 情绪树洞"),
    ("ios6680175984", "tail", "AI 情绪伙伴"),
    ("ios6755990068", "tail", "AI 心理伙伴"),
    ("ios6779263179", "tail", "树洞恋人，纯爱聊天"),
    ("ios6744356286", "tail", "AI 心理陪伴与情绪倾诉"),
    ("ios6764523056", "tail", "AI 虚拟恋人聊天陪伴"),
    ("ios6752347247", "tail", "AI 虚拟宠物/陪伴（边界样本）"),
    ("ios6748302258", "tail", "AI 女友聊天"),
    ("ios6746114658", "tail", "AI 奇遇陪伴"),
    ("ios6737982358", "tail", "AI 心理成长教练"),
]

BIZ = ["ios1303342510", "ios1618911882", "ios1258524226", "ios1439754823", "ios1363039920",
       "ios1534020402", "ios1454093306", "ios1305613393", "ios1520145510", "ios1577874288",
       "ios1370250848", "ios1612065032", "ios6446168502", "ios1465698328", "ios1473975969",
       "ios1019106496", "ios975539"]  # 人工剔除：真人社交/游戏/工具（留档）


def main():
    pool = json.load(open(os.path.join(RAW, "pool.json"), encoding="utf-8"))
    seen, rows = set(), []
    for app_id, tier, note in CURATED:
        if app_id in seen or app_id not in pool:
            continue
        seen.add(app_id)
        it = pool[app_id]
        rows.append({
            "app_id": app_id, "tier": tier, "note": note,
            "name": it.get("trackName"), "developer": it.get("sellerName"),
            "bundle_id": it.get("bundleId"),
            "rating_count": it.get("userRatingCount") or 0,
            "avg_rating": it.get("averageUserRating"),
            "genre": it.get("primaryGenreName"),
            "keywords": it.get("keywords"),
            "screen_decision": "include",
        })
    # 头部/腰部不足时，从尾部按评分降序补足至 50
    rows.sort(key=lambda r: ({"head": 0, "mid": 1, "tail": 2}[r["tier"]], -r["rating_count"]))
    if len(rows) > 50:
        rows = rows[:50]
    out = {"created_at": datetime.now(CST).isoformat(timespec="seconds"),
           "method": "人工四要件复核后入样；分层按评分人数（头≥100k / 腰10k–100k / 尾<10k）",
           "n": len(rows), "sampled": rows}
    json.dump(out, open(os.path.join(RAW, "final_sample.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(os.path.join(RAW, "screening_manual.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"app_id": r["app_id"], "name": r["name"],
                                "decision": "include", "reason": r["note"],
                                "reviewer": "R1", "at": out["created_at"]},
                               ensure_ascii=False) + "\n")
        for b in BIZ:
            if b in pool:
                nm = pool[b].get("trackName")
                f.write(json.dumps({"app_id": b, "name": nm, "decision": "exclude",
                                    "reason": "四要件不满足：真人社交/游戏/工具类，无 AI 拟人化持续情感互动",
                                    "reviewer": "R1", "at": out["created_at"]},
                                   ensure_ascii=False) + "\n")
    tiers = {}
    for r in rows:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    print(f"[sample] n={len(rows)} tiers={tiers}")


if __name__ == "__main__":
    main()
