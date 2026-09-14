@echo off
echo ========================================
echo   MyBot 一键安装脚本
echo ========================================
echo.

:: 检查 Python 是否安装
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.9+
    pause
    exit /b 1
)

:: 显示当前 Python 版本
echo [信息] Python 版本:
python --version
echo.

:: 升级 pip
echo [步骤1] 升级 pip...
python -m pip install --upgrade pip -i https://mirrors.aliyun.com/pypi/simple/

:: 安装依赖
echo.
echo [步骤2] 安装项目依赖...
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

:: 完成
echo.
echo ========================================
echo   安装完成！
echo   运行命令: python main.py
echo   然后打开浏览器访问 http://127.0.0.1:8000
echo ========================================
pause