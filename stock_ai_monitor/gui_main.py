# -*- coding: utf-8 -*-
"""
股票多智能体AI盯盘分析系统 - 图形界面启动器（可配置参数）。

基于 tkinter 标准库构建，无需额外依赖，可直接用 PyInstaller 打包为 exe。
功能：
    - 直接配置 API Key / Base URL / 模型 / 轮询间隔
    - 管理监控股票池（增删）
    - 一键启动/停止定时轮询分析
    - 实时查看运行日志

运行方式：
    python gui_main.py          # 源码运行
    python build_exe.bat        # 打包为 exe
"""

from __future__ import annotations

import logging
import os
import queue
import sys
import threading

import yaml
from dotenv import load_dotenv

# 确保项目根目录可被导入
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import main as core  # 复用 main.py 的配置加载与轮询逻辑
from agents.llm_client import build_llm_client, LLMError
from memory_review.memory_db import MemoryDB

CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.yaml")
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

# 服务商快速选择（base_url + 默认模型）
PROVIDER_PRESETS = {
    "DeepSeek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "智谱GLM": ("https://open.bigmodel.cn/api/paas/v4", "glm-4"),
    "通义千问": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    "字节豆包": ("https://ark.cn-beijing.volces.com/api/v3", "ep-你的接入点ID"),
}


class QueueLogHandler(logging.Handler):
    """把日志写入线程安全队列，供 GUI 轮询显示。"""

    def __init__(self, log_queue: "queue.Queue[str]") -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.log_queue.put(self.format(record))
        except Exception:  # noqa: BLE001 日志失败不影响主流程
            pass


