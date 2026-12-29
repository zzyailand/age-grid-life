# -*- coding: utf-8 -*-
"""第三批核心循环配置（CORE-C1）的表结构声明。

每个表的 schema 包含：
    file      : CSV 文件名
    pk        : 主键列（单列）或主键列列表（联合主键）
    columns   : 列名 -> 列规格
列规格字段：
    type      : STR / INT / FLOAT / BOOL / INT_LIST / FLOAT_LIST / ANY
    required  : 是否必填（空单元格报错）
    enum      : 允许的取值集合
    min/max   : 数值范围（含端点）
    regex     : 字符串正则
    nullable  : 默认可空；required=True 时不可空
"""

# ---- 列类型 ----
STR = "STR"
INT = "INT"
FLOAT = "FLOAT"
BOOL = "BOOL"
INT_LIST = "INT_LIST"          # 分号分隔的整数列表
FLOAT_LIST = "FLOAT_LIST"      # 分号分隔的数字列表
ANY = "ANY"                    # 不做强制类型转换（param 取值按 PARAM_TYPES 单独校验）


def F(col_type=STR, required=False, enum=None, min=None, max=None, regex=None):
    """构造列规格。"""
    spec = {"type": col_type, "required": required}
    if enum is not None:
        spec["enum"] = set(enum)
    if min is not None:
        spec["min"] = min
    if max is not None:
        spec["max"] = max
    if regex is not None:
        spec["regex"] = regex
    return spec


# ---- 事件类型枚举 ----
EVENT_TYPES = ("ENTRY", "CONTEST", "FAMILY", "EXAM", "CHOICE", "INTERN",
               "STARTUP", "JOB", "PROMO", "SOCIAL", "CYCLE", "MEDICAL",
               "RETIRE", "LEGACY")
FIXED_RANDOM = ("FIXED", "RANDOM")
GRID_TYPES = ("SPECIAL", "REGULAR")
BILL_TYPES = ("BASE", "KEY")
INCOME_TYPES = ("FIXED", "FORMULA", "DICE", "EVENT")
RARITIES = ("COMMON", "RARE", "EPIC")
CODEX_CATEGORIES = ("结局", "人物", "事件", "传家宝")
CODEX_SCOPES = ("本代", "账号", "家族")
YES_NO = ("YES", "NO")

# ---- 分支/解锁令牌（引擎侧状态标记，不是 goal 表数据）----
BRANCH_TOKENS = (
    "EDU-KEY", "EDU-NORMAL", "EDU-HIGH", "EDU-VOC", "EDU-VOC2",
    "EDU-BACHELOR", "EDU-COLLEGE", "CAREER-EARLY",
    "JOB-BIG", "JOB-SME", "JOB-FREE", "JOB-PASS",
    "SALARY-UP", "SALARY-UP2", "PROMO",
    "PROJ-SEED", "PROJ-T1", "PROJ-T2", "PROJ-T3",
    "RETIRE-CALM", "RETIRE-PROJECT",
    "CODEX-FAMILY", "HEIRLOOM-SELECT",
)

# ---- 骰组名 ----
DICE_GROUPS = ("D-EXAM", "D-EARN", "D-OPP", "D-SOCIAL")

