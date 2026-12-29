# -*- coding: utf-8 -*-
"""
《年龄走格人生模拟》第三批配置表：核心循环（CORE-C1）

来源口径：
  - 主 PRD 第 13 章「配置表规划」表清单（stage / grid_event / action / income_source /
    bill / project / dice_outcome / skill / npc / goal / codex / leaderboard）
  - 主 PRD 第 3-10 章规则、附录 A.4 锁定数值
  - 数值取 V0.2 创业成长模型（工资 62000、T1-T3 项目、骰子倍率），V0.1 早期值作废

输出：
  config/core_loop/*.csv（UTF-8 BOM）
  年龄走格人生模拟-核心循环配置-CORE-C1.xlsx
  核心循环配置CSV-第三批.zip
"""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "config" / "core_loop"
XLSX = ROOT / "年龄走格人生模拟-核心循环配置-CORE-C1.xlsx"
ZIP = ROOT / "核心循环配置CSV-第三批.zip"

BATCH = "CORE-C1"

# ---------------------------------------------------------------- 全局参数
PARAMS = [
    # key, value, unit, group, note
    ("START_AGE", 6, "岁", "年龄", "出生后跳过的学龄前不入格；第一格为 6 岁小学入学"),
    ("RETIRE_AGE", 60, "岁", "年龄", "每代必须玩到 60 岁退休，提前破亿不结束本局（A.4）"),
    ("GRID_TOTAL", 55, "格", "年龄", "6-60 岁共 55 个年度格，普通格一学年一格"),
    ("ALLOC_STEP", 0.05, "比例", "时间分配", "五项时间以 5% 为最小增减单位"),
    ("ALLOC_SUM", 1.00, "比例", "时间分配", "五项总和必须等于 100% 才能提交"),
    ("ALLOC_ITEMS", 5, "项", "时间分配", "学习/打工/副业/额外休息/社交"),
    ("TARGET_NET_WORTH", 100000000, "元", "目标", "单代退休净资产 1 亿目标"),
    ("INFLATION", 0.02, "年利率", "经济", "账单按 (1+2%)^(age-6) 膨胀，V0.2 口径"),
    ("DEBT_RATE", 0.08, "年利率", "经济", "负债在还款后按剩余余额计息"),
    ("PRESSURE_MIN", 0, "点", "压力", "压力下限"),
    ("PRESSURE_MAX", 100, "点", "压力", "压力上限，达上限只降效率不结束人生"),
    ("PRESSURE_FREE", 40, "点", "压力", "≤40 满效率"),
    ("PRESSURE_HIGH", 70, "点", "压力", "40-70 线性降效；70 处效率 70%"),
    ("EFF_MID_SLOPE", 0.30, "系数", "压力", "40→70 共损失 30% 效率"),
    ("EFF_HIGH_SLOPE", 0.40, "系数", "压力", "70→100 再损失 40%，落到底限"),
    ("EFF_MIN", 0.30, "系数", "压力", "满压力仍保留 30% 最低效率"),
    ("PRESSURE_BASE", -12, "点/年", "压力", "每年基础恢复 12 点"),
    ("ACADEMIC_GAIN", 8, "点/100%学习", "成长", "学业值 = 8 × 学习占比 × 效率 × 阶段侧重"),
    ("ACADEMIC_MAX", 100, "点", "成长", "学业值上限 100"),
    ("SKILL_MAX", 10, "级", "成长", "沟通表达与动手创作上限 10 级"),
    ("SIDE_BASE_STUDENT", 20000, "元", "收入", "21 岁及以下副业基础值"),
    ("SIDE_BASE_ADULT", 35000, "元", "收入", "22 岁起副业基础值"),
    ("SIDE_RATIO_REF", 0.15, "比例", "收入", "副业收益按 副业占比/15% 线性放大"),
    ("SIDE_CAP", 260000, "元", "收入", "单年副业收益硬顶"),
    ("SALARY_BASE", 62000, "元", "收入", "22 岁起薪 = 62000 × (0.7 + 学业值/100)"),
    ("SALARY_JOB_REF", 0.60, "比例", "收入", "打工占比按 60% 归一"),
    ("SALARY_JOB_CAP", 1.30, "系数", "收入", "打工归一上限 1.3"),
    ("SALARY_INCOME_CAP", 1.50, "系数", "收入", "当年工资收入 ≤ 薪资 × 1.5"),
    ("SALARY_GROWTH_BASE", 0.010, "年增长率", "收入", "固定年增长 1%"),
    ("SALARY_GROWTH_JOB", 0.040, "年增长率", "收入", "打工贡献 4% × 打工归一 × 效率"),
    ("PROMO_AGES", "27;32;38;45", "岁", "收入", "四个晋升判定年龄"),
    ("PROMO_RAISE", 1.22, "系数", "收入", "晋升后薪资 ×1.22"),
    ("PROMO_BASE_PROB", 0.50, "概率", "收入", "晋升基础概率 50%"),
    ("PROMO_COMM_COEF", 0.04, "概率/级", "收入", "沟通每级 +4% 晋升概率"),
    ("PROMO_COMM_REQ", 2.5, "级", "收入", "沟通低于 2.5 级不触发晋升"),
    ("EXIT_CAP", 30000000, "元", "创业", "单次项目退出收益上限，等于目标的 30%"),
    ("EVENT_CAP", 3000000, "元", "创业", "单次事件收益上限（含 6 点大赚）"),
    ("PREP_BASE", 0.55, "系数", "创业", "准备度基数"),
    ("PREP_CREATION", 0.05, "系数/级", "创业", "创作每级 +0.05 准备度"),
    ("PREP_NETWORK", 0.003, "系数/点", "创业", "人脉每点 +0.003 准备度"),
    ("PREP_COMM", 0.03, "系数/级", "创业", "沟通每级 +0.03 准备度"),
    ("PREP_SIDE", 0.50, "系数", "创业", "副业投入超出门槛部分 ×0.5"),
    ("PREP_MIN", 0.40, "系数", "创业", "准备度下限"),
    ("PREP_MAX", 2.00, "系数", "创业", "准备度上限"),
    ("PROJECT_PROB_MIN", 0.03, "概率", "创业", "项目成功率下限"),
    ("PROJECT_PROB_MAX", 0.65, "概率", "创业", "项目成功率上限"),
    ("PRESSURE_PROB_PENALTY", 0.35, "系数", "创业", "压力 70-100 时成功率最多再降 35%"),
    ("SOCIAL_NETWORK_GAIN", 2.5, "点/10%社交", "社交", "社交投入每 10% 得 2.5 点人脉 × 随机 0.45-1.55 × 效率"),
    ("SOCIAL_NETWORK_MAX", 100, "点", "社交", "人脉上限 100"),
    ("SOCIAL_COMM_GAIN", 0.22, "级/5%社交", "社交", "社交每 5% 提升 0.22 级沟通"),
    ("CREATION_GAIN", 0.25, "级/10%副业", "社交", "副业每 10% 提升 0.25 级创作（项目期 ×0.7）"),
    ("DICE_COUNT", 1, "个", "骰子", "初版单骰；多骰取优作为后续可配置开关"),
]

# ---------------------------------------------------------------- 阶段
STAGES = [
    # id, 名称, 开始, 结束, 基础账单, 零花钱, 侧重系数, 核心目标, 收入包装, 备注
    ("S01", "小学", 6, 11, 8000, 1000, 1.00, "学习习惯与基础成绩",
     "零花钱、家庭帮忙奖励、竞赛奖金", "不使用童工表达，不设稳定打工线"),
    ("S02", "初中", 12, 14, 10000, 1500, 1.00, "中考分流与兴趣接触",
     "零花钱、竞赛奖励、合规实践", ""),
    ("S03", "高中", 15, 17, 15000, 2500, 1.00, "高考或职校方向",
     "零花钱、奖学金、竞赛奖励、适龄实习", "职校路线与普高同表，由 goal 分支区分"),
    ("S04", "大学", 18, 21, 22000, 8000, 0.80, "专业能力、实习、副业",
     "生活费、奖学金、适龄实习、校园项目", "阶段侧重系数 0.80，课外技能成长更划算"),
    ("S05", "职场前期", 22, 30, 42000, 0, 0.60, "职业起点、储蓄、副业验证",
     "工资、绩效、副业、轻量项目", ""),
    ("S06", "职场中期", 31, 45, 75000, 0, 0.50, "收入跃迁与资产积累",
     "工资、项目分红、创业收益、人脉机会", ""),
    ("S07", "职场后期", 46, 60, 70000, 0, 0.40, "风险控制与退休结算",
     "工资、经营收益、退休结算", "账单不降反升，体现医疗与家庭支出"),
]

