# -*- coding: utf-8 -*-
"""
Agent-5 总控风控汇总 Agent。

职责：收集前四个 Agent 的输出，风险优先，整合为一份结构化完整盯盘报告，
输出置信度 0-100，并强制附带免责声明。禁止"一定涨/必然下跌"等绝对化描述。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .base_agent import BaseAgent

# 报告末尾强制附带的免责文字
DISCLAIMER = "本内容为AI推演分析，仅用于学习研究，不构成任何投资建议，股市风险极高，请独立做出决策。"

logger = logging.getLogger(__name__)


class RiskControlAgent(BaseAgent):
    """总控风控汇总 Agent。"""

    prompt_file = "agent5_risk_control.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把四个前置 Agent 的输出与标的概况拼装为输入。"""
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅参考）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")

        parts.append("【标的概况】")
        parts.append(str(data.get("basic") or {}))
        parts.append("")
        parts.append("【Agent-1 行情解析】")
        parts.append(data.get("agent1") or "（不可用）")
        parts.append("")
        parts.append("【Agent-2 基本面分析】")
        parts.append(data.get("agent2") or "（不可用）")
        parts.append("")
        parts.append("【Agent-3 技术分析】")
        parts.append(data.get("agent3") or "（不可用）")
        parts.append("")
        parts.append("【Agent-4 博弈推演】")
        parts.append(data.get("agent4") or "（不可用）")
        parts.append("")
        parts.append("【输出要求】请严格按固定报告格式输出，并在末尾附上下述免责文字：")
        parts.append(DISCLAIMER)
        return "\n".join(parts)

    def analyze(self, data: Dict[str, Any], memory: Optional[List[str]] = None) -> Optional[str]:
        """
        覆写 analyze：在模型输出基础上，强制兜底追加免责声明，
        确保即使模型遗漏，报告末尾也包含免责文字。
        """
        content = super().analyze(data, memory)
        if content is None:
            return None
        # 若模型未包含免责文字，则追加
        if DISCLAIMER not in content:
            content = f"{content}\n\n# 风险免责声明\n{DISCLAIMER}"
        return content