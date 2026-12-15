---
description: >-
  Verify with fresh evidence before declaring work done
argument-hint: "[what to verify]"
---
Do not say this is complete until the relevant checks have run fresh and
passed; report any verification gaps. Apply the direct/formal
scope in the local `executing-plans` skill. For direct low-risk
work, verify inline without automatic agent dispatch. For formal, nontrivial,
or risky code, config, or workflow-control changes, launch `verifier` for
independent read-only validation before claiming completion. Preserve all
applicable workflow and required verification gates.

Confirm pre-existing findings with evidence before acting. Fix confirmed
issues that block the current work or make it unsafe to ship; flag any fix
that would materially expand scope before proceeding. For each confirmed
issue you defer, use the `linear` skill to look for an existing ticket. Link
it in the finish report, or draft a ticket with the affected location,
evidence, and impact and ask for approval before creating it. If Linear is
unavailable, report the draft and say it has not been filed.

`/finish` requests verification, not automatically a formal implementation
plan; it does not downgrade required, requested, or started workflows or review
gates.

$ARGUMENTS
