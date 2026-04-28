---
name: research-material-logic-sanitizer
description: Use when incorporating roadshow decks, closed-door meeting notes, recordings, transcripts, interviews, or informal research materials into a Chinese broker research report; extracts usable logic while filtering oral, unverifiable, non-public, or overly subjective wording.
---

# Research Material Logic Sanitizer

## Purpose

Use this skill before turning external or semi-formal materials into report content.

The goal is not to polish prose. The goal is to separate:

- what can become formal report logic
- what can only inform internal thinking
- what must stay out of the report

For detailed risk categories and rewrite examples, read [references/material-risk-rules.md](references/material-risk-rules.md) when the input includes meeting transcripts, recordings, roadshow Q&A, or obviously informal language.

## Input Types

Typical inputs:

- Formal roadshow decks or strategy presentations
- Closed-door meeting transcripts
- Audio transcription PDFs
- Client Q&A notes
- Internal discussion notes
- Interview summaries

Treat formal decks and transcripts differently:

- `Formal deck`: usable as a structure and wording reference, but still verify conclusions against the report's own data.
- `Transcript / recording`: usable for question awareness and logic clues, but do not copy wording into formal text.
- `Internal note`: usable only after separating facts, assumptions, and judgment.

## Workflow

### 1. Extract The Logic, Not The Sentences

Identify:

- headline thesis
- evidence chain
- macro or industry assumptions
- sector mapping
- company examples
- buyer questions or objections
- stated risks and boundaries

Do not carry over oral phrasing, anecdotes, meeting details, client identities, or unverified side observations.

### 2. Classify Every Useful Point

Assign each point one of four labels:

- `正文可用`: supported by public data or the report's own data, neutral enough for publication
- `可用但需降级`: useful directionally, but must be softened into "线索 / 观察 / 仍待验证"
- `仅作内部启发`: helps frame questions or analysis, but should not appear in formal text
- `不应使用`: oral, speculative, confidential, unverifiable, or too subjective

If uncertain, downgrade the point.

### 3. Convert Informal Logic Into Formal Research Language

Use cautious, report-ready expressions:

- `压力最大时刻` -> `盈利压力较为集中的阶段`
- `差的变好也行` -> `低位行业出现降幅收窄或边际修复线索`
- `钱会来` -> `资金配置意愿仍需流向数据验证`
- `科技弹性会更大` -> `若风险偏好改善，科技成长资产弹性可能更高`

Keep the original analytical intent, but reduce certainty and remove conversational tone.

### 4. Re-verify Against The Report Data

Before adding anything to the report, check:

- Does the current report data support it?
- Does it conflict with the chosen data version?
- Does it rely on external macro data not yet cited?
- Is the wording stronger than the evidence?
- Would a buy-side reader ask for proof the report cannot provide?

If evidence is incomplete, use the point as a question, caveat, or future tracking item.

### 5. Protect Report Scope And Compliance

Never include:

- closed-door participant details
- private client feedback
- unverifiable anecdotes
- exact informal forecasts from discussion
- unsupported geopolitical predictions
- non-public company guidance or rumor-like claims
- personal views that cannot be tied to data

Do not imply the report has access to information beyond public materials and the stated data set.

## Output Shape

When asked to digest materials, return a structured memo:

1. `可迁移主线`
2. `正文可用表达`
3. `需降级为观察的内容`
4. `不建议进入正文的内容`
5. `对当前报告的修改建议`
6. `需要数据验证的问题`

When asked to edit a report, make only changes that pass the classification and verification steps.

## Coordination With Other Skills

Use this skill before `research-report-human-writing`.

- This skill decides what logic is safe and useful.
- `research-report-human-writing` makes the already-approved text sound like a formal Chinese broker report.

