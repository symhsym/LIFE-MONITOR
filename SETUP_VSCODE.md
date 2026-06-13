# VS Code + Conda 本地调试指南

这份指南用于把 LIFE-MONITOR 配成稳定的本地开发环境。

## 1. 初始化 conda 的 PowerShell 支持

如果 VS Code 终端里找不到 `conda`，先运行：

```powershell
& "$env:USERPROFILE\anaconda3\Scripts\conda.exe" init powershell
```

然后关闭 VS Code，重新打开。

## 2. 创建项目环境

在项目目录运行：

```powershell
conda create -n life-monitor python=3.12 -y
```

激活环境：

```powershell
conda activate life-monitor
```

验证：

```powershell
python --version
python -m py_compile server.py
```

## 3. 配置 VS Code Python 解释器

在 VS Code 里按：

```text
Ctrl + Shift + P
```

选择：

```text
Python: Select Interpreter
```

然后选择 `life-monitor` 这个 conda 环境。

## 4. 配置 .env

复制示例文件：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```text
DEEPSEEK_API_KEY=你的真实DeepSeekKey
DEMO_ACCESS_CODE=你的体验码
```

`.env` 不要提交到 GitHub。

## 5. 启动和调试

普通启动：

```powershell
conda activate life-monitor
python -u server.py
```

VS Code 调试：

1. 打开左侧“运行和调试”。
2. 选择 `Run LIFE-MONITOR server`。
3. 按 `F5`。
4. 打开 `http://localhost:5173`。

服务器启动后，终端会停住，这是正常的。停止服务器按 `Ctrl + C`。

## 6. 常见问题

如果 `python --version` 检测不到：

```powershell
conda activate life-monitor
python --version
```

如果 `conda` 检测不到：

```powershell
& "$env:USERPROFILE\anaconda3\Scripts\conda.exe" init powershell
```

然后重启 VS Code。

如果 5173 被占用：

```powershell
netstat -ano | Select-String ':5173'
```

或者临时换端口：

```powershell
$env:PORT=5174
python -u server.py
```
