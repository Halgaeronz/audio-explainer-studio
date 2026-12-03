import asyncio
import math
import os
import tempfile
import textwrap
import numpy as np
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips, afx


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


def draw_animated_diagram(draw, w, h, text, accent_rgb, t):
    txt = text.lower()
    cx, cy = w // 2, int(h * 0.34)
    box_w, box_h = int(w * 0.54), int(h * 0.25)
    x0, y0 = cx - box_w // 2, cy - box_h // 2
    x1, y1 = cx + box_w // 2, cy + box_h // 2

    draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=(22, 28, 40), outline=(55, 65, 85), width=3)
    for gx in range(x0 + 40, x1, 60):
        draw.line([(gx, y0 + 15), (gx, y1 - 15)], fill=(32, 40, 56), width=2)
    for gy in range(y0 + 30, y1, 45):
        draw.line([(x0 + 15, gy), (x1 - 15, gy)], fill=(32, 40, 56), width=2)

    mid_y = (y0 + y1) // 2
    pulse = 0.75 + 0.25 * math.sin(t * 7.0)

    if "equalizer" in txt or "eq" in txt:
        pts = []
        for i in range(61):
            px = x0 + 30 + int((box_w - 60) * (i / 60))
            norm = i / 60.0
            if norm < 0.15:
                offset = (0.15 - norm) * 260
            else:
                wave = math.sin((norm - 0.15) * math.pi * 2.2 + t * 3.0)
                offset = -38 * wave * pulse + 22 * math.sin(norm * math.pi)
            pts.append((px, int(mid_y + offset)))
        draw.line(pts, fill=accent_rgb, width=7)
    elif "gate" in txt:
        thresh_y = mid_y - 16
        draw.line([(x0 + 25, thresh_y), (x1 - 25, thresh_y)], fill=(255, 90, 90), width=4)
        for i in range(28):
            bx = x0 + 35 + i * ((box_w - 70) // 28)
            active = ((i + int(t * 6)) % 14) in range(4, 11)
            bh = int((55 * abs(math.sin(i * 0.7 + t * 8)) + 25)) if active else 10
            color = accent_rgb if active else (70, 80, 100)
            draw.rectangle([bx, mid_y - bh, bx + 12, mid_y + bh], fill=color)
    elif "expander" in txt:
        knee_y = mid_y + int(15 * math.sin(t * 4))
        pts = [(x0 + 40, y1 - 30), (cx - 20, knee_y), (x1 - 40, y0 + 35)]
        draw.line(pts, fill=accent_rgb, width=7)
        draw.ellipse([cx - 30, knee_y - 10, cx - 10, knee_y + 10], fill=(255, 255, 255))
    elif "limiter" in txt:
        ceil_y = y0 + int(box_h * 0.28)
        draw.line([(x0 + 25, ceil_y), (x1 - 25, ceil_y)], fill=(255, 85, 85), width=5)
        for i in range(28):
            bx = x0 + 35 + i * ((box_w - 70) // 28)
            raw_h = int(85 * abs(math.sin(i * 0.55 + t * 9)) + 20)
            capped_h = min(raw_h, mid_y - ceil_y)
            draw.rectangle([bx, mid_y - capped_h, bx + 12, mid_y + capped_h], fill=accent_rgb)
    elif "reverb" in txt:
        max_r = int(box_h * 0.45)
        phase = int((t * 35) % 24)
        for r in range(18 + phase, max_r, 24):
            draw.ellipse([cx - r * 2, cy - r, cx + r * 2, cy + r], outline=accent_rgb, width=4)
    else:
        for i in range(5):
            fx = x0 + int(box_w * (0.2 + i * 0.15))
            draw.line([(fx, y0 + 30), (fx, y1 - 30)], fill=(70, 82, 105), width=6)
            slide = 0.5 + 0.35 * math.sin(t * 2.5 + i * 1.3)
            knob_y = y0 + 40 + int((box_h - 80) * slide)
            draw.rounded_rectangle([fx - 18, knob_y - 10, fx + 18, knob_y + 10], radius=5, fill=accent_rgb)


def prepare_photo_base(bg_path, size):
    w, h = size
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
    overlay = Image.new("RGBA", (w, h), (10, 14, 24, 165))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def make_beat_clip(photo_base, text, size, accent_hex, beat_idx, total_beats, dur, audio_clip):
    w, h = size
    accent_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))

    font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font_reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        font = ImageFont.truetype(font_bold, int(w * 0.032 if w > h else w * 0.046))
        badge_font = ImageFont.truetype(font_reg, int(w * 0.018 if w > h else w * 0.028))
    except OSError:
        font = ImageFont.load_default()
        badge_font = ImageFont.load_default()

    wrap_chars = 42 if w > h else 25
    wrapped_text = "\n".join(textwrap.wrap(text, width=wrap_chars))
    text_y = int(h * 0.50) if photo_base is not None else int(h * 0.66)

    def frame_fn(t):
        if photo_base is not None:
            zoom = 1.0 + 0.05 * (t / max(dur, 0.1))
            zw, zh = int(w * zoom), int(h * zoom)
            zoomed = photo_base.resize((zw, zh), Image.Resampling.BILINEAR)
            left, top = (zw - w) // 2, (zh - h) // 2
            img = zoomed.crop((left, top, left + w, top + h))
        else:
            img = Image.new("RGB", (w, h), color=(13, 17, 25))

        draw = ImageDraw.Draw(img)
        draw.text((w // 2, int(h * 0.11)), f"STEP {beat_idx + 1} OF {total_beats}", fill=accent_rgb, font=badge_font, anchor="mm")

        if photo_base is None:
            draw_animated_diagram(draw, w, h, text, accent_rgb, t)

        progress_w = int(w * ((beat_idx + (t / max(dur, 0.1))) / max(total_beats, 1)))
        draw.rectangle([0, h - 12, w, h], fill=(30, 36, 48))
        draw.rectangle([0, h - 12, progress_w, h], fill=accent_rgb)

        draw.multiline_text((w // 2 + 3, text_y + 3), wrapped_text, fill=(0, 0, 0), font=font, anchor="mm", align="center")
        draw.multiline_text((w // 2, text_y), wrapped_text, fill=(255, 255, 255), font=font, anchor="mm", align="center")
        return np.array(img)

    return VideoClip(frame_fn, duration=dur).with_audio(audio_clip)


def render_explainer_video(scene_configs, voice_id, speech_rate, is_landscape, visual_mode, pexels_key, accent_color, bg_music_bytes, music_volume, progress_bar):
    size = (1920, 1080) if is_landscape else (1080, 1920)
    orientation = "landscape" if is_landscape else "portrait"

    with tempfile.TemporaryDirectory() as tmpdir:
        clips = []
        audio_clips = []
        total = len(scene_configs)

        for idx, (sentence, keyword, custom_img) in enumerate(scene_configs):
            progress_bar.progress(int((idx / total) * 80), text=f"Preparing beat {idx + 1} of {total}...")
            voice_path = os.path.join(tmpdir, f"voice_{idx}.mp3")
            raw_img_path = os.path.join(tmpdir, f"raw_{idx}.jpg")

            asyncio.run(generate_voiceover(sentence, voice_id, speech_rate, voice_path))

            photo_base = None
            if custom_img is not None:
                with open(raw_img_path, "wb") as f:
                    f.write(custom_img.getvalue())
                photo_base = prepare_photo_base(raw_img_path, size)
            elif visual_mode != "Animated Diagrams Only" and pexels_key:
                if fetch_pexels_image(keyword, pexels_key, orientation, raw_img_path):
                    photo_base = prepare_photo_base(raw_img_path, size)

            v_audio = AudioFileClip(voice_path)
            audio_clips.append(v_audio)
            dur = v_audio.duration + 0.15

            clip = make_beat_clip(photo_base, sentence, size, accent_color, idx, total, dur, v_audio)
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

        progress_bar.progress(92, text="Encoding animated MP4...")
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
