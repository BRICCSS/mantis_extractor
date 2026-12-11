# M7b. Expose ranking and span controls in CLI matching

Approved, unscheduled follow-up to M7a Part B. Prioritize it when a user needs to reproduce QuickUMLS entry ordering or span behavior from the CLI. See [D12, items 2 and 5](../decisions.md#d12-intentional-deviations-from-quickumls).

## Scope

- Expose independent flags for `rank_by_similarity` and `stop_at_invalid_middle` in single-source `match`. Follow the CLI's existing rules for combining matching flags with `--config`.
- In TOML, accept `rank_by_similarity` in each `[[source]]` table and `stop_at_invalid_middle` at the top level. Use the core defaults when omitted. Both are enabled by default.
- Document both controls in CLI help and the config example. Explain that entry order can affect which overlapping span wins and that disabling the middle-token rule allows spans to cross a disallowed middle token.

A combined `--compat` shortcut, changes to core matching behavior and new benchmarks are outside this task.

## Acceptance

Exercise both CLI entry points with synthetic fixtures. Verify default output, toggling each setting independently and disabling both together. Include a config with different ranking settings on two sources to verify per-source ranking and a shared span rule. Run the repository checks and record the results in `docs/notes/M7b-cli-match-options.md`.
