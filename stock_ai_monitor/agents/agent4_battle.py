# -*- coding: utf-8 -*-
"""
Agent-4 博弈推演 Agent。

职责：从博弈论视角推演市场多方力量（囚徒困境、锚定效应、羊群效应等），
对象是前序 Agent 的客观分析输出。禁止脑补所谓"主力意图"，
只基于公开信息与量价事实做情景化推演。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class BattleGameAgent(BaseAgent):
    """博弈推演 Agent。"""

    prompt_file = "agent4_battle_game.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把前序 Agent 输出（行情/基本面/技术）+ 量价事实拼装为输入。"""
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅参考）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")

        parts.append("【标的概况】")
        parts.append(str(data.get("basic") or {}))
        parts.append("")
        parts.append("【行情解析 Agent 输出】")
        parts.append(data.get("agent1") or "（不可用）")
        parts.append("")
        parts.append("【基本面分析 Agent 输出】")
        parts.append(data.get("agent2") or "（不可用）")
        parts.append("")
        parts.append("【技术分析 Agent 输出】")
        parts.append(data.get("agent3") or "（不可用）")
        return "\n".join(parts)