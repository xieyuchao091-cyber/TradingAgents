# -*- coding: utf-8 -*-
"""
LLM 客户端封装。

基于 openai 兼容接口实现对国内大模型的调用（字节豆包 / DeepSeek /
智谱GLM / 通义千问）。只需修改 base_url、api_key、model_name 即可切换服务商。

所有异常在此统一捕获并抛出统一的 LLMError，
保证上层 Agent 能 try-except 处理而不至于程序崩溃。
"""

from __future__ import annotations

import logging
import os
from typing import List, Dict, Any

from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """LLM 调用异常的统一包装。"""


class LLMClient:
    """openai 兼容接口客户端。"""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: int = 60,
    ) -> None:
        """
        初始化客户端。

        :param api_key: API 密钥
        :param base_url: 请求地址
        :param model_name: 模型名称
        :param temperature: 采样温度，固定 0.3 降低幻觉
        :param max_tokens: 单次输出最大 token 数
        :param timeout: 请求超时秒数
        """
        self.api_key = api_key.strip()
        self.base_url = base_url.strip()
        self.model_name = model_name.strip()
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

        if not self.api_key or self.api_key.startswith("sk-your"):
            raise LLMError(
                "未检测到有效的 LLM API Key，请在 .env 中配置 OPENAI_API_KEY。"
            )

        # 创建 OpenAI 客户端（兼容国内各服务商的 openai 协议）
        self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        """
        发起一次对话请求。

        :param system_prompt: 系统提示词
        :param user_prompt: 用户（本次分析输入）
        :return: 模型输出文本
        :raises LLMError: 调用失败时抛出
        """
        try:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=self.timeout,
            )
            content = response.choices[0].message.content
            if not content:
                raise LLMError("LLM 返回内容为空。")
            return content.strip()
        except Exception as exc:  # noqa: BLE001 网络/限流/鉴权等异常统一处理
            # 透传我们自己的异常
            if isinstance(exc, LLMError):
                raise
            logger.error("LLM 调用失败: %s", exc)
            raise LLMError(f"LLM 调用异常: {exc}") from exc


def build_llm_client(cfg: Dict[str, Any], env: Dict[str, str]) -> LLMClient:
    """
    从配置与环境变量构建 LLM 客户端。

    优先级：config.yaml 为基础，.env 中的 OPENAI_BASE_URL / MODEL_NAME
    可覆盖 config，api_key 只从 .env 读取。

    :param cfg: config.yaml 中的 llm 配置段
    :param env: 环境变量字典（os.environ）
    :return: LLMClient 实例
    """
    api_key = env.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY", "")
    base_url = env.get("OPENAI_BASE_URL") or os.getenv("OPENAI_BASE_URL") or cfg.get("base_url", "")
    model_name = env.get("MODEL_NAME") or os.getenv("MODEL_NAME") or cfg.get("model_name", "")

    return LLMClient(
        api_key=api_key,
        base_url=base_url,
        model_name=model_name,
        temperature=float(cfg.get("temperature", 0.3)),
        max_tokens=int(cfg.get("max_tokens", 2048)),
        timeout=int(cfg.get("timeout", 60)),
    )