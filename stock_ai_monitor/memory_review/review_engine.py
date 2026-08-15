# -*- coding: utf-8 -*-
"""
复盘学习引擎。

职责：
    1. 从记忆库取出"待复盘"的历史分析报告；
    2. 拉取报告发布后的真实行情（最新最新价），与报告对比；
    3. 调用 Agent-6 提炼经验摘要，写回记忆库；
    4. 供下一轮分析注入各 Agent，实现迭代优化。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from agents.agent6_review import ReviewLearningAgent
from data_fetch import market_data
from memory_review.memory_db import MemoryDB

logger = logging.getLogger(__name__)


def run_review_loop(
    code: str,
    db: MemoryDB,
    review_agent: ReviewLearningAgent,
    review_window_hours: int = 24,
) -> List[str]:
    """
    对某只股票执行一轮复盘学习。

    :param code: 股票代码
    :param db: 记忆库
    :param review_agent: Agent-6 实例
    :param review_window_hours: 只复盘该时间窗口前的历史报告（留出时间给行情演化）
    :return: 本次沉淀的新经验摘要列表
    """
    # 只复盘 N 小时之前生成的报告，保证有足够后续行情
    cutoff = (datetime.now() - timedelta(hours=review_window_hours)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    pending = db.get_pending_reports(code, after_time=cutoff, limit=5)
    if not pending:
        logger.info("[%s] 暂无到期的历史报告需要复盘", code)
        return []

    # 拉取当前最新价作为"后续真实行情"（简化：用最新收盘价对比）
    quote = market_data.get_realtime_quote(code)
    latest_price = None
    if quote and quote.get("price") is not None:
        latest_price = float(quote["price"])

    new_lessons: List[str] = []

    for report in pending:
        # 调用 Agent-6 提炼经验
        data = {
            "report": report.get("content"),
            "subsequent": (
                {"latest_price": latest_price}
                if latest_price is not None
                else "（暂无后续行情数据）"
            ),
        }
        lesson_text = review_agent.analyze(data)
        if not lesson_text:
            continue

        # 简单解析：按行切成多条摘要
        summaries = _parse_lessons(lesson_text)
        if summaries:
            db.add_lessons(code, summaries, source_report_id=report.get("id"))
            new_lessons.extend(summaries)

        # 记录复盘日志
        db.save_review_log(
            code=code,
            report_id=report.get("id"),
            subsequent_price=latest_price,
            review_result=lesson_text,
        )

    if new_lessons:
        logger.info("[%s] 复盘完成，沉淀经验 %d 条", code, len(new_lessons))
    return new_lessons


def _parse_lessons(text: str) -> List[str]:
    """
    解析 Agent-6 输出为经验摘要列表。

    支持两种格式：
        - 以 "教训：" 开头的行
        - 普通行（非空、非纯解释）逐条作为摘要
    """
    lessons: List[str] = []
    for line in text.splitlines():
        line = line.strip().lstrip("- \t•")
        if not line:
            continue
        # 去掉可能的编号前缀（1. / ① 等）
        if line and line[0].isdigit() and len(line) > 1 and line[1] in ".、)）":
            line = line[2:].strip()
        if len(line) < 4:  # 太短视为无效
            continue
        # 明显的解释性废话过滤
        if line.startswith(("注意", "综上", "总结", "本Agent", "我是")):
            continue
        lessons.append(line[:200])  # 单条截断，防止过长
    return lessons[:5]