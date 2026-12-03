"""Initialize a writing task and check it with Vale and Markdown structure rules."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from markdown_structure import compare_structure, prose_text, protected_parts


SKILL_DIR = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "1.0"
STRUCTURE_VERSION = 2
LANGUAGES = ("zh", "en", "auto")
SCENARIOS = ("code-review", "problem-solving", "technical-docs", "general")
VALE_TIMEOUT = 10
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


class WorkflowEnvError(Exception):
    """A required input or dependency could not be used."""


class ArgumentError(Exception):
    """An invocation does not match the CLI contract."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumentError(message)


def read_text(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return stream.read()


def write_json(path, data):
    """Replace a state file atomically, so a reader never sees partial JSON."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False)
            stream.close()
            temporary.replace(path)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


def baseline_path(target):
    # Hash the path as a lookup key, not the document, which changes on revision.
    key = hashlib.blake2b(os.fsencode(os.path.normcase(target)), digest_size=16).hexdigest()
    return Path(tempfile.gettempdir()) / f"writing-baseline-{key}.json"


def select_language(lang, text):
    if lang != "auto":
        return lang
    if text is None:
        return "zh"
    prose = prose_text(text)
    han_count = len(HAN.findall(prose))
    visible_count = sum(not char.isspace() for char in prose)
    return "zh" if han_count >= 10 or (visible_count and han_count * 100 >= 15 * visible_count) else "en"


def vale_config(lang):
    config = SKILL_DIR / (".vale.ini" if lang == "zh" else ".vale.en.ini")
    if not config.is_file():
        raise WorkflowEnvError(f"Vale config not found: {config}")
    return config


def find_vale(override):
    requested = override or os.getenv("WRITING_SKILL_VALE_BIN") or os.getenv("VALE_BIN")
    if requested:
        path = Path(requested).expanduser()
        if path.is_file():
            return path.resolve()
        if binary := shutil.which(str(path)):
            return Path(binary).resolve()
        raise WorkflowEnvError(f"Vale not found at {requested}. Install Vale or set a valid --vale-bin.")
    if binary := shutil.which("vale"):
        return Path(binary).resolve()
    for parent in (SKILL_DIR, *SKILL_DIR.parents):
        output = parent / "temp" / "output"
        for install in sorted(output.glob("vale-install-*"), reverse=True):
            for filename in ("vale.exe", "vale") if os.name == "nt" else ("vale",):
                if (binary := install / filename).is_file():
                    return binary.resolve()
    raise WorkflowEnvError("Vale not found. Install Vale and add it to PATH, or set WRITING_SKILL_VALE_BIN.")


def run_vale(binary, arguments, text=None):
    try:
        return subprocess.run(
            [str(binary), *arguments],
            input=text,
            stdin=subprocess.DEVNULL if text is None else None,
            capture_output=True,
            encoding="utf-8",
            timeout=VALE_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkflowEnvError(f"Vale timed out after {VALE_TIMEOUT} seconds.") from exc


def vale_failure(result):
    detail = (result.stderr.strip() or result.stdout.strip())[:500]
    return WorkflowEnvError(f"Vale exited with code {result.returncode}." + (f" {detail}" if detail else ""))


def init(args):
    target = args.file.resolve() if args.file else None
    text = read_text(target) if target is not None else None
    lang = select_language(args.lang, text)
    config = vale_config(lang)
    binary = find_vale(args.vale_bin)
    version = run_vale(binary, ["--version"])
    if version.returncode or not version.stdout.strip():
        raise vale_failure(version)

    references = SKILL_DIR / "references"
    required = [references / "principles.md", references / "rfc-vocabulary.md"]
    if args.scenario != "general":
        required.append(references / "scenarios" / f"{args.scenario}.md")
    required.append(references / "languages" / f"{lang}.md")
    for path in required:
        if not path.is_file():
            raise WorkflowEnvError(f"Required reference not found: {path}")
    state = None
    if args.mode == "revise" and target is not None:
        state = args.state_file.resolve() if args.state_file else baseline_path(target)
        if state == target or (state.exists() and state.samefile(target)):
            raise ArgumentError("--state-file must differ from --file.")
        write_json(state, {
            "schema_version": SCHEMA_VERSION,
            "structure_version": STRUCTURE_VERSION,
            "target_file": str(target),
            "structure": protected_parts(text),
        })
    elif target is not None:
        baseline_path(target).unlink(missing_ok=True)

    return 0, {
        "status": "ok",
        "scenario": args.scenario,
        "mode": args.mode,
        "lang": lang,
        "vale": {
            "available": True,
            "binary": str(binary),
            "version": version.stdout.strip().removeprefix("vale version "),
            "config": str(config),
        },
        "required_references": [str(path) for path in required],
        "target_file": str(target) if target is not None else None,
        "baseline_state_file": str(state) if state is not None else None,
        "next_required_step": "draft_or_revise_then_run_check",
    }


def vale_alerts(binary, config, target, text, ext):
    arguments = ["--no-global", "--config", str(config), "--output=JSON"]
    if target is None:
        arguments.append(f"--ext={ext}")
    else:
        arguments.append(str(target))
    result = run_vale(binary, arguments, text if target is None else None)
    if result.returncode not in (0, 1):
        raise vale_failure(result)

    alerts = {name: [] for name in ("errors", "warnings", "suggestions")}
    try:
        output = json.loads(result.stdout)
        for file, entries in output.items():
            if not isinstance(entries, list):
                raise ValueError("alerts must be an array")
            for entry in entries:
                severity = entry["Severity"].lower()
                alerts[f"{severity}s"].append({
                    "file": file,
                    "line": entry["Line"],
                    "span": entry["Span"],
                    "rule": entry["Check"],
                    "severity": severity,
                    "match": entry["Match"],
                    "message": entry["Message"],
                })
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise WorkflowEnvError(f"Invalid Vale JSON output: {exc}") from exc
    return alerts


def check_structure(args, target, text):
    legacy = False
    if args.source_file:
        before = protected_parts(read_text(args.source_file))
    else:
        baseline = args.baseline
        if baseline is None and target is not None and not args.no_baseline:
            default = baseline_path(target)
            baseline = default if default.is_file() else None
        if baseline is None:
            return {"executed": False, "passed": True, "strict_checks": {}, "advisory_checks": {}}

        state = json.loads(read_text(baseline))
        if not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION:
            raise WorkflowEnvError(f"Unsupported structure baseline: {baseline}")
        structure_version = state.get("structure_version", 1)
        if structure_version not in (1, STRUCTURE_VERSION):
            raise WorkflowEnvError(f"Unsupported structure version in baseline ({baseline}).")
        legacy = structure_version == 1
        before = state.get("structure")

    try:
        after = protected_parts(text)
        if legacy:
            # Older baselines stored raw line endings and omitted repeated spans.
            if before["frontmatter"] is not None:
                before["frontmatter"] = before["frontmatter"].replace("\r\n", "\n")
            after["inline_code"] = sorted(set(after["inline_code"]))
        return compare_structure(before, after, args.strict_headings)
    except (AttributeError, KeyError, TypeError) as exc:
        raise WorkflowEnvError(f"Invalid structure baseline: {exc}") from exc


def check_text(binary, target, text, lang, ext=".md"):
    config = vale_config(lang)
    return str(config), vale_alerts(binary, config, target, text, ext)


def check(args):
    target = args.file.resolve() if args.file else None
    text = read_text(target) if target is not None else sys.stdin.buffer.read().decode("utf-8-sig")
    lang = select_language(args.lang, text)
    config, alerts = check_text(find_vale(args.vale_bin), target, text, lang, args.ext)
    structure = check_structure(args, target, text)
    structure_errors = [
        {"check": name, "message": f"Protected Markdown element changed: {name}."}
        for name, preserved in structure["strict_checks"].items() if not preserved
    ]
    passed = not alerts["errors"] and not structure_errors
    actions = []
    if not passed:
        actions.append("MUST fix all errors (including structure errors) and re-run check.")
    if alerts["warnings"]:
        actions.append("Review each warning against references/rfc-vocabulary.md.")
    return (0 if passed else 1), {
        "status": "ok" if passed else "failed",
        "passed": passed,
        "lang": lang,
        "vale_config": config,
        "summary": {
            "error_count": len(alerts["errors"]),
            "warning_count": len(alerts["warnings"]),
            "suggestion_count": len(alerts["suggestions"]),
            "structure_error_count": len(structure_errors),
        },
        **alerts,
        "structure_check": structure,
        "structure_errors": structure_errors,
        "action_required": " ".join(actions),
    }


def self_test(args):
    binary = find_vale(args.vale_bin)
    fixtures = SKILL_DIR / "tests" / "fixtures"
    results = {}
    for name, lang in (
        ("zh_errors.md", "zh"), ("zh_warnings.md", "zh"),
        ("zh_protected.md", "zh"), ("en_samples.md", "en"),
    ):
        target = fixtures / name
        _, alerts = check_text(binary, target, read_text(target), lang)
        errors, warnings = alerts["errors"], alerts["warnings"]
        rules = {alert["rule"] for group in alerts.values() for alert in group}
        if name == "zh_errors.md":
            passed = {
                "TechnicalWritingZH.Boilerplate", "TechnicalWritingZH.MetaCommentary",
                "TechnicalWritingZH.StackedHedging",
            } <= {alert["rule"] for alert in errors}
        elif name == "zh_warnings.md":
            passed = not errors and {
                "TechnicalWritingZH.RFCModality", "TechnicalWritingZH.RFCEvidence",
                "TechnicalWritingZH.DefensiveNegation", "TechnicalWritingZH.ProcessSlogans",
                "TechnicalWritingZH.EmbeddedList", "TechnicalWritingZH.CustomWarnings",
            } <= {alert["rule"] for alert in warnings}
        elif name == "zh_protected.md":
            passed = not errors and not warnings
        else:
            passed = (
                "AntiDefensiveEN.BoilerplateEN" in rules
                and "AntiDefensiveEN.EmbeddedListEN" in rules
                and any(rule.startswith("Google.") for rule in rules)
            )
        results[name] = {
            "passed": passed, "error_count": len(errors), "warning_count": len(warnings), "rules": sorted(rules),
        }

    passed = all(case["passed"] for case in results.values())
    return (0 if passed else 1), {"status": "ok" if passed else "failed", "passed": passed, "fixtures": results}


def cli():
    parser = JsonArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    setup = subparsers.add_parser("init", help="Resolve references and capture a revision baseline.")
    setup.add_argument("--scenario", choices=SCENARIOS, required=True)
    setup.add_argument("--mode", choices=("draft", "revise", "audit"), required=True)
    setup.add_argument("--file", type=Path)
    setup.add_argument("--state-file", type=Path)

    gate = subparsers.add_parser("check", help="Check a draft with Vale and an optional baseline.")
    source = gate.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path)
    source.add_argument("--stdin", action="store_true")
    baseline = gate.add_mutually_exclusive_group()
    baseline.add_argument("--baseline", type=Path)
    baseline.add_argument("--source-file", type=Path)
    gate.add_argument("--no-baseline", action="store_true", help="Do not load a default baseline for --file.")
    gate.add_argument("--strict-headings", action="store_true")
    gate.add_argument("--ext", default=".md")

    test = subparsers.add_parser("self-test", help="Check the bundled Vale fixtures.")
    for command in (setup, gate):
        command.add_argument("--lang", choices=LANGUAGES, default="auto")
    for command in (setup, gate, test):
        command.add_argument("--vale-bin")
    return parser


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    command = None
    try:
        args = cli().parse_args()
        command = args.command
        execute = {"init": init, "check": check, "self-test": self_test}[command]
        code, result = execute(args)
    except ArgumentError as exc:
        code, result = 2, {"status": "invalid_args", "message": str(exc)}
        if command is None and sys.argv[1:2] in (["init"], ["check"], ["self-test"]):
            command = sys.argv[1]
    except (WorkflowEnvError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        code, result = 2, {"status": "env_error", "message": str(exc)}
    print(json.dumps({"schema_version": SCHEMA_VERSION, "command": command, **result}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
