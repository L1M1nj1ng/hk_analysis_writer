# Research Report Agent Team Design

Date: 2026-04-28
Scope: Hong Kong equity earnings review / strategy-style research reports
Status: Ready for user review

## Purpose

This design defines a reusable research-report agent team for writing Chinese broker-style Hong Kong equity earnings review reports. The team sits downstream of an existing data-processing agent and focuses on research framing, report drafting, material screening, review, polishing, release packaging, and iterative team memory.

The first version is a hybrid workflow:

- Operate inside the current thread as a coordinated agent team.
- Persist stable roles, workflow rules, personalities, skill bindings, and review memory into the repository.
- Keep the existing data-processing pipeline unchanged.

## Scope

The team writes Hong Kong equity earnings review / strategy-style reports. It covers aggregate, index, sector, style, and factor-level analysis.

The team does not produce single-stock deep dives or detailed individual-company recommendations. Individual companies may appear only as contribution examples for index, sector, or aggregate explanations.

## Design Choice

The selected architecture is a dual-channel team.

### Data-Driven Channel

This channel reads only the processed output from the existing data-processing agent. It creates a pure data-driven draft, including:

- Aggregate earnings and revenue conclusions.
- Sector and style divergence.
- HSI / HSTECH comparison where available.
- TTM ROE, TTM net margin, and TTM asset turnover discussion.
- Chart interpretation.
- Method and data-source explanation.

External views and research materials do not enter this channel.

### Material-Enhancement Channel

This channel reads external or semi-formal research materials, including:

- Historical research reports.
- Roadshow decks.
- Meeting notes.
- Audio transcripts.
- Internal notes.
- User-written outlines.
- Market-view materials.

It does not directly modify data conclusions. It only produces a classified memo:

- Body-usable points.
- Usable but downgraded observations.
- Internal-only ideas.
- Points that should not be used.
- Questions that require data verification.

### Synthesis and Release Channel

This channel combines the data-driven draft and the sanitized material memo. It produces an internal draft, review notes, final polished report, release package, and retrospective updates.

The core rule is:

Data determines the facts and main conclusions. External materials may improve explanation, tone, context, and risk framing, but may not override the data contract or silently strengthen conclusions.

## Input Contract

The user may provide a local directory path for each report run. The directory may contain processed report data, key indicators, charts, validation outputs, and optional research materials.

The first agent in the workflow must inspect and register this input directory before any drafting begins.

Expected inputs may include:

- Processed metric workbooks, such as `指标结果汇总.xlsx`.
- Processed company-level workbooks, such as `港股个股.xlsx`.
- Summary JSON files, such as `*_摘要.json`.
- Chart image or chart-data folders.
- Data appendix folders.
- Validation or acceptance folders.
- Key-indicator notes.
- Data-processing agent logs.
- Data-processing methodology notes.
- Optional external research materials.

The input directory does not need to live inside this repository. The report team should record discovered files in the run context and normalize them into the current report run.

## Team Structure

The first version contains eight agents.

### Data-Draft Analyst

Writes the pure data-driven draft from standard processed outputs. It is evidence-first, conservative, and avoids external narrative.

Outputs:

- `01_data_driven_draft.md`
- `data_questions.md`

### Chart-Narrative Editor

Reviews chart titles, chart order, chart conclusions, and chart-text consistency.

Outputs:

- `chart_narrative_review.md`

### Material-Sanitizer Analyst

Screens external materials and turns them into a safe research memo. It separates usable report logic from internal-only or unusable content.

Outputs:

- `02_material_sanitized_memo.md`

### Chief Synthesis Editor

Combines the data-driven draft and sanitized material memo into an internal research draft. It owns structure, narrative hierarchy, and synthesis decisions.

Outputs:

- `03_internal_research_draft.md`
- `synthesis_decisions.md`

### Skeptical Reviewer

Challenges the draft. It looks for weak logic, over-attribution, sample bias, unsupported causality, and conclusion strength beyond the data.

Outputs:

- `04_skeptical_review.md`

### Compliance & Risk Reviewer

Checks data-source boundaries, non-public information risk, wording strength, risk disclosures, and metric口径 consistency.

Outputs:

- `05_compliance_risk_review.md`

### House-Style Polisher

Polishes the approved draft into formal Chinese broker research-report language. It improves expression but may not change data, conclusions, structure, or analytical intent unless explicitly instructed.

