# -*- coding: utf-8 -*-
"""校验器：列级规则 + 跨表引用 + 语义规则。

严重级别：
    ERROR   : 加载/类型/必填/枚举/断链/主键等硬问题，引擎无法安全消费。
    WARNING : 配置能读，但存在设计缺口或跨批次不一致，需要策划拍板。
    INFO    : 便于复核的结构性事实。
"""

import csv
import os
import re

from . import schema as S
from .database import _coerce


class Issue:
    def __init__(self, severity, code, table, row, column, message):
        self.severity = severity
        self.code = code
        self.table = table
        self.row = row
        self.column = column
        self.message = message

    def to_dict(self):
        return {
            "severity": self.severity,
            "code": self.code,
            "table": self.table,
            "row": self.row,
            "column": self.column,
            "message": self.message,
        }


# ---- 条件语法 ----
CONDITION_METRIC_RE = re.compile(
    r"^(学业值|学业|沟通|创作|人脉|净资产|退休净资产|现金|负债|打工占比|副业占比)"
    r"(≥|≤|>|<)(\d+(\.\d+)?)(%?)$")
CONDITION_SPECIAL = {"存在进行中项目"}
CONDITION_NPC_RE = re.compile(r"^(NPC-\d+)好感(≥|≤|>|<)(\d+)$")
STAGE_RANGE_RE = re.compile(r"^S(\d{2})(?:-S(\d{2}))?$")


def parse_stage_range(text):
    m = STAGE_RANGE_RE.fullmatch(text)
    if not m:
        return None
    start = "S" + m.group(1)
    end = "S" + (m.group(2) or m.group(1))
    return start, end


class Report:
    def __init__(self, config_dir):
        self.config_dir = config_dir
        self.issues = []
        self.table_stats = {}

    def add(self, severity, code, table, row, column, message):
        self.issues.append(Issue(severity, code, table, row, column, message))

    def error(self, *args):
        self.add("ERROR", *args)

    def warning(self, *args):
        self.add("WARNING", *args)

    def info(self, *args):
        self.add("INFO", *args)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == "ERROR"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.severity == "WARNING"]

    @property
    def infos(self):
        return [i for i in self.issues if i.severity == "INFO"]

    def to_dict(self):
        return {
            "config_dir": self.config_dir,
            "summary": {
                "total_issues": len(self.issues),
                "errors": len(self.errors),
                "warnings": len(self.warnings),
                "infos": len(self.infos),
            },
            "table_stats": self.table_stats,
            "issues": [i.to_dict() for i in self.issues],
        }

    def to_json(self):
        import json
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def to_markdown(self):
        lines = []
        lines.append("# 核心循环配置加载报告（CORE-C1）")
        lines.append("")
        lines.append("- 配置目录：`%s`" % self.config_dir)
        lines.append("- 问题统计：**ERROR %d / WARNING %d / INFO %d**" % (
            len(self.errors), len(self.warnings), len(self.infos)))
        lines.append("")
        lines.append("## 表行数")
        lines.append("")
        lines.append("| 表 | 文件 | 行数 |")
        lines.append("|---|---|---:|")
        for name, stat in self.table_stats.items():
            lines.append("| %s | %s | %d |" % (name, stat["file"], stat["rows"]))
        lines.append("")
        for sev, title in (("ERROR", "错误（必须修复）"),
                           ("WARNING", "警告（待策划拍板）"),
                           ("INFO", "信息")):
            group = [i for i in self.issues if i.severity == sev]
            lines.append("## %s（%d）" % (title, len(group)))
            lines.append("")
            if not group:
                lines.append("无。")
                lines.append("")
                continue
            lines.append("| 代码 | 表 | 行 | 列 | 说明 |")
            lines.append("|---|---|---:|---|---|")
            for i in group:
                lines.append("| %s | %s | %s | %s | %s |" % (
                    i.code, i.table or "",
                    "" if i.row is None else i.row,
                    i.column or "", i.message.replace("|", "／")))
            lines.append("")
        return "\n".join(lines)