# ---------------------------------------------------------------- 行动规则
ACTIONS = [
    # id, 名称, 最小, 最大, 压力系数, 主要产出, 公式, 备注
    ("A01", "学习", 0.00, 1.00, 18,
     "学业值",
     "学业值 += 8 × 学习占比 × 效率 × 阶段侧重；仅 21 岁及以下结算",
     "22 岁起学习不再产出学业值，转为事件与技能来源"),
    ("A02", "打工", 0.00, 1.00, 25,
     "工资 / 职场经验",
     "工资收入 = 薪资 × clamp(打工占比/0.60, 0, 1.3) × 效率，≤ 薪资 × 1.5",
     "22 岁前无工资，只作为合规实践与实习加成"),
    ("A03", "副业", 0.00, 1.00, 26,
     "副业收入 / 创作技能",
     "副业收入 = 基础值 × (副业占比/0.15) × 收益骰 × 效率 × (1+5%×(创作-1))，≤ 26 万",
     "创作技能 += 0.25 × (占比/0.10)，项目期 ×0.7"),
    ("A04", "额外休息", 0.00, 1.00, -35,
     "压力恢复",
     "压力 += -35 × 占比；不产生收入",
     "区别于日常睡眠，只表示主动娱乐、运动、旅行"),
    ("A05", "社交", 0.00, 1.00, -8,
     "人脉 / 沟通技能 / NPC 机会",
     "人脉 += 2.5 × (占比/0.10) × 随机(0.45-1.55) × 效率；沟通 += 0.22 × (占比/0.05)",
     "投入不保证好感，只提高相遇与好感概率"),
]

# ---------------------------------------------------------------- 收入来源
INCOME = [
    # id, 名称, 适用, 类型, 基础值, 公式, 上限, 合规说明
    ("INC-01", "家庭零花钱/生活费", "S01-S04（6-21 岁）", "FIXED", "见 stage.allowance",
     "每年固定发放，不受时间分配影响", "—", "学生期不设正式雇佣收入"),
    ("INC-02", "副业零散收入", "6-60 岁，副业占比≥5%", "FORMULA",
     "学生 20000 / 成人 35000",
     "基础值 × (副业占比/0.15) × 收益骰 × 效率 × (1+5%×(创作-1))",
     "260000/年", "学生期包装为旧物交换、创作、家庭帮忙"),
    ("INC-03", "工资", "22-60 岁", "FORMULA",
     "62000 × (0.7 + 学业值/100)",
     "薪资 × clamp(打工占比/0.60,0,1.3) × 效率；年增长 1% + 4%×打工归一×效率；晋升 ×1.22",
     "薪资×1.5/年", "受学历、沟通、行业周期与事件修正"),
    ("INC-04", "项目退出收益", "22 岁起，见 project.csv", "DICE",
     "T1 100-300 万 / T2 500-1200 万 / T3 1800-3000 万",
     "区间随机值 × 收益骰 × 准备度，≤ 3000 万", "30000000/次",
     "保本兜底：失败返还本金"),
    ("INC-05", "事件性奖励", "由事件触发", "EVENT", "见 event_option.base_amount",
     "基础额 × 对应骰子倍率 + 固定加成，≤ 300 万", "3000000/次",
     "含竞赛奖金、奖学金、实习补贴、引荐机会"),
]

# ---------------------------------------------------------------- 账单
BILLS = [
    # id, 适用, 类型, 金额, 是否通胀, 压力变化, 触发, 备注
    ("BILL-B01", "S01", "BASE", 8000, "YES", 0, "每年", "小学基础生活账单"),
    ("BILL-B02", "S02", "BASE", 10000, "YES", 0, "每年", "初中基础生活账单"),
    ("BILL-B03", "S03", "BASE", 15000, "YES", 0, "每年", "高中基础生活账单（含学杂）"),
    ("BILL-B04", "S04", "BASE", 22000, "YES", 0, "每年", "大学基础生活账单"),
    ("BILL-B05", "S05", "BASE", 42000, "YES", 0, "每年", "职场前期（含房租）"),
    ("BILL-B06", "S06", "BASE", 75000, "YES", 0, "每年", "职场中期（含家庭）"),
    ("BILL-B07", "S07", "BASE", 70000, "YES", 0, "每年", "职场后期（账单不随退休下降）"),
    ("BILL-K18", "18 岁", "KEY", 10000, "YES", 4, "固定事件", "升学/学杂一次性支出"),
    ("BILL-K22", "22 岁", "KEY", 8000, "YES", 4, "固定事件", "入职搬迁与置装"),
    ("BILL-K25", "25 岁", "KEY", 20000, "YES", 4, "固定事件", "租房押金"),
    ("BILL-K30", "30 岁", "KEY", 30000, "YES", 4, "固定事件", "家庭/医疗周转"),
    ("BILL-K35", "35 岁", "KEY", 25000, "YES", 4, "固定事件", "家庭支出"),
    ("BILL-K40", "40 岁", "KEY", 40000, "YES", 4, "固定事件", "医疗/家庭支出"),
    ("BILL-K45", "45 岁", "KEY", 50000, "YES", 4, "固定事件", "医疗支出"),
    ("BILL-K50", "50 岁", "KEY", 30000, "YES", 4, "固定事件", "家庭/维修"),
    ("BILL-K55", "55 岁", "KEY", 30000, "YES", 4, "固定事件", "健康/家庭"),
]

CONSUMER_TIERS = [
    # id, 名称, 账单系数, 压力变化, 社交加成, 备注
    ("CT-01", "节俭", 0.75, 3, -0.10, "现金压力小，但社交场景受限；压力 +3/年"),
    ("CT-02", "普通", 1.00, 0, 0.00, "默认档位，无额外修正"),
    ("CT-03", "体面", 1.40, -4, 0.10, "账单显著上升，压力 -4、社交获取 +10%；设计初值待校准"),
]

# ---------------------------------------------------------------- 骰子
DICE_OUTCOMES = [
    # group, roll, band, multiplier, pressure, desc, note
    ("D-EXAM", 1, "失手", 0.00, 3, "发挥失常，目标未达成", "不额外扣钱，只损失机会窗口"),
    ("D-EXAM", 2, "勉强", 0.60, 1, "勉强及格，进入备选分支", ""),
    ("D-EXAM", 3, "正常", 0.80, 0, "正常发挥", ""),
    ("D-EXAM", 4, "良好", 1.00, 0, "进入目标分支", "基准值"),
    ("D-EXAM", 5, "优秀", 1.20, -1, "进入优选分支并附带奖励", ""),
    ("D-EXAM", 6, "超常", 1.50, -2, "超常发挥，触达隐藏机会", "奖励受 EVENT_CAP 约束"),
    ("D-EARN", 1, "亏损", 0.50, 2, "副业/项目收益折半", "V0.2 收益骰"),
    ("D-EARN", 2, "偏弱", 0.80, 1, "收益略低于预期", ""),
    ("D-EARN", 3, "平淡", 0.80, 1, "收益略低于预期", ""),
    ("D-EARN", 4, "正常", 1.00, 0, "按基准结算", ""),
    ("D-EARN", 5, "正常偏高", 1.00, 0, "按基准结算", ""),
    ("D-EARN", 6, "大赚", 1.40, -1, "收益放大 40%", "单次封顶 3000 万（项目）/300 万（事件）"),
    ("D-OPP", 1, "未抓住", 0.00, 0, "机会没抓住，不亏本", "对应 PRD 8.2 的 1 点"),
    ("D-OPP", 2, "小赚", 0.50, 0, "方向大致正确，小赚", "2-3 点共用档位"),
    ("D-OPP", 3, "小赚", 0.50, 0, "方向大致正确，小赚", "2-3 点共用档位"),
    ("D-OPP", 4, "赚钱", 1.00, 0, "判断正确，中等收益", "4-5 点共用档位"),
    ("D-OPP", 5, "赚钱", 1.00, 0, "判断正确，中等收益", "4-5 点共用档位"),
    ("D-OPP", 6, "大赚", 2.00, 0, "大赚，受单次上限严格约束", "不得单次完成大半 1 亿缺口"),
    ("D-SOCIAL", 1, "没深交", 0.00, 2, "关系没有进展，产生少量应酬压力", "不扣大额资源"),
    ("D-SOCIAL", 2, "点头之交", 0.50, 0, "有联系方式但无实质进展", ""),
    ("D-SOCIAL", 3, "聊得来", 0.80, 0, "好感小幅提升", ""),
    ("D-SOCIAL", 4, "关系加深", 1.00, 0, "正常好感提升", ""),
    ("D-SOCIAL", 5, "投缘", 1.20, -1, "好感明显提升并解锁专属线索", ""),
    ("D-SOCIAL", 6, "一见如故", 1.50, -2, "直接进入下一档好感并触发关系事件", "每 NPC 仅一次"),
]

