# -*- coding: utf-8 -*-
"""
股票多智能体AI盯盘分析系统 - 主程序入口。

职责：读取配置 -> 初始化 LLM 客户端与记忆库 -> 按轮询间隔循环
执行完整多Agent分析链路。

分析链路（每只股票）：
    数据采集 -> Agent-1 行情 -> Agent-2 基本面 -> Agent-3 技术
    -> Agent-4 博弈 -> Agent-5 总控汇总(报告) -> 复盘学习(Agent-6)

说明：本系统只做分析输出报告，不做任何自动下单交易。
"""

from __future__ import annotations

import logging
import os
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import yaml
from dotenv import load_dotenv

# 确保项目根目录可被导入（同时兼容直接运行与包方式）
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 各模块导入放在 sys.path 设置之后，避免裸文件名导入失败
from agents.agent1_market import MarketQuotesAgent                 # noqa: E402
from agents.agent2_fundamental import FundamentalAgent             # noqa: E402
from agents.agent3_technical import TechnicalAnalysisAgent         # noqa: E402
from agents.agent4_battle import BattleGameAgent                   # noqa: E402
from agents.agent5_risk_control import RiskControlAgent            # noqa: E402
from agents.agent6_review import ReviewLearningAgent               # noqa: E402
from agents.llm_client import build_llm_client, LLMError           # noqa: E402
from data_fetch import fundamental_data, market_data, northbound   # noqa: E402
from memory_review.memory_db import MemoryDB                       # noqa: E402
from memory_review.review_engine import run_review_loop           # noqa: E402


# 输出报告保存目录
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output_report")

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("main")


def load_config() -> Dict[str, Any]:
    """
    加载配置文件。

    :return: 配置字典
    :raises SystemExit: 配置缺失或非法时给出中文提示并退出
    """
    config_path = os.path.join(PROJECT_ROOT, "config.yaml")
    if not os.path.exists(config_path):
        print("【错误】未找到配置文件 config.yaml，请检查项目完整性。")
        raise SystemExit(1)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        print(f"【错误】config.yaml 解析失败: {exc}")
        raise SystemExit(1)

    # 校验关键配置
    if not cfg.get("monitor") or not cfg.get("llm"):
        print("【错误】config.yaml 缺少 monitor 或 llm 配置段。")
        raise SystemExit(1)
    if not cfg["monitor"].get("stock_pool"):
        print("【错误】监控股票池为空，请在 config.yaml 的 monitor.stock_pool 填写股票。")
        raise SystemExit(1)
    return cfg


def load_env() -> Dict[str, str]:
    """
    加载 .env 环境变量。

    :return: 环境变量字典
    """
    env_path = os.path.join(PROJECT_ROOT, ".env")
    if not os.path.exists(env_path):
        print("【警告】未找到 .env 文件，将仅尝试使用系统环境变量。"
              "请复制 .env.example/.env 并填写 OPENAI_API_KEY。")
    load_dotenv(env_path, override=True)
    return dict(os.environ)


def build_agents(cfg: Dict[str, Any], env: Dict[str, str]):
    """构建 LLM 客户端与 6 个 Agent 实例。"""
    try:
        llm = build_llm_client(cfg["llm"], env)
    except LLMError as exc:
        print(f"【错误】LLM 客户端初始化失败: {exc}")
        raise SystemExit(1)

    agents = {
        "agent1": MarketQuotesAgent(llm),
        "agent2": FundamentalAgent(llm),
        "agent3": TechnicalAnalysisAgent(llm),
        "agent4": BattleGameAgent(llm),
        "agent5": RiskControlAgent(llm),
        "agent6": ReviewLearningAgent(llm),
    }
    return llm, agents


def collect_stock_data(stock: Dict[str, str], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    采集某只股票的原始数据（行情/历史/基本面/估值/北向）。

    所有数据源均 try-except，单项失败不影响整体。
    """
    code = stock["code"]
    hist_days = int(cfg.get("data_source", {}).get("hist_days", 120))

    # 实时行情（盘口优先，失败回退历史最新）
    quote = market_data.get_realtime_quote(code)
    if quote is None:
        quote = market_data.get_realtime_quote_from_history(code, hist_days)

    history = market_data.get_daily_history(code, hist_days)
    indicator = fundamental_data.get_daily_indicator(code)
    profile = fundamental_data.get_company_profile(code)

    # A股特殊规则预标注（客观事实）
    flags = _compute_fundamental_flags(indicator)

    north = northbound.get_northbound_flow()

    return {
        "code": code,
        "name": stock.get("name", ""),
        "quote": quote,
        "history": history,
        "indicator": indicator,
        "profile": profile,
        "flags": flags,
        "northbound": north,
    }


def _compute_fundamental_flags(indicator: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """本地预计算基本面风险标注（周期股/亏损/破净等客观事实）。"""
    flags: Dict[str, str] = {}
    if not indicator:
        return flags
    pe = indicator.get("pe_ttm")
    pb = indicator.get("pb")
    try:
        if pe is not None and float(pe) < 0:
            flags["亏损股"] = f"PE(TTM)={pe} 为负，公司处于亏损状态，PE指标失效"
        if pb is not None and float(pb) < 1:
            flags["破净"] = f"PB={pb} < 1，股价已跌破每股净资产"
    except (TypeError, ValueError):
        pass
    return flags


def save_markdown_report(stock: Dict[str, str], report: str) -> str:
    """把报告保存为 markdown 文件，返回文件路径。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{stock['code']}_{stock.get('name', '')}_{ts}.md"
    path = os.path.join(OUTPUT_DIR, filename)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(report)
        logger.info("报告已保存: %s", path)
        return path
    except OSError as exc:
        logger.error("报告保存失败: %s", exc)
        return ""


def analyze_one_stock(
    stock: Dict[str, str],
    cfg: Dict[str, Any],
    agents: Dict[str, Any],
    db: MemoryDB,
) -> None:
    """
    对单只股票执行完整的多Agent分析链路。

    :param stock: 股票信息 {"code":..., "name":...}
    """
    code = stock["code"]
    logger.info("========== 开始分析股票: %s(%s) ==========", stock.get("name"), code)

    # 1. 采集原始数据
    data = collect_stock_data(stock, cfg)
    if data["quote"] is None and data["history"] is None:
        logger.error("[%s] 行情数据全部获取失败，跳过本轮", code)
        return

    hist_days = int(cfg.get("data_source", {}).get("hist_days", 120))
    max_mem = int(cfg.get("database", {}).get("max_memory_recall", 5))
    # 2. 读取历史复盘经验摘要（注入各 Agent，实现迭代优化）
    memory = db.get_recent_lessons(limit=max_mem)

    # 3. 依次执行 Agent-1 ~ Agent-4
    agent1_out = agents["agent1"].analyze({"quote": data["quote"], "history": data["history"]}, memory)
    agent2_out = agents["agent2"].analyze(
        {
            "indicator": data["indicator"],
            "profile": data["profile"],
            "flags": data["flags"],
        },
        memory,
    )
    agent3_out = agents["agent3"].analyze(
        {"quote": data["quote"], "history": data["history"]}, memory
    )
    agent4_out = agents["agent4"].analyze(
        {
            "basic": {"code": code, "name": stock.get("name")},
            "agent1": agent1_out,
            "agent2": agent2_out,
            "agent3": agent3_out,
        },
        memory,
    )

    # 4. Agent-5 总控汇总，产出结构化报告
    report = agents["agent5"].analyze(
        {
            "basic": {
                "code": code,
                "name": stock.get("name"),
                "northbound": data["northbound"],
            },
            "agent1": agent1_out,
            "agent2": agent2_out,
            "agent3": agent3_out,
            "agent4": agent4_out,
        },
        memory,
    )
    if not report:
        logger.error("[%s] 总控汇总报告生成失败", code)
        return

    # 5. 控制台打印 + 保存 markdown + 写入记忆库
    print("\n" + "=" * 60)
    print(f"标的: {stock.get('name')}({code})  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    print(report)
    print("=" * 60 + "\n")

    save_markdown_report(stock, report)
    confidence = _extract_confidence(report)
    db.save_report(code=code, name=stock.get("name", ""), content=report, confidence=confidence)

    # 6. 复盘学习（Agent-6），沉淀经验摘要
    logger.info("[%s] 执行复盘学习...", code)
    run_review_loop(code=code, db=db, review_agent=agents["agent6"])


def _extract_confidence(report: str) -> Optional[int]:
    """从报告文本中提取置信度（0-100）。"""
    import re
    m = re.search(r"置信度\s*[:：]\s*(\d{1,3})", report)
    if m:
        try:
            val = int(m.group(1))
            return max(0, min(100, val))
        except ValueError:
            return None
    return None


def run_monitor_loop(
    cfg: Dict[str, Any],
    agents: Dict[str, Any],
    db: MemoryDB,
    poll_interval: int,
    stock_pool: List[Dict[str, str]],
    stop_event: Optional[Any] = None,
) -> None:
    """
    定时轮询分析主循环（可被外部停止）。

    供命令行 main() 与 GUI 共同调用。stop_event 为
    threading.Event 时，通过其 wait() 实现可即时中断的休眠。

    :param cfg: 配置字典
    :param agents: 6 个 Agent 实例字典
    :param db: 记忆库
    :param poll_interval: 轮询间隔（秒）
    :param stock_pool: 股票池列表
    :param stop_event: 停止事件（threading.Event），可为 None
    """
    while True:
        if stop_event is not None and stop_event.is_set():
            logger.info("收到停止信号，退出轮询。")
            break
        round_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(">>>>>> 开始 %d 只股票分析轮询，时间: %s <<<<<<", len(stock_pool), round_time)
        for stock in stock_pool:
            try:
                analyze_one_stock(stock, cfg, agents, db)
            except Exception as exc:  # noqa: BLE001 单只股票异常不中断整体
                logger.exception("[%s] 该股票分析过程异常: %s", stock.get("code"), exc)
        logger.info("本轮分析完成，休眠 %d 秒后进入下一轮。", poll_interval)

        # 用 stop_event.wait 休眠，可即时响应停止请求
        if stop_event is not None:
            if stop_event.wait(poll_interval):
                logger.info("收到停止信号，退出轮询。")
                break
        else:
            time.sleep(poll_interval)


def main() -> None:
    """主入口：加载配置并启动定时轮询分析。"""
    cfg = load_config()
    env = load_env()
    llm, agents = build_agents(cfg, env)

    poll_interval = int(cfg["monitor"].get("poll_interval", 600))
    if poll_interval < 300:
        print("【警告】poll_interval 小于 300 秒，将强制设为 300 秒，"
              "以保护 akshare 免费接口与 LLM 限流。")
        poll_interval = 300

    db_path = cfg.get("database", {}).get("db_path", "memory_review/stock_memory.db")
    if not os.path.isabs(db_path):
        db_path = os.path.join(PROJECT_ROOT, db_path)
    db = MemoryDB(db_path)

    stock_pool = cfg["monitor"]["stock_pool"]
    logger.info("启动成功：共 %d 只监控股票，轮询间隔 %d 秒。", len(stock_pool), poll_interval)
    logger.info("LLM 服务商: %s | 模型: %s", cfg["llm"].get("provider"), llm.model_name)

    try:
        run_monitor_loop(
            cfg=cfg,
            agents=agents,
            db=db,
            poll_interval=poll_interval,
            stock_pool=stock_pool,
            stop_event=None,
        )
    except KeyboardInterrupt:
        logger.info("收到中断信号，程序退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()