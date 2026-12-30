"""Desktop viewer for the project Ollama CLI. No web server or model required."""
import sqlite3
import time
import tkinter as tk
from contextlib import closing
from tkinter import ttk

from tools.local_ai import history, PRECHECK_TIMEOUT, CHAT_TIMEOUT

STALE_AFTER = PRECHECK_TIMEOUT + CHAT_TIMEOUT + 15

LABELS = {"review": "代码审查", "tests": "测试草稿", "summary": "文档摘要"}


def snapshot():
    now = time.time()
    midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    with closing(history()) as db, db:
        db.execute("BEGIN")
        stats = db.execute("""SELECT count(*), count(CASE WHEN state='完成' THEN 1 END),
            count(CASE WHEN state!='完成' AND elapsed IS NOT NULL THEN 1 END)
            FROM calls WHERE started>=?""", (midnight,)).fetchone()
        rows = db.execute("""SELECT calls.*, retries.original FROM calls
            LEFT JOIN retries ON retries.call_id=calls.id ORDER BY
            (elapsed IS NULL AND started>=?) DESC, id DESC LIMIT 200""", (now-STALE_AFTER,)).fetchall()
    items = {}
    for r in rows:
        age = max(0, now-r["started"])
        state, duration = r["state"], r["elapsed"]
        if duration is None:
            state = state if age < STALE_AFTER else "状态未知"
            duration = age if age < STALE_AFTER else None
        items[str(r["id"])] = (
            "#"+str(r["id"]), time.strftime("%m-%d %H:%M:%S", time.localtime(r["started"])),
            r["source"], LABELS[r["task"]] + (f' · 重试 #{r["original"]}' if r["original"] else ""), r["model"], state,
            "—" if duration is None else f"{duration:.1f} 秒",
            *(n if n is not None else "—" for n in (r["input_tokens"], r["output_tokens"])))
    return tuple(stats), items


def panel(root):
    root.title("Bazaar  ·  Ollama 调用监控")
    root.configure(bg="#f3f6fa")
    root.minsize(960, 400)
    font = "Microsoft YaHei UI"
    def label(parent, text, size, fg, bg, weight="normal"):
        return tk.Label(parent, text=text, font=(font, size, weight), fg=fg, bg=bg)
    navy = "#122a43"
    top = tk.Frame(root, bg=navy, padx=22, pady=16)
    top.pack(fill="x")
    label(top, "Ollama  /  本地调用记录", 15, "white", navy, "bold").pack(side="left")
    live = label(top, "", 10, "#77ead5", navy)
    live.pack(side="right")
    totals = label(root, "", 11, navy, "#f3f6fa", "bold")
    totals.pack(anchor="w", padx=20, pady=14)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Treeview", rowheight=34, font=(font, 10), foreground=navy, borderwidth=0)
    style.configure("Treeview.Heading", font=(font, 10, "bold"), background="#e3ebf4", padding=7)
    frame = tk.Frame(root)
    frame.pack(fill="both", expand=True, padx=20)
    headers = ("编号", "开始时间", "来源标签", "任务", "模型", "状态", "耗时", "输入 Token", "输出 Token")
    table = ttk.Treeview(frame, columns=headers, show="headings", height=12)
    for name, width in zip(headers, (60, 135, 165, 175, 145, 145, 90, 105, 105)):
        table.heading(name, text=name)
        table.column(name, width=width, minwidth=145 if name in ("来源标签","任务","状态") else 50, anchor="center")
    bar = ttk.Scrollbar(frame, command=table.yview)
    table.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)
    for tag, color, bg in (("完成", "#066553", "#f1fbf8"), ("请求中", "#175ac4", "#e5efff"),
                           ("异常", "#a34621", "#fff4eb")):
        table.tag_configure(tag, foreground=color, background=bg)
    label(root, "本项目最近 200 次分析尝试，含预检失败及重试  ·  来源由调用方标注  ·  — 表示暂无数据",
          9, "#52637a", "#f3f6fa").pack(anchor="w", padx=20, pady=12)
    previous = {}
    def refresh():
        nonlocal previous
        try:
            (count, done, failed), items = snapshot()
            live.config(text="●  每秒刷新   " + time.strftime("%H:%M:%S"))
            totals.config(text=f"今日尝试   {count}       完成   {done}       异常结束   {failed}" if items
                          else "暂无记录，等待本项目发起 Ollama 请求")
            for key in previous.keys() - items.keys():
                table.delete(key)
            for pos, (key, values) in enumerate(items.items()):
                tag = "请求中" if values[5] == "预检中" else values[5] if values[5] in ("完成", "请求中") else "异常"
                if key not in previous:
                    table.insert("", pos, iid=key, values=values, tags=(tag,))
                elif previous[key] != values:
                    table.item(key, values=values, tags=(tag,))
                if table.index(key) != pos:
                    table.move(key, "", pos)
            previous = items
        except sqlite3.Error:
            live.config(text="记录暂不可读，正在重试")
        root.after(1000, refresh)
    refresh()


if __name__ == "__main__":
    window = tk.Tk()
    panel(window)
    window.mainloop()