# ---------------------------------------------------------------- 特殊格
SPECIAL = {
    6: ["S-ENTRY-01"], 9: ["S-CONTEST-01"], 10: ["S-FAMILY-01"], 11: ["S-EXAM-01"],
    12: ["S-CHOICE-01"], 13: ["S-CONTEST-02"], 14: ["S-EXAM-02"], 15: ["S-TRACK-01"],
    16: ["S-CONTEST-03"], 17: ["S-EXAM-03"], 18: ["S-ENTRY-02"], 19: ["S-INTERN-01"],
    20: ["S-STARTUP-01"], 21: ["S-JOB-01"], 22: ["S-JOB-02"], 24: ["S-CYCLE-01"],
    25: ["S-JOB-03"], 27: ["S-PROMO-01"], 28: ["S-NPC-01"], 30: ["S-PROJ-01"],
    32: ["S-PROMO-02"], 35: ["S-JOB-04", "S-FAM-01"], 37: ["S-PROJ-02"],
    38: ["S-PROMO-03"], 40: ["S-NPC-02"], 45: ["S-PROMO-04"], 47: ["S-CYCLE-02"],
    48: ["S-FAM-02"], 50: ["S-MED-01"], 60: ["S-RETIRE-01", "S-LEGACY-01"],
}

MARKET = {
    6: "MKT-BOOM", 13: "MKT-BOOM", 20: "MKT-BOOM", 24: "MKT-BOOM", 33: "MKT-BOOM",
    30: "MKT-RECESSION", 41: "MKT-RECESSION", 47: "MKT-RECESSION", 53: "MKT-RECESSION",
}

MARKET_DEFS = [
    # tag, 名称, 副业/项目收益修正, 项目成功率修正, 求职/跳槽修正, 压力变化, 备注
    ("MKT-NEUTRAL", "平稳期", 1.00, 0.00, 0.00, 0, "默认市场状态"),
    ("MKT-BOOM", "扩张期", 1.10, 0.05, 0.10, -1, "版本固定，按年龄格写死，不做随机"),
    ("MKT-RECESSION", "收缩期", 0.90, -0.05, -0.15, 2, "版本固定；裁员与转行事件的背景"),
]

STAGE_OF_AGE = {}
for sid, _n, s, e, *_rest in STAGES:
    for a in range(s, e + 1):
        STAGE_OF_AGE[a] = sid

# ---------------------------------------------------------------- 事件与选项
# option: (oid, 文案, 条件, 现金消耗, 人脉消耗, 骰组, 基准额, 固定现金, 学业, 人脉增, 沟通, 创作, 压力, 解锁, 备注)
def O(oid, label, require="", cost_cash=0, cost_network=0, dice="", base=0, cash=0,
      acad=0, netw=0, comm=0, crea=0, press=0, unlock="", note=""):
    return (oid, label, require, cost_cash, cost_network, dice, base, cash,
            acad, netw, comm, crea, press, unlock, note)