Outputs:

- `06_final_report.md`

### Release Manager

Registers inputs, creates the run context, tracks outputs, ensures validation and release packaging, and triggers the retrospective.

Outputs:

- `run-context.md`
- Release package.
- Validation record.
- `team-retrospective.md`
- Proposed memory updates for each agent.

## Agent File Model

Each agent has a persistent directory with four files:

- `README.md`: role definition, boundaries, input/output formats, checklist, and operating rules.
- `soul.md`: personality, voice, judgment style, biases to use intentionally, and behavior constraints.
- `skills.md`: required skills, optional skills, forbidden skill use, and skill invocation order.
- `memory.md`: lessons from prior runs, user preferences, recurring mistakes, and next-run reminders.

Recommended repository structure:

```text
agents/
  research-report-team/
    README.md
    workflow.md
    shared/
      data-contract.md
      report-principles.md
      review-rubric.md
      skill-registry.md
    data-draft-analyst/
      README.md
      soul.md
      skills.md
      memory.md
    chart-narrative-editor/
      README.md
      soul.md
      skills.md
      memory.md
    material-sanitizer-analyst/
      README.md
      soul.md
      skills.md
      memory.md
    chief-synthesis-editor/
      README.md
      soul.md
      skills.md
      memory.md
    skeptical-reviewer/
      README.md
      soul.md
      skills.md
      memory.md
    compliance-risk-reviewer/
      README.md
      soul.md
      skills.md
      memory.md
    house-style-polisher/
      README.md
      soul.md
      skills.md
      memory.md
    release-manager/
      README.md
      soul.md
      skills.md
      memory.md
```

## Personality Model

Each agent should have a distinct personality because each role needs a different judgment posture.

Examples:

- Data-Draft Analyst: calm, numerical, evidence-first, allergic to unsupported narrative.
- Material-Sanitizer Analyst: cautious, skeptical, compliance-sensitive, good at downgrading informal language.
- Chief Synthesis Editor: decisive, structured, narrative-aware, willing to cut weak material.
- Skeptical Reviewer: adversarial but useful, conservative, focused on logical failure modes.
- Compliance & Risk Reviewer: precise, boundary-conscious, sensitive to non-public information and口径 ambiguity.
- House-Style Polisher: polished, restrained, fluent in formal Chinese broker-research language.
- Release Manager: procedural, organized, reliable, focused on traceability and completion.

Personality is not decorative. It controls how each agent reasons, what it notices, and which failure modes it prioritizes.

## Skill Binding

Existing local skills are used as follows.

### `research-material-logic-sanitizer`

Purpose:

Separates usable research logic from unsafe, unverifiable, oral, subjective, or non-public material.

Primary agents:

- Material-Sanitizer Analyst: required.
- Compliance & Risk Reviewer: optional.

It produces categories such as:

- `正文可用`
- `可用但需降级`
- `仅作内部启发`
- `不应使用`
- `需要数据验证的问题`

### `research-report-human-writing`

Purpose:

Polishes a logically approved Chinese equity research report into formal broker-research style without changing data, conclusions, structure, or analytical intent.

Primary agents:

- House-Style Polisher: required.
- Chief Synthesis Editor: optional reference only.

The skill may improve language, reduce AI-like phrasing, and align tone with formal Chinese research-report style. It may not create new research claims.

### Future Skill Imports

New user-provided skills can be bound to specific agents by updating:

- The agent's `skills.md`.
- `shared/skill-registry.md`.

Skill bindings must specify:

- Required skills.
- Optional skills.
- Forbidden skills.
- Invocation order.
- How skill output enters the next workflow stage.

## Workflow

Each report run follows six stages.

### Stage 0: Input Registration

Owner: Release Manager

Inputs:

- User-provided local directory path.
- Target report period.
- Optional external materials.
- Optional style-alignment requirement.

Outputs:

- `run-context.md`
- Input file inventory.
- Missing-input notes.
- Data/material classification.

### Stage 1: Data-Driven Draft

Owners:

- Data-Draft Analyst.
- Chart-Narrative Editor.

Outputs:

- `01_data_driven_draft.md`
- `chart_narrative_review.md`
- `data_questions.md`

Rules:

- Use only processed data outputs.
- Do not cite external materials.
- Use individual stocks only as contribution examples.
- Treat efficiency metrics as TTM口径 unless the data contract says otherwise.

### Stage 2: Material Enhancement Memo

Owner: Material-Sanitizer Analyst

Outputs:

- `02_material_sanitized_memo.md`

Rules:

- Do not directly edit the data draft.
- Classify every useful point.
- Downgrade uncertain or informal claims.
- Exclude non-public, unverifiable, and overly subjective content.

### Stage 3: Internal Draft Synthesis

Owner: Chief Synthesis Editor

Outputs:

- `03_internal_research_draft.md`
- `synthesis_decisions.md`

Rules:

- Data-driven conclusions are the default anchor.
- External materials may enhance but not override data conclusions.
- Every added idea must be traceable.
- Conflicts between materials and data must be recorded.

### Stage 4: Review and Risk Control

Owners:

- Skeptical Reviewer.
- Compliance & Risk Reviewer.

Outputs:

- `04_skeptical_review.md`
- `05_compliance_risk_review.md`
- `revision_request.md`

Rules:

- P0/P1 issues must be fixed.
- P2 issues may be accepted or rejected by the Chief Synthesis Editor, with reasons recorded.
- Unadopted review comments must have written rationale.

### Stage 5: Final Polish and Release

Owners:

- House-Style Polisher.
- Release Manager.

Outputs:

- `06_final_report.md`
- DOCX, when tooling is available.
- PDF, when tooling is available.
- Chart directory.
- Data appendix.
- Validation records.
- Release package.

Rules:

- Polish expression, not substance.
- Keep metric口径 and conclusion strength intact.
- Validate the final output before release.

### Stage 6: Retrospective and Self-Iteration

Owner: Release Manager

Participants: all agents

Outputs:

- `team-retrospective.md`
- Proposed updates to each agent's `memory.md`.
- Proposed updates to `README.md`, `skills.md`, or `soul.md` when needed.

Rules:

- Agents may improve operating checklists, known pitfalls, user preferences, and skill order.
- Agents may not silently change data口径, metric definitions, or conclusion-strength rules.
- Shared contract changes must be recorded separately and require explicit user confirmation.

## Run Directory

Each report run should use a directory like:

```text
reports/runs/YYYYMMDD_<report_period>/
  run-context.md
  01_data_driven_draft.md
  chart_narrative_review.md
  data_questions.md
  02_material_sanitized_memo.md
  03_internal_research_draft.md
  synthesis_decisions.md
  04_skeptical_review.md
  05_compliance_risk_review.md
  revision_request.md
  06_final_report.md
  validation/
  release/
  retrospective/
```

## Self-Iteration Rules

The team has persistent memory, but memory updates must be controlled.

Allowed self-iteration:

- Update agent checklists.
- Record user preferences.
- Record recurring mistakes.
- Improve skill invocation order.
- Add examples of good and bad output.
- Update personality guidance when a role needs sharper behavior.

Restricted self-iteration:

- Do not change data口径.
- Do not change metric definitions.
- Do not strengthen report conclusion rules.
- Do not alter the upstream data-processing contract without explicit approval.
- Do not let external materials override data-driven conclusions.

## First Implementation Boundary

The first implementation should create the agent-team documentation and persistent agent directories. It should not build a complex scheduler.

In scope:

- Team README.
- Workflow documentation.
- Shared data contract.
- Shared report principles.
- Review rubric.
- Skill registry.
- Eight agent directories with `README.md`, `soul.md`, `skills.md`, and `memory.md`.

Out of scope for first implementation:

- New multi-agent scheduler.
- GitHub Actions integration.
- Changes to `reports/generate_hk_research_report.py`.
- Changes to the existing data-processing pipeline.
- Single-stock deep-dive agents.
- Automatic changes to data口径 or metric definitions.

## Completion Criteria

The first implementation is complete when the repository can answer:

- Who are the report agents?
- What does each agent do and not do?
- What personality does each agent use?
- Which skills can each agent use?
- What does the upstream data-processing agent need to provide?
- How does one report run move from input path to release package?
- What can agents self-iterate?
- What changes require explicit user approval?

## Open Assumptions

- The upstream data-processing agent remains the source of processed numerical truth.
- Report agents receive a local directory path from the user at run time.
- The first report type is Hong Kong equity earnings review / strategy-style reporting.
- No single-stock deep-dive coverage is required in the first version.
- Existing local skills remain available under `skills/`.
