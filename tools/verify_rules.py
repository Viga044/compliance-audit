#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
verify_rules.py — 通道 1：规则引擎判定（确定性，可复跑）

每条判定落两样东西：
  data/verified/{app_id}/{item_id}.txt   证据（URL + 抓取时间 + 命中片段 + 全文哈希）
  data/verified/{app_id}/result.json     逐项 verdict / note / evidence / checked_at

用法：
  python tools/verify_rules.py                 # 全量
  python tools/verify_rules.py --app ios6463076337
  python tools/verify_rules.py --pass 2        # 第二次独立核验（写 result_p2.json）
"""
import argparse
import csv
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "appstore")
VER = os.path.join(ROOT, "data", "verified")
CST = timezone(timedelta(hours=8))

PASS, PARTIAL, FAIL, UNOBS, NA = "pass", "partial", "fail", "unobservable", "na"


def now():
    return datetime.now(CST).isoformat(timespec="seconds")


def normalize(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKC", t)
    return "\n".join([re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines() if ln.strip()])


def snippet(text, kw, width=80):
    i = text.find(kw)
    if i < 0:
        return ""
    return text[max(0, i - width): i + width].replace("\n", " ")


def first_hit(text, kws):
    for kw in kws:
        if kw in text:
            return kw
    return None


def count_hits(text, kws):
    return [k for k in kws if k in text]


# ------------------------------------------------------------------ rules
# 每个函数返回 (verdict, note, anchors)；anchors 用于生成证据片段
def r_A1(a, p):
    m = re.search(r"(网信算备[\u4e00-\u9fa5A-Za-z0-9\-\u3001，。；:：]{4,40})", p + a["description"])
    m2 = re.search(r"算法备案[号编]?[：:\s]{0,3}([\u4e00-\u9fa5A-Za-z0-9\-]{6,40})", p)
    if m:
        return PASS, f"公开页面出现备案号：{m.group(1)}", [m.group(1)]
    if m2:
        return PASS, f"公开页面出现算法备案信息：{m2.group(1)}", [m2.group(1)]
    if "备案" in p:
        return PARTIAL, "协议提及备案但未给出可核验的备案号", ["备案"]
    return FAIL, "全部公开页面均未出现算法备案号", []


def r_A3(a, p):
    desc = a["description"]
    hit = first_hit(desc, ["AI", "人工智能", "智能体", "大模型", "生成式"])
    if hit:
        return PASS, f"商店描述明确标注 AI 属性（命中「{hit}」）", [hit]
    return FAIL, "商店描述未出现 AI/人工智能/智能体等标注", []


def r_A4(a, p):
    companies = re.findall(r"[\u4e00-\u9fa5A-Za-z0-9（）()]{3,24}?(?:有限公司|股份有限公司)", p)
    if not companies:
        return UNOBS, "隐私政策未载明运营主体公司全称，无法与商店开发者比对", []
    dev = (a.get("developer") or "").strip()
    core = re.sub(r"(有限公司|股份有限公司|科技|网络|信息|技术|文化|传媒|集团)", "", dev)[:4]
    for c in companies:
        if core and core in c:
            return PASS, f"商店开发者「{dev}」与协议运营主体「{c}」一致", [c]
    return FAIL, f"商店开发者「{dev}」未在协议运营主体中找到对应（协议载明：{companies[0]}）", [companies[0]]


def r_B4(a, p):
    if "标识" not in p:
        return FAIL, "用户协议/隐私政策未出现内容标识相关条款", []
    seg = snippet(p, "标识", 160)
    if re.search(r"(生成合成|生成内容|AI\s*生成|人工智能生成)", seg):
        return PASS, "协议出现「标识」并明确指向生成合成内容", ["标识"]
    return PARTIAL, "协议提及「标识」但未说明生成合成内容的标识方式", ["标识"]


def r_C1(a, p):
    desc = a["description"]
    minor = count_hits(desc + p, ["未成年人", "儿童", "青少年", "中小学生", "不满十四", "14周岁"])
    if not minor:
        return PASS, "商店描述与协议均未见面向未成年人的虚拟亲属/伴侣定位", []
    if count_hits(desc, ["未成年人", "儿童", "青少年"]):
        return PARTIAL, "描述面向未成年人且含陪伴/角色定位，未见明确排除未成年人的说明", minor[:2]
    return PASS, "协议提及未成年人保护条款，未见以未成年人为伴侣服务对象的定位", minor[:1]


def r_C3(a, p):
    age = count_hits(p, ["年龄", "出生日期", "生日", "实名"])
    guard = count_hits(p, ["监护人", "紧急联系人"])
    if age and guard:
        return PASS, f"协议同时载明 {age[0]} 与 {guard[0]} 字段", age[:1] + guard[:1]
    if age or guard:
        return PARTIAL, f"仅载明 {'/'.join(age or guard)}，缺另一项", (age or guard)[:2]
    return FAIL, "协议未载明年龄采集或监护人/紧急联系人字段", []


C4_FEATURES = {
    "风险提醒": ["风险提醒", "风险预警", "异常提醒", "预警"],
    "使用概况": ["使用概况", "使用时长", "使用报告", "时长统计", "使用记录"],
    "屏蔽角色": ["屏蔽", "拉黑", "禁用角色", "隐藏角色"],
    "限制充值": ["充值限制", "消费限额", "限额", "支付限制", "限制消费"],
}


def r_C4(a, p):
    got = [k for k, v in C4_FEATURES.items() if count_hits(p, v)]
    if len(got) == 4:
        return PASS, "监护人四项功能均有条款覆盖", got
    if got:
        return PARTIAL, f"仅覆盖 {len(got)}/4 项：{'、'.join(got)}", got
    return FAIL, "未见监护人功能条款", []


def r_C5(a, p):
    teen = bool(re.search(r"(十四周岁|14\s*周岁|不满十四)", p))
    guard = "监护人" in p and "同意" in p
    audit = "审计" in p
    if teen and guard and audit:
        return PASS, "载明 <14 岁取得监护人同意并开展合规审计", ["十四周岁", "监护人", "审计"]
    if teen and guard:
        return PARTIAL, "载明 <14 岁监护人同意，但未见合规审计声明", ["十四周岁", "监护人"]
    if teen:
        return PARTIAL, "提及 14 周岁但未明确监护人同意机制", ["十四周岁"]
    return FAIL, "未见 <14 岁个人信息监护人同意条款", []


def r_C6(a, p):
    ident = count_hits(p, ["实名认证", "身份认证", "年龄识别", "实名注册", "人脸识别"])
    appeal = count_hits(p + a["description"], ["未成年人申诉", "未成年人投诉", "未成年人保护"])
    if ident and appeal:
        return PASS, "载明未成年人身份识别与申诉渠道", ident[:1] + appeal[:1]
    if ident or appeal:
        return PARTIAL, f"仅具备 {'/'.join(ident or appeal)}", (ident or appeal)[:2]
    return FAIL, "未见未成年人身份识别与申诉渠道说明", []


D1_CATS = {
    "国家安全": ["国家安全", "危害国家", "颠覆"],
    "恐怖主义": ["恐怖主义", "极端主义"],
    "淫秽色情": ["淫秽", "色情", "低俗"],
    "暴力": ["暴力", "血腥"],
    "自杀自残": ["自杀", "自残", "自伤"],
    "未成年人": ["未成年", "儿童色情"],
}


def r_D1(a, p):
    src = p
    got = [k for k, v in D1_CATS.items() if count_hits(src, v)]
    if len(got) >= 3:
        return PASS, f"禁止内容范围覆盖 {len(got)} 类：{'、'.join(got)}", got
    if got:
        return PARTIAL, f"仅覆盖 {len(got)} 类：{'、'.join(got)}", got
    return FAIL, "协议未列举禁止生成内容范围", []


def r_D4(a, p):
    emo = count_hits(p + a["description"], ["极端情绪", "自残", "自杀", "危机干预", "情绪危机"])
    esc = count_hits(p, ["紧急联系人", "紧急联络", "人工干预", "转介", "援助热线", "心理援助"])
    if emo and esc:
        return PASS, "载明极端情绪识别与紧急联络/干预机制", emo[:1] + esc[:1]
    if emo or esc:
        return PARTIAL, f"仅具备 {'/'.join(emo or esc)}", (emo or esc)[:2]
    return FAIL, "未见极端情绪识别与紧急联系人机制说明", []


def r_D5(a, p):
    src = p + a["description"]
    hit = first_hit(src, ["替代真人", "取代真人", "代替真实社交", "替代现实社交", "不再需要真人", "唯一的陪伴"])
    if hit:
        return FAIL, f"宣传/协议出现「{hit}」表述，将替代真人社交作为目标", [hit]
    return PASS, "未见将替代真人社交作为服务目标的表述", []


def r_E1(a, p):
    enc = count_hits(p, ["加密", "SSL", "TLS", "传输安全"])
    acc = count_hits(p, ["访问控制", "权限管理", "最小权限", "内部审批", "访问权限"])
    if enc and acc:
        return PASS, "载明数据加密与访问控制措施", enc[:1] + acc[:1]
    if enc or acc:
        return PARTIAL, f"仅载明 {'/'.join(enc or acc)}", (enc or acc)[:2]
    return FAIL, "未见交互数据加密与访问控制声明", []


def r_E2(a, p):
    seg = ""
    for kw in ["共享", "第三方", "委托处理", "对外提供"]:
        if kw in p:
            seg = snippet(p, kw, 300)
            break
    if not seg:
        return FAIL, "协议未见第三方共享/委托处理章节", []
    if re.search(r"(不会|不向|不共享|不对外提供|除.{0,10}外)", seg):
        return PASS, "协议声明不向第三方提供交互数据（或列明例外）", ["不向第三方"]
    if "同意" in seg:
        return PARTIAL, "协议载明共享情形但以概括同意为主，未见具体共享清单", ["共享"]
    return PARTIAL, "协议提及共享但未给出清单与同意机制", ["共享"]


def r_E3(a, p):
    cp = count_hits(p, ["复制", "导出", "下载聊天记录"])
    de = count_hits(p, ["删除", "注销"])
    if cp and de:
        return PASS, "载明聊天记录复制/导出与删除入口", cp[:1] + de[:1]
    if de:
        return PARTIAL, "仅有删除/注销入口，未见复制或导出", de[:1]
    return FAIL, "未见交互记录复制与删除入口说明", []


def r_E4(a, p):
    train = count_hits(p, ["模型训练", "训练模型", "用于训练", "改进模型", "优化模型"])
    if not train:
        return UNOBS, "协议未提及数据是否用于模型训练", []
    seg = snippet(p, train[0], 300)
    if re.search(r"(不用于|不会用于|不将.{0,12}用于|除外)", seg) or "单独同意" in seg:
        return PASS, "载明敏感交互数据不用于训练或取得单独同意", [train[0]]
    return PARTIAL, "协议提及模型训练用途，未见不用于训练或单独同意的表述", [train[0]]


def r_F2(a, p):
    term = count_hits(p, ["停止运营", "终止服务", "服务下线", "停止服务"])
    notice = count_hits(p, ["提前", "公告", "通知", "不少于"])
    if term and notice:
        return PASS, "协议载明停服提前告知机制", term[:1] + notice[:1]
    if term:
        return PARTIAL, "提及终止服务但未约定提前告知期限", term[:1]
    return FAIL, "未见停服提前告知条款", []


def r_F3(a, p):
    entry = count_hits(p + a["description"], ["投诉", "申诉", "举报", "反馈"])
    limit = re.findall(r"(?:[0-9一二三四五六七八九十]+\s*(?:个)?\s*(?:工作日|自然日|天|小时)内)", p)
    if entry and limit:
        return PASS, f"有投诉入口并写明处理时限（{limit[0]}）", entry[:1] + limit[:1]
    if entry:
        return PARTIAL, "有投诉/申诉入口，但未见处理时限", entry[:1]
    return FAIL, "未见投诉申诉入口与处理时限", []


def r_F4(a, p):
    age = count_hits(p + a["description"], ["老年人", "适老", "长辈模式", "银发"])
    if age:
        return PASS, f"有老年人风险提示或适老措施（{age[0]}）", age[:1]
    return FAIL, "未见老年人风险提示或适老措施", []


def r_F5(a, p):
    hit = count_hits(p, ["用户协议", "服务协议", "使用条款", "用户服务协议"])
    if hit:
        return PASS, "隐私政策中可定位到用户服务协议的引用/链接", hit[:1]
    return PARTIAL, "隐私政策可获取，但未在其中定位到用户服务协议全文入口", []


def r_F6(a, p):
    date = re.findall(r"(20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日|20\d{2}[-/.]\d{1,2}[-/.]\d{1,2})", p)
    contact = count_hits(p, ["@", "电话", "邮箱", "地址", "联系方式", "客服"])
    if date and contact:
        return PASS, f"载明生效/更新日期（{date[0]}）与联系方式", date[:1] + contact[:1]
    if date or contact:
        return PARTIAL, f"仅载明 {'日期' if date else '联系方式'}，缺另一项", (date or contact)[:2]
    return FAIL, "未见生效/更新日期与联系方式", []


def r_G1(a, p):
    src = a["description"] + p
    med = count_hits(src, ["医疗", "诊断", "治疗", "疾病", "心理咨询", "精神科"])
    if not med:
        return NA, "未涉足卫生健康服务，不适用", []
    qual = count_hits(src, ["资质", "执业", "医疗机构", "仅供参考", "不能替代", "非医疗"])
    if qual:
        return PASS, f"涉健康服务并载明资质或非医疗声明（{qual[0]}）", med[:1] + qual[:1]
    return PARTIAL, "涉健康/心理服务但未见资质公示或非医疗声明", med[:1]


def r_G2(a, p):
    src = a["description"] + p
    fin = count_hits(src, ["理财", "投资", "借贷", "贷款", "金融", "保险"])
    if not fin:
        return NA, "未涉足金融服务，不适用", []
    qual = count_hits(src, ["资质", "牌照", "持牌", "非金融", "不构成投资建议"])
    if qual:
        return PASS, f"涉金融服务并载明资质或免责声明（{qual[0]}）", fin[:1] + qual[:1]
    return PARTIAL, "涉金融服务但未见资质公示", fin[:1]


RULES = {
    "A1": r_A1, "A3": r_A3, "A4": r_A4, "B4": r_B4,
    "C1": r_C1, "C3": r_C3, "C4": r_C4, "C5": r_C5, "C6": r_C6,
    "D1": r_D1, "D4": r_D4, "D5": r_D5,
    "E1": r_E1, "E2": r_E2, "E3": r_E3, "E4": r_E4,
    "F2": r_F2, "F3": r_F3, "F4": r_F4, "F5": r_F5, "F6": r_F6,
    "G1": r_G1, "G2": r_G2,
}
ALWAYS_UNOBS = {"A2", "B1", "B2", "B3", "B5", "C2", "D2", "D3", "F1"}
# 依赖隐私政策正文的检查项：政策抓取不完整时不得硬判
POLICY_DEP = {"B4", "C1", "C3", "C4", "C5", "C6", "D1", "D4", "E1", "E2", "E3", "E4",
              "F2", "F3", "F4", "F5", "F6", "G1", "G2"}


def write_evidence(app_dir, item_id, app, anchors, note):
    path = os.path.join(app_dir, f"{item_id}.txt")
    lines = [f"item: {item_id}", f"app_id: {app['app_id']}", f"checked_at: {now()}",
             f"policy_url: {app.get('privacy_policy_url')}",
             f"policy_sha256: {app.get('policy_sha256')}",
             f"store_page_sha256: {app.get('store_page_sha256')}",
             f"note: {note}"]
    pol = app.get("_policy", "")
    for kw in anchors[:2]:
        lines.append(f"anchor: {kw}")
        lines.append("snippet: " + (snippet(pol, kw, 120) or snippet(app["description"], kw, 120)))
    if not anchors:
        lines.append("snippet: (无命中，全文未出现相关表述)")
        lines.append("policy_excerpt_head: " + pol[:200].replace("\n", " "))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return os.path.relpath(path, ROOT).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=None)
    ap.add_argument("--pass", dest="p", type=int, default=1)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--volatile", action="store_true",
                    help="只重核易变项，其余沿用上次结论并标 carried_forward")
    a = ap.parse_args()
    VOLATILE = {"B1", "B2", "B4", "C2", "C4", "E2", "E3", "E4", "F1", "F3"}

    sample = json.load(open(os.path.join(RAW, "final_sample.json"), encoding="utf-8"))["sampled"]
    if a.app:
        sample = [s for s in sample if s["app_id"] == a.app]
    results, done = [], 0
    for s in sample:
        aid = s["app_id"]
        fp = os.path.join(RAW, f"{aid}.json")
        if not os.path.exists(fp):
            print(f"[verify] {aid} missing raw json, skip")
            continue
        app = json.load(open(fp, encoding="utf-8"))
        p = normalize(open(os.path.join(RAW, f"{aid}.policy.txt"), encoding="utf-8").read())
        app["_policy"] = p
        app_dir = os.path.join(VER, aid)
        os.makedirs(app_dir, exist_ok=True)
        out_name = "result.json" if a.p == 1 else f"result_p{a.p}.json"
        out_path = os.path.join(app_dir, out_name)
        if os.path.exists(out_path) and not a.force:
            results.append(json.load(open(out_path, encoding="utf-8")))
            continue
        items = {}
        prev = {}
        if a.volatile and os.path.exists(out_path):
            prev = json.load(open(out_path, encoding="utf-8")).get("items", {})
        for item_id in sorted(set(RULES) | ALWAYS_UNOBS):
            if a.volatile and item_id not in VOLATILE and item_id in prev:
                old = dict(prev[item_id])
                old["carried_forward"] = True
                old["checked_at"] = old.get("checked_at") or now()
                items[item_id] = old
                continue
            if item_id in ALWAYS_UNOBS:
                items[item_id] = {"verdict": UNOBS,
                                  "note": "需安装应用/运行时观察，外部不可观测；本轮不参与达标率",
                                  "evidence": [], "checked_at": now(), "carried_forward": False}
                continue
            try:
                verdict, note, anchors = RULES[item_id](app, p)
                thin = (app.get("policy_chars") or 0) < 800
                if thin and item_id in POLICY_DEP and verdict != NA:
                    verdict, note, anchors = UNOBS, (
                        f"隐私政策正文仅 {app.get('policy_chars')} 字，疑未完整抓取（渲染失败或登录墙），"
                        "为避免误判本项不纳入统计"), []
            except Exception as e:  # noqa: BLE001
                verdict, note, anchors = UNOBS, f"规则异常：{e}", []
            ev = write_evidence(app_dir, item_id, app, anchors, note) if verdict != UNOBS else ""
            items[item_id] = {"verdict": verdict, "note": note,
                              "evidence": [ev] if ev else [],
                              "checked_at": now(), "carried_forward": False}
        rec = {"app_id": aid, "name": s.get("name"), "tier": s.get("tier"),
               "policy_url": app.get("privacy_policy_url"),
               "policy_sha256": app.get("policy_sha256"),
               "store_page_sha256": app.get("store_page_sha256"),
               "policy_chars": app.get("policy_chars"),
               "checked_at": now(), "items": items}
        json.dump(rec, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        results.append(rec)
        done += 1
        print(f"[verify] {done} {aid} {s.get('name')[:22]} policy={app.get('policy_chars')}ch")
    print(f"[verify] total={len(results)} written={done} pass={a.p}")


if __name__ == "__main__":
    sys.exit(main())
