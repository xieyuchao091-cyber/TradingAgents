# -*- coding: utf-8 -*-
"""
行情数据采集模块。

职责：仅做原始行情数据的清洗与整理，输出客观事实字段，
不包含任何涨跌预测判断。供 Agent-1（行情解析Agent）使用。

数据接口：
    - stock_zh_a_hist   : 历史日K（前复权）
    - stock_bid_ask_em  : 实时盘口五档
    - stock_individual_spot_xq : 雪球个股实时行情（备用）
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import akshare as ak
import pandas as pd

logger = logging.getLogger(__name__)


def _safe_decimal(value: Any) -> Optional[float]:
    """安全转换为浮点数，无法转换时返回 None。"""
    try:
        if pd.isna(value):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def get_realtime_quote(code: str) -> Dict[str, Any]:
    """
    获取单只股票的实时行情（盘口五档）。

    :param code: 6位股票代码，如 "600519"
    :return: 实时行情字典；失败时返回 None
    """
    try:
        # 东方财富实时盘口，symbol 形如 "sh600519" / "sz000858"
        prefix = "sh" if code.startswith(("6", "9")) else "sz"
        df = ak.stock_bid_ask_em(symbol=f"{prefix}{code}")
        if df is None or df.empty:
            logger.warning("[%s] 实时行情为空", code)
            return None

        # 该接口返回两列：item / value，转为字典
        data_map = dict(zip(df["item"], df["value"]))

        quote = {
            "code": code,
            "name": data_map.get("名称"),
            "price": _safe_decimal(data_map.get("最新")),
            "open": _safe_decimal(data_map.get("今开")),
            "high": _safe_decimal(data_map.get("最高")),
            "low": _safe_decimal(data_map.get("最低")),
            "prev_close": _safe_decimal(data_map.get("昨收")),
            "volume": _safe_decimal(data_map.get("成交量")),       # 手
            "turnover": _safe_decimal(data_map.get("成交额")),     # 元
            "change": _safe_decimal(data_map.get("涨跌")),
            "change_pct": _safe_decimal(data_map.get("涨幅")),     # 百分比
            "amplitude": _safe_decimal(data_map.get("振幅")),      # 百分比
            "volume_ratio": _safe_decimal(data_map.get("量比")),
            "turnover_rate": _safe_decimal(data_map.get("换手率")),  # 百分比
        }
        return quote
    except Exception as exc:  # noqa: BLE001 网络/数据异常统一捕获
        logger.exception("[%s] 获取实时行情失败: %s", code, exc)
        return None


def get_daily_history(code: str, days: int = 120) -> Optional[pd.DataFrame]:
    """
    获取近 N 日历史日K（前复权）。

    :param code: 6位股票代码
    :param days: 需要的历史根数
    :return: DataFrame(日期/开盘/收盘/最高/最低/成交量/成交额/涨跌幅); 失败返回 None
    """
    end = datetime.now()
    start = end - timedelta(days=int(days * 1.8) + 30)  # 天数放大，保证取足 N 根
    try:
        df = ak.stock_zh_a_hist(
            symbol=code,
            period="daily",
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
            adjust="qfq",  # 前复权，消除分红除权跳空
        )
        if df is None or df.empty:
            logger.warning("[%s] 历史行情为空", code)
            return None
        # 统一列名，便于后续计算
        df = df.rename(
            columns={
                "日期": "date",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
                "成交额": "amount",
                "涨跌幅": "pct_change",
            }
        )
        df = df.tail(days).reset_index(drop=True)
        return df
    except Exception as exc:  # noqa: BLE001
        logger.exception("[%s] 获取历史行情失败: %s", code, exc)
        return None


def get_realtime_quote_from_history(code: str, days: int = 120) -> Optional[Dict[str, Any]]:
    """
    当盘口接口不可用时，用历史日K最新一根作为回退行情。

    :return: 与 get_realtime_quote 结构一致的字典; 失败返回 None
    """
    df = get_daily_history(code, days)
    if df is None or df.empty:
        return None
    last = df.iloc[-1]
    # 用简单移动平均近似前收盘（回退场景，仅作参考）
    prev_close = float(df["close"].iloc[-2]) if len(df) > 1 else float(last["close"])
    quote = {
        "code": code,
        "name": None,
        "price": float(last["close"]),
        "open": float(last["open"]),
        "high": float(last["high"]),
        "low": float(last["low"]),
        "prev_close": prev_close,
        "volume": float(last["volume"]),
        "turnover": None,
        "change": float(last["close"]) - prev_close,
        "change_pct": float(last["pct_change"]) if "pct_change" in df.columns else None,
        "amplitude": None,
        "volume_ratio": None,
        "turnover_rate": None,
    }
    return quote