EVENTS = [
    # (id, 名称, 类型, 年龄, 固定?, 前置, 主解锁, 日志文案, 选项[])
    ("S-ENTRY-01", "入学第一天", "ENTRY", 6, "FIXED", "", "GOAL-01",
     "你第一次背上书包走进校门。", [
         O("A", "举手做自我介绍", comm=0.2, netw=1, press=1, note="先建立同学关系"),
         O("B", "安静观察，认座位", netw=0.5, press=-1, note="稳妥但慢热"),
     ]),
    ("S-CONTEST-01", "学科竞赛选拔", "CONTEST", 9, "FIXED", "学业值≥15", "GOAL-01",
     "老师问要不要报名区里的学科竞赛。", [
         O("A", "报名冲刺", "学业值≥15", dice="D-EXAM", base=2000, acad=6, press=6,
           note="学业值 +6，奖金按判定骰结算"),
         O("B", "稳妥备赛", acad=3, press=2),
         O("C", "不参加", press=-1, note="把时间留给别的行动"),
     ]),
    ("S-FAMILY-01", "家里的变化", "FAMILY", 10, "RANDOM", "", "",
     "父母的工作有变动，家里的节奏被打破。", [
         O("A", "帮家里分担", cash=3000, comm=0.1, press=3),
         O("B", "照常专注学习", acad=3, press=1),
         O("C", "自己找零活补贴", cash=5000, crea=0.2, press=4, note="合规包装为旧物交换与跑腿"),
     ]),
    ("S-EXAM-01", "小升初", "EXAM", 11, "FIXED", "", "GOAL-02",
     "小升初结果决定你进哪所初中。", [
         O("A", "冲刺重点初中", dice="D-EXAM", acad=4, press=5, unlock="EDU-KEY",
           note="判定成功进入重点初中（侧重系数 +0.1）"),
         O("B", "就近入学", press=-3, unlock="EDU-NORMAL"),
     ]),
    ("S-CHOICE-01", "兴趣选择", "CHOICE", 12, "FIXED", "", "",
     "课外时间要选一个方向。", [
         O("A", "报编程/手工班", cost_cash=2000, crea=0.5, press=1),
         O("B", "参加体育社团", netw=1, press=-4),
         O("C", "什么都不选", press=-2, note="省下钱和时间，但少一次技能起点"),
     ]),
    ("S-CONTEST-02", "初中竞赛", "CONTEST", 13, "FIXED", "学业值≥30", "",
     "这次竞赛有机会拿到升学加分。", [
         O("A", "参赛", dice="D-EXAM", base=3000, acad=4, press=5),
         O("B", "只做备赛陪练", acad=1, press=1),
     ]),
    ("S-EXAM-02", "中考", "EXAM", 14, "FIXED", "", "GOAL-03",
     "中考决定普高还是职校。", [
         O("A", "普高冲刺", dice="D-EXAM", acad=5, press=4, unlock="EDU-HIGH"),
         O("B", "走职校路线", crea=0.6, press=-2, unlock="EDU-VOC",
           note="更早接触实操，后续走技能路线"),
         O("C", "中专并开始打工", cash=6000, crea=0.3, press=2, unlock="EDU-VOC2"),
     ]),
    ("S-TRACK-01", "分科与专业方向", "CHOICE", 15, "FIXED", "", "",
     "你要为接下来几年定一个方向。", [
         O("A", "理科方向", acad=4, press=2),
         O("B", "文科方向", comm=0.3, netw=1),
         O("C", "职校专业方向", crea=0.5),
     ]),
    ("S-CONTEST-03", "技能大赛", "CONTEST", 16, "FIXED", "创作≥1.5", "",
     "技能大赛开放报名，前几名有奖金和企业关注。", [
         O("A", "参赛", dice="D-EXAM", base=5000, crea=0.6, press=5),
         O("B", "只在旁边看", crea=0.2, netw=0.5),
     ]),
    ("S-EXAM-03", "高考", "EXAM", 17, "FIXED", "", "GOAL-04",
     "高考成绩决定学历起点。", [
         O("A", "冲刺本科", dice="D-EXAM", acad=6, press=6, unlock="EDU-BACHELOR"),
         O("B", "稳妥专科", acad=2, press=1, unlock="EDU-COLLEGE"),
         O("C", "直接就业", cash=8000, press=2, unlock="CAREER-EARLY",
           note="提前进入职场，学历上限降低"),
     ]),
    ("S-ENTRY-02", "大学第一年", "ENTRY", 18, "FIXED", "", "GOAL-05",
     "学费和住宿费要一起交。", [
         O("A", "申请奖学金", dice="D-EXAM", base=8000, acad=2, press=2),
         O("B", "勤工俭学", cash=6000, press=4, comm=0.1),
         O("C", "专注课程", acad=4, press=1),
     ]),
    ("S-INTERN-01", "实习机会", "INTERN", 19, "FIXED", "", "",
     "学长转来一份实习招聘。", [
         O("A", "去大公司实习", dice="D-EXAM", base=12000, comm=0.3, netw=2, press=5),
         O("B", "本地小公司实习", cash=6000, comm=0.2, press=2),
         O("C", "不去实习", acad=2, note="把时间留给课程"),
     ]),
    ("S-STARTUP-01", "校园创业比赛", "STARTUP", 20, "FIXED", "", "PROJ-SEED",
     "学校办创业比赛，奖金和孵化名额都能拿到。", [
         O("A", "组队参赛", cost_cash=3000, dice="D-OPP", base=20000, crea=0.4, netw=2,
           press=4, unlock="PROJ-SEED"),
         O("B", "只做观众", netw=1),
     ]),
    ("S-JOB-01", "毕业求职", "JOB", 21, "FIXED", "", "GOAL-05",
     "毕业季，你要投简历了。", [
         O("A", "投大公司", dice="D-EXAM", comm=0.2, netw=1, press=4, unlock="JOB-BIG",
           note="成功则起薪 ×1.15"),
         O("B", "投中小企业", dice="D-EXAM", press=2, unlock="JOB-SME"),
         O("C", "先做副业过渡", crea=0.4, unlock="JOB-FREE", note="起薪 ×0.85，但创作起点更高"),
     ]),
    ("S-JOB-02", "入职试用期", "JOB", 22, "FIXED", "", "GOAL-06",
     "试用期一年，表现决定能不能留下。", [
         O("A", "全力表现", press=6, comm=0.3, unlock="JOB-PASS", note="转正后薪资 +5%"),
         O("B", "按部就班", press=2, unlock="JOB-PASS"),
     ]),
    ("S-CYCLE-01", "行业进入扩张期", "CYCLE", 24, "FIXED", "", "",
     "行业在扩张，跳槽的人普遍涨薪。", [
         O("A", "趁热跳槽", dice="D-EXAM", press=4, unlock="SALARY-UP"),
         O("B", "稳住当前位置", press=-1, netw=1),
     ]),
    ("S-JOB-03", "跳槽窗口", "JOB", 25, "FIXED", "", "",
     "猎头打来电话。", [
         O("A", "跳槽", dice="D-EXAM", comm=0.2, press=5, unlock="SALARY-UP"),
         O("B", "留在原公司", netw=1, press=-1),
     ]),
    ("S-PROMO-01", "第一次晋升机会", "PROMO", 27, "FIXED", "沟通≥2.5", "GOAL-07",
     "主管位置空出来了。", [
         O("A", "争取晋升", "沟通≥2.5", dice="D-EXAM", comm=0.3, press=6, unlock="PROMO"),
         O("B", "不争，先积累", press=-2, netw=1),
     ]),
    ("S-NPC-01", "贵人引荐", "SOCIAL", 28, "FIXED", "", "GOAL-07",
     "一位老同事愿意把你引荐给更大的平台。", [
         O("A", "接受引荐", cost_network=15, dice="D-OPP", base=30000, netw=1, press=2),
         O("B", "婉拒", press=-1, note="保住人情，留到更关键的节点"),
     ]),
    ("S-PROJ-01", "第一个创业窗口", "STARTUP", 30, "FIXED", "", "",
     "有人拉你合伙做点小生意。", [
         O("A", "启动 T1 小型生意", cost_cash=60000, dice="D-OPP", press=6, unlock="PROJ-T1"),
         O("B", "再等等", press=-1),
     ]),
    ("S-PROMO-02", "第二次晋升机会", "PROMO", 32, "FIXED", "沟通≥3.5", "GOAL-07",
     "部门要设一个新的负责人。", [
         O("A", "争取晋升", "沟通≥3.5", dice="D-EXAM", comm=0.2, press=6, unlock="PROMO"),
         O("B", "不争", press=-2),
     ]),
    ("S-JOB-04", "中年跳槽窗口", "JOB", 35, "FIXED", "", "",
     "同行开出更高的价码，但稳定性未知。", [
         O("A", "跳槽", dice="D-EXAM", press=5, unlock="SALARY-UP2"),
         O("B", "留下", netw=1, press=-1),
     ]),
    ("S-FAM-01", "家庭大额支出", "FAMILY", 35, "FIXED", "", "",
     "家里需要一笔钱周转。", [
         O("A", "全额自付", cash=-25000, press=2),
         O("B", "分期，先付一部分", cash=-5000, press=5, note="剩余 20000 记入负债"),
         O("C", "全家降级方案", cash=-10000, press=3, netw=-1),
     ]),
    ("S-PROJ-02", "第二个创业窗口", "STARTUP", 37, "FIXED", "创作≥3", "",
     "这一次是可以做大的项目。", [
         O("A", "启动 T2 成长型项目", cost_cash=400000, dice="D-OPP", press=8, unlock="PROJ-T2"),
         O("B", "继续观望", press=-1),
         O("C", "启动 T3 规模化创业", require="净资产≥10000000", cost_cash=1500000,
           dice="D-OPP", press=10, unlock="PROJ-T3",
           note="仅 GOAL-10（净资产 1000 万）达成后出现；启动本金 150 万，退出收益受 3000 万上限约束"),
     ]),
    ("S-PROMO-03", "第三次晋升机会", "PROMO", 38, "FIXED", "沟通≥4.5", "GOAL-07",
     "公司要成立新业务线。", [
         O("A", "争取负责人", "沟通≥4.5", dice="D-EXAM", comm=0.2, press=7, unlock="PROMO"),
         O("B", "留在原岗位", press=-2),
     ]),
    ("S-NPC-02", "合伙人分歧", "SOCIAL", 40, "FIXED", "存在进行中项目", "",
     "合伙人对方向有不同判断。", [
         O("A", "坐下来谈清楚", cost_network=10, comm=0.3, press=3),
         O("B", "拆伙各自做", cash=-20000, press=6),
         O("C", "先让步", press=4, netw=-1),
     ]),
    ("S-PROMO-04", "最后一次晋升机会", "PROMO", 45, "FIXED", "沟通≥5.5", "GOAL-07",
     "45 岁，这可能是最后一次向上走的机会。", [
         O("A", "争取晋升", "沟通≥5.5", dice="D-EXAM", press=7, unlock="PROMO"),
         O("B", "守住现有位置", press=-3),
     ]),
    ("S-CYCLE-02", "行业转入收缩期", "CYCLE", 47, "FIXED", "", "",
     "裁员消息开始出现，行业在收缩。", [
         O("A", "花钱学新技能转行", cost_cash=10000, crea=0.4, press=5),
         O("B", "守住岗位", press=2),
         O("C", "把副业加码", crea=0.3, press=4),
     ]),
    ("S-FAM-02", "子女教育支出", "FAMILY", 48, "FIXED", "", "",
     "孩子的教育投入摆在桌面上。", [
         O("A", "重点投入", cash=-40000, comm=0.2, press=3),
         O("B", "选公办路线", cash=-15000, press=1),
         O("C", "暂不额外投入", netw=-1, press=1),
     ]),
    ("S-MED-01", "健康警报", "MEDICAL", 50, "FIXED", "", "",
     "体检报告有几项指标不太好。", [
         O("A", "及时治疗并调整作息", cash=-30000, press=-5),
         O("B", "硬扛，先忙工作", cash=-5000, press=12),
     ]),
    ("S-RETIRE-01", "退休", "RETIRE", 60, "FIXED", "", "GOAL-12",
     "60 岁，这一代人生走到结算点。", [
         O("A", "平稳退休", press=-10, unlock="RETIRE-CALM"),
         O("B", "接一个收尾项目", dice="D-OPP", base=80000, press=8, unlock="RETIRE-PROJECT"),
     ]),
    ("S-LEGACY-01", "传承交接", "LEGACY", 60, "FIXED", "", "",
     "把这一代的东西整理好，交给下一代。", [
         O("A", "整理家族档案", comm=0.2, unlock="CODEX-FAMILY"),
         O("B", "挑选传家宝留给下一代", unlock="HEIRLOOM-SELECT"),
     ]),
]

