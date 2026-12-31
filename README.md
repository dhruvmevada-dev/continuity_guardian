# Continuity Guardian

A local-first continuity checker for script supervisors and editors. It compares a **reference take** with one or more **comparison takes** and lists possible continuity errors, each with a timestamp, a side-by-side view and a suggested fix.

Frames are analysed by a vision model running in [Ollama](https://ollama.com) on your own computer. Findings are suggestions and need human review.

## Setup

You need Python 3.11 or newer and Ollama.

```bash
ollama pull qwen3-vl:2b          # about 1.9 GB; suits an 8 GB machine

python3 -m venv venv
source venv/bin/activate         # Windows: venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`.

## Using it

1. **New analysis:** add the reference and comparison takes. If the action starts later in a comparison take, enter that delay as its sync offset (negative if it starts earlier).
   **Look for** is optional. Leave it empty to check for any change, type your own items, or choose **Suggest from video** to have the model list things in the reference take that could change.
2. **Workspace:** follow the scan, then filter the findings and confirm, dismiss or annotate each one. The scan carries on if you change page. If you stop it, the findings so far are kept.
3. **Reports:** reopen, export or delete past analyses. Exports are CSV and a self-contained HTML report, which you can print to PDF.
4. **Settings:** choose the Ollama address, default model, image size and timeout.

## Models

| Model | Download | Notes |
|---|---|---|
| `qwen3-vl:2b` | 1.9 GB | Default. Suits an 8 GB machine |
| `gemma3:4b` | 3.3 GB | |
| `qwen3-vl:4b` | 3.3 GB | |
| `qwen2.5vl:3b` | 3.2 GB | |

Models that are not installed can be downloaded from the app. Any other Ollama vision model you install is listed too.

## How it works

```mermaid
flowchart LR
    A[Uploaded takes] --> B[Validate video]
    B --> C[Pair frames by timestamp and offset]
    C --> D{Any visible change?}
    D -- no --> E[Skip]
    D -- yes --> F[Local vision model]
    F --> G[Check the reply]
    G --> H[Group repeats]
    H --> I[(SQLite and evidence images)]
    I --> J[Workspace and reports]
```

- **Timing:** frames are paired by time, not by position, so takes can differ in length and frame rate. Footage without a matching reference moment is reported as not checked.
- **Skipping:** a pair is skipped only if no small area of the picture has changed.
- **Model replies:** missing categories, unknown severities and invalid boxes are corrected or dropped, and the finding says so.
- **Failures:** one failed frame pair does not end the scan. The analysis is marked Incomplete rather than clean.

| Folder | Purpose |
|---|---|
| `app.py`, `views/`, `ui/` | Streamlit entry point, pages and shared UI |
| `core/` | Video reading, alignment, filtering, grouping, scan orchestration |
| `ai/` | Ollama client, versioned prompt, reply validation |
| `storage/` | SQLite database and evidence files |
| `reporting/` | CSV and HTML exports |
| `evaluation/` | Labelled synthetic clips and scoring script |
| `tests/` | Automated tests; Ollama is not needed |

The page folder is called `views/` because Streamlit handles a folder named `pages/` specially and can open those files without the app's navigation.

## Your data

Everything is kept in `data/`, which Git ignores. Set `CONTINUITY_DATA_DIR` to use another folder. Uploaded videos are deleted when a scan ends. Findings and evidence images stay until you delete the analysis. Run only one copy of the app per data folder.

If you change the Ollama address to another computer, frames are sent there. Settings shows a warning when that is the case.

## Development

```bash
pip install -r requirements-dev.txt
pytest
python -m evaluation.run                                                      # filter only
python -m evaluation.run --model qwen3-vl:2b --output evaluation/REPORT.md    # also scores the model
```

The latest results are in [evaluation/REPORT.md](evaluation/REPORT.md).

## Known limits

- `qwen3-vl:2b` tends to report a difference even when there is none. In the evaluation it raised a false alarm on all 5 matching pairs it was shown. The unchanged-frame check normally removes 4 of those before the model sees them, but real footage is less tidy, so expect to dismiss some findings.
- The model reports one difference per frame pair. A second change in the same frame can be missed, and suggested fixes can be wrong.
- Sync offsets are entered by hand. Moving-camera shots are hard to compare.
- Phone clips with a variable frame rate can drift slightly out of sync. Convert them to a constant frame rate first.
