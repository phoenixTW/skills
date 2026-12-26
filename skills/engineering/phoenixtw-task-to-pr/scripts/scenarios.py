"""Parse, number, require and print the scenarios a task has to prove."""

import re

import policy


KINDS = {"happy": "H", "edge": "E", "failure": "F"}
SECTIONS = {"happy path": ("happy", "Happy path"), "edge case": ("edge", "Edge cases"),
            "failure scenario": ("failure", "Failure scenarios")}
IDENTITY = ("kind", "when", "expect")
LISTED_KEYS = {*IDENTITY, "criteria"}
COMMENT = re.compile(r"^[ \t]*<!--(?:(?!<!--)[\s\S])*?-->|<!--(?:(?!<!--).)*?-->", re.M)
SECTION = re.compile(rf"##\s+({'|'.join(SECTIONS)})", re.I)
MISPLACED = re.compile(rf"\s*#+\s+({'|'.join(SECTIONS)})", re.I)
SECTION_END = re.compile(r"#{1,2}(\s|$)")
ITEM = re.compile(r" {0,2}\d+[.)]\s+(\S.*)")
EMPTY_NOTE = re.compile(r" {0,2}(none|n/a|not applicable)(?!\w)", re.I)
HEADING = re.compile(r"\s*#+\s+(.*)")
SCENARIO_WORD = re.compile(r"\b(scenario|case)s?\b", re.I)
NAME = re.compile(r"(\*\*|__)(.+?)\1(.*)")
LABEL = re.compile(r"(\s+)(?:[-*+]\s+)?(?:\*\*|__)?(setup|action|expected)(?:\*\*|__)?\s*:(?:\*\*|__)?\s*(.*)", re.I)
INLINE_LABEL = re.compile(r"(?<=[.;])\s+(?=(?:Setup|Action|Expected):)")
BULLET = re.compile(r"(\s*)[-*+]\s")


def headings(lines):
    """Yield each heading's number, line, title and whether a numbered item follows."""
    found = [(index, match.group(1).strip()) for index, line in enumerate(lines) if (match := HEADING.match(line))]
    ends = [index for index, _ in found[1:]] + [len(lines)]
    for (index, title), end in zip(found, ends):
        yield index + 1, lines[index], title, any(map(ITEM.match, lines[index + 1:end]))


def check_headings(lines):
    """Refuse a heading whose scenarios would not be read."""
    opened = {found.group(1).lower() for line in lines if (found := SECTION.match(line))}
    for number, line, title, numbered in headings(lines):
        if SECTION.match(line):
            continue
        misplaced = MISPLACED.match(line)
        if misplaced and (numbered or misplaced.group(1).lower() not in opened):
            raise policy.PolicyError(f"blueprint line {number} must be a level-2 heading: {line.strip()}")
        if not misplaced and numbered and SCENARIO_WORD.search(title):
            raise policy.PolicyError(f'blueprint line {number} has scenarios under "{title}"; use Happy path, '
                                     "Edge cases or Failure scenarios")


def blueprint_items(text):
    """Return (kind, first line, further lines) per numbered item, refusing strays."""
    items, section, item = [], None, None
    visible = COMMENT.sub(lambda found: "\n" * found.group().count("\n"), text)
    lines = visible.splitlines()
    for number, line in enumerate(lines, 1):
        opened, start = SECTION.match(line), ITEM.match(line)
        if opened or SECTION_END.match(line):
            section, item = opened and SECTIONS[opened.group(1).lower()], None
        elif not section or not line.strip():
            continue
        elif start:
            item = (section[0], start.group(1).strip(), [])
            items.append(item)
        elif item and line[0].isspace():
            item[2].append(line)
        elif item or not EMPTY_NOTE.match(line):
            raise policy.PolicyError(f'blueprint line {number} under "{section[1]}" is not a numbered scenario: '
                                     f"{line.strip()}")
    check_headings(lines)
    return items


def one_label_per_line(lines):
    """Break `Setup: a. Action: b.` into one indented bullet per label."""
    for line in lines:
        first, *others = INLINE_LABEL.split(line)
        yield first
        indent = line[:len(line) - len(line.lstrip())]
        yield from (f"{indent}- {other}" for other in others)


