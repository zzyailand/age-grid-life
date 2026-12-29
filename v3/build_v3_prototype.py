# -*- coding: utf-8 -*-
"""
V3 原型构建器
==============
1. 通过 configdb 读取器加载 config/core_loop 下全部 18 份 CSV；
2. 运行全量 Validator，强制 0 ERROR（否则中止构建，不产出原型）；
3. 将配置导出为引擎快照 snapshot（JSON），所有内容数据驱动；
4. 注入 HTML 模板，产出可直接打开的单文件原型：
   prototype/core-loop-prototype-v3.html
   同时输出 v3/snapshot.json 供 Node 无头测试使用。

用法：python v3/build_v3_prototype.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from configdb import ConfigDatabase, Validator  # noqa: E402

CONFIG_DIR = ROOT / "config" / "core_loop"
TEMPLATE = ROOT / "v3" / "engine.template.html"
ENGINE_JS = ROOT / "v3" / "engine.js"
FAMILY_JS = ROOT / "v3" / "family.js"
COLLECTION_JS = ROOT / "v3" / "collection.js"
OUT_HTML = ROOT / "prototype" / "core-loop-prototype-v3.html"
OUT_JSON = ROOT / "v3" / "snapshot.json"

PLACEHOLDER = "/*__SNAPSHOT__*/{}"
ENGINE_PLACEHOLDER = "/*__ENGINE__*/"
COLLECTION_PLACEHOLDER = "/*__COLLECTION__*/"
FAMILY_PLACEHOLDER = "/*__FAMILY__*/"


def rows_of(db, table_name):
    return [rec._data for rec in db.table(table_name).rows]


def index_of(db, table_name, key_col):
    out = {}
    for rec in db.table(table_name).rows:
        out[rec[key_col]] = rec._data
    return out


def load_heirloom_config():
    """读取第一批传家宝配置（只读，不纳入 configdb schema）；缺失时返回降级结构。"""
    hdir = CONFIG_DIR.parent / "heirloom_collection"
    defs_path = hdir / "heirloom_def.csv"
    eff_path = hdir / "heirloom_effect_def.csv"
    if not defs_path.is_file() or not eff_path.is_file():
        print("WARN 找不到第一批传家宝配置，快照 heirlooms 为空：%s" % hdir)
        return {"defs": [], "effects": []}
    import csv
    with open(defs_path, "r", encoding="utf-8-sig", newline="") as f:
        defs = list(csv.DictReader(f))
    with open(eff_path, "r", encoding="utf-8-sig", newline="") as f:
        effects = list(csv.DictReader(f))
    out_defs = []
    for d in defs:
        if d.get("enabled", "TRUE").upper() != "TRUE":
            continue
        out_defs.append({
            "id": d["heirloom_id"],
            "name": d["display_name"],
            "category": d["category"],
            "rarity": d["rarity"],
            "maxLevel": int(d["max_level"]),
            "applicableGenerations": [x.strip() for x in d["applicable_generations"].split(",") if x.strip()],
            "thresholds": json.loads(d["unlock_thresholds_yuan"]),
            "codexId": d["codex_id"],
            "effectSummary": d["effect_summary"],
        })
    out_effects = []
    for e in effects:
        if e.get("enabled", "TRUE").upper() != "TRUE":
            continue
        out_effects.append({
            "heirloomId": e["heirloom_id"],
            "statKey": e["stat_key"],
            "calcMode": e["calc_mode"],
            "valuePerLevel": float(e["value_per_level"]),
            "name": e["effect_name"],
            "desc": e["description"],
        })
    return {"defs": out_defs, "effects": out_effects}


def build_snapshot(db):
    # 联合主键表按 "列1|列2" 建索引
    options = {}
    for rec in db.table("event_option").rows:
        options["%s|%s" % (rec["事件ID"], rec["选项ID"])] = rec._data

    dice = {}
    for rec in db.table("dice_outcome").rows:
        dice["%s|%s" % (rec["骰组"], rec["点数"])] = rec._data

    affinity = {}
    for rec in db.table("npc_affinity").rows:
        affinity.setdefault(rec["NPCID"], []).append(rec._data)
    for rows in affinity.values():
        rows.sort(key=lambda x: x["档位序号"])

    heirloom = load_heirloom_config()
    collection = build_collection_snapshot(db)

    snapshot = {
        "meta": {
            "builtAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "configDir": str(CONFIG_DIR),
            "tableCount": len(db.tables),
            "gridCount": len(db.table("grid_event")),
            "eventCount": len(db.table("event_def")),
            "optionCount": len(db.table("event_option")),
        },
        "params": db.params,
        "stages": rows_of(db, "stage"),
        "actions": rows_of(db, "action"),
        "incomeSources": rows_of(db, "income_source"),
        "bills": rows_of(db, "bill"),
        "tiers": index_of(db, "consumer_tier", "档位ID"),
        "grids": rows_of(db, "grid_event"),
        "markets": index_of(db, "market", "市场标记"),
        "events": index_of(db, "event_def", "事件ID"),
        "options": options,
        "dice": dice,
        "projects": index_of(db, "project", "档位"),
        "skills": rows_of(db, "skill"),
        "npcs": rows_of(db, "npc"),
        "npcAffinity": affinity,
        "heirloomDefs": heirloom["defs"],
        "heirloomEffects": heirloom["effects"],
        "goals": rows_of(db, "goal"),
        "codex": rows_of(db, "codex"),
        "acceptanceCases": rows_of(db, "acceptance_case"),
        "collectionParams": collection["params"],
        "collectionTiers": collection["tiers"],
        "collectionDuplicate": collection["duplicate"],
        "collectionOverflow": collection["overflow"],
        "collectionQualifyBonus": collection["qualifyBonus"],
        "collectionShop": collection["shop"],
        "collectionColor": collection["color"],
        "collectionCosmetics": collection["cosmetics"],
        "collectionScore": collection["score"],
        "collectionBoardRules": rows_of(db, "collection_board_rule"),
    }
    return snapshot


def build_collection_snapshot(db):
    """19.19：把 config/collection_point 的收藏点数/收集榜配置装入快照。"""
    params = {}
    for rec in db.table("point_param").rows:
        vtype, raw = rec["value_type"], rec["param_value"]
        if vtype == "INT":
            params[rec["param_key"]] = int(raw)
        elif vtype == "FLOAT":
            params[rec["param_key"]] = float(raw)
        else:
            params[rec["param_key"]] = raw

    tiers = []
    for rec in sorted(db.table("point_settlement_base").rows,
                      key=lambda x: x["min_net_inclusive"]):
        tiers.append({
            "tierId": rec["tier_id"],
            "min": rec["min_net_inclusive"],
            "max": rec.get("max_net_exclusive"),
            "basePoints": rec["base_points"],
            "remark": rec.get("remark") or "",
        })

    duplicate = {}
    for rec in db.table("point_duplicate_convert").rows:
        duplicate[rec["rarity"]] = {
            "rarity": rec["rarity"],
            "requiredLevel": rec["required_heirloom_level"],
            "basePoint": rec["base_point"],
            "factor2": rec["factor_2nd"],
            "factor3": rec["factor_3rd"],
            "factor4": rec["factor_4th_plus"],
            "rounding": rec["rounding"],
        }

    overflow = {
        "level": params.get("OVERFLOW_LEVEL", 3),
        "pointPerItem": params.get("OVERFLOW_POINT_PER_ITEM", 18),
    }
    qualify_bonus = {
        "FAMILY_RANK": params.get("QUALIFY_BONUS_FAMILY_RANK", 20),
        "FAIR_RANK": params.get("QUALIFY_BONUS_FAIR_RANK", 30),
    }

    shop = []
    for rec in sorted([x for x in db.table("point_shop_item").rows if x["enabled"]],
                      key=lambda x: x["sort"]):
        shop.append({
            "id": rec["shop_item_id"], "name": rec["display_name"],
            "itemType": rec["item_type"], "price": rec["price"],
            "sort": rec["sort"],
        })

    cosmetics = []
    for rec in db.table("cosmetic_def").rows:
        if not rec["enabled"]:
            continue
        cosmetics.append({
            "id": rec["cosmetic_id"], "name": rec["display_name"],
            "type": rec["cosmetic_type"], "rarity": rec["rarity"],
            "heirloomId": rec["heirloom_id"],
            "requiredLevel": rec["required_heirloom_level"],
            "duplicateBasePoint": rec["duplicate_base_point"],
        })

    ladder = []
    for part in str(params.get("SCORE_BONUS_LADDER", "")).split(";"):
        if part.strip():
            ratio, rate = part.split(":")
            ladder.append([float(ratio), float(rate)])

    score = {
        "weights": {
            "COMMON": params.get("SCORE_WEIGHT_COMMON", 10),
            "RARE": params.get("SCORE_WEIGHT_RARE", 30),
            "EPIC": params.get("SCORE_WEIGHT_EPIC", 80),
            "LEGENDARY": params.get("SCORE_WEIGHT_LEGENDARY", 200),
        },
        "bonusLadder": ladder,
        "shopCommonMaxPrice": params.get("SCORE_SHOP_COMMON_MAX_PRICE", 35),
        "shopRareMaxPrice": params.get("SCORE_SHOP_RARE_MAX_PRICE", 65),
    }
    return {
        "params": params, "tiers": tiers, "duplicate": duplicate,
        "overflow": overflow, "qualifyBonus": qualify_bonus,
        "shop": shop, "color": {"price": params.get("COLOR_PRICE_PER_ITEM", 20)},
        "cosmetics": cosmetics, "score": score,
    }


def safe_json_for_script(text):
    """防止 JSON 中的 </script> 与特殊行分隔符破坏内联脚本。"""
    return text.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def main():
    db = ConfigDatabase(str(CONFIG_DIR)).load()
    if db.load_errors:
        print("配置加载存在错误，中止构建：%r" % db.load_errors)
        return 1

    report = Validator(db).validate()
    if report.errors:
        print("Validator 存在 %d 个 ERROR，中止构建：" % len(report.errors))
        for item in report.errors:
            print("  -", item.message)
        return 1

    snapshot = build_snapshot(db)
    json_text = json.dumps(snapshot, ensure_ascii=False, indent=2)
    OUT_JSON.write_text(json_text, encoding="utf-8")

    template = TEMPLATE.read_text(encoding="utf-8")
    engine_text = ENGINE_JS.read_text(encoding="utf-8")
    family_text = FAMILY_JS.read_text(encoding="utf-8") if FAMILY_JS.is_file() else ""
    collection_text = COLLECTION_JS.read_text(encoding="utf-8") if COLLECTION_JS.is_file() else ""
    if PLACEHOLDER not in template:
        print("模板中未找到占位符 %s" % PLACEHOLDER)
        return 1
    if ENGINE_PLACEHOLDER not in template:
        print("模板中未找到引擎占位符 %s" % ENGINE_PLACEHOLDER)
        return 1
    if COLLECTION_PLACEHOLDER not in template:
        print("模板中未找到收藏模块占位符 %s" % COLLECTION_PLACEHOLDER)
        return 1
    html = template.replace(ENGINE_PLACEHOLDER, engine_text)
    html = html.replace(COLLECTION_PLACEHOLDER, collection_text)
    html = html.replace(FAMILY_PLACEHOLDER, family_text)
    html = html.replace(PLACEHOLDER, safe_json_for_script(json_text))
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html, encoding="utf-8")

    print("构建成功：")
    print(" -", OUT_HTML)
    print(" -", OUT_JSON)
    print(" 快照：%d 格 / %d 事件 / %d 选项 / 收藏 %d 外观 + %d 商店；WARNING %d 条"
          % (snapshot["meta"]["gridCount"],
             snapshot["meta"]["eventCount"],
             snapshot["meta"]["optionCount"],
             len(snapshot["collectionCosmetics"]),
             len(snapshot["collectionShop"]),
             len(report.warnings)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
