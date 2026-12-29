# -*- coding: utf-8 -*-
"""年龄走格人生模拟 - ConfigDatabase 配置读取包。

对外暴露：
    ConfigDatabase : 加载并持有全部配置表，提供主键查询与表访问。
    Validator      : 对已加载的库做类型、枚举、范围与跨表引用校验。
    Report         : 校验报告容器，可导出 JSON / Markdown。
"""

from .database import ConfigDatabase, ConfigTable, ConfigRecord
from .validator import Validator, Report, Issue

__all__ = [
    "ConfigDatabase",
    "ConfigTable",
    "ConfigRecord",
    "Validator",
    "Report",
    "Issue",
]
