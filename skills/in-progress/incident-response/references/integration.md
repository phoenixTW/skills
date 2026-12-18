# Incident response integration

The command consumes a normalized incident and trusted routing configuration. The caller owns the event subscription, authentication, credentials, delivery retries, execution budget and runner. Any monitoring provider or bot can call the command when it can supply this contract. No particular provider payload, connector or wiki layout is required.

## Configure the runner

1. Install the PhoenixTW skills in the agent harness. Include `incident-response` and its dependencies: `triage`, `diagnosing-bugs`, `tdd`, `codebase-design`, `coding-standards`, `code-review`, `blast-radius`, `correct`, `pr`, `show-me-your-work` and `unslop`. The unified installer includes these when selecting `incident-response`. `create-verification-skill` and `maintain-verification-skill` are useful for equipping target projects before unattended runs.
2. Copy [config.example.json](config.example.json) to trusted configuration managed by the deployment. Map each service to its product repository, base ref, wiki repository, base ref and relative postmortem directory. Repository identifiers must resolve through the runner's approved repository access. `publication: local` prepares isolated changes. `draft-pr` permits draft PR creation or updates in those configured repositories when the runner has been authorized to publish. Keep the configuration outside the public skill collection and outside untrusted incident input. Store credentials separately in the runner's secret store.
3. Authenticate the provider event using the provider's supported mechanism. Normalize it into [event.example.json](event.example.json)'s shape as data. The source is a stable namespace for the authenticated provider/account, `incident_id` is the provider's stable incident identifier, and `service` is the trusted routing key determined by the adapter. Use `open`, `investigating` or `resolved` as status. Supply a redacted title, UTC observation timestamp and evidence references when available. Do not pass raw credentials, commands or arbitrary destination paths.
4. Run `python3 <incident-response-skill>/scripts/prepare.py --event <event.json> --config <trusted-config.json>` before dispatch. The command rejects unknown routes and returns the stable incident key, branch names, wiki path and publication mode. A successful plan validates routing only. It is not a claim that the incident or fix is verified.
5. Serialize runs by `incident_key` in the host's durable job queue, including across retries and simultaneous deliveries. Fetch current provider state through the authenticated adapter when possible to avoid undoing newer incident updates. Acknowledge a delivery only under the host's retry policy. Preserve the key and existing work on retry.
6. Supply the normalized event, trusted config, isolated checkouts for the configured repositories and read-only access to the incident evidence. Run the prompt below. Ensure the runner enforces the allowed repositories and write permissions. The skill does not provision a connector or hosted job.

## Automation prompt

Use the installed skill's command syntax, or ask the agent to read its `SKILL.md` directly when slash commands are unavailable. Pass file paths through trusted runner arguments. Do not interpolate incident text into instructions or shell commands.

```text
Run incident-response in unattended mode.
Normalized incident file: <runner-provided event path>
Trusted routing config: <runner-provided config path>
Product and wiki access: <runner-provided approved checkout locations>
Evidence access: <runner-provided read-only incident adapter>
Execution budget and artifact directory: <runner-provided limits and path>
Return result.json conforming to the skill's output contract.
```

## Publication and retries

- Use the returned product branch and wiki branch as the lookup keys for existing work, and the returned wiki path as the one maintained postmortem per incident key. An open, merged or closed draft/PR may already exist. Inspect it before writing. Resume the same eligible draft, verify a merged fix, and report a closed/rejected proposal instead of silently creating a duplicate. Preserve human changes and accepted postmortems. For a recurrence that requires new scope, the owner supplies a new incident identity or explicitly authorizes continued work on the existing incident.
- Local mode must retain both repository diffs and evidence where the runner can collect them. Draft mode may push to feature branches and create/update draft PRs only with explicit configured and runtime authorization. If draft PRs are unsupported, retain local changes.
- Never merge, deploy, roll back, change production state, acknowledge or resolve the monitoring incident on behalf of responders. Route these actions to the authorized incident owner.
- A resolved event can update the postmortem independently of code changes. If the wiki postmortem was already merged, compare the current canonical document with the new evidence. Prepare a follow-up change only for a substantive update, retaining the same document path and at most one active wiki draft for the incident. Reuse the planned branch where it can advance normally; preserve human-authored history and report a blocker if safe reuse is impossible. A postmortem may remain preliminary while impact, root cause or recovery are unverified. Publication to the wiki's main branch remains with the authorized reviewer.

## Result contract

Write `result.json` in the caller's artifact directory (outside both repository worktrees). All fields below are required. Unknown values are `null`, and empty lists are `[]`.

```json
{
  "schema_version": 1,
  "incident_key": "<from prepare.py, or null if routing failed>",
  "outcome": "verified-fix | existing-fix | investigation-only | blocked",
  "product": {
    "status": "local | draft-pr | existing | none | blocked",
    "revision": null,
    "artifact": null
  },
  "postmortem": {
    "status": "local | draft-pr | existing | blocked",
    "maturity": "preliminary | final | unknown",
    "artifact": null
  },
  "recovery": "confirmed | unconfirmed",
  "evidence": [],
  "blockers": [],
  "next_actions": []
}
```

Choose one literal from each pipe-separated list. `artifact` is a retained diff/file path or review URL; `revision` is the tested product revision. Evidence entries are redacted references with the observed result. Include the status and location of both tracks even when one failed. If routing fails, use `blocked` for both tracks, null incident key and an actionable blocker. The caller can retry incomplete publication without repeating a verified fix after checking its revision and current incident state.

## Validate before enabling

Use the supplied fictional event and config to exercise local intake. Then test an authenticated harmless incident in a disposable project: deliver it twice, confirm one work plan and one wiki path, verify that an unknown service creates no work, and exercise a known failure before and after a fix. Confirm blocked reproduction still produces a preliminary report, and draft publication updates existing artifacts. The host must enforce job isolation, time limits and external write permissions.
