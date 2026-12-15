# Jarvis capability audit and phased delivery

Snapshot on December 7, after the initial crash-repair edits and before the additional training request. Status describes the whole requested capability. A unit test of one path does not certify the surrounding product.

| Feature | Status | Evidence | Missing work |
|---|---|---|---|
| Consistent personality | Partially implemented | integrations/social.py applies persistent formality, voice, humor and initiative settings. | Enthusiasm control and conversation-quality evaluation. |
| Long-term memory | Partially implemented | personal.py and social.py implement SQLite project records, provenance, expiry and retrieval. test_social.py covers scope and deletion. | Unified retention across upstream extracted facts and project records. |
| Proactive conversations | Partially implemented | social.checkin handles opt-in, quiet hours and dated presentations. | Delivery outside an active chat and additional topic types. |
| Emotional intelligence | Partially implemented | conversational_hint recognizes first-person cues. | Independent multi-turn evaluation and broader language coverage. |
| Natural voice | Partially implemented | CLI voice chat, macOS speech, silence detection and cached Whisper. The synthetic garden sentence transcribed locally. | Live microphone, interruption and hands-free wake word validation. |
| Self-created skills | Partially implemented | text_skills.py tests and versions a limited text instruction set. | Broader capability development and user-approved installation workflow. |
| Personal teacher | Partially implemented | social.LESSONS records demonstrated Python answers. | Additional subjects and richer assessment. |
| Knowledge connections | Partially implemented | Project retrieval ranks records by overlap with the current request. | Cross-subject relationships beyond word overlap. |
| Deep research | Partially implemented | Installed agents/deep_research.py, research_loop.py and web_search tool. | End-to-end source and disagreement verification. |
| Learning from feedback | Partially implemented | personal.py records explicit style feedback; router evaluations record measured scores. | Cross-domain mistake tracking and independent benchmarking. |
| Computer control | Partially implemented | lumadeck.py and tests/test_lumadeck.py cover explicit Mac commands and recovery. | Broad multi-step UI verification and undo. |
| Personal organization | Partially implemented | Project tasks, scheduler and Apple Calendar connector exist. | Verified recurrence, conflicts and deadline reconciliation. |
| Specialized agents | Partially implemented | Installed orchestrator and agent_tools.py expose delegation primitives. | User-created role permission and coordination evaluation. |
| Project management | Partially implemented | Project scopes, tasks, events, completion flags and next-task selection. | Milestones, blockers and dependency-aware prioritization. |
| Finished work generation | Partially implemented | Local TextEdit drafts, file_write, make3d and GLB tests. | Format-specific document, spreadsheet and presentation validation. |
| VR workspace | Partially implemented | New modes/vr viewer uses WebXR controllers, Three.js and local file imports. | Physical headset test, voice interactions and persistence. |
| Visual understanding | Partially implemented | LumaDeck captures screen/region. Single-frame and local document inputs are under test. | Live-camera and model accuracy evaluation. |
| Self-diagnostics | Partially implemented | New /doctor inspects project database, audio driver, runtime configuration and local files. | Historical failure tracking and automatic recovery. |
| Device integration | Partially implemented | New explicit Home Assistant entity allowlist, readback and light power controls. | Hardware testing on an authorized hub and ESP32. |
| Daily briefing | Partially implemented | Project task progress, dated events, learning and opt-in Calendar/RSS connectors. | End-to-end live source and delivery testing. |

## Roadmap

1. **Recover the normal entry points (low to medium complexity).** Repair voice and verify generated speech locally, then run the existing regression suite. Keep microphone failures recoverable. No live capture during automated tests.
2. **Connect advanced capabilities (medium).** Reuse project scoping, native Calendar and RSS connectors, the existing image provider and the board's model format. Test explicit access, clean cancellation, stale readback, unavailable sources and local WebGL rendering. Device operations depend on the user's allowlist and credentials. A readback verifies only the state reported by the hub.
3. **Evaluate additional weights (medium to high).** Train an independent speech-recognition candidate from open pretrained weights using synthetic audio. Compare held-out phrases with the original checkpoint. Preserve the existing runtime when results do not justify switching. Keep microphone recordings and personal memories out of training.
4. **Expand breadth after verification (high).** Test a headset and authorized lights, establish independent research and multi-subject learning evaluations, and validate specialty document outputs. Blockers include unprovided hardware and live services. Do not infer completion from code registration alone.

## Additional workspaces after the December 8 debug round

| Requested feature | Status | Verified scope and open work |
|---|---|---|
| Personal command centre | PARTIAL | Browser-created tasks survived reload and could be completed. Dashboard navigation worked at 390 and 1280 pixels. A unified file manager remains open. |
| Multi-agent teamwork | PARTIAL | Four role-specific model calls pass work forward. The browser recovered from an injected failure at the draft step. A live provider run timed out. Delegation uses a fixed sequence. |
| What-if simulator | PARTIAL | Compares three schedule estimates with explicit duration assumptions. Broader decision models remain open. |
| Workflow automation | PARTIAL | A saved, verified text recipe ran through the API. Arbitrary desktop and document workflows remain open. |
| Personal knowledge graph | PARTIAL | Project records can be grouped and searched by category and matching text. Cross-document relationship extraction remains open. |
| 3D creation studio | PARTIAL | Validated shapes export to GLB. Invalid dimensions are rejected. Direct manipulation is in the separate viewer. |
| Real-world visual assistant | PARTIAL | Apple Vision read a synthetic image through the installed API. Live Gemini image analysis returned a service error. Physical camera accuracy remains unverified. |
| Spatial workspace | PARTIAL | The spatial viewer accepts GLB, project JSON and image imports. Physical headset and controller tests remain open. |
| Automatic visual explanations | PARTIAL | A model-generated sequence can render as an ordered diagram. Animation and slide generation remain open. |
| Context-aware scheduling | PARTIAL | Project events, same-day conflict notices, and opt-in Calendar reads are wired. Calendar writes and availability-based rescheduling remain open. |
| Environment control | PARTIAL | Home Assistant entity allowlist, confirmation and state readback are wired. No physical device was switched during this round. |
| Live translation | PARTIAL | A live text translation passed. Audio file transcription and browser speech output are wired. Continuous two-way translation remains open. |
| Research laboratory | PARTIAL | The dashboard links to research chat and document sources. Academic citation accuracy and disagreement detection remain unverified. |
| Software development partner | PARTIAL | A code review can be submitted to the configured inference providers. A project test runner in the dashboard remains open. |
| Personal simulation engine | PARTIAL | An interactive pendulum model displays predictions as length and gravity change. Robotics and additional scientific models remain open. |
