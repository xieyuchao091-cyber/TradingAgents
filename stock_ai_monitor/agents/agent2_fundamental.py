# -*- coding: utf-8 -*-
"""
Agent-2 基本面分析 Agent。

职责：基于财报与估值指标，结合 A 股特殊规则进行分析：
    - 周期股 PE 不能直接判断贵贱（需结合周期位置）；
    - 亏损股票 PE 指标失效（关注 PB/现金流/成长性）；
    - 识别破净（PB<1）、高商誉、解禁、减持等风险。
区分周期股 / 高股息蓝筹 / 亏损题材股三类。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class FundamentalAgent(BaseAgent):
    """基本面分析 Agent。"""

    prompt_file = "agent2_fundamental.txt"

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """把基本面数据 + 预计算的风险标识拼装为输入。"""
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅参考）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")

        ind = data.get("indicator") or {}
        profile = data.get("profile") or {}
        parts.append("【公司基本信息】")
        parts.append(_fmt_profile(profile))
        parts.append("")
        parts.append("【估值指标】")
        parts.append(_fmt_indicator(ind))
        parts.append("")
        # 本地预计算的风险标注，作为客观事实喂给模型
        flags = data.get("flags") or {}
        parts.append("【A股特殊规则预标注（客观事实）】")
        parts.append(_fmt_flags(flags, ind))
        return "\n".join(parts)


def _fmt_profile(profile: Dict[str, Any]) -> str:
    if not profile:
        return "（公司信息暂不可用）"
    return (
        f"名称: {profile.get('name')}\n"
        f"行业: {profile.get('industry')}\n"
        f"总股本: {profile.get('total_share')}\n"
        f"流通股: {profile.get('circ_share')}\n"
        f"上市时间: {profile.get('listed_date')}"
    )


def _fmt_indicator(ind: Dict[str, Any]) -> str:
    if not ind:
        return "（估值指标暂不可用）"
    return (
        f"日期: {ind.get('trade_date')}\n"
        f"PE(TTM): {ind.get('pe_ttm')}\n"
        f"PB: {ind.get('pb')}\n"
        f"PS(TTM): {ind.get('ps_ttm')}\n"
        f"股息率: {ind.get('dv_ratio')}\n"
        f"总市值(元): {ind.get('total_mv')}\n"
        f"流通市值(元): {ind.get('circ_mv')}"
    )


def _fmt_flags(flags: Dict[str, Any], ind: Dict[str, Any]) -> str:
    if not flags:
        return "（暂无预标注）"
    lines = []
    for key, val in flags.items():
        lines.append(f"{key}: {val}")
    # 补充破净判断（PB 存在且 < 1）
    pb = ind.get("pb")
    if pb is not None:
        try:
            if float(pb) < 1:
                lines.append(f"破净风险: PB={pb} < 1，已破净")
        except (TypeError, ValueError):
            pass
    return "\n".join(lines)