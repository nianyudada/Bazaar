# 在另一台 Windows 电脑运行

## 启动演示

安装 Git 和 Python 3.11（安装时启用 Python 命令或 Python Launcher）。克隆仓库后，在项目目录双击 `启动本地演示.cmd`。

```powershell
git clone https://github.com/nianyudada/Bazaar.git
cd Bazaar
```

启动窗口默认打开 http://127.0.0.1:8766/ ，使用期间保留窗口。也可运行 `python app.py --port 8766 --open-browser`。端口占用时使用启动器的 `--port 8767` 参数。

首次运行创建本机 SQLite 数据库。没有本地 `community_seed.json` 时，系统使用虚构演示清单。Git 不同步原始社区清单、地址核验资料、已有数据库及操作记录。需要原始资料时请通过获授权的渠道单独提供，放在项目根目录后再首次启动。没有本地 `map-locations.json` 时使用虚构示例坐标。Ollama 和本地模型无需安装，演示启动及业务操作均不依赖它们。

## 开发与测试

完整回归还需要 Node.js、Microsoft Edge 和 Python 测试依赖。在项目根目录执行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 -m tools.regression --source "1-项目管理"
```

运行共享服务联调前先启动演示，必要时按实际端口追加 `--port 8767`。缺少浏览器或测试依赖时回归会记录待验证。日常开发应使用本机分支，提交前检查 `git status`，同步需求文档与代码。

没有 Ollama 时跳过本地模型分析，由开发对话独立复核并记录原因。需要模型辅助时，可自行安装并配置本地 Ollama，参见 [开发规范](../DEVELOPMENT.md#ollama)。
