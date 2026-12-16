# AI 陪伴类产品合规达标率实测

> 依据《人工智能拟人化互动服务管理暂行办法》（2026-07-15 施行）与《人工智能生成合成内容标识办法》（2025-09-01 施行），对 50 个 AI 陪伴/角色类 App 做外部可观测项逐条核验。

**一句话结论：50 个样本总体达标率 47.9%，最普遍的三个缺口是「协议运营主体与商店开发者一致性」（4.8%）、「老年人风险提示/适老措施」（5.6%）、「算法备案号公示」（7.1%）。**（2026-12-16 v1.0.1：根据灵动次元回函复核更正，原为 47.3% / 0.0% / 2.8%）

## 这是什么

- **不是**法律意见，也**不是**监管认定；
- **是**一份可复核的公开信息实测：32 条检查项（23 条外部可观测 + 9 条不可观测单列）、50 个样本、每条结论附证据路径；
- 附带一个断网可用的自查页与一套周度增量复查脚本。

## 核心数字

| 指标 | 数值 |
|---|---|
| 样本量 | 50（App Store 中国区，分层抽样：头部 2 / 腰部 5 / 长尾 43） |
| 检查项 | 32（可观测 23，不可观测 9 单列不计分） |
| 外部可观测覆盖率 | 100.0%（23/23） |
| 总体达标率 | 47.9%（23 个可观测项等权平均；2026-12-16 修订，原 47.3%） |
| 分档 | 高风险 35 / 证据不足 14 / 部分达标 1 / 完全达标 0（2026-12-16 修订，原高风险 36 / 部分达标 0） |
| 双次核验自身一致率 | 99.7%（2026-12-16 回函复核更正后；基线两轮 100.0%） |

完整结果与逐项达标率见 [`report/报告_合规达标率.md`](report/报告_合规达标率.md)（docx 版同名）。

## 目录

```
compliance-audit/
├─ rules/       checklist.csv / checklist.md / method.md / source_manifest.json
├─ crawler/     store_scrape.py / policy_extract.py / build_sample.py / repair_policies.py
├─ tools/       check_metadata.py / score.py / incremental.py / report_gen.py / backfill_sig.py
├─ data/        raw/  verified/  legal/  audit_log.jsonl  score_report.json
├─ report/      报告_合规达标率.md / .docx
└─ site/        selfcheck.html
```

> 发函名单与核对函（`data/outreach/`）含第三方联系信息，不在公开仓库中。

## 复现

```powershell
# 1) 采集（只抓公开页面，间隔 ≥2 秒，幂等）
python crawler\store_scrape.py --stage all

# 2) 核验（逐项判定；证据落 data/verified/{app_id}/）
python tools\verify_rules.py --all

# 3) 重算达标率与分档
python tools\score.py

# 4) 生成报告（md + docx）
python tools\report_gen.py

# 5) 周度增量（先 dry-run 看计划，再 --run）
python tools\incremental.py --dry-run
python tools\incremental.py --run
```

依赖：Python 3.10+；抓取用 Playwright（`channel="msedge"`）；docx 用 python-docx。
`site/selfcheck.html` 为单文件、无外部请求，双击即可断网使用。

## 方法与局限（摘要）

- **先写方法再采数据**：抽样、判定规则、一致率算法固化在 [`rules/method.md`](rules/method.md)；
- **可观测/不可观测分开**：不可观测项不参与达标率计算，单列一节；
- **证据可追溯**：每项判定对应 `data/verified/{app_id}/` 下的 `.txt` / `.png`；无证据记「未验证」，不判达标；
- **双哈希基准**：`store_sig`（版本+更新日期+描述摘要+截图数）与 `policy_text_sha256`（隐私政策正文），供周度增量比对；
- **局限**：样本仅覆盖 App Store 中国区（应用宝仅人工交叉核验，未计分）；14 个样本因公开隐私政策缺失列为「证据不足」单列；报告基于公开信息与外部可观测行为，不构成法律意见，不替代执业律师或监管认定；被点名方享有 7 日回应权。

## 授权

- 代码（`crawler/` `tools/` `site/`）：MIT，见 [`LICENSE`](LICENSE)
- 报告与检查表（`report/` `rules/`）：CC BY 4.0，见 [`LICENSE-CC-BY-4.0.md`](LICENSE-CC-BY-4.0.md)

## 免责声明

本项目所有内容基于公开信息与外部可观测行为整理，不构成法律意见，不替代执业律师或监管机构的认定；样本为分层抽样，不代表全行业；所有判定仅为「未发现相关机制」「未查询到备案号」「与第 X 条要求存在差距」的事实描述；被点名方如认为有误，可通过报告所附渠道提出，回应将原样收录。
