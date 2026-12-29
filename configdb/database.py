# -*- coding: utf-8 -*-
"""ConfigDatabase：读取 UTF-8 BOM CSV 并做基础类型转换。

加载阶段只负责：
1. 按 schema 找到文件、读表头与数据行；
2. 空单元格归一为 None；
3. 按列类型做强制转换（转换失败登记为加载错误，不抛异常中断）；
4. 建立主键索引（联合主键用 tuple）。

跨表引用、语义规则在 validator.py 中检查。
"""

import csv
import os

from . import schema as S


class ConfigRecord:
    """一行配置：支持字典式与属性式访问。"""

    def __init__(self, table_name, row_num, data):
        self._table = table_name
        self._row_num = row_num          # Excel 行号（含表头，首条数据为 2）
        self._data = data

    def get(self, key, default=None):
        return self._data.get(key, default)

    def __getitem__(self, key):
        return self._data[key]

    def __contains__(self, key):
        return key in self._data

    def __repr__(self):
        return "ConfigRecord(table=%s, row=%s, data=%r)" % (
            self._table, self._row_num, self._data)


class ConfigTable:
    """一张配置表。"""

    def __init__(self, name, spec):
        self.name = name
        self.file = spec["file"]
        self.pk = spec["pk"]
        self.columns = list(spec["columns"].keys())
        self.rows = []
        self._index = {}

    @property
    def pk_columns(self):
        return self.pk if isinstance(self.pk, list) else [self.pk]

    def key_of(self, record):
        cols = self.pk_columns
        if len(cols) == 1:
            return record[cols[0]]
        return tuple(record[c] for c in cols)

    def get(self, key):
        return self._index.get(key)

    def __iter__(self):
        return iter(self.rows)

    def __len__(self):
        return len(self.rows)


def _coerce(value, col_type):
    """把字符串单元格转换为目标类型，返回 (转换值, 错误信息)。"""
    if col_type == S.STR or col_type == S.ANY:
        return value, None
    if col_type == S.INT:
        try:
            # 拒绝 1.0 这种浮点写法，保持整数列严格
            return int(value), None
        except ValueError:
            return None, "不是整数：%r" % value
    if col_type == S.FLOAT:
        try:
            return float(value), None
        except ValueError:
            return None, "不是数字：%r" % value
    if col_type == S.BOOL:
        upper = value.upper()
        if upper in ("YES", "TRUE", "1"):
            return True, None
        if upper in ("NO", "FALSE", "0"):
            return False, None
        return None, "不是布尔值（YES/NO/TRUE/FALSE）：%r" % value
    if col_type in (S.INT_LIST, S.FLOAT_LIST):
        parts = [p.strip() for p in value.split(";") if p.strip() != ""]
        out = []
        for p in parts:
            try:
                out.append(int(p) if col_type == S.INT_LIST else float(p))
            except ValueError:
                return None, "列表含非法项：%r（原始值 %r）" % (p, value)
        return out, None
    return value, "未知列类型：%s" % col_type


class ConfigDatabase:
    """配置库：加载目录下全部表并提供查询入口。"""

    def __init__(self, config_dir):
        self.config_dir = config_dir
        self.tables = {}
        self.load_errors = []     # 加载阶段的硬错误（文件缺失、表头不符、类型转换失败等）
        self._params = None       # 按 PARAM_TYPES 解析后的参数缓存

    # ---- 加载 ----
    def load(self, table_names=None):
        names = table_names or list(S.SCHEMAS.keys())
        for name in names:
            spec = S.SCHEMAS[name]
            self._load_table(name, spec)
        return self

    def _load_table(self, name, spec):
        path = os.path.join(self.config_dir, spec.get("subdir") or "", spec["file"])
        table = ConfigTable(name, spec)
        self.tables[name] = table

        if not os.path.isfile(path):
            self.load_errors.append({
                "table": name, "row": None, "column": None,
                "message": "配置文件缺失：%s" % spec["file"]})
            return

        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            try:
                header = next(reader)
            except StopIteration:
                self.load_errors.append({
                    "table": name, "row": None, "column": None,
                    "message": "空文件，缺少表头"})
                return
            header = [h.strip() for h in header]

            expected = table.columns
            missing_cols = [c for c in expected if c not in header]
            extra_cols = [c for c in header if c not in expected]
            if missing_cols:
                self.load_errors.append({
                    "table": name, "row": 1, "column": None,
                    "message": "表头缺少声明列：%s" % "、".join(missing_cols)})
            if extra_cols:
                self.load_errors.append({
                    "table": name, "row": 1, "column": None,
                    "message": "表头出现未声明列：%s" % "、".join(extra_cols)})

            for raw in reader:
                # 跳过完全空白的行（如末尾空行）
                if not any(cell.strip() for cell in raw):
                    continue
                row_num = reader.line_num
                # 列数不齐时按表头对齐，缺的补空、多的报错
                if len(raw) < len(header):
                    raw = raw + [""] * (len(header) - len(raw))
                elif len(raw) > len(header):
                    self.load_errors.append({
                        "table": name, "row": row_num, "column": None,
                        "message": "数据列数多于表头（%d > %d）" % (len(raw), len(header))})
                    raw = raw[:len(header)]

                data = {}
                for col_name, cell in zip(header, raw):
                    text = cell.strip()
                    if text == "":
                        data[col_name] = None
                        continue
                    col_spec = spec["columns"].get(col_name)
                    if col_spec is None:
                        data[col_name] = text
                        continue
                    converted, err = _coerce(text, col_spec["type"])
                    if err is not None:
                        self.load_errors.append({
                            "table": name, "row": row_num, "column": col_name,
                            "message": err})
                        data[col_name] = text
                    else:
                        data[col_name] = converted

                record = ConfigRecord(name, row_num, data)
                table.rows.append(record)

                key = table.key_of(record)
                if key in table._index:
                    self.load_errors.append({
                        "table": name, "row": row_num,
                        "column": "、".join(table.pk_columns),
                        "message": "主键重复：%r" % (key,)})
                else:
                    table._index[key] = record

    # ---- 查询 ----
    def table(self, name):
        if name not in self.tables:
            raise KeyError("未知配置表：%s" % name)
        return self.tables[name]

    def get(self, table_name, key):
        return self.table(table_name).get(key)

    def has_table(self, name):
        return name in self.tables

    # ---- 带类型的参数访问 ----
    @property
    def params(self):
        """按 schema.PARAM_TYPES 解析 param 表，返回 {参数键: 转换值}。"""
        if self._params is None:
            self._params = {}
            pt = self.table("param")
            for rec in pt.rows:
                key = rec["参数键"]
                declared = S.PARAM_TYPES.get(key, S.STR)
                value, _err = _coerce(rec["取值"], declared)
                self._params[key] = value
        return self._params

    def get_param(self, key, default=None):
        return self.params.get(key, default)
