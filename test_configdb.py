# -*- coding: utf-8 -*-
"""ConfigDatabase 冒烟测试：加载全量配置并验证查询 API 与关键内容。

直接运行：python test_configdb.py
全部断言通过时退出码 0。
"""

import os
import sys

from configdb import ConfigDatabase, Validator

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.join(ROOT, "config", "core_loop")


def main():
    db = ConfigDatabase(CONFIG_DIR).load()
    assert db.load_errors == [], "加载阶段存在错误：%r" % db.load_errors

    # 34 份 CSV 全部成表：核心循环 19 表 + 收藏点数/收集榜 15 表（19.19 接入）
    assert len(db.tables) == 34, "表数量应为 34，实际 %d" % len(db.tables)

    # 收藏配置接入：point_param 参数、商店 8 件、外观 15 件、收集榜规则
    assert db.get("point_param", "FAMILY_POINT_CAP")["param_value"] == "200"
    assert db.get("point_param", "SCORE_WEIGHT_EPIC")["param_value"] == "80"
    assert len([r for r in db.table("point_shop_item").rows if r["enabled"]]) == 8
    assert sum(r["price"] for r in db.table("point_shop_item").rows if r["enabled"]) == 430
    assert len([r for r in db.table("cosmetic_def").rows if r["enabled"]]) == 15
    assert db.get("collection_board_rule", "CB-02")["included"] == "NO"
    assert db.get("season_shop_rule", "gacha_or_random_box")["value"] == "DISABLED"

    # 主键查询：单列主键
    s01 = db.get("stage", "S01")
    assert s01 is not None and s01["名称"] == "小学"
    assert s01["开始年龄"] == 6 and s01["结束年龄"] == 11

    # 联合主键：骰组 + 点数
    d6 = db.get("dice_outcome", ("D-OPP", 6))
    assert d6 is not None and d6["收益倍率"] == 2.0
    d1 = db.get("dice_outcome", ("D-OPP", 1))
    assert d1["收益倍率"] == 0.0

    # 类型转换结果：整数列是 int，浮点列是 float，列表列是 list
    g006 = db.get("grid_event", "G006")
    assert isinstance(g006["年龄"], int) and g006["年龄"] == 6
    # param 取值经 get_param 按 PARAM_TYPES 解析为列表
    assert db.get_param("PROMO_AGES") == [27, 32, 38, 45]
    assert db.get_param("TARGET_NET_WORTH") == 100000000
    assert db.get_param("ALLOC_STEP") == 0.05

    # 空单元格归一为 None
    assert g006.get("关键账单") is None

    # 表迭代与行数
    assert len(db.table("grid_event").rows) == 55
    assert len(db.table("event_def").rows) == 35
    assert len(db.table("event_option").rows) == 88

    # T3 入口（19.15 起多事件开放）：所有解锁 PROJ-T3 的选项，净资产门槛与 T3 启动本金一致
    t3_opts = [x for x in db.table("event_option").rows
               if x.get("解锁") == "PROJ-T3"]
    assert len(t3_opts) >= 1, "应存在 T3 入口选项"
    for t3_opt in t3_opts:
        assert "净资产≥3000000" in t3_opt["条件"], t3_opt._data
        assert t3_opt["现金消耗"] == 1500000
        assert t3_opt["现金消耗"] == db.get("project", "T3")["启动本金"]
    # 事件定义的选项数与实际选项自动保持一致
    assert db.get("event_def", "S-PROJ-02")["选项数"] == 3

    # 图鉴 heirloom_id 程序化关联，中文名与第一批统一
    c3 = db.get("codex", "C-HEIRLOOM-03")
    assert c3["heirloom_id"] == "business_manual" and c3["名称"] == "生意经"
    c5 = db.get("codex", "C-HEIRLOOM-05")
    assert c5["heirloom_id"] == "commercial_insight" and c5["名称"] == "商业眼光"
    # 非传家宝条目的 heirloom_id 留空
    assert db.get("codex", "E-ENDING-01").get("heirloom_id") is None

    # 全量校验：允许有 WARNING，但不能有 ERROR
    report = Validator(db).validate()
    assert report.errors == [], (
        "存在 %d 个 ERROR：%s" % (
            len(report.errors),
            [i.message for i in report.errors]))

    print("全部断言通过：34 表加载成功（核心循环 19 + 收藏 15），0 ERROR；WARNING %d 条（见加载报告）"
          % len(report.warnings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
