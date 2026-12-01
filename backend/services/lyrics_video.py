"""Code-based FFmpeg synchronized MP4 lyrics video generator with karaoke word highlights and live waveform."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from engines.mastering.processor import AudioProcessor


RESOLUTION_MAP: Dict[Tuple[str, str], Tuple[int, int]] = {
    ("16:9", "720p"): (1280, 720),
    ("16:9", "1080p"): (1920, 1080),
    ("16:9", "4k"): (3840, 2160),
    ("9:16", "720p"): (720, 1280),
    ("9:16", "1080p"): (1080, 1920),
    ("9:16", "4k"): (2160, 3840),
    ("1:1", "720p"): (720, 720),
    ("1:1", "1080p"): (1080, 1080),
    ("1:1", "4k"): (2160, 2160),
}


def _hex_to_ass_bgr(hex_color: str, alpha: str = "00") -> str:
    c = hex_color.strip().lstrip("#")
    if len(c) != 6:
        c = "F8FAFC"
    r, g, b = c[0:2], c[2:4], c[4:6]
    return f"&H{alpha}{b.upper()}{g.upper()}{r.upper()}"


def _format_ass_time(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _parse_srt_blocks(srt_text: str) -> List[Tuple[float, float, str]]:
    def _ts(ts_str: str) -> float:
        h, m, rest = ts_str.strip().split(":")
        s, ms = rest.replace(".", ",").split(",")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    blocks: List[Tuple[float, float, str]] = []
    for raw_block in re.split(r"\r?\n\s*\r?\n", srt_text.strip()):
        lines = [ln.strip() for ln in raw_block.splitlines() if ln.strip()]
        if len(lines) >= 2 and "-->" in lines[1]:
            st_s, en_s = [p.strip() for p in lines[1].split("-->", 1)]
            blocks.append((_ts(st_s), _ts(en_s), " ".join(lines[2:])))
        elif len(lines) >= 1 and "-->" in lines[0]:
            st_s, en_s = [p.strip() for p in lines[0].split("-->", 1)]
            blocks.append((_ts(st_s), _ts(en_s), " ".join(lines[1:])))
    return blocks


def build_karaoke_ass(
    duration_sec: float,
    width: int,
    height: int,
    title: str,
    artist: str,
    lyrics: str = "",
    srt_path: Optional[Path] = None,
    accent_color: str = "#38bdf8",
    text_color: str = "#f8fafc",
    watermark: str = "Magic AI Audio Studio",
) -> str:
    """Build an ASS subtitle script with animated word-by-word karaoke highlights, header, and watermark."""
    font_size = max(28, int(min(width, height) * 0.052))
    title_size = max(32, int(min(width, height) * 0.058))
    wm_size = max(18, int(min(width, height) * 0.025))

    primary_ass = _hex_to_ass_bgr(accent_color, "00")
    secondary_ass = _hex_to_ass_bgr(text_color, "00")
    header = f"""[Script Info]
Title: {title}
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,Segoe UI,{font_size},{primary_ass},{secondary_ass},&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,2.5,1.2,5,40,40,40,1
Style: Header,Segoe UI,{title_size},{secondary_ass},{secondary_ass},&H00000000,&H50000000,1,0,0,0,100,100,0,0,1,2,1,8,40,40,48,1
Style: Watermark,Segoe UI,{wm_size},&H66FFFFFF,&H66FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,3,24,24,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = [
        f"Dialogue: 1,0:00:00.00,{_format_ass_time(duration_sec)},Header,,0,0,0,,{{\\fad(400,400)}}{title}  •  {artist}"
    ]
    if watermark:
        events.append(
            f"Dialogue: 1,0:00:00.00,{_format_ass_time(duration_sec)},Watermark,,0,0,0,,{watermark}"
        )

    blocks: List[Tuple[float, float, str]] = []
    if srt_path and Path(srt_path).is_file():
        blocks = _parse_srt_blocks(Path(srt_path).read_text(encoding="utf-8"))

    if not blocks:
        clean_lines = [
            ln.strip()
            for ln in lyrics.splitlines()
            if ln.strip() and not (ln.strip().startswith("[") and ln.strip().endswith("]"))
        ]
        if not clean_lines:
            clean_lines = [title, artist or "Instrumental"]
        seg_dur = max(1.0, (duration_sec - 1.0) / len(clean_lines))
        t = 0.5
        for ln in clean_lines:
            blocks.append((t, min(duration_sec, t + seg_dur), ln))
            t += seg_dur

    for st, en, line_text in blocks:
        words = line_text.split()
        if not words:
            continue
        total_cs = max(20, int(round((en - st) * 100)))
        per_word = max(5, total_cs // len(words))
        karaoke_parts = []
        used = 0
        for idx, w in enumerate(words):
            dur_cs = (total_cs - used) if idx == len(words) - 1 else per_word
            used += dur_cs
            karaoke_parts.append(f"{{\\kf{max(2, dur_cs)}}}{w}")
        k_line = " ".join(karaoke_parts)
        events.append(
            f"Dialogue: 0,{_format_ass_time(st)},{_format_ass_time(en)},Lyric,,0,0,0,,{{\\fad(120,120)}}{k_line}"
        )

    return header + "\n".join(events) + "\n"


def _nvenc_available() -> bool:
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=6,
            encoding="utf-8",
            errors="replace",
        )
        return "h264_nvenc" in (proc.stdout or "")
    except Exception:
        return False


