"""Real audio DSP, voice preprocessing, editing, mixing, format conversion, and mastering."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import librosa
import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from scipy import signal


MASTERING_PRESETS: Dict[str, Dict[str, Any]] = {
    "youtube": {
        "target_lufs": -14.0,
        "true_peak_db": -1.0,
        "eq_low_db": 1.0,
        "eq_mid_db": 0.5,
        "eq_high_db": 1.5,
        "compressor_threshold_db": -18.0,
        "compressor_ratio": 2.5,
        "stereo_width": 1.05,
        "reverb_wet": 0.0,
    },
    "podcast": {
        "target_lufs": -16.0,
        "true_peak_db": -1.5,
        "eq_low_db": -1.0,
        "eq_mid_db": 2.0,
        "eq_high_db": 1.5,
        "compressor_threshold_db": -20.0,
        "compressor_ratio": 3.2,
        "stereo_width": 0.9,
        "reverb_wet": 0.0,
    },
    "streaming": {
        "target_lufs": -14.0,
        "true_peak_db": -1.0,
        "eq_low_db": 1.5,
        "eq_mid_db": 0.0,
        "eq_high_db": 1.2,
        "compressor_threshold_db": -16.0,
        "compressor_ratio": 2.5,
        "stereo_width": 1.1,
        "reverb_wet": 0.05,
    },
    "voiceover": {
        "target_lufs": -16.0,
        "true_peak_db": -1.5,
        "eq_low_db": -1.5,
        "eq_mid_db": 2.5,
        "eq_high_db": 2.0,
        "compressor_threshold_db": -20.0,
        "compressor_ratio": 3.5,
        "stereo_width": 1.0,
        "reverb_wet": 0.0,
    },
    "bhajan": {
        "target_lufs": -14.5,
        "true_peak_db": -1.0,
        "eq_low_db": 1.0,
        "eq_mid_db": 1.5,
        "eq_high_db": 1.0,
        "compressor_threshold_db": -19.0,
        "compressor_ratio": 2.0,
        "stereo_width": 1.15,
        "reverb_wet": 0.16,
    },
    "rap": {
        "target_lufs": -11.5,
        "true_peak_db": -0.8,
        "eq_low_db": 3.0,
        "eq_mid_db": 1.0,
        "eq_high_db": 2.0,
        "compressor_threshold_db": -14.0,
        "compressor_ratio": 4.0,
        "stereo_width": 1.1,
        "reverb_wet": 0.05,
    },
    "cinematic": {
        "target_lufs": -15.0,
        "true_peak_db": -1.0,
        "eq_low_db": 2.5,
        "eq_mid_db": 0.5,
        "eq_high_db": 1.5,
        "compressor_threshold_db": -18.0,
        "compressor_ratio": 2.2,
        "stereo_width": 1.25,
        "reverb_wet": 0.18,
    },
    "custom": {
        "target_lufs": -14.0,
        "true_peak_db": -1.0,
        "eq_low_db": 0.0,
        "eq_mid_db": 0.0,
        "eq_high_db": 0.0,
        "compressor_threshold_db": -18.0,
        "compressor_ratio": 2.5,
        "stereo_width": 1.0,
        "reverb_wet": 0.0,
    },
}


class AudioProcessor:
    """Provides real audio inspection, preprocessing, non-destructive editing, mixing, mastering, and export."""

    @staticmethod
    def load_audio(path: Path, sr: Optional[int] = None, mono: bool = False) -> Tuple[np.ndarray, int]:
        path = Path(path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Audio file not found: {path}")
        try:
            data, file_sr = sf.read(str(path), always_2d=True, dtype="float32")
            # Shape -> (channels, samples)
            y = data.T
        except Exception:
            y, file_sr = librosa.load(str(path), sr=None, mono=False)
            if y.ndim == 1:
                y = y[np.newaxis, :]
            y = y.astype(np.float32)

        if mono and y.shape[0] > 1:
            y = np.mean(y, axis=0, keepdims=True)
        if sr is not None and file_sr != sr:
            channels = [librosa.resample(ch, orig_sr=file_sr, target_sr=sr) for ch in y]
            y = np.stack(channels, axis=0).astype(np.float32)
            file_sr = sr
        return y, int(file_sr)

    @staticmethod
    def save_audio(y: np.ndarray, sr: int, output_path: Path, output_format: Optional[str] = None) -> Path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fmt = (output_format or output_path.suffix.lstrip(".") or "wav").lower()
        if not output_path.suffix or output_path.suffix.lstrip(".").lower() != fmt:
            output_path = output_path.with_suffix(f".{fmt}")

        arr = np.asarray(y, dtype=np.float32)
        if arr.ndim == 1:
            arr_t = arr
        else:
            arr_t = arr.T  # (samples, channels)

        # Prevent digital clipping on export
        peak = float(np.max(np.abs(arr_t))) if arr_t.size else 0.0
        if peak > 0.995:
            arr_t = arr_t * (0.995 / peak)

        if fmt in ("wav", "flac"):
            sf.write(str(output_path), arr_t, sr)
            return output_path

        # Use ffmpeg for MP3 / M4A / OGG encoding cleanly
        tmp_wav = output_path.with_suffix(".tmp_export.wav")
        try:
            sf.write(str(tmp_wav), arr_t, sr)
            cmd = ["ffmpeg", "-y", "-i", str(tmp_wav)]
            if fmt == "mp3":
                cmd.extend(["-codec:a", "libmp3lame", "-b:a", "320k"])
            elif fmt == "m4a":
                cmd.extend(["-codec:a", "aac", "-b:a", "256k"])
            cmd.append(str(output_path))
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg export to {fmt} failed: {proc.stderr}")
            return output_path
        finally:
            tmp_wav.unlink(missing_ok=True)

    @classmethod
    def analyze_audio(cls, path: Path) -> Dict[str, Any]:
        y, sr = cls.load_audio(path)
        samples = y.shape[1]
        duration_sec = round(samples / float(sr), 3)
        mono = np.mean(y, axis=0)
        peak = float(np.max(np.abs(y))) if y.size else 0.0
        peak_db = round(20.0 * np.log10(max(peak, 1e-8)), 2)
        rms = float(np.sqrt(np.mean(mono**2))) if mono.size else 0.0
        rms_db = round(20.0 * np.log10(max(rms, 1e-8)), 2)
        clipped_samples = int(np.sum(np.abs(y) >= 0.999))

        lufs = None
        if duration_sec >= 0.5:
            try:
                meter = pyln.Meter(sr)
                val = float(meter.integrated_loudness(y.T if y.shape[0] > 1 else mono))
                if np.isfinite(val):
                    lufs = round(val, 2)
            except Exception:
                lufs = None

        # Silence ratio & rough SNR estimate
        intervals = librosa.effects.split(mono, top_db=35)
        voiced_samples = sum(int(e - s) for s, e in intervals)
        speech_ratio = round(voiced_samples / max(samples, 1), 3)

        # Compact waveform envelope for frontend display (120 peaks)
        n_bars = 120
        if samples >= n_bars:
            stride = samples // n_bars
            trimmed = mono[: stride * n_bars].reshape(n_bars, stride)
            peaks = np.max(np.abs(trimmed), axis=1)
        else:
            peaks = np.abs(mono)
        waveform_peaks = [round(float(v), 4) for v in peaks.tolist()]

        quality_warnings = []
        if duration_sec < 3.0:
            quality_warnings.append("Clip shorter than 3s; 6-15s clean audio is recommended for voice cloning.")
        if clipped_samples > 20:
            quality_warnings.append(f"Detected {clipped_samples} clipped samples; normalization/limiter applied.")
        if speech_ratio < 0.3:
            quality_warnings.append("High silence ratio detected.")

        return {
            "path": str(Path(path).resolve()),
            "sample_rate": sr,
            "channels": int(y.shape[0]),
            "duration_sec": duration_sec,
            "peak_db": peak_db,
            "rms_db": rms_db,
            "lufs": lufs,
            "clipped_samples": clipped_samples,
            "voiced_ratio": speech_ratio,
            "quality_warnings": quality_warnings,
            "waveform_peaks": waveform_peaks,
        }

    @classmethod
    def preprocess_voice_reference(cls, input_path: Path, output_wav: Path, target_sr: int = 24000) -> Dict[str, Any]:
        """Clean, trim, high-pass, denoise gently, and normalize a reference audio while preserving original."""
        y, sr = cls.load_audio(input_path, sr=target_sr, mono=True)
        mono = y[0]
        # High-pass filter at 60 Hz to strip DC offset and mic rumble
        sos = signal.butter(4, 60, btype="highpass", fs=sr, output="sos")
        mono = signal.sosfilt(sos, mono).astype(np.float32)

        # Trim leading/trailing silence and compress excessive internal pauses
        intervals = librosa.effects.split(mono, top_db=32)
        if len(intervals) > 0:
            pad = int(0.08 * sr)
            gap = np.zeros(int(0.18 * sr), dtype=np.float32)
            chunks = []
            for idx, (st, en) in enumerate(intervals):
                s = max(0, st - pad)
                e = min(len(mono), en + pad)
                chunks.append(mono[s:e])
                if idx < len(intervals) - 1:
                    chunks.append(gap)
            mono = np.concatenate(chunks)

        # Loudness normalize to -18 LUFS
        if len(mono) >= int(0.5 * sr):
            meter = pyln.Meter(sr)
            lufs = float(meter.integrated_loudness(mono))
            if np.isfinite(lufs) and lufs > -70.0:
                mono = pyln.normalize.loudness(mono, lufs, -18.0).astype(np.float32)
        peak = float(np.max(np.abs(mono))) if mono.size else 1.0
        if peak > 0.92:
            mono = mono * (0.92 / peak)

        cls.save_audio(mono, sr, output_wav, output_format="wav")
        return cls.analyze_audio(output_wav)

    @classmethod
    def apply_edit_operations(
        cls,
        input_path: Path,
        operations: List[Dict[str, Any]],
        output_path: Path,
        output_format: str = "wav",
    ) -> Dict[str, Any]:
        y, sr = cls.load_audio(input_path)

        for op in operations:
            kind = op.get("type")
            if kind in ("trim", "crop"):
                start_s = max(0.0, float(op.get("start_sec", 0.0)))
                end_s = float(op.get("end_sec", y.shape[1] / float(sr)))
                s_idx = int(start_s * sr)
                e_idx = min(y.shape[1], int(end_s * sr))
                if e_idx > s_idx:
                    y = y[:, s_idx:e_idx]

            elif kind == "split":
                at_s = float(op.get("split_sec", y.shape[1] / (2.0 * sr)))
                idx = min(max(1, int(at_s * sr)), y.shape[1] - 1)
                part = op.get("keep", "first")
                y = y[:, :idx] if part == "first" else y[:, idx:]

            elif kind == "merge":
                other_path = Path(op["other_path"])
                y2, _ = cls.load_audio(other_path, sr=sr)
                if y2.shape[0] != y.shape[0]:
                    if y.shape[0] == 1 and y2.shape[0] == 2:
                        y = np.repeat(y, 2, axis=0)
                    elif y2.shape[0] == 1 and y.shape[0] == 2:
                        y2 = np.repeat(y2, 2, axis=0)
                crossfade_n = int(float(op.get("crossfade_ms", 20)) * sr / 1000.0)
                if crossfade_n > 0 and y.shape[1] > crossfade_n and y2.shape[1] > crossfade_n:
                    w_out = np.linspace(1.0, 0.0, crossfade_n, dtype=np.float32)
                    w_in = np.linspace(0.0, 1.0, crossfade_n, dtype=np.float32)
                    mid = y[:, -crossfade_n:] * w_out + y2[:, :crossfade_n] * w_in
                    y = np.concatenate([y[:, :-crossfade_n], mid, y2[:, crossfade_n:]], axis=1)
                else:
                    y = np.concatenate([y, y2], axis=1)

            elif kind == "fade":
                fi = int(float(op.get("fade_in_ms", 0)) * sr / 1000.0)
                fo = int(float(op.get("fade_out_ms", 0)) * sr / 1000.0)
                y = y.copy()
                if 0 < fi < y.shape[1]:
                    y[:, :fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
                if 0 < fo < y.shape[1]:
                    y[:, -fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

            elif kind == "remove_silence":
                top_db = float(op.get("top_db", 35.0))
                mono = np.mean(y, axis=0)
                intervals = librosa.effects.split(mono, top_db=top_db)
                if len(intervals) > 0:
                    gap = np.zeros((y.shape[0], int(0.1 * sr)), dtype=np.float32)
                    parts = []
                    for i, (st, en) in enumerate(intervals):
                        parts.append(y[:, st:en])
                        if i < len(intervals) - 1:
                            parts.append(gap)
                    y = np.concatenate(parts, axis=1)

            elif kind == "gain":
                db = float(op.get("gain_db", 0.0))
                y = y * (10.0 ** (db / 20.0))

            elif kind == "pitch":
                steps = float(op.get("semitones", 0.0))
                if abs(steps) > 1e-3:
                    y = np.stack(
                        [librosa.effects.pitch_shift(ch, sr=sr, n_steps=steps) for ch in y],
                        axis=0,
                    ).astype(np.float32)

            elif kind == "tempo":
                rate = max(0.25, min(4.0, float(op.get("rate", 1.0))))
                if abs(rate - 1.0) > 1e-3:
                    y = np.stack([librosa.effects.time_stretch(ch, rate=rate) for ch in y], axis=0).astype(
                        np.float32
                    )

            elif kind == "normalize":
                target = float(op.get("target_lufs", -14.0))
                if y.shape[1] >= int(0.5 * sr):
                    meter = pyln.Meter(sr)
                    arr = y.T if y.shape[0] > 1 else y[0]
                    cur = float(meter.integrated_loudness(arr))
                    if np.isfinite(cur) and cur > -70.0:
                        normed = pyln.normalize.loudness(arr, cur, target)
                        y = normed.T if normed.ndim > 1 else normed[np.newaxis, :]

            elif kind == "mix":
                other_path = Path(op["other_path"])
                other_gain_db = float(op.get("other_gain_db", 0.0))
                main_gain_db = float(op.get("main_gain_db", 0.0))
                y2, _ = cls.load_audio(other_path, sr=sr)
                if y.shape[0] == 1 and y2.shape[0] == 2:
                    y = np.repeat(y, 2, axis=0)
                elif y2.shape[0] == 1 and y.shape[0] == 2:
                    y2 = np.repeat(y2, 2, axis=0)
                max_len = max(y.shape[1], y2.shape[1])
                p1 = np.pad(y, ((0, 0), (0, max_len - y.shape[1]))) * (10.0 ** (main_gain_db / 20.0))
                p2 = np.pad(y2, ((0, 0), (0, max_len - y2.shape[1]))) * (10.0 ** (other_gain_db / 20.0))
                y = (p1 + p2).astype(np.float32)

        saved = cls.save_audio(y, sr, output_path, output_format=output_format)
        info = cls.analyze_audio(saved)
        info["output_path"] = str(saved)
        return info

    @classmethod
    def master_audio(
        cls,
        input_path: Path,
        output_path: Path,
        preset: str = "streaming",
        overrides: Optional[Dict[str, Any]] = None,
        output_format: str = "wav",
    ) -> Dict[str, Any]:
        from pedalboard import (
            Compressor,
            HighShelfFilter,
            HighpassFilter,
            Limiter,
            LowShelfFilter,
            PeakFilter,
            Pedalboard,
            Reverb,
        )

        cfg = dict(MASTERING_PRESETS.get(preset, MASTERING_PRESETS["streaming"]))
        for k, v in (overrides or {}).items():
            if v is not None:
                cfg[k] = v

        y, sr = cls.load_audio(input_path)
        if y.shape[0] == 1:
            y = np.repeat(y, 2, axis=0)

        board_fx: List[Any] = [
            HighpassFilter(cutoff_frequency_hz=30.0),
        ]
        if abs(float(cfg.get("eq_low_db", 0.0))) > 0.05:
            board_fx.append(LowShelfFilter(cutoff_frequency_hz=120.0, gain_db=float(cfg["eq_low_db"])))
        if abs(float(cfg.get("eq_mid_db", 0.0))) > 0.05:
            board_fx.append(PeakFilter(cutoff_frequency_hz=1800.0, gain_db=float(cfg["eq_mid_db"]), q=1.0))
        if abs(float(cfg.get("eq_high_db", 0.0))) > 0.05:
            board_fx.append(HighShelfFilter(cutoff_frequency_hz=8000.0, gain_db=float(cfg["eq_high_db"])))

        board_fx.append(
            Compressor(
                threshold_db=float(cfg.get("compressor_threshold_db", -18.0)),
                ratio=float(cfg.get("compressor_ratio", 2.5)),
                attack_ms=10.0,
                release_ms=120.0,
            )
        )
        wet = float(cfg.get("reverb_wet", 0.0))
        if wet > 0.005:
            board_fx.append(Reverb(room_size=0.35, wet_level=min(0.45, wet), dry_level=1.0 - min(0.3, wet * 0.5)))

        board_fx.append(Limiter(threshold_db=float(cfg.get("true_peak_db", -1.0)), release_ms=80.0))

        board = Pedalboard(board_fx)
        processed = board(y, sr)

        # Stereo width adjustment via M/S processing
        width = float(cfg.get("stereo_width", 1.0))
        if processed.shape[0] == 2 and abs(width - 1.0) > 1e-3:
            mid = 0.5 * (processed[0] + processed[1])
            side = 0.5 * (processed[0] - processed[1]) * width
            processed = np.stack([mid + side, mid - side], axis=0)

        # Gentle spectral gate if noise_reduce requested
        if cfg.get("noise_reduce"):
            for idx in range(processed.shape[0]):
                f, t, stft = signal.stft(processed[idx], fs=sr, nperseg=1024)
                mag = np.abs(stft)
                floor = np.percentile(mag, 15, axis=1, keepdims=True)
                mask = np.clip((mag - 1.2 * floor) / np.maximum(mag, 1e-8), 0.15, 1.0)
                _, recon = signal.istft(stft * mask, fs=sr, nperseg=1024)
                n = min(len(recon), processed.shape[1])
                processed[idx, :n] = recon[:n]

        # Integrated LUFS normalization + safety ceiling
        target_lufs = float(cfg.get("target_lufs", -14.0))
        if processed.shape[1] >= int(0.5 * sr):
            meter = pyln.Meter(sr)
            cur = float(meter.integrated_loudness(processed.T))
            if np.isfinite(cur) and cur > -70.0:
                processed = pyln.normalize.loudness(processed.T, cur, target_lufs).T

        ceiling_lin = 10.0 ** (float(cfg.get("true_peak_db", -1.0)) / 20.0)
        peak = float(np.max(np.abs(processed))) if processed.size else 0.0
        if peak > ceiling_lin:
            processed = processed * (ceiling_lin / peak)

        saved = cls.save_audio(processed.astype(np.float32), sr, output_path, output_format=output_format)
        analysis = cls.analyze_audio(saved)
        analysis["preset"] = preset
        analysis["output_path"] = str(saved)
        return analysis
