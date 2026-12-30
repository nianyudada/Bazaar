"""Check the shared local demo instance without changing business data."""
import argparse
import json
import sys
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler


def check(base):
    opener = build_opener(ProxyHandler({}))

    def get(path):
        with opener.open(base + path, timeout=5) as response:
            if response.status != 200:
                raise ValueError(f"{path}: HTTP {response.status}")
            return response.read()

    if b"/app.js" not in get("/"):
        raise ValueError("管理后台未加载 app.js")
    if b"/api/previews" not in get("/app.js"):
        raise ValueError("管理后台未使用统一入口清单")
    status = json.loads(get("/api/previews"))
    if not status["backendCurrent"]:
        raise ValueError("运行中的 Python 版本已过期，请重启共享服务")
    if not get("/api/state"):
        raise ValueError("业务数据未返回")
    links = status["links"]
    if {item["path"] for item in links} != {"/merchant", "/user-preview", "/operator-preview"}:
        raise ValueError("三个模拟入口清单不完整")
    for item in links:
        if not item["ready"]:
            raise ValueError(f'{item["label"]} 缺少资源 {item["missing"]}')
        for path in [item["path"], *item["assets"]]:
            if not get(path):
                raise ValueError(f"{path} 返回空内容")
        print(f'通过 {item["label"]} {item["path"]}')
    print(f'通过 共享服务版本 {status["runningVersion"]}，地址 {base}/')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="检查本地演示服务及三个模拟入口")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    try:
        check(f"http://127.0.0.1:{args.port}")
    except (URLError, OSError, ValueError, KeyError) as error:
        print(f"检查失败：{error}", file=sys.stderr)
        print("请确认启动窗口仍在运行，并使用窗口显示的端口。", file=sys.stderr)
        sys.exit(1)
