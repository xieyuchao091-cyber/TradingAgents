# -*- coding: utf-8 -*-
"""
Agent-6 记忆复盘深度学习 Agent。

职责：
    1. 读取历史 AI 分析报告与后续真实行情结果，做偏差对比；
    2. 提炼简短经验摘要，存入 sqlite 记忆库；
    3. 下一轮分析时把历史经验摘要注入前序各 Agent，实现迭代优化。

本 Agent 不直接改写系统 prompt，只输出经验摘要。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class ReviewLearningAgent(BaseAgent):
    """记忆复盘深度学习 Agent。"""

    prompt_file = "agent6_review_learning.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把历史报告 + 后续真实行情拼装为输入。"""
        parts = []
        parts.append("【复盘：历史 AI 分析报告】")
        parts.append(data.get("report") or "（无历史报告）")
        parts.append("")
        parts.append("【复盘：报告发布后的真实行情走势】")
        parts.append(str(data.get("subsequent") or "（无后续行情数据）"))
        parts.append("")
        parts.append("【复盘目标】")
        parts.append(
            "请对比报告观点与真实走势的偏差：哪些判断正确、哪些误判，"
            "提炼 1-3 条简短、可复用的经验教训摘要（每条不超过 80 字）。"
            "不要改写系统规则，只输出经验摘要本身，不要输出解释性废话。"
        )
        return "\n".join(parts)