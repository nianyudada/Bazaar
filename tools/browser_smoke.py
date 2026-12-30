"""Read-only browser smoke checks against a temporary or shared demo."""
import sys
import json
import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import app


class QuietHandler(app.Handler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/map-locations.json":
            points = json.loads((app.ROOT / "map-locations.example.json").read_text(encoding="utf-8"))
            return self.send(200, points)
        return super().do_GET()


@contextmanager
def server(port):
    if port:
        yield port
        return
    with TemporaryDirectory() as tmp:
        app.DB = Path(tmp) / "preview.sqlite3"
        app.init()
        app.migrate_workflow()
        # The isolated database has no verified address evidence by default.
        # Seed one map fixture only in this temporary database.
        point = json.loads((app.ROOT / "map-locations.example.json").read_text(encoding="utf-8"))[0]
        with app.connect() as db:
            venue = db.execute("SELECT id FROM venues LIMIT 1").fetchone()
            if venue:
                db.execute("UPDATE venues SET name=? WHERE id=?", (point["name"], venue["id"]))
                db.execute("""INSERT OR REPLACE INTO region_verifications
                    (entity,entity_id,field,value) VALUES ('venue',?,'estate_address',?)""",
                    (venue["id"], point["address"]))
        with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                yield http.server_port
            finally:
                http.shutdown()
                thread.join()


def check(browser, port):
    base = f"http://127.0.0.1:{port}"
    ctx = browser.new_context(viewport={"width": 1366, "height": 850})
    ctx.set_default_timeout(8000)
    def readonly(route):
        req = route.request
        if req.method == "GET" and req.url.startswith(base + "/"):
            route.continue_()
        else:
            route.abort()
    ctx.route("**/*", readonly)
    errors = []
    ctx.on("weberror", lambda event: errors.append(type(event.error).__name__))
    admin = ctx.new_page()
    admin.goto(base)
    admin.locator("a.switch").first.wait_for()
    admin.locator("#community-overview-map.leaflet-container").wait_for()
    admin.wait_for_function("""() => document.querySelector('#community-map-status')
        ?.textContent.includes('已定位')""")
    markers = admin.locator("#community-overview-map .community-map-icon").count()
    print("看板本地地图标记", markers, flush=True)
    if markers < 1:
        raise ValueError("看板没有可定位的小区，请检查本地坐标")
    panel = admin.locator("#community-overview-map")
    filters = admin.locator("#estate-filters button")
    assert filters.count() == 5
    for button in filters.all()[1:] + [filters.first]:
        button.click()
        assert admin.locator(".estate-row").count() == int(button.inner_text().split()[-1])
        assert panel.locator(".community-map-icon").count() == admin.locator("[data-locate]").count()
    assert panel.locator(".community-map-icon").count() == markers
    admin.locator("[data-locate]").first.click()
    panel.locator(".leaflet-tooltip").first.wait_for()
    panel.scroll_into_view_if_needed()
    admin.wait_for_function("document.querySelector('#community-overview-map').offsetHeight > 300")
    panel.hover(position={"x": 90, "y": 110})
    panel.locator('img[src$="z=15"]').first.wait_for(state="attached")
    admin.mouse.wheel(0, 320)
    admin.wait_for_function("""() => {
        const tiles = [...document.querySelectorAll('#community-overview-map .leaflet-tile-container img')];
        return tiles.length && tiles.every(i => /z=1[0-4]$/.test(i.src))
    }""")
    pos = panel.bounding_box()
    before = panel.locator(".leaflet-map-pane").evaluate("el => el.style.transform")
    admin.mouse.down()
    admin.mouse.move(pos["x"]+170, pos["y"]+150, steps=12)
    admin.mouse.up()
    admin.wait_for_function("""before => document.querySelector('#community-overview-map .leaflet-map-pane')
        .style.transform !== before""", arg=before)
    for i, expected in enumerate(("有待审核报名的活动", "有待核销或处理报名的活动", "")):
        row = admin.locator("button.queueitem").nth(i)
        if i == 0:
            row.locator("b").click()
        elif i == 1:
            row.hover(position={"x": 6, "y": 12})
            assert row.evaluate("el => getComputedStyle(el).backgroundColor !== 'rgba(0, 0, 0, 0)'")
            row.click(position={"x": 6, "y": 12})
        else:
            row.press("Enter")
        assert admin.locator(".nav.active").inner_text().strip() == "活动管理"
        if expected:
            admin.get_by_text(expected, exact=False).first.wait_for()
        admin.locator(".nav").first.click()
    for path in ("/merchant", "/user-preview", "/operator-preview"):
        print("检查后台入口", path, flush=True)
        with ctx.expect_page() as opened:
            admin.locator(f'a.switch[href="{path}"]').click()
        page = opened.value
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_url(base + path + "*")
        page.wait_for_function("""() => {
            const text = document.querySelector('#content')?.innerText || '';
            return text.trim().length > 5 && !/正在加载|重新加载|加载失败|无法连接/.test(text)
                && performance.getEntriesByType('resource').some(r => r.name.endsWith('/api/state'));
        }""")
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
            raise ValueError(path + " 移动端出现横向溢出")
        page.close()
    if errors:
        raise ValueError(f"页面脚本异常 {errors}")
    print("后台及三个入口均已加载并渲染，手机宽度 390px")


if __name__ == "__main__":
    try:
        from playwright.sync_api import sync_playwright, Error
    except ImportError:
        sys.exit(3)
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="msedge", headless=True)
        except Error as exc:
            print(str(exc).splitlines()[0])
            sys.exit(3)
        try:
            with server(int(sys.argv[1])) as port:
                check(browser, port)
        finally:
            browser.close()
