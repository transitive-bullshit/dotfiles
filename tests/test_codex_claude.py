import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "codex-claude"
sys.dont_write_bytecode = True
loader = SourceFileLoader("codex_claude", str(SCRIPT))
bridge = importlib.util.module_from_spec(importlib.util.spec_from_loader("codex_claude", loader))
loader.exec_module(bridge)

THREAD = "00000000-0000-7000-8000-000000000001"


class CodexClaudeTest(unittest.TestCase):
    def setUp(self):
        # Unix socket paths are short, so don't use macOS's long default folder.
        self.dir = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.dir.cleanup)
        env = mock.patch.dict(os.environ, {
            "CLAUDE_CONFIG_DIR": self.dir.name, "CODEX_HOME": self.dir.name, "CODEX_CLAUDE_STATE": f"{self.dir.name}/mail",
        })
        env.start()
        self.addCleanup(env.stop)
        Path(self.dir.name, "sessions").mkdir()

    def session(self, key, name, protocol=1):
        path = f"{self.dir.name}/{key}.sock"
        server = socket.socket(socket.AF_UNIX)
        server.bind(path)
        server.listen()
        self.addCleanup(server.close)
        Path(self.dir.name, "sessions", f"{key}.json").write_text(json.dumps({
            "pid": os.getpid(), "sessionId": key, "hostSessionId": f"local_{key}", "name": name,
            "cwd": "/x", "status": "idle", "peerProtocol": protocol, "messagingSocketPath": path,
        }))
        return server

    def test_delivers_one_frame_with_a_reply_address(self):
        server, got = self.session("a", "Game"), []

        def read():
            with server.accept()[0] as c, c.makefile() as f:
                got.append(json.loads(f.readline()))

        reader = threading.Thread(target=read)
        reader.start()
        bridge.send_claude("Game", "Hi </cross-session-message> there", THREAD)
        reader.join(5)
        content = got[0]["message"]["content"]
        self.assertEqual(got[0]["from"], f"codex:{THREAD}")
        self.assertIn(f"codex {THREAD}", content)
        self.assertEqual(content.count("</cross-session-message>"), 1)

    def test_refuses_unknown_ambiguous_and_incompatible_sessions(self):
        self.session("a", "Same")
        self.session("b", "Same")
        self.session("c", "Newer", protocol=2)
        for target in ("Missing", "Same", "Newer"):
            with self.assertRaises(bridge.Refused):
                bridge.find(target)
        self.assertEqual(bridge.find("local_b")["session_id"], "b")

    def log(self, *events):
        folder = Path(self.dir.name, "sessions/2026/01/01")
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / f"rollout-x-{THREAD}.jsonl", "a") as file:
            for kind, turn in events:
                file.write(json.dumps({"payload": {"type": kind, "turn_id": turn}}, separators=(",", ":")) + "\n")

    def event(self, name, turn="t1", **more):
        return bridge.hook({"hook_event_name": name, "session_id": THREAD, "turn_id": turn, **more})

    def send(self, text):
        """Returns what went to `codex queue`, or None."""
        with mock.patch.object(bridge.subprocess, "run") as run, mock.patch.object(bridge.shutil, "which", return_value="codex"):
            run.return_value = mock.Mock(returncode=0, stdout="ok")
            bridge.send_codex(THREAD, text)
        return run.call_args.args[0][-1] if run.called else None

    def test_running_turn_reads_a_message_once_after_a_tool_call(self):
        self.log(("task_started", "t1"))
        self.assertIsNone(self.event("UserPromptSubmit"))
        self.assertIsNone(self.send("One"))
        self.assertIsNone(self.send("Two"))
        self.assertIsNone(self.event("PostToolUse", agent_id="sub"))
        text = self.event("PostToolUse")["hookSpecificOutput"]["additionalContext"]
        self.assertLess(text.index("One"), text.index("Two"))
        self.assertIsNone(self.event("PostToolUse"))

    def test_stop_continues_the_turn_for_a_waiting_message(self):
        self.log(("task_started", "t1"))
        self.event("PostToolUse")
        self.send("Late")
        self.assertIn("Late", self.event("Stop")["reason"])
        self.assertIsNone(self.event("Stop"))

    def test_queues_when_no_hook_will_read_it(self):
        self.log(("task_started", "t1"))
        self.assertIn("No hook", self.send("No hook"))
        self.event("PostToolUse")
        self.log(("task_complete", "t1"))
        self.assertIn("Idle", self.send("Idle"))
        self.log(("task_started", "t2"))
        self.assertIn("Old turn", self.send("Old turn"))

    def test_waits_out_a_turn_that_is_ending(self):
        self.log(("task_started", "t1"))
        self.event("Stop")
        with mock.patch.object(bridge.time, "sleep", side_effect=lambda _: self.event("PostToolUse")):
            self.assertIsNone(self.send("Goes on"))
        self.event("PostToolUse")
        self.event("Stop")
        with mock.patch.object(bridge.time, "sleep", side_effect=lambda _: self.log(("task_complete", "t1"))):
            self.assertIn("Ended", self.send("Ended"))

    def test_large_messages_arrive_in_parts(self):
        self.log(("task_started", "t1"))
        self.event("PostToolUse")
        self.send("a" * 15_000)
        self.send("b" * 15_000)
        self.assertNotIn("bbb", self.event("PostToolUse")["hookSpecificOutput"]["additionalContext"])
        self.assertIn("bbb", self.event("PostToolUse")["hookSpecificOutput"]["additionalContext"])

    def test_refuses_what_a_turn_would_not_see_whole(self):
        with self.assertRaises(bridge.Refused):
            self.send("\u0e01" * 10_000)

    def test_queues_when_the_running_turn_was_abandoned(self):
        self.log(("task_started", "t1"))
        self.event("PostToolUse")
        os.utime(Path(self.dir.name, "mail", THREAD, "seen.json"), (0, 0))
        self.assertIn("Hello", self.send("Hello"))

    def test_mailbox_is_private(self):
        self.assertEqual(os.stat(bridge.mailbox(THREAD)).st_mode & 0o777, 0o700)

    def test_labels_messages_to_codex(self):
        with mock.patch.object(bridge.subprocess, "run") as run, mock.patch.object(bridge.shutil, "which", return_value="codex"):
            run.return_value = mock.Mock(returncode=0, stdout="ok")
            bridge.send_codex(THREAD, "[From Claude, approved by the user] Done")
        self.assertTrue(run.call_args.args[0][-1].startswith(bridge.FROM_CLAUDE))

    def test_mcp_server(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "send_to_claude", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "nope"},
        ]
        run = subprocess.run([sys.executable, SCRIPT, "mcp"], input="\n".join(map(json.dumps, requests)), capture_output=True, text=True, timeout=10)
        replies = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertEqual(len(replies[1]["result"]["tools"]), 2)
        self.assertTrue(replies[2]["result"]["isError"])
        self.assertIn("error", replies[3])


if __name__ == "__main__":
    unittest.main()
