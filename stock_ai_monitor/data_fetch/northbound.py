# -*- coding: utf-8 -*-
"""
北向资金数据采集模块。

说明：北向资金实时逐笔数据自 2024 年 8 月起已不再实时披露，
本模块尽力拉取公开可用的北向资金流向汇总数据，失败时返回 None，
由上层做降级处理，不影响整个分析链路。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import akshare as ak

logger = logging.getLogger(__name__)


def get_northbound_flow() -> Optional[Dict[str, Any]]:
    """
    获取北向资金（沪深股通）资金流向汇总。

    :return: 资金流向字典; 数据不可用或失败返回 None
    """
    try:
        # 沪股通/深股通资金流向汇总（按日）
        df = ak.stock_hsgt_custom_em()
        if df is None or df.empty:
            logger.warning("北向资金数据为空")
            return None
        latest = df.iloc[-1]
        return {
            "date": str(latest.get("日期")),
            "北向资金": latest.to_dict(),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("北向资金数据获取失败（该接口可能已停更）: %s", exc)
        return None


def get_north_net_flow_hist(days: int = 5) -> Optional[list]:
    """
    获取最近 N 日北向资金净流入历史（尽力而为）。

    :param days: 天数
    :return: 列表，每项为 {date, net_inflow}; 失败返回 None
    """
    try:
        df = ak.stock_hsgt_north_net_flow_in_em(symbol="北上")
        if df is None or df.empty:
            return None
        df = df.tail(days)
        records = []
        for _, row in df.iterrows():
            records.append(
                {
                    "date": str(row.get("日期")),
                    "net_inflow": row.get("北向资金"),
                }
            )
        return records
    except Exception as exc:  # noqa: BLE001
        logger.warning("北向净流入历史获取失败: %s", exc)
        return None