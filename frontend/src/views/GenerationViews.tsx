import React, { useState } from "react";
import { Disc3, FileText, Mic2, Music, Play, Sparkles, Upload, Wand2 } from "lucide-react";
import { PlayableTrack, SongRecord, StudioJob, VoiceProfile } from "../types/studio";
import { apiRequest, fileStreamUrl, uploadStudioFile } from "../services/api";

const GENRES = [
  "bollywood", "romantic", "sad", "devotional", "bhajan", "punjabi", "hip-hop", "rap",
  "edm", "dj", "pop", "rock", "classical", "lo-fi", "cinematic", "meditation", "kids", "folk",
];
const STRUCTURES = ["intro", "verse", "pre-chorus", "chorus", "bridge", "hook", "instrumental break", "outro"];
const LANGUAGES = [
  { code: "hi", label: "Hindi (hi)" },
  { code: "en", label: "English (en)" },
  { code: "pa", label: "Punjabi / Hinglish" },
  { code: "bn", label: "Bengali (bn)" },
  { code: "ta", label: "Tamil (ta)" },
  { code: "te", label: "Telugu (te)" },
  { code: "mr", label: "Marathi (mr)" },
];

interface CommonGenProps {
  voices: VoiceProfile[];
  songs: SongRecord[];
  jobs: StudioJob[];
  onPlayTrack: (t: PlayableTrack) => void;
  onRefresh: () => void;
}