EVENT_META = {
    "S-ENTRY-01": ("GOAL-01", "第一次走进校门，同学关系从这里开始"),
    "S-CONTEST-01": ("GOAL-01", "竞赛是学生期最直接的加分与奖金来源"),
    "S-FAMILY-01": ("", "家庭事件优先影响现金与压力，不判负"),
    "S-EXAM-01": ("GOAL-02", "小升初结果决定初中阶段侧重系数"),
    "S-CHOICE-01": ("", "兴趣决定技能起点，也可能一分不花"),
    "S-CONTEST-02": ("", "竞赛成绩可换升学加分"),
    "S-EXAM-02": ("GOAL-03", "中考分流：普高 / 职校 / 中专就业"),
    "S-TRACK-01": ("", "分科影响学业与技能成长方向"),
    "S-CONTEST-03": ("", "技能大赛是创作技能的第一次公开验证"),
    "S-EXAM-03": ("GOAL-04", "高考决定学历起点与起薪系数"),
    "S-ENTRY-02": ("GOAL-05", "大学第一年同时触发 BILL-K18"),
    "S-INTERN-01": ("", "实习决定毕业求职的起点"),
    "S-STARTUP-01": ("PROJ-SEED", "校园创业比赛可解锁第一个项目额度"),
    "S-JOB-01": ("GOAL-05", "求职结果决定 22 岁起薪档"),
    "S-JOB-02": ("GOAL-06", "试用期决定是否转正"),
    "S-CYCLE-01": ("", "扩张期跳槽成功率更高（市场修正）"),
    "S-JOB-03": ("", "常规跳槽窗口"),
    "S-PROMO-01": ("GOAL-07", "第一次晋升判定"),
    "S-NPC-01": ("", "人脉主动消耗换机会的样例"),
    "S-PROJ-01": ("", "T1 项目入口"),
    "S-PROMO-02": ("GOAL-07", "第二次晋升判定"),
    "S-JOB-04": ("", "中年跳槽，收益高但风险高"),
    "S-FAM-01": ("", "关键账单的玩家选择版本"),
    "S-PROJ-02": ("", "T2 项目入口"),
    "S-PROMO-03": ("GOAL-07", "第三次晋升判定"),
    "S-NPC-02": ("", "NPC 分歧事件，影响项目与关系"),
    "S-PROMO-04": ("GOAL-07", "最后一次晋升判定"),
    "S-CYCLE-02": ("", "收缩期：转行、守岗、副业加码三选一"),
    "S-FAM-02": ("", "子女教育支出，体面档位更容易触发"),
    "S-MED-01": ("", "医疗账单与压力二选一"),
    "S-RETIRE-01": ("GOAL-12", "退休结算，提前破亿不提前结束"),
    "S-LEGACY-01": ("", "传给下一代：档案与传家宝"),
}

# ---------------------------------------------------------------- 项目
PROJECTS = [
    # code, 名称, 最低年龄, 持续年, 启动本金, 最低副业占比, 收益下限, 收益上限, 基础成功率, 冷却年, 需要创作, 需要人脉, 需要沟通, 备注
    ("T1", "小型生意", 22, 2, 60000, 0.20, 1000000, 3000000, 0.50, 2, 1.5, 20, 1.0,
     "启动最早、门槛最低，适合验证副业路线"),
    ("T2", "成长型项目", 25, 3, 400000, 0.25, 5000000, 12000000, 0.28, 2, 3.5, 45, 2.0,
     "需要创作与人脉双门槛"),
    ("T3", "规模化创业", 30, 4, 1500000, 0.30, 18000000, 30000000, 0.16, 3, 6.0, 70, 3.0,
     "单次退出直接触顶 3000 万，破亿仍需多次叠加"),
]

SKILLS = [
    ("SK-01", "沟通表达", 10, "社交、求职、晋升、引荐与谈判",
     "社交每 5% 投入 +0.22 级；事件选项可加；不随普通学习自动增长",
     "每级：晋升概率 +4%、求职/引荐成功率 +1%", "主要影响概率，不影响直接产出"),
    ("SK-02", "动手创作", 10, "副业、创业项目、内容与手艺",
     "副业每 10% 投入 +0.25 级（项目期 ×0.7）；事件与项目可加",
     "每级：副业收益 +5%、项目准备度 +0.05", "学生期成长受阶段侧重系数影响"),
]

NPCS = [
    # id, 名称, 阶段, 性格, 好感档位, 帮助, 专属事件, 冷却, 备注
    ("NPC-01", "同桌·林小满", "S01-S02", "慢热但可靠",
     "30 熟人 / 60 朋友 / 85 挚友", "学业互助：学业值 +2/年（朋友档起）",
     "S-EXAM-02", 1, "泛人脉之外的第一个关键关系"),
    ("NPC-02", "班主任·陈老师", "S01-S03", "严格、看长期",
     "40 认可 / 70 器重", "升学推荐：中考/高考判定 +0.1 成功率",
     "S-EXAM-03", 2, "器重档可写推荐信"),
    ("NPC-03", "学长·周野", "S04-S05", "机会主义者",
     "35 认识 / 65 信任", "内推：求职与跳槽判定 +0.15 成功率",
     "S-JOB-01", 2, "信任档才愿意真内推"),
    ("NPC-04", "合伙人·苏晴", "S05-S06", "理性、看数字",
     "45 合作 / 75 深度合作", "项目准备度 +0.2，失败冷却 -1 年",
     "S-NPC-02", 3, "深度合作可共担本金"),
    ("NPC-05", "客户·老赵", "S05-S06", "爽快、重人情",
     "40 熟客 / 70 老关系", "副业收益 +15%，可介绍订单",
     "S-NPC-01", 2, "人脉兑现的主动消耗入口"),
    ("NPC-06", "家人·母亲", "S01-S07", "务实、兜底",
     "固定 80（不可降低）", "压力 -3/年；应急周转 3 万（人情 -1）",
     "S-FAM-01", 2, "第一版不做强制借款，只做事件选项"),
]

