# -*- coding: utf-8 -*-
"""
智能体逻辑包。

包含：
    - llm_client   : openai 兼容接口封装（适配国内大模型）
    - base_agent   : Agent 基类，统一封装 system 提示词加载与 LLM 调用
    - agent1~agent6: 6 个角色的具体实现与调度
"""