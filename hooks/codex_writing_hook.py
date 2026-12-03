"""Track changed Markdown files and enforce the writing gate on Codex Stop."""

from contextlib import contextmanager
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from writing_workflow import prose_text, read_text, write_json


PATCH_PATH = re.compile(r"^\*\*\* (?:Update File|Add File|Move to): (.+)$", re.M)
PATCH_RESULT = re.compile(r"^Success\. Updated the following files:\r?\n((?:[AMDR] [^\r\n]+\r?\n?)+)", re.M)
PATCH_FAILED = re.compile(r"^(?:apply_patch verification failed|Failed to find expected lines)\b", re.I)
IGNORE_MARKER = re.compile(r"\A\ufeff?\s*(?:<!-- vale off -->|<!-- writing-hook: ignore -->)")
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
SESSION_PENDING = ""
IGNORED_DIRS = {".git", "node_modules", "codex-skills", "temp"}
STOP_BUDGET = 12  # Leave time to respond before the configured 15-second timeout.


@contextmanager
def dirty_state(session_id):
    path = Path(tempfile.gettempdir()) / f"codex-writing-dirty-{session_id}.json"
    # One lock covers read/modify/write in overlapping PostToolUse calls.
    # Keep the lock file in place so waiters always lock the same file.
    with path.with_suffix(".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        state = {}
        if path.is_file():
            try:
                state = json.loads(read_text(path))
                if not isinstance(state, dict) or any(
                    not isinstance(paths, list) or not all(isinstance(item, str) for item in paths)
                    for paths in state.values()
                ):
                    raise ValueError("文件登记格式无效")
            except ValueError as exc:
                print(f"写作 Hook 已重置损坏的文件登记（{path}）：{exc}", file=sys.stderr)
                path.unlink(missing_ok=True)
                state = {}
        yield path, state


def take_paths(tool_name, tool_input, response):
    if tool_name != "apply_patch":
        return [
            value[key] for value in (tool_input, response) if isinstance(value, dict)
            for key in ("file_path", "path") if isinstance(value.get(key), str)
        ]

    if isinstance(response, str):
        if PATCH_FAILED.match(response):
            return []
        if summary := PATCH_RESULT.search(response):
            paths = []
            for line in summary[1].splitlines():
                if line.startswith(("A ", "M ")):
                    paths.append(line[2:])
                elif line.startswith("R "):
                    paths.append(line[2:].split(" -> ", 1)[-1])
            return paths

    patch = tool_input
    if isinstance(tool_input, dict):
        patch = tool_input.get("command") or tool_input.get("patch")
    return [path.rstrip("\r") for path in PATCH_PATH.findall(patch)] if isinstance(patch, str) else []


def ignored(path, cwd, extra_globs):
    # Match workspace-relative paths first, including top-level directories.
    relative = path.relative_to(cwd) if path.is_relative_to(cwd) else path
    directories = [part.lower() for part in relative.parts[:-1]]
    if path.name.lower() == "changelog.md" or IGNORED_DIRS.intersection(directories):
        return True
    if any(pair == ("tests", "fixtures") for pair in zip(directories, directories[1:])):
        return True
    return any(fnmatch(relative.as_posix(), glob) or fnmatch(path.as_posix(), glob) for glob in extra_globs)


def handle_post_tool_use(payload, session_id, turn_id, cwd):
    response = payload.get("tool_response")
    if isinstance(response, dict) and (response.get("success") is False or response.get("isError")):
        return
    paths = take_paths(payload.get("tool_name"), payload.get("tool_input"), response)
    extra_globs = [part.strip() for part in re.split(r"[,;\n]", os.getenv("WRITING_HOOK_IGNORE_GLOBS", "")) if part.strip()]
    changed = set()
    for value in paths:
        path = (cwd / value).resolve()
        if path.suffix.lower() == ".md" and path.is_file() and not ignored(path, cwd, extra_globs):
            changed.add(str(path))
    if changed:
        with dirty_state(session_id) as (path, state):
            state[turn_id] = sorted(changed.union(state.get(turn_id, [])))
            write_json(path, state)


def workflow_check(arguments, deadline, text=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("写作检查超过 Hook 的运行时限。")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "writing_workflow.py"), "check", "--lang", "auto", *arguments],
        input=text,
        encoding="utf-8",
        capture_output=True,
        timeout=remaining,
        check=False,
    )
    data = json.loads(result.stdout)
    if result.returncode not in (0, 1):
        raise ValueError(data.get("message") or result.stderr.strip() or f"check 退出码 {result.returncode}")
    return data


def settle_files(session_id, turn_id, files, blocked):
    with dirty_state(session_id) as (path, state):
        for key in {turn_id, SESSION_PENDING}:
            pending = set(state.get(key, [])) - files
            if pending:
                state[key] = sorted(pending)
            else:
                state.pop(key, None)
        if blocked:
            # A retry can have a different turn ID.
            state[SESSION_PENDING] = sorted(files.union(state.get(SESSION_PENDING, [])))
        if state:
            write_json(path, state)
        else:
            path.unlink(missing_ok=True)


def handle_stop(payload, session_id, turn_id, cwd):
    deadline = time.monotonic() + STOP_BUDGET
    strict_warnings = os.getenv("WRITING_HOOK_STRICT_WARNINGS") == "1"
    with dirty_state(session_id) as (_, state):
        files = set(state.get(turn_id, ())).union(state.get(SESSION_PENDING, ()))

    targets = []
    message = payload.get("last_assistant_message")
    if message and any(char.isalpha() for char in prose_text(message)):
        targets.append(("回复正文", ["--stdin"], message))
    for value in sorted(files):
        path = Path(value)
        try:
            text = read_text(path)
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError) as exc:
            print(f"写作 Hook 无法读取文件（{path}）：{exc}", file=sys.stderr)
            continue
        if IGNORE_MARKER.match(text):
            continue
        label = path.relative_to(cwd) if path.is_relative_to(cwd) else path
        targets.append((label.as_posix(), ["--file", str(path), "--no-baseline"], None))

    errors, warnings = [], []
    for label, arguments, text in targets:
        data = workflow_check(arguments, deadline, text)
        for alert in data["errors"]:
            errors.append(f"- [{label} 第{alert['line']}行] 命中「{alert['match']}」：{alert['message']}")
        if strict_warnings:
            for alert in data["warnings"]:
                warnings.append(f"- [{label} 第{alert['line']}行] 命中「{alert['match']}」：{alert['message']}")

    blocked = bool(errors or warnings)
    if files:
        settle_files(session_id, turn_id, files, blocked)
    if blocked:
        reason = []
        if errors:
            reason.extend([f"写作检查有 {len(errors)} 处错误。修正后重新检查。", *errors])
        if warnings:
            reason.extend([f"严格模式要求处理 {len(warnings)} 条警告。", *warnings])
        print(json.dumps({"decision": "block", "reason": "\n".join(reason)}, ensure_ascii=False))


def main():
    if os.getenv("WRITING_HOOK_DISABLED") == "1":
        return 0
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        event = payload.get("hook_event_name")
        handler = {"PostToolUse": handle_post_tool_use, "Stop": handle_stop}.get(event)
        if handler is not None:
            session_id = payload["session_id"]
            if not SESSION_ID.fullmatch(session_id):
                raise ValueError("session_id 格式无效")
            cwd = Path(payload.get("cwd") or Path.cwd()).resolve()
            handler(payload, session_id, payload.get("turn_id") or "", cwd)
    except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"写作 Hook 跳过本次检查：{exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