GOALS = [
    # id, 阶段, 年龄窗, 指标, 阈值, 前置, 解锁, 未达成分支, 备注
    ("GOAL-01", "S01", "6-11", "学业值", 20, "", "竞赛与兴趣事件", "照常升入普通初中",
     "低惩罚：只影响可选事件"),
    ("GOAL-02", "S02", "11-12", "小升初判定", "D-EXAM≥4", "GOAL-01", "EDU-KEY 重点初中",
     "EDU-NORMAL 就近入学", "重点初中侧重系数 +0.1"),
    ("GOAL-03", "S02", "14-15", "中考判定", "D-EXAM≥4", "GOAL-02", "EDU-HIGH 普高",
     "EDU-VOC 职校 / EDU-VOC2 中专", "职校路线保留技能与创业入口"),
    ("GOAL-04", "S03", "17-18", "高考判定", "D-EXAM≥4", "GOAL-03", "EDU-BACHELOR 本科",
     "EDU-COLLEGE 专科 / CAREER-EARLY 直接就业", "学历影响起薪系数"),
    ("GOAL-05", "S04", "21-22", "毕业与求职", "学业≥60 且 沟通≥3", "GOAL-04", "JOB-BIG/JOB-SME/JOB-FREE",
     "起薪 ×0.85 的自由职业线", "三种求职结果都保留后续晋升入口"),
    ("GOAL-06", "S05", "22-23", "试用期转正", "打工占比≥50% 或 沟通≥3", "GOAL-05", "JOB-PASS 转正",
     "延长试用（次年再判）", "不转正不判负"),
    ("GOAL-07", "S05-S06", "27-45", "晋升判定", "D-EXAM≥4 且 沟通≥2.5", "GOAL-06", "PROMO 薪资 ×1.22",
     "原地积累（沟通 +0.2）", "四个晋升年龄共四次机会"),
    ("GOAL-08", "S05", "24-30", "副业验证", "连续 3 年副业≥15%", "", "PROJ-T1 提前解锁",
     "保持零散副业收入", "验证副业路线可玩性"),
    ("GOAL-09", "S05-S06", "任意", "现金里程碑", 1000000, "", "解锁 T2 项目额度",
     "继续积累", "百万级是第一阶段正反馈"),
    ("GOAL-10", "S06", "任意", "净资产里程碑", 10000000, "", "解锁 T3 项目额度",
     "继续积累", "千万级进入规模化创业区间"),
    ("GOAL-11", "S05-S07", "任意", "净资产里程碑", 100000000, "", "公平榜资格（仅第一代）",
     "继续推进至退休", "提前破亿不结束本局"),
    ("GOAL-12", "S07", "60", "退休结算", "RETIRE_AGE", "", "本代结算与家族档案",
     "—", "每代必须玩到 60 岁"),
]

CODEX = [
    # target_id, 名称, 分类, 稀有度, 解锁条件, 归属, heirloom_id, 备注
    ("E-ENDING-01", "平凡一生", "结局", "COMMON", "退休净资产 < 500 万", "本代", "", ""),
    ("E-ENDING-02", "小康之家", "结局", "COMMON", "500 万 ≤ 净资产 < 2000 万", "本代", "", ""),
    ("E-ENDING-03", "城市中产", "结局", "RARE", "2000 万 ≤ 净资产 < 5000 万", "本代", "", ""),
    ("E-ENDING-04", "一方富户", "结局", "RARE", "5000 万 ≤ 净资产 < 1 亿", "本代", "", ""),
    ("E-ENDING-05", "破亿人生", "结局", "EPIC", "1 亿 ≤ 净资产 < 2 亿", "本代", "", "公平榜资格线"),
    ("E-ENDING-06", "财富自由", "结局", "EPIC", "净资产 ≥ 2 亿", "本代", "", "对应大师段参考线"),
    ("C-NPC-01", "同桌·林小满", "人物", "COMMON", "NPC-01 好感达 60", "账号", "", "跨家族保留"),
    ("C-NPC-02", "班主任·陈老师", "人物", "RARE", "NPC-02 好感达 70", "账号", "", ""),
    ("C-NPC-03", "学长·周野", "人物", "RARE", "NPC-03 好感达 65", "账号", "", ""),
    ("C-NPC-04", "合伙人·苏晴", "人物", "EPIC", "NPC-04 好感达 75", "账号", "", ""),
    ("C-NPC-05", "客户·老赵", "人物", "RARE", "NPC-05 好感达 70", "账号", "", ""),
    ("C-NPC-06", "家人·母亲", "人物", "COMMON", "任意一代退休", "账号", "", "固定好感，保底条目"),
    ("C-EVENT-01", "高考逆袭", "事件", "EPIC", "S-EXAM-03 判定 6 点", "本代", "", ""),
    ("C-EVENT-02", "校园创业第一桶金", "事件", "RARE", "S-STARTUP-01 判定≥5 点", "本代", "", ""),
    ("C-EVENT-03", "引荐贵人", "事件", "RARE", "S-NPC-01 判定≥4 点", "本代", "", ""),
    ("C-EVENT-04", "平稳退休", "事件", "COMMON", "S-RETIRE-01 选 A", "本代", "", ""),
    ("C-EVENT-05", "家族档案", "事件", "RARE", "S-LEGACY-01 选 A", "账号", "", ""),
    ("C-HEIRLOOM-01", "书香门第", "传家宝", "RARE", "上一代退休净资产 ≥ 2000 万", "家族",
     "scholar_family", "数值复用 heirloom_collection\\heirloom_def.csv"),
    ("C-HEIRLOOM-02", "街坊人脉", "传家宝", "RARE", "上一代退休净资产 ≥ 2000 万", "家族",
     "neighbor_network", "同上"),
    ("C-HEIRLOOM-03", "生意经", "传家宝", "COMMON", "上一代退休净资产 ≥ 2000 万", "家族",
     "business_manual", "同上"),
    ("C-HEIRLOOM-04", "抗压体质", "传家宝", "RARE", "上一代退休净资产 ≥ 8000 万", "家族",
     "pressure_resilience", "同上"),
    ("C-HEIRLOOM-05", "商业眼光", "传家宝", "EPIC", "上一代退休净资产 ≥ 2 亿", "家族",
     "commercial_insight", "同上"),
]

CASES = [
    # id, 模块, 前置, 操作, 预期, 关联配置
    ("CORE-01", "年龄地图", "新开局", "连续推进 55 个年度格", "年龄 6→60 连续无跳格，阶段切换 7 次正确", "grid_event.csv"),
    ("CORE-02", "时间分配", "任意年度", "五项设为 0/0/0/0/100", "合法提交并结算，无非法拦截", "param.csv ALLOC_SUM"),
    ("CORE-03", "时间分配", "任意年度", "总和设为 95%", "禁止提交并提示差额", "param.csv ALLOC_STEP"),
    ("CORE-04", "压力", "压力 40", "投入 100% 学习", "效率 1.0，压力 +18-12+18=… 按公式结算，不越过 100", "action.csv A01"),
    ("CORE-05", "压力", "压力 100", "投入 100% 打工", "效率 0.30，收入仍为正，不触发结束人生", "param.csv EFF_MIN"),
    ("CORE-06", "账单", "现金 0，账单 8000", "年度结算", "现金转负→形成负债，压力 +1 档，不删档", "bill.csv BILL-B01"),
    ("CORE-07", "负债", "负债 10 万，有收入", "年度结算", "先还款再按 8% 计息，二次年利息基于剩余本金", "param.csv DEBT_RATE"),
    ("CORE-08", "收入", "22 岁，学业 80", "打工占比 60%", "起薪 62000×1.5=93000，收入 ≤ 薪资×1.5", "income_source.csv INC-03"),
    ("CORE-09", "副业", "副业占比 15%，创作 1 级", "收益骰 6 点", "收益 = 基础×1×1.4×效率，封顶 26 万", "dice_outcome.csv D-EARN"),
    ("CORE-10", "机会骰", "任意机会事件", "掷出 1 点", "收益为 0 且不额外扣款、不产生负债", "dice_outcome.csv D-OPP"),
    ("CORE-11", "机会骰", "T3 项目成功且 6 点", "结算退出", "单次收益 ≤ 3000 万，不超过目标的 30%", "param.csv EXIT_CAP"),
    ("CORE-12", "创业兜底", "T1 项目失败", "结算", "本金全额返还，压力 +10，进入 2 年冷却", "project.csv T1"),
    ("CORE-13", "技能", "社交投入 5%", "年度结算", "沟通 +0.22 级，不因普通学习自动增长", "skill.csv SK-01"),
    ("CORE-14", "目标", "小升初判定 1 点", "结算", "进入就近入学分支，不判负，后续事件仍可玩", "goal.csv GOAL-02"),
    ("CORE-15", "退休", "净资产已达 1 亿", "继续推进", "不提前结束，仍玩到 60 岁并出结算", "param.csv RETIRE_AGE"),
    ("CORE-16", "图鉴", "首次达成 E-ENDING-05", "重复达成同一结局", "target_id 去重，收集分不重复增加", "codex.csv E-ENDING-05"),
    ("CORE-17", "跨代", "第三代退休", "开启新家族", "现金/负债/人脉/增益清空，图鉴与结局保留", "codex.csv 归属列"),
]