class MonitorApp:
    """tkinter 图形界面主程序。"""

    def __init__(self, root) -> None:
        self.root = root
        self.root.title("股票多智能体AI盯盘分析系统")
        self.root.geometry("980x640")

        # 运行状态
        self.stop_event = threading.Event()
        self.worker_thread: threading.Thread | None = None

        # 日志队列
        self.log_queue: "queue.Queue[str]" = queue.Queue()
        self._setup_logger()

        # 加载配置
        self.cfg = self._load_config()

        self._build_ui()
        self._sync_ui_from_config()

        # 定时刷日志
        self.root.after(200, self._poll_logs)

    # ---------- 数据与日志 ----------
    def _load_config(self) -> dict:
        """加载 config.yaml，缺失则给出中文提示。"""
        if not os.path.exists(CONFIG_PATH):
            print("【错误】未找到 config.yaml，请勿删除该文件。")
            raise SystemExit(1)
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _setup_logger(self) -> None:
        """把 root logger 输出接入 GUI 队列。"""
        handler = QueueLogHandler(self.log_queue)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)

    def _poll_logs(self) -> None:
        """轮询日志队列并写入文本框。"""
        try:
            while True:
                line = self.log_queue.get_nowait()
                self.log_text.config(state="normal")
                self.log_text.insert("end", line + "\n")
                self.log_text.see("end")
                self.log_text.config(state="disabled")
                self.log_text.update_idletasks()
        except queue.Empty:
            pass
        self.root.after(200, self._poll_logs)

    # ---------- 界面构建 ----------
    def _build_ui(self) -> None:
        # 顶部：标题栏
        top = __import__("tkinter", fromlist=["Frame"]).Frame(self.root)
        top.pack(fill="x", padx=8, pady=6)
        import tkinter as tk
        tk.Label(
            top,
            text="股票多智能体 AI 盯盘分析系统（仅分析，不自动交易）",
            font=("Microsoft YaHei", 12, "bold"),
        ).pack(side="left")

        # 主区域：左侧配置 + 右侧日志
        main_pane = tk.PanedWindow(self.root, orient="horizontal", sashwidth=4)
        main_pane.pack(fill="both", expand=True, padx=8, pady=4)

        # ---- 左侧配置面板 ----
        left = tk.Frame(main_pane, width=420)
        main_pane.add(left, minsize=380)

        # LLM 配置
        tk.Label(left, text="LLM 配置", font=("Microsoft YaHei", 10, "bold")).pack(anchor="w", pady=(0, 2))
        provider_row = tk.Frame(left)
        provider_row.pack(fill="x", pady=2)
        tk.Label(provider_row, text="服务商:", width=8, anchor="w").pack(side="left")
        self.provider_var = tk.StringVar()
        self.provider_combo = tk.ttk.Combobox(
            provider_row, textvariable=self.provider_var, state="readonly",
            values=list(PROVIDER_PRESETS.keys()), width=24,
        )
        self.provider_combo.pack(side="left", fill="x", expand=True)
        self.provider_combo.bind("<<ComboboxSelected>>", self._on_provider_selected)

        self._add_entry(left, "API Key:", "api_key", show="*")
        self._add_entry(left, "Base URL:", "base_url")
        self._add_entry(left, "模型:", "model_name")

        # 轮询间隔
        self._add_entry(left, "轮询间隔(秒):", "interval")

        # 股票池
        tk.Label(left, text="监控股票池", font=("Microsoft YaHei", 10, "bold")).pack(anchor="w", pady=(10, 2))
        pool_frame = tk.Frame(left)
        pool_frame.pack(fill="both", expand=True, pady=2)
        self.pool_list = tk.Listbox(pool_frame, selectmode="extended")
        self.pool_list.pack(side="left", fill="both", expand=True)
        pool_scroll = tk.Scrollbar(pool_frame, orient="vertical", command=self.pool_list.yview)
        pool_scroll.pack(side="right", fill="y")
        self.pool_list.config(yscrollcommand=pool_scroll.set)

        add_row = tk.Frame(left)
        add_row.pack(fill="x", pady=4)
        self.add_code = tk.Entry(add_row, width=8)
        self.add_code.pack(side="left")
        self.add_name = tk.Entry(add_row, width=12)
        self.add_name.pack(side="left", padx=4)
        tk.Button(add_row, text="添加", command=self._add_stock).pack(side="left")
        tk.Button(add_row, text="删除选中", command=self._del_stock).pack(side="left", padx=4)

        # 控制按钮
        btn_row = tk.Frame(left)
        btn_row.pack(fill="x", pady=8)
        self.start_btn = tk.Button(btn_row, text="启动监控", command=self._start, bg="#4CAF50", fg="white")
        self.start_btn.pack(side="left", fill="x", expand=True)
        self.stop_btn = tk.Button(btn_row, text="停止监控", command=self._stop, bg="#f44336", fg="white", state="disabled")
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # ---- 右侧日志面板 ----
        right = tk.Frame(main_pane)
        main_pane.add(right, minsize=400)
        tk.Label(right, text="运行日志", font=("Microsoft YaHei", 10, "bold")).pack(anchor="w")
        self.log_text = tk.Text(right, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)
        log_scroll = tk.Scrollbar(right, orient="vertical", command=self.log_text.yview)
        log_scroll.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=log_scroll.set)

    def _add_entry(self, parent, label: str, key: str, show: str = "") -> None:
        """新增一行配置输入框并保存引用到 self.entries。"""
        import tkinter as tk
        if not hasattr(self, "entries"):
            self.entries: dict = {}
        row = tk.Frame(parent)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label, width=12, anchor="w").pack(side="left")
        var = tk.StringVar()
        entry = tk.Entry(row, textvariable=var, show=show)
        entry.pack(side="left", fill="x", expand=True)
        self.entries[key] = var

    # ---------- 配置同步 ----------
    def _sync_ui_from_config(self) -> None:
        """把 config.yaml/.env 的值填入界面。"""
        import tkinter as tk
        llm = self.cfg.get("llm", {})
        env = dict(os.environ)  # 读取 .env 已加载的环境变量
        self.entries["base_url"].set(llm.get("base_url", ""))
        self.entries["model_name"].set(llm.get("model_name", ""))
        self.entries["interval"].set(str(self.cfg.get("monitor", {}).get("poll_interval", 600)))
        self.entries["api_key"].set(env.get("OPENAI_API_KEY", ""))
        # 推断服务商
        preset_name = self._match_provider(llm.get("base_url", ""))
        self.provider_var.set(preset_name if preset_name else llm.get("provider", "DeepSeek"))

        self.pool_list.delete(0, "end")
        for s in self.cfg.get("monitor", {}).get("stock_pool", []):
            self.pool_list.insert("end", f"{s.get('code')} {s.get('name', '')}")

    def _match_provider(self, base_url: str) -> str:
        """根据 base_url 反查服务商预设名。"""
        for name, (url, _m) in PROVIDER_PRESETS.items():
            if url.split("/")[0] in base_url:
                return name
        return ""

    def _on_provider_selected(self, _event=None) -> None:
        """选择服务商后自动填充 base_url 与默认模型。"""
        name = self.provider_var.get()
        if name in PROVIDER_PRESETS:
            url, model = PROVIDER_PRESETS[name]
            self.entries["base_url"].set(url)
            self.entries["model_name"].set(model)

    # ---------- 股票池操作 ----------
    def _add_stock(self) -> None:
        code = self.add_code.get().strip()
        name = self.add_name.get().strip()
        if not code:
            return
        self.pool_list.insert("end", f"{code} {name}")

    def _del_stock(self) -> None:
        for idx in reversed(self.pool_list.curselection()):
            self.pool_list.delete(idx)

    # ---------- 保存配置 ----------
    def _save_config(self) -> None:
        """把界面参数写回 config.yaml 与 .env。"""
        import tkinter as tk
        # .env
        env_lines = [
            "# 股票多智能体AI盯盘系统 - 密钥配置",
            f"OPENAI_API_KEY={self.entries['api_key'].get().strip()}",
            f"OPENAI_BASE_URL={self.entries['base_url'].get().strip()}",
            f"MODEL_NAME={self.entries['model_name'].get().strip()}",
            "",
        ]
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(env_lines))

        # config.yaml
        try:
            interval = int(self.entries["interval"].get().strip())
        except ValueError:
            interval = 600
        if interval < 300:
            tk.messagebox.showwarning("提示", "轮询间隔过小，已自动设为 300 秒（保护接口限流）。")
            interval = 300

        self.cfg["llm"]["base_url"] = self.entries["base_url"].get().strip()
        self.cfg["llm"]["model_name"] = self.entries["model_name"].get().strip()
        self.cfg["llm"]["provider"] = self.provider_var.get()
        self.cfg["monitor"]["poll_interval"] = interval

        # 从列表重建股票池
        pool = []
        for item in self.pool_list.get(0, "end"):
            parts = item.split(None, 1)
            code = parts[0].strip()
            name = parts[1].strip() if len(parts) > 1 else ""
            if code:
                pool.append({"code": code, "name": name})
        self.cfg["monitor"]["stock_pool"] = pool

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)

    # ---------- 启动/停止 ----------
    def _start(self) -> None:
        import tkinter as tk
        # 先保存配置
        self._save_config()
        # 重新加载环境变量
        load_dotenv(ENV_PATH, override=True)
        env = dict(os.environ)

        # 校验并构建 LLM 客户端
        try:
            llm = build_llm_client(self.cfg["llm"], env)
        except LLMError as exc:
            tk.messagebox.showerror("配置错误", str(exc))
            return

        # 构建 Agent
        agents = core.build_agents(self.cfg, env)[1]

        # 记忆库
        db_path = self.cfg.get("database", {}).get("db_path", "memory_review/stock_memory.db")
        if not os.path.isabs(db_path):
            db_path = os.path.join(PROJECT_ROOT, db_path)
        db = MemoryDB(db_path)

        interval = int(self.cfg["monitor"].get("poll_interval", 600))
        stock_pool = self.cfg["monitor"]["stock_pool"]

        # 就绪后启动后台线程
        self.stop_event.clear()
        self.worker_thread = threading.Thread(
            target=self._worker,
            args=(agents, db, interval, stock_pool),
            daemon=True,
        )
        self.worker_thread.start()

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        logging.getLogger("gui").info("监控已启动，共 %d 只股票，间隔 %d 秒。", len(stock_pool), interval)

    def _worker(self, agents, db, interval, stock_pool) -> None:
        """后台线程：运行轮询主循环。"""
        try:
            core.run_monitor_loop(
                cfg=self.cfg,
                agents=agents,
                db=db,
                poll_interval=interval,
                stock_pool=stock_pool,
                stop_event=self.stop_event,
            )
        except Exception as exc:  # noqa: BLE001
            logging.getLogger("gui").exception("轮询线程异常: %s", exc)
        finally:
            db.close()
            # 安全地恢复按钮状态（通过 root.after 回主线程）
            self.root.after(0, self._reset_buttons)

    def _reset_buttons(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")

    def _stop(self) -> None:
        self.stop_event.set()
        logging.getLogger("gui").info("正在停止监控（等待当前轮次结束）...")


def main() -> None:
    """GUI 入口。"""
    import tkinter as tk
    root = tk.Tk()
    MonitorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()