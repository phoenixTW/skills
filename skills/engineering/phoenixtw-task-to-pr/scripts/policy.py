"""Profiles, model routes and escalation rules for the task-to-PR workflow."""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath


DEFAULTS = Path(__file__).resolve().parents[1] / "references/routing.json"
REPO_CONFIG = ".phoenixtw/config.json"
PROFILES = ("fast", "standard", "critical")
GATES = {
    "fast": ("checks",),
    "standard": ("checks", "review", "qa"),
    "critical": ("blueprint", "checks", "review", "qa"),
}
LABELS = {
    "fast": "documentation only, checks passed, not Kiwi certified",
    "standard": "Kiwi CERTIFIED",
    "critical": "Kiwi CERTIFIED",
}
DOCUMENT_SUFFIXES = (".md", ".markdown", ".rst", ".adoc", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf")
DOCUMENT_STEMS = ("README", "LICENSE", "NOTICE", "AUTHORS", "CHANGELOG")
CODE_MODES = ("100755", "120000", "160000")
CRITICAL_FLAGS = (
    "auth", "money", "personal-data", "secrets", "data-migration", "public-api",
    "cross-service", "concurrency", "infra",
)
PLACEHOLDER = re.compile(r"\{(model|effort|schema_json|schema_path|qa_dir|inputs_dir|skills_dir)\}")


class PolicyError(Exception):
    """A configuration or policy rule refused the request."""


@dataclass(frozen=True)
class Route:
    """A rendered model invocation for one role and access level."""

    harness: str
    model: str
    effort: str
    events: str
    argv: list


def read_json(text, origin):
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise PolicyError(f"{origin}: invalid JSON: {error}") from error
    if not isinstance(value, dict):
        raise PolicyError(f"{origin}: expected a JSON object")
    return value


def user_layer(env):
    explicit = env.get("PHOENIXTW_CONFIG")
    path = Path(explicit) if explicit else Path.home() / ".phoenixtw/config.json"
    if not path.is_file():
        if explicit:
            raise PolicyError(f"config file not found: {path}")
        return {}, path
    return read_json(path.read_text(encoding="utf-8"), path), path


def repo_layer(repo, base_sha):
    def run(*args):
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
        if result.returncode:
            raise PolicyError(f"cannot read {REPO_CONFIG} at {base_sha}: {result.stderr.strip()}")
        return result.stdout

    if not run("ls-tree", "--name-only", base_sha, "--", REPO_CONFIG).strip():
        return {}
    return read_json(run("show", f"{base_sha}:{REPO_CONFIG}"), f"{REPO_CONFIG} at base")


def positive(value, name):
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise PolicyError(f"{name} must be a positive integer")
    return value


def mapping(value, name):
    if not isinstance(value, dict):
        raise PolicyError(f"{name} must be a JSON object")
    return value


def strings(value, name):
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise PolicyError(f"{name} must be a list of non-empty strings")
    return value


def harness_spec(spec, name):
    for key, value in mapping(spec, name).items():
        if key != "events":
            strings(value, f"{name}.{key}")
        elif not isinstance(value, str):
            raise PolicyError(f"{name}.events must be a string")
    return spec


def role_spec(spec, name):
    values = mapping(spec, name).values()
    if set(spec) - {"harness", "model", "effort"} or not all(isinstance(value, str) for value in values):
        raise PolicyError(f"{name} takes string harness, model and effort")
    return spec


def merge_user(policy, layer, origin):
    unknown = sorted(set(layer) - set(policy))
    if unknown:
        raise PolicyError(f"{origin}: unsupported key(s): {', '.join(unknown)}")
    for name, spec in mapping(layer.get("harnesses", {}), "harnesses").items():
        spec = harness_spec(spec, f"harnesses.{name}")
        policy["harnesses"][name] = {**policy["harnesses"].get(name, {}), **spec}
    for name, spec in mapping(layer.get("roles", {}), "roles").items():
        if name not in policy["roles"]:
            raise PolicyError(f"{origin}: unknown role: {name}")
        policy["roles"][name] = {**policy["roles"][name], **role_spec(spec, f"roles.{name}")}
    for section in ("budgets", "retries", "timeouts", "thresholds"):
        for name, value in mapping(layer.get(section, {}), section).items():
            if name not in policy[section]:
                raise PolicyError(f"{origin}: unknown {section} key: {name}")
            if section == "thresholds" and positive(value, name) > policy[section][name]:
                raise PolicyError(f"{origin}: thresholds may only lower {name}")
            policy[section][name] = positive(value, name)
    policy["critical_paths"] += strings(layer.get("critical_paths", []), "critical_paths")


def load_policy(repo, base_sha, env=None):
    """Merge shipped defaults, user config and the base commit's repo config."""
    policy = read_json(DEFAULTS.read_text(encoding="utf-8"), DEFAULTS)
    layer, origin = user_layer(os.environ if env is None else env)
    merge_user(policy, layer, origin)
    repository = repo_layer(repo, base_sha)
    unknown = sorted(set(repository) - {"critical_paths"})
    if unknown:
        raise PolicyError(f"{REPO_CONFIG} may only add critical_paths, found: {', '.join(unknown)}")
    policy["critical_paths"] += strings(repository.get("critical_paths", []), "critical_paths")
    return policy


def resolve_route(policy, role, access, placeholders):
    """Render the argv for a role; never substitutes another harness or model."""
    spec = policy["roles"].get(role)
    if spec is None:
        raise PolicyError(f"unknown role: {role}")
    harness = policy["harnesses"].get(spec["harness"])
    if harness is None or access not in harness:
        raise PolicyError(f"no {access} template for harness {spec['harness']} (role {role}, model {spec['model']})")
    values = {**placeholders, "model": spec["model"], "effort": spec["effort"]}

    def fill(match):
        name = match.group(1)
        if name not in values:
            raise PolicyError(f"template for {spec['harness']} {access} needs {name}")
        return str(values[name])

    argv = [PLACEHOLDER.sub(fill, part) for part in harness[access]]
    return Route(spec["harness"], spec["model"], spec["effort"], harness.get("events", "text"), argv)


def critical_path(path, patterns):
    lowered = path.lower()
    if lowered.endswith(".md"):
        return False
    return any(fnmatchcase(lowered, pattern) or fnmatchcase(lowered, "*/" + pattern) for pattern in patterns)


def is_document(path):
    """Say whether a change to this path cannot change behaviour."""
    name = PurePosixPath(path)
    suffix = name.suffix.lower()
    return suffix in DOCUMENT_SUFFIXES or suffix in ("", ".txt") and name.stem in DOCUMENT_STEMS


def first_code(changes, by_mode=()):
    """Return the first changed path that is code by mode or name, else empty."""
    return next((path for path, _ in changes if path in by_mode or not is_document(path)), "")


def recommend_profile(policy, changes, flags, cosmetic=False, by_mode=()):
    """Recommend a profile from (path, changed lines) pairs and declared risk flags."""
    unknown = sorted(set(flags) - set(CRITICAL_FLAGS))
    if unknown:
        raise PolicyError(f"unknown risk flag(s): {', '.join(unknown)}; known: {', '.join(CRITICAL_FLAGS)}")
    limits = policy["thresholds"]
    files = len(changes)
    lines = sum(count for _, count in changes)
    signals = [f"flag:{flag}" for flag in sorted(set(flags))]
    signals += [f"path:{path}" for path, _ in changes if critical_path(path, policy["critical_paths"])]
    if files >= limits["critical_min_files"] or lines >= limits["critical_min_lines"]:
        signals.append("size")
    if signals:
        return "critical", signals
    small = 0 < files <= limits["fast_max_files"] and lines <= limits["fast_max_lines"]
    code = first_code(changes, by_mode)
    if cosmetic and code:
        return "standard", [f"code:{code}"]
    return ("fast" if small and cosmetic else "standard"), []


def apply_override(recommended, signals, override, reason, code=""):
    """Return the profile to run; lowering needs a reason and no critical signal."""
    if override is None or override == recommended:
        return recommended
    if override not in PROFILES:
        raise PolicyError(f"unknown profile: {override}")
    if PROFILES.index(override) > PROFILES.index(recommended):
        return override
    if override == "fast" and code and recommended != "critical":
        raise PolicyError(f"{code} is code; a code change always runs Kiwi")
    if signals:
        raise PolicyError(f"cannot lower below critical while these signals stand: {', '.join(signals)}")
    if not reason:
        raise PolicyError("lowering the profile needs a reason")
    return override


def implementer_role(policy, profile, gate, count, reopens=0):
    """Pick the implementer for a fix, or None when the retry ladder is spent.
    count is the attempt for checks and qa, the non-clean rounds for review."""
    limits = policy["retries"]
    tiers = ["implement_complex"] if profile == "critical" else ["implement_routine", "implement_complex"]
    if gate is None:
        return tiers[0]
    if gate == "review":
        if count >= limits["max_review_rounds"] or reopens >= limits["max_finding_reopens"]:
            return None
        return tiers[-1] if count > limits["review_rounds_before_top_tier"] else tiers[0]
    index = (count - 1) // limits["attempts_per_tier"]
    return tiers[index] if index < len(tiers) else None
