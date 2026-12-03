import asyncio
import math
import os
import tempfile
import textwrap
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips, afx


async def generate_voiceover(text, voice, rate, out_path):
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(out_path)


def fetch_pexels_image(query, api_key, orientation, out_path):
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


def draw_audio_visual(draw, w, h, text, accent_rgb):
    t = text.lower()
    cx, cy = w // 2, int(h * 0.34)
    box_w, box_h = int(w * 0.52), int(h * 0.24)
    x0, y0 = cx - box_w // 2, cy - box_h // 2
    x1, y1 = cx + box_w // 2, cy + box_h // 2

    # Dark card backdrop with subtle grid
    draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=(22, 28, 40), outline=(55, 65, 85), width=3)
    for gx in range(x0 + 40, x1, 60):
        draw.line([(gx, y0 + 15), (gx, y1 - 15)], fill=(32, 40, 56), width=2)
    for gy in range(y0 + 30, y1, 45):
        draw.line([(x0 + 15, gy), (x1 - 15, gy)], fill=(32, 40, 56), width=2)

    mid_y = (y0 + y1) // 2
    if "equalizer" in t or "eq" in t:
        # EQ Frequency Curve (HPF roll-off, low-mid dip, vocal presence boost)
        pts = []
        for i in range(61):
            px = x0 + 30 + int((box_w - 60) * (i / 60))
            norm = i / 60.0
            if norm < 0.15:
                offset = (0.15 - norm) * 280
            else:
                offset = -35 * math.sin((norm - 0.15) * math.pi * 2.2) + 25 * math.sin(norm * math.pi)
            pts.append((px, int(mid_y + offset)))
        draw.line(pts, fill=accent_rgb, width=7)
    elif "gate" in t:
        # Noise Gate Threshold + Blocked vs Open signal
        thresh_y = mid_y - 15
        draw.line([(x0 + 25, thresh_y), (x1 - 25, thresh_y)], fill=(255, 90, 90), width=4)
        for i in range(28):
            bx = x0 + 35 + i * ((box_w - 70) // 28)
            bh = 12 if (i < 8 or i > 20) else int(55 * abs(math.sin(i * 0.7)) + 25)
            color = (70, 80, 100) if bh < 20 else accent_rgb
            draw.rectangle([bx, mid_y - bh, bx + 12, mid_y + bh], fill=color)
    elif "expander" in t:
        # Smooth downward slope below threshold
        pts = [(x0 + 40, y1 - 30), (cx - 20, mid_y), (x1 - 40, y0 + 35)]
        draw.line(pts, fill=accent_rgb, width=7)
        draw.ellipse([cx - 30, mid_y - 10, cx - 10, mid_y + 10], fill=(255, 255, 255))
    elif "limiter" in t:
        # Brickwall Ceiling Line
        ceil_y = y0 + int(box_h * 0.28)
        draw.line([(x0 + 25, ceil_y), (x1 - 25, ceil_y)], fill=(255, 85, 85), width=5)
        for i in range(28):
            bx = x0 + 35 + i * ((box_w - 70) // 28)
            raw_h = int(75 * abs(math.sin(i * 0.55)) + 15)
            capped_h = min(raw_h, mid_y - ceil_y)
            draw.rectangle([bx, mid_y - capped_h, bx + 12, mid_y + capped_h], fill=accent_rgb)
    elif "reverb" in t:
        # Expanding concentric acoustic reflection waves
        for r in range(22, int(box_h * 0.44), 22):
            draw.ellipse([cx - r * 2, cy - r, cx + r * 2, cy + r], outline=accent_rgb, width=4)
    else:
        # 5-Channel Mixer Faders for Intro / Outro
        for i in range(5):
            fx = x0 + int(box_w * (0.2 + i * 0.15))
            draw.line([(fx, y0 + 30), (fx, y1 - 30)], fill=(70, 82, 105), width=6)
            knob_y = y0 + 45 + ((i * 37) % (box_h - 90))
            draw.rounded_rectangle([fx - 18, knob_y - 10, fx + 18, knob_y + 10], radius=5, fill=accent_rgb)


def build_slide_frame(bg_path, text, size, accent_hex, beat_idx, total_beats, out_path):
    w, h = size
    accent_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))

    has_photo = False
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
        has_photo = True
    else:
        img = Image.new("RGB", (w, h), color=(13, 17, 25))

    draw = ImageDraw.Draw(img)
    font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font_reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        font = ImageFont.truetype(font_bold, int(w * 0.032 if w > h else w * 0.046))
        badge_font = ImageFont.truetype(font_reg, int(w * 0.018 if w > h else w * 0.028))
    except OSError:
        font = ImageFont.load_default()
        badge_font = ImageFont.load_default()

    draw.text((w // 2, int(h * 0.11)), f"STEP {beat_idx + 1} OF {total_beats}", fill=accent_rgb, font=badge_font, anchor="mm")

    if not has_photo:
        draw_audio_visual(draw, w, h, text, accent_rgb)

    progress_w = int(w * ((beat_idx + 1) / max(total_beats, 1)))
    draw.rectangle([0, h - 12, w, h], fill=(30, 36, 48))
    draw.rectangle([0, h - 12, progress_w, h], fill=accent_rgb)

    text_y = int(h * 0.50) if has_photo else int(h * 0.66)
    wrap_chars = 42 if w > h else 25
    wrapped_text = "\n".join(textwrap.wrap(text, width=wrap_chars))
    draw.multiline_text((w // 2 + 3, text_y + 3), wrapped_text, fill=(0, 0, 0), font=font, anchor="mm", align="center")
    draw.multiline_text((w // 2, text_y), wrapped_text, fill=(255, 255, 255), font=font, anchor="mm", align="center")
    img.save(out_path)


def render_explainer_video(scene_configs, voice_id, speech_rate, is_landscape, pexels_key, accent_color, bg_music_bytes, music_volume, progress_bar):
    size = (1920, 1080) if is_landscape else (1080, 1920)
    orientation = "landscape" if is_landscape else "portrait"

    with tempfile.TemporaryDirectory() as tmpdir:
        clips = []
        audio_clips = []
        total = len(scene_configs)

        for idx, (sentence, keyword, custom_img) in enumerate(scene_configs):
            progress_bar.progress(int((idx / total) * 80), text=f"Rendering beat {idx + 1} of {total}...")
            voice_path = os.path.join(tmpdir, f"voice_{idx}.mp3")
            raw_img_path = os.path.join(tmpdir, f"raw_{idx}.jpg")
            frame_path = os.path.join(tmpdir, f"frame_{idx}.png")

            asyncio.run(generate_voiceover(sentence, voice_id, speech_rate, voice_path))

            has_bg = False
            if custom_img is not None:
                with open(raw_img_path, "wb") as f:
                    f.write(custom_img.getvalue())
                has_bg = True
            elif pexels_key:
                has_bg = fetch_pexels_image(keyword, pexels_key, orientation, raw_img_path)

            build_slide_frame(raw_img_path if has_bg else None, sentence, size, accent_color, idx, total, frame_path)
            v_audio = AudioFileClip(voice_path)
            audio_clips.append(v_audio)
            dur = v_audio.duration + 0.15

            clip = ImageClip(frame_path).with_duration(dur).resized(lambda t, d=dur: 1.0 + 0.045 * (t / max(d, 0.1))).with_audio(v_audio)
            clips.append(clip)

        progress_bar.progress(85, text="Mixing audio...")
        final_video = concatenate_videoclips(clips, method="compose")

        bg_clip = None
        if bg_music_bytes is not None:
            bg_path = os.path.join(tmpdir, "bg_music.mp3")
            with open(bg_path, "wb") as f:
                f.write(bg_music_bytes)
            bg_clip = AudioFileClip(bg_path).with_effects([afx.AudioLoop(duration=final_video.duration), afx.MultiplyVolume(music_volume), afx.AudioFadeOut(1.5)])
            final_video = final_video.with_audio(CompositeAudioClip([final_video.audio, bg_clip]))

        progress_bar.progress(92, text="Encoding MP4...")
        out_mp4 = os.path.join(tmpdir, "output.mp4")
        final_video.write_videofile(out_mp4, fps=24, codec="libx264", audio_codec="aac", logger=None)

        with open(out_mp4, "rb") as f:
            video_bytes = f.read()

        for c in clips:
            c.close()
        for a in audio_clips:
            a.close()
        if bg_clip:
            bg_clip.close()
        final_video.close()
        return video_bytes
