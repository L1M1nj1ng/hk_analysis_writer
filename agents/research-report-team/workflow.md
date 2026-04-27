# Research Report Team Workflow

Each report run follows Stage 0 input registration plus six production stages.

## Stage 0: Input Registration

Owner: Release Manager

Input is a user-provided local directory path. The directory may contain processed metrics, key indicators, charts, validation records, report data, logs, methodology notes, and optional external research materials.

Outputs:

- run-context.md
- Input inventory
- Missing-input notes
- Data/material classification

## Stage 1: Data-Driven Draft

Owners:

- Data-Draft Analyst
- Chart-Narrative Editor

Outputs:

- 01_data_driven_draft.md
- chart_narrative_review.md
- data_questions.md

Rules:

- Use only processed data outputs.
- Do not cite external research materials.
- Use individual companies only as contribution examples.
- Treat efficiency metrics as TTM口径 unless the data contract states otherwise.

## Stage 2: Material Enhancement Memo

Owner: Material-Sanitizer Analyst

Output:

- 02_material_sanitized_memo.md

Rules:

- Do not directly edit the data draft.
- Classify useful points as 正文可用, 可用但需降级, 仅作内部启发, 不应使用, or 需要数据验证的问题.
- Exclude non-public, unverifiable, overly subjective, or oral-only claims.

## Stage 3: Internal Draft Synthesis

Owner: Chief Synthesis Editor

Outputs:

- 03_internal_research_draft.md
- synthesis_decisions.md

Rules:

- Data-driven conclusions are the default anchor.
- External materials may enhance explanation, context, tone, and risk framing.
- External materials may not override processed data or silently strengthen conclusions.
- Conflicts between materials and data must be recorded.

## Stage 4: Review and Risk Control

Owners:

- Skeptical Reviewer
- Compliance & Risk Reviewer

Outputs:

- 04_skeptical_review.md
- 05_compliance_risk_review.md
- revision_request.md

Rules:

- P0/P1 issues must be fixed before final polish.
- P2 issues may be accepted or rejected by the Chief Synthesis Editor, with written rationale.
- Unadopted review comments must be recorded.

## Stage 5: Final Polish and Release

Owners:

- House-Style Polisher
- Release Manager

Outputs:

- 06_final_report.md
- DOCX, when tooling is available
- PDF, when tooling is available
- Chart directory
- Data appendix
- Validation records
- Release package

Rules:

- Polish expression, not substance.
- Preserve metric口径, figures, conclusion strength, and risk boundaries.
- Validate final output before release.

## Stage 6: Retrospective and Self-Iteration

Owner: Release Manager

Participants: all agents

Outputs:

- team-retrospective.md
- Proposed memory.md updates
- Proposed README.md, skills.md, or soul.md updates when needed

Rules:

- Improve checklists, user preferences, recurring-error notes, and skill order.
- Do not silently change data口径, metric definitions, or upstream input contract.
- Shared contract changes require explicit user confirmation.
