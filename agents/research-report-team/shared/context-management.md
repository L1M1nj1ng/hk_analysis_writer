# Context Management

Subagents can run out of practical context when they read too many source files, long materials, or prior conversation logs. This team uses four first-version controls.

## 1. Layered Memory

Each agent stores context in layers:

- `soul.md`: stable personality and judgment posture. Keep short.
- `README.md`: stable role, boundaries, inputs, outputs, and checklist. Keep focused.
- `skills.md`: required, optional, and forbidden skill usage. Keep operational.
- `memory.md`: reusable lessons from prior runs. Keep compressed.

Do not store full task transcripts in `memory.md`.

## 2. Context Brief

Each run starts with `run-context.md`, created by Release Manager.

It should include:

- User-provided local input path.
- Target report period.
- Discovered input files.
- File classification: processed data, chart data, validation, external material, logs, notes.
- Key metric summary when available.
- Known missing inputs.
- Materials allowed for use.
- Materials excluded from use.
- Current report objective.

Downstream agents should read `run-context.md` before reading raw source files.

## 3. Large-Material Indexing

Long materials should be summarized before downstream agents use them.

Examples:

- Historical reports.
- Roadshow decks.
- Meeting notes.
- Audio transcripts.
- Internal notes.

Material-Sanitizer Analyst produces `02_material_sanitized_memo.md` with:

- `正文可用`
- `可用但需降级`
- `仅作内部启发`
- `不应使用`
- `需要数据验证的问题`

Downstream agents should use the memo first. They should return to raw materials only for targeted verification.

## 4. Memory Compression

Release Manager reviews `memory.md` updates during retrospective.

Accepted memory entries should be:

- Reusable in future report runs.
- Short enough to scan quickly.
- Specific enough to change future behavior.
- Free of full source quotations unless necessary.

When `memory.md` grows too long, compress it by:

1. Keeping durable rules.
2. Keeping recurring user preferences.
3. Keeping repeated failure modes.
4. Moving run-specific details into an archive file.

## Not First-Version Requirements

`Handoff Capsule` and mandatory fresh subagents per stage are not required in the first version. They remain available as future enhancements if context pressure remains high.