def generate_lyrics_video(
    audio_path: Path,
    output_path: Path,
    title: str = "Magic AI Audio Studio",
    artist: str = "AI Vocal Studio",
    lyrics: str = "",
    srt_path: Optional[Path] = None,
    aspect_ratio: str = "16:9",
    resolution: str = "1080p",
    background_path: Optional[Path] = None,
    bg_color: str = "#0b1020",
    accent_color: str = "#38bdf8",
    text_color: str = "#f8fafc",
    watermark: str = "Magic AI Audio Studio",
    show_waveform: bool = True,
    use_gpu_encoder: bool = True,
) -> Dict[str, Any]:
    audio_path = Path(audio_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() != ".mp4":
        output_path = output_path.with_suffix(".mp4")

    analysis = AudioProcessor.analyze_audio(audio_path)
    duration_sec = max(1.0, float(analysis["duration_sec"]))
    width, height = RESOLUTION_MAP.get((aspect_ratio, resolution), (1920, 1080))

    ass_content = build_karaoke_ass(
        duration_sec=duration_sec,
        width=width,
        height=height,
        title=title,
        artist=artist,
        lyrics=lyrics,
        srt_path=srt_path,
        accent_color=accent_color,
        text_color=text_color,
        watermark=watermark,
    )
    ass_path = output_path.with_suffix(".ass")
    ass_path.write_text(ass_content, encoding="utf-8")
    ass_filter_arg = str(ass_path).replace("\\", "/").replace(":", "\\:")

    bg_hex = "0x" + bg_color.strip().lstrip("#")
    wave_color = "0x" + accent_color.strip().lstrip("#")
    wave_h = max(120, int(height * 0.16))

    inputs: List[str] = []
    if background_path and Path(background_path).is_file():
        bg_ext = Path(background_path).suffix.lower()
        if bg_ext in (".mp4", ".mov", ".mkv", ".webm"):
            inputs.extend(["-stream_loop", "-1", "-i", str(Path(background_path).resolve())])
        else:
            inputs.extend(["-loop", "1", "-i", str(Path(background_path).resolve())])
        bg_filter = f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},eq=brightness=-0.15:saturation=0.95[bg]"
    else:
        inputs.extend(["-f", "lavfi", "-i", f"color=c={bg_hex}:s={width}x{height}:r=30:d={duration_sec:.3f}"])
        bg_filter = "[0:v]format=yuv420p[bg]"

    inputs.extend(["-i", str(audio_path)])

    if show_waveform:
        filter_complex = (
            f"{bg_filter};"
            f"[1:a]showwaves=s={width}x{wave_h}:mode=cline:rate=30:colors={wave_color}[wave];"
            f"[bg][wave]overlay=0:H-{wave_h + 40}:shortest=1[vwave];"
            f"[vwave]ass='{ass_filter_arg}'[vout]"
        )
    else:
        filter_complex = f"{bg_filter};[bg]ass='{ass_filter_arg}'[vout]"

    encoders_to_try = ["h264_nvenc", "libx264"] if (use_gpu_encoder and _nvenc_available()) else ["libx264"]
    last_err = ""
    used_encoder = "libx264"

    for enc in encoders_to_try:
        cmd = [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "1:a",
            "-c:v",
            enc,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-t",
            f"{duration_sec:.3f}",
            str(output_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
            used_encoder = enc
            break
        last_err = proc.stderr or proc.stdout
    else:
        raise RuntimeError(f"FFmpeg MP4 render failed: {last_err}")

    return {
        "output_path": str(output_path),
        "ass_path": str(ass_path),
        "width": width,
        "height": height,
        "duration_sec": duration_sec,
        "encoder_used": used_encoder,
        "size_bytes": output_path.stat().st_size,
    }