# ---- param 每个键的取值类型 ----
PARAM_TYPES = {
    "START_AGE": INT, "RETIRE_AGE": INT, "GRID_TOTAL": INT,
    "ALLOC_STEP": FLOAT, "ALLOC_SUM": FLOAT, "ALLOC_ITEMS": INT,
    "TARGET_NET_WORTH": INT, "INFLATION": FLOAT, "DEBT_RATE": FLOAT,
    "PRESSURE_MIN": INT, "PRESSURE_MAX": INT, "PRESSURE_FREE": INT,
    "PRESSURE_HIGH": INT, "EFF_MID_SLOPE": FLOAT, "EFF_HIGH_SLOPE": FLOAT,
    "EFF_MIN": FLOAT, "PRESSURE_BASE": INT,
    "ACADEMIC_GAIN": INT, "ACADEMIC_MAX": INT, "SKILL_MAX": INT,
    "SIDE_BASE_STUDENT": INT, "SIDE_BASE_ADULT": INT,
    "SIDE_RATIO_REF": FLOAT, "SIDE_CAP": INT,
    "SALARY_BASE": INT, "SALARY_JOB_REF": FLOAT, "SALARY_JOB_CAP": FLOAT,
    "SALARY_INCOME_CAP": FLOAT, "SALARY_GROWTH_BASE": FLOAT,
    "SALARY_GROWTH_JOB": FLOAT,
    "PROMO_AGES": INT_LIST,
    "PROMO_RAISE": FLOAT, "PROMO_BASE_PROB": FLOAT,
    "PROMO_COMM_COEF": FLOAT, "PROMO_COMM_REQ": FLOAT,
    "EXIT_CAP": INT, "EVENT_CAP": INT,
    "PREP_BASE": FLOAT, "PREP_CREATION": FLOAT, "PREP_NETWORK": FLOAT,
    "PREP_COMM": FLOAT, "PREP_SIDE": FLOAT, "PREP_MIN": FLOAT,
    "PREP_MAX": FLOAT, "PROJECT_PROB_MIN": FLOAT, "PROJECT_PROB_MAX": FLOAT,
    "PRESSURE_PROB_PENALTY": FLOAT,
    "SOCIAL_NETWORK_GAIN": FLOAT, "SOCIAL_NETWORK_MAX": INT,
    "SOCIAL_COMM_GAIN": FLOAT, "CREATION_GAIN": FLOAT,
    "DICE_COUNT": INT,
    # 19.17 跨代家族 + NPC 好感成长
    "FAMILY_MAX_GEN": INT, "FAMILY_TIER_THRESHOLDS": INT_LIST,
    "NPC_BASE_GAIN": FLOAT, "NPC_COMM_COEF": FLOAT,
    "NPC_AFFECTION_MAX": INT,
}

# 年龄/阶段/占比类正则
STAGE_RANGE_RE = r"^S\d{2}(-S\d{2})?$"
AGE_WINDOW_RE = r"^(\d+-\d+|\d+|任意)$"
AFFECTION_RE = r"^(\d+\s+\S+(\s*/\s*\d+\s+\S+)*|固定\s*\d+（[^）]*）)$"
AFFECTION_CONSUME_RE = r"^NPC-\d+:\d+$"
KEY_BILL_SCOPE_RE = r"^\d+\s*岁$"

