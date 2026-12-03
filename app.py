import asyncio
import os
import re
import tempfile
import textwrap
import requests
import streamlit as st
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeAudioClip,
    concatenate_videoclips,
    afx,
)

st.set_page_config(page_title="Audio Explainer Studio", page_icon="🎛️", layout="centered")
st.title("🎛️ Audio Explainer Video Studio")
st.caption("CEX.IO-style script-to-video with neural voiceover, background audio mixing, matching visuals, and motion.")

# --- SIDEBAR: VOICE, AUDIO & VISUAL SETTINGS ---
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
    speech_rate = st.select_slider(
        "Voice Speed",
        options=["-10%", "-5%", "+0%", "+5%", "+10%", "+15%"],
        value="+5%",
    )
    bg_music_file = st.file_uploader(
        "Background Music (Optional MP3/WAV)",
        type=["mp3", "wav", "m4a"],
        help="Automatically loops or trims to match video length and ducks behind the voiceover.",
    )
    music_volume = st.slider("Background Music Volume", min_value=0.05, max_value=0.40, value=0.14, step=0.01)

    st.header("2. Visual Style")
    aspect = st.radio("Format", ["16:9 YouTube Explainer (1920x1080)", "9:16 Shorts / Reels (1080x1920)"])
    default_pexels = st.secrets.get("PEXELS_API_KEY", "") if hasattr(st, "secrets") else ""
    pexels_key = st.text_input("Pexels API Key (Auto-Visuals)", value=default_pexels, type="password")
    accent_color = st.color_picker("Accent Color", "#D4AF37")

# --- DEFAULT 5-TOOL AUDIO SCRIPT ---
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

script_input = st.text_area(
    "Video Script (Each sentence becomes a fast-paced visual beat):",
    value=default_script,
    height=180,
)

sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script_input.strip()) if s.strip()]

st.subheader(f"Scene & Visual Matching ({len(sentences)} Beats)")
scene_configs = []
for i, sentence in enumerate(sentences):
    with st.expander(f"Beat {i + 1}: \"{sentence[:60]}{'...' if len(sentence) > 60 else ''}\"", expanded=(i == 0)):
        c1, c2 = st.columns([2, 1])
        with c1:
            fallback_kw = " ".join(re.findall(r"[A-Za-z]+", sentence)[:3]) or "audio mixer"
            default_kw = preset_keywords[i] if i < len(preset_keywords) else fallback_kw
            keyword = st.text_input("Visual Search Keyword (Pexels)", value=default_kw, key=f"kw_{i}")
        with c2:
            custom_img = st.file_uploader("Or Upload Image", type=["png", "jpg", "jpeg"], key=f"img_{i}")
        scene_configs.append((sentence, keyword, custom_img))


# --- HELPER FUNCTIONS ---
async def generate_voiceover(text: str, voice: str, rate: str, out_path: str):
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(out_path)


def fetch_pexels_image(query: str, api_key: str, orientation: str, out_path: str) -> bool:
    if not api_key:
        return False
    try:
        headers = {"Authorization": api_key.strip()}
        params = {"query": query, "per_page": 1, "orientation": orientation}
        resp = requests.get("https://pexels.com", headers=headers, params=params, timeout=10)
        data = resp.json()
        if data.get("photos"):
            img_url = data["photos"][0]["src"]["large2x"]
            img_data = requests.get(img_url, timeout=10).content
            with open(out_path, "wb") as f:
                f.write(img_data)
            return True
    except Exception:
        pass
    return False


def build_slide_frame(bg_path, text: str, size: tuple, accent_hex: str, beat_idx: int, total_beats: int, out_path: str):
    w, h = size
    accent_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))

    if bg_path and os.path.exists(bg_path):
        img = Image.open(bg_path).convert("RGB")
        img_ratio = img.width / img.height
        target_ratio = w / h
        if img_ratio > target_ratio:
            new_w = int(img.height * target_ratio)
            left = (img.width - new_w) // 2
            img = img.crop((left, 0, left + new_w, img.height))
        else:
            new_h = int(img.width / target_ratio)
            top = (img.height - new_h) // 2
            img = img.crop((0, top, img.width, top + new_h))
        img = img.resize((w, h))
        overlay = Image.new("RGBA", (w, h), (10, 14, 24, 170))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    else:
        img = Image.new("RGB", (w, h), color=(15, 18, 26))

    draw = ImageDraw.Draw(img)
    font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font_reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        font = ImageFont.truetype(font_bold, int(w * 0.035 if w > h else w * 0.050))
        badge_font = ImageFont.truetype(font_reg, int(w * 0.018 if w > h else w * 0.028))
    except OSError:
        font = ImageFont.load_default()
        badge_font = ImageFont.load_default()

    # Top beat indicator pill
    draw.text((w // 2, int(h * 0.12)), f"STEP {beat_idx + 1} OF {total_beats}", fill=accent_rgb, font=badge_font, anchor="mm")

    # Progress bar along bottom edge
    progress_w = int(w * ((beat_idx + 1) / max(total_beats, 1)))
    draw.rectangle([0, h - 12, w, h], fill=(30, 36, 48))
    draw.rectangle([0, h - 12, progress_w, h], fill=accent_rgb)

    # Centered caption with drop shadow
    wrap_chars = 40 if w > h else 24
    wrapped_text = "\n".join(textwrap.wrap(text, width=wrap_chars))
    draw.multiline_text((w // 2 + 3, h // 2 + 3), wrapped_text, fill=(0, 0, 0), font=font, anchor="mm", align="center")
    draw.multiline_text((w // 2, h // 2), wrapped_text, fill=(255, 255, 255), font=font, anchor="mm", align="center")

    img.save(out_path)


# --- RENDER PIPELINE ---
if st.button("🎬 Generate Video with Audio", type="primary", use_container_width=True):
    if not scene_configs:
        st.error("Please enter at least one sentence in your script.")
    else:
        is_landscape = "16:9" in aspect
        size = (1920, 1080) if is_landscape else (1080, 1920)
        orientation = "landscape" if is_landscape else "portrait"

        progress_bar = st.progress(0, text="Starting audio & visual synthesis...")
        with tempfile.TemporaryDirectory() as tmpdir:
            clips = []
            audio_clips_to_close = []
            total = len(scene_configs)

            for idx, (sentence, keyword, custom_img) in enumerate(scene_configs):
                progress_bar.progress(int((idx / total) * 80), text=f"Rendering beat {idx + 1} of {total}...")

                voice_path = os.path.join(tmpdir, f"voice_{idx}.mp3")
                raw_img_path = os.path.join(tmpdir, f"raw_{idx}.jpg")
                frame_path = os.path.join(tmpdir, f"frame_{idx}.png")

                asyncio.run(generate_voiceover(sentence, voice_choice[1], speech_rate, voice_path))

                has_bg = False
                if custom_img is not None:
                    with open(raw_img_path, "wb") as f:
                        f.write(custom_img.getvalue())
                    has_bg = True
                elif pexels_key:
                    has_bg = fetch_pexels_image(keyword, pexels_key, orientation, raw_img_path)

                build_slide_frame(raw_img_path if has_bg else None, sentence, size, accent_color, idx, total, frame_path)
                v_audio = AudioFileClip(voice_path)
                audio_clips_to_close.append(v_audio)
                dur = v_audio.duration + 0.15

                clip = (
                    ImageClip(frame_path)
                    .with_duration(dur)
                    .resized(lambda t, d=dur: 1.0 + 0.045 * (t / max(d, 0.1)))
                    .with_audio(v_audio)
                )
                clips.append(clip)

            progress_bar.progress(85, text="Mixing voiceover & background audio...")
            final_video = concatenate_videoclips(clips, method="compose")

            bg_audio_clip = None
            if bg_music_file is not None:
                bg_music_path = os.path.join(tmpdir, "bg_music.mp3")
                with open(bg_music_path, "wb") as f:
                    f.write(bg_music_file.getvalue())

                bg_audio_clip = AudioFileClip(bg_music_path)
                bg_audio_clip = bg_audio_clip.with_effects([