def labelled(lines):
    """Split an item's indented lines into labelled values and the remaining text."""
    values, rest, current, depth = {}, [], None, 0
    for line in one_label_per_line(lines):
        label, bullet = LABEL.match(line), BULLET.match(line)
        if label:
            current, depth = label.group(2).lower(), len(label.group(1))
            values[current] = [label.group(3)]
            continue
        if bullet and len(bullet.group(1)) <= depth:
            current = None
        (values[current] if current else rest).append(line)
    return {key: one_line(" ".join(value)) for key, value in values.items()}, one_line(" ".join(rest))


def blueprint_scenario(kind, first, lines):
    named = NAME.match(first)
    name, trailing = (named.group(2), named.group(3)) if named else (first, "")
    values, rest = labelled(lines)
    remaining = f"{trailing} {rest}".strip().lstrip("→—–-:> ")
    return {"kind": kind, "when": name.strip(), "expect": values.get("expected") or remaining or name.strip(),
            "criteria": [], "setup": values.get("setup", ""), "action": values.get("action", ""),
            "source": "blueprint"}


def parse_blueprint(text):
    return [blueprint_scenario(*item) for item in blueprint_items(text)]


def is_listed(item, declared):
    if not isinstance(item, dict) or set(item) != LISTED_KEYS or item["kind"] not in tuple(KINDS):
        return False
    criteria = item["criteria"]
    return (all(isinstance(item[key], str) and item[key].strip() for key in ("when", "expect"))
            and isinstance(criteria, list) and bool(criteria) and all(key in declared for key in criteria))


def parse_listed(value, declared):
    """Return the scope file's scenarios, refusing any that is not fully stated."""
    if not isinstance(value, list):
        raise policy.PolicyError("scenario list must be a JSON array")
    for number, item in enumerate(value, 1):
        if not is_listed(item, declared):
            raise policy.PolicyError(f"scenario {number} needs only kind ({', '.join(KINDS)}), non-empty when and "
                                     f"expect, and criteria from {', '.join(declared)}")
    return [{**item, "setup": "", "action": "", "source": "scope"} for item in value]


def numbered(items):
    counts, result = dict.fromkeys(KINDS, 0), []
    for item in items:
        counts[item["kind"]] += 1
        result.append({"id": f"{KINDS[item['kind']]}{counts[item['kind']]}", **item})
    return result


def one_line(value):
    return " ".join(value.split())


def identity(item):
    """Return what makes two scenarios the same one, however they are spaced."""
    return tuple(one_line(item[key]) for key in IDENTITY)


def check_distinct(items):
    """Refuse two scenarios that a reader could not tell apart."""
    seen = {}
    for item in items:
        first = seen.setdefault(identity(item), item["id"])
        if first != item["id"]:
            raise policy.PolicyError(f"scenarios {first} and {item['id']} read the same; "
                                     "make the name or expected result different")


def text_line(item):
    return f"{item['id']} {item['kind']}: {one_line(item['when'])} -> {one_line(item['expect'])}"


def sentence(value):
    return f"{one_line(value).rstrip('.')}."


def expectation_section(items):
    """Return the expectation's list of scenarios Kiwi has to report."""
    if not items:
        return ""
    lines = []
    for item in items:
        parts = [sentence(item["when"])]
        parts += [f"{label}: {sentence(item[key])}" for label, key in
                  (("Setup", "setup"), ("Action", "action"), ("Expected", "expect")) if item[key]]
        lines.append(f"- {item['id']} ({item['kind']}): {' '.join(parts)}\n")
    return ("\n## Required scenarios\n\nReport each one under exactly this id, as a required scenario.\n\n"
            + "".join(lines))


def gap(run):
    """Return why this run's scenarios are not enough, or an empty string."""
    scope = run["scope"]
    if run["profile"].get("name") == "fast" or "scenarios" not in scope:
        return ""
    items = scope["scenarios"]
    if not items:
        return "scenarios: list at least one happy, edge or failure scenario"
    if any(item["source"] == "blueprint" for item in items):
        return ""
    covered = {key for item in items for key in item["criteria"]}
    missing = [item["id"] for item in scope["acceptance"] if item["id"] not in covered]
    return f"scenarios: nothing covers {', '.join(missing)}" if missing else ""
