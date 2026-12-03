"""Acceptance tests for the workflow and Hook. Run with unittest and real Vale."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid


SKILL_DIR = Path(__file__).resolve().parent.parent
WORKFLOW = SKILL_DIR / "scripts" / "writing_workflow.py"
HOOK = SKILL_DIR / "hooks" / "codex_writing_hook.py"
FIXTURES = SKILL_DIR / "tests" / "fixtures"
BAD = "本段仅供参考。"
CLEAN = "服务已恢复。"
WARNING = "目前无法合理排除连接池耗尽。"

SOURCE = """---
owner: runtime
---

# 重试说明

部署时执行 ``retry `run` `` 和 `verify`。查看[手册](guide(zh).md "重试")。

<a id="retry" class="anchor"></a>

~~~~text
~~~ is literal
# fake heading
代码引用 `sample` 与 [示例](ignored.md) <a id="sample"></a>
~~~~

| 项目 | 说明 |
| --- | --- |
| 故障 | 连接超时。 |

1. 查看连接数。
2. 记录检查结果。
"""


class WorkflowAcceptance(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="writing-workflow-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.cwd = self.root / "中文 工作区"
        self.cwd.mkdir()
        self.env = os.environ.copy()
        for key in ("WRITING_HOOK_DISABLED", "WRITING_HOOK_STRICT_WARNINGS", "WRITING_HOOK_IGNORE_GLOBS"):
            self.env.pop(key, None)
        self.env.update(TMPDIR=str(self.root), TEMP=str(self.root), TMP=str(self.root), PYTHONDONTWRITEBYTECODE="1")
        self.session = uuid.uuid4().hex
        self.turn = uuid.uuid4().hex

    def invoke(self, script, *arguments, text=None, env=None):
        return subprocess.run(
            [sys.executable, str(script), *map(str, arguments)],
            input=(text or "").encode("utf-8"),
            capture_output=True,
            cwd=self.cwd,
            env=self.env | (env or {}),
            timeout=20,
            check=False,
        )

    def workflow(self, code, command, *arguments, text=None, env=None):
        result = self.invoke(WORKFLOW, command, *arguments, text=text, env=env)
        self.assertEqual(result.returncode, code, (result.stdout.decode("utf-8"), result.stderr.decode("utf-8")))
        data = json.loads(result.stdout.decode("utf-8"))
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["command"], command)
        return data

    def put(self, name, text):
        path = self.cwd / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def hook(self, event, *, env=None, **fields):
        payload = {
            "hook_event_name": event, "session_id": self.session,
            "turn_id": self.turn, "cwd": str(self.cwd), **fields,
        }
        result = self.invoke(HOOK, text=json.dumps(payload, ensure_ascii=False), env=env)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        return json.loads(result.stdout.decode("utf-8") or "{}"), result.stderr.decode("utf-8")

    def post_patch(self, path):
        relative = path.relative_to(self.cwd).as_posix()
        return self.hook(
            "PostToolUse",
            tool_name="apply_patch",
            tool_input={"command": f"*** Begin Patch\n*** Update File: {relative}\n*** End Patch"},
            tool_response=f"Success. Updated the following files:\nM {relative}\n",
        )

    def stop(self, text=CLEAN, **fields):
        return self.hook("Stop", last_assistant_message=text, **fields)

    def test_init_routes_each_scenario_and_language(self):
        for scenario in ("code-review", "problem-solving", "technical-docs", "general"):
            with self.subTest(scenario=scenario):
                result = self.workflow(0, "init", "--scenario", scenario, "--mode", "draft")
                expected = ["principles.md", "rfc-vocabulary.md"]
                if scenario != "general":
                    expected.append(f"{scenario}.md")
                paths = [Path(path) for path in result["required_references"]]
                self.assertEqual([path.name for path in paths], [*expected, "zh.md"])
                self.assertTrue(all(path.is_absolute() and path.is_file() for path in paths))
                self.assertEqual(result["lang"], "zh")
                self.assertTrue(result["vale"]["available"])
                self.assertTrue(result["vale"]["version"])
                self.assertEqual(Path(result["vale"]["config"]).name, ".vale.ini")
                self.assertEqual(result["next_required_step"], "draft_or_revise_then_run_check")
                self.assertIsNone(result["baseline_state_file"])
        result = self.workflow(0, "init", "--scenario", "general", "--mode", "audit", "--file", FIXTURES / "en_samples.md")
        self.assertEqual(result["lang"], "en")
        self.assertEqual(Path(result["required_references"][-1]).name, "en.md")
        self.assertEqual(Path(result["vale"]["config"]).name, ".vale.en.ini")

    def test_check_file_and_stdin_schema_utf8(self):
        target = self.put("检查 草稿.md", BAD)
        for args, text in ((("--file", target), None), (("--stdin",), BAD)):
            with self.subTest(args=args):
                result = self.workflow(1, "check", *args, text=text)
                self.assertEqual(result["status"], "failed")
                self.assertFalse(result["passed"])
                self.assertEqual(result["lang"], "zh")
                self.assertTrue(Path(result["vale_config"]).is_file())
                summary = result["summary"]
                for key in ("error", "warning", "suggestion", "structure_error"):
                    self.assertEqual(summary[key + "_count"], len(result[key + "s"]))
                alert = result["errors"][0]
                self.assertEqual(set(alert), {"file", "line", "span", "rule", "severity", "match", "message"})
                self.assertEqual(alert["file"], str(target) if text is None else "stdin.md")
                self.assertEqual((alert["match"], alert["line"], alert["span"]), ("仅供参考", 1, [3, 6]))
                self.assertEqual(alert["rule"], "TechnicalWritingZH.Boilerplate")
                self.assertIn("re-run check", result["action_required"])
                self.assertEqual(result["structure_check"], {
                    "executed": False, "passed": True, "strict_checks": {}, "advisory_checks": {},
                })

    def test_zh_and_en_fixture_gate(self):
        for name, code, lang in (
            ("zh_errors.md", 1, "zh"), ("zh_protected.md", 0, "zh"), ("en_samples.md", 1, "en"),
        ):
            with self.subTest(name=name):
                result = self.workflow(code, "check", "--file", FIXTURES / name)
                self.assertEqual(result["lang"], lang)
                if name == "zh_protected.md":
                    self.assertEqual(result["summary"]["warning_count"], 0)
                    self.assertEqual(result["summary"]["error_count"], 0)
                else:
                    self.assertGreater(result["summary"]["error_count"], 0)
                if lang == "en":
                    self.assertTrue(any(item["rule"].startswith("Google.") for item in result["warnings"]))
                    self.assertTrue(any(item["rule"].startswith("AntiDefensiveEN.") for item in result["errors"]))

    def test_self_test_uses_all_four_bundled_fixtures(self):
        result = self.workflow(0, "self-test")
        self.assertEqual(set(result["fixtures"]), {"zh_errors.md", "zh_warnings.md", "zh_protected.md", "en_samples.md"})
        self.assertTrue(all(item["passed"] for item in result["fixtures"].values()))

    def test_auto_language_excludes_fenced_and_inline_code(self):
        text = "This flag controls retries. `这段中文不参与自动语言判断`\n\n~~~text\n这里也不参与语言判断\n~~~"
        self.assertEqual(self.workflow(0, "check", "--stdin", text=text)["lang"], "en")
        english = "This flag controls retries in the production environment. " * 4
        self.assertEqual(self.workflow(0, "check", "--stdin", text=english + "这是十个汉字测试文本")["lang"], "zh")
        self.assertEqual(self.workflow(0, "check", "--stdin", text="abc测")["lang"], "zh")
        self.assertEqual(self.workflow(0, "check", "--stdin", text="abcdef测")["lang"], "en")

    def test_missing_vale_respects_override_and_returns_env_error(self):
        result = self.workflow(2, "check", "--stdin", "--vale-bin", self.cwd / "不存在.exe", text=CLEAN)
        self.assertEqual(result["status"], "env_error")
        self.assertIn("Install Vale", result["message"])

    def test_invalid_args_and_missing_target(self):
        result = self.workflow(2, "check", "--stdin", "--file", "draft.md")
        self.assertEqual(result["status"], "invalid_args")
        result = self.workflow(2, "init", "--scenario", "general", "--mode", "revise", "--file", "不存在.md")
        self.assertEqual(result["status"], "env_error")

    def test_default_baseline_allows_prose_and_inline_code_reordering(self):
        target = self.put("部署记录.md", SOURCE)
        init = self.workflow(0, "init", "--scenario", "technical-docs", "--mode", "revise", "--file", target)
        self.assertEqual(Path(init["target_file"]), target)
        state = Path(init["baseline_state_file"])
        self.assertEqual(state.parent, self.root)
        self.assertTrue(state.is_file())
        self.put(target.name, SOURCE.replace("重试说明", "重试步骤")
                 .replace("``retry `run` `` 和 `verify`", "`verify` 和 ``retry `run` ``")
                 .replace("手册]", "操作手册]").replace("连接超时。", "等待连接超时。")
                 .replace("查看连接数。", "检查活动连接数。"))
        result = self.workflow(0, "check", "--file", target)
        self.assertTrue(result["structure_check"]["executed"])
        self.assertTrue(result["structure_check"]["passed"])
        result = self.workflow(1, "check", "--file", target, "--strict-headings")
        self.assertEqual([error["check"] for error in result["structure_errors"]], ["headings"])

    def test_custom_baseline_and_advisory_counts_through_stdin(self):
        source = self.put("部署记录.md", SOURCE)
        state = self.cwd / "结构基线.json"
        result = self.workflow(0, "init", "--scenario", "general", "--mode", "revise", "--file", source, "--state-file", state)
        self.assertEqual(Path(result["baseline_state_file"]), state)
        revised = SOURCE.replace("| 故障 | 连接超时。 |\n", "").replace("2. 记录检查结果。\n", "")
        result = self.workflow(0, "check", "--stdin", "--baseline", state, text=revised)
        self.assertTrue(result["structure_check"]["passed"])
        self.assertEqual(result["structure_check"]["advisory_checks"], {
            "table_row_count": {"before": 2, "after": 1, "passed": False},
            "ordered_step_count": {"before": 2, "after": 1, "passed": False},
        })

    def test_stop_bypasses_default_baseline_and_draft_or_audit_clears_it(self):
        target = self.cwd / "README.md"
        custom_state = self.cwd / "custom-baseline.json"
        setup = ("init", "--scenario", "technical-docs", "--file", target, "--mode")
        for mode in ("draft", "audit"):
            with self.subTest(mode=mode):
                self.put(target.name, SOURCE)
                self.workflow(0, *setup, "revise", "--state-file", custom_state)
                state = Path(self.workflow(0, *setup, "revise")["baseline_state_file"])
                self.put(target.name, SOURCE + "\n## 恢复服务\n")
                checked = self.workflow(1, "check", "--file", target)
                self.assertFalse(checked["structure_check"]["strict_checks"]["headings"])
                self.post_patch(target)
                self.assertEqual(self.stop(), ({}, ""))
                self.assertTrue(state.is_file())

                checked = self.workflow(0, "check", "--file", target, "--no-baseline")
                self.assertFalse(checked["structure_check"]["executed"])
                self.workflow(1, "check", "--file", target, "--no-baseline", "--baseline", custom_state)
                self.workflow(0, *setup, mode)
                self.assertFalse(state.exists())
                self.assertTrue(custom_state.is_file())
                checked = self.workflow(0, "check", "--file", target)
                self.assertFalse(checked["structure_check"]["executed"])

    def test_protected_changes_block_independently(self):
        source = self.put("原稿.md", SOURCE)
        for key, before, after in (
            ("frontmatter", "owner: runtime", "owner: client"),
            ("fenced_code", "~~~ is literal", "~~~ is changed"),
            ("inline_code", "`verify`", "`check`"),
            ("link_targets", "guide(zh).md", "guide(en).md"),
            ("explicit_ids", 'id="retry"', 'id="timeout"'),
            ("headings", "# 重试说明", "## 重试说明"),
            ("headings", "# 重试说明", "# 重试说明\n\n## 参数"),
        ):
            with self.subTest(key=key, after=after):
                edited = self.put("修订稿.md", SOURCE.replace(before, after))
                result = self.workflow(1, "check", "--file", edited, "--source-file", source)
                self.assertFalse(result["structure_check"]["passed"])
                self.assertEqual(result["summary"]["structure_error_count"], 1)
                self.assertEqual(result["structure_errors"][0]["check"], key)

    def test_crlf_normalizes_frontmatter_and_fences(self):
        source = self.put("原稿.md", SOURCE)
        edited = self.put("修订稿.md", SOURCE.replace("\n", "\r\n"))
        result = self.workflow(0, "check", "--file", edited, "--source-file", source)
        self.assertTrue(result["structure_check"]["strict_checks"]["frontmatter"])
        self.assertTrue(result["structure_check"]["strict_checks"]["fenced_code"])

    def test_deleting_one_of_two_identical_inline_code_spans_blocks(self):
        original = SOURCE + "\n再次运行 `verify`。\n"
        source = self.put("原稿.md", original)
        result = self.workflow(1, "check", "--stdin", "--source-file", source, text=SOURCE)
        self.assertFalse(result["structure_check"]["strict_checks"]["inline_code"])

    def test_legacy_baseline_remains_readable(self):
        original = SOURCE + "\n再次运行 `verify`。\n"
        source = self.put("原稿.md", original)
        setup = ("init", "--scenario", "technical-docs", "--file", source, "--mode", "revise")
        state = Path(self.workflow(0, *setup)["baseline_state_file"])
        legacy = json.loads(state.read_text(encoding="utf-8"))
        del legacy["structure_version"]
        parts = legacy["structure"]
        parts["frontmatter"] = parts["frontmatter"].replace("\n", "\r\n")
        parts["inline_code"] = sorted(set(parts["inline_code"]))
        state.write_text(json.dumps(legacy), encoding="utf-8")
        self.workflow(0, "check", "--file", source)
        self.workflow(0, *setup)
        self.put(source.name, SOURCE)
        self.workflow(1, "check", "--file", source)

    def test_link_targets_are_a_multiset_and_titles_can_change(self):
        source = self.put("原稿.md", SOURCE + '\n查阅[重试](<目录/中文 链接.md> "标题")和[链接](guide(zh).md)。\n')
        revised = source.read_text(encoding="utf-8").replace('"标题"', '"新标题"')
        self.workflow(0, "check", "--stdin", "--source-file", source, text=revised)
        result = self.workflow(1, "check", "--stdin", "--source-file", source, text=revised.replace("和[链接](guide(zh).md)", ""))
        self.assertEqual([error["check"] for error in result["structure_errors"]], ["link_targets"])

    def test_fences_in_numbered_steps_preserve_literal_content(self):
        original = "1. ```text\n   # fixed\n   ```\n\n# 后续步骤\n"
        source = self.put("原稿.md", original)
        result = self.workflow(
            1, "check", "--stdin", "--source-file", source, text=original.replace("# fixed", "## edited"),
        )
        self.assertEqual([error["check"] for error in result["structure_errors"]], ["fenced_code"])

    def test_inline_code_preserves_comment_like_content(self):
        original = "\n示例使用 `<!-- deploy -->`。\n"
        source = self.put("原稿.md", original)
        result = self.workflow(
            1, "check", "--stdin", "--source-file", source, text=original.replace("deploy", "restart"),
        )
        self.assertEqual([error["check"] for error in result["structure_errors"]], ["inline_code"])

    def test_stop_blocks_first_and_repeated_error(self):
        for active in (False, True):
            with self.subTest(active=active):
                data, stderr = self.stop(BAD, stop_hook_active=active)
                self.assertEqual(stderr, "")
                self.assertEqual(data["decision"], "block")
                self.assertIn("回复正文 第1行", data["reason"])
                self.assertIn("仅供参考", data["reason"])
                self.assertIn("改写成直接陈述", data["reason"])

    def test_stop_warning_is_allowed_unless_strict(self):
        self.assertEqual(self.stop(WARNING), ({}, ""))
        data, _ = self.stop(WARNING, env={"WRITING_HOOK_STRICT_WARNINGS": "1"})
        self.assertEqual(data["decision"], "block")
        self.assertIn("无法合理排除", data["reason"])

    def test_file_stays_dirty_until_success_and_isolated_by_turn(self):
        path = self.put("指南/运行手册.md", BAD)
        self.assertEqual(self.post_patch(path), ({}, ""))
        self.assertEqual(self.stop(turn_id="another-turn"), ({}, ""))
        for active in (False, True):
            data, _ = self.stop(stop_hook_active=active)
            self.assertEqual(data["decision"], "block")
            self.assertIn("指南/运行手册.md 第1行", data["reason"])
        self.put("指南/运行手册.md", CLEAN)
        self.assertEqual(self.stop(stop_hook_active=True), ({}, ""))
        self.put("指南/运行手册.md", BAD)
        self.assertEqual(self.stop(), ({}, ""))

    def test_patch_headers_and_response_path_are_supported(self):
        first = self.put("新增.md", BAD)
        second = self.put("更新.md", BAD)
        self.hook("PostToolUse", tool_name="apply_patch", tool_input=f"*** Add File: {first.name}\n+{BAD}\n")
        self.hook("PostToolUse", tool_name="edit_file", tool_response={"file_path": str(second)})
        data, _ = self.stop()
        self.assertEqual(data["decision"], "block")
        for path in (first, second):
            self.assertIn(path.name, data["reason"])

    def test_write_file_does_not_parse_patch_headers_in_file_content(self):
        untouched = self.put("other.md", BAD)
        content = f"{CLEAN}\n\n```text\n*** Update File: {untouched.name}\n```\n"
        note = self.put("note.md", content)
        self.hook(
            "PostToolUse", tool_name="write_file",
            tool_input={"file_path": note.name, "content": content},
        )
        self.assertEqual(self.stop(), ({}, ""))
        self.hook(
            "PostToolUse", tool_name="write_file",
            tool_input={"file_path": note.name},
            tool_response=f"Success. Updated the following files:\nM {untouched.name}\n",
        )
        self.assertEqual(self.stop(), ({}, ""))
        self.put(note.name, BAD)
        self.hook("PostToolUse", tool_name="write_file", tool_input={"file_path": note.name, "content": BAD})
        data, _ = self.stop()
        self.assertIn(note.name, data["reason"])
        self.assertNotIn(untouched.name, data["reason"])

    def test_renamed_files_follow_stop_retries_across_turn_ids(self):
        first = self.put("指南/新手册.md", BAD)
        second = self.put("新版说明.md", BAD)
        self.hook(
            "PostToolUse", tool_name="apply_patch",
            tool_response="Success. Updated the following files:\nR 指南/旧手册.md -> 指南/新手册.md\nR 新版说明.md\n",
        )
        for fields in ({}, {"turn_id": "replacement", "stop_hook_active": True}, {"turn_id": None, "stop_hook_active": True}):
            with self.subTest(fields=fields):
                data, stderr = self.stop(**fields)
                self.assertEqual(stderr, "")
                self.assertEqual(data["decision"], "block")
                for path in (first, second):
                    self.assertIn(path.name, data["reason"])
        for path in (first, second):
            self.put(path.relative_to(self.cwd), CLEAN)
        self.assertEqual(self.stop(turn_id="replacement", stop_hook_active=True), ({}, ""))
        self.put(second.name, BAD)
        self.assertEqual(self.stop(), ({}, ""))

    def test_invalid_dirty_state_does_not_skip_reply_check(self):
        state = self.root / f"codex-writing-dirty-{self.session}.json"
        for invalid in ("{", "[]", '{"turn": "file.md"}'):
            with self.subTest(invalid=invalid):
                state.write_text(invalid, encoding="utf-8")
                data, stderr = self.stop(BAD)
                self.assertIn("回复正文", data["reason"])
                self.assertIn(state.name, stderr)
        self.assertEqual(self.stop(), ({}, ""))

    def test_unreadable_file_does_not_skip_reply_or_other_files(self):
        unreadable = self.put("旧版手册.md", CLEAN)
        unreadable.write_bytes(b"\xff")
        broken = self.put("手册.md", BAD)
        for path in (unreadable, broken):
            self.post_patch(path)
        data, stderr = self.stop(BAD)
        self.assertEqual(data["decision"], "block")
        self.assertIn("回复正文", data["reason"])
        self.assertIn(broken.name, data["reason"])
        self.assertIn(unreadable.name, stderr)
        self.assertNotIn(unreadable.name, data["reason"])

    def test_failed_patch_does_not_track_unmodified_file(self):
        target = self.put("未改动.md", BAD)
        self.hook(
            "PostToolUse", tool_name="apply_patch",
            tool_input={"command": f"*** Begin Patch\n*** Update File: {target.name}\n*** End Patch"},
            tool_response="apply_patch verification failed: Failed to find expected lines in 未改动.md",
        )
        self.assertEqual(self.stop(), ({}, ""))

    def test_stop_ignores_fixtures_reference_dirs_and_skip_markers(self):
        for name in ("tests/fixtures/t.md", "codex-skills/t.md", ".git/t.md", "a/node_modules/t.md", "temp/t.md", "CHANGELOG.md", "extra/t.md"):
            path = self.put(name, BAD)
            self.hook("PostToolUse", tool_input={"path": str(path)}, env={"WRITING_HOOK_IGNORE_GLOBS": "extra/*.md"})
        for name, marker in (("off.md", "<!-- vale off -->"), ("ignore.md", "<!-- writing-hook: ignore -->")):
            self.post_patch(self.put(name, f"{marker}\n\n{BAD}"))
        self.assertEqual(self.stop(), ({}, ""))

    def test_stop_fails_open_with_missing_vale_and_keeps_dirty_files(self):
        self.post_patch(self.put("手册.md", BAD))
        data, stderr = self.stop(env={"WRITING_SKILL_VALE_BIN": str(self.cwd / "missing.exe")})
        self.assertEqual(data, {})
        self.assertIn("Vale not found", stderr)
        data, _ = self.stop()
        self.assertEqual(data["decision"], "block")
        self.assertIn("手册.md", data["reason"])

    def test_stop_skips_empty_or_code_only_and_respects_disable_switch(self):
        missing = {"WRITING_SKILL_VALE_BIN": str(self.cwd / "missing.exe")}
        for text in (None, "", "```text\n仅供参考\n```\n\n`可能也许`", "42"):
            with self.subTest(text=text):
                self.assertEqual(self.stop(text, env=missing), ({}, ""))
        self.assertEqual(self.stop(BAD, env={"WRITING_HOOK_DISABLED": "1"}), ({}, ""))

    def test_embedded_list_warnings_and_exclusions(self):
        zh_hit = self.workflow(
            0, "check", "--stdin", "--lang", "zh",
            text="接口负责查询状态、写入配置、清理缓存和导出日志。\n",
        )
        self.assertIn("TechnicalWritingZH.EmbeddedList", {a["rule"] for a in zh_hit["warnings"]})

        zh_skip = self.workflow(
            0, "check", "--stdin", "--lang", "zh",
            text=(
                "本次变更覆盖起草、润色和审阅。\n\n"
                "| 项一、项二、项三 | 说明 |\n"
                "| --- | --- |\n"
                "| 甲、乙、丙、丁 | 表格内不报嵌入式列表 |\n"
            ),
        )
        self.assertNotIn("TechnicalWritingZH.EmbeddedList", {a["rule"] for a in zh_skip["warnings"]})

        en_hit = self.workflow(
            0, "check", "--stdin", "--lang", "en",
            text="The API lets callers create llamas, analyze alpacas, delete vicunas, and track dromedaries.\n",
        )
        self.assertIn("AntiDefensiveEN.EmbeddedListEN", {a["rule"] for a in en_hit["warnings"]})

        en_skip = self.workflow(
            0, "check", "--stdin", "--lang", "en",
            text=(
                "The tool checks syntax, style, and links.\n\n"
                "| alpha, beta, gamma, and delta | ok |\n"
                "| --- | --- |\n"
                "| one, two, three, and four | ok |\n"
            ),
        )
        self.assertNotIn("AntiDefensiveEN.EmbeddedListEN", {a["rule"] for a in en_skip["warnings"]})

    def test_custom_warnings_emit_per_term_reasons(self):
        data = self.workflow(
            0, "check", "--stdin", "--lang", "zh",
            text="异常时不得假称成功，也不把猜测写成事实，需保留事实边界与证据。\n",
        )
        custom = {
            a["match"]: a["message"]
            for a in data["warnings"]
            if a["rule"] == "TechnicalWritingZH.CustomWarnings"
        }
        self.assertEqual(set(custom), {"不得假称", "不把", "证据", "事实边界"})
        for term in ("不得假称", "不把", "证据"):
            self.assertIn("目标受众是 AI", custom[term], term)
        self.assertIn("AI 味", custom["事实边界"])


if __name__ == "__main__":
    unittest.main()
