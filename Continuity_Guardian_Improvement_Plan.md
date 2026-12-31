# Continuity Guardian --- Project Improvement & UI Modernization Plan

**Project direction:** Professional, local-first AI Film Continuity
Analysis Platform\
**Current stack:** Python, Streamlit, OpenCV, Ollama, Qwen3-VL,
Pydantic, Pillow, Pandas\
**Primary objective:** Improve detection reliability, workflow
usability, reporting, and visual quality without losing the
local/offline-first design.

------------------------------------------------------------------------

## 1. Current project assessment

### Existing capabilities

-   Upload one Master Reference video and multiple Comparison videos.
-   Extract frames at a configurable interval using OpenCV.
-   Resize frames to reduce inference cost.
-   Compare sampled frame pairs using a local Ollama vision-language
    model.
-   Request structured JSON output validated with Pydantic.
-   Annotate detected issues with bounding boxes.
-   Display side-by-side evidence and export a CSV report.

### Important limitations identified in the supplied code

1.  **Frame alignment:** `analyze_clips()` pairs frames by list index.
    This can compare different moments when takes have different
    durations, frame rates, or offsets.
2.  **Pixel-difference filtering:** A basic grayscale pixel-difference
    threshold can be triggered by camera movement or lighting changes
    and can also skip meaningful changes.
3.  **Temporal context:** Each model request sees only one
    reference/comparison frame pair. Some continuity differences need
    nearby frames to interpret.
4.  **Output validation:** Pydantic validates the JSON structure, but
    category/severity values and bounding-box ranges should also be
    constrained and checked.
5.  **Error handling:** Model-not-running, missing-model,
    unsupported/corrupt video, and inference failures should have
    distinct user-facing messages.
6.  **Temporary video handling:** Uploaded files are written with an
    `.mp4` suffix regardless of their original format. Preserve the
    original suffix and validate decoding.
7.  **Streamlit reruns:** Results are held in local variables inside the
    scan-button branch. Interacting with download/filter controls can
    cause a rerun and make results disappear. Persist results in
    `st.session_state`.
8.  **Analysis history:** There is no durable record of previous scans,
    settings, findings, or report metadata.
9.  **Progress reporting:** Progress is based on sampled comparison
    frames, but the UI does not expose detailed stages such as
    extraction, alignment, inference, and report generation.
10. **Testing:** The supplied files do not show a dedicated test suite
    or benchmark for alignment and detection quality.

------------------------------------------------------------------------

## 2. Product goals

### Goal A --- Reliable analysis

-   Align reference and comparison frames by timestamp.
-   Allow an optional synchronization offset.
-   Validate video metadata and extracted frames.
-   Make filtering conservative and measurable.
-   Validate model output, including category, severity, and
    bounding-box coordinates.
-   Handle inference failures without losing all completed findings.

### Goal B --- Better review workflow

-   Show a clear project setup and scan workflow.
-   Display scan status and progress by stage.
-   Make findings searchable and filterable.
-   Provide evidence images, timestamps, explanations, and recommended
    fixes.
-   Preserve results after Streamlit reruns.
-   Export a useful report.

### Goal C --- Professional UI

-   Use a dark, restrained visual system.
-   Establish clear information hierarchy.
-   Make video comparison the central review experience.
-   Keep settings accessible without crowding the workspace.
-   Support responsive layouts and accessible contrast.

### Goal D --- Maintainable code

-   Separate UI, video processing, alignment, inference, schemas,
    storage, and reporting.
-   Add configuration and logging.
-   Add unit tests and a repeatable evaluation set.
-   Keep model selection configurable.

------------------------------------------------------------------------

## 3. Recommended UI structure

### Main navigation

1.  **Dashboard** --- overview, recent analyses, and quick-start action.
2.  **New Analysis** --- upload reference and comparison takes,
    configure settings, start scan.
3.  **Analysis Workspace** --- findings, filters, evidence viewer, and
    review actions.
4.  **Reports** --- export and revisit completed reports.
5.  **Settings** --- Ollama connection, model selection, performance
    settings, and defaults.

### Dashboard

-   Header: Continuity Guardian, local processing status, settings.
-   Primary action: New Analysis.
-   Summary metrics: total analyses, clips reviewed, issues detected,
    and latest scan.
-   Recent analyses list with date, status, clip count, and issue count.
-   Empty state with a short explanation when no analyses exist.

### New Analysis screen

-   Reference Take upload panel.
-   Comparison Takes upload panel supporting multiple files.
-   Video metadata preview: duration, resolution, frame rate, and file
    size.
-   Analysis settings: model, sampling interval, synchronization offset,
    and optional analysis categories.
-   Clear primary action: Start Analysis.
-   Pre-flight validation for file type, file readability, model
    availability, and resource constraints.