class Validator:
    def __init__(self, db):
        self.db = db
        self.report = Report(db.config_dir)

    def validate(self):
        r = self.report
        # 先把加载阶段的硬错误并入报告
        for err in self.db.load_errors:
            r.error("LOAD_ERROR", err["table"], err["row"],
                    err["column"], err["message"])

        for name, table in self.db.tables.items():
            r.table_stats[name] = {"file": table.file, "rows": len(table.rows)}
            self._column_checks(name)

        self._check_param()
        self._check_stages()
        self._check_dice()
        self._check_bills()
        self._check_grids()
        self._check_events_and_options()
        self._check_projects()
        self._check_npcs()
        self._check_npc_affinity()
        self._check_goals()
        self._check_codex()
        self._check_acceptance()
        self._check_collection()
        return self.report

    # ---------- 列级检查 ----------
    def _column_checks(self, table_name):
        spec = S.SCHEMAS[table_name]
        table = self.db.table(table_name)
        r = self.report
        for rec in table.rows:
            for col_name, col_spec in spec["columns"].items():
                value = rec.get(col_name)
                if value is None:
                    if col_spec.get("required"):
                        r.error("REQUIRED", table_name, rec._row_num,
                                col_name, "必填列为空")
                    continue
                if "enum" in col_spec and value not in col_spec["enum"]:
                    r.error("ENUM", table_name, rec._row_num, col_name,
                            "取值 %r 不在允许集合 %s 内" % (
                                value, sorted(col_spec["enum"])))
                if "min" in col_spec and value < col_spec["min"]:
                    r.error("MIN", table_name, rec._row_num, col_name,
                            "值 %r 小于下限 %s" % (value, col_spec["min"]))
                if "max" in col_spec and value > col_spec["max"]:
                    r.error("MAX", table_name, rec._row_num, col_name,
                            "值 %r 大于上限 %s" % (value, col_spec["max"]))
                if "regex" in col_spec and not re.fullmatch(
                        col_spec["regex"], value):
                    r.error("REGEX", table_name, rec._row_num, col_name,
                            "格式不符合约定：%r" % value)

    # ---------- param ----------
    def _check_param(self):
        r = self.report
        t = self.db.table("param")
        for rec in t.rows:
            key = rec["参数键"]
            raw = rec.get("取值")
            if key not in S.PARAM_TYPES:
                r.warning("PARAM_UNKNOWN", "param", rec._row_num,
                          "参数键", "参数键 %r 未在 PARAM_TYPES 声明类型" % key)
                continue
            declared = S.PARAM_TYPES[key]
            value, err = _coerce(raw, declared)
            if err is not None:
                r.error("PARAM_TYPE", "param", rec._row_num,
                        "取值", "参数 %s 类型不符：%s" % (key, err))

        def pnum(key):
            rec = t.get(key)
            return float(rec["取值"]) if rec else None

        start_age = pnum("START_AGE")
        retire_age = pnum("RETIRE_AGE")
        grid_total = pnum("GRID_TOTAL")
        if start_age is not None and retire_age is not None:
            expected = retire_age - start_age + 1
            if grid_total != expected:
                r.error("PARAM_CONSIST", "param", None, "GRID_TOTAL",
                        "GRID_TOTAL=%s 与退休-起始+1=%s 不一致" % (
                            grid_total, expected))
        target = pnum("TARGET_NET_WORTH")
        exit_cap = pnum("EXIT_CAP")
        if target and exit_cap and exit_cap > target:
            r.error("PARAM_CONSIST", "param", None, "EXIT_CAP",
                    "单次退出上限超过单代目标")

    # ---------- 阶段 ----------
    def _check_stages(self):
        r = self.report
        stages = self.db.table("stage")
        ordered = sorted(stages.rows, key=lambda x: x["开始年龄"])
        param_start = self.db.table("param").get("START_AGE")
        param_end = self.db.table("param").get("RETIRE_AGE")
        for i, rec in enumerate(ordered):
            if rec["开始年龄"] > rec["结束年龄"]:
                r.error("STAGE_RANGE", "stage", rec._row_num,
                        "开始年龄", "开始年龄晚于结束年龄")
            if rec["学年格数"] != rec["结束年龄"] - rec["开始年龄"] + 1:
                r.error("STAGE_GRIDS", "stage", rec._row_num,
                        "学年格数", "学年格数与年龄区间长度不一致")
            if i < len(ordered) - 1:
                nxt = ordered[i + 1]
                if nxt["开始年龄"] != rec["结束年龄"] + 1:
                    r.error("STAGE_GAP", "stage", rec._row_num,
                            "结束年龄", "与下一阶段 %s 不连续" % nxt["阶段ID"])
        if ordered:
            if param_start and ordered[0]["开始年龄"] != int(param_start["取值"]):
                r.error("STAGE_GAP", "stage", ordered[0]._row_num,
                        "开始年龄", "首阶段开始年龄与 START_AGE 不一致")
            if param_end and ordered[-1]["结束年龄"] != int(param_end["取值"]):
                r.error("STAGE_GAP", "stage", ordered[-1]._row_num,
                        "结束年龄", "末阶段结束年龄与 RETIRE_AGE 不一致")

        # 阶段基础账单与 bill 表 BASE 行金额互查
        bills = self.db.table("bill")
        for rec in ordered:
            bill = bills.get("BILL-" + rec["阶段ID"].replace("S", "B"))
            if bill is None:
                r.error("STAGE_BILL", "stage", rec._row_num,
                        "基础账单", "缺少对应基础账单 %s" % rec["阶段ID"])
            elif bill["金额"] != rec["基础账单"]:
                r.error("STAGE_BILL", "stage", rec._row_num,
                        "基础账单",
                        "金额 %s 与账单表 %s 金额 %s 不一致" % (
                            rec["基础账单"], bill["账单ID"], bill["金额"]))

    # ---------- 骰子 ----------
    def _check_dice(self):
        r = self.report
        t = self.db.table("dice_outcome")
        groups = {}
        for rec in t.rows:
            groups.setdefault(rec["骰组"], []).append(rec)
        for group, rows in groups.items():
            points = sorted(x["点数"] for x in rows)
            if points != list(range(1, 7)):
                r.error("DICE_POINTS", "dice_outcome", None,
                        "点数", "骰组 %s 点数不完整：%s" % (group, points))

    # ---------- 账单 ----------
    def _check_bills(self):
        r = self.report
        bills = self.db.table("bill")
        stages = self.db.table("stage")
        grids = self.db.table("grid_event")
        stage_ids = {x["阶段ID"] for x in stages.rows}

        for rec in bills.rows:
            if rec["类型"] == "BASE":
                if rec["适用"] not in stage_ids:
                    r.error("BILL_REF", "bill", rec._row_num,
                            "适用", "基础账单适用阶段 %r 不存在" % rec["适用"])
            else:
                if not re.fullmatch(r"\d+\s*岁", rec["适用"]):
                    r.error("BILL_SCOPE", "bill", rec._row_num,
                            "适用", "关键账单适用格式应为“N 岁”：%r" % rec["适用"])
                    continue
                age = int(re.match(r"\d+", rec["适用"]).group(0))
                grid = grids.get("G%03d" % age)
                if grid is None:
                    r.error("BILL_REF", "bill", rec._row_num,
                            "适用", "关键账单年龄 %s 没有对应年龄格" % age)
                elif grid.get("关键账单") != rec["账单ID"]:
                    r.warning("BILL_LINK", "bill", rec._row_num,
                             "适用",
                             "年龄 %s 的格子未挂该关键账单（实际挂 %r）" % (
                                 age, grid.get("关键账单")))

        # 反向：格子里挂的关键账单必须存在
        bill_ids = {x["账单ID"] for x in bills.rows}
        for grid in grids.rows:
            kb = grid.get("关键账单")
            if kb and kb not in bill_ids:
                r.error("BILL_REF", "grid_event", grid._row_num,
                        "关键账单", "引用了不存在的账单 %r" % kb)

    # ---------- 年龄格 ----------
    def _check_grids(self):
        r = self.report
        grids = self.db.table("grid_event")
        stages = self.db.table("stage")
        events = self.db.table("event_def")
        markets = self.db.table("market")
        event_ids = {x["事件ID"] for x in events.rows}
        market_ids = {x["市场标记"] for x in markets.rows}

        stage_by_id = {x["阶段ID"]: x for x in stages.rows}
        ages_seen = []
        for rec in grids.rows:
            age = rec["年龄"]
            ages_seen.append(age)

            expected_node = "G%03d" % age
            if rec["节点ID"] != expected_node:
                r.error("GRID_ID", "grid_event", rec._row_num,
                        "节点ID", "节点ID 应为 %s" % expected_node)

            stage = stage_by_id.get(rec["阶段ID"])
            if stage is None:
                r.error("GRID_REF", "grid_event", rec._row_num,
                        "阶段ID", "引用了不存在的阶段 %r" % rec["阶段ID"])
            elif not (stage["开始年龄"] <= age <= stage["结束年龄"]):
                r.error("GRID_STAGE_AGE", "grid_event", rec._row_num,
                        "阶段ID",
                        "年龄 %s 不属于阶段 %s（%s-%s）" % (
                            age, stage["阶段ID"],
                            stage["开始年龄"], stage["结束年龄"]))

            special = rec.get("特殊事件")
            if rec["格类型"] == "SPECIAL" and not special:
                r.error("GRID_TYPE", "grid_event", rec._row_num,
                        "格类型", "特殊格缺少特殊事件")
            if rec["格类型"] == "REGULAR" and special:
                r.error("GRID_TYPE", "grid_event", rec._row_num,
                        "格类型", "普通格不应挂特殊事件")

            if special:
                for eid in [x.strip() for x in special.split(";") if x.strip()]:
                    if eid not in event_ids:
                        r.error("EVENT_REF", "grid_event", rec._row_num,
                                "特殊事件", "引用了不存在的事件 %r" % eid)
                    else:
                        ev = events.get(eid)
                        if ev["年龄"] != age:
                            r.error("EVENT_AGE", "grid_event", rec._row_num,
                                    "特殊事件",
                                    "事件 %s 定义年龄 %s 与格子年龄 %s 不一致" % (
                                        eid, ev["年龄"], age))

            if rec["市场标记"] not in market_ids:
                r.error("MARKET_REF", "grid_event", rec._row_num,
                        "市场标记", "引用了不存在的市场标记 %r" % rec["市场标记"])

        if ages_seen != list(range(min(ages_seen), max(ages_seen) + 1)):
            r.error("GRID_CONTINUITY", "grid_event", None,
                    "年龄", "年龄格存在跳号或重复")
        else:
            r.info("GRID_CONTINUITY", "grid_event", None, None,
                   "年龄格 %s-%s 连续无跳格，共 %d 格" % (
                       min(ages_seen), max(ages_seen), len(ages_seen)))

    # ---------- 事件与选项 ----------
    def _check_events_and_options(self):
        r = self.report
        events = self.db.table("event_def")
        options = self.db.table("event_option")
        dice = self.db.table("dice_outcome")
        goals = self.db.table("goal")

        goal_ids = {x["目标ID"] for x in goals.rows}
        token_set = goal_ids | set(S.BRANCH_TOKENS)
        dice_groups = {x["骰组"] for x in dice.rows}
        npc_by_id = {x["NPCID"]: x for x in self.db.table("npc").rows}

        # 事件主解锁令牌
        for ev in events.rows:
            token = ev.get("主解锁")
            if token is not None and token not in token_set:
                r.error("TOKEN_REF", "event_def", ev._row_num,
                        "主解锁", "未声明的解锁令牌 %r" % token)
            pre = ev.get("前置条件")
            if pre is not None and not self._condition_ok(pre):
                r.warning("CONDITION_GRAMMAR", "event_def", ev._row_num,
                          "前置条件", "条件语法无法解析：%r" % pre)

        # 事件 ID 全局唯一（19.15：曾出现 S-FAM-01 撞键导致快照索引覆盖）
        seen_event_ids = {}
        for ev in events.rows:
            eid = ev["事件ID"]
            if eid in seen_event_ids:
                r.error("EVENT_ID", "event_def", ev._row_num,
                        "事件ID", "事件 ID 重复：%r（首次出现于行 %s）"
                        % (eid, seen_event_ids[eid]))
            else:
                seen_event_ids[eid] = ev._row_num

        # 选项按事件分组
        by_event = {}
        event_ids = {x["事件ID"] for x in events.rows}
        for opt in options.rows:
            eid = opt["事件ID"]
            if eid not in event_ids:
                r.error("EVENT_REF", "event_option", opt._row_num,
                        "事件ID", "选项挂在不存在的事件 %r 上" % eid)
            by_event.setdefault(eid, []).append(opt)

            cond = opt.get("条件")
            if cond is not None and not self._condition_ok(cond):
                r.warning("CONDITION_GRAMMAR", "event_option", opt._row_num,
                          "条件", "条件语法无法解析：%r" % cond)
            for m in re.findall(r"NPC-\d+", cond or ""):
                if m not in npc_by_id:
                    r.error("NPC_REF", "event_option", opt._row_num,
                            "条件", "条件引用了不存在的 NPC %r" % m)
            favor_cost = opt.get("好感消耗")
            if favor_cost:
                fm = re.fullmatch(r"(NPC-\d+):(\d+)", favor_cost)
                if fm is None:
                    r.error("FAVOR_COST", "event_option", opt._row_num,
                            "好感消耗", "好感消耗格式应为 NPC-XX:数值：%r" % favor_cost)
                elif fm.group(1) not in npc_by_id:
                    r.error("NPC_REF", "event_option", opt._row_num,
                            "好感消耗", "引用了不存在的 NPC %r" % fm.group(1))
                elif npc_by_id[fm.group(1)].get("固定好感") is not None:
                    r.error("FAVOR_COST", "event_option", opt._row_num,
                            "好感消耗", "固定好感 NPC 不可被消耗（%s 固定 %s）" % (
                                fm.group(1), npc_by_id[fm.group(1)]["固定好感"]))
                elif int(fm.group(2)) <= 0 or int(fm.group(2)) > 100:
                    r.error("FAVOR_COST", "event_option", opt._row_num,
                            "好感消耗", "好感消耗须在 1-100：%r" % favor_cost)
            dg = opt.get("骰组")
            if dg is not None and dg not in dice_groups:
                r.error("DICE_REF", "event_option", opt._row_num,
                        "骰组", "引用了不存在的骰组 %r" % dg)
            token = opt.get("解锁")
            if token is not None and token not in token_set:
                r.error("TOKEN_REF", "event_option", opt._row_num,
                        "解锁", "未声明的解锁令牌 %r" % token)

        for ev in events.rows:
            opts = by_event.get(ev["事件ID"], [])
            if not opts:
                r.error("OPTION_MISSING", "event_def", ev._row_num,
                        "选项数", "事件 %s 没有任何选项" % ev["事件ID"])
                continue
            if len(opts) != ev["选项数"]:
                r.error("OPTION_COUNT", "event_def", ev._row_num,
                        "选项数",
                        "声明选项数 %s 与实际 %s 不一致" % (
                            ev["选项数"], len(opts)))
            opt_ids = [x["选项ID"] for x in opts]
            if len(set(opt_ids)) != len(opt_ids):
                r.error("OPTION_ID", "event_def", ev._row_num,
                        "选项数", "事件内选项ID重复：%s" % opt_ids)

    @staticmethod
    def _condition_ok(text):
        t = text.strip()
        # 支持分号分隔的复合条件（与 engine.js evalCondition 同口径）
        clauses = [c.strip() for c in re.split(r"[;；]", t) if c.strip()]
        if not clauses:
            return True
        for c in clauses:
            if c in CONDITION_SPECIAL:
                continue
            if CONDITION_NPC_RE.fullmatch(c) is not None:
                continue
            if CONDITION_METRIC_RE.fullmatch(c) is None:
                return False
        return True

    # ---------- 创业项目 ----------
    def _check_projects(self):
        r = self.report
        projects = self.db.table("project")
        options = self.db.table("event_option")

        for rec in projects.rows:
            if rec["收益下限"] >= rec["收益上限"]:
                r.error("PROJECT_RANGE", "project", rec._row_num,
                        "收益下限", "收益下限必须小于收益上限")

        # 入口选项与启动本金一致性
        token_by_tier = {"T1": "PROJ-T1", "T2": "PROJ-T2", "T3": "PROJ-T3"}
        used_tokens = {x.get("解锁") for x in options.rows}
        for rec in projects.rows:
            tier = rec["档位"]
            token = token_by_tier[tier]
            entry = [x for x in options.rows if x.get("解锁") == token]
            if not entry:
                r.warning("PROJECT_ENTRY", "project", rec._row_num,
                          "档位",
                          "%s 没有任何事件选项解锁（令牌 %s 未使用），该档项目在当前 55 格中不可达" % (
                              tier, token))
                continue
            for opt in entry:
                if opt["现金消耗"] != rec["启动本金"]:
                    r.error("PROJECT_PRINCIPAL", "project", rec._row_num,
                            "启动本金",
                            "入口选项 %s/%s 现金消耗 %s 与启动本金 %s 不一致" % (
                                opt["事件ID"], opt["选项ID"],
                                opt["现金消耗"], rec["启动本金"]))

    # ---------- NPC ----------
    def _check_npcs(self):
        r = self.report
        npcs = self.db.table("npc")
        stages = self.db.table("stage")
        events = self.db.table("event_def")
        stage_ids = {x["阶段ID"] for x in stages.rows}
        event_ids = {x["事件ID"] for x in events.rows}

        for rec in npcs.rows:
            parsed = parse_stage_range(rec["阶段"])
            if parsed is None:
                r.error("STAGE_RANGE", "npc", rec._row_num,
                        "阶段", "阶段范围无法解析：%r" % rec["阶段"])
            else:
                a, b = parsed
                if a not in stage_ids or b not in stage_ids:
                    r.error("STAGE_REF", "npc", rec._row_num,
                            "阶段", "引用了不存在的阶段：%s" % rec["阶段"])
                if a > b:
                    r.error("STAGE_RANGE", "npc", rec._row_num,
                            "阶段", "阶段范围起止颠倒：%s" % rec["阶段"])
            if rec["专属事件"] not in event_ids:
                r.error("EVENT_REF", "npc", rec._row_num,
                        "专属事件", "引用了不存在的事件 %r" % rec["专属事件"])
            fixed = rec.get("固定好感")
            if fixed is not None and fixed != rec["初始好感"]:
                r.error("NPC_FIXED", "npc", rec._row_num, "固定好感",
                        "固定好感 %s 与初始好感 %s 不一致" % (fixed, rec["初始好感"]))

    # ---------- NPC 好感档位（19.17） ----------
    def _check_npc_affinity(self):
        r = self.report
        npcs = self.db.table("npc")
        affs = self.db.table("npc_affinity")
        events = self.db.table("event_def")
        event_ids = {x["事件ID"] for x in events.rows}
        npc_by_id = {x["NPCID"]: x for x in npcs.rows}
        by_npc = {}
        for rec in affs.rows:
            nid = rec["NPCID"]
            if nid not in npc_by_id:
                r.error("NPC_REF", "npc_affinity", rec._row_num, "NPCID",
                        "引用了不存在的 NPC %r" % nid)
                continue
            by_npc.setdefault(nid, []).append(rec)
            ev_text = rec.get("判定事件") or ""
            for eid in [x.strip() for x in re.split(r"[;；]", ev_text) if x.strip()]:
                if eid not in event_ids:
                    r.error("EVENT_REF", "npc_affinity", rec._row_num,
                            "判定事件", "引用了不存在的事件 %r" % eid)
            if rec["判定骰点加成"] and not ev_text:
                r.error("NPC_AFFINITY", "npc_affinity", rec._row_num,
                        "判定事件", "有判定骰点加成但未配置判定事件")
            # 19.18：高压兜底档位须配置压力年减，且只允许固定好感 NPC（母亲·家人）使用
            if rec.get("压力年减条件") == "高压":
                if not (rec.get("压力年减") or 0) > 0:
                    r.error("NPC_AFFINITY", "npc_affinity", rec._row_num,
                            "压力年减条件", "高压兜底须同时配置 压力年减 > 0")
                if npc_by_id[nid].get("固定好感") is None:
                    r.error("NPC_AFFINITY", "npc_affinity", rec._row_num,
                            "压力年减条件", "高压兜底仅允许固定好感 NPC（当前为 %s）" % nid)

        for nid, rec in npc_by_id.items():
            rows = sorted(by_npc.get(nid, []), key=lambda x: x["档位序号"])
            declared = [int(x) for x in re.findall(r"\d+", rec["好感档位"])]
            actual = [x["阈值"] for x in rows]
            if not rows:
                r.error("NPC_AFFINITY", "npc", rec._row_num, "NPCID",
                        "NPC %s 未配置 npc_affinity 档位" % nid)
                continue
            if actual != declared:
                r.error("NPC_AFFINITY", "npc", rec._row_num, "好感档位",
                        "NPC %s 好感档位 %s 与 npc_affinity 阈值 %s 不一致" % (
                            nid, declared, actual))
            if [x["档位序号"] for x in rows] != list(range(1, len(rows) + 1)):
                r.error("NPC_AFFINITY", "npc_affinity", rows[0]._row_num,
                        "档位序号", "NPC %s 档位序号须从 1 连续递增" % nid)
            if any(b <= a for a, b in zip(actual, actual[1:])):
                r.error("NPC_AFFINITY", "npc_affinity", rows[0]._row_num,
                        "阈值", "NPC %s 档位阈值须严格递增：%s" % (nid, actual))
            fixed = rec.get("固定好感")
            if fixed is not None and len(rows) != 1:
                r.error("NPC_AFFINITY", "npc", rec._row_num, "固定好感",
                        "固定好感 NPC %s 只允许 1 个档位" % nid)

        # 图鉴「NPC-XX 好感达 N」须等于该 NPC 某一档阈值（19.17）
        codex = self.db.table("codex")
        for rec in codex.rows:
            m = re.search(r"(NPC-\d+)\s*好感达\s*(\d+)", rec["解锁条件"] or "")
            if m:
                rows = by_npc.get(m.group(1), [])
                thresholds = [x["阈值"] for x in rows]
                if thresholds and int(m.group(2)) not in thresholds:
                    r.error("CODEX_NPC", "codex", rec._row_num, "解锁条件",
                            "图鉴 %s 好感阈值 %s 不在 %s 的档位阈值 %s 中" % (
                                rec["target_id"], m.group(2), m.group(1), thresholds))

    # ---------- 目标 ----------
    def _check_goals(self):
        r = self.report
        goals = self.db.table("goal")
        stages = self.db.table("stage")
        dice = self.db.table("dice_outcome")
        stage_ids = {x["阶段ID"] for x in stages.rows}
        dice_groups = {x["骰组"] for x in dice.rows}
        goal_ids = {x["目标ID"] for x in goals.rows}

        for rec in goals.rows:
            parsed = parse_stage_range(rec["阶段"])
            if parsed is None:
                r.error("STAGE_RANGE", "goal", rec._row_num,
                        "阶段", "阶段范围无法解析：%r" % rec["阶段"])
            elif any(s not in stage_ids for s in parsed):
                r.error("STAGE_REF", "goal", rec._row_num,
                        "阶段", "引用了不存在的阶段：%s" % rec["阶段"])
            pre = rec.get("前置")
            if pre is not None and pre not in goal_ids:
                r.error("GOAL_REF", "goal", rec._row_num,
                        "前置", "前置目标 %r 不存在" % pre)
            for m in re.findall(r"D-[A-Z]+", rec["阈值"]):
                if m not in dice_groups:
                    r.error("DICE_REF", "goal", rec._row_num,
                            "阈值", "引用了不存在的骰组 %r" % m)

    # ---------- 图鉴 ----------
    def _check_codex(self):
        r = self.report
        codex = self.db.table("codex")
        npcs = self.db.table("npc")
        events = self.db.table("event_def")
        npc_ids = {x["NPCID"] for x in npcs.rows}
        event_ids = {x["事件ID"] for x in events.rows}

        for rec in codex.rows:
            tid = rec["target_id"]
            if rec["分类"] == "人物":
                for m in re.findall(r"NPC-\d+", rec["解锁条件"]):
                    if m not in npc_ids:
                        r.error("NPC_REF", "codex", rec._row_num,
                                "解锁条件", "引用了不存在的 NPC %r" % m)
            elif rec["分类"] == "事件":
                for m in re.findall(r"S-[A-Z]+-\d+", rec["解锁条件"]):
                    if m not in event_ids:
                        r.error("EVENT_REF", "codex", rec._row_num,
                                "解锁条件", "引用了不存在的事件 %r" % m)

        # 跨批次：传家宝条目按 heirloom_id 与第一批 heirloom_def 对照
        heirloom_path = os.path.normpath(os.path.join(
            self.db.config_dir, os.pardir,
            "heirloom_collection", "heirloom_def.csv"))
        if not os.path.isfile(heirloom_path):
            r.warning("HEIRLOOM_CROSS", "codex", None, None,
                      "找不到第一批 heirloom_def.csv，跨批次校验跳过：%s" % heirloom_path)
            return

        with open(heirloom_path, "r", encoding="utf-8-sig", newline="") as f:
            heirlooms = list(csv.DictReader(f))
        heirloom_by_id = {h["heirloom_id"]: h for h in heirlooms}
        heirloom_rows = [x for x in codex.rows if x["分类"] == "传家宝"]
        for rec in heirloom_rows:
            hid = rec.get("heirloom_id")
            if not hid:
                r.error("HEIRLOOM_ID", "codex", rec._row_num,
                        "heirloom_id", "传家宝条目必须填写 heirloom_id")
                continue
            target = heirloom_by_id.get(hid)
            if target is None:
                r.error("HEIRLOOM_ID", "codex", rec._row_num,
                        "heirloom_id",
                        "heirloom_id %r 在第一批 heirloom_def.csv 中不存在" % hid)
                continue
            if rec["名称"] != target["display_name"]:
                r.error("HEIRLOOM_NAME", "codex", rec._row_num,
                        "名称",
                        "中文名 %r 与 heirloom_id %s 对应名称 %r 不一致" % (
                            rec["名称"], hid, target["display_name"]))

    # ---------- 验收用例 ----------
    def _check_acceptance(self):
        r = self.report
        cases = self.db.table("acceptance_case")
        config_root = os.path.normpath(
            os.path.join(self.db.config_dir, os.pardir))
        all_files = set()
        for dirpath, _dirnames, filenames in os.walk(config_root):
            for name in filenames:
                all_files.add(name)
        for rec in cases.rows:
            for fname in re.findall(r"[\w.-]+\.csv", rec["关联配置"]):
                if fname not in all_files:
                    r.error("CASE_FILE", "acceptance_case", rec._row_num,
                            "关联配置", "引用了不存在的配置文件 %r" % fname)

    # ---------- 收藏点数 / 收集榜配置（19.19 接入） ----------
    def _check_collection(self):
        r = self.report
        pp = {}
        for rec in self.db.table("point_param").rows:
            key, raw, vtype = rec["param_key"], rec["param_value"], rec["value_type"]
            try:
                if vtype == "INT":
                    val = int(raw)
                elif vtype == "FLOAT":
                    val = float(raw)
                else:
                    val = raw
            except (TypeError, ValueError):
                r.error("POINT_PARAM", "point_param", rec._row_num,
                        "param_value", "参数 %s 取值 %r 不符合类型 %s" % (key, raw, vtype))
                continue
            if key in pp:
                r.error("POINT_PARAM", "point_param", rec._row_num,
                        "param_key", "参数键重复：%r" % key)
            pp[key] = val

        required_keys = [
            "FAMILY_POINT_CAP", "SHOP_OPEN_AFTER_FAMILY_INDEX",
            "REPEAT_FACTOR_OCCURRENCE_2", "REPEAT_FACTOR_OCCURRENCE_3",
            "REPEAT_FACTOR_OCCURRENCE_4_PLUS", "OVERFLOW_LEVEL",
            "OVERFLOW_POINT_PER_ITEM", "COLOR_PRICE_PER_ITEM",
            "RANK_QUALIFY_THRESHOLD_NET", "QUALIFY_BONUS_FAMILY_RANK",
            "QUALIFY_BONUS_FAIR_RANK", "SCORE_WEIGHT_COMMON",
            "SCORE_WEIGHT_RARE", "SCORE_WEIGHT_EPIC", "SCORE_WEIGHT_LEGENDARY",
            "SCORE_BONUS_LADDER", "SCORE_SHOP_COMMON_MAX_PRICE",
            "SCORE_SHOP_RARE_MAX_PRICE",
        ]
        for k in required_keys:
            if k not in pp:
                r.error("POINT_PARAM_MISSING", "point_param", None, "param_key",
                        "缺少 19.19 收集闭环必需参数：%s" % k)
        cap = pp.get("FAMILY_POINT_CAP")

        # 结算基础点：从 0 起连续覆盖、基础点严格递增
        tiers = sorted(self.db.table("point_settlement_base").rows,
                       key=lambda x: x["min_net_inclusive"])
        if not tiers:
            r.error("SETTLE_TIER", "point_settlement_base", None, "tier_id", "结算档位为空")
        prev_max, prev_pts = 0, -1
        for i, rec in enumerate(tiers):
            lo, hi, pts = rec["min_net_inclusive"], rec.get("max_net_exclusive"), rec["base_points"]
            if i == 0 and lo != 0:
                r.error("SETTLE_TIER", "point_settlement_base", rec._row_num,
                        "min_net_inclusive", "首档下限必须为 0")
            if i > 0 and lo != prev_max:
                r.error("SETTLE_TIER", "point_settlement_base", rec._row_num,
                        "min_net_inclusive", "档位不连续：期望 %s，实际 %s" % (prev_max, lo))
            if hi is not None and hi <= lo:
                r.error("SETTLE_TIER", "point_settlement_base", rec._row_num,
                        "max_net_exclusive", "上限必须大于下限")
            if i == len(tiers) - 1 and hi is not None:
                r.error("SETTLE_TIER", "point_settlement_base", rec._row_num,
                        "max_net_exclusive", "最后一档必须为无上限")
            if pts <= prev_pts:
                r.error("SETTLE_TIER", "point_settlement_base", rec._row_num,
                        "base_points", "基础点须随档位严格递增")
            prev_max, prev_pts = (hi if hi is not None else 10 ** 18), pts

        # 重复转化与外观定义
        dup = {}
        for rec in self.db.table("point_duplicate_convert").rows:
            dup[rec["rarity"]] = rec
            if not (rec["factor_2nd"] >= rec["factor_3rd"] >= rec["factor_4th_plus"] > 0):
                r.error("DUP_FACTOR", "point_duplicate_convert", rec._row_num,
                        "factor_2nd", "重复转化系数须满足 2nd ≥ 3rd ≥ 4th+ > 0")
        cosmetics = [c for c in self.db.table("cosmetic_def").rows if c["enabled"]]
        level2type = {1: ("PATTERN", "COMMON"), 2: ("BADGE", "RARE"), 3: ("DISPLAY_ITEM", "EPIC")}
        groups = {}
        for rec in cosmetics:
            groups.setdefault(rec["heirloom_id"], []).append(rec)
            lv = rec["required_heirloom_level"]
            want_type, want_rarity = level2type[lv]
            if rec["cosmetic_type"] != want_type or rec["rarity"] != want_rarity:
                r.error("COSMETIC_TIER", "cosmetic_def", rec._row_num, "cosmetic_type",
                        "档位 %s 应为 %s/%s，实际 %s/%s" % (
                            lv, want_type, want_rarity, rec["cosmetic_type"], rec["rarity"]))
            if not rec["cosmetic_id"].endswith("_l%s" % lv):
                r.error("COSMETIC_ID", "cosmetic_def", rec._row_num, "cosmetic_id",
                        "外观 ID 应以 _l%s 结尾：%r" % (lv, rec["cosmetic_id"]))
            d = dup.get(rec["rarity"])
            if d and rec["duplicate_base_point"] != d["base_point"]:
                r.error("COSMETIC_DUP", "cosmetic_def", rec._row_num, "duplicate_base_point",
                        "重复转化单价 %s 与 point_duplicate_convert 的 %s 档 %s 不一致" % (
                            rec["duplicate_base_point"], rec["rarity"], d["base_point"]))
        if len(groups) != 5 or len(cosmetics) != 15:
            r.error("COSMETIC_POOL", "cosmetic_def", None, "cosmetic_id",
                    "启用的外观池应为 5 传家宝 × 3 档 = 15 件，实际 %d 件 / %d 组" % (
                        len(cosmetics), len(groups)))
        for hid, rows in groups.items():
            if sorted(x["required_heirloom_level"] for x in rows) != [1, 2, 3]:
                r.error("COSMETIC_POOL", "cosmetic_def", None, "required_heirloom_level",
                        "传家宝 %s 的外观档位不完整（应为 1/2/3）" % hid)

        # 满级溢出与资格纪念
        if len(self.db.table("point_overflow")) < 1:
            r.error("OVERFLOW_RULE", "point_overflow", None, "rule_id", "缺少满级溢出规则")
        bonus_map = {x["rank_type"]: x for x in self.db.table("point_qualify_bonus").rows}
        for rank, key in (("FAMILY_RANK", "QUALIFY_BONUS_FAMILY_RANK"),
                          ("FAIR_RANK", "QUALIFY_BONUS_FAIR_RANK")):
            rec = bonus_map.get(rank)
            if not rec:
                r.error("QUALIFY_RULE", "point_qualify_bonus", None, "rank_type",
                        "缺少 %s 资格纪念规则" % rank)
                continue
            if key in pp and rec["amount"] != pp[key]:
                r.error("QUALIFY_RULE", "point_qualify_bonus", rec._row_num, "amount",
                        "%s 纪念点 %s 与 point_param.%s=%s 不一致" % (rank, rec["amount"], key, pp[key]))
            if "RANK_QUALIFY_THRESHOLD_NET" in pp and rec["threshold_net"] != pp["RANK_QUALIFY_THRESHOLD_NET"]:
                r.error("QUALIFY_RULE", "point_qualify_bonus", rec._row_num, "threshold_net",
                        "资格阈值与 point_param.RANK_QUALIFY_THRESHOLD_NET 不一致")

        # 商店：8 件、合计 430 点、价格严格递增
        shop = sorted([x for x in self.db.table("point_shop_item").rows if x["enabled"]],
                      key=lambda x: x["sort"])
        if len(shop) != 8:
            r.error("SHOP_ITEMS", "point_shop_item", None, "shop_item_id",
                    "启用商店展示物应为 8 件，实际 %d 件" % len(shop))
        prices = [x["price"] for x in shop]
        if any(prices[i] >= prices[i + 1] for i in range(len(prices) - 1)):
            r.error("SHOP_PRICE", "point_shop_item", None, "price", "商店价格须按 sort 严格递增")
        if sum(prices) != 430:
            r.error("SHOP_TOTAL", "point_shop_item", None, "price",
                    "商店 8 件合计应为 430 点，实际 %s" % sum(prices))
        for rec in shop:
            if rec["unlock_condition"] != "AFTER_FIRST_FAMILY_SETTLEMENT":
                r.error("SHOP_UNLOCK", "point_shop_item", rec._row_num, "unlock_condition",
                        "商店解锁条件应为 AFTER_FIRST_FAMILY_SETTLEMENT")

        # 配色规则价格与参数一致
        for rec in self.db.table("point_color_rule").rows:
            if "COLOR_PRICE_PER_ITEM" in pp and rec["price"] != pp["COLOR_PRICE_PER_ITEM"]:
                r.error("COLOR_RULE", "point_color_rule", rec._row_num, "price",
                        "配色价格 %s 与 point_param.COLOR_PRICE_PER_ITEM=%s 不一致" % (
                            rec["price"], pp["COLOR_PRICE_PER_ITEM"]))

        # 收集榜评分参数：权重、阶梯、商店稀有度映射
        for k in ("SCORE_WEIGHT_COMMON", "SCORE_WEIGHT_RARE", "SCORE_WEIGHT_EPIC",
                  "SCORE_WEIGHT_LEGENDARY"):
            if k in pp and not (pp[k] > 0):
                r.error("SCORE_WEIGHT", "point_param", None, "param_value",
                        "%s 必须为正数" % k)
        ladder_raw = str(pp.get("SCORE_BONUS_LADDER", ""))
        steps = []
        for part in [p for p in ladder_raw.split(";") if p.strip()]:
            m = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", part.strip())
            if not m:
                r.error("SCORE_LADDER", "point_param", None, "param_value",
                        "SCORE_BONUS_LADDER 片段格式非法：%r" % part)
                break
            steps.append((float(m.group(1)), float(m.group(2))))
        if not steps or steps[0] != (0.0, 0.0) or abs(steps[-1][0] - 1.0) > 1e-9:
            r.error("SCORE_LADDER", "point_param", None, "param_value",
                    "SCORE_BONUS_LADDER 必须以 0:0 开始并以 1.0:x 结束")
        for i in range(1, len(steps)):
            if steps[i][0] <= steps[i - 1][0] or steps[i][1] < steps[i - 1][1]:
                r.error("SCORE_LADDER", "point_param", None, "param_value",
                        "SCORE_BONUS_LADDER 完成率须递增、加成率不得下降")
        c_max, r_max = pp.get("SCORE_SHOP_COMMON_MAX_PRICE"), pp.get("SCORE_SHOP_RARE_MAX_PRICE")
        if isinstance(c_max, int) and isinstance(r_max, int) and not (0 < c_max < r_max):
            r.error("SCORE_SHOP_BAND", "point_param", None, "param_value",
                    "商店稀有度价格档须满足 0 < COMMON_MAX < RARE_MAX")
        if isinstance(c_max, int) and isinstance(r_max, int):
            for rec in shop:
                if rec["price"] <= 0:
                    r.error("SCORE_SHOP_BAND", "point_shop_item", rec._row_num,
                            "price", "商店价格必须为正")

        # 收集榜口径（V0.7.2 A+C）：点数余额/累计/重复转化不计分
        board = {x["rule_id"]: x for x in self.db.table("collection_board_rule").rows}
        for rid, expect in (("CB-01", "YES"), ("CB-02", "NO"), ("CB-03", "NO"),
                            ("CB-04", "CONDITIONAL"), ("CB-05", "NO"), ("CB-07", "STANDBY")):
            rec = board.get(rid)
            if not rec:
                r.error("BOARD_RULE", "collection_board_rule", None, "rule_id",
                        "缺少收集榜口径规则 %s" % rid)
            elif rec["included"] != expect:
                r.error("BOARD_RULE", "collection_board_rule", rec._row_num, "included",
                        "%s 的 included 应为 %s，实际 %s" % (rid, expect, rec["included"]))

        # 赛季商店红线：纯展示、无点数重置、无盲盒
        srule = {x["rule_key"]: x["value"] for x in self.db.table("season_shop_rule").rows}
        for key, val in (("currency", "collection_point"), ("balance_reset", "NEVER"),
                         ("ownership_reset", "NEVER"), ("gacha_or_random_box", "DISABLED")):
            if srule.get(key) != val:
                r.error("SEASON_RULE", "season_shop_rule", None, "value",
                        "赛季商店规则 %s 应为 %s，实际 %r" % (key, val, srule.get(key)))
        forbidden = srule.get("forbidden_categories", "")
        for kw in ("stat_buff", "functional_heirloom", "rank_power"):
            if kw not in forbidden:
                r.error("SEASON_RULE", "season_shop_rule", None, "value",
                        "forbidden_categories 缺少禁用类别 %s" % kw)

        # 验收用例完整性
        cp_ids = {x["case_id"] for x in self.db.table("point_acceptance_case").rows}
        for i in range(1, 10):
            if "CP-%02d" % i not in cp_ids:
                r.error("POINT_CASE", "point_acceptance_case", None, "case_id",
                        "缺少收藏点数验收用例 CP-%02d" % i)
        if cap is not None and not (isinstance(cap, int) and cap >= 80):
            r.error("POINT_CAP", "point_param", None, "param_value",
                    "FAMILY_POINT_CAP 不合理：%r" % cap)
