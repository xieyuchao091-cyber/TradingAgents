# -*- coding: utf-8 -*-
"""
Agent 基类。

统一封装：
    1. 从 agent_prompt/ 目录加载各角色的 system 提示词文本；
    2. 调用 LLM 客户端；失败时打印日志并返回 None（不崩溃）；
    3. 支持把历史复盘经验摘要注入提示词，实现迭代优化。
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from .llm_client import LLMClient, LLMError

# 项目根目录（agents 的上一级）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT_DIR = os.path.join(PROJECT_ROOT, "agent_prompt")

logger = logging.getLogger(__name__)


class BaseAgent:
    """所有 Agent 的基类。"""

    # 子类需覆盖：提示词文件名（不含 .txt）
    prompt_file: str = ""

    def __init__(self, llm_client: LLMClient, name: str = "") -> None:
        """
        初始化基类。

        :param llm_client: LLM 客户端
        :param name: 角色名称，用于日志
        """
        self.llm = llm_client
        self.name = name or self.__class__.__name__
        # 加载本角色的 system 提示词
        self.system_prompt = self._load_prompt()

    def _load_prompt(self) -> str:
        """从 agent_prompt/ 目录加载提示词文本。"""
        if not self.prompt_file:
            raise ValueError(f"Agent [{self.name}] 未指定 prompt_file。")
        path = os.path.join(PROMPT_DIR, self.prompt_file)
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except FileNotFoundError:
            logger.error("提示词文件不存在: %s", path)
            return ""

    def _build_user_prompt(self, data: Dict[str, Any], memory: List[str]) -> str:
        """
        将本次分析输入数据与历史经验摘要拼装为 user 提示词。

        子类可覆盖以自定义拼装逻辑。

        :param data: 本次喂给该 Agent 的原始/上游数据
        :param memory: 历史复盘经验摘要列表
        :return: 组装好的 user 提示词
        """
        parts = []
        if memory:
            parts.append("【历史复盘经验摘要（仅作参考，勿直接改写系统规则）】")
            for i, m in enumerate(memory, 1):
                parts.append(f"{i}. {m}")
            parts.append("")
        parts.append("【本次分析输入数据】")
        parts.append(str(data))
        return "\n".join(parts)

    def analyze(self, data: Dict[str, Any], memory: Optional[List[str]] = None) -> Optional[str]:
        """
        执行一次分析。

        :param data: 分析输入数据
        :param memory: 历史复盘经验摘要（可选）
        :return: 模型输出文本；失败返回 None
        """
        user_prompt = self._build_user_prompt(data, memory or [])
        try:
            content = self.llm.chat(self.system_prompt, user_prompt)
            logger.info("Agent [%s] 分析完成", self.name)
            return content
        except LLMError as exc:
            logger.error("Agent [%s] 分析失败: %s", self.name, exc)
            return None