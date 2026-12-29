# -*- coding: utf-8 -*-
"""
生成 V0.7.1 收藏点数经济配置：
- config/collection_point/*.csv（UTF-8 BOM，可直接导表/给程序）
- 年龄走格人生模拟-收藏点数经济配置-V0.7.1.xlsx（同内容多页签，便于评审）
- 收藏点数配置CSV-V0.7.1.zip
数值来源：collection_point_v071_summary.json 与 collection_point_model_v07.py
"""
import csv
import json
import os
import zipfile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE = r"D:\game\design\age-grid-life"
OUT_DIR = os.path.join(BASE, "config", "collection_point")
XLSX = os.path.join(BASE, "年龄走格人生模拟-收藏点数经济配置-V0.7.1.xlsx")
ZIP_PATH = os.path.join(BASE, "收藏点数配置CSV-V0.7.1.zip")
SUMMARY = os.path.join(BASE, "collection_point_v071_summary.json")
os.makedirs(OUT_DIR, exist_ok=True)

with open(SUMMARY, encoding="utf-8") as f:
    summary = json.load(f)

HEIRS = [
    ("scholar_family", "书香门第"),
    ("neighbor_network", "街坊人脉"),
    ("business_manual", "生意经"),
    ("pressure_resilience", "抗压体质"),
    ("commercial_insight", "商业眼光"),
]

# ---------- 表定义：(文件名, sheet名, 表头, 行) ----------
tables = []

# 00 说明
readme_rows = [
    ["配置版本", "V0.7.1（对应收藏点数经济模型 V0.7.1，seed=20261228，每档4000账号×20家族）"],
    ["上游口径", "19.8 传家宝跨家族收藏双轨方案：功能增益三代后归档；图鉴/外观/点数永久，但点数只能换展示物，零数值加成。"],
    ["货币隔离", "收藏点数不可兑换现金、资产、猫爪币、局内资源，不影响净资产、段位、公平榜、家族榜、收集榜评分。"],
    ["产出四类", "①家族结算基础点（六档）；②重复外观转化（按稀有度单价×出现次数递减）；③满级溢出（18点/件）；④榜单资格纪念（每账号每榜一次）。"],
    ["单家族上限", "一次三代结算的点数总产出硬上限 200（FAMILY_POINT_CAP）。"],
    ["商店开放", "完成第1个家族（三代退休）结算后开放；模型中第2个家族序号起可购买，首购中位为第2家族。"],
    ["商店总价", f"8件展示物合计 {summary['total_price']} 点，价格 25/30/35/45/55/65/80/95，按约1.22等比阶梯并按5取整。"],
    ["配色消耗", "每件已购展示物可花20点解锁一次第二配色/镀金。正式规则为拥有即可购买；参考模型为度量主兑换速度，把配色消费推迟到8件集齐后。"],
    ["与V0.1配置差异1", "V0.1 cosmetic_def 只有L2徽章/L3摆件共10件；本版补齐5件L1纹样（COMMON），形成5传家宝×3档=15件外观池。"],
    ["与V0.1配置差异2", "填入重复转化基础单价 6/15/36 与递减系数；rule_duplicate_to_points 由 enabled=FALSE 转为建议启用（见 reward_rule_patch）。"],
    ["资格口径修正", "家族榜资格=任一代净资产破1亿；公平榜资格=仅第一代破1亿。纪念点每账号每榜仅一次，可在任意家族首次达成时发放。"],
    ["取整规则", "生产环境建议重复转化按四舍五入(HALF_UP)取整；参考脚本使用Python银行家舍入，单次差异不超过1点，不影响定价结论。"],
    ["待校准", "结算档位沿用V0.5；6/15/36、18、20、20/30均为设计初值；商店为首批8件，若美术仅4件需同步收缩总价。"],
    ["幂等", "所有发点使用 settlement_id / account_id+rank_type 构造幂等键；点数流水只追加，支出不得使余额为负（继承HC-10）。"],
    ["收集榜接入（19.19）", "V3 核心循环原型接入收集榜 A+C 计分：只计首次图鉴/外观/商店首购成就分，按类别完成度阶梯加成；点数余额、累计获得与消费流水不计分（CB-02/03/05）。"],
]
tables.append(("00_说明", "00_说明", ["项", "内容"], readme_rows))

# 01 全局参数
param_header = ["param_key", "param_value", "value_type", "description", "config_version"]
param_rows = [
    ["FAMILY_POINT_CAP", "200", "INT", "单个家族一次三代结算的点数总产出硬上限。", "V0.7.1"],
    ["SHOP_OPEN_AFTER_FAMILY_INDEX", "2", "INT", "完成第1个家族结算后开放商店；家族序号>=2时允许购买。", "V0.7.1"],
    ["BUDGET_CALIB", "0.92", "FLOAT", "商店总价相对均衡玩家第1-12家族累计收入均值的校准系数，预留中位体验余量。", "V0.7.1"],
    ["REPEAT_FACTOR_OCCURRENCE_2", "1.00", "FLOAT", "同一外观第2次获得（首次重复）转化系数。", "V0.7.1"],
    ["REPEAT_FACTOR_OCCURRENCE_3", "0.70", "FLOAT", "第3次获得转化系数。", "V0.7.1"],
    ["REPEAT_FACTOR_OCCURRENCE_4_PLUS", "0.45", "FLOAT", "第4次及以后转化系数（体验下限，不建议继续下调）。", "V0.7.1"],
    ["OVERFLOW_LEVEL", "3", "INT", "触发满级溢出的传家宝等级。", "V0.7.1"],
    ["OVERFLOW_POINT_PER_ITEM", "18", "INT", "本次结算中每个达到3级的传家宝发放的溢出点数。", "V0.7.1"],
    ["COLOR_PRICE_PER_ITEM", "20", "INT", "为一件已购商店展示物解锁第二配色/镀金的价格。", "V0.7.1"],
    ["COLOR_PURCHASE_LIMIT", "PER_SHOP_ITEM_ONCE", "ENUM", "每件展示物的配色仅可购买一次。", "V0.7.1"],
    ["RANK_QUALIFY_THRESHOLD_NET", "100000000", "INT", "榜单资格净资产阈值：1亿（单位：游戏内货币）。", "V0.7.1"],
    ["QUALIFY_BONUS_FAMILY_RANK", "20", "INT", "首次获得家族榜资格的一次性纪念点。", "V0.7.1"],
    ["QUALIFY_BONUS_FAIR_RANK", "30", "INT", "首次获得公平榜资格的一次性纪念点。", "V0.7.1"],
    ["POINT_SCOPE", "DISPLAY_ONLY", "ENUM", "仅可兑换展示物/配色；禁止兑换现金、资产、猫爪币、局内资源，不影响任何榜单分数。", "V0.7.1"],
    ["SCORE_WEIGHT_COMMON", "10", "INT", "收集榜首获分：普通稀有度权重（V0.6 口径；19.19 原型接入）。", "V0.7.1"],
    ["SCORE_WEIGHT_RARE", "30", "INT", "收集榜首获分：稀有稀有度权重。", "V0.7.1"],
    ["SCORE_WEIGHT_EPIC", "80", "INT", "收集榜首获分：史诗稀有度权重。", "V0.7.1"],
    ["SCORE_WEIGHT_LEGENDARY", "200", "INT", "收集榜首获分：传说稀有度权重。", "V0.7.1"],
    ["SCORE_BONUS_LADDER", "0:0;0.25:0.02;0.5:0.05;0.75:0.10;1.0:0.20", "STR", "类别完成度阶梯加成：完成率:加成率（取达到的最高档，作用于该类首获基础分）。", "V0.7.1"],
    ["SCORE_SHOP_COMMON_MAX_PRICE", "35", "INT", "商店展示物按价格映射稀有度：≤35 点计为普通。", "V0.7.1"],
    ["SCORE_SHOP_RARE_MAX_PRICE", "65", "INT", "商店展示物按价格映射稀有度：36–65 点计为稀有，>65 点计为史诗。", "V0.7.1"],
]
tables.append(("point_param", "01_全局参数", param_header, param_rows))

