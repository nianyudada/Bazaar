"""Desktop history and controls for Bazaar local regression."""
import sqlite3
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox

from tools import regression as reg

BG, INK, MUTED = "#eff3f7", "#152f49", "#50657a"
COLORS = {"通过":"#087353", "失败":"#b72b39", "进行中":"#1459b1",
          "待验证":"#995516", "中断":"#995516", "排队":MUTED}


def duration(row):
    if not row["started"]:
        return "—"
    return f'{max(0, (row["ended"] or time.time())-row["started"]):.1f} 秒'


class Monitor:
    def __init__(self, root):
        self.root = root
        self.db = reg.connect()
        self.child = None
        self.previous_id = 0
        self.last = None
        self.follow = True
        root.title("Bazaar  /  本地测试中心")
        root.geometry("1080x790")
        root.minsize(890, 590)
        root.configure(bg=BG)
        font = "Microsoft YaHei UI"
        root.option_add("*Font", (font,10))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=29, font=(font,10), borderwidth=0)
        style.configure("Treeview.Heading", padding=6, background="#e1eaf3", font=(font,10,"bold"))
        style.configure("TCombobox", padding=5)
        style.configure("Horizontal.TProgressbar",background="#078772",troughcolor="#dce4ed")
        top = tk.Frame(root, bg=INK, padx=20, pady=14)
        top.pack(fill="x")
        tk.Label(top, text="本地测试中心", bg=INK, fg="white", font=(font,16,"bold")).pack(side="left")
        self.start = tk.Button(top, text="运行完整回归", command=self.launch, bg="#97efcf",
                               fg=INK, relief="flat", padx=16, pady=5, cursor="hand2")
        self.start.pack(side="right")
        self.port = tk.Entry(top,width=6,relief="flat",justify="center")
        self.port.insert(0,"8766")
        self.port.pack(side="right",padx=12,ipady=4)
        tk.Label(top,text="共享端口",bg=INK,fg="white").pack(side="right")
        body = tk.Frame(root,bg=BG)
        body.pack(fill="both",expand=True,padx=20,pady=12)
        row = tk.Frame(body,bg=BG)
        row.pack(fill="x")
        tk.Label(row,text="运行记录",bg=BG,fg=MUTED).pack(side="left")
        self.history = ttk.Combobox(row,state="readonly",width=56)
        self.history.pack(side="left",padx=10)
        self.history.bind("<<ComboboxSelected>>",self.choose)
        self.live = tk.Label(row,bg=BG,fg=MUTED)
        self.live.pack(side="right")
        self.summary = tk.Label(body,bg=BG,fg=INK,font=(font,12,"bold"))
        self.summary.pack(anchor="w",pady=10)
        self.progress = ttk.Progressbar(body)
        self.progress.pack(fill="x",pady=(0,10))
        self.detail = tk.Text(body,height=6,bg="white",fg=INK,relief="flat",padx=10,pady=7,
                              wrap="word",font=(font,10),state="disabled")
        self.detail.pack(side="bottom",fill="x")
        tk.Label(body,text="检查详情    点击任意一行查看输出，历史结论仅对应当次运行",
                 bg=BG,fg=MUTED).pack(side="bottom",anchor="w",pady=6)
        headers = ("检查模块","状态","通过","失败","跳过","耗时","与上次相比")
        table = self.table = ttk.Treeview(body,columns=headers,show="headings",selectmode="browse")
        for col,width in zip(headers,(245,96,70,70,70,100,135)):
            table.heading(col,text=col)
            table.column(col,width=width,anchor="center")
        for state,color in COLORS.items():
            table.tag_configure(state,foreground=color)
        bar = ttk.Scrollbar(body,command=table.yview)
        table.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        table.pack(fill="both",expand=True)
        table.bind("<<TreeviewSelect>>",self.show)
        self.rows = {}
        self.refresh()

    def choose(self,event):
        self.follow = self.history.current() == 0
        self.render()

    def show(self,event=None):
        key = self.table.focus()
        if key not in self.rows:
            return
        step = self.rows[key]
        text = step["name"] + "  ·  " + step["status"] + "\n" + (step["detail"] or "暂无额外输出")
        if text != self.detail.get("1.0","end-1c"):
            self.detail.configure(state="normal")
            self.detail.delete("1.0","end")
            self.detail.insert("1.0",text)
            self.detail.see("end")
            self.detail.configure(state="disabled")

    def launch(self):
        try:
            port = int(self.port.get())
            if not 1 <= port <= 65535:
                raise ValueError()
        except ValueError:
            messagebox.showwarning("端口无效","请填写 1 到 65535 的共享服务端口")
            return
        self.follow = True
        self.start.config(state="disabled")
        self.previous_id = self.runs[0]["id"] if self.runs else 0
        try:
            self.child = subprocess.Popen([sys.executable,"-X","utf8","-m","tools.regression",
                "--port",str(port)],cwd=reg.ROOT,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except OSError as exc:
            messagebox.showerror("无法启动",str(exc))

    def refresh(self):
        try:
            finished = self.child and self.child.poll() is not None
            try:
                with reg.exclusive():
                    reg.recover(self.db)
                running = False
            except RuntimeError:
                running = True
            self.start.config(state="disabled" if running or self.child else "normal",
                              text="回归运行中" if running or self.child else "运行完整回归")
            self.live.config(text=("有任务运行中" if running else "每秒刷新") + time.strftime("    %H:%M:%S"))
            self.runs = self.db.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
            if finished:
                self.child = None
                if not self.runs or self.runs[0]["id"] <= self.previous_id:
                    messagebox.showerror("回归未启动","未生成新记录，请检查运行环境或稍后重试。")
            current = self.history.get().split("  ")[0]
            options = [f'#{r["id"]}  {time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(r["started"]))}    {r["source"]}    {r["status"]}    端口 {r["port"]}' for r in self.runs]
            if options:
                index = 0 if self.follow else next((i for i,x in enumerate(options) if x.startswith(current+"  ")),0)
                if tuple(options) != tuple(self.history["values"]):
                    self.history.config(values=options)
                if self.history.get() != options[index]:
                    self.history.current(index)
                self.render()
            else:
                self.summary.config(text="暂无记录，点击右上角运行首次完整回归")
        except sqlite3.Error:
            self.live.config(text="记录暂不可用，正在重试")
        self.root.after(1000,self.refresh)

    def render(self):
        run = self.runs[self.history.current()]
        rid = run["id"]
        if self.last != rid:
            self.table.delete(*self.table.get_children())
            self.last = rid
        previous = dict(self.db.execute("""SELECT name,status FROM steps WHERE run=(
            SELECT max(id) FROM runs WHERE id<? AND port=?)""",(rid,run["port"])))
        rows = self.rows = {str(r["pos"]):r for r in self.db.execute(
            "SELECT * FROM steps WHERE run=? ORDER BY pos",(rid,))}
        count = sum(r["ended"] is not None for r in rows.values())
        good,bad,pending = [sum(r[k] for r in rows.values()) for k in ("passed","failed","skipped")]
        waiting = sum(r["status"]=="待验证" for r in rows.values())
        self.summary.config(fg=COLORS[run["status"]],text=(
            f'{run["status"]}     {count}/{len(rows)} 组     通过 {good}    失败 {bad}    跳过 {pending}    待验证 {waiting} 组     {duration(run)}'))
        self.progress.config(value=count,maximum=max(1,len(rows)))
        for key,r in rows.items():
            old = previous.get(r["name"])
            state = r["status"]
            diff = "—"
            if old and r["ended"] and old != state:
                diff = old + " → " + state
            values = (r["name"],state,r["passed"],r["failed"],r["skipped"],duration(r),diff)
            if self.table.exists(key):
                self.table.item(key,values=values,tags=(state,))
            else:
                self.table.insert("","end",iid=key,values=values,tags=(state,))
        if not self.table.focus() and rows:
            key = next((k for k,r in rows.items() if r["status"] in ("失败","待验证","进行中")),"0")
            self.table.focus(key)
            self.table.selection_set(key)
            self.table.see(key)
        self.show()


if __name__ == "__main__":
    window = tk.Tk()
    monitor = Monitor(window)
    window.mainloop()
    monitor.db.close()
