import os
import tempfile
import pandas as pd
import streamlit as st
from analyzer import analyze_clips

st.set_page_config(
    page_title="Continuity Guardian (Local M1)",
    page_icon="🎬",
    layout="wide",
)

st.title("🎬 Continuity Guardian")
st.caption("Local AI Film Continuity & Scene Verification • Powered by Ollama (`qwen3-vl:2b`) + OpenCV")

with st.sidebar:
    st.header("⚙️ Settings")
    model_name = st.selectbox(
        "Local Ollama Vision Model",
        options=["gemma3:4b","qwen3-vl:2b", "qwen3-vl:4b", "qwen2.5vl:3b"],
        index=0,
        help="qwen3-vl:2b (~1.9GB) is recommended for 8GB M1 Mac mini.",
    )
    interval_sec = st.slider(
        "Frame Sampling Interval (seconds)",
        min_value=1.0,
        max_value=4.0,
        value=2.0,
        step=0.5,
        help="Higher values run faster on 8GB RAM; lower values catch faster cuts.",
    )
    st.markdown("---")
    st.markdown("**Demo Tip:** Keep clips 8–15 seconds long (720p) for ~15–25s total scan time on M1.")

col1, col2 = st.columns(2)
with col1:
    st.subheader("1. Master Reference Clip")
    ref_file = st.file_uploader(
        "Upload Take 1 / Master Shot (.mp4, .mov)",
        type=["mp4", "mov", "avi", "mkv"],
        key="ref_uploader",
    )
    if ref_file:
        st.video(ref_file)

with col2:
    st.subheader("2. Comparison Take Clip(s)")
    comp_files = st.file_uploader(
        "Upload Take 2+ / Alternate Angle Clips (.mp4, .mov)",
        type=["mp4", "mov", "avi", "mkv"],
        accept_multiple_files=True,
        key="comp_uploader",
    )
    if comp_files:
        for cf in comp_files:
            st.caption(f"Loaded: **{cf.name}**")
            st.video(cf)

if st.button("🔍 Scan Clips for Continuity Errors", type="primary", use_container_width=True):
    if not ref_file or not comp_files:
        st.warning("Please upload both a Master Reference clip and at least one Comparison clip.")
    else:
        temp_paths = []
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp_ref:
                tmp_ref.write(ref_file.read())
                ref_path = tmp_ref.name
                temp_paths.append(ref_path)

            comp_inputs = []
            for cf in comp_files:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp_c:
                    tmp_c.write(cf.read())
                    temp_paths.append(tmp_c.name)
                    comp_inputs.append((cf.name, tmp_c.name))

            progress_bar = st.progress(0)
            status_text = st.empty()

            def on_progress(done, total, msg):
                progress_bar.progress(min(1.0, done / max(1, total)))
                status_text.text(msg)

            findings = analyze_clips(
                reference_video_path=ref_path,
                reference_name=ref_file.name,
                comparison_videos=comp_inputs,
                interval_sec=interval_sec,
                model_name=model_name,
                progress_callback=on_progress,
            )

            status_text.empty()
            progress_bar.empty()

            if not findings:
                st.success("✅ No continuity errors detected across the sampled timestamps!")
            else:
                st.error(f"🚨 Detected {len(findings)} continuity issue(s)!")

                # Summary Table & CSV Download
                df = pd.DataFrame(
                    [
                        {
                            "Clip": f["clip"],
                            "Timestamp": f["timestamp"],
                            "Ref Timestamp": f["ref_timestamp"],
                            "Category": f["category"],
                            "Severity": f["severity"],
                            "What Changed": f["description"],
                            "Recommended Fix": f["recommended_fix"],
                        }
                        for f in findings
                    ]
                )
                st.dataframe(df, use_container_width=True)

                csv_bytes = df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="📥 Download Continuity Report (CSV)",
                    data=csv_bytes,
                    file_name="continuity_report.csv",
                    mime="text/csv",
                )

                st.markdown("### Visual Side-by-Side Proof")
                for i, item in enumerate(findings, start=1):
                    with st.expander(
                        f"#{i} | {item['clip']} @ {item['timestamp']} — [{item['severity']}] {item['category']}: {item['description']}",
                        expanded=True,
                    ):
                        img_col1, img_col2 = st.columns(2)
                        with img_col1:
                            st.image(
                                item["ref_image"],
                                caption=f"Master Reference ({ref_file.name} @ {item['ref_timestamp']})",
                                use_container_width=True,
                            )
                        with img_col2:
                            st.image(
                                item["annotated_image"],
                                caption=f"Comparison Take ({item['clip']} @ {item['timestamp']})",
                                use_container_width=True,
                            )
                        st.info(f"**Recommended Action:** {item['recommended_fix']}")

        except Exception as e:
            st.error(f"Error during analysis: {e}")
            st.info("Make sure the Ollama desktop app or `ollama serve` is running and `qwen3-vl:2b` is pulled.")
        finally:
            for p in temp_paths:
                if os.path.exists(p):
                    os.remove(p)