# 02 结算基础点
settle_header = ["tier_id", "min_net_inclusive", "max_net_exclusive", "base_points", "remark"]
settle_rows = [
    ["SETTLE_1", "0", "50000000", "12", "家族三代退休净资产总和<5000万。"],
    ["SETTLE_2", "50000000", "90000000", "18", ""],
    ["SETTLE_3", "90000000", "130000000", "28", "V0.5中位家族落在该档附近。"],
    ["SETTLE_4", "130000000", "180000000", "42", ""],
    ["SETTLE_5", "180000000", "250000000", "58", ""],
    ["SETTLE_6", "250000000", "", "80", ">=2.5亿，对应V0.5大师段位区间。"],
]
tables.append(("point_settlement_base_rule", "02_结算基础点", settle_header, settle_rows))

# 03 重复转化
dup_header = ["rarity", "required_heirloom_level", "base_point", "occurrence_scope",
              "factor_2nd", "factor_3rd", "factor_4th_plus", "rounding",
              "idempotency_template", "remark"]
dup_rows = [
    ["COMMON", "1", "6", "LIFETIME_PER_COSMETIC_ID", "1.00", "0.70", "0.45", "HALF_UP",
     "point:{settlement_id}:{cosmetic_id}:DUP:{occurrence_no}", "L1纹样；账号首次获得只进图鉴/库存，不发点。"],
    ["RARE", "2", "15", "LIFETIME_PER_COSMETIC_ID", "1.00", "0.70", "0.45", "HALF_UP",
     "point:{settlement_id}:{cosmetic_id}:DUP:{occurrence_no}", "L2徽章。"],
    ["EPIC", "3", "36", "LIFETIME_PER_COSMETIC_ID", "1.00", "0.70", "0.45", "HALF_UP",
     "point:{settlement_id}:{cosmetic_id}:DUP:{occurrence_no}", "L3典藏摆件。"],
]
tables.append(("point_duplicate_convert_rule", "03_重复转化", dup_header, dup_rows))

# 04 溢出
overflow_header = ["rule_id", "trigger_event", "condition", "point_formula", "grant_scope",
                   "idempotency_template", "remark"]
overflow_rows = [
    ["point_overflow_max_level", "ON_FAMILY_SETTLEMENT_COMMITTED",
     "本次结算某传家宝达到OVERFLOW_LEVEL(3级)",
     "OVERFLOW_POINT_PER_ITEM(18) × 达到条件的传家宝件数",
     "按 settlement_id + heirloom_id 逐件发放",
     "point:{settlement_id}:overflow:{heirloom_id}",
     "功能等级不跨家族继承，V0.7.1把“本次结算达到3级”抽象为溢出事件；若后续改为账号级满级碎片，需收紧触发条件。"],
]
tables.append(("point_overflow_rule", "04_满级溢出", overflow_header, overflow_rows))

# 05 资格纪念
qual_header = ["bonus_id", "rank_type", "qualify_condition", "threshold_net", "amount",
               "grant_frequency", "idempotency_template", "remark"]
qual_rows = [
    ["qual_bonus_family_rank", "FAMILY_RANK", "ANY_GENERATION_NET_GTE（任一代退休净资产达标）",
     "100000000", "20", "ONCE_PER_ACCOUNT_PER_RANK",
     "point:qualify:{account_id}:FAMILY_RANK",
     "家族榜按三代总和结算，但上榜资格沿用“任一代破亿”；纪念点可在任意家族首次达成时发放。"],
    ["qual_bonus_fair_rank", "FAIR_RANK", "GENERATION_1_NET_GTE（仅第一代破亿）",
     "100000000", "30", "ONCE_PER_ACCOUNT_PER_RANK",
     "point:qualify:{account_id}:FAIR_RANK",
     "公平榜只承认无传承的第一代；第二/三代或家族总分达标均不触发。"],
]
tables.append(("point_qualify_bonus_rule", "05_资格纪念", qual_header, qual_rows))