NOTES = [
    ("配置批次", "第三批：核心循环 CORE-C1（2026-12-28）"),
    ("对应文档", "主 PRD 第 13 章配置表规划；第 3-10 章规则；附录 A.4 锁定数值"),
    ("批次关系", "第一批 heirloom_collection（传家宝收藏与存档字段）、第二批 collection_point（收藏点数与赛季商店）；本批为局内核心循环，不改动前两批"),
    ("数值来源", "V0.2 创业成长模型为唯一口径：工资基数 62000、T1-T3 项目、骰子倍率 0.5/0.8/0.8/1.0/1.0/1.4；V0.1 早期值（50000 起薪、1500 万封顶）作废"),
    ("全局参数", "6 岁开始、60 岁退休、55 个年度格、时间 5% 步进、五项总和 100%"),
    ("通胀口径", "账单按 (1+2%)^(age-6) 膨胀，基础账单与关键账单同步膨胀"),
    ("压力口径", "≤40 满效率；40-70 线性降到 70%；70-100 再降到 30% 底限；满压力不清零收益、不结束人生"),
    ("骰子口径", "四组：D-EXAM 判定骰、D-EARN 收益骰、D-OPP 机会骰、D-SOCIAL 社交骰；单次事件收益 ≤ 300 万，项目退出 ≤ 3000 万"),
    ("事件口径", "特殊格叠加在对应学年，不额外增加一年；每格仍分配当年 100% 时间"),
    ("固定与随机", "market_tag 与关键账单按版本固定；普通骰子与社交波动允许局部随机"),
    ("消费档位", "节俭 0.75 / 普通 1.00 / 体面 1.40，压力与社交修正为设计初值，待校准"),
    ("目标口径", "小目标未达成不判负，只影响解锁；每阶段至少保留一条低惩罚备选路线"),
    ("图鉴口径", "codex target_id 与 V0.6 收集评分、V0.7.2 去重规则一致；外观类复用 collection_point\\cosmetic_def_v071.csv"),
    ("传家宝口径", "通过 heirloom_id 程序化关联 heirloom_collection\\heirloom_def.csv，中文名与第一批统一，本批不重复定义数值"),
    ("本批未重复的表", "heirloom.csv 见第一批 heirloom_collection；leaderboard.csv 见 V0.5 榜单模型与 WBS 19.4/19.7；本批只按引用使用"),
    ("市场周期", "MKT-BOOM / MKT-NEUTRAL / MKT-RECESSION 按年龄格写死，属版本固定内容，不做随机"),
    ("待校准项", "消费档位系数、事件金额、NPC 好感阈值、机会骰准备度系数均为设计初值"),
    ("校验", "引用完整性、年龄连续性、分配与压力边界校验结果见 _validate.json"),
    ("编码", "UTF-8 BOM、逗号分隔、首行表头，可直接被 ConfigDatabase 读取"),
]

# ---------------------------------------------------------------- 表定义
def build_grid():
    rows = []
    for age in range(6, 61):
        sid = STAGE_OF_AGE[age]
        events = SPECIAL.get(age, [])
        key_bill = ""
        for b in BILLS:
            if b[1] == f"{age} 岁":
                key_bill = b[0]
                break
        market = MARKET.get(age, "MKT-NEUTRAL")
        if events:
            names = "、".join(dict(EVENTS_BY_ID)[e][0] for e in events)
            preview = f"{age} 岁特殊格：{names}"
        else:
            preview = f"{age} 岁普通学年格：可分配 100% 时间"
        rows.append([
            f"G{age:03d}", age, sid, "SPECIAL" if events else "REGULAR",
            ";".join(events), key_bill, market, preview,
        ])
    return rows


EVENTS_BY_ID = [(e[0], (e[1], e[3], e[2])) for e in EVENTS]

TABLES = []

def add(name, header, rows, widths=None, note=""):
    TABLES.append({"name": name, "header": header, "rows": rows, "widths": widths, "note": note})

add("说明", ["项", "内容"], [list(n) for n in NOTES])
add("参数", ["参数键", "取值", "单位", "分组", "说明"],
    [[p[0], p[1], p[2], p[3], p[4]] for p in PARAMS])
add("阶段", ["阶段ID", "名称", "开始年龄", "结束年龄", "学年格数", "基础账单", "零花钱", "侧重系数", "核心目标", "收入包装", "备注"],
    [[s[0], s[1], s[2], s[3], s[3] - s[2] + 1, s[4], s[5], s[6], s[7], s[8], s[9]] for s in STAGES])
add("行动规则", ["行动ID", "名称", "最小占比", "最大占比", "压力系数", "主要产出", "结算公式", "备注"],
    [[a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]] for a in ACTIONS])
add("收入来源", ["来源ID", "名称", "适用范围", "类型", "基础值", "结算公式", "上限", "合规说明"],
    [list(i) for i in INCOME])
add("账单", ["账单ID", "适用", "类型", "金额", "随通胀", "压力变化", "触发", "备注"],
    [list(b) for b in BILLS])
add("消费档位", ["档位ID", "名称", "账单系数", "压力变化", "社交加成", "备注"],
    [list(t) for t in CONSUMER_TIERS])
add("年龄格", ["节点ID", "年龄", "阶段ID", "格类型", "特殊事件", "关键账单", "市场标记", "预览文案"],
    build_grid())
add("市场周期", ["市场标记", "名称", "收益修正", "项目成功率修正", "求职/跳槽修正", "压力变化", "备注"],
    [list(m) for m in MARKET_DEFS])
add("事件定义", ["事件ID", "名称", "类型", "年龄", "固定/随机", "前置条件", "选项数", "主解锁", "日志文案", "备注"],
    [[e[0], e[1], e[2], e[3], e[4], e[5], len(e[8]), e[6], e[7],
      EVENT_META.get(e[0], ("", ""))[1]] for e in EVENTS])
add("事件选项", ["事件ID", "选项ID", "选项文案", "条件", "现金消耗", "人脉消耗", "骰组", "基准额",
             "固定现金", "学业", "人脉增", "沟通", "创作", "压力", "解锁", "备注"],
    [[e[0]] + list(o) for e in EVENTS for o in e[8]])
add("骰子结果", ["骰组", "点数", "档位", "收益倍率", "压力变化", "反馈文案", "备注"],
    [list(d) for d in DICE_OUTCOMES])
add("创业项目", ["档位", "名称", "最低年龄", "持续年数", "启动本金", "最低副业占比", "收益下限", "收益上限",
             "基础成功率", "冷却年", "需要创作", "需要人脉", "需要沟通", "备注"],
    [list(p) for p in PROJECTS])
add("技能", ["技能ID", "名称", "等级上限", "作用域", "获取来源", "每级效果", "备注"],
    [list(s) for s in SKILLS])
add("NPC", ["NPCID", "名称", "阶段", "性格", "好感档位", "可提供帮助", "专属事件", "冷却年", "备注"],
    [list(n) for n in NPCS])
add("目标", ["目标ID", "阶段", "年龄窗", "指标", "阈值", "前置", "解锁", "未达成分支", "备注"],
    [list(g) for g in GOALS])
add("图鉴", ["target_id", "名称", "分类", "稀有度", "解锁条件", "归属", "heirloom_id", "备注"],
    [list(c) for c in CODEX])
add("验收用例", ["用例ID", "模块", "前置", "操作", "预期结果", "关联配置"],
    [list(c) for c in CASES])

FILE_MAP = {
    "说明": "00_说明.csv",
    "参数": "param.csv",
    "阶段": "stage.csv",
    "行动规则": "action.csv",
    "收入来源": "income_source.csv",
    "账单": "bill.csv",
    "消费档位": "consumer_tier.csv",
    "年龄格": "grid_event.csv",
    "市场周期": "market.csv",
    "事件定义": "event_def.csv",
    "事件选项": "event_option.csv",
    "骰子结果": "dice_outcome.csv",
    "创业项目": "project.csv",
    "技能": "skill.csv",
    "NPC": "npc.csv",
    "目标": "goal.csv",
    "图鉴": "codex.csv",
    "验收用例": "acceptance_case.csv",
}