### Analysis Workspace

-   Top summary: analysis name, status, number of findings, and export
    action.
-   Filter row: severity, category, comparison clip, and search.
-   Findings list with timestamp, severity, category, short description,
    and review status.
-   Evidence viewer: reference frame and comparison frame side by side.
-   Annotated comparison frame with bounding box.
-   Finding details: explanation, recommended fix,
    confidence/uncertainty, and timestamps.
-   Review actions: Mark Reviewed, Confirm Issue, Dismiss, and Add Note.

### Reports

-   Analysis history with search and filters.
-   Export CSV and a formatted HTML/PDF report in a later phase.
-   Include settings and model information so results are reproducible.

### Settings

-   Ollama connection status and endpoint.
-   Model selector with availability check.
-   Sampling and image-size defaults.
-   Inference timeout and retry settings.
-   Local data and report storage location.

------------------------------------------------------------------------

## 4. Visual design system

  Element             Recommendation
  ------------------- -------------------------------
  App background      Deep charcoal, e.g. `#0B0F14`
  Main surfaces       `#121923`
  Elevated surfaces   `#18212C`
  Borders             `#263241`
  Primary text        `#E8EDF3`
  Secondary text      `#98A5B3`
  Accent              Muted blue, e.g. `#5B8DEF`
  Critical severity   Restrained red
  Minor severity      Amber
  Success             Muted green
  Typography          Inter or system sans-serif
  Corner radius       8--12 px
  Spacing             Consistent 8 px spacing scale

Use severity colors only where they communicate status. Avoid using
accent colors on every card or control. Keep video frames large and
readable.

------------------------------------------------------------------------

## 5. Technical architecture target

``` text
continuity_guardian/
├── app.py                      # Streamlit entry point and navigation
├── pages/
│   ├── dashboard.py
│   ├── new_analysis.py
│   ├── workspace.py
│   ├── reports.py
│   └── settings.py
├── core/
│   ├── video_loader.py          # Validation and video metadata
│   ├── frame_extractor.py       # Keyframe extraction
│   ├── frame_alignment.py       # Timestamp and offset alignment
│   ├── frame_filter.py          # Conservative candidate filtering
│   ├── analyzer.py              # Analysis orchestration
│   └── annotator.py             # Bounding-box rendering
├── ai/
│   ├── ollama_client.py         # Ollama communication and retries
│   ├── prompts.py               # Versioned prompts
│   └── schemas.py               # Strict Pydantic response models
├── storage/
│   ├── database.py              # Analysis and finding persistence
│   └── repository.py
├── reporting/
│   ├── csv_report.py
│   └── html_report.py
├── tests/
│   ├── test_frame_alignment.py
│   ├── test_frame_filter.py
│   ├── test_schemas.py
│   └── test_video_loader.py
├── assets/
├── sample_clips/
├── data/
├── reports/
├── requirements.txt
├── config.py
└── README.md
```

This is a target structure, not a requirement to move every file
immediately. Refactor incrementally and keep the current MVP runnable
after each phase.

------------------------------------------------------------------------

## 6. Implementation roadmap

### Phase 0 --- Baseline and safety

**Tasks** - Create a Git checkpoint/backup before changes. - Record
current package versions and available Ollama models. - Run the current
application with known sample clips. - Save baseline findings and note
false positives/false negatives. - Confirm local-only processing and
identify where temporary files are stored.

**Acceptance criteria** - Existing MVP runs from a clean environment. -
Baseline test clips and expected observations are documented. - Changes
can be rolled back safely.

### Phase 1 --- Correctness and reliability

**Tasks** - Preserve uploaded file extensions. - Validate video
open/read, FPS, frame count, duration, and dimensions. - Replace
index-based pairing with timestamp-based alignment. - Add configurable
synchronization offset. - Handle different clip durations without
silently reusing the final reference frame. - Add strict enum and
bounding-box validation. - Add clear Ollama connection/model checks,
timeout handling, and controlled retries. - Use
`UploadedFile.getvalue()` or equivalent safe byte access. - Store scan
results and errors in Streamlit session state.

**Acceptance criteria** - Clips with different durations and frame rates
align by timestamp. - Invalid videos and unavailable models produce
actionable messages. - Results remain visible after download and filter
interactions. - Invalid model coordinates or categories are safely
rejected or normalized with an explicit warning.

### Phase 2 --- Analysis quality

**Tasks** - Evaluate the existing pixel-difference filter against
representative clips. - Add a conservative candidate-frame strategy; do
not discard frames solely because of a fragile threshold. - Add optional
nearby-frame context for ambiguous findings. - Version prompts and
record the model name and settings per scan. - Add
confidence/uncertainty only if the model output is calibrated or clearly
presented as an estimate. - Deduplicate repeated findings across
adjacent timestamps. - Add a small labeled evaluation set and track
precision, recall, and false-positive examples.