# 06 商店
shop_header = ["sort", "shop_item_id", "display_name", "item_type", "price",
               "target_family_hint", "unlock_condition", "purchase_limit",
               "display_resource_key", "enabled", "config_version", "remark"]
shop_rows = []
for i, p in enumerate(summary["prices"], 1):
    shop_rows.append([
        i, p["id"], p["name"], p["kind"], p["price"], p["target_fam"],
        "AFTER_FIRST_FAMILY_SETTLEMENT", "ONCE_PER_ACCOUNT",
        f"placeholder_shop_{p['id']}", "TRUE", "V0.7.1",
        "无硬性前置购买链；参考模型按价格升序自动购买，正式界面允许购买任意已解锁商品。",
    ])
tables.append(("point_shop_item", "06_商店价目", shop_header, shop_rows))

# 07 配色
color_header = ["option_id", "target_scope", "price", "purchase_limit", "unlock_condition",
                "simulation_policy", "remark"]
color_rows = [
    ["color_second_palette", "ALL_POINT_SHOP_ITEMS", "20", "PER_ITEM_ONCE",
     "拥有对应商店展示物（purchase_limit=ONCE_PER_ACCOUNT 已购买）",
     "V0.7.1参考模型为度量主兑换集齐速度，将配色消费推迟到8件全部集齐后；未集齐账号不产生配色支出（CP-05）。",
     "正式规则建议拥有即可购买；玩家提前消费会延后集齐，属于正常选择，不做强制拦截。"],
]
tables.append(("point_color_rule", "07_配色消耗", color_header, color_rows))

# 08 外观定义全量15件
cos_header = ["cosmetic_id", "model_code", "display_name", "cosmetic_type", "rarity",
              "source_rule_id", "heirloom_id", "required_heirloom_level", "grant_timing",
              "first_scope", "duplicate_policy", "duplicate_base_point", "point_decay_rule",
              "point_config_status", "display_resource_key", "enabled", "config_version", "remark"]
cos_rows = []
for hid, cn in HEIRS:
    cos_rows.append([
        f"cos_pattern_{hid}_l1", f"{cn}_T1_COMMON", f"{cn}传家纹样", "PATTERN", "COMMON",
        "rule_grant_level1_cosmetic", hid, "1", "FAMILY_RETIREMENT", "ACCOUNT_FIRST_UNLOCK",
        "CONVERT_POINT_AFTER_FIRST", "6", "2nd=1.0;3rd=0.7;4th+=0.45", "CALIBRATED_V0.7.1",
        f"placeholder_pattern_{hid}_l1", "TRUE", "V0.7.1",
        "V0.7.1新增：补齐L1普通档；首次获得进图鉴/库存不发点。",
    ])
    cos_rows.append([
        f"cos_badge_{hid}_l2", f"{cn}_T2_RARE", f"{cn}传承徽章", "BADGE", "RARE",
        "rule_grant_level2_cosmetic", hid, "2", "FAMILY_RETIREMENT", "ACCOUNT_FIRST_UNLOCK",
        "CONVERT_POINT_AFTER_FIRST", "15", "2nd=1.0;3rd=0.7;4th+=0.45", "CALIBRATED_V0.7.1",
        f"placeholder_badge_{hid}_l2", "TRUE", "V0.7.1", "沿用V0.1外观ID，填入转化单价。",
    ])
    cos_rows.append([
        f"cos_display_{hid}_l3", f"{cn}_T3_EPIC", f"{cn}典藏摆件", "DISPLAY_ITEM", "EPIC",
        "rule_grant_level3_cosmetic", hid, "3", "FAMILY_RETIREMENT", "ACCOUNT_FIRST_UNLOCK",
        "CONVERT_POINT_AFTER_FIRST", "36", "2nd=1.0;3rd=0.7;4th+=0.45", "CALIBRATED_V0.7.1",
        f"placeholder_display_{hid}_l3", "TRUE", "V0.7.1", "沿用V0.1外观ID，填入转化单价。",
    ])
tables.append(("cosmetic_def_v071", "08_外观定义15件", cos_header, cos_rows))