# ---------------------------------------------------------------- 校验
def validate():
    errors, warnings = [], []
    stage_ids = {s[0] for s in STAGES}
    event_ids = {e[0] for e in EVENTS}
    bill_ids = {b[0] for b in BILLS}
    market_tags = {m[0] for m in MARKET_DEFS}
    dice_groups = {d[0] for d in DICE_OUTCOMES}
    goal_ids = {g[0] for g in GOALS}
    codex_ids = {c[0] for c in CODEX}
    grid = build_grid()

    # 年龄连续
    ages = [r[1] for r in grid]
    if ages != list(range(6, 61)):
        errors.append("年龄格非 6-60 连续")
    if len(grid) != 55:
        errors.append(f"年龄格数量 {len(grid)} != 55")

    # 特殊事件引用
    for r in grid:
        if r[4]:
            for eid in r[4].split(";"):
                if eid not in event_ids:
                    errors.append(f"年龄格 {r[0]} 引用未知事件 {eid}")
        if r[5] and r[5] not in bill_ids:
            errors.append(f"年龄格 {r[0]} 引用未知账单 {r[5]}")
        if r[6] not in market_tags:
            errors.append(f"年龄格 {r[0]} 引用未知市场标记 {r[6]}")

    # 事件选项引用
    for e in EVENTS:
        for o in e[8]:
            if o[5] and o[5] not in dice_groups:
                errors.append(f"{e[0]} 选项 {o[0]} 引用未知骰组 {o[5]}")

    # 事件年龄落在阶段内 & 事件唯一
    seen = set()
    for e in EVENTS:
        if e[0] in seen:
            errors.append(f"事件重复 {e[0]}")
        seen.add(e[0])
        if e[3] not in STAGE_OF_AGE:
            errors.append(f"{e[0]} 年龄 {e[3]} 不在 6-60")

    # 每格仍分配 100%：特殊格不允许额外增加一年 -> 只是规则，配置侧检查事件数
    for age, evs in SPECIAL.items():
        if age not in STAGE_OF_AGE:
            errors.append(f"特殊格年龄 {age} 越界")
        if len(evs) > 2:
            warnings.append(f"{age} 岁挂了 {len(evs)} 个事件，注意单格信息量")

    # 目标引用
    for g in GOALS:
        if g[4] is None:
            errors.append(f"{g[0]} 缺阈值")
    # 图鉴与目标
    for c in CODEX:
        if c[0].startswith("E-ENDING") and "净资产" not in c[4]:
            warnings.append(f"{c[0]} 解锁条件未写净资产口径")

    # 压力边界
    max_press = -12 + 18 + 25 + 26 - 35 - 8
    if max_press > 0:
        warnings.append(f"五项均为正时年压力增量 {max_press}，需靠休息项抵消")

    # stage 覆盖
    covered = set(STAGE_OF_AGE)
    if covered != set(range(6, 61)):
        errors.append("阶段未覆盖 6-60 全部年龄")

    # 关键账单与年龄格一致
    for b in BILLS:
        if b[2] == "KEY":
            age = int(b[1].split(" ")[0])
            if f"G{age:03d}" not in {r[0] for r in grid}:
                errors.append(f"{b[0]} 年龄 {age} 无对应年龄格")

    return {
        "batch": BATCH,
        "checks": {
            "age_continuous_6_60": ages == list(range(6, 61)),
            "grid_rows": len(grid),
            "events": len(EVENTS),
            "options": sum(len(e[8]) for e in EVENTS),
            "stages": len(STAGES),
            "bills_base": sum(1 for b in BILLS if b[2] == "BASE"),
            "bills_key": sum(1 for b in BILLS if b[2] == "KEY"),
            "dice_rows": len(DICE_OUTCOMES),
            "goals": len(GOALS),
            "npcs": len(NPCS),
            "codex": len(CODEX),
            "cases": len(CASES),
        },
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------- 输出 CSV
def write_csvs():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for t in TABLES:
        path = OUT_DIR / FILE_MAP[t["name"]]
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(t["header"])
            w.writerows(t["rows"])
    return [OUT_DIR / FILE_MAP[t["name"]] for t in TABLES]


# ---------------------------------------------------------------- 输出 XLSX
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(name="微软雅黑", size=10.5, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=10)
TITLE_FONT = Font(name="微软雅黑", size=12, bold=True, color="1F3A5F")
THIN = Side(style="thin", color="D6DCE5")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def write_xlsx(report):
    wb = Workbook()
    wb.remove(wb.active)
    for t in TABLES:
        ws = wb.create_sheet(t["name"][:31])
        ws.append(t["header"])
        for r in t["rows"]:
            ws.append(r)
        for c in range(1, len(t["header"]) + 1):
            cell = ws.cell(1, c)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BORDER
        for r in range(2, ws.max_row + 1):
            for c in range(1, len(t["header"]) + 1):
                cell = ws.cell(r, c)
                cell.font = BODY_FONT
                cell.border = BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        widths = list(t["widths"]) if t["widths"] else []
        if not widths:
            for c in range(1, len(t["header"]) + 1):
                maxlen = len(str(t["header"][c - 1]))
                for row in t["rows"][:80]:
                    if c - 1 < len(row):
                        maxlen = max(maxlen, len(str(row[c - 1])))
                widths.append(min(42, max(10, maxlen * 1.6)))
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 26

    # 汇总页放到最前
    ws = wb.create_sheet("汇总", 0)
    ws["A1"] = "年龄走格人生模拟 · 核心循环配置 CORE-C1"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "第三批配置表：参数 / 阶段 / 行动 / 收入 / 账单 / 年龄格 / 事件 / 骰子 / 项目 / 技能 / NPC / 目标 / 图鉴 / 验收"
    ws["A2"].font = BODY_FONT
    rows = [
        ("配置批次", BATCH),
        ("年龄格", f"{report['checks']['grid_rows']} 格（6-60 岁连续）"),
        ("事件", f"{report['checks']['events']} 个，选项 {report['checks']['options']} 条"),
        ("阶段", f"{report['checks']['stages']} 个"),
        ("账单", f"基础 {report['checks']['bills_base']} 条 / 关键 {report['checks']['bills_key']} 条"),
        ("骰子", f"{report['checks']['dice_rows']} 行（4 组）"),
        ("目标 / NPC / 图鉴 / 用例",
         f"{report['checks']['goals']} / {report['checks']['npcs']} / {report['checks']['codex']} / {report['checks']['cases']}"),
        ("校验错误", len(report["errors"])),
        ("校验警告", len(report["warnings"])),
        ("校验详情", "_validate.json"),
        ("数值口径", "V0.2 创业成长模型（工资 62000、T1-T3、收益骰 0.5/0.8/0.8/1.0/1.0/1.4）"),
        ("待校准", "消费档位系数、事件金额、NPC 好感阈值、机会骰准备度系数"),
    ]
    r0 = 4
    for i, (k, v) in enumerate(rows, start=r0):
        ws.cell(i, 1, k).font = Font(name="微软雅黑", size=10.5, bold=True)
        ws.cell(i, 2, v).font = BODY_FONT
        ws.cell(i, 1).border = BORDER
        ws.cell(i, 2).border = BORDER
        ws.cell(i, 2).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 92
    if report["errors"]:
        i = r0 + len(rows) + 1
        ws.cell(i, 1, "错误明细").font = Font(name="微软雅黑", size=10.5, bold=True, color="C00000")
        for e in report["errors"]:
            i += 1
            ws.cell(i, 1, "!").font = BODY_FONT
            ws.cell(i, 2, e).font = BODY_FONT

    wb.save(XLSX)


def write_zip(paths):
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            z.write(p, arcname=p.name)
        z.write(XLSX, arcname=XLSX.name)


def main():
    report = validate()
    paths = write_csvs()
    write_xlsx(report)
    write_zip(paths)
    (OUT_DIR / "_validate.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CSV:", len(paths))
    print("XLSX:", XLSX.name, XLSX.stat().st_size, "bytes")
    print("ZIP:", ZIP.name, ZIP.stat().st_size, "bytes")
    print("ERRORS:", len(report["errors"]))
    for e in report["errors"]:
        print("  !", e)
    print("WARNINGS:", len(report["warnings"]))
    for w in report["warnings"]:
        print("  -", w)
    print("CHECKS:", json.dumps(report["checks"], ensure_ascii=False))


if __name__ == "__main__":
    main()
