"""Run and record the local regression suite. No production targets."""
import argparse
from contextlib import closing, contextmanager
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from tools.local_ai import ROOT, CHANNELS

DB = ROOT / ".test-center.sqlite3"
LOCK = ROOT / ".test-runner.sqlite3"
PY = [sys.executable, "-X", "utf8"]
BROWSER = ROOT / ".venv/Scripts/python.exe"
NAMES = {
    "test_admin_details": "后台详情与管理",
    "test_business_identity": "身份展示与切换",
    "test_flows": "报名、核销与权益",
    "test_local_ai": "本地 AI",
    "test_merchant_community_management": "商家与社区管理",
    "test_operator_preview": "运营端",
    "test_preview_routes": "四端接口",
    "test_merchant_flow": "商家端",
    "test_user_preview": "用户端接口",
    "test_user_view": "用户端页面",
    "test_center": "测试中心",
}


def connect():
    db = sqlite3.connect(DB, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
          id INTEGER PRIMARY KEY, source TEXT, port INTEGER, started REAL, ended REAL, status TEXT);
        CREATE TABLE IF NOT EXISTS steps(
          run INTEGER, pos INTEGER, name TEXT, status TEXT, started REAL, ended REAL,
          passed INTEGER DEFAULT 0, failed INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0,
          detail TEXT DEFAULT '', PRIMARY KEY(run,pos));
    """)
    return db


@contextmanager
def exclusive():
    # OS releases this separate SQLite lock even after a forced exit.
    with closing(sqlite3.connect(LOCK, timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("已有回归任务运行中，或锁文件不可用") from exc
        yield


def recover(db):
    now = time.time()
    db.execute("""UPDATE steps SET status='待验证', ended=?,detail='测试进程中断'
        WHERE status IN ('排队','进行中') AND run IN
        (SELECT id FROM runs WHERE ended IS NULL)""", (now,))
    db.execute("UPDATE runs SET status='中断',ended=? WHERE ended IS NULL", (now,))


def files(pattern):
    return sorted([*ROOT.glob(pattern), *(ROOT / "apps").rglob(pattern)])


def node_path():
    installed = os.environ.get("BAZAAR_NODE") or shutil.which("node")
    if installed or os.name != "nt":
        return installed or "node"
    # Explorer may not inherit the Node.js location supplied by Codex.
    try:
        package = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
            "(Get-AppxPackage -Name OpenAI.CodexPrimaryRuntime | Select-Object -First 1).InstallLocation"],
            text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW).strip()
        path = Path(package) / "dependencies/node/bin/node.exe"
        if package and path.is_absolute() and path.is_file():
            return str(path)
    except (OSError, subprocess.SubprocessError):
        pass
    return "node"


def plan(port):
    node = node_path()
    browser = [str(BROWSER) if BROWSER.exists() else sys.executable,
               "-X", "utf8", "-m", "tools.browser_smoke"]
    for f in files("*.js"):
        yield "语法 · " + f.name, "check", [node, "--check", str(f)]
    for f in files("test_*.py") + files("test_*.cjs"):
        title = NAMES.get(f.stem, f.stem)
        if f.suffix == ".py":
            yield title, "py", PY + ["-m", "unittest", "discover", "-v", "-s", str(f.parent), "-p", f.name]
        else:
            yield title, "js", [node, "--test", "--test-reporter=tap", str(f)]
    yield "隔离浏览器 · 四端", "browser", browser + ["0"]
    yield "共享服务 · 入口与版本", "shared", PY + ["check_local_demo.py", "--port", str(port)]
    yield "共享浏览器 · 四端", "live", browser + [str(port)]


def result(kind, code, log):
    if (kind in ("browser","live") and code == 3) or (kind == "shared" and "urlopen error" in log):
        return "待验证", 0, 0, 0
    if kind == "py":
        match = re.search(r"^Ran (\d+) tests? in ", log, re.M)
        total = int(match[1]) if match else 0
        bad = sum(map(int, re.findall(r"(?:failures|errors|unexpected successes)=(\d+)", log)))
        skip = sum(map(int, re.findall(r"(?:skipped|expected failures)=(\d+)", log)))
        good = max(0, total - bad - skip)
    elif kind == "js":
        stats = dict(re.findall(r"^# (\w+) (\d+)", log, re.M))
        total, good, bad = (int(stats.get(k, 0)) for k in ("tests", "pass", "fail"))
        skip = max(0, total-good-bad)
    else:
        total, good, bad, skip = 1, int(code == 0), int(code != 0), 0
    if code or bad or not total:
        return "失败", good, max(1, bad), skip
    return ("待验证" if skip else "通过"), good, bad, skip


def execute(kind, cmd):
    try:
        process = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace", timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={**os.environ, "NO_COLOR": "1"})
        log = process.stdout.strip()
        data = result(kind, process.returncode, log)
        if data[0] == "待验证" and kind in ("browser", "live"):
            log += "\n请检查项目 .venv 内的 Playwright 和本机 Edge。"
        return (*data, log[-5000:])
    except subprocess.TimeoutExpired:
        return "失败", 0, 1, 0, "超过 120 秒未完成"
    except OSError as exc:
        return "待验证", 0, 0, 0, f"无法启动 {cmd[0]}，请检查运行环境。{exc}"


def run(source, port):
    jobs = list(plan(port))
    with exclusive(), closing(connect()) as db:
        recover(db)
        db.execute("BEGIN")
        rid = db.execute("INSERT INTO runs(source,port,started,status) VALUES(?,?,?,?)",
                         (source,port,time.time(),"进行中")).lastrowid
        db.executemany("INSERT INTO steps(run,pos,name,status) VALUES(?,?,?,'排队')",
                       [(rid,i,x[0]) for i,x in enumerate(jobs)])
        db.commit()
        print(f"#{rid}  {source}  127.0.0.1:{port}", flush=True)
        states = []
        try:
            for i,(name,kind,cmd) in enumerate(jobs):
                db.execute("UPDATE steps SET status='进行中', started=? WHERE run=? AND pos=?",
                           (time.time(),rid,i))
                if kind == "live" and states[-1] != "通过":
                    outcome = ("待验证",0,0,0,"请先通过共享服务入口与版本检查")
                else:
                    outcome = execute(kind,cmd)
                state,good,bad,skip,detail = outcome
                states.append(state)
                db.execute("""UPDATE steps SET status=?,passed=?,failed=?,skipped=?,detail=?,ended=?
                    WHERE run=? AND pos=?""", (*outcome,time.time(),rid,i))
                print(name,state,good,bad,skip,flush=True)
                if state != "通过":
                    print(detail[-650:],flush=True)
            status = "失败" if "失败" in states else "待验证" if "待验证" in states else "通过"
            db.execute("UPDATE runs SET status=?,ended=? WHERE id=?", (status,time.time(),rid))
            print(f"#{rid} {status}")
            return {"通过":0, "失败":1, "待验证":2}[status]
        finally:
            recover(db)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", choices=CHANNELS + ("手动","未标注"), default="手动")
    p.add_argument("--port", type=int, default=8766, choices=range(1,65536), metavar="PORT")
    args = p.parse_args()
    try:
        sys.exit(run(args.source,args.port))
    except RuntimeError as exc:
        sys.exit(str(exc))
