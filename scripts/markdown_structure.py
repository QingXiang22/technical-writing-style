"""Extract the Markdown elements protected by the writing workflow."""

import re


FRONTMATTER = re.compile(r"\A---\r?\n(?:[^\n]*\n)*?---(?:\r?\n|\Z)")
FENCE = re.compile(r"^ {0,3}(`{3,}(?!`)(?=[^`]*$)|~{3,})")
QUOTE = re.compile(r"^ {0,3}>[ \t]?")
LIST_MARKER = re.compile(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)]) {1,4}")
TICKS = re.compile(r"`+")
ESCAPED = re.compile(r"\\[!-/:-@\[-`{-~]")
LINK_START = re.compile(r"(?<!\\)\]\([ \t\n]*")
LINK_DESTINATION = re.compile(r"\\[^\n]|[()]|[ \t\n]")
LINK_END = re.compile(r"""(?:\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\([^()]*\)))?\s*\)""")
HTML_TAG = re.compile(r"""<[A-Za-z][\w:-]*(?=[\s/>])(?:[^<>"']|"[^"]*"|'[^']*')*>""")
HTML_ATTRIBUTE = re.compile(r"""\s+([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'`=<>]+)))?""")
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
ORDERED_STEP = re.compile(r"^[ \t]*(?:[-+*][ \t]+)?[0-9]{1,9}[.)](?=[ \t]|$)")
TABLE_DIVIDER = re.compile(r":?-+:?")
COMMENT = re.compile(r"<!--[\s\S]*?(?:-->|\Z)")


def blank(match):
    return re.sub(r"[^\r\n]", " ", match.group())


def quote_content(line):
    depth = 0
    while match := QUOTE.match(line):
        line = line[match.end():]
        depth += 1
    return depth, line


def without_fences(text):
    blocks, prose, block = [], [], []
    fence = ""
    list_indent = 0
    for line in text.replace("\r\n", "\n").splitlines(keepends=True):
        depth, content = quote_content(line)
        if block and depth != fence_depth:
            blocks.append("".join(block))
            block = []
        if block:
            block.append(line)
            prose.append("\n" if line.endswith("\n") else "")
            if re.fullmatch(rf" {{{list_indent},{list_indent + 3}}}{fence[0]}{{{len(fence)},}}[ \t]*\n?", content):
                blocks.append("".join(block))
                block = []
        else:
            marker = LIST_MARKER.match(content)
            list_indent = marker.end() if marker else 0
            if match := FENCE.match(content[list_indent:]):
                fence, fence_depth = match[1], depth
                block.append(line)
                prose.append("\n" if line.endswith("\n") else "")
            else:
                prose.append(line)
    if block:
        blocks.append("".join(block))
    return "".join(prose), blocks


def without_inline_code(text):
    spans, prose = [], []
    for block in re.split(r"(\n[ \t]*\n)", text):
        ticks = list(TICKS.finditer(block))
        escaped = {match.start() + 1 for match in ESCAPED.finditer(block) if match.group() == r"\`"}
        # Index the next matching run so unmatched delimiters do not require rescanning.
        next_run, next_index = {}, {}
        for index in range(len(ticks) - 1, -1, -1):
            length = len(ticks[index].group())
            if length in next_run:
                next_index[index] = next_run[length]
            next_run[length] = index
        cursor = index = 0
        while index < len(ticks):
            opener = ticks[index]
            if index not in next_index or opener.start() in escaped:
                index += 1
                continue
            index = next_index[index]
            closer = ticks[index]
            spans.append(block[opener.end():closer.start()])
            prose.append(block[cursor:opener.start()])
            prose.append(re.sub(r"[^\n]", " ", block[opener.start():closer.end()]))
            cursor = closer.end()
            index += 1
        prose.append(block[cursor:])
    return "".join(prose), sorted(spans)


def prose_text(text):
    prose, _ = without_fences(text)
    prose, _ = without_inline_code(prose)
    return prose


def link_targets(text):
    targets = []
    for start in LINK_START.finditer(text):
        begin = start.end()
        angle = re.match(r"<((?:\\.|[^<>\n\\])*)>", text[begin:]) if text[begin:begin + 1] == "<" else None
        if angle:
            if LINK_END.match(text, begin + angle.end()):
                targets.append(angle[1])
            continue
        depth = 0
        for token in LINK_DESTINATION.finditer(text, begin):
            if token.group() == "(":
                depth += 1
            elif token.group() == ")" and depth:
                depth -= 1
            elif len(token.group()) == 1:
                if depth == 0 and LINK_END.match(text, token.start()):
                    targets.append(text[begin:token.start()])
                break
    return sorted(targets)


def table_row_count(lines):
    def cells(line):
        line = ESCAPED.sub(blank, line).strip()
        return line.strip("|").split("|") if "|" in line else []

    rows = 0
    for index in range(1, len(lines)):
        divider = cells(lines[index])
        if not divider or not all(TABLE_DIVIDER.fullmatch(cell.strip()) for cell in divider):
            continue
        if len(cells(lines[index - 1])) != len(divider):
            continue
        rows += 1  # Header row; the delimiter is not a content row.
        for line in lines[index + 1:]:
            if not cells(line):
                break
            rows += 1
    return rows


def protected_parts(text):
    frontmatter = FRONTMATTER.match(text)
    body = text[frontmatter.end():] if frontmatter else text
    body, fences = without_fences(body)
    prose, inline_code = without_inline_code(body)
    prose = COMMENT.sub(blank, prose)
    headings, levels, ids = [], [], []
    for tag in HTML_TAG.finditer(prose):
        for attribute in HTML_ATTRIBUTE.finditer(tag.group()):
            if attribute[1].lower() == "id":
                ids.extend(value for value in attribute.groups()[1:] if value is not None)
    source_lines = [quote_content(line)[1] for line in body.split("\n")]
    prose_lines = [quote_content(line)[1] for line in prose.split("\n")]
    for index, line in enumerate(prose_lines):
        if match := ATX.match(line):
            levels.append(len(match[1]))
            headings.append(source_lines[index])
        elif index and (match := SETEXT.fullmatch(line)):
            previous = prose_lines[index - 1]
            if previous.strip() and not (ATX.match(previous) or ORDERED_STEP.match(previous)):
                levels.append(1 if match[1][0] == "=" else 2)
                headings.append("\n".join(source_lines[index - 1:index + 1]))
    return {
        "frontmatter": frontmatter.group().replace("\r\n", "\n") if frontmatter else None,
        "fenced_code": fences,
        "inline_code": inline_code,
        "link_targets": link_targets(prose),
        "explicit_ids": sorted(ids),
        "headings": headings,
        "heading_levels": levels,
        "table_row_count": table_row_count(prose_lines),
        "ordered_step_count": sum(bool(ORDERED_STEP.match(line)) for line in prose_lines),
    }


def compare_structure(before, after, strict_headings):
    keys = ("frontmatter", "fenced_code", "inline_code", "link_targets", "explicit_ids")
    strict = {key: before[key] == after[key] for key in keys}
    heading_key = "headings" if strict_headings else "heading_levels"
    strict["headings"] = before[heading_key] == after[heading_key]
    advisory = {
        key: {"before": before[key], "after": after[key], "passed": before[key] == after[key]}
        for key in ("table_row_count", "ordered_step_count")
    }
    return {
        "executed": True,
        "passed": all(strict.values()),
        "strict_checks": strict,
        "advisory_checks": advisory,
    }