SCHEMAS = {
    "param": {
        "file": "param.csv",
        "pk": "参数键",
        "columns": {
            "参数键": F(STR, required=True),
            "取值": F(ANY, required=True),
            "单位": F(STR, required=True),
            "分组": F(STR, required=True),
            "说明": F(STR, required=True),
        },
    },
    "stage": {
        "file": "stage.csv",
        "pk": "阶段ID",
        "columns": {
            "阶段ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "开始年龄": F(INT, required=True, min=0, max=120),
            "结束年龄": F(INT, required=True, min=0, max=120),
            "学年格数": F(INT, required=True, min=1),
            "基础账单": F(INT, required=True, min=0),
            "零花钱": F(INT, required=True, min=0),
            "侧重系数": F(FLOAT, required=True, min=0, max=1),
            "核心目标": F(STR, required=True),
            "收入包装": F(STR, required=True),
            "备注": F(STR),
        },
    },
    "action": {
        "file": "action.csv",
        "pk": "行动ID",
        "columns": {
            "行动ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "最小占比": F(FLOAT, required=True, min=0, max=1),
            "最大占比": F(FLOAT, required=True, min=0, max=1),
            "压力系数": F(INT, required=True),
            "主要产出": F(STR, required=True),
            "结算公式": F(STR, required=True),
            "备注": F(STR, required=True),
        },
    },
    "income_source": {
        "file": "income_source.csv",
        "pk": "来源ID",
        "columns": {
            "来源ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "适用范围": F(STR, required=True),
            "类型": F(STR, required=True, enum=INCOME_TYPES),
            "基础值": F(STR, required=True),
            "结算公式": F(STR, required=True),
            "上限": F(STR, required=True),
            "合规说明": F(STR, required=True),
        },
    },
    "bill": {
        "file": "bill.csv",
        "pk": "账单ID",
        "columns": {
            "账单ID": F(STR, required=True),
            "适用": F(STR, required=True),
            "类型": F(STR, required=True, enum=BILL_TYPES),
            "金额": F(INT, required=True, min=0),
            "随通胀": F(STR, required=True, enum=YES_NO),
            "压力变化": F(INT, required=True),
            "触发": F(STR, required=True),
            "备注": F(STR, required=True),
        },
    },
    "consumer_tier": {
        "file": "consumer_tier.csv",
        "pk": "档位ID",
        "columns": {
            "档位ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "账单系数": F(FLOAT, required=True, min=0),
            "压力变化": F(INT, required=True),
            "社交加成": F(FLOAT, required=True),
            "备注": F(STR, required=True),
        },
    },
    "grid_event": {
        "file": "grid_event.csv",
        "pk": "节点ID",
        "columns": {
            "节点ID": F(STR, required=True),
            "年龄": F(INT, required=True, min=0, max=120),
            "阶段ID": F(STR, required=True),
            "格类型": F(STR, required=True, enum=GRID_TYPES),
            "特殊事件": F(STR),
            "关键账单": F(STR),
            "市场标记": F(STR, required=True),
            "预览文案": F(STR, required=True),
        },
    },
    "market": {
        "file": "market.csv",
        "pk": "市场标记",
        "columns": {
            "市场标记": F(STR, required=True),
            "名称": F(STR, required=True),
            "收益修正": F(FLOAT, required=True, min=0),
            "项目成功率修正": F(FLOAT, required=True, min=-1, max=1),
            "求职/跳槽修正": F(FLOAT, required=True, min=-1, max=1),
            "压力变化": F(INT, required=True),
            "备注": F(STR, required=True),
        },
    },
    "event_def": {
        "file": "event_def.csv",
        "pk": "事件ID",
        "columns": {
            "事件ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "类型": F(STR, required=True, enum=EVENT_TYPES),
            "年龄": F(INT, required=True, min=0, max=120),
            "固定/随机": F(STR, required=True, enum=FIXED_RANDOM),
            "前置条件": F(STR),
            "选项数": F(INT, required=True, min=1),
            "主解锁": F(STR),
            "日志文案": F(STR, required=True),
            "备注": F(STR, required=True),
        },
    },
    "event_option": {
        "file": "event_option.csv",
        "pk": ["事件ID", "选项ID"],
        "columns": {
            "事件ID": F(STR, required=True),
            "选项ID": F(STR, required=True),
            "选项文案": F(STR, required=True),
            "条件": F(STR),
            "现金消耗": F(INT, required=True, min=0),
            "人脉消耗": F(INT, required=True, min=0),
            "骰组": F(STR),
            "基准额": F(INT, required=True, min=0),
            "固定现金": F(INT, required=True),
            "学业": F(INT, required=True),
            "人脉增": F(FLOAT, required=True),
            "沟通": F(FLOAT, required=True),
            "创作": F(FLOAT, required=True),
            "压力": F(INT, required=True),
            "解锁": F(STR),
            "备注": F(STR),
            "好感消耗": F(STR, regex=r"^NPC-\d+:\d+$"),
        },
    },
    "dice_outcome": {
        "file": "dice_outcome.csv",
        "pk": ["骰组", "点数"],
        "columns": {
            "骰组": F(STR, required=True, enum=DICE_GROUPS),
            "点数": F(INT, required=True, min=1, max=6),
            "档位": F(STR, required=True),
            "收益倍率": F(FLOAT, required=True, min=0),
            "压力变化": F(INT, required=True),
            "反馈文案": F(STR, required=True),
            "备注": F(STR),
        },
    },
    "project": {
        "file": "project.csv",
        "pk": "档位",
        "columns": {
            "档位": F(STR, required=True, enum=("T1", "T2", "T3")),
            "名称": F(STR, required=True),
            "最低年龄": F(INT, required=True, min=0),
            "持续年数": F(INT, required=True, min=1),
            "启动本金": F(INT, required=True, min=0),
            "最低副业占比": F(FLOAT, required=True, min=0, max=1),
            "收益下限": F(INT, required=True, min=0),
            "收益上限": F(INT, required=True, min=0),
            "基础成功率": F(FLOAT, required=True, min=0, max=1),
            "冷却年": F(INT, required=True, min=0),
            "需要创作": F(FLOAT, required=True, min=0),
            "需要人脉": F(INT, required=True, min=0),
            "需要沟通": F(FLOAT, required=True, min=0),
            "备注": F(STR, required=True),
        },
    },
    "skill": {
        "file": "skill.csv",
        "pk": "技能ID",
        "columns": {
            "技能ID": F(STR, required=True),
            "名称": F(STR, required=True),
            "等级上限": F(INT, required=True, min=1),
            "作用域": F(STR, required=True),
            "获取来源": F(STR, required=True),
            "每级效果": F(STR, required=True),
            "备注": F(STR, required=True),
        },
    },
    "npc": {
        "file": "npc.csv",
        "pk": "NPCID",
        "columns": {
            "NPCID": F(STR, required=True),
            "名称": F(STR, required=True),
            "阶段": F(STR, required=True, regex=STAGE_RANGE_RE),
            "性格": F(STR, required=True),
            "好感档位": F(STR, required=True, regex=AFFECTION_RE),
            "初始好感": F(INT, required=True, min=0, max=100),
            "固定好感": F(INT, min=0, max=100),
            "可提供帮助": F(STR, required=True),
            "专属事件": F(STR, required=True),
            "冷却年": F(INT, required=True, min=0),
            "备注": F(STR, required=True),
        },
    },
    "npc_affinity": {
        "file": "npc_affinity.csv",
        "pk": ["NPCID", "档位序号"],
        "columns": {
            "NPCID": F(STR, required=True),
            "档位序号": F(INT, required=True, min=1, max=9),
            "阈值": F(INT, required=True, min=0, max=100),
            "档位名": F(STR, required=True),
            "学业年增": F(FLOAT, required=True, min=0, max=50),
            "判定事件": F(STR),
            "判定骰点加成": F(INT, required=True, min=0, max=6),
            "准备度加成": F(FLOAT, required=True, min=0, max=1),
            "冷却减免": F(INT, required=True, min=0, max=5),
            "副业收益加成": F(FLOAT, required=True, min=0, max=1),
            "压力年减": F(FLOAT, required=True, min=0, max=20),
            "压力年减条件": F(STR, required=True, enum=("始终", "高压")),
            "说明": F(STR, required=True),
        },
    },
    "goal": {
        "file": "goal.csv",
        "pk": "目标ID",
        "columns": {
            "目标ID": F(STR, required=True),
            "阶段": F(STR, required=True, regex=STAGE_RANGE_RE),
            "年龄窗": F(STR, required=True, regex=AGE_WINDOW_RE),
            "指标": F(STR, required=True),
            "阈值": F(STR, required=True),
            "前置": F(STR),
            "解锁": F(STR, required=True),
            "未达成分支": F(STR, required=True),
            "备注": F(STR, required=True),
        },
    },
    "codex": {
        "file": "codex.csv",
        "pk": "target_id",
        "columns": {
            "target_id": F(STR, required=True),
            "名称": F(STR, required=True),
            "分类": F(STR, required=True, enum=CODEX_CATEGORIES),
            "稀有度": F(STR, required=True, enum=RARITIES),
            "解锁条件": F(STR, required=True),
            "归属": F(STR, required=True, enum=CODEX_SCOPES),
            "heirloom_id": F(STR),
            "备注": F(STR),
        },
    },
    "acceptance_case": {
        "file": "acceptance_case.csv",
        "pk": "用例ID",
        "columns": {
            "用例ID": F(STR, required=True),
            "模块": F(STR, required=True),
            "前置": F(STR, required=True),
            "操作": F(STR, required=True),
            "预期结果": F(STR, required=True),
            "关联配置": F(STR, required=True),
        },
    },
    "readme": {
        "file": "00_说明.csv",
        "pk": "项",
        "columns": {
            "项": F(STR, required=True),
            "内容": F(STR, required=True),
        },
    },

    # ================= 收藏点数 / 收集榜配置（19.19 接入，目录 config/collection_point） =================
    "collection_readme": {
        "file": "00_说明.csv", "subdir": "../collection_point", "pk": "项",
        "columns": {
            "项": F(STR, required=True),
            "内容": F(STR, required=True),
        },
    },
    "point_param": {
        "file": "point_param.csv", "subdir": "../collection_point", "pk": "param_key",
        "columns": {
            "param_key": F(STR, required=True),
            "param_value": F(STR, required=True),
            "value_type": F(STR, required=True, enum=("INT", "FLOAT", "ENUM", "STR")),
            "description": F(STR, required=True),
            "config_version": F(STR, required=True),
        },
    },
    "point_settlement_base": {
        "file": "point_settlement_base_rule.csv", "subdir": "../collection_point", "pk": "tier_id",
        "columns": {
            "tier_id": F(STR, required=True),
            "min_net_inclusive": F(INT, required=True, min=0),
            "max_net_exclusive": F(INT, min=0),
            "base_points": F(INT, required=True, min=0),
            "remark": F(STR),
        },
    },
    "point_duplicate_convert": {
        "file": "point_duplicate_convert_rule.csv", "subdir": "../collection_point", "pk": "rarity",
        "columns": {
            "rarity": F(STR, required=True, enum=RARITIES),
            "required_heirloom_level": F(INT, required=True, min=1, max=3),
            "base_point": F(INT, required=True, min=0),
            "occurrence_scope": F(STR, required=True),
            "factor_2nd": F(FLOAT, required=True, min=0, max=1),
            "factor_3rd": F(FLOAT, required=True, min=0, max=1),
            "factor_4th_plus": F(FLOAT, required=True, min=0, max=1),
            "rounding": F(STR, required=True, enum=("HALF_UP",)),
            "idempotency_template": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "point_overflow": {
        "file": "point_overflow_rule.csv", "subdir": "../collection_point", "pk": "rule_id",
        "columns": {
            "rule_id": F(STR, required=True),
            "trigger_event": F(STR, required=True),
            "condition": F(STR, required=True),
            "point_formula": F(STR, required=True),
            "grant_scope": F(STR, required=True),
            "idempotency_template": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "point_qualify_bonus": {
        "file": "point_qualify_bonus_rule.csv", "subdir": "../collection_point", "pk": "bonus_id",
        "columns": {
            "bonus_id": F(STR, required=True),
            "rank_type": F(STR, required=True, enum=("FAMILY_RANK", "FAIR_RANK")),
            "qualify_condition": F(STR, required=True),
            "threshold_net": F(INT, required=True, min=0),
            "amount": F(INT, required=True, min=0),
            "grant_frequency": F(STR, required=True),
            "idempotency_template": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "point_shop_item": {
        "file": "point_shop_item.csv", "subdir": "../collection_point", "pk": "shop_item_id",
        "columns": {
            "sort": F(INT, required=True, min=1),
            "shop_item_id": F(STR, required=True),
            "display_name": F(STR, required=True),
            "item_type": F(STR, required=True),
            "price": F(INT, required=True, min=1),
            "target_family_hint": F(INT, min=1),
            "unlock_condition": F(STR, required=True),
            "purchase_limit": F(STR, required=True, enum=("ONCE_PER_ACCOUNT",)),
            "display_resource_key": F(STR, required=True),
            "enabled": F(BOOL, required=True),
            "config_version": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "point_color_rule": {
        "file": "point_color_rule.csv", "subdir": "../collection_point", "pk": "option_id",
        "columns": {
            "option_id": F(STR, required=True),
            "target_scope": F(STR, required=True),
            "price": F(INT, required=True, min=1),
            "purchase_limit": F(STR, required=True, enum=("PER_ITEM_ONCE",)),
            "unlock_condition": F(STR, required=True),
            "simulation_policy": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "cosmetic_def": {
        "file": "cosmetic_def_v071.csv", "subdir": "../collection_point", "pk": "cosmetic_id",
        "columns": {
            "cosmetic_id": F(STR, required=True),
            "model_code": F(STR, required=True),
            "display_name": F(STR, required=True),
            "cosmetic_type": F(STR, required=True, enum=("PATTERN", "BADGE", "DISPLAY_ITEM")),
            "rarity": F(STR, required=True, enum=RARITIES),
            "source_rule_id": F(STR, required=True),
            "heirloom_id": F(STR, required=True),
            "required_heirloom_level": F(INT, required=True, min=1, max=3),
            "grant_timing": F(STR, required=True),
            "first_scope": F(STR, required=True),
            "duplicate_policy": F(STR, required=True),
            "duplicate_base_point": F(INT, required=True, min=0),
            "point_decay_rule": F(STR, required=True),
            "point_config_status": F(STR, required=True),
            "display_resource_key": F(STR, required=True),
            "enabled": F(BOOL, required=True),
            "config_version": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "reward_rule_patch": {
        "file": "legacy_reward_rule_patch_v071.csv", "subdir": "../collection_point", "pk": "rule_id",
        "columns": {
            "rule_id": F(STR, required=True),
            "trigger_event": F(STR, required=True),
            "condition_json": F(STR, required=True),
            "action_type": F(STR, required=True),
            "grant_target": F(STR, required=True),
            "target_id_formula": F(STR, required=True),
            "grant_timing": F(STR, required=True),
            "idempotency_key_template": F(STR, required=True),
            "enabled": F(BOOL, required=True),
            "config_version": F(STR, required=True),
            "remark": F(STR),
        },
    },
    "point_acceptance_case": {
        "file": "point_acceptance_case.csv", "subdir": "../collection_point", "pk": "case_id",
        "columns": {
            "case_id": F(STR, required=True),
            "场景": F(STR, required=True),
            "前置/操作": F(STR, required=True),
            "预期结果": F(STR, required=True),
            "V0.7.1模型实测": F(STR, required=True),
            "关联配置": F(STR, required=True),
        },
    },
    "collection_board_rule": {
        "file": "collection_board_rule_v072.csv", "subdir": "../collection_point", "pk": "rule_id",
        "columns": {
            "rule_id": F(STR, required=True),
            "board": F(STR, required=True),
            "metric": F(STR, required=True),
            "included": F(STR, required=True),
            "score_mode": F(STR, required=True),
            "first_only": F(STR, required=True),
            "dedup_key": F(STR, required=True),
            "note": F(STR, required=True),
        },
    },
    "season_shop_rule": {
        "file": "season_shop_rule_v072.csv", "subdir": "../collection_point", "pk": "rule_key",
        "columns": {
            "rule_key": F(STR, required=True),
            "value": F(STR, required=True),
            "note": F(STR, required=True),
        },
    },
    "season_shop_item_template": {
        "file": "season_shop_item_template_v072.csv", "subdir": "../collection_point", "pk": "item_id",
        "columns": {
            "item_id": F(STR, required=True),
            "season_id": F(STR, required=True),
            "category": F(STR, required=True),
            "name_placeholder": F(STR, required=True),
            "rarity": F(STR, required=True),
            "price_points": F(INT, required=True, min=1),
            "listing_type": F(STR, required=True),
            "return_pool": F(STR, required=True),
            "status": F(STR, required=True),
        },
    },
    "season_shop_kpi": {
        "file": "season_shop_kpi_v072.csv", "subdir": "../collection_point", "pk": "kpi_id",
        "columns": {
            "kpi_id": F(STR, required=True),
            "metric": F(STR, required=True),
            "grain": F(STR, required=True),
            "warning_or_trigger": F(STR, required=True),
            "action": F(STR, required=True),
        },
    },
}
