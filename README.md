# 🎬 Continuity Guardian (Local Apple Silicon MVP)

An offline, local-first AI continuity verification tool built for film script supervisors and editors. It compares a **Master Reference Take** against one or more **Comparison Takes** to catch prop movements, wardrobe changes, and scene anomalies—reporting **which clip** failed, the **exact timestamp**, **what changed**, and a **bounding-box highlight**.

---

## 📁 Folder Structure

```text
continuity_guardian/
├── app.py               # Streamlit web UI (video uploaders, side-by-side viewer, CSV report)
├── analyzer.py          # OpenCV keyframe sampler + local Ollama Qwen3-VL vision comparison engine
├── requirements.txt     # Python dependencies
├── README.md            # Setup, architecture, and run instructions
└── sample_clips/        # Place your short demo .mp4/.mov clips here
```

---

## 🧠 What It Does & How It Works

1. **Timestamped Keyframe Sampling (`analyzer.py` — OpenCV):**
   - Extracts frames at a configurable interval (default: every `2.0` seconds) from the Master Reference clip and each Comparison clip.
   - Resizes frames to `720px` width so inference stays fast and fits comfortably inside an **8GB M1 Mac mini's** unified memory.
   - Runs a fast pixel-difference filter to skip identical frames before invoking the AI model.
2. **Local Vision-Language Reasoning (`analyzer.py` — Ollama + `qwen3-vl:2b`):**
   - Sends each differing `(Reference Frame, Comparison Frame)` pair to your local Ollama server (`localhost:11434`).
   - Enforces a **Pydantic JSON Schema** so the model reliably returns structured fields: `has_error`, `category` (`Prop`, `Wardrobe`, `Posture`, `Lighting`), `severity` (`Critical`, `Minor`), `description`, `recommended_fix`, and normalized `box_2d` coordinates (`0–1000`).
3. **Visual Bounding Boxes & Exportable Report (`app.py` — Streamlit + Pillow):**
   - Draws color-coded bounding boxes (`Red` = Critical, `Amber` = Minor) onto the flagged comparison frames.
   - Displays a side-by-side visual comparison, a filterable Continuity Log table, and a one-click **CSV download** button.

---

## 🚀 Setup & Run Instructions (M1 Mac mini — 8GB RAM)

### Step 1: Install Ollama & Pull the Vision Model
1. Download and install **Ollama for macOS** from [ollama.com](https://ollama.com) (or run `brew install ollama`).
2. Launch the **Ollama** app so the background server runs on `http://localhost:11434`.
3. Open Terminal and pull the lightweight `qwen3-vl:2b` (~1.9 GB) vision model:
   ```bash
   ollama pull qwen3-vl:2b
   ```

### Step 2: Set Up Python Environment
Open Terminal inside the `continuity_guardian/` folder and run:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Step 3: Run the App
```bash
streamlit run app.py
```
Your browser will open automatically at `http://localhost:8501`.

---

## 🎥 Recording a Great Hackathon Demo
1. Record **Clip 1 (Master Take — 10 seconds)**: Sit at a desk with a water bottle on the left, a closed laptop, and wearing glasses.
2. Record **Clip 2 (Comparison Take — 10 seconds)**: Move the water bottle to the right, open the laptop, and take off the glasses.
3. Upload Clip 1 as the **Master Reference Clip** and Clip 2 as the **Comparison Take Clip**, then click **Scan Clips for Continuity Errors**.
