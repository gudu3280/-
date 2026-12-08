@echo off
chcp 65001 >nul
echo ========================================
echo   AIoT危险行为感知系统 - 前端服务
echo ========================================
echo.

cd /d "%~dp0"

REM 检查node_modules
if not exist "node_modules" (
    echo [INFO] 安装依赖...
    npm install
    if errorlevel 1 (
        echo [ERROR] 安装依赖失败
        pause
        exit /b 1
    )
)

echo [INFO] 启动前端服务...
echo [INFO] 访问地址: http://localhost:3000
echo.

npm run dev

pause
