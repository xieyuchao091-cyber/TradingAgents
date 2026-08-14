# -*- coding: utf-8 -*-
"""
sqlite 记忆库封装。

设计要点：
    1. sqlite 只存摘要（报告全文、经验摘要、复盘记录），
       不把完整历史全部塞入上下文，避免 token 爆炸；
    2. 提供线程安全操作（分析为顺序执行，实际单一连接即可）；
    3. 所有写操作失败时打印日志，不阻断主流程。
"""

from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# 建表语句
_SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    name TEXT,
    report_time TEXT NOT NULL,
    report_type TEXT DEFAULT 'analysis',
    content TEXT,
    confidence INTEGER,
    UNIQUE(code, report_time)
);

CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    summary TEXT NOT NULL,
    source_report_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    report_id INTEGER,
    subsequent_price REAL,
    review_at TEXT NOT NULL,
    review_result TEXT
);
"""


class MemoryDB:
    """sqlite 记忆库。"""

    def __init__(self, db_path: str) -> None:
        """
        初始化数据库连接。

        :param db_path: 数据库文件路径（可为相对路径）
        """
        # 确保所在目录存在
        db_dir = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(db_dir, exist_ok=True)
        self.db_path = os.path.abspath(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=True)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        logger.info("记忆库已连接: %s", self.db_path)

    def _init_schema(self) -> None:
        """初始化表结构。"""
        try:
            self.conn.executescript(_SCHEMA)
            self.conn.commit()
        except sqlite3.Error as exc:
            logger.error("初始化记忆库表结构失败: %s", exc)

    # ---------- 报告 ----------
    def save_report(
        self,
        code: str,
        name: str,
        content: str,
        confidence: Optional[int] = None,
        report_type: str = "analysis",
    ) -> Optional[int]:
        """
        保存一份分析报告。

        :return: 报告 id; 失败返回 None
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            cur = self.conn.execute(
                """
                INSERT OR REPLACE INTO reports(code, name, report_time, report_type, content, confidence)
                VALUES(?, ?, ?, ?, ?, ?)
                """,
                (code, name, now, report_type, content, confidence),
            )
            self.conn.commit()
            return cur.lastrowid
        except sqlite3.Error as exc:
            logger.error("保存报告失败: %s", exc)
            return None

    def get_pending_reports(
        self, code: str, after_time: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        获取某只股票在指定时间之后、尚未复盘的报告。

        :param code: 股票代码
        :param after_time: 时间下界，格式 "YYYY-MM-DD HH:MM:SS"
        :param limit: 返回条数上限
        """
        try:
            rows = self.conn.execute(
                """
                SELECT * FROM reports
                WHERE code = ? AND report_type = 'analysis' AND report_time > ?
                ORDER BY report_time ASC LIMIT ?
                """,
                (code, after_time, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            logger.error("查询待复盘报告失败: %s", exc)
            return []

    # ---------- 经验摘要 ----------
    def add_lessons(
        self, code: str, summaries: List[str], source_report_id: Optional[int] = None
    ) -> None:
        """
        存入一条或多条经验摘要。

        :param code: 股票代码
        :param summaries: 经验摘要列表
        :param source_report_id: 来源报告 id
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            for s in summaries:
                s = (s or "").strip()
                if not s:
                    continue
                self.conn.execute(
                    "INSERT INTO lessons(code, summary, source_report_id, created_at) VALUES(?,?,?,?)",
                    (code, s, source_report_id, now),
                )
            self.conn.commit()
        except sqlite3.Error as exc:
            logger.error("保存经验摘要失败: %s", exc)

    def get_recent_lessons(self, limit: int = 5) -> List[str]:
        """
        获取最近的经验摘要（跨股票，作为全市场通用经验注入各 Agent）。

        :param limit: 返回条数上限，避免上下文膨胀
        :return: 摘要文本列表
        """
        try:
            rows = self.conn.execute(
                "SELECT summary FROM lessons ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [r["summary"] for r in rows]
        except sqlite3.Error as exc:
            logger.error("查询经验摘要失败: %s", exc)
            return []

    # ---------- 复盘记录 ----------
    def save_review_log(
        self,
        code: str,
        report_id: Optional[int],
        subsequent_price: Optional[float],
        review_result: str,
    ) -> None:
        """记录一次复盘。"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self.conn.execute(
                """
                INSERT INTO review_logs(code, report_id, subsequent_price, review_at, review_result)
                VALUES(?,?,?,?,?)
                """,
                (code, report_id, subsequent_price, now, review_result),
            )
            self.conn.commit()
        except sqlite3.Error as exc:
            logger.error("保存复盘记录失败: %s", exc)

    def close(self) -> None:
        """关闭连接。"""
        try:
            self.conn.close()
        except sqlite3.Error as exc:
            logger.error("关闭记忆库失败: %s", exc)