export const SongGeneratorView: React.FC<CommonGenProps & { defaultInstrumental?: boolean }> = ({
  voices,
  songs,
  jobs,
  onPlayTrack,
  onRefresh,
  defaultInstrumental = false,
}) => {
  const [mode, setMode] = useState<"simple" | "advanced">("simple");
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState(
    defaultInstrumental
      ? "Soulful cinematic piano, bansuri flute, acoustic guitar and warm atmospheric pads"
      : "Three-minute emotional Hindi romantic song with expressive male vocals, grand piano, acoustic guitar and cinematic drums"
  );
  const [lyrics, setLyrics] = useState("");
  const [genre, setGenre] = useState(defaultInstrumental ? "cinematic" : "bollywood");
  const [mood, setMood] = useState("romantic");
  const [language, setLanguage] = useState("hi");
  const [vocalType, setVocalType] = useState("male");
  const [voiceProfileId, setVoiceProfileId] = useState("");
  const [durationSec, setDurationSec] = useState(45);
  const [bpm, setBpm] = useState<string>("92");
  const [keyScale, setKeyScale] = useState("C Minor");
  const [instruments, setInstruments] = useState("piano, acoustic guitar, strings, cinematic drums");
  const [steps, setSteps] = useState(8);
  const [guidance, setGuidance] = useState(7.0);
  const [seed, setSeed] = useState(-1);
  const [variations, setVariations] = useState(1);
  const [outputFormat, setOutputFormat] = useState("wav");
  const [taskType, setTaskType] = useState("text2music");
  const [srcAudioPath, setSrcAudioPath] = useState("");
  const [refAudioPath, setRefAudioPath] = useState("");
  const [loraPath, setLoraPath] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const activeSongJobs = jobs.filter((j) => (j.job_type === "song" || j.job_type === "instrumental") && ["queued", "running"].includes(j.status));

  const appendTag = (tag: string) => setLyrics((prev) => `${prev}${prev ? "\n\n" : ""}[${tag}]\n`);

  const planWithOllama = async () => {
    setBusy(true);
    setMsg("Generating title, style, and lyrics with local Ollama LLM...");
    try {
      const bp = await apiRequest("/api/lyrics/generate", {
        method: "POST",
        body: JSON.stringify({ prompt, language, genre, mood, task: "song_blueprint" }),
      });
      if (bp.title) setTitle(bp.title);
      if (bp.style_prompt) setPrompt(bp.style_prompt);
      if (bp.lyrics) setLyrics(bp.lyrics);
      if (bp.bpm) setBpm(String(bp.bpm));
      if (bp.key_scale) setKeyScale(bp.key_scale);
      setMsg(`Blueprint planned with ${bp.llm_model || "Ollama"} (unloaded from VRAM).`);
    } catch (e: any) {
      setMsg(`Ollama planner note: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleUploadAudio = async (file: File, setter: (v: string) => void) => {
    try {
      const up = await uploadStudioFile(file, "song_cond");
      setter(up.file_path);
      setMsg(`Uploaded conditioning audio: ${up.filename}`);
    } catch (e: any) {
      setMsg(`Upload error: ${e.message}`);
    }
  };

  const submit = async () => {
    setBusy(true);
    setMsg("");
    try {
      const res = await apiRequest("/api/songs/generate", {
        method: "POST",
        body: JSON.stringify({
          mode,
          title: title || undefined,
          prompt,
          lyrics,
          style: prompt,
          genre,
          mood,
          language,
          vocal_type: vocalType,
          instrumental_only: defaultInstrumental,
          voice_profile_id: voiceProfileId || null,
          duration_sec: durationSec,
          bpm: bpm ? Number(bpm) : null,
          key_scale: keyScale,
          instruments: instruments.split(",").map((s) => s.trim()).filter(Boolean),
          steps,
          guidance_scale: guidance,
          seed,
          variations,
          output_format: outputFormat,
          task_type: taskType,
          src_audio_path: srcAudioPath || null,
          reference_audio_path: refAudioPath || null,
          lora_path: loraPath || null,
          auto_plan_with_ollama: mode === "simple",
          async_job: true,
        }),
      });
      setMsg(`Queued ${res.jobs?.length || 1} job(s) (ID: ${res.job_id}). Watch live progress below!`);
      onRefresh();
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2">
            {defaultInstrumental ? <Disc3 className="w-6 h-6 text-purple-400" /> : <Music className="w-6 h-6 text-sky-400" />}
            {defaultInstrumental ? "Instrumental Generator (ACE-Step 1.5)" : "AI Song Generator (ACE-Step 1.5 + RVC)"}
          </h2>
          <p className="text-sm text-slate-400">
            Generate full original songs or instrumentals locally with MIT-licensed ACE-Step 1.5 and optional saved Voice Profile conversion.
          </p>
        </div>
        {!defaultInstrumental && (
          <div className="flex bg-slate-900 border border-slate-800 rounded-lg p-1">
            {(["simple", "advanced"] as const).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`px-3 py-1.5 rounded-md text-xs font-medium capitalize ${
                  mode === m ? "bg-sky-500 text-slate-950" : "text-slate-400 hover:text-white"
                }`}
              >
                {m} Mode
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Song Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Auto-generated if empty"
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs text-slate-400">Description / Style & Instrumentation Prompt</label>
              <button
                type="button"
                disabled={busy}
                onClick={planWithOllama}
                className="text-xs text-sky-400 hover:text-sky-300 flex items-center gap-1"
              >
                <Sparkles className="w-3.5 h-3.5" /> Auto-Plan Blueprint with Ollama
              </button>
            </div>
            <textarea
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm"
            />
          </div>

          {!defaultInstrumental && (
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                <label className="text-xs text-slate-400">Lyrics (optional in Simple Mode)</label>
                <div className="flex flex-wrap gap-1">
                  {STRUCTURES.map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      onClick={() => appendTag(tag)}
                      className="text-[11px] px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
                    >
                      +[{tag}]
                    </button>
                  ))}
                </div>
              </div>
              <textarea
                rows={6}
                value={lyrics}
                onChange={(e) => setLyrics(e.target.value)}
                placeholder="[verse]&#10;Enter your Hindi, English, or Punjabi lyrics..."
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm font-mono"
              />
            </div>
          )}

          {(mode === "advanced" || defaultInstrumental) && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2 border-t border-slate-800">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Genre</label>
                <select value={genre} onChange={(e) => setGenre(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm">
                  {GENRES.map((g) => <option key={g} value={g}>{g}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Mood</label>
                <input value={mood} onChange={(e) => setMood(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">BPM</label>
                <input type="number" value={bpm} onChange={(e) => setBpm(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Key / Scale</label>
                <input value={keyScale} onChange={(e) => setKeyScale(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Duration (sec)</label>
                <input type="number" min={10} max={600} value={durationSec} onChange={(e) => setDurationSec(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Steps (8=Turbo)</label>
                <input type="number" min={1} max={100} value={steps} onChange={(e) => setSteps(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Guidance</label>
                <input type="number" step={0.5} value={guidance} onChange={(e) => setGuidance(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Seed (-1 random)</label>
                <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Task Mode</label>
                <select value={taskType} onChange={(e) => setTaskType(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm">
                  <option value="text2music">text2music (Generate New)</option>
                  <option value="cover">cover (Style/Lyrics Remix from Source Audio)</option>
                  <option value="repaint">repaint (Replace/Extend Section)</option>
                </select>
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Instruments</label>
                <input value={instruments} onChange={(e) => setInstruments(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm" />
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Source Audio (Cover/Repaint)</label>
                <div className="flex gap-2">
                  <input value={srcAudioPath} onChange={(e) => setSrcAudioPath(e.target.value)} placeholder="Optional path" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-xs" />
                  <label className="px-2 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
                    <Upload className="w-3.5 h-3.5" />
                    <input type="file" accept="audio/*" className="hidden" onChange={(e) => e.target.files?.[0] && handleUploadAudio(e.target.files[0], setSrcAudioPath)} />
                  </label>
                </div>
              </div>
              <div className="col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Style Reference / LoRA Path</label>
                <div className="flex gap-2">
                  <input value={loraPath || refAudioPath} onChange={(e) => setRefAudioPath(e.target.value)} placeholder="Reference audio or .safetensors LoRA" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1.5 text-xs" />
                  <label className="px-2 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
                    <Upload className="w-3.5 h-3.5" />
                    <input type="file" accept="audio/*,.safetensors" className="hidden" onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      handleUploadAudio(f, f.name.endsWith(".safetensors") ? setLoraPath : setRefAudioPath);
                    }} />
                  </label>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          {!defaultInstrumental && (
            <>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Vocal Type</label>
                <select value={vocalType} onChange={(e) => setVocalType(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
                  <option value="male">Male Vocals</option>
                  <option value="female">Female Vocals</option>
                  <option value="duet">Duet</option>
                  <option value="choir">Choir / Devotional Chorus</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Apply Saved Singing Voice Profile (Optional)</label>
                <select value={voiceProfileId} onChange={(e) => setVoiceProfileId(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
                  <option value="">Default ACE-Step Vocals</option>
                  {voices.filter((v) => v.voice_type !== "speech").map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name} {v.rvc_checkpoint_path ? "(RVC Ready)" : "(Needs RVC .pth)"}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Duration (sec)</label>
              <input type="number" min={10} max={600} value={durationSec} onChange={(e) => setDurationSec(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Variations</label>
              <input type="number" min={1} max={4} value={variations} onChange={(e) => setVariations(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">Export Format</label>
            <select value={outputFormat} onChange={(e) => setOutputFormat(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="wav">WAV (Lossless PCM)</option>
              <option value="mp3">MP3 (320 kbps)</option>
              <option value="flac">FLAC (Lossless Compressed)</option>
            </select>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={submit}
            className="w-full py-3 rounded-xl bg-gradient-to-r from-sky-500 to-purple-500 hover:from-sky-400 hover:to-purple-400 text-slate-950 font-semibold flex items-center justify-center gap-2 transition"
          >
            <Wand2 className="w-4 h-4" />
            {busy ? "Submitting..." : defaultInstrumental ? "Generate Instrumental" : "Generate Song"}
          </button>

          {msg && <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs text-sky-300">{msg}</div>}

          {activeSongJobs.length > 0 && (
            <div className="space-y-2 pt-2 border-t border-slate-800">
              <div className="text-xs font-semibold text-slate-300">Active Generation Queue</div>
              {activeSongJobs.map((j) => (
                <div key={j.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs">
                  <div className="flex justify-between">
                    <span className="truncate font-medium">{j.title}</span>
                    <span className="text-sky-400">{j.progress_pct}%</span>
                  </div>
                  <div className="text-slate-400 mt-0.5">{j.stage}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold mb-3">Recent Generated Songs</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {songs.slice(0, 9).map((s) => (
            <div key={s.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-sm font-medium truncate">{s.title}</div>
                <div className="text-xs text-slate-400">{s.genre} • {s.language} • {Math.round(s.duration_sec)}s</div>
              </div>
              {s.output_path && (
                <button
                  onClick={() => onPlayTrack({ title: s.title, subtitle: `${s.genre} (${s.language})`, filePath: s.output_path })}
                  className="p-2 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 text-sky-400 shrink-0"
                >
                  <Play className="w-4 h-4" />
                </button>
              )}
            </div>
          ))}
          {songs.length === 0 && <p className="text-xs text-slate-500">No songs generated yet.</p>}
        </div>
      </div>
    </div>
  );
};

export const LyricsGeneratorView: React.FC = () => {
  const [prompt, setPrompt] = useState("Write a heartfelt Hindi-English romantic monsoon song with memorable chorus and bridge");
  const [language, setLanguage] = useState("hi");
  const [genre, setGenre] = useState("romantic");
  const [mood, setMood] = useState("emotional");
  const [task, setTask] = useState<"lyrics" | "script" | "translate" | "enhance_prompt">("lyrics");
  const [output, setOutput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const run = async () => {
    setBusy(true);
    setErr("");
    try {
      const res = await apiRequest("/api/lyrics/generate", {
        method: "POST",
        body: JSON.stringify({ prompt, language, genre, mood, task }),
      });
      setOutput(res.text || res.lyrics || JSON.stringify(res, null, 2));
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><FileText className="w-6 h-6 text-sky-400" /> AI Lyrics & Script Studio (Ollama Local)</h2>
        <p className="text-sm text-slate-400">Original Hindi, English, Punjabi, Hinglish, Bhajan, Rap lyrics, narration scripts, and prompt enhancement. Unloads VRAM automatically.</p>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Task</label>
              <select value={task} onChange={(e) => setTask(e.target.value as any)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
                <option value="lyrics">Original Song Lyrics</option>
                <option value="script">YouTube / Story / Ad Script</option>
                <option value="enhance_prompt">Enhance Music Prompt</option>
                <option value="translate">Translate Lyrics / Script</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Language</label>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
                {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Genre / Style</label>
              <select value={genre} onChange={(e) => setGenre(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
                {GENRES.map((g) => <option key={g} value={g}>{g}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Mood</label>
              <input value={mood} onChange={(e) => setMood(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            </div>
          </div>
          <textarea rows={6} value={prompt} onChange={(e) => setPrompt(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-sm" />
          <button onClick={run} disabled={busy} className="w-full py-2.5 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
            {busy ? "Generating locally..." : "Generate with Local LLM"}
          </button>
          {err && <div className="text-xs text-rose-400">{err}</div>}
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 flex flex-col">
          <div className="flex justify-between items-center mb-2">
            <span className="text-xs font-semibold text-slate-300">Generated Output</span>
            {output && (
              <button onClick={() => navigator.clipboard.writeText(output)} className="text-xs text-sky-400 hover:underline">Copy</button>
            )}
          </div>
          <textarea
            value={output}
            onChange={(e) => setOutput(e.target.value)}
            rows={14}
            placeholder="Generated lyrics or script will appear here..."
            className="flex-1 w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-sm font-mono"
          />
        </div>
      </div>
    </div>
  );
};

export const VoiceoverView: React.FC<{ voices: VoiceProfile[]; onPlayTrack: (t: PlayableTrack) => void; onRefresh: () => void }> = ({
  voices,
  onPlayTrack,
  onRefresh,
}) => {
  const [text, setText] = useState("नमस्ते! यह मैजिक एआई ऑडियो स्टूडियो से तैयार एक स्थानीय वॉइसओवर है। Welcome to your persistent local voice studio.");
  const [voiceId, setVoiceId] = useState("");
  const [language, setLanguage] = useState("hi");
  const [speed, setSpeed] = useState(1.0);
  const [pitch, setPitch] = useState(0);
  const [pauseMs, setPauseMs] = useState(250);
  const [exaggeration, setExaggeration] = useState(0.5);
  const [cfgWeight, setCfgWeight] = useState(0.5);
  const [outputFormat, setOutputFormat] = useState("wav");
  const [exportSegments, setExportSegments] = useState(true);
  const [generateSrt, setGenerateSrt] = useState(true);
  const [dialogueMode, setDialogueMode] = useState(false);
  const [turns, setTurns] = useState<{ speaker: string; voice_profile_id: string; language: string; text: string }[]>([
    { speaker: "Host", voice_profile_id: "", language: "en", text: "Welcome to our podcast generated completely offline." },
    { speaker: "Guest", voice_profile_id: "", language: "hi", text: "धन्यवाद! यहाँ हम एक ही आवाज़ प्रोफ़ाइल का उपयोग बार-बार कर सकते हैं।" },
  ]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");

  const importScript = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/voiceovers/parse-script", { method: "POST", body: fd });
    const data = await res.json();
    if (data.items?.length) {
      if (data.items.length > 1) {
        setDialogueMode(true);
        setTurns(data.items.map((it: any) => ({ speaker: it.speaker || "Narrator", voice_profile_id: voiceId, language: it.language || language, text: it.text })));
      } else {
        setText(data.items[0].text);
      }
    }
  };

  const run = async () => {
    setBusy(true);
    setErr("");
    try {
      const res = await apiRequest("/api/voiceovers/generate", {
        method: "POST",
        body: JSON.stringify({
          text: dialogueMode ? turns.map((t) => t.text).join("\n") : text,
          voice_profile_id: voiceId || null,
          language,
          speed,
          pitch_semitones: pitch,
          pause_ms: pauseMs,
          exaggeration,
          cfg_weight: cfgWeight,
          output_format: outputFormat,
          export_segments: exportSegments,
          generate_srt: generateSrt,
          dialogue_turns: dialogueMode ? turns : null,
          async_job: false,
        }),
      });
      setResult(res);
      if (res.output_path) {
        onPlayTrack({ title: "AI Voiceover", subtitle: `${language} • ${res.duration_sec}s`, filePath: res.output_path, peaks: res.waveform_peaks });
      }
      onRefresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2"><Mic2 className="w-6 h-6 text-sky-400" /> AI Voiceover & Multi-Speaker Narration (Chatterbox)</h2>
          <p className="text-sm text-slate-400">Long-form chunked synthesis, consistent cloned voice reuse, multi-speaker dialogue, SRT subtitles, and TXT/CSV/JSON/SRT/DOCX import.</p>
        </div>
        <div className="flex gap-2">
          <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1.5">
            <Upload className="w-4 h-4" /> Import Script (TXT/CSV/SRT/DOCX)
            <input type="file" accept=".txt,.csv,.json,.srt,.docx" className="hidden" onChange={(e) => e.target.files?.[0] && importScript(e.target.files[0])} />
          </label>
          <button onClick={() => setDialogueMode(!dialogueMode)} className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs">
            {dialogueMode ? "Switch to Single Script" : "Multi-Speaker Dialogue"}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          {!dialogueMode ? (
            <textarea rows={9} value={text} onChange={(e) => setText(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-sm" />
          ) : (
            <div className="space-y-3">
              {turns.map((t, i) => (
                <div key={i} className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2">
                  <div className="grid grid-cols-3 gap-2">
                    <input value={t.speaker} onChange={(e) => { const c = [...turns]; c[i].speaker = e.target.value; setTurns(c); }} className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-xs" />
                    <select value={t.voice_profile_id} onChange={(e) => { const c = [...turns]; c[i].voice_profile_id = e.target.value; setTurns(c); }} className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-xs">
                      <option value="">Default Voice</option>
                      {voices.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
                    </select>
                    <select value={t.language} onChange={(e) => { const c = [...turns]; c[i].language = e.target.value; setTurns(c); }} className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-xs">
                      {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.code}</option>)}
                    </select>
                  </div>
                  <textarea rows={2} value={t.text} onChange={(e) => { const c = [...turns]; c[i].text = e.target.value; setTurns(c); }} className="w-full bg-slate-900 border border-slate-800 rounded p-2 text-xs" />
                </div>
              ))}
              <button onClick={() => setTurns([...turns, { speaker: `Speaker ${turns.length + 1}`, voice_profile_id: voiceId, language, text: "" }])} className="px-3 py-1.5 rounded bg-slate-800 text-xs">+ Add Dialogue Turn</button>
            </div>
          )}
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Saved Voice Profile</label>
            <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="">Built-in Chatterbox Voice</option>
              {voices.map((v) => <option key={v.id} value={v.id}>{v.name} ({v.language})</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Language</label>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm">
                {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Format</label>
              <select value={outputFormat} onChange={(e) => setOutputFormat(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-sm">
                <option value="wav">WAV</option>
                <option value="mp3">MP3</option>
                <option value="flac">FLAC</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Speed ({speed}x)</label>
              <input type="range" min={0.6} max={1.5} step={0.05} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Pitch ({pitch} st)</label>
              <input type="range" min={-6} max={6} step={0.5} value={pitch} onChange={(e) => setPitch(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Emotion ({exaggeration})</label>
              <input type="range" min={0} max={1.2} step={0.05} value={exaggeration} onChange={(e) => setExaggeration(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Pause ({pauseMs}ms)</label>
              <input type="number" value={pauseMs} onChange={(e) => setPauseMs(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-sm" />
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input type="checkbox" checked={exportSegments} onChange={(e) => setExportSegments(e.target.checked)} /> Export individual segments
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input type="checkbox" checked={generateSrt} onChange={(e) => setGenerateSrt(e.target.checked)} /> Generate SRT subtitles
          </label>

          <button onClick={run} disabled={busy} className="w-full py-3 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
            {busy ? "Synthesizing..." : "Generate Voiceover"}
          </button>
          {err && <div className="text-xs text-rose-400">{err}</div>}
          {result?.srt_path && (
            <a href={fileStreamUrl(result.srt_path)} download className="block text-center text-xs text-sky-400 hover:underline">Download Subtitles (.srt)</a>
          )}
        </div>
      </div>
    </div>
  );
};

export const CoverSongsView: React.FC<{ voices: VoiceProfile[]; onPlayTrack: (t: PlayableTrack) => void; onRefresh: () => void }> = ({
  voices,
  onPlayTrack,
  onRefresh,
}) => {
  const [sourcePath, setSourcePath] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [pitchShift, setPitchShift] = useState(0);
  const [indexRate, setIndexRate] = useState(0.75);
  const [protect, setProtect] = useState(0.33);
  const [separate, setSeparate] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const onFile = async (f: File) => {
    const up = await uploadStudioFile(f, "cover_src");
    setSourcePath(up.file_path);
  };

  const run = async () => {
    if (!sourcePath || !voiceId) {
      setMsg("Select both a source song/vocal and an RVC-ready Voice Profile.");
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      const res = await apiRequest("/api/singing/convert", {
        method: "POST",
        body: JSON.stringify({
          source_audio_path: sourcePath,
          voice_profile_id: voiceId,
          pitch_shift: pitchShift,
          index_rate: indexRate,
          protect,
          separate_instrumental: separate,
          async_job: false,
        }),
      });
      setMsg("AI Cover generated successfully!");
      if (res.output_path) onPlayTrack({ title: "AI Cover Song", subtitle: "Demucs + RVC RMVPE", filePath: res.output_path, peaks: res.waveform_peaks });
      onRefresh();
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Disc3 className="w-6 h-6 text-purple-400" /> AI Cover Songs (Demucs + RVC RMVPE)</h2>
        <p className="text-sm text-slate-400">Separate vocals cleanly, extract RMVPE pitch contours, convert singing identity via RVC v2, and remix with mastered accompaniment.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 max-w-2xl space-y-4">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Source Song or Vocal Audio</label>
          <div className="flex gap-2">
            <input value={sourcePath} onChange={(e) => setSourcePath(e.target.value)} placeholder="Upload or paste workspace path" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
              <Upload className="w-4 h-4" /> Upload
              <input type="file" accept="audio/*" className="hidden" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
            </label>
          </div>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Target Singing Voice Profile (.pth)</label>
          <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Select Voice Profile...</option>
            {voices.map((v) => (
              <option key={v.id} value={v.id}>{v.name} {v.rvc_checkpoint_path ? "(RVC Ready)" : "(No RVC .pth attached)"}</option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Pitch Shift (semitones)</label>
            <input type="number" min={-24} max={24} value={pitchShift} onChange={(e) => setPitchShift(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Index Rate ({indexRate})</label>
            <input type="range" min={0} max={1} step={0.05} value={indexRate} onChange={(e) => setIndexRate(Number(e.target.value))} className="w-full mt-2" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Protect ({protect})</label>
            <input type="range" min={0} max={0.5} step={0.05} value={protect} onChange={(e) => setProtect(Number(e.target.value))} className="w-full mt-2" />
          </div>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input type="checkbox" checked={separate} onChange={(e) => setSeparate(e.target.checked)} /> Separate & preserve instrumental automatically via Demucs
        </label>
        <button onClick={run} disabled={busy} className="w-full py-3 rounded-xl bg-purple-500 hover:bg-purple-400 text-slate-950 font-semibold">
          {busy ? "Converting Singing Voice..." : "Create AI Cover Song"}
        </button>
        {msg && <div className="text-xs text-sky-300">{msg}</div>}
      </div>
    </div>
  );
};
