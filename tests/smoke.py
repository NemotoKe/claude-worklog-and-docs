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
        self.env.pop("CLAUDE_WORKLOG_MINIMAL", None)
        self.conf.mkdir(parents=True)
        self.original_hook = {"hooks": [{"type": "command", "command": "echo ok"}]}
        self.original = {
            "language": "日本語",
            "permissions": {"allow": ["Read"]},
            "hooks": {
                "Stop": [self.original_hook], "SessionStart": [self.original_hook],
                "UserPromptExpansion": [dict(self.original_hook, matcher="^other$")],
            },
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

    def where(self, session="alpha", args=""):
        event = "UserPromptExpansion"
        self.assertEqual(self.hooks[event][-1].get("matcher"), "^where$")
        result = self.fire(
            event, sid=session, expansion_type="slash_command", command_source="userSettings",
            command_name="where", command_args=args, prompt=("/where " + args).rstrip(),
        )
        self.assertNotIn("decision", result)
        output = result["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], event)
        self.assertTrue(output["additionalContext"].startswith("[where-result]\n"))
        return output["additionalContext"]

    def fallback_command(self, session="alpha"):
        skill = self.conf / "skills" / "where"
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("!`", text)
        command = re.search(r"`(python3 -I [^`]+)`", text)[1]
        command = command.replace("${CLAUDE_SKILL_DIR}", str(skill))
        return command.replace("${CLAUDE_SESSION_ID}", session)

    def chart_path(self):
        return Path(re.search(r"図のパス (.*)", self.setup_command("map"))[1])

    def page_path(self, session="alpha"):
        return Path(re.search(r"HTMLのパス (.*)", self.where(session))[1])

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
        output = self.where()
        self.assertNotIn("**", output)
        self.assertNotIn("DB側", output)
        self.assertIn("2タブ", output)
        page = self.page_path()
        self.assertEqual(page, history.parent / "where.html")
        self.assertIn(str(page), self.setup_command("html"))
        self.assertIn(str(page), self.execute(self.fallback_command()))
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
        self.env.update(PATH=os.pathsep.join([".", str(self.project), str(self.conf)]), DISPLAY=":99")
        untrusted = self.project / "xdg-open"
        untrusted.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        untrusted.chmod(0o700)
        launcher = self.conf / "xdg-open"
        launcher.write_text('#!/bin/sh\necho "$1" >> opened\n', encoding="utf-8")
        launcher.chmod(0o700)
        for count, args in enumerate(("", "full"), 1):
            output = self.where(args=args)
            self.assertNotIn("HTMLのパス", output)
            self.assertIn(GOAL, output)
            page = next(self.logs.rglob("where.html"))
            self.assertEqual((self.project / "opened").read_text().splitlines(), [str(page)] * count)
        launcher.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.assertIn("ブラウザで", self.where())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Simulate WSL on Linux")
    def test_windows_launcher_fallback(self):
        self.stop(f"**{GOAL}｜検証中** 確認中です。\n**次** 同時送信を確認します。")
        self.env.update(WSL_DISTRO_NAME="Ubuntu", PATH=str(self.conf))
        windows = r"\\wsl.localhost\Ubuntu\home\user's folder\設定\where.html"
        self.env["FAKE_WINDOWS_PATH"] = windows
        opened = self.project / "opened"
        for name, script in {
            "wslview": 'echo "$1" >> viewed; exit 1',
            "wslpath": r'test "$1" = -w && test -f "$2" && printf "%s\n" "$FAKE_WINDOWS_PATH"',
            "explorer.exe": r'test "$#" = 1 && printf "%s\n" "$1" >> opened',
        }.items():
            helper = self.conf / name
            helper.write_text("#!/bin/sh\n" + script + "\n", encoding="utf-8")
            helper.chmod(0o700)
        page = self.page_path()
        self.assertFalse((self.project / "viewed").exists())
        self.assertFalse(opened.exists())
        self.env.pop("CLAUDE_WORKLOG_NO_OPEN")
        self.assertNotIn("HTMLのパス", self.where())
        self.assertEqual((self.project / "viewed").read_text().splitlines(), [str(page)])
        self.assertEqual(opened.read_text().splitlines(), [windows])
        (self.conf / "wslview").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.assertNotIn("HTMLのパス", self.where())
        self.assertEqual(opened.read_text().splitlines(), [windows])
        (self.conf / "wslview").unlink()
        self.env["FAKE_WINDOWS_PATH"] = ""
        self.assertIn(str(page), self.where())
        self.assertEqual(opened.read_text().splitlines(), [windows])

    def test_expansion_ignores_other_commands(self):
        self.task("Edit")
        self.stop(f"**{GOAL}｜完了** 確認しました。")
        request = dict(expansion_type="slash_command", command_name="where",
                       command_source="userSettings", command_args="")
        for change in (dict(command_name="wherever"), dict(command_args="full; echo bad"),
                       dict(command_source="projectSettings"), dict(command_source="plugin"),
                       dict(expansion_type="mcp_prompt"), dict(agent_id="worker")):
            self.assertFalse(self.fire("UserPromptExpansion", **dict(request, **change)))
        self.assertFalse(list(self.logs.rglob("*.html")))
        self.assertEqual(self.setup_command("history").count("## "), 1)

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

    def test_write_docs_references(self):
        source = ROOT / "skills" / "write-docs"
        installed = self.conf / "skills" / "write-docs"
        instructions = (installed / "SKILL.md").read_text(encoding="utf-8")
        links = set(re.findall(r"\]\((references/[^)#]+\.md)(?:#[^)]*)?\)", instructions))
        references = {p.relative_to(source).as_posix() for p in (source / "references").glob("*.md")}
        self.assertTrue(links)
        self.assertEqual(links, references)
        for path in links | {"SKILL.md"}:
            with self.subTest(path=path):
                self.assertEqual((installed / path).read_bytes(), (source / path).read_bytes())
        self.setup_command("uninstall")
        self.assertFalse(installed.exists())

    def test_setup_preserves_existing_settings_and_edits(self):
        self.setup_command("check")
        installed = self.config.read_bytes()
        self.assertEqual(self.hooks["Stop"][0], self.original_hook)
        self.assertEqual(len(self.hooks["UserPromptExpansion"]), 2)
        self.assertEqual(self.hooks["UserPromptExpansion"][0]["matcher"], "^other$")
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
        self.assertIn("まだ", self.where())
        self.task("Edit", uid="e1")
        self.task("Edit", uid="e1")
        self.assertIn("編集1回", self.setup_command("status", self.project / "src"))
        self.task("TaskUpdate", {"taskId": "1", "metadata": {"worklog": {
            "goal": GOAL, "stage": "調査中", "result": "同じ注文が2件登録されました。",
            "next": "発行処理を確認します。",
        }}})
        self.assertFalse(self.stop("同じ注文が2件登録されるのを確認しました。"))
        for source in ("compact", "resume"):
            self.assertIn(GOAL, str(self.fire("SessionStart", source=source)))
        self.assertIn("別セッション", str(self.fire("SessionStart", sid="new")))
        self.assertFalse(self.fire("SessionStart", folder=self.other))
        self.assertIn("まだ", self.setup_command("map", self.other))
        self.task("Edit", sid="beta")
        self.stop("**別の課題｜完了** 文言を修正し、表示を確認しました。", sid="beta")
        self.assertNotIn("別の課題", self.where())
        self.assertIn("別の課題", self.where("beta"))
        self.assertIn("別セッション", self.where("new"))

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
        self.task("Bash", {"command": self.fallback_command()})
        self.assertFalse(self.stop("進捗です。"))
        self.assertEqual(history, self.setup_command("history"))

    def test_plain_replies_and_background_worklog(self):
        rules = (self.conf / "rules/claude-work-replies.md").read_text(encoding="utf-8")
        reminder = self.task("TaskCreate", {"subject": GOAL + "｜登録を修正"}, {"task":{"id":"1"}})
        for marker in ("**目的｜", "**短い目的｜", "**判断**", "**未確認**", "**次**"):
            self.assertNotIn(marker, rules + str(reminder))
        self.task("Edit")
        args = {
            "taskId": "1", "status": "completed", "description": "private_description",
            "metadata": {"other": "private_metadata", "worklog": {
                "stage": "検証中", "result": "連続送信でも1件でした。",
                "decision": "DBで重複を防ぎます。", "open": "同時送信",
                "next": "2タブで確認します。", "unknown": "unrelated_field",
            }},
        }
        for _ in range(2):
            self.task("TaskUpdate", args, uid="report-1")
        self.assertFalse(self.stop("修正しました。private_reply"))
        history = self.setup_command("history")
        self.assertEqual(history.count("## "), 1)
        page = self.page_path().read_text(encoding="utf-8")
        for item in (GOAL, "検証中", "連続送信でも1件", "DBで重複", "同時送信", "2タブ", "編集1回"):
            self.assertIn(item, history)
            self.assertIn(item, page)
        self.assertIn("2タブ", self.where())
        self.task("TaskUpdate", {"taskId": "1", "metadata": {"worklog": {
            "stage": "完了", "result": "同時送信も確認しました。", "decision": "password=TEST_ONLY",
        }}})
        self.assertFalse(self.stop("テストも通りました。"))
        self.assertNotIn("次の一手", self.page_path().read_text(encoding="utf-8"))
        self.assertEqual(self.setup_command("history").count("## "), 2)
        content = "".join(p.read_text(encoding="utf-8") for p in self.logs.rglob("*") if p.is_file())
        for secret in ("private_description", "private_metadata", "unrelated_field", "private_reply", "TEST_ONLY"):
            self.assertNotIn(secret, content)

    def test_work_without_task_metadata_reaches_where_and_resume(self):
        self.task("Edit", {"file_path": "src/orders/OrderService.java"})
        self.task("Bash", {"command": "./mvnw test -Dtest=OrderTest"})
        self.assertFalse(self.stop(
            "**注文キーに一意制約を追加しました。**\n"
            "- 連続送信のテストは3件とも成功しました。\n"
            "- 判断理由は、別タブからの注文も防ぐためです。\n"
            "- 同時送信は未確認です。次は2タブから同時に送ります。"
        ))
        state = json.loads(next(self.logs.rglob("state.json")).read_text())["last"]
        self.assertIn("一意制約", state["result"])
        self.assertIn("3件とも成功", state["result"])
        self.assertIn("別タブ", state["decision"])
        self.assertIn("同時送信", state["open"])
        self.assertIn("2タブ", state["next"])
        self.assertNotEqual(state["stage"], "完了")
        for source in (self.setup_command("history"), self.setup_command("status"),
                       str(self.fire("SessionStart", sid="new")), self.page_path().read_text()):
            for item in ("OrderService.java", "一意制約", "3件とも成功", "別タブ", "同時送信", "2タブ"):
                self.assertIn(item, source)
            self.assertNotIn("最後の作業と実際の変更", source)
        self.assertIn("一意制約", self.where())
        self.task("Read", {"file_path": "src/orders/OrderRepository.java"})
        self.stop("原因は注文キーの再発行です。")
        self.assertIn("注文キーの再発行", self.where())
        self.assertIn("一意制約", self.page_path().read_text())
        self.task("Read")
        self.stop("了解です。")
        self.assertIn("注文キーの再発行", self.where())
        self.task("Bash", {"command":"pwd"})
        self.stop("確認しました。")
        self.assertIn("注文キーの再発行", self.where())
        self.assertIn("コマンド1回", self.setup_command("history").split("## ")[-1])

    def test_preserve_specific_task_and_verification_without_a_template(self):
        self.task("TaskCreate", {"subject": GOAL + "｜重複チェックを追加"}, {"task":{"id":"1"}})
        self.task("TaskUpdate", {"taskId":"1","status":"in_progress"})
        self.task("Edit", {"file_path":"src/OrderService.java"})
        self.stop("注文キーの重複チェックを追加しました。例外処理も整理しました。\n"
                  "- テストは 11/12 件成功し、1件失敗しました。\n"
                  "- 本番データではまだ検証していません。")
        row = json.loads(next(self.logs.rglob("state.json")).read_text())["last"]
        self.assertEqual(row["goal"], GOAL)
        self.assertIn("重複チェックを追加", row["result"])
        self.assertIn("1件失敗", row["result"])
        self.assertIn("本番データ", row["open"])
        self.assertNotIn("next", row)
        self.assertEqual(self.setup_command("history").count("## "), 1)
        self.assertIn("1件失敗", self.page_path().read_text().split("<summary>")[-1].split("</summary>")[0])

    def test_actual_operations_survive_missing_reply_and_interruption(self):
        self.task("TaskCreate", {"subject": GOAL + "｜一意制約を追加"}, {"task": {"id":"1"}})
        self.task("Edit", {"file_path": "/private/workspace/OrderService.java"})
        self.task("Bash", {"command": "python3 -m pytest tests/private_case.py"})
        for source in (self.setup_command("status"), self.where()):
            self.assertIn("OrderService.java", source)
            self.assertIn("pytest", source)
        self.fire("Interrupt")
        self.assertIn("OrderService.java", self.setup_command("history"))
        self.assertIn("未確認", self.where())
        self.fire("PostToolUseFailure", tool_name="Edit",
                  tool_input={"file_path":"src/OrderRepository.java"}, error="private_reason")
        self.fire("Stop")
        self.assertIn("OrderRepository.java", self.where())
        self.assertIn("失敗", self.where())
        self.assertNotIn("完了", self.where())
        self.assertNotIn("照合する。", self.setup_command("history"))

    def test_inline_test_command_and_plain_task_title(self):
        self.stop("雑談なのでこれは記録されないテストです。")
        self.assertIn("まだ", self.where())
        self.task("Edit", {"file_path": "src/OrderService.java"})
        self.stop("対策を入れました。\n検証は `pytest private_command` で12件成功しました。"
                  "本番環境では試せていません。")
        history = self.setup_command("history")
        for item in ("対策", "12件成功", "本番環境"):
            self.assertIn(item, history)
        self.assertNotIn("private_command", history)
        self.task("TaskCreate", {"subject": GOAL}, {"task": {"id": "1"}})
        self.task("TaskUpdate", {"taskId": "1", "status": "completed", "metadata": {"worklog": {
            "stage": "検証", "result": "同時送信でも登録は1件でした。"
        }}})
        self.stop("テストを追加しました。")
        self.assertIn(GOAL, self.where())
        self.assertIn("登録は1件", self.where())
        self.assertNotIn("テストを追加", self.setup_command("history"))
        self.assertEqual(self.setup_command("history").count("## "), 2)

    def test_natural_reply_is_bounded_and_filters_sensitive_inputs(self):
        self.task("Edit", {"file_path": "/private/workspace/OrderService.java"})
        self.task("Write", {"file_path": "/private/workspace/secrets.json"})
        self.task("Bash", {"command": "pytest private_arg", "description":"private_desc"})
        self.stop(
            "私用メモ private_note\n"
            "password=private_pw を更新しました。\n"
            "トークンは private_token に変更しました。\n"
            "```sh\nprivate_code を追加しました。\n```\n"
            "https://private_domain.example を確認しました。\n"
            "/private/path を修正しました。\n"
            "`curl private_cmd` を実行しました。\n"
            "注文の保存処理を修正しました。注文テストは全件成功しました。\n"
            "private_tail に変更しました。"
        )
        self.env["CLAUDE_WORKLOG_MINIMAL"] = "1"
        self.task("Edit", {"file_path": "private_file.py"})
        self.stop("private_reply を追加しました。")
        history = self.setup_command("history")
        self.assertIn("注文の保存処理", history)
        self.assertIn("注文テスト", history)
        self.page_path()
        content = "".join(p.read_text() for p in self.logs.rglob("*") if p.is_file())
        for value in ("private_", "/private/", "secrets.json"):
            self.assertNotIn(value, content)

    def test_no_report_never_requires_a_second_reply(self):
        self.task("TaskCreate", {"subject": GOAL + "｜検証"}, {"task": {"id": "1"}})
        self.task("TaskUpdate", {"taskId": "1", "status": "in_progress"})
        self.task("Edit")
        self.assertFalse(self.stop("修正しました。private_reply"))
        history = self.setup_command("history")
        for item in (GOAL, "検証", "編集1回", "未確認"):
            self.assertIn(item, history)
        self.assertNotIn("private_reply", history)
        bad = {"goal": GOAL, "stage": "完了", "result": "invalid_success"}
        self.task("TaskUpdate", {"metadata": {"worklog": bad}}, {"success": False})
        self.task("TaskUpdate", {"metadata": {"worklog": dict(bad, open="検証")}})
        self.task("TaskUpdate", {"metadata": {"worklog": "invalid"}})
        self.assertFalse(self.stop("対応中です。"))
        self.assertNotIn("invalid_success", self.setup_command("history"))
        self.assertIn("工程更新失敗", self.setup_command("status"))

    def test_failure_and_interruption(self):
        self.task("Bash")
        self.assertFalse(self.stop("実装しました。"))
        self.assertIn("操作記録", self.setup_command("status"))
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