# 09 发奖规则补丁（与 legacy_reward_rule.csv 同构，按 rule_id upsert）
rule_header = ["rule_id", "trigger_event", "condition_json", "action_type", "grant_target",
               "target_id_formula", "grant_timing", "idempotency_key_template", "enabled",
               "config_version", "remark"]
rule_rows = [
    ["rule_grant_level1_cosmetic", "ON_FAMILY_RETIREMENT",
     '{"all_generations_retired": true, "max_level_ever_gte": 1}',
     "GRANT_COSMETIC", "account_cosmetic_inventory", "cos_pattern_{heirloom_id}_l1",
     "FAMILY_SETTLEMENT", "grant:{settlement_id}:cos_pattern_{heirloom_id}_l1", "TRUE", "V0.7.1",
     "新增：V0.1仅有L2/L3，补齐L1纹样以对齐5×3外观池。"],
    ["rule_duplicate_to_points", "ON_COSMETIC_DUPLICATE_GRANT",
     '{"first_acquired": false, "occurrence_no_gte": 2, "decay_table": "point_duplicate_convert_rule"}',
     "EARN_POINTS", "collection_point_ledger", "point_duplicate:{settlement_id}:{cosmetic_id}",
     "FAMILY_SETTLEMENT",
     "point:{settlement_id}:{cosmetic_id}:DUP:{occurrence_no}", "TRUE", "V0.7.1",
     "更新V0.1同名规则（原enabled=FALSE/PENDING）：首次获得不发点，第2次起按03表递减；流水只追加。"],
    ["rule_earn_settlement_base_points", "ON_FAMILY_SETTLEMENT_COMMITTED",
     '{"all_generations_retired": true, "base_table": "point_settlement_base_rule"}',
     "EARN_POINTS", "collection_point_ledger", "point_base:{settlement_id}",
     "FAMILY_SETTLEMENT", "point_base:{settlement_id}", "TRUE", "V0.7.1",
     "按家族三代退休净资产总和落六档基础点；与外观无关的保底收入。"],
    ["rule_earn_overflow_points", "ON_FAMILY_SETTLEMENT_COMMITTED",
     '{"heirloom_level_gte": 3, "point_table": "point_overflow_rule"}',
     "EARN_POINTS", "collection_point_ledger", "point_overflow:{settlement_id}:{heirloom_id}",
     "FAMILY_SETTLEMENT", "point:{settlement_id}:overflow:{heirloom_id}", "TRUE", "V0.7.1",
     "每个本次结算达到3级的传家宝18点，逐件幂等。"],
    ["rule_earn_rank_qualify_bonus", "ON_RANK_QUALIFICATION_FIRST",
     '{"bonus_table": "point_qualify_bonus_rule"}',
     "EARN_POINTS", "collection_point_ledger", "point_qualify:{account_id}:{rank_type}",
     "QUALIFICATION", "point:qualify:{account_id}:{rank_type}", "TRUE", "V0.7.1",
     "家族榜任一代破亿20点、公平榜仅第一代破亿30点；每账号每榜一次。"],
]
tables.append(("legacy_reward_rule_patch_v071", "09_发奖规则补丁", rule_header, rule_rows))

