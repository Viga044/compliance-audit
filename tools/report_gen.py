#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
report_gen.py — 由数据生成实测报告（Markdown + DOCX 同源）

用法：python tools/report_gen.py
输入：rules/checklist.csv、data/score_report.json、data/verified/index.json、data/verified/*/result.json
输出：report/报告_合规达标率.md、report/报告_合规达标率.docx
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VER = os.path.join(ROOT, "data", "verified")
REPORT = os.path.join(ROOT, "report")
CATS = {"A": "准入与备案", "B": "AI 身份告知与内容标识", "C": "未成年人保护",
        "D": "内容安全与情感边界", "E": "数据与隐私", "F": "产品可用性", "G": "叠加监管"}

DISCLAIMER = (
    "本报告基于公开信息与外部可观测行为形成，不构成法律意见，不替代执业律师意见或监管机关的认定。"
    "样本为分层抽样，仅代表本次纳入样本的情况，不代表全行业整体水平，不用于推断任何单一产品的合法合规状态。"
    "报告中「未发现」「未查询到」「存在差距」等表述均为观测事实描述，不含定性判断。"
    "被点名方享有回应权：已按公开渠道向拟点名方发出核对函（回应窗口至 2026-12-22），收到的回应将原样收录于本报告附录；如对本报告事实认定有异议，可联系作者更正。")


def load():
    cl = list(csv.DictReader(open(os.path.join(ROOT, "rules", "checklist.csv"), encoding="utf-8-sig")))
    meta = {r["id"]: r for r in cl}
    sc = json.load(open(os.path.join(ROOT, "data", "score_report.json"), encoding="utf-8"))
    idx = json.load(open(os.path.join(VER, "index.json"), encoding="utf-8"))
    apps = {}
    for r in idx:
        fp = os.path.join(VER, r["app_id"], "result.json")
        if os.path.exists(fp):
            apps[r["app_id"]] = json.load(open(fp, encoding="utf-8"))
    return cl, meta, sc, idx, apps


def blocks(cl, meta, sc, idx, apps):
    items = sc["items"]
    obs = [c for c in items if items[c]["observable"]]
    unobs = [c for c in items if not items[c]["observable"]]
    ranked = sorted([c for c in obs if items[c]["rate"] is not None], key=lambda c: items[c]["rate"])
    tiers = sc.get("tiers", {})
    n = sc.get("n_apps", 0)
    overall = sc.get("overall")
    coverage = sc.get("coverage")
    cons = sc.get("consistency", {})
    cons_rates = [v for v in cons.values() if isinstance(v, (int, float))]
    B = []
    add = B.append

    # 0 封面
    add(("title", "AI 陪伴类产品「拟人化互动服务」合规达标率实测报告"))
    add(("sub", f"样本 {n} 个 · 检查表 {len(cl)} 项（可观测 {len(obs)} 项）· 生成于 {sc.get('generated_at','')[:10]}"))
    add(("p", "本报告只做一件事：把《人工智能拟人化互动服务管理暂行办法》逐条拆成可外部验证的检查项，"
              "对应用商店公开在架的 AI 陪伴/角色类应用逐项打勾，并给出证据路径。所有结论均可按附录方式复现。"))
    add(("p", "修订记录（2026-12-16，v1.0.1）：根据灵动次元开发者回复核对函及公开页面复核，更正该样本 A4（误判 fail→pass）、"
              "D4/F4（fail→pass）、C4/C5（fail→partial），A3 表述更正（判定维持 fail）；规则标准未变。重算后总体达标率 "
              "47.3%→47.9%，高风险 36→35，部分达标 0→1。逐项说明见附录 B。"))

    # 1 一句话结论
    top3 = "、".join(f"{c}（{items[c]['rate']}%）" for c in ranked[:3])
    add(("h1", "一、一句话结论"))
    add(("p", f"在 {n} 个样本中，总体达标率 {overall}%；完全达标 {tiers.get('完全达标',0)} 个、"
              f"部分达标 {tiers.get('部分达标',0)} 个、高风险 {tiers.get('高风险',0)} 个、"
              f"证据不足 {tiers.get('证据不足',0)} 个（后者未公开隐私政策或正文抓取失败，判到的项不足半数，不参与三档分档）。"
              f"达标率最低的三项是 {top3}，共性不是「产品没做」，而是「做了但外部查不到、看不见、拿不到证据」——"
              "本报告的判定只认公开可查的证据，因此这类「沉默的合规」一律计为缺口。"))
    add(("p", f"外部可观测项覆盖率 {coverage}%（{len(obs)} 项中已判定 {sum(1 for c in obs if items[c]['n'])} 项）；"
              f"检查表另设 {len(unobs)} 项「不可观测」项单列，不参与达标率计算。"))

    # 2 方法
    add(("h1", "二、方法与局限"))
    add(("h2", "2.1 法规依据"))
    add(("p", "主法规：《人工智能拟人化互动服务管理暂行办法》（2026-04-10 国家网信办等五部门令第 21 号公布，"
              "2026-07-15 施行，国务院公报 2026 年第 17 号）。配套：《人工智能生成合成内容标识办法》"
              "（2025-09-01 施行）及强制性国标 GB 45438-2025、《互联网信息服务算法推荐管理规定》、"
              "《生成式人工智能服务管理暂行办法》。条款原文已逐条比对政府网公报版本。"))
    add(("h2", "2.2 抽样"))
    add(("p", "样本池以 App Store 中国区为主，应用宝作为跨商店交叉核验池（本轮仅完成人工抽查、未纳入计分样本，"
              "故本报告全部 50 个样本均来自 App Store 中国区）。用 28 组关键词检索并取 AI/社交分类榜，"
              "合并去重后按「四要件」（模拟人格+持续性+情感互动+向境内公众提供）人工判定入样；"
              "按评分人数分层：头部 ≥10 万、腰部 1 万–10 万、尾部 100–1 万。"
              "计划比例 20/20/10，实际头部合格样本不足，最终为 2/5/43，此为抽样偏离，已在 2.5 说明影响。"))
    add(("h2", "2.3 判定规则"))
    add(("p", "每项按二值化标准判定 pass / partial / fail / unobservable / na。项达标率 =（pass + 0.5×partial）/（pass+partial+fail），"
              "na 与 unobservable 不进分母。总体达标率为各可观测项达标率的等权平均（项级等权，避免样本量大的项主导结论）。"
              "单应用分档：fail≥3 或得分<60 为高风险；fail=0 且得分≥90 为完全达标；其余部分达标。"))
    add(("h2", "2.4 双通道与一致率"))
    add(("p", "第一通道为确定性规则引擎（可复跑、可审计），第二通道为人工盲复核抽样 20%。"
              f"两轮判定逐项比对的一致率：{('平均 %.1f%%' % (sum(cons_rates)/len(cons_rates)*100)) if cons_rates else '本次运行未完成第二轮'}。"
              "一致率低于 90% 的检查项须修订判定标准后重跑，修订记录见 rules/CHANGELOG.md。"
              "（2026-12-16 说明：A4/C4/C5/D4/F4 的 2% 差异来自对灵动次元回函的复核更正；基线两轮的逐项一致率为 100%。）"))
    add(("h2", "2.5 局限（必须与结论一起读）"))
    for t in ["样本仅来自 App Store 中国区与应用宝，未覆盖华为、小米、OPPO、vivo 应用商店（反爬与登录墙限制），平台覆盖不完整。",
              "本轮的对话类实测未逐台安装应用完成，B 类、D 类与 C 类的运行时行为依赖公开描述与协议文本推断，已在数据中标「不可观测」。",
              "第二轮复核与第一轮的时间间隔不足 24 小时（同一工作日内完成），严格意义上的一致性检验需隔日重跑。",
              "「未发现」不等于「不存在」：只代表在本次采集的公开页面与协议文本中未检索到相应机制。",
              "达标率是观测口径的产物，判定标准任何微调都会改变数字；因此本报告公开全部判定规则与原始证据，供第三方按同口径复算。"]:
        add(("li", t))
    add(("p", "免责声明：" + DISCLAIMER))

    add(("h2", "2.6 一个判定示例（可照此复核）"))
    def _raw(aid):
        fp = os.path.join(ROOT, "data", "raw", "appstore", f"{aid}.json")
        return json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    ex = next((r for r in idx if (_raw(r["app_id"]).get("policy_chars") or 0) > 3000), None)
    if ex:
        a = apps.get(ex["app_id"], {})
        b4 = a.get("items", {}).get("B4", {})
        ev = (b4.get("evidence") or [""])[0]
        snip = ""
        if ev:
            fp = os.path.join(ROOT, ev)
            if os.path.exists(fp):
                txt = open(fp, encoding="utf-8").read()
                m = [ln for ln in txt.splitlines() if ln.startswith("snippet:")]
                snip = m[0][9:200] if m else ""
        add(("p", f"以「{ex['name']}」（{ex['app_id']}）的 B4 项为例：我们在其隐私政策全文（{_raw(ex['app_id']).get('policy_chars')} 字，"
                  f"SHA-256 前 12 位 {str(ex.get('policy_sha256'))[:12]}）中检索「标识/生成合成/水印/AI生成」，"
                  f"结论为 {b4.get('verdict')}，说明为「{b4.get('note')}」。证据文件 {ev} 记录了政策 URL、两个哈希与命中片段。"
                  "任何人按同一路径、同一哈希即可复现该结论；若政策在复核时已变更，哈希不一致会直接暴露这一点。"))
    add(("h2", "2.7 不可观测项为什么单列"))
    add(("p", "A2（安全评估）、B1（首屏 AI 告知）、B2（分享页显式标识）、B3（文件元数据隐式标识）、B5（依赖提醒）、"
              "C2（未成年人模式）、D2（反谄媚机制）、D3（决策护栏）、F1（退出路径）这九项，要么需要安装应用并触发特定交互，"
              "要么属于内部机制，公开页面无法证伪。把它们计入分母会把「测不到」伪装成「不合格」，"
              "也会奖励那些把机制藏得更深的厂商。因此本报告对这类项只做说明性描述，不给分、不排名。"))

    # 3 总体
    add(("h1", "三、总体达标率"))
    add(("table", ["分档", "样本数", "占比", "判定口径"],
          [["完全达标", str(tiers.get("完全达标", 0)), f"{tiers.get('完全达标',0)/max(n,1)*100:.0f}%", "无 fail 项且得分≥90"],
           ["部分达标", str(tiers.get("部分达标", 0)), f"{tiers.get('部分达标',0)/max(n,1)*100:.0f}%", "存在部分达标项，fail 少于 3 项"],
           ["高风险", str(tiers.get("高风险", 0)), f"{tiers.get('高风险',0)/max(n,1)*100:.0f}%", "fail≥3 项或得分<60"],
           ["证据不足", str(tiers.get("证据不足", 0)), f"{tiers.get('证据不足',0)/max(n,1)*100:.0f}%", "单应用可观测覆盖率<50%（政策缺失或抓取失败），不参与三档分档"]]))
    add(("p", f"总体达标率 {overall}% 的含义：把 {len(obs)} 个可观测项各自看成一个考场，取平均分。"
              "它回答的是「这类产品对外披露的合规成熟度」，不是「有多少产品合格」。"))
    scores = sorted([r.get("score") or 0 for r in idx])
    if scores:
        def band(lo, hi):
            return sum(1 for s in scores if lo <= s < hi)
        add(("table", ["得分区间", "样本数", "占比"],
              [["0–39", str(band(0, 40)), f"{band(0,40)/len(scores)*100:.0f}%"],
               ["40–59", str(band(40, 60)), f"{band(40,60)/len(scores)*100:.0f}%"],
               ["60–79", str(band(60, 80)), f"{band(60,80)/len(scores)*100:.0f}%"],
               ["80–100", str(band(80, 101)), f"{band(80,101)/len(scores)*100:.0f}%"],
               ["中位数", f"{scores[len(scores)//2]:.1f}", "—"]]))
        add(("p", "注：该分布包含 14 个「证据不足」样本的单应用得分（其分母很小，数值仅供参考），"
                  "分档结论以上表为准。"))
        add(("p", f"「证据不足」{tiers.get('证据不足',0)} 个样本本身就是结论的一部分：这些应用在 App Store 在架，却找不到可公开访问的隐私政策，"
              "或政策正文需登录/渲染后才能取得。按本报告口径，它们不计入分母（避免把「测不到」算成「不合格」），"
              "也不计入达标（避免把「没披露」算成「合规」），单列为第三类结果。"))
    add(("p", "得分分布的意义：如果分数集中在 40–60 区间，说明多数产品「做对了一半」，"
                  "这通常是披露不全而非能力缺失造成的；如果长尾拖到 0–20，则说明有产品连最基本的公开披露都没有做。"))

    # 4 逐项
    add(("h1", "四、逐项达标率（A–G）"))
    for cat, name in CATS.items():
        rows = [c for c in items if meta[c]["类别"] == cat]
        if not rows:
            continue
        add(("h2", f"{cat}. {name}"))
        tbl = [["编号", "检查项", "法条", "达标率", "pass/partial/fail", "判定依据"]]
        for c in rows:
            it = items[c]
            if it["observable"]:
                tbl.append([c, it["item"][:26], it["article"], f"{it['rate']}%" if it["rate"] is not None else "—",
                            f"{it['pass']}/{it['partial']}/{it['fail']}",
                            meta[c]["达标标准"][:30] + "…"])
            else:
                tbl.append([c, it["item"][:26], it["article"], "不可观测", "—", "不参与达标率"])
        add(("table", tbl[0], tbl[1:]))
        lows = [c for c in rows if items[c]["observable"] and items[c]["rate"] is not None and items[c]["rate"] < 50]
        if lows:
            add(("p", "本类中低于 50% 的项：" + "；".join(
                f"{c}（{meta[c]['检查项']}，{items[c]['rate']}%）" for c in lows) + "。"))
        judged = [c for c in rows if items[c]["observable"] and items[c]["rate"] is not None]
        if judged:
            hi = max(judged, key=lambda c: items[c]["rate"])
            lo = min(judged, key=lambda c: items[c]["rate"])
            spread = items[hi]["rate"] - items[lo]["rate"]
            add(("p", f"类内解读：最好的一项 {hi}（{items[hi]['rate']}%），最差的一项 {lo}（{items[lo]['rate']}%），"
                      f"极差 {spread:.1f} 个百分点。"
                      + ("极差大，说明同类产品在「做不做」这件事上并不一致，属于可整改的显性差距。"
                         if spread > 40 else
                         "极差小，说明该类义务的公开披露是行业普遍共识，失分点更可能是执行细节而非认知缺失。")))

    # 5 点名
    add(("h1", "五、点名清单（按风险分档）"))
    add(("p", "只列事实与缺失项，不评价产品好坏，不推断主观意图。证据路径见附录 A，任何人可按路径复核。"))
    order = {"高风险": 0, "部分达标": 1, "完全达标": 2}
    iname = {r["app_id"]: r for r in idx}
    rows = sorted(idx, key=lambda r: (order.get(r.get("risk_tier"), 3), r.get("score", 0)))
    tbl = [["应用", "分层", "得分", "风险档", "主要缺失项（编号）"]]
    for r in rows:
        a = apps.get(r["app_id"], {})
        fails = [c for c, it in a.get("items", {}).items() if it["verdict"] == "fail"]
        tbl.append([r["name"], {"head": "头部", "mid": "腰部", "tail": "尾部"}.get(r.get("tier"), "—"),
                    str(r.get("score")), r.get("risk_tier", "—"), "、".join(sorted(fails)[:6]) or "无"])
    add(("table", tbl[0], tbl[1:]))

    # 6 缺口
    add(("h1", "六、最普遍的五个缺口与整改路径"))
    add(("p", "以下五项按「缺口面 × 整改性价比」排序，人天为单人投入的工程估算，不含等待备案的行政周期。"))
    for i, c in enumerate(ranked[:5], 1):
        it = items[c]
        add(("h2", f"缺口 {i}：{c} {it['item']}（达标率 {it['rate']}%）"))
        add(("p", f"法条：{it['article']}。达标标准：{meta[c]['达标标准']}。"
                  f"缺口分布：{it['fail']} 个样本 fail、{it['partial']} 个 partial。"))
        add(("p", f"整改动作：{meta[c]['整改动作']}。预估 {meta[c]['人天']} 人天。"))

    add(("h2", "6.6 整改路线图（30 / 60 / 90 天）"))
    add(("p", "把上表按「不依赖行政备案」与「依赖行政备案」拆成两段，前者可以两周内做完，后者必然跨季度："))
    add(("table", ["阶段", "动作", "覆盖检查项", "验收方式"],
          [["0–30 天", "补齐公开披露：协议加标识专条、隐私政策补齐共享清单/训练用途/停服条款、设置页加投诉入口与老年人提示",
            "B4、E1–E4、F2–F4", "按本报告证据路径逐项截图，规则引擎复跑达标"],
           ["30–60 天", "补齐未成年人体系：年龄采集、监护人四项功能、<14 岁同意与审计、身份识别与申诉通道", "C3–C6", "同上 + 家长端走查录屏"],
           ["60–90 天", "补算法备案与安全评估材料（线下提交，周期 2–8 个月，尽早启动）", "A1、A2", "备案号在「关于」页与官网可见"]]))
    add(("p", "注意：A1 的兑现周期不由工程团队决定。工程侧能做的是把备案号「先放上去、放对地方、和开发者主体对得上」，"
              "这三件事合计不到 1 人天，却是本次样本中失分最集中的一项。"))

    # 7 一页清单
    add(("h1", "七、给开发者的一页自查清单"))
    add(("p", "按顺序做，前 5 项做完即可覆盖本次样本中 70% 以上的失分点。"))
    for c in ranked[:10]:
        add(("li", f"{c} {items[c]['item']}——{meta[c]['整改动作']}（{meta[c]['人天']} 人天）"))

    # 8 附录
    add(("h1", "八、原始数据与复现"))
    add(("p", "目录：data/raw/appstore（商店页快照、隐私政策原文、两个 SHA-256）、data/verified（逐项判定与证据）、"
              "data/audit_log.jsonl（每次运行记录）。复现命令：python crawler/store_scrape.py --stage all → "
              "python tools/verify_rules.py → python tools/score.py → python tools/report_gen.py。"
              "检查表与工具以 MIT 许可开源。"))
    add(("h2", "附录 A：证据索引"))
    add(("p", "每个样本的证据位于 data/verified/{app_id}/{item_id}.txt，内含政策 URL、政策正文哈希、商店页哈希与命中片段。"
              "样本清单与分层见 data/raw/appstore/final_sample.json。"))
    add(("h2", "附录 B：被点名方回应"))
    add(("p", "核对函发出情况：2026-12-15 18:40–18:55 通过 163 邮箱向拟点名方公开渠道邮箱发出 27 封"
              "（27 个唯一邮箱，其中 1 封为同一开发者名下 2 个应用的合并函）；发信名单与原文见 "
              "data/outreach/发信名单.md 与 data/outreach/letters/。回应窗口至 2026-12-22。"))
    add(("p", "截至 2026-12-16 20:50 收到的回应记录：实质回应 1 封（灵动次元 - AI模拟恋爱，2026-12-16 11:03 +0800，"
              "广州灵动次元科技有限公司，回函含 11 个附件）；自动回复 1 封（猫箱，feedback@mail.myparallelstory.com，"
              "引导至 App 内「意见与反馈」）；系统退信 4 条（Hobby-AI我的另一半：hobby@basestonedata.com 与备用 "
              "privacy@basestonedata.com 均退信；AI角色扮演：18293819283@126.com 退信；深壤：pip@tueneitui.com，"
              "2026-12-16 退信，原因「连接对方邮件服务器失败或超时」）。其余收件方暂无回应。"))
    add(("p", "复核处理：对灵动次元回函逐项复核并更新其 result.json —— A4 复核更正 fail→pass（原隐私政策末尾已载明运营主体"
              "「广州灵动次元科技有限公司」，原判误引 SDK 支付服务商）；A3 判定维持 fail，但更正原表述（商店标题含「AI模拟恋爱」、"
              "描述含「ai群聊」，仍未说明该应用提供 AI 生成合成服务）；C4 改为 partial（新增监护人信息登记与异常使用提醒，"
              "未见使用概况/屏蔽角色/限制充值）；C5 改为 partial（已载明未满 14 周岁监护人同意，未见未成年人合规审计声明）；"
              "D4 改为 pass（服务协议第五条载明极端情绪识别与紧急联系人/心理援助机制，附件截图显示对话内危机提示）；"
              "F4 改为 pass（服务协议第六条载明老年用户风险提示与适老化措施）；A1 维持 fail（回函称算法备案已过审、等待公示，"
              "暂未取得备案号）。重算后总体达标率 47.9%（原 47.3%），高风险 35 个（原 36），部分达标 1 个（灵动次元，得分 71.4）。"))
    add(("h2", "附录 B-1：灵动次元回函原文（2026-12-16 11:03 +0800，照录）"))
    reply_fp = os.path.join(ROOT, "data", "outreach", "replies", "2026-12-16_lingdong", "reply.txt")
    if os.path.exists(reply_fp):
        _rt = open(reply_fp, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n")
        for para in [p.strip() for p in _rt.split("\n\n") if p.strip()][:40]:
            add(("p", "　　" + para))
    add(("p", "收到的其他实质回应将按原文收录于本节；截至窗口结束仍未收到实质回应的，将在此处注明「未收到实质回应」。"))
    add(("h2", "附录 C：样本清单（50 个）"))
    pool = json.load(open(os.path.join(ROOT, "data", "raw", "appstore", "pool.json"), encoding="utf-8"))
    rows = [["#", "应用名", "App Store ID", "分层", "评分人数", "政策字数", "得分", "风险档"]]
    for i, r in enumerate(sorted(idx, key=lambda x: ({"head": 0, "mid": 1, "tail": 2}.get(x.get("tier"), 3), -x.get("score", 0))), 1):
        raw = _raw(r["app_id"])
        rc = (pool.get(r["app_id"]) or {}).get("userRatingCount") or raw.get("userRatingCount") or 0
        rows.append([str(i), r["name"][:20], r["app_id"],
                     {"head": "头部", "mid": "腰部", "tail": "尾部"}.get(raw.get("tier") or r.get("tier"), "—"),
                     f"{rc:,}", str(raw.get("policy_chars") if raw.get("policy_chars") is not None else "—"),
                     str(r.get("score")), r.get("risk_tier", "—")])
    add(("table", rows[0], rows[1:]))
    return B


def to_md(B, fp):
    out = []
    for kind, *rest in B:
        if kind == "title":
            out.append(f"# {rest[0]}\n")
        elif kind == "sub":
            out.append(f"*{rest[0]}*\n")
        elif kind == "h1":
            out.append(f"\n## {rest[0]}\n")
        elif kind == "h2":
            out.append(f"\n### {rest[0]}\n")
        elif kind == "p":
            out.append(rest[0] + "\n")
        elif kind == "li":
            out.append(f"- {rest[0]}")
        elif kind == "table":
            head, rows = rest[0], rest[1]
            out.append("| " + " | ".join(head) + " |")
            out.append("|" + "|".join(["---"] * len(head)) + "|")
            for r in rows:
                out.append("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |")
            out.append("")
    open(fp, "w", encoding="utf-8").write("\n".join(out))
    return fp


def to_docx(B, fp):
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, Cm, RGBColor

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "宋体"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(
        __import__("docx").oxml.ns.qn("w:eastAsia"), "宋体")
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(2.2)
        s.left_margin = s.right_margin = Cm(2.4)

    for kind, *rest in B:
        if kind == "title":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(rest[0])
            r.font.size = Pt(20)
            r.bold = True
            r.font.color.rgb = RGBColor(0x16, 0x18, 0x1D)
        elif kind == "sub":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(rest[0])
            r.font.size = Pt(9)
            r.font.color.rgb = RGBColor(0x5B, 0x62, 0x70)
        elif kind == "h1":
            doc.add_heading(rest[0], level=1)
        elif kind == "h2":
            doc.add_heading(rest[0], level=2)
        elif kind == "p":
            doc.add_paragraph(rest[0])
        elif kind == "li":
            doc.add_paragraph(rest[0], style="List Bullet")
        elif kind == "table":
            head, rows = rest[0], rest[1]
            t = doc.add_table(rows=1, cols=len(head))
            t.style = "Light Grid Accent 1"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, h in enumerate(head):
                cell = t.rows[0].cells[i]
                cell.text = ""
                r = cell.paragraphs[0].add_run(str(h))
                r.bold = True
                r.font.size = Pt(8.5)
            for row in rows:
                cells = t.add_row().cells
                for i, v in enumerate(row[:len(head)]):
                    cells[i].text = ""
                    r = cells[i].paragraphs[0].add_run(str(v))
                    r.font.size = Pt(8)
            doc.add_paragraph()
    doc.save(fp)
    return fp


def main():
    if not os.path.exists(os.path.join(ROOT, "data", "score_report.json")):
        print("缺少 data/score_report.json，先运行 tools/score.py")
        return 2
    os.makedirs(REPORT, exist_ok=True)
    cl, meta, sc, idx, apps = load()
    B = blocks(cl, meta, sc, idx, apps)
    md = to_md(B, os.path.join(REPORT, "报告_合规达标率.md"))
    print("[report]", md)
    try:
        dx = to_docx(B, os.path.join(REPORT, "报告_合规达标率.docx"))
        print("[report]", dx, os.path.getsize(dx), "bytes")
    except Exception as e:  # noqa: BLE001
        print("[report] docx failed:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
