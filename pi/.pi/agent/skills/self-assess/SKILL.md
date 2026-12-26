---
name: self-assess
description: >-
  Collect session evidence and request an independent improvement review when
  the user explicitly requests self-assessment of a recent task.
disable-model-invocation: true
metadata:
  status: experimental
---

# Self-assess

Discuss evidence-backed improvements to a recent task. Do not perform a
broad configuration audit or grade your own performance.

## Collect evidence

Prepare a bounded, neutral brief covering:
- User intent, constraints, and corrections.
- Actions and delivered outcome versus the requested outcome.
- Checks, review results, failures, and repetition.
- Source references, known gaps, and contrary evidence.

Distinguish observations, reports, and inference. Do not invent missing
history or include secrets, raw prompts, or private transcript dumps.
Passing checks alone does not establish that the user's need was met.

## Request independent review

Make exactly one fresh Agent call:
- subagent_type: reviewer
- inherit_context: false
- isolated: true
- run_in_background: false

Use the configured model and reasoning defaults. Supply the evidence brief
explicitly and require a concise report of supported improvements or no
change after bounded investigation.

Require:
- Read-only, hypothesis-directed local checks.
- No broad audits, test reruns, external calls, or nested agents.
- The existing nine-field [reviewer contract](../../agents/reviewer.md).
- No invented snapshot identities when none were supplied.
- Workflow recommendations as non-blocking suggestions where appropriate,
  not fabricated correctness defects.

Validate lifecycle completion, the report contract, evidence, and gaps.
If review is unavailable, malformed, incomplete, or missing essential
evidence, report the limitation and stop. Do not retry or self-grade.

An independent reviewer supplies another perspective, not objective proof.

## Discuss the result

Present at most one highest-value supported recommendation, or no change:
- Exact existing target.
- Proposed change.
- Supporting evidence.
- Expected benefit.
- Uncertainty and contrary evidence.

Do not assign numeric scores. Obtain separate approval before implementing
a recommendation. Do not automatically dispatch planners or implementers.

## Boundaries

Remain read-only: no file edits, memory captures, configuration writes,
external mutations, session replays, or model experiments.

This skill does not replace finish checks, completion verification,
independent correctness review, or simplicity review.
