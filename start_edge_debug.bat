@echo off
chcp 65001 >nul
echo ============================================
echo   MultiPost 自动确认 - Edge 调试模式启动
echo ============================================
echo.
echo 正在启动 Edge 浏览器（远程调试端口: 9222）...
echo 启动后请勿关闭此窗口，保持 Edge 运行即可。
echo.

:: 先关闭所有已有的 Edge 进程（避免端口冲突）
taskkill /F /IM msedge.exe 2>nul
timeout /t 1 /nobreak >nul

:: 以远程调试模式启动 Edge
start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="%~dp0.edge_profile"

echo.
echo ✅ Edge 已启动!
echo.
echo 现在可以在另一个终端运行:
echo   python multipost_auto_confirm.py --edge --task-id ^<任务ID^>
echo.
echo 按任意键退出本程序（Edge 将继续运行）...
pause >nul
