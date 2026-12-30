import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from argparse import Namespace
from tools import local_ai
from tools.ai_monitor import snapshot

LOCAL = {"details": {"parameter_size": "3B"}}


class LocalAiTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(local_ai, "HISTORY", Path(folder.name) / "calls.sqlite3"))
        self.enterContext(redirect_stdout(StringIO()))
        self.args = Namespace(task="summary", source="Codex", model="qwen2.5:3b")

    def test_monitor_lifecycle_and_privacy(self):
        def reply(path, payload):
            if path == "/api/show":
                self.assertEqual(snapshot()[1]["1"][5], "预检中")
                self.assertEqual(payload, {"model": self.args.model})
                return LOCAL
            self.assertEqual(snapshot()[1]["1"][5], "请求中")
            return {"message": {"content": "private-reply"}, "done": True,
                    "prompt_eval_count": 42, "eval_count": 8}
        with patch.object(local_ai, "request", reply):
            local_ai.chat(self.args, {"content": "private-prompt"})
        self.assertEqual(snapshot()[1]["1"][5::2], ("完成", 42))
        self.assertEqual(snapshot()[1]["1"][-1], 8)
        self.assertNotIn(b"private-", local_ai.HISTORY.read_bytes())

    def test_monitor_unsuccessful_calls(self):
        for index, (error, state) in enumerate([(TimeoutError, "推理超时"), (OSError, "推理连接失败"),
                                                 (KeyboardInterrupt, "中断")], 1):
            with patch.object(local_ai, "request", side_effect=[LOCAL,error]), self.assertRaises(error):
                local_ai.chat(self.args, {})
            self.assertEqual(snapshot()[1][str(index)][5], state)
        self.assertEqual(snapshot()[0], (3, 0, 3))

    @patch.object(local_ai, "request")
    def test_precheck_failure_and_single_retry(self, request):
        request.side_effect = [TimeoutError, LOCAL, {"message":{"content":"ok"}, "done":True}]
        self.args.files = ["docs/business-rules.md:1-1"]
        self.args.focus = "private-focus"
        with self.assertRaises(TimeoutError):
            local_ai.run(self.args)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(snapshot()[1]["1"][5], "预检超时")
        self.args.retry_of = 1
        local_ai.run(self.args)
        self.assertEqual(request.call_args.args[1]["keep_alive"], "30m")
        self.assertIn("重试 #1", snapshot()[1]["2"][3])
        self.assertEqual(snapshot()[0], (2,1,1))
        with self.assertRaises(ValueError):
            local_ai.run(self.args)
        self.assertEqual(request.call_count, 3)
        self.assertNotIn(b"private-focus", local_ai.HISTORY.read_bytes())

    @patch.object(local_ai, "request", side_effect=ConnectionRefusedError)
    def test_precheck_connection_failure(self, request):
        with self.assertRaises(ConnectionRefusedError):
            local_ai.chat(self.args, {})
        self.assertEqual(snapshot()[1]["1"][5], "预检连接失败")
        self.args.source = "2-管理系统"
        self.args.retry_of = 1
        with self.assertRaises(ValueError):
            local_ai.chat(self.args, {})
        self.assertEqual(request.call_count, 1)

    @patch.object(local_ai.http.client, "HTTPConnection")
    def test_timeouts(self, conn):
        conn.return_value.request.side_effect = TimeoutError
        for path, timeout in [("/api/show",15),("/api/chat",180)]:
            with self.assertRaises(TimeoutError):
                local_ai.request(path)
            conn.assert_called_with("127.0.0.1",11434,timeout=timeout)

    @patch.object(local_ai, "request")
    def test_seven_sources_round_trip(self, request):
        request.side_effect = lambda path, data: LOCAL if path == "/api/show" else {"message": {"content": "ok"}, "done": True}
        channels = ("0-需求管理", "1-项目管理", "2-管理系统", "3-小程序-商家",
                    "4-小程序-用户", "5-小程序-运营", "6-UI")
        for source in channels:
            self.assertIn(source, local_ai.SOURCES)
            self.args.source = source
            local_ai.chat(self.args, {})
        self.assertEqual([row[2] for row in snapshot()[1].values()], list(reversed(channels)))

    def test_selected_lines_only(self):
        result = local_ai.excerpt("docs/business-rules.md:1-1")
        self.assertEqual(len(result.splitlines()), 2)

    def test_disallowed_inputs(self):
        for path in ("../outside.md", ".env", "local-demo.sqlite3", "app.py:0-2"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                local_ai.excerpt(path)

    @patch.object(local_ai, "request")
    def test_remote_model_never_receives_prompt(self, request):
        request.return_value = {"remote_host": "remote", "details": {"parameter_size": "3B"}}
        with self.assertRaises(ValueError):
            local_ai.run(Namespace(task="tests", files=["docs/business-rules.md:1-1"],
                                   model="qwen2.5:3b", source="Codex", focus=""))
        request.assert_called_once_with("/api/show", {"model":"qwen2.5:3b"})
        self.assertEqual(snapshot()[1]["1"][5], "本地权重未确认")
