#!/usr/bin/env python3
"""Check task-to-PR splits: one run per part, its gates and the parent that covers them."""

import json
import unittest

from task_to_pr_sandbox import Sandbox


FILES = {"docs/upload.md": "message: uplaod\n", "app/quote.py": "quantity = 0\n",
         "tests/test_quote.py": "assert True\n", "docs/plan.md": "Accepted plan\n"}
CRITERIA = ["upload message is spelled right", "quantity 0 is rejected"]
CHANGES = ("--change", "docs/upload.md:2", "--change", "app/quote.py:10", "--change", "tests/test_quote.py:12")
TYPO = {"id": "typo", "title": "Fix upload message", "requirements": "Spell upload right.",
        "acceptance": ["AC1"], "files": ["docs/upload.md"], "cosmetic": True}
LIMIT = {"id": "limit", "title": "Reject quantity 0", "requirements": "Reject a zero quantity.",
         "acceptance": ["AC2"], "files": ["app/quote.py", "tests/test_quote.py"], "flags": ["money"]}


def parent(box, task="T1", flags=("--flag", "money"), local=False, **scope):
    box.ok("init", "--auto", "--title", "Two changes", "--source", "ticket", *(["--local"] if local else []), task=task)
    result = box.scope(task=task, acceptance=CRITERIA, **scope)
    box.case.assertEqual(result.returncode, 0, result.stderr)
    box.ok("profile", *CHANGES, *flags, task=task)


def split_file(box, parts):
    path = box.stage / "split.json"
    path.write_text(parts if isinstance(parts, str) else json.dumps({"parts": parts}))
    return str(path)


def split(box, *parts, task="T1"):
    return box.ok("split", "--file", split_file(box, list(parts or (LIMIT, TYPO))), task=task)


def run_dir(box, task):
    return box.record_path(task).parent


def records(box):
    """Return every file of every run, so a refusal can be shown to have written nothing."""
    return {str(path.relative_to(box.stage)): path.read_bytes()
            for path in (box.stage / "runs").rglob("*") if path.is_file() and path.name != "lock"}


def refusals(box, cases):
    """Run each (task, parts) split and return the refusals."""
    return [box.refused("split", "--file", split_file(box, parts), task=task) for task, parts in cases]


def changed(part, **changes):
    return {**part, **changes}


def scenario(key, kind, criterion):
    """Return the stored scenario the sandbox lists by default for one criterion."""
    return {"id": key, "kind": kind, "when": f"{criterion} is checked", "expect": criterion, "criteria": ["AC1"],
            "setup": "", "action": "", "source": "scope"}


def listed(kind, criterion):
    return {"kind": kind, "when": f"{criterion} is checked", "expect": criterion}


def work(box, task, files):
    """Approve one part and have the fake implementer write files in its own worktree."""
    box.ok("approve", task=task)
    path = box.isolate(task)
    box.fake(claude={"write": files})
    box.ok("dispatch", "--role", "implement", task=task)
    box.commit({}, cwd=path)
    box.ok("verify", task=task)
    if box.record(task)["profile"]["name"] != "fast":
        box.ok("dispatch", "--role", "review", task=task)
        box.case.assertEqual(box.certify(task=task).returncode, 0)
    return path


