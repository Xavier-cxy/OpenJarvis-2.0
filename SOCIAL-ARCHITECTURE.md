# Social assistant architecture and development plan

## Baseline inspection

The handoff describes the installed CLI, Mac launcher and board. The new specification adds a social layer. OpenJarvis routes messages through channels, agents, engines and tools. Its learning layer optimizes model behavior. Its memory service extracts facts from exchanges. The Mac integration already has a separate SQLite store for explicit project notes, tasks and preferences. Personal study progress belongs with those user-controlled records.

| Feature | Baseline status | Existing component and proposed change |
| --- | --- | --- |
| Working memory and tool execution | Already implemented | Keep CLI history, tool registry, fallback engine and LumaDeck controls. |
| Listening, intent and conversational endings | Partially implemented | Extend turn guidance and retain the existing history. |
| Provenance, retention and recall | Partially implemented | Preserve item IDs. Add source, confidence, timestamps, optional expiry, export and bounded retrieval. |
| Proactive social check-ins | Missing | Use opt-in, local in-chat delivery, selected neutral topics, a frequency limit and quiet hours. Keep scheduled reminders in the scheduler. |
| Generating reusable skills | Partially implemented | Reuse the skill manifest format. Restrict generated implementations to a text-only instruction set. Verify examples before publishing a version. |
| Emotional context | Partially implemented | Identify explicit first-person cues and keep interpretation transient and uncertain. |
| Evidence-based tutoring | Missing | Start with graded Python exercises. Store demonstrated progress separately from explanation. |
| Interaction settings | Partially implemented | Add configurable social style, topic exclusions and project memory controls. |
| End-to-end social evaluation | Needs verification | Compare deterministic scenarios with the existing implementation. Separate model response quality from tests of prompt construction. |
| External benchmark performance | Needs verification | No LoCoMo or LongMemEval dataset or result was found in the checkout. |

## Implementation order

1. Measure the installed baseline with temporary project data. Add metadata compatibly to the explicit project store. Preserve unknown historical dates.
2. Connect turn guidance and personal commands at the existing chat boundaries. Keep retrieval minimal and category-specific.
3. Add opt-in check-ins, graded exercises and versioned text recipes. Exercise denial, restart and project boundaries.
4. Install the modules used by the active CLI. Verify through normal launch commands and report gaps separately.

## Verification and limits

Before implementation, the installed personal command handler returned no result for all five probes: `/social`, `/export`, `/learn python`, `/checkins` and `/skills-local`. The added tests exercise each handler through the installed package. They also check provenance after correction, expiry, project isolation, suppression of irrelevant context, evidence-based grading, check-in timing, duplicate suppression and rejection of unsupported skill operations.

The generated skill language has five built-in text operations. Candidate instructions are data. Only a fixed interpreter runs in the temporary worker process. The isolated Python process is not an OS sandbox for arbitrary Python. Adding a new operation is a developer change.

The memory controls apply to the local project database. Upstream fact extraction, engine logs, messages already sent to a provider and Slack retention are separate. Existing records with missing provenance are marked legacy. Current presentation check-ins use an explicit dated event and are delivered at chat startup. There is no background push service.

The tests check conversational guidance and retrieval, not population-level empathy or user satisfaction. Running LoCoMo and LongMemEval against the complete installed inference stack remains a separate evaluation.
