@echo off
chcp 65001 >nul
echo ============================================================
echo    股票多智能体 AI 盯盘分析系统 - Windows exe 打包脚本
echo ============================================================
echo.

echo [1/3] 安装 PyInstaller ...
pip install pyinstaller
if errorlevel 1 (
    echo [错误] PyInstaller 安装失败，请检查网络后重试。
    pause
    exit /b 1
)

echo.
echo [2/3] 开始打包 exe（首次打包较慢，请耐心等待）...
pyinstaller --noconfirm --clean build_exe.spec
if errorlevel 1 (
    echo [错误] 打包失败，请查看上方错误信息。
    pause
    exit /b 1
)

echo.
echo [3/3] 打包完成！
echo      可执行文件: dist\StockAIMonitor.exe
echo      依赖文件:   config.yaml / .env / agent_prompt / memory_review
echo      提示：运行 exe 前，请把 config.yaml、.env、agent_prompt、
echo             memory_review、output_report 复制到 exe 同目录。
echo.
pause