class SplitTest(unittest.TestCase):
    def test_split_creates_one_run_per_part_lightest_first(self):
        box = Sandbox(self, files=FILES)
        parent(box, blueprint="docs/plan.md", assumptions=["messages are English"])
        base = box.record()

        output = split(box)

        typo, limit = box.record("T1-typo"), box.record("T1-limit")
        scopes = [run_dir(box, name) / "scope.json" for name in ("T1-typo", "T1-limit")]
        self.assertEqual(output, f"T1-typo: fast, scope {scopes[0]}\nT1-limit: critical, scope {scopes[1]}\n")
        self.assertEqual(box.record()["split"], {"parts": ["T1-typo", "T1-limit"]})
        self.assertEqual(
            [(part["task"], part["auto"], part["repo"], part["part"]) for part in (typo, limit)],
            [({"id": "T1-typo", "source": "ticket", "title": "Fix upload message"}, True, base["repo"],
              {"of": "T1", "files": ["docs/upload.md"],
               "siblings": {"app/quote.py": "T1-limit", "tests/test_quote.py": "T1-limit"},
               "acceptance": [CRITERIA[0]], "checks": ["true"], "scenarios": [listed("happy", CRITERIA[0])]}),
             ({"id": "T1-limit", "source": "ticket", "title": "Reject quantity 0"}, True, base["repo"],
              {"of": "T1", "files": ["app/quote.py", "tests/test_quote.py"],
               "siblings": {"docs/upload.md": "T1-typo"},
               "acceptance": [CRITERIA[1]], "checks": ["true"], "scenarios": [listed("edge", CRITERIA[1])]})])
        shared = {key: base["scope"][key] for key in ("seams", "checks", "context_refs", "dependencies",
                                                      "assumptions", "blueprint")}
        self.assertEqual(
            [{key: value for key, value in part["scope"].items() if key != "sha256"} for part in (typo, limit)],
            [{"requirements": "Spell upload right.", "acceptance": [{"id": "AC1", "text": CRITERIA[0]}],
              "constraints": ["no new deps",
                              "Another part owns app/quote.py, tests/test_quote.py; leave them unchanged"],
              "scenarios": [scenario("H1", "happy", CRITERIA[0])], **shared},
             {"requirements": "Reject a zero quantity.", "acceptance": [{"id": "AC1", "text": CRITERIA[1]}],
              "constraints": ["no new deps", "Another part owns docs/upload.md; leave them unchanged"],
              "scenarios": [scenario("E1", "edge", CRITERIA[1])], **shared}])
        self.assertEqual(
            [tuple(part["profile"][key] for key in ("name", "estimate", "flags")) for part in (typo, limit)],
            [("fast", [["docs/upload.md", 2]], []),
             ("critical", [["app/quote.py", 10], ["tests/test_quote.py", 12]], ["money"])])

    def test_part_scope_file_reproduces_the_part_scope(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        before = box.record("T1-limit")["scope"]

        output = box.ok("scope", "--file", str(run_dir(box, "T1-limit") / "scope.json"), task="T1-limit")

        written = sorted(str(path.relative_to(run_dir(box, "T1-limit")))
                         for path in run_dir(box, "T1-limit").glob("*/*.md"))
        self.assertEqual(output, f"scope {before['sha256'][:12]}: unchanged\n"
                                 f"E1 edge: {CRITERIA[1]} is checked -> {CRITERIA[1]}\n")
        self.assertEqual(box.record("T1-limit")["scope"], before)
        self.assertEqual(written, ["inputs/requirements.md", "qa/expectation.md"])

    def test_parent_shows_each_part_with_its_next_stage(self):
        box = Sandbox(self, files=FILES)
        parent(box, local=True)
        split(box)

        first = (box.ok("status"), box.status(), box.ok("init"))
        box.ok("block", "--reason", "staging is down", task="T1-typo")
        second = (box.ok("status"), box.status()["next"])
        box.ok("block", "--reason", "no key", task="T1-limit")
        third = (box.ok("status"), box.status()["next"])

        listing = ("mode: auto\nprofile: split\nT1-typo: fast, next: plan\nT1-limit: critical, next: plan\n"
                   "next: T1-typo\n")
        self.assertEqual((first[0], first[2]), (listing, f"resumed {run_dir(box, 'T1')}\n{listing}"))
        self.assertEqual(first[1], {
            "profile": "split", "auto": True, "next": "T1-typo",
            "parts": [{"id": "T1-typo", "profile": "fast", "next": "plan", "blockers": []},
                      {"id": "T1-limit", "profile": "critical", "next": "plan", "blockers": []}]})
        self.assertEqual(second, ("mode: auto\nprofile: split\nT1-typo: fast, next: plan, blocked: staging is down\n"
                                  "T1-limit: critical, next: plan\nnext: T1-limit\n", "T1-limit"))
        self.assertEqual((third[1], third[0].splitlines()[-1]), ("blocked", "next: blocked"))

    def test_parent_gate_and_report_cover_every_part(self):
        box = Sandbox(self, files=FILES)
        parent(box, flags=(), local=True)
        split(box, {**LIMIT, "flags": []}, TYPO)
        work(box, "T1-typo", {"docs/upload.md": "message: upload\n"})

        early = (box.run("gate"), box.ok("report"))
        work(box, "T1-limit", {"app/quote.py": "quantity = 1\n"})
        gate, report, status = box.run("gate"), box.ok("report"), box.ok("status")

        parts = [box.ok("report", task=task).rstrip() for task in ("T1-typo", "T1-limit")]
        self.assertEqual((early[0].returncode, early[0].stdout, early[0].stderr),
                         (1, "", "T1-limit: missing: approval of the current scope\n"
                                 "T1-limit: missing: isolated worktree\n"))
        self.assertEqual(early[1].splitlines()[:3],
                         ["# Two changes", "Result: incomplete, not verified", "Profile: split"])
        self.assertEqual((gate.returncode, gate.stderr, gate.stdout),
                         (0, "", "T1-typo: gate passed: documentation only, checks passed, not Kiwi certified "
                                 "(local, unpublished)\n"
                                 "T1-limit: gate passed: Kiwi CERTIFIED (local, unpublished)\n"))
        header = "# Two changes\nResult: every part passed its profile's gates (local, unpublished)\nProfile: split"
        self.assertEqual(report, "\n\n".join([header, *parts]) + "\n")
        self.assertEqual(status, "mode: auto\nprofile: split\nT1-typo: fast, next: passed\n"
                                 "T1-limit: standard, next: passed\nnext: finish\n")

    def test_split_file_that_is_not_an_exact_partition_writes_nothing(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        listed = "needs a non-empty list of strings for"
        cases = (
            ("not json", "cannot read split file"),
            ("[]", "split file needs a list of at least two parts"),
            ('{"parts": 5}', "split file needs a list of at least two parts"),
            ([TYPO], "split file needs a list of at least two parts"),
            ([TYPO, "limit"], "each part must be a JSON object"),
            ([TYPO, changed(LIMIT, id="a/b")], "part id may use letters, digits, dot, dash and underscore: 'a/b'"),
            ([TYPO, changed(LIMIT, id=5)], "part id may use letters, digits, dot, dash and underscore: 5"),
            ([TYPO, changed(LIMIT, id="TYPO")], "part ids must be unique: TYPO"),
            ([TYPO, changed(LIMIT, title=" ")], "part limit needs non-empty title text"),
            ([TYPO, changed(LIMIT, requirements=None)], "part limit needs non-empty requirements text"),
            ([TYPO, changed(LIMIT, acceptance=[])], f"part limit {listed} acceptance"),
            ([TYPO, changed(LIMIT, acceptance=[["AC2"]])], f"part limit {listed} acceptance"),
            ([TYPO, changed(LIMIT, files="app/quote.py")], f"part limit {listed} files"),
            ([TYPO, changed(LIMIT, flags="money")], "part limit flags must be a list of non-empty strings"),
            ([TYPO, changed(LIMIT, flags=[{}])], "part limit flags must be a list of non-empty strings"),
            ([TYPO, changed(LIMIT, cosmetic="no")], "part limit cosmetic must be true or false"),
            ([TYPO, changed(LIMIT, acceptance=["AC1"])], "no part has criterion AC2"),
            ([TYPO, changed(LIMIT, acceptance=["AC1", "AC2"])], "more than one part has criterion AC1"),
            ([TYPO, changed(LIMIT, acceptance=["AC2", "AC9"])], "the parent never declared criterion AC9"),
            ([TYPO, changed(LIMIT, files=["app/quote.py"])], "no part has file tests/test_quote.py"),
            ([TYPO, changed(LIMIT, files=[*LIMIT["files"], "docs/upload.md"])],
             "more than one part has file docs/upload.md"),
            ([TYPO, changed(LIMIT, files=[*LIMIT["files"], "app.py"])], "the parent never declared file app.py"),
            ([TYPO, changed(LIMIT, files=[*LIMIT["files"], "./docs/upload.md"])],
             "more than one part has file docs/upload.md"),
            ([TYPO, changed(LIMIT, files=["/app/quote.py"])], "not a file path inside the repository: '/app/quote.py'"),
            ([TYPO, changed(LIMIT, files=["app/../../quote.py"])],
             "not a file path inside the repository: 'app/../../quote.py'"),
            ([TYPO, changed(LIMIT, flags=[])], "no part has flag money"),
            ([TYPO, changed(LIMIT, flags=["money", "auth"])], "the parent never declared flag auth"),
        )
        before = records(box)

        outputs = refusals(box, [("T1", parts) for parts, _ in cases])

        self.assertEqual([("refused:" in output, message in output, "Traceback" in output)
                          for output, (_, message) in zip(outputs, cases)],
                         [(True, True, False)] * len(cases), outputs)
        self.assertEqual(records(box), before)

    def test_parent_that_cannot_be_split_writes_nothing(self):
        box = Sandbox(self, files=FILES)
        box.ok("init", task="manual")
        box.scope(task="manual", acceptance=CRITERIA)
        box.ok("profile", *CHANGES, "--flag", "money", task="manual")
        box.ok("init", "--auto", task="empty")
        box.ok("init", "--auto", task="unprofiled")
        box.scope(task="unprofiled", acceptance=CRITERIA)
        parent(box, task="chosen", flags=("--flag", "money", "--override", "critical"))
        parent(box, task="approved", flags=())
        box.ok("approve", task="approved")
        parent(box, task="isolated", flags=())
        box.ok("approve", task="isolated")
        box.isolate("isolated")
        box.scope(task="isolated", acceptance=CRITERIA, constraints=[])
        parent(box, task="done")
        split(box, task="done")
        parent(box, task="taken")
        box.ok("init", task="taken-limit")
        parent(box, task="stopped")
        box.ok("block", "--reason", "which limit?", task="stopped")
        cases = (("stopped", "stopped is blocked: which limit?; unblock it before splitting"),
                 ("manual", "only an auto run can be split"), ("empty", "record the current scope first"),
                 ("unprofiled", "record the profile before splitting"),
                 ("chosen", "the user chose critical for the whole task"),
                 ("approved", "approved is already approved; split before approve"),
                 ("isolated", "isolated already has a worktree or implementation; split before workspace"),
                 ("done", "done is already split into done-typo, done-limit"),
                 ("done-typo", "done-typo is a part of done; it cannot be split again"),
                 ("taken", "taken-limit already has a run; use a new part id"))
        before = records(box)

        outputs = refusals(box, [(task, [TYPO, LIMIT]) for task, _ in cases])

        self.assertEqual(outputs, [f"refused: {message}\n" for _, message in cases])
        self.assertEqual(records(box), before)

    def test_split_that_does_not_separate_profiles_writes_nothing(self):
        box = Sandbox(self, files=FILES)
        parent(box, task="same", flags=())
        parent(box, task="large", flags=())
        box.ok("profile", "--change", "docs/upload.md:2", "--change", "app/quote.py:400",
               "--change", "tests/test_quote.py:399", task="large")
        cases = (("same", [changed(TYPO, cosmetic=False), changed(LIMIT, flags=[])],
                  "every part is standard; run them as one task"),
                 ("large", [TYPO, changed(LIMIT, flags=[])], "the split lowers the task from critical to standard"))
        before = records(box)

        outputs = refusals(box, [(task, parts) for task, parts, _ in cases])

        self.assertEqual(outputs, [f"refused: {message}\n" for _, _, message in cases])
        self.assertEqual(records(box), before)

    def test_part_that_changes_a_sibling_file_fails_its_gate(self):
        box = Sandbox(self, files=FILES)
        parent(box, local=True)
        split(box)
        path = work(box, "T1-typo", {"docs/upload.md": "message: upload\n"})
        box.commit({"app/quote.py": "quantity = 1\n"}, cwd=path)
        (path / "tests/test_quote.py").write_text("assert False\n")

        output = box.run("gate", task="T1-typo").stderr

        self.assertEqual([line for line in output.splitlines() if "belongs to" in line],
                         ["app/quote.py belongs to T1-limit", "tests/test_quote.py belongs to T1-limit"])

    def test_dot_prefixed_paths_still_guard_sibling_files(self):
        box = Sandbox(self, files=FILES)
        parent(box, local=True)
        box.ok("profile", "--change", "./docs/upload.md:2", "--change", "./app/quote.py:10",
               "--change", "tests//test_quote.py:12")
        split(box, changed(TYPO, files=["./docs/upload.md"]),
              changed(LIMIT, files=["app/./quote.py", "./tests/test_quote.py"]))
        path = work(box, "T1-typo", {"docs/upload.md": "message: upload\n"})
        box.commit({"app/quote.py": "quantity = 1\n"}, cwd=path)

        output = box.run("gate", task="T1-typo").stderr

        self.assertEqual([line for line in output.splitlines() if "belongs to" in line],
                         ["app/quote.py belongs to T1-limit"])

    def test_part_scope_must_keep_what_the_split_assigned(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        before = records(box)

        assigned = json.loads((run_dir(box, "T1-limit") / "scope.json").read_text())

        results = [box.scope(task="T1-limit", acceptance=["quantity 0 is logged"]),
                   box.scope(task="T1-limit", acceptance=[CRITERIA[1]], checks=["echo ok"])]
        untouched = records(box)
        added = box.scope(task="T1-limit", acceptance=[CRITERIA[1], "it is logged"], checks=["true", "echo ok"],
                          scenarios=assigned["scenarios"])

        self.assertEqual([(result.returncode, result.stderr) for result in results],
                         [(1, f"refused: T1-limit must keep its assigned criterion: {CRITERIA[1]}\n"),
                          (1, "refused: T1-limit must keep its assigned check: true\n")])
        self.assertEqual(untouched, before)
        self.assertEqual((added.returncode, added.stderr), (0, ""))

    def test_part_record_without_assigned_keys_takes_any_scope(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        record = box.record("T1-limit")
        del record["part"]["acceptance"], record["part"]["checks"], record["part"]["scenarios"]
        box.record_path("T1-limit").write_text(json.dumps(record))

        result = box.scope(task="T1-limit", acceptance=["quantity 0 is logged"], checks=["echo ok"])

        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_user_chosen_parent_stays_unsplittable_after_profile_is_rerun(self):
        box = Sandbox(self, files=FILES)
        parent(box, flags=("--override", "critical"))
        box.ok("profile")

        output = box.refused("split", "--file", split_file(box, [TYPO, LIMIT]))

        self.assertEqual(output, "refused: the user chose critical for the whole task\n")

    def test_published_split_reports_that_every_part_passed(self):
        box = Sandbox(self, files=FILES)
        parent(box, flags=())
        split(box, {**LIMIT, "flags": []}, TYPO)
        for number, task, files in ((7, "T1-typo", {"docs/upload.md": "message: upload\n"}),
                                    (8, "T1-limit", {"app/quote.py": "quantity = 1\n"})):
            path = work(box, task, files)
            box.git("push", "-q", "origin", f"feat/{task}", cwd=path)
            box.ok("pr", "--number", str(number), "--url", f"https://example.invalid/pull/{number}",
                   "--head", box.git("rev-parse", "HEAD", cwd=path), task=task)

        output = box.ok("report")

        self.assertEqual(output.splitlines()[:3],
                         ["# Two changes", "Result: every part passed its profile's gates", "Profile: split"])

    def test_parent_gate_passes_when_every_part_pr_was_merged(self):
        box = Sandbox(self, files=FILES)
        parent(box, flags=())
        split(box, {**LIMIT, "flags": []}, TYPO)
        for number, task, files in ((7, "T1-typo", {"docs/upload.md": "message: upload\n"}),
                                    (8, "T1-limit", {"app/quote.py": "quantity = 1\n"})):
            path = work(box, task, files)
            box.git("push", "-q", "origin", f"feat/{task}", cwd=path)
            box.ok("pr", "--number", str(number), "--url", f"https://example.invalid/pull/{number}",
                   "--head", box.git("rev-parse", "HEAD", cwd=path), task=task)
        box.fake(gh={"pr_state": "MERGED", "pr_base": "main"})
        before = len(box.gh_calls())

        result = box.run("gate")

        viewed = [call["argv"][2] for call in box.gh_calls()[before:] if call["argv"][1] == "view"]
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(sorted(viewed), ["https://example.invalid/pull/7", "https://example.invalid/pull/8"])

    def test_undo_returns_the_parent_to_one_task_and_blocks_the_parts(self):
        box = Sandbox(self, files=FILES)
        parent(box, blueprint="docs/plan.md")
        split(box)

        output = box.ok("split", "--undo", "--reason", "limit needs the message")
        status = box.status()
        box.ok("review-plan")
        box.ok("approve")
        again = box.refused("split", "--file", split_file(box, [TYPO, LIMIT]))

        blockers = [box.record(task)["blockers"] for task in ("T1-typo", "T1-limit")]
        self.assertEqual(output, "split undone: T1 runs as one task; blocked T1-typo, T1-limit\n")
        self.assertNotIn("split", box.record())
        self.assertEqual(blockers, [["superseded by T1: limit needs the message"]] * 2)
        self.assertEqual((status["profile"], status["next"], status["blockers"]), ("critical", "plan", []))
        self.assertEqual(again, "refused: T1 is already approved; split before approve\n")

    def test_superseded_part_stays_blocked(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        box.ok("split", "--undo", "--reason", "wrong parts")

        output = box.refused("unblock", "--reason", "carry on", task="T1-typo")

        self.assertEqual(output, "refused: T1-typo was superseded; continue T1\n")
        self.assertEqual(box.record("T1-typo")["blockers"], ["superseded by T1: wrong parts"])

    def test_splitting_again_after_undo_needs_new_part_ids(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        box.ok("split", "--undo", "--reason", "wrong parts")

        reused = box.refused("split", "--file", split_file(box, [TYPO, LIMIT]))
        fresh = split(box, changed(TYPO, id="typo2"), changed(LIMIT, id="limit2"))

        self.assertEqual(reused, "refused: T1-typo already has a run; use a new part id\n")
        self.assertEqual((len(fresh.splitlines()), box.record()["split"]),
                         (2, {"parts": ["T1-typo2", "T1-limit2"]}))

    def test_refused_undo_writes_nothing(self):
        box = Sandbox(self, files=FILES)
        parent(box, task="whole")
        parent(box)
        split(box)
        box.ok("approve", task="T1-typo")
        box.isolate("T1-typo")
        box.ok("pr", "--number", "7", "--url", "https://example.invalid/pull/7", "--head", "abc", task="T1-typo")
        cases = (("whole", ("--reason", "x"), "whole is not split"),
                 ("T1", (), "undoing a split needs --reason"),
                 ("T1", ("--reason", " "), "undoing a split needs --reason"),
                 ("T1", ("--reason", "x"), "T1-typo has a PR recorded; the split cannot be undone"))
        before = records(box)

        outputs = [box.refused("split", "--undo", *reason, task=task) for task, reason, _ in cases]

        self.assertEqual(outputs, [f"refused: {message}\n" for _, _, message in cases])
        self.assertEqual(records(box), before)

    def test_split_parent_refuses_every_other_command(self):
        box = Sandbox(self, files=FILES)
        parent(box)
        split(box)
        commands = (("scope", "--file", "missing.json"), ("profile",), ("approve",), ("workspace", "--path", "."),
                    ("adopt",), ("route", "--role", "review", "--access", "read"), ("brief", "--role", "review"),
                    ("verify",), ("dispatch", "--role", "implement"), ("qa",), ("review-plan",),
                    ("finding", "--add", "x"), ("pr", "--number", "1", "--url", "u", "--head", "h"),
                    ("block", "--reason", "x"), ("unblock", "--reason", "x"))
        before = records(box)

        outputs = [box.refused(*command) for command in commands]
        unknown = box.refused("approve", task="T2")

        self.assertEqual(outputs, ["refused: T1 is split into T1-typo, T1-limit; run each part\n"] * len(commands))
        self.assertIn("run init first", unknown)
        self.assertEqual(records(box), before)


if __name__ == "__main__":
    unittest.main()
