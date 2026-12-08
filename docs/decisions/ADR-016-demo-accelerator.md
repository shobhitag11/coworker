# ADR-016: Demo accelerator for the sample use cases

Status: accepted

## Context

The three example use cases (equipment loan tracker, customer complaint management, meeting room booking) are used in
demonstrations. A live build depends on model latency, availability and cost, and cannot guarantee a working application.

## Decision

* Each sample has a hand-written, tested application in `demo-library/<sample>/app` (FastAPI + React).
* `demo-library/builder.py` turns a compact spec (`demo-library/specs/`) into a recorded **scenario**: every structured
  answer an agent gives, the source each engineering task writes, the test files, the documentation, and the verification
  journeys.
* When a build is started, `accelerator.find_sample` compares the use case words with the recorded text. A match is stored in
  `Project.planning_notes["accelerator"]`.
* While a job of that project runs, `providers/recorded.py` answers model calls from the scenario with short pauses
  (`COWORKER_DEMO_PACE`); anything the scenario does not cover goes to the live model. Later increments always use the live model.
* The pipeline is unchanged and everything but the model call is real: scaffold, git, build, tests, scans, end-to-end
  verification (recorded journeys send real HTTP requests and are judged on the real responses) and preview.
* The UI shows **PRE-BUILT ACCELERATOR** on such projects, and the first event says so.

## Consequences

* Demos are fast, repeatable and cost nothing; the shown application is genuinely built, tested and run by the platform.
* The recorded content must be regenerated (`make scenarios`) after a sample app changes.
* Samples are replays, not model output; the label and the event keep that visible.
