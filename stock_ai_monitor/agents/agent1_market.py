# -*- coding: utf-8 -*-
"""
Agent-1 行情解析 Agent。

职责：只做原始行情数据的清洗与事实整理，输出客观行情快照，
不做任何涨跌预测。数据来自 data_fetch 模块，LLM 只负责归纳表述。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class MarketQuotesAgent(BaseAgent):
    """行情解析 Agent。"""

    prompt_file = "agent1_market_quotes.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把实时行情 + 近期K线摘要拼装为输入。"""
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅参考）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")

        quote = data.get("quote") or {}
        history = data.get("history")
        parts.append("【实时行情快照】")
        parts.append(_fmt_quote(quote))
        parts.append("")
        parts.append("【近20日K线摘要】")
        parts.append(_fmt_history(history))
        return "\n".join(parts)


def _fmt_quote(quote: Dict[str, Any]) -> str:
    """把行情字典整理为可读文本。"""
    if not quote:
        return "（实时行情暂不可用）"
    lines = [
        f"代码: {quote.get('code')}",
        f"名称: {quote.get('name') or '未知'}",
        f"最新价: {quote.get('price')}",
        f"今开: {quote.get('open')}",
        f"最高: {quote.get('high')}",
        f"最低: {quote.get('low')}",
        f"昨收: {quote.get('prev_close')}",
        f"涨跌额: {quote.get('change')}",
        f"涨跌幅: {quote.get('change_pct')}%",
        f"振幅: {quote.get('amplitude')}%",
        f"量比: {quote.get('volume_ratio')}",
        f"换手率: {quote.get('turnover_rate')}%",
        f"成交量(手): {quote.get('volume')}",
        f"成交额(元): {quote.get('turnover')}",
    ]
    return "\n".join(lines)


def _fmt_history(history: Any) -> str:
    """把历史 DataFrame 摘要为文本。"""
    if history is None:
        return "（历史行情暂不可用）"
    try:
        recent = history.tail(20)
        lines = []
        for _, row in recent.iterrows():
            lines.append(
                f"{row['date']} 开{float(row['open']):.2f} "
                f"收{float(row['close']):.2f} 高{float(row['high']):.2f} "
                f"低{float(row['low']):.2f} 涨跌幅{float(row.get('pct_change', 0)):.2f}%"
            )
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        logger.warning("历史行情格式化失败: %s", exc)
        return "（历史行情格式化失败）"