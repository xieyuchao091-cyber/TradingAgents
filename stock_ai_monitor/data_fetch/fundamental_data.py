# -*- coding: utf-8 -*-
"""
基本面数据采集模块。

职责：获取财报摘要、估值指标（PE/PB）、解禁、减持等基础数据，
并针对 A 股特殊规则做初步标注（周期股、亏损、破净等），供 Agent-2 使用。

数据接口：
    - stock_a_indicator_lg  : 每日估值指标（PE/PB/股息率等）
    - stock_financial_abstract : 财务摘要报告
    - stock_restricted_release_queue_em : 限售解禁（备用）
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import akshare as ak
import pandas as pd

logger = logging.getLogger(__name__)


def get_daily_indicator(code: str) -> Optional[Dict[str, Any]]:
    """
    获取个股估值指标（PE/PB/总市值/股息率等）。

    :param code: 6位股票代码
    :return: 估值指标字典; 失败返回 None
    """
    try:
        df = ak.stock_a_indicator_lg(symbol=code)
        if df is None or df.empty:
            logger.warning("[%s] 估值指标为空", code)
            return None
        latest = df.iloc[-1]
        return {
            "code": code,
            "trade_date": str(latest.get("trade_date")),
            "pe_ttm": _ld(latest.get("pe_ttm")),          # 滚动市盈率
            "pb": _ld(latest.get("pb")),                  # 市净率
            "ps_ttm": _ld(latest.get("ps_ttm")),          # 市销率
            "dv_ratio": _ld(latest.get("dv_ratio")),      # 股息率
            "total_mv": _ld(latest.get("total_mv")),      # 总市值(元)
            "circ_mv": _ld(latest.get("circ_mv")),        # 流通市值(元)
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("[%s] 获取估值指标失败: %s", code, exc)
        return None


def get_financial_abstract(code: str) -> Optional[Dict[str, Any]]:
    """
    获取财务摘要（最新一期）。

    :param code: 6位股票代码
    :return: 财务摘要字典; 失败返回 None
    """
    try:
        df = ak.stock_financial_abstract(symbol=code)
        if df is None or df.empty:
            logger.warning("[%s] 财务摘要为空", code)
            return None
        latest = df.iloc[-1]
        return {
            "code": code,
            "item": str(latest.get("选项")),
            "value": str(latest.get("value")),
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("[%s] 获取财务摘要失败: %s", code, exc)
        return None


def get_company_profile(code: str) -> Optional[Dict[str, Any]]:
    """
    获取公司基本信息（行业、主营等）。

    :param code: 6位股票代码
    :return: 公司信息字典; 失败返回 None
    """
    try:
        df = ak.stock_individual_info_em(symbol=code)
        if df is None or df.empty:
            logger.warning("[%s] 公司信息为空", code)
            return None
        data_map = dict(zip(df["item"], df["value"]))
        return {
            "code": code,
            "name": str(data_map.get("股票简称")),
            "industry": str(data_map.get("行业")),
            "total_share": _ld(data_map.get("总股本")),
            "circ_share": _ld(data_map.get("流通股")),
            "listed_date": str(data_map.get("上市时间")),
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("[%s] 获取公司信息失败: %s", code, exc)
        return None


def _ld(value: Any) -> Optional[float]:
    """本地安全转 float 辅助函数。"""
    try:
        if pd.isna(value):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None