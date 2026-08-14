# -*- coding: utf-8 -*-
"""
Agent-3 技术分析 Agent。

职责：基于历史K线本地计算技术指标（趋势、均线、成交量、支撑压力、
筹码、振幅），并评估做T（T+0日内高抛低吸）可行性：
    - 仅当日振幅 >= 3% 才标记适合小仓位做T；
    - 阴跌织布行情（振幅极小、窄幅震荡）直接判定不适合做T。

技术指标在本地用 pandas 计算，模型只负责解读，不编造数字。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class TechnicalAnalysisAgent(BaseAgent):
    """技术分析 Agent。"""

    prompt_file = "agent3_technical.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把本地算好的技术指标结论 + 原始K线摘要拼装为输入。"""
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅参考）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")

        history = data.get("history")
        quote = data.get("quote") or {}
        # 本地计算技术指标
        ta = _compute_indicators(history)

        parts.append("【本地计算的技术指标（客观数值）】")
        parts.append(_fmt_indicators(ta))
        parts.append("")
        parts.append("【做T可行性评估（本地规则判定）】")
        parts.append(_fmt_t_trade(ta, quote))
        parts.append("")
        parts.append("【近30日K线】")
        parts.append(_fmt_history(history))
        return "\n".join(parts)


def _compute_indicators(history: Optional[pd.DataFrame]) -> Dict[str, Any]:
    """本地计算常用技术指标。"""
    empty = {"available": False}
    if history is None or len(history) < 5:
        return empty

    close = history["close"].astype(float)
    high = history["high"].astype(float)
    low = history["low"].astype(float)
    volume = history["volume"].astype(float)

    ma5 = float(close.tail(5).mean())
    ma10 = float(close.tail(10).mean())
    ma20 = float(close.tail(20).mean()) if len(close) >= 20 else float(close.mean())
    ma60 = float(close.tail(60).mean()) if len(close) >= 60 else None

    last_close = float(close.iloc[-1])

    # 近20日振幅
    window = history.tail(20)
    amp_avg = float(((window["high"].astype(float) - window["low"].astype(float))
                     / window["close"].astype(float) * 100).mean())

    # 近5日均量 vs 近20日均量（量能趋势）
    vol_ma5 = float(volume.tail(5).mean())
    vol_ma20 = float(volume.tail(20).mean())
    vol_ratio_5_20 = round(vol_ma5 / vol_ma20, 2) if vol_ma20 else None

    # 支撑位（近20日最低价） / 压力位（近20日最高价）
    support = float(low.tail(20).min())
    resistance = float(high.tail(20).max())

    # 阶段涨跌：近20日累计涨跌幅
    chg_20d = float((last_close / float(close.iloc[-21]) - 1) * 100) if len(close) > 21 else None

    return {
        "available": True,
        "last_close": last_close,
        "ma5": ma5,
        "ma10": ma10,
        "ma20": ma20,
        "ma60": ma60,
        "avg_amplitude_20d": round(amp_avg, 2),
        "vol_ratio_5_20": vol_ratio_5_20,
        "support_20d": support,
        "resistance_20d": resistance,
        "chg_20d": round(chg_20d, 2) if chg_20d is not None else None,
        "trend": _trend_desc(close),
    }


def _trend_desc(close: pd.Series) -> str:
    """简述趋势：价格相对均线多头/空头/纠缠。"""
    if len(close) < 20:
        return "数据不足"
    last = float(close.iloc[-1])
    ma5 = float(close.tail(5).mean())
    ma20 = float(close.tail(20).mean())
    if last > ma5 > ma20:
        return f"短期均线多头排列，价格站上MA5({ma5:.2f})与MA20({ma20:.2f})"
    if last < ma5 < ma20:
        return f"短期均线空头排列，价格跌破MA5({ma5:.2f})与MA20({ma20:.2f})"
    return f"均线纠缠，方向不明（MA5={ma5:.2f}, MA20={ma20:.2f}）"


def _fmt_indicators(ta: Dict[str, Any]) -> str:
    if not ta.get("available"):
        return "（历史数据不足，无法计算技术指标）"
    ma60 = f"{ta['ma60']:.2f}" if ta.get("ma60") else "N/A"
    return (
        f"最新收盘: {ta['last_close']}\n"
        f"MA5: {ta['ma5']:.2f} | MA10: {ta['ma10']:.2f} | MA20: {ta['ma20']:.2f} | MA60: {ma60}\n"
        f"近20日平均振幅: {ta['avg_amplitude_20d']}%\n"
        f"量比(5日/20日均量): {ta['vol_ratio_5_20']}\n"
        f"近20日支撑位: {ta['support_20d']:.2f}\n"
        f"近20日压力位: {ta['resistance_20d']:.2f}\n"
        f"近20日累计涨跌幅: {ta['chg_20d']}%\n"
        f"趋势描述: {ta['trend']}"
    )


def _fmt_t_trade(ta: Dict[str, Any], quote: Dict[str, Any]) -> str:
    """按硬性规则判定做T可行性。"""
    if not ta.get("available"):
        return "（数据不足，无法评估做T可行性）"

    # 优先用实时振幅，否则用近20日平均振幅
    amp = None
    try:
        amp = float(quote.get("amplitude")) if quote.get("amplitude") is not None else None
    except (TypeError, ValueError):
        amp = None
    if amp is None:
        amp = ta.get("avg_amplitude_20d")
    amp = amp if amp is not None else 0.0

    # 阴跌织布行情：振幅 < 3% 且近20日累计涨跌幅很小（窄幅）
    chg = ta.get("chg_20d")
    if amp < 3:
        reason = (
            f"当日/近20日平均振幅约 {amp}% < 3%，属于窄幅/织布行情，"
            "缺乏日内波动空间，不适合做T，做T可行性：低。"
        )
        return reason
    if chg is not None and abs(chg) < 3:
        reason = (
            f"振幅约 {amp}% 尚可，但近20日累计涨跌幅仅 {chg}%，"
            "可能为窄幅震荡，需结合当日盘口确认，做T可行性：中。"
        )
        return reason
    return (
        f"当日/近20日平均振幅约 {amp}% >= 3%，有日内波动空间，"
        "可考虑小仓位做T（高抛低吸），做T可行性：中高。"
    )


def _fmt_history(history: Optional[pd.DataFrame]) -> str:
    if history is None:
        return "（历史行情暂不可用）"
    try:
        recent = history.tail(30)
        lines = []
        for _, row in recent.iterrows():
            lines.append(
                f"{row['date']} 收{float(row['close']):.2f} 高{float(row['high']):.2f} "
                f"低{float(row['low']):.2f} 量{float(row['volume']):.0f}"
            )
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        logger.warning("历史行情格式化失败: %s", exc)
        return "（历史行情格式化失败）"