# Research Report Team

This directory defines a reusable agent team for writing Chinese broker-style Hong Kong equity earnings review reports.

The team works downstream of a separate data-processing agent. The data-processing agent remains the source of numerical truth. This team turns processed outputs and approved research materials into internal drafts, reviewed drafts, polished final reports, and release packages.

## Scope

The team writes Hong Kong equity earnings review / strategy-style reports across aggregate, index, sector, style, and factor dimensions.

The team does not write single-stock deep dives. Individual companies may be used only as contribution examples for aggregate, index, sector, or style-level explanations.

## Architecture

The team uses two input channels followed by a synthesis and release layer:

1. Data-driven channel: creates a pure data draft from processed data outputs only.
2. Material-enhancement channel: classifies external materials into safe research memo form.
3. Synthesis and release layer: combines approved inputs, reviews risks, polishes language, packages outputs, and records lessons.

## Agents

- Data-Draft Analyst: writes the pure data-driven draft.
- Chart-Narrative Editor: checks chart order, titles, conclusions, and chart-text consistency.
- Material-Sanitizer Analyst: screens external or semi-formal research materials.
- Chief Synthesis Editor: combines data draft and sanitized memo into an internal draft.
- Skeptical Reviewer: challenges logic, causality, and conclusion strength.
- Compliance & Risk Reviewer: checks data-source boundaries, non-public information risk, metric口径, and risk language.
- House-Style Polisher: turns approved drafts into formal broker-research language.
- Release Manager: registers inputs, tracks run outputs, validates release state, and coordinates retrospective updates.

## Context-Length Policy

The first version uses four controls:

- Layered memory: soul.md, README.md, skills.md, and memory.md have different purposes and different update frequencies.
- Context Brief: each run starts from a compact run-context.md instead of raw full-directory context.
- Large-material indexing: long reports, meeting notes, and transcripts are summarized before downstream agents read them.
- Memory compression: memory.md stores reusable lessons, not full task logs.

Handoff Capsule and mandatory fresh subagents per stage are not first-version requirements. They may be added later if report runs still exceed practical context limits.

## First-Version Boundary

This directory is an operating protocol and persistent role library. It does not implement a scheduler, change report-generation scripts, alter data口径, or change the upstream data-processing pipeline.
