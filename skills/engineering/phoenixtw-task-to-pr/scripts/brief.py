"""Build a bounded, fresh-context brief for one model worker."""

from pathlib import Path

import scenarios


SKILL_DIR = Path(__file__).resolve().parents[1]
COMPANIONS = {
    "implement_routine": ("coding-standards", "tdd"),
    "implement_complex": ("coding-standards", "tdd", "codebase-design"),
    "mechanical": (),
    "review": ("code-review",),
    "review_critical": ("code-review",),
    "plan_review": (),
    "qa": ("qa",),
}
ROLE_RULES = {
    "implement": [
        "Follow the repository's own instructions (AGENTS.md, CLAUDE.md, CONTRIBUTING) first.",
        "The test seams below are confirmed; do not ask about them again.",
        "Edit only inside the worktree. Run targeted checks as you work.",
        "Leave the changes uncommitted. Do not push, open a PR or change the run record.",
        "Finish with the files changed, the commands run and their exit codes.",
    ],
    "review": [
        "Review the full diff on two axes, Standards and Spec, using the code-review briefs.",
        "Report a finding only with a location, trigger, consequence, fix and severity P0-P3.",
        "Do not repeat a rejected finding unless you can refute its recorded evidence.",
        "Set reviewed_head to the Head above. Use verdict clean only with no findings.",
        "In uncovered, name each behaviour this diff changes that no scenario covers; report it as a finding too "
        "when leaving it unproven is a real risk. Otherwise return uncovered empty.",
    ],
    "plan": [
        "No code for this plan exists yet: judge the plan, not an implementation.",
        "Would following it meet every acceptance criterion and constraint? Read the code it names.",
        "Report P0 or P1 only when following the plan would break a criterion, lose data, open a security "
        "hole or contradict the repository.",
        "Check each assumption against the repository and the requirements.",
        "Report a missing happy, edge or failure scenario that the criteria need as a finding.",
        "Set reviewed_head to the Head above. Use verdict clean only with no findings.",
    ],
    "qa": [
        "Run the qa skill's certification on exactly the Head above.",
        "Keep application source unchanged and write every artifact into the artifact directory.",
        "Use the expectation file byte for byte as the report's blueprint snapshot.",
        "Report every required scenario of the expectation file under its given id, as required.",
    ],
}
TEST_RULE = "Write an automated test for each scenario below, asserting its expected outcome."


def companion_path(name):
    """Find a sibling skill in an installed or repository layout."""
    for candidate in (SKILL_DIR.parent / name, *sorted(SKILL_DIR.parents[1].glob(f"*/{name}"))):
        if (candidate / "SKILL.md").is_file():
            return candidate / "SKILL.md"
    return None


def section(title, lines):
    return f"## {title}\n" + "\n".join(f"- {line}" for line in lines) + "\n" if lines else ""


def finding_line(finding):
    text = f"{finding['id']} [{finding.get('severity') or finding['gate']}] {finding['detail']}"
    return f"{text} (evidence: {finding['evidence']})" if finding["evidence"] else text


def brief_kind(role):
    if role == "plan_review":
        return "plan"
    return "review" if role.startswith("review") else "qa" if role == "qa" else "implement"


def build_brief(run, role, budget, *, head, inputs, notes=(), extra=()):
    """Return the brief and whether its required content alone exceeds budget."""
    kind = brief_kind(role)
    worktree = run["repo"]["worktree"] or (run["repo"]["path"] if kind == "plan" else "")
    blueprint = "Blueprint under review" if kind == "plan" else "Accepted blueprint"
    scope = run["scope"]
    findings = {status: [finding_line(f) for f in run["findings"] if f["status"] == status]
                for status in ("open", "rejected", "fixed")}
    skills = [str(path) for path in map(companion_path, COMPANIONS[role]) if path]
    if kind == "review":
        rules = companion_path("critique")
        if rules:
            assessment = rules.parent / "references/assessment.md"
            skills.append(str(assessment if assessment.is_file() else rules))
    listed = [] if kind == "qa" else [scenarios.text_line(item) for item in scope.get("scenarios", [])]
    ruled = ROLE_RULES[kind] + ([TEST_RULE] if kind == "implement" and listed else [])
    header = [f"# {role}: {run['task']['title'] or run['task']['id']}",
              f"Task: {run['task']['id']}", f"Worktree: {worktree}",
              f"Base: {run['repo']['base_sha']}", f"Head: {head}", ""]
    required = [
        "\n".join(header),
        section("Acceptance criteria", [f"{item['id']}: {item['text']}" for item in scope["acceptance"]]),
        section("Constraints", scope["constraints"]),
        section("Scenarios", listed),
        section("Assumptions made without the user", scope.get("assumptions", [])),
        section("Test seams", scope["seams"]),
        section("Mandatory checks", scope["checks"]),
        section("Context (read what you need)",
                [f"{ref['path']}: {ref['why']}" for ref in scope["context_refs"]]
                + [f"Full requirements: {inputs / 'requirements.md'}"]
                + ([f"{blueprint}: {inputs / 'blueprint.md'}"] if scope["blueprint"]["path"] else [])),
        section("Read these skills", skills),
        section("Open findings", findings["open"]),
        section("Rejected findings", findings["rejected"]),
        section("Rules", ruled),
        *extra,
    ]
    text = "\n".join(part for part in required if part)
    over = len(text) > budget
    for optional in (section("Notes", list(notes)), section("Fixed findings", findings["fixed"])):
        if optional and len(text) + len(optional) + 1 <= budget:
            text = f"{text}\n{optional}"
    return text, over
