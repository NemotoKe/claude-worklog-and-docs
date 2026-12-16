"""Run the installer and simulated Claude Code events in isolated directories."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "claude_setup.py"
GOAL = "注文の二重登録を防ぐ"


class WorklogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.conf = base / "user's folder" / "設定" / ".claude"
        self.config = self.conf / "settings.json"
        self.logs = self.conf / "worklog"
        self.project = base / "java-project"
        self.other = base / "web-project"
        for directory in (self.project / ".git", self.project / "src", self.other / ".git"):
            directory.mkdir(parents=True)

        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.conf), CLAUDE_WORKLOG_NO_OPEN="1")
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        self.env.pop("CLAUDE_SESSION_ID", None)
        self.env.pop("CLAUDE_SKILL_DIR", None)
        self.conf.mkdir(parents=True)
        self.original_hook = {"hooks": [{"type": "command", "command": "echo ok"}]}
        self.original = {
            "language": "日本語",
            "permissions": {"allow": ["Read"]},
            "hooks": {"Stop": [self.original_hook], "SessionStart": [self.original_hook]},
        }
        self.original_bytes = json.dumps(self.original).encode()
        self.config.write_bytes(self.original_bytes)
        self.setup_command("install")
        self.hooks = json.loads(self.config.read_bytes())["hooks"]

    def execute(self, command, folder=None, *, stdin=None, ok=True):
        result = subprocess.run(
            command, cwd=folder or self.project, env=self.env, input=stdin,
            shell=isinstance(command, str), text=True, encoding="utf-8",
            capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode == 0, ok, (command, result.stdout, result.stderr))
        return result.stdout

    def setup_command(self, mode, folder=None, ok=True):
        return self.execute([sys.executable, "-I", str(SETUP), mode], folder, ok=ok)

    def fire(self, event, sid="alpha", folder=None, **kwargs):
        command = self.hooks[event][-1]["hooks"][0]["command"]
        payload = dict(
            hook_event_name=event, session_id=sid, cwd=str(folder or self.project), **kwargs
        )
        out = self.execute(command, folder, stdin=json.dumps(payload))
        response = json.loads(out) if out else {}
        self.assertNotIn("systemMessage", response)
        return response

    def task(self, tool, args=None, reply=None, uid="", **kwargs):
        return self.fire(
            "PostToolUse", tool_name=tool, tool_input=args or {},
            tool_response=reply or {}, tool_use_id=uid, **kwargs,
        )

    def stop(self, message, again=False, **kwargs):
        return self.fire(
            "Stop", last_assistant_message=message, stop_hook_active=again, **kwargs
        )

    def where(self, session="alpha"):
        skill = self.conf / "skills" / "where"
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        command = re.search(r"!`([^`]+)`", text)[1]
        command = command.replace("${CLAUDE_SKILL_DIR}", str(skill))
        command = command.replace("${CLAUDE_SESSION_ID}", session)
        return self.execute(command), command

    def chart_path(self):
        return Path(re.search(r"図のパス (.*)", self.setup_command("map"))[1])

    def page_path(self, session="alpha"):
        return Path(re.search(r"HTMLのパス (.*)", self.where(session)[0])[1])

    def test_first_report_without_tools(self):
        self.stop(f"**{GOAL}｜完了** 設計の確認が終わりました。")
        self.assertIn("設計の確認", self.page_path().read_text(encoding="utf-8"))

    def test_local_html_and_plain_terminal(self):
        self.task("Read")
        self.stop(f"**{GOAL}｜調査中** 原因を特定しました。\n**判断** DB側で対処します。\n**次** 修正します。")
        self.task("Edit")
        self.stop(f"**{GOAL}｜検証中** 修正しました。\n**未確認** 同時送信\n**次** 2タブで試します。")
        history = next(self.logs.rglob("HISTORY.md"))
        with history.open("a", encoding="utf-8") as stream:
            stream.write("<script>alert(1)</script>\n")
        output = self.where()[0]
        self.assertNotIn("**", output)
        self.assertNotIn("DB側", output)
        self.assertIn("2タブ", output)
        page = self.page_path()
        self.assertEqual(page, history.parent / "where.html")
        self.assertIn(str(page), self.setup_command("html"))
        body = page.read_text(encoding="utf-8")
        self.assertEqual(body.count("<details>"), 2)
        self.assertNotIn("<script", body)
        for value in ("&lt;script&gt;", "DB側", "未確認", "同時送信", "2タブ", "調査中", "検証中"):
            self.assertIn(value, body)
        self.assertIn("前回の作業記録", self.page_path("new").read_text(encoding="utf-8"))
        self.task("Write")
        self.stop(f"**{GOAL}｜完了** 試験が完了しました。")
        self.assertNotIn("次の一手", self.page_path().read_text(encoding="utf-8"))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop launcher")
    def test_open_and_fallback(self):
        self.task("Read")
        self.stop(f"**{GOAL}｜完了** 確認しました。")
        self.env.pop("CLAUDE_WORKLOG_NO_OPEN")
        self.env.pop("WSL_DISTRO_NAME", None)
        if "microsoft" in os.uname().release.lower():
            self.skipTest("WSL uses the Windows launcher")
        self.env.update(PATH=str(self.project) + os.pathsep + os.environ["PATH"], DISPLAY=":99")
        launcher = self.project / "xdg-open"
        launcher.write_text('#!/bin/sh\necho "$1" > opened\n', encoding="utf-8")
        launcher.chmod(0o700)
        page = self.page_path()
        self.assertEqual((self.project / "opened").read_text().strip(), str(page))
        launcher.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.assertIn("ブラウザで", self.where()[0])

    def test_read_only_worklog(self):
        self.task("Edit")
        self.stop(f"**{GOAL}｜完了** 登録件数を確認しました。")
        state = next(self.logs.rglob("state.json"))
        session = state.parent
        project = session.parent
        lock = project / ".lock"
        temp = self.project / "tmp"
        temp.mkdir()
        self.env["TMPDIR"] = str(temp)
        chart = self.chart_path()
        self.assertEqual(chart, session / "where.svg")
        expected = chart.read_bytes()
        chart.unlink()
        before = {p: p.read_bytes() for p in self.logs.rglob("*") if p.is_file()}
        for path in (lock, session, project):
            self.addCleanup(path.chmod, path.stat().st_mode & 0o777)
            path.chmod(0o555 if path.is_dir() else 0o444)
        if os.access(session, os.W_OK):
            self.skipTest("Current user can bypass read-only directory permissions")

        self.assertIn(GOAL, self.setup_command("status"))
        self.assertIn(GOAL, self.setup_command("history"))
        fallback = self.chart_path()
        self.assertEqual(fallback, temp / f"where-{project.name}-{session.name}.svg")
        self.assertEqual(fallback.read_bytes(), expected)
        self.assertEqual(fallback.stat().st_mode & 0o077, 0)
        page = self.page_path()
        self.assertEqual(page, fallback.with_suffix(".html"))
        self.assertIn(GOAL, page.read_text(encoding="utf-8"))
        self.assertEqual(page.stat().st_mode & 0o077, 0)
        self.assertEqual(before, {p: p.read_bytes() for p in self.logs.rglob("*") if p.is_file()})

    def test_missing_lock_is_not_created_by_readers(self):
        self.task("Read")
        self.stop(f"**{GOAL}｜完了** 登録件数を確認しました。")
        lock = next(self.logs.rglob(".lock"))
        lock.unlink()
        self.assertIn(GOAL, self.setup_command("status"))
        self.assertIn(GOAL, self.setup_command("history"))
        self.assertTrue(self.chart_path().is_file())
        self.assertFalse(lock.exists())
        self.task("Edit")
        self.assertTrue(lock.is_file())

    def test_setup_preserves_existing_settings_and_edits(self):
        self.setup_command("check")
        installed = self.config.read_bytes()
        self.assertEqual(self.hooks["Stop"][0], self.original_hook)
        self.setup_command("install")
        self.assertEqual(self.config.read_bytes(), installed)
        backups = list((self.conf / "worklog-backups").glob("*.json"))
        self.assertEqual([p.read_bytes() for p in backups], [self.original_bytes])

        self.task("Edit")
        self.stop("**変更｜完了** 動作を確認しました。")
        chart = self.chart_path()
        rule = self.conf / "rules" / "claude-work-replies.md"
        rule.write_text("利用者が編集済み", encoding="utf-8")
        self.setup_command("install", ok=False)
        self.setup_command("check", ok=False)
        self.setup_command("uninstall")
        self.assertEqual(json.loads(self.config.read_bytes()), self.original)
        self.assertEqual(rule.read_text(encoding="utf-8"), "利用者が編集済み")
        self.assertTrue(chart.is_file())
        self.assertFalse((self.conf / "hooks" / "claude_work.py").exists())

        for invalid in ("notjson", '{"hooks": {}, "hooks": {}}', '{"disableAllHooks": true}'):
            self.config.write_text(invalid, encoding="utf-8")
            self.setup_command("install", ok=False)
            self.assertEqual(self.config.read_text(encoding="utf-8"), invalid)

    def test_simple_reply_and_resume(self):
        self.assertIn("まだ", self.setup_command("map"))
        self.assertFalse(self.fire("SessionStart"))
        self.assertFalse(self.stop("短い質問への答えです。"))
        self.assertIn("まだ", self.where()[0])
        self.task("Edit", uid="e1")
        self.task("Edit", uid="e1")
        self.assertIn("編集1回", self.setup_command("status", self.project / "src"))
        self.assertEqual(self.stop("直しました。")["decision"], "block")
        self.assertFalse(self.stop(
            f"**{GOAL}｜調査中** 同じ注文が2件登録されました。\n**次** 発行処理を確認します。",
            again=True,
        ))
        for source in ("compact", "resume"):
            self.assertIn(GOAL, str(self.fire("SessionStart", source=source)))
        self.assertIn("別セッション", str(self.fire("SessionStart", sid="new")))
        self.assertFalse(self.fire("SessionStart", folder=self.other))
        self.assertIn("まだ", self.setup_command("map", self.other))
        self.task("Edit", sid="beta")
        self.stop("**別の課題｜完了** 文言を修正し、表示を確認しました。", sid="beta")
        self.assertNotIn("別の課題", self.where()[0])
        self.assertIn("別の課題", self.where("beta")[0])
        self.assertIn("別セッション", self.where("new")[0])

    def test_history_and_map(self):
        self.task("TaskCreate", {"subject": GOAL + "｜一意制約を追加する"}, {"task": {"id": "1"}})
        self.task("TaskUpdate", {"taskId": "1", "status": "in_progress"})
        self.assertIn("一意制約を追加する", self.setup_command("status"))
        self.task("TaskUpdate", {"taskId": "1", "status": "completed"})
        self.assertFalse(self.stop(
            f"**{GOAL}｜実装済み** 注文キーに一意制約を追加しました。\n"
            "**判断** タブが異なるため、DB側で重複を防ぎます。\n**次** 連続送信を試します。"
        ))
        self.task("Bash")
        self.assertFalse(self.stop(
            f"**{GOAL}｜検証中** 同じ注文を2回続けて送り、登録は1件でした。\n"
            "**未確認** 同じ注文が同時に届いた場合の登録件数\n**次** 2つのタブから同時に注文を送ります。"
        ))
        history = self.setup_command("history")
        self.assertEqual(history.count("## "), 2)
        self.assertIn("DB側", history)
        chart = self.chart_path().read_text(encoding="utf-8")
        ElementTree.fromstring(chart)
        for label in ("実装済み", "現在地", "同時に", "次の一手"):
            self.assertIn(label, chart)

        # Asking for a map should not change the work it describes.
        self.task("Skill", {"skill": "where"})
        self.task("Bash", {"command": self.where()[1]})
        self.assertFalse(self.stop("進捗です。"))
        self.assertEqual(history, self.setup_command("history"))

    def test_failure_and_interruption(self):
        self.task("Bash")
        self.assertEqual(self.stop("実装しました。")["decision"], "block")
        self.assertFalse(self.stop("報告を追加できません。", again=True))
        self.assertIn("要点の記載なし", self.setup_command("status"))
        for event in ("Interrupt", "SessionEnd", "StopFailure"):
            self.task("Write")
            self.assertFalse(self.fire(event))
            self.assertIn("未確認", self.setup_command("status"))
        self.task("Write")
        self.assertFalse(self.stop('{"ok":true}'))
        self.fire("PostToolUseFailure", tool_name="Bash", error="private_err")
        self.assertIn("コマンド失敗", self.setup_command("status"))

    def test_omits_raw_arguments_results_and_sensitive_text(self):
        self.task("Read", {"file_path": "private_filename"}, reply="private_response")
        self.task("Bash", {"command": "echo test_argument", "description": "private_label"})
        self.assertFalse(self.stop("**注文テスト｜完了** password=TEST_ONLY のログを修正しました。"))
        self.chart_path()
        content = "".join(
            p.read_text(encoding="utf-8") for p in self.logs.rglob("*") if p.is_file()
        )
        for value in ("private_filename", "private_response", "test_argument", "private_label", "TEST_ONLY"):
            self.assertNotIn(value, content)

    def test_parallel_events_and_long_labels(self):
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda i: self.task("Read", uid=str(i)), range(18)))
        self.assertIn("参照18回", self.setup_command("status"))
        self.stop("**注文テスト｜完了** 重複時の最初の注文番号を確認しました。")
        self.assertNotIn("次の一手", self.chart_path().read_text(encoding="utf-8"))
        self.task("Write")
        self.assertFalse(self.stop(
            "**" + "仮" * 63 + "｜" + "検" * 17 + "** " + "長" * 200 +
            "\n**未確認** " + "状" * 160 + "\n**次** " + "次" * 160
        ))
        ElementTree.parse(self.chart_path())


if __name__ == "__main__":
    unittest.main(verbosity=2)