# 10 验收用例
cp = {c[0]: c for c in summary["checks"]}
acc_header = ["case_id", "场景", "前置/操作", "预期结果", "V0.7.1模型实测", "关联配置"]
acc_rows = [
    ["CP-01", "重复转化递减", "同一COMMON外观第2/3/4次获得。", "6 / 4 / 3 点。", cp["CP-01"][3], "point_duplicate_convert_rule"],
    ["CP-02", "单家族上限", "构造原始产出300点的极端结算。", "实发200点。", cp["CP-02"][3], "FAMILY_POINT_CAP"],
    ["CP-03", "商店开放时机", "任意账号第1家族结算后尝试购买。", "不扣款不发货，最早第2家族。", cp["CP-03"][3], "SHOP_OPEN_AFTER_FAMILY_INDEX"],
    ["CP-04", "零解锁低保底", "连续20个3000万级家族（每代均低于2000万解锁线）。",
     "0解锁、每家族仅12基础点、第3家族可买首件、集齐前无配色支出。", cp["CP-04"][3], "settlement SETTLE_1 / shop / color"],
    ["CP-05", "配色消耗后置（模型策略）", "未集齐8件时检查配色支出。", "参考模型配色购买数为0。", cp["CP-05"][3], "point_color_rule"],
    ["CP-06", "家族榜资格按代", "三代净资产分别为[1.1亿,0.6亿,0.5亿]/[0.5,1.1,0.6]/[0.4,0.4,0.4]。",
     "资格结果：是/是/否。", cp["CP-06"][3], "qual_bonus_family_rank"],
    ["CP-07", "公平榜仅第一代", "同CP-06三组数据。", "资格结果：是/否/否。", cp["CP-07"][3], "qual_bonus_fair_rank"],
    ["CP-08", "商店总价", "8件价格求和。", f"{summary['total_price']}点，价格单调递增。",
     "/".join(str(p["price"]) for p in summary["prices"]), "point_shop_item"],
    ["CP-09", "余额不可为负与幂等", "支出超过余额；重试同一结算发点。",
     "拒绝支出且不写负余额流水；同一settlement_id+来源仅一条流水（继承HC-05/HC-10）。",
     "沿用V0.1存档结构验收", "collection_point_ledger / idempotency"],
]
tables.append(("point_acceptance_case", "10_验收用例", acc_header, acc_rows))

# ---------- 写 CSV ----------
for fname, _sheet, header, rows in tables:
    path = os.path.join(OUT_DIR, f"{fname}.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

# ---------- 写 XLSX ----------
wb = Workbook()
wb.remove(wb.active)
HEAD = PatternFill("solid", fgColor="1F4E79")
SUB = PatternFill("solid", fgColor="D9EAF7")
THIN = Side(style="thin", color="D6DCE5")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

for _fname, sheet_name, header, rows in tables:
    ws = wb.create_sheet(sheet_name[:31])
    if sheet_name == "00_说明":
        ws.column_dimensions["A"].width = 24
        ws.column_dimensions["B"].width = 110
        ws["A1"] = "收藏点数经济配置 V0.7.1"
        ws["A1"].font = Font(name="微软雅黑", size=15, bold=True, color="1F4E79")
        ws.merge_cells("A1:B1")
        r = 3
        for k, v in rows:
            ws.cell(r, 1, k).fill = SUB
            ws.cell(r, 1).font = Font(name="微软雅黑", size=10, bold=True)
            ws.cell(r, 2, v).font = Font(name="微软雅黑", size=10)
            for c in (1, 2):
                ws.cell(r, c).alignment = Alignment(vertical="top", wrap_text=True)
                ws.cell(r, c).border = BOX
            ws.row_dimensions[r].height = 42 if len(str(v)) > 55 else 24
            r += 1
        continue
    ws.append(header)
    for c in range(1, len(header) + 1):
        cell = ws.cell(1, c)
        cell.fill = HEAD
        cell.font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BOX
    for row in rows:
        ws.append(row)
        rr = ws.max_row
        for c in range(1, len(header) + 1):
            cell = ws.cell(rr, c)
            cell.font = Font(name="微软雅黑", size=10, color="252525")
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            cell.border = BOX
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{max(1, ws.max_row)}"
    ws.row_dimensions[1].height = 30
    for i, h in enumerate(header, 1):
        width = max(12, min(48, len(str(h)) * 2 + 4))
        for rr in range(2, min(ws.max_row, 40) + 1):
            v = ws.cell(rr, i).value
            if v is not None:
                width = max(width, min(60, len(str(v)) * 1.5 + 4))
        ws.column_dimensions[get_column_letter(i)].width = width

wb.save(XLSX)

# ---------- 打包 ZIP ----------
with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
    for fname, _s, _h, _r in tables:
        zf.write(os.path.join(OUT_DIR, f"{fname}.csv"), arcname=f"{fname}.csv")

print("CSV_DIR", OUT_DIR)
print("XLSX", XLSX)
print("ZIP", ZIP_PATH)
print("TABLES", [(t[0], len(t[3])) for t in tables])