**Acceptance criteria** - A repeatable evaluation report exists. -
Repeated detections of the same issue can be grouped. - Filtering
changes demonstrate measured benefit without hiding known test issues.

### Phase 3 --- UI redesign

**Tasks** - Introduce the dark visual design system. - Add navigation
for Dashboard, New Analysis, Workspace, Reports, and Settings. - Add
upload cards and metadata previews. - Add staged progress and clearer
error states. - Add finding filters and a detailed evidence viewer. -
Add review status and analyst notes. - Improve empty, loading, success,
and failure states.

**Acceptance criteria** - A first-time user can understand the workflow
without reading source code. - Findings can be filtered and reviewed
without rerunning analysis. - Evidence remains readable at desktop and
narrower window sizes.

### Phase 4 --- Persistence and reporting

**Tasks** - Add SQLite storage for analysis metadata, findings,
settings, and review state. - Store report metadata and stable paths to
evidence assets. - Add analysis history and reopen functionality. -
Improve CSV export. - Add a formatted HTML report; consider PDF export
after the report layout is stable. - Add a clear delete/retention
workflow for local video and evidence files.

**Acceptance criteria** - Completed analyses can be reopened after
restarting the app. - Exported reports include timestamps, clip names,
categories, severity, descriptions, and recommended fixes. - Local file
retention is understandable and controllable.

### Phase 5 --- Performance and usability

**Tasks** - Profile extraction, filtering, inference, and rendering
separately. - Add configurable image size and inference timeout. - Add
cancellation where safe. - Process comparison clips with controlled
resource usage. - Cache reusable metadata and avoid unnecessary
reprocessing. - Test on the target Apple Silicon machine and record
memory/runtime.

**Acceptance criteria** - Performance is measured on documented sample
clips. - The UI remains responsive and communicates long-running work. -
Resource usage is appropriate for the target machine.

### Phase 6 --- Final validation and release

**Tasks** - Run unit and integration tests. - Test different video
formats, frame rates, durations, and synchronization offsets. - Test
Ollama unavailable, model missing, malformed output, and interrupted
scans. - Update README, setup instructions, architecture diagram, and
demo workflow. - Prepare a short demo with known continuity changes and
known no-change examples.

**Acceptance criteria** - Clean setup instructions work on the target
Mac. - Known test cases produce documented outcomes. - No critical
workflow issue remains open.

------------------------------------------------------------------------

## 7. Recommended priority order

  -----------------------------------------------------------------------
  Priority                Improvement             Reason
  ----------------------- ----------------------- -----------------------
  P0                      Timestamp-based frame   Correctness issue in
                          alignment               current implementation

  P0                      Session-state result    Prevents results
                          persistence             disappearing on reruns

  P0                      Video and Ollama        Better reliability and
                          validation              user feedback

  P1                      Strict response         Protects downstream UI
                          validation              and annotations

  P1                      UI redesign and finding Major usability
                          filters                 improvement

  P1                      Analysis history and    Makes the tool useful
                          SQLite                  beyond one scan

  P2                      Better frame filtering  Potential
                          and temporal context    detection-quality
                                                  improvement

  P2                      HTML/PDF reporting      Professional
                                                  deliverable

  P3                      Advanced analytics and  Scale after core
                          performance tuning      workflow is stable
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 8. Testing strategy

Build a small, repeatable test set containing: - No-change
reference/comparison clips. - A moved prop. - A missing or added prop. -
A wardrobe/accessory change. - A posture change. - A lighting-only
change. - Different clip durations. - Different frame rates. - A
comparison clip with a known time offset. - Camera movement with no
actual continuity change.

Track: - Precision and recall on labeled findings. - False positives by
category. - Missed issues by category. - Timestamp alignment
correctness. - Average inference time per frame pair. - Total scan time
and peak memory where measurable.

Do not claim a model confidence score is a probability unless it has
been calibrated.

------------------------------------------------------------------------

## 9. Suggested development sequence

1.  Create a backup/Git checkpoint.
2.  Fix timestamp alignment and video validation.
3.  Fix Streamlit session-state persistence.
4.  Add schema validation and Ollama error handling.
5.  Run regression tests on sample clips.
6.  Redesign the UI and navigation.
7.  Add filtering and review workflow.
8.  Add SQLite history and report exports.
9.  Improve temporal analysis and frame filtering based on evaluation
    results.
10. Document and prepare the final demo.

**Working rule:** Complete and test one phase before moving to the next.
Keep the current MVP functional throughout the refactor.
