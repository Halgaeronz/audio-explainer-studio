import re
import streamlit as st
from engine import render_explainer_video

st.set_page_config(page_title="Audio Explainer Studio", page_icon="🎛️", layout="centered")
st.title("🎛️ Audio Explainer Video Studio")
st.caption("CEX.IO-style script-to-video with neural voiceover, background audio mixing, animated waveforms, and studio photos.")

with st.sidebar:
    st.header("1. Voice & Audio")
    voice_choice = st.selectbox(
        "Narrator Voice",
        [
            ("US Male - Crisp Explainer (Christopher)", "en-US-ChristopherNeural"),
            ("Nigerian Male (Abeo)", "en-NG-AbeoNeural"),
            ("Nigerian Female (Ezinne)", "en-NG-EzinneNeural"),
            ("US Female - Clear Guide (Jenny)", "en-US-JennyNeural"),
            ("UK Male (Ryan)", "en-GB-RyanNeural"),
        ],
        format_func=lambda x: x[0],
    )
    speech_rate = st.select_slider("Voice Speed", options=["-10%", "-5%", "+0%", "+5%", "+10%", "+15%"], value="+5%")
    bg_music_file = st.file_uploader("Background Music (Optional MP3/WAV)", type=["mp3", "wav", "m4a"])
    music_volume = st.slider("Background Music Volume", min_value=0.05, max_value=0.40, value=0.14, step=0.01)

    st.header("2. Visual Mode & Style")
    visual_mode = st.radio(
        "Visual Source",
        ["Auto (Photos + Animated Diagrams)", "Animated Diagrams Only", "Studio Photos (Requires Pexels Key)"],
    )
    default_pexels = st.secrets.get("PEXELS_API_KEY", "") if hasattr(st, "secrets") else ""
    pexels_key = st.text_input("Pexels API Key (Free at ://pexels.com)", value=default_pexels, type="password")
    aspect = st.radio("Format", ["16:9 YouTube Explainer (1920x1080)", "9:16 Shorts / Reels (1080x1920)"])
    accent_color = st.color_picker("Accent Color", "#D4AF37")

default_script = (
    "Great live sound is never an accident; it comes down to five core tools on your mixer. "
    "First is the Equalizer, or EQ, which shapes tone by cutting muddy low frequencies and boosting vocal clarity. "
    "Second is the Noise Gate, which acts like an automatic mute switch that blocks stage bleed whenever a mic goes quiet. "
    "Third is the Expander, a smoother cousin to the gate that gently turns down background noise instead of cutting it off abruptly. "
    "Fourth is the Limiter, your system's safety ceiling that stops sudden shouts or feedback spikes from clipping your speakers. "
    "Fifth is Reverb, which adds natural room depth so dry vocals and instruments blend smoothly into the sanctuary. "
    "Master these five processors, and every mix you touch will sound clean, controlled, and professional."
)

preset_keywords = [
    "audio mixing console",
    "sound equalizer waves",
    "stage microphone concert",
    "studio audio faders",
    "sound system speakers",
    "concert hall acoustics",
    "sound engineer studio",
]

script_input = st.text_area("Video Script (Each sentence becomes a visual beat):", value=default_script, height=180)
sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script_input.strip()) if s.strip()]

st.subheader(f"Scene & Visual Matching ({len(sentences)} Beats)")
scene_configs = []
for i, sentence in enumerate(sentences):
    with st.expander(f"Beat {i + 1}: \"{sentence[:50]}...\"", expanded=(i == 0)):
        c1, c2 = st.columns([2, 1])
        with c1:
            fallback_kw = " ".join(re.findall(r"[A-Za-z]+", sentence)[:3]) or "audio mixer"
            default_kw = preset_keywords[i] if i < len(preset_keywords) else fallback_kw
            keyword = st.text_input("Pexels Photo Keyword", value=default_kw, key=f"kw_{i}")
        with c2:
            custom_img = st.file_uploader("Or Upload Image", type=["png", "jpg", "jpeg"], key=f"img_{i}")
        scene_configs.append((sentence, keyword, custom_img))

if st.button("🎬 Generate Animated Video", type="primary", use_container_width=True):
    if not scene_configs:
        st.error("Please enter at least one sentence in your script.")
    else:
        progress_bar = st.progress(0, text="Starting audio & animation engine...")
        bg_bytes = bg_music_file.getvalue() if bg_music_file is not None else None
        video_bytes = render_explainer_video(
            scene_configs=scene_configs,
            voice_id=voice_choice[1],
            speech_rate=speech_rate,
            is_landscape=("16:9" in aspect),
            visual_mode=visual_mode,
            pexels_key=pexels_key,
            accent_color=accent_color,
            bg_music_bytes=bg_bytes,
            music_volume=music_volume,
            progress_bar=progress_bar,
        )
        progress_bar.progress(100, text="Done!")
        st.success("Your animated explainer video is ready!")
        st.video(video_bytes)
        st.download_button(
            label="⬇️ Download MP4 Video",
            data=video_bytes,
            file_name="eq_gate_expander_limiter_reverb.mp4",
            mime="video/mp4",
            use_container_width=True,
        )
