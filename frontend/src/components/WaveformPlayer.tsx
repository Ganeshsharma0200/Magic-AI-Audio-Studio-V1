import React, { useEffect, useRef, useState } from "react";
import { Download, Pause, Play, Volume2 } from "lucide-react";
import { PlayableTrack } from "../types/studio";
import { apiRequest, fileStreamUrl } from "../services/api";

interface Props {
  track: PlayableTrack | null;
}

export const WaveformPlayer: React.FC<Props> = ({ track }) => {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [peaks, setPeaks] = useState<number[]>([]);

  useEffect(() => {
    setPlaying(false);
    setCurrentTime(0);
    setDuration(0);
    if (!track) {
      setPeaks([]);
      return;
    }
    if (track.peaks && track.peaks.length > 0) {
      setPeaks(track.peaks);
    } else {
      apiRequest("/api/audio/analyze", {
        method: "POST",
        body: JSON.stringify({ file_path: track.filePath }),
      })
        .then((res) => setPeaks(res.waveform_peaks || []))
        .catch(() => setPeaks([]));
    }
    const audio = audioRef.current;
    if (audio) {
      audio.load();
    }
  }, [track?.filePath]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space" && track && audioRef.current) {
        e.preventDefault();
        togglePlay();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [track, playing]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const bars = peaks.length ? peaks : Array.from({ length: 80 }, () => 0.15);
    const barW = Math.max(2, w / bars.length - 1);
    const progress = duration > 0 ? currentTime / duration : 0;

    bars.forEach((amp, i) => {
      const norm = Math.max(0.08, Math.min(1, amp));
      const bh = norm * (h - 6);
      const x = i * (w / bars.length);
      const y = (h - bh) / 2;
      const played = i / bars.length <= progress;
      ctx.fillStyle = played ? "#38bdf8" : "rgba(148, 163, 184, 0.35)";
      ctx.fillRect(x, y, barW, bh);
    });
  }, [peaks, currentTime, duration]);

  const togglePlay = () => {
    const audio = audioRef.current;
    if (!audio || !track) return;
    if (playing) {
      audio.pause();
      setPlaying(false);
    } else {
      audio.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    }
  };

  const handleSeek = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const audio = audioRef.current;
    const canvas = canvasRef.current;
    if (!audio || !canvas || duration <= 0) return;
    const rect = canvas.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    audio.currentTime = ratio * duration;
    setCurrentTime(audio.currentTime);
  };

  const fmt = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s.toString().padStart(2, "0")}`;
  };

  return (
    <div className="border-t border-slate-800 bg-slate-900/95 backdrop-blur px-4 py-2.5 flex items-center gap-4">
      <audio
        ref={audioRef}
        src={track ? fileStreamUrl(track.filePath) : undefined}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onEnded={() => setPlaying(false)}
      />

      <button
        type="button"
        disabled={!track}
        onClick={togglePlay}
        className="w-10 h-10 rounded-full bg-sky-500 hover:bg-sky-400 disabled:bg-slate-700 disabled:text-slate-500 text-slate-950 flex items-center justify-center transition shrink-0"
        title="Play / Pause (Space)"
      >
        {playing ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5 ml-0.5" />}
      </button>

      <div className="min-w-[160px] max-w-[240px] truncate">
        <div className="text-sm font-medium text-slate-100 truncate">
          {track ? track.title : "No active track"}
        </div>
        <div className="text-xs text-slate-400 truncate">
          {track ? track.subtitle || track.filePath.split(/[\\/]/).pop() : "Generate or select audio"}
        </div>
      </div>

      <div className="flex-1 flex items-center gap-3 min-w-0">
        <span className="text-xs font-mono text-slate-400 w-10 text-right">{fmt(currentTime)}</span>
        <canvas
          ref={canvasRef}
          width={640}
          height={38}
          onClick={handleSeek}
          className="flex-1 h-9 cursor-pointer rounded bg-slate-950/60"
        />
        <span className="text-xs font-mono text-slate-400 w-10">{fmt(duration)}</span>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <Volume2 className="w-4 h-4 text-slate-400" />
        {track && (
          <a
            href={fileStreamUrl(track.filePath)}
            download
            className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            Export
          </a>
        )}
      </div>
    </div>
  );
};
