import React, { useState } from "react";
import { Copy, Download, Film, Globe, Layers, Play, Scissors, ShieldCheck, Sliders, Trash2, Upload, UserCheck } from "lucide-react";
import { MicRecorder } from "../components/MicRecorder";
import { PlayableTrack, VoiceProfile } from "../types/studio";
import { apiRequest, fileStreamUrl, uploadStudioFile } from "../services/api";

export const VoiceCloningView: React.FC<{ onPlayTrack: (t: PlayableTrack) => void; onRefresh: () => void }> = ({
  onPlayTrack,
  onRefresh,
}) => {
  const [name, setName] = useState("");
  const [voiceType, setVoiceType] = useState<"speech" | "singing" | "both">("both");
  const [language, setLanguage] = useState("hi");
  const [description, setDescription] = useState("");
  const [sourcePath, setSourcePath] = useState("");
  const [authConfirmed, setAuthConfirmed] = useState(false);
  const [authNote, setAuthNote] = useState("Self-recorded / authorized voice");
  const [savedProfile, setSavedProfile] = useState<VoiceProfile | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const handleUpload = async (f: File) => {
    const up = await uploadStudioFile(f, "voice_refs");
    setSourcePath(up.file_path);
    setMsg(`Uploaded reference audio: ${up.filename}`);
  };

  const saveProfile = async () => {
    if (!name.trim() || !sourcePath || !authConfirmed) {
      setMsg("Provide a profile name, reference audio, and confirm voice authorization.");
      return;
    }
    setBusy(true);
    setMsg("Preprocessing audio and extracting persistent Chatterbox speaker embedding...");
    try {
      const vp = await apiRequest<VoiceProfile>("/api/voices", {
        method: "POST",
        body: JSON.stringify({
          name,
          voice_type: voiceType,
          language,
          description,
          authorization_confirmed: authConfirmed,
          authorization_note: authNote,
          source_audio_path: sourcePath,
          preprocess: true,
          extract_chatterbox_embedding: true,
        }),
      });
      setSavedProfile(vp);
      setMsg(`Saved persistent voice profile '${vp.name}' (ID: ${vp.id}). Reusable across restarts!`);
      onRefresh();
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const testVoice = async () => {
    if (!savedProfile) return;
    setBusy(true);
    setMsg("Generating test synthesis using saved profile...");
    try {
      const res = await apiRequest("/api/voices/test", {
        method: "POST",
        body: JSON.stringify({
          voice_profile_id: savedProfile.id,
          language,
          text: language === "hi" ? "नमस्ते, यह मेरी क्लोन की गई आवाज़ का परीक्षण है।" : "Hello, this is a live local voice profile preview.",
        }),
      });
      if (res.output_path) onPlayTrack({ title: `Test: ${savedProfile.name}`, filePath: res.output_path, peaks: res.waveform_peaks });
      setMsg("Test sample ready!");
    } catch (e: any) {
      setMsg(`Test error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><UserCheck className="w-6 h-6 text-sky-400" /> Persistent Voice Cloning</h2>
        <p className="text-sm text-slate-400">Upload WAV/MP3/FLAC/M4A or record once. Audio is preprocessed, speaker embeddings saved permanently, and originals preserved.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-6 max-w-3xl space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Profile Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Aarav Studio Voice" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Voice Usage</label>
            <select value={voiceType} onChange={(e) => setVoiceType(e.target.value as any)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="both">Speech & Singing</option>
              <option value="speech">Speech Only</option>
              <option value="singing">Singing Only</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Primary Language</label>
            <select value={language} onChange={(e) => setLanguage(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="hi">Hindi</option>
              <option value="en">English</option>
              <option value="pa">Punjabi / Hinglish</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 p-4 rounded-lg bg-slate-950 border border-slate-800">
          <label className="px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 text-sm font-medium cursor-pointer flex items-center gap-2">
            <Upload className="w-4 h-4" /> Upload Reference Audio
            <input type="file" accept="audio/*" className="hidden" onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])} />
          </label>
          <MicRecorder onRecorded={(fp) => setSourcePath(fp)} />
          {sourcePath && (
            <button onClick={() => onPlayTrack({ title: "Uploaded Reference", filePath: sourcePath })} className="text-xs text-sky-400 flex items-center gap-1">
              <Play className="w-3.5 h-3.5" /> Preview Reference
            </button>
          )}
        </div>

        <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Description / vocal timbre notes..." className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />

        <label className="flex items-start gap-2.5 p-3 rounded-lg bg-emerald-950/30 border border-emerald-800/60 text-xs text-emerald-200 cursor-pointer">
          <input type="checkbox" checked={authConfirmed} onChange={(e) => setAuthConfirmed(e.target.checked)} className="mt-0.5" />
          <span><ShieldCheck className="w-4 h-4 inline mr-1" />I confirm this is my own voice or I hold explicit legal authorization from the speaker to clone and synthesize audio with it.</span>
        </label>

        <div className="flex gap-3">
          <button onClick={saveProfile} disabled={busy} className="px-5 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
            {busy ? "Processing..." : "Preprocess & Save Voice Profile"}
          </button>
          {savedProfile && (
            <button onClick={testVoice} disabled={busy} className="px-4 py-2.5 rounded-xl bg-purple-500 hover:bg-purple-400 text-slate-950 font-semibold">
              Generate Voice Test
            </button>
          )}
        </div>
        {msg && <div className="text-xs text-sky-300">{msg}</div>}
      </div>
    </div>
  );
};

export const VoiceLibraryView: React.FC<{ voices: VoiceProfile[]; onPlayTrack: (t: PlayableTrack) => void; onRefresh: () => void }> = ({
  voices,
  onPlayTrack,
  onRefresh,
}) => {
  const [search, setSearch] = useState("");
  const [msg, setMsg] = useState("");

  const filtered = voices.filter((v) => v.name.toLowerCase().includes(search.toLowerCase()) || v.language.toLowerCase().includes(search.toLowerCase()));

  const importZip = async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    await fetch("/api/voices/import", { method: "POST", body: fd });
    setMsg("Imported voice profile archive.");
    onRefresh();
  };

  const attachRvc = async (voiceId: string, f: File) => {
    const up = await uploadStudioFile(f, "rvc_ckpts");
    await apiRequest(`/api/voices/${voiceId}/attach-rvc`, {
      method: "POST",
      body: JSON.stringify({ checkpoint_path: up.file_path }),
    });
    setMsg("Attached RVC .pth checkpoint to profile.");
    onRefresh();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold">My Voice Library</h2>
          <p className="text-sm text-slate-400">Persistent saved voice profiles usable across Voiceover, Songs, Covers, and Dubbing.</p>
        </div>
        <div className="flex gap-2">
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search voices..." className="bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-sm" />
          <label className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
            <Upload className="w-3.5 h-3.5" /> Import ZIP
            <input type="file" accept=".zip" className="hidden" onChange={(e) => e.target.files?.[0] && importZip(e.target.files[0])} />
          </label>
        </div>
      </div>
      {msg && <div className="text-xs text-sky-300">{msg}</div>}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filtered.map((v) => (
          <div key={v.id} className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex justify-between items-start">
              <div>
                <h3 className="font-semibold text-base">{v.name}</h3>
                <div className="text-xs text-slate-400">{v.voice_type} • {v.language} • pitch {v.default_pitch}</div>
              </div>
              <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">Authorized</span>
            </div>
            <div className="text-xs text-slate-400 space-y-1">
              <div>Chatterbox Emb: <span className="text-slate-200">{v.embedding_path ? "Ready" : "Reference WAV"}</span></div>
              <div>RVC Singing Ckpt: <span className="text-slate-200">{v.rvc_checkpoint_path ? "Ready (.pth)" : "Not attached"}</span></div>
            </div>
            <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-800">
              <button onClick={() => onPlayTrack({ title: v.name, subtitle: "Processed Reference", filePath: v.processed_path || v.original_path })} className="px-2.5 py-1 rounded bg-sky-500/20 text-sky-300 text-xs flex items-center gap-1">
                <Play className="w-3 h-3" /> Play Ref
              </button>
              <label className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer">
                Attach RVC .pth
                <input type="file" accept=".pth" className="hidden" onChange={(e) => e.target.files?.[0] && attachRvc(v.id, e.target.files[0])} />
              </label>
              <button onClick={async () => { await apiRequest(`/api/voices/${v.id}/duplicate`, { method: "POST" }); onRefresh(); }} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs flex items-center gap-1">
                <Copy className="w-3 h-3" /> Dup
              </button>
              <a href={`/api/voices/${v.id}/export`} download className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs flex items-center gap-1">
                <Download className="w-3 h-3" /> ZIP
              </a>
              <button onClick={async () => { if (confirm(`Delete voice '${v.name}'?`)) { await apiRequest(`/api/voices/${v.id}`, { method: "DELETE" }); onRefresh(); } }} className="px-2.5 py-1 rounded bg-rose-900/40 hover:bg-rose-800/60 text-rose-300 text-xs">
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <p className="text-sm text-slate-500">No saved voice profiles yet. Create one in Voice Cloning.</p>}
      </div>
    </div>
  );
};

export const DubbingView: React.FC<{ voices: VoiceProfile[]; onPlayTrack: (t: PlayableTrack) => void }> = ({ voices, onPlayTrack }) => {
  const [mediaPath, setMediaPath] = useState("");
  const [targetLang, setTargetLang] = useState("hi");
  const [voiceId, setVoiceId] = useState("");
  const [preserveBg, setPreserveBg] = useState(true);
  const [outFmt, setOutFmt] = useState("wav");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const run = async () => {
    setBusy(true);
    setErr("");
    try {
      const data = await apiRequest("/api/dubbing/run", {
        method: "POST",
        body: JSON.stringify({
          media_path: mediaPath,
          target_language: targetLang,
          voice_profile_id: voiceId || null,
          preserve_background: preserveBg,
          export_srt: true,
          output_format: outFmt,
          async_job: false,
        }),
      });
      setRes(data);
      if (data.dubbed_audio_path) onPlayTrack({ title: `Dubbed (${targetLang})`, filePath: data.dubbed_audio_path });
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Globe className="w-6 h-6 text-sky-400" /> AI Dubbing Pipeline</h2>
        <p className="text-sm text-slate-400">Extract audio, preserve background via Demucs, transcribe via Whisper, translate locally via Ollama, and dub in Hindi/English/Telugu/Tamil/Punjabi/Bengali/Marathi.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 max-w-2xl space-y-4">
        <div className="flex gap-2">
          <input value={mediaPath} onChange={(e) => setMediaPath(e.target.value)} placeholder="Upload video or audio file" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
            <Upload className="w-4 h-4" /> Upload
            <input type="file" accept="audio/*,video/*" className="hidden" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setMediaPath((await uploadStudioFile(f, "dubbing")).file_path);
            }} />
          </label>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <select value={targetLang} onChange={(e) => setTargetLang(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="hi">Hindi (hi)</option>
            <option value="en">English (en)</option>
            <option value="te">Telugu (te)</option>
            <option value="ta">Tamil (ta)</option>
            <option value="pa">Punjabi (pa)</option>
            <option value="bn">Bengali (bn)</option>
            <option value="mr">Marathi (mr)</option>
          </select>
          <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Clone Source Speaker</option>
            {voices.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
          <select value={outFmt} onChange={(e) => setOutFmt(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="wav">WAV Audio</option>
            <option value="mp3">MP3 Audio</option>
            <option value="mp4">MP4 Video (if video input)</option>
          </select>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input type="checkbox" checked={preserveBg} onChange={(e) => setPreserveBg(e.target.checked)} /> Preserve background music / SFX with Demucs
        </label>
        <button onClick={run} disabled={busy || !mediaPath} className="w-full py-3 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
          {busy ? "Dubbing in progress..." : "Run AI Dubbing"}
        </button>
        {err && <div className="text-xs text-rose-400">{err}</div>}
        {res?.srt_path && <a href={fileStreamUrl(res.srt_path)} download className="text-xs text-sky-400 hover:underline block">Download Dubbed Subtitles (.srt)</a>}
      </div>
    </div>
  );
};

export const SeparatorView: React.FC<{ onPlayTrack: (t: PlayableTrack) => void }> = ({ onPlayTrack }) => {
  const [audioPath, setAudioPath] = useState("");
  const [model, setModel] = useState("htdemucs");
  const [stems, setStems] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const run = async () => {
    setBusy(true);
    setErr("");
    try {
      const res = await apiRequest("/api/separate", {
        method: "POST",
        body: JSON.stringify({ audio_path: audioPath, model, async_job: false }),
      });
      setStems(res.stems || {});
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Layers className="w-6 h-6 text-sky-400" /> Audio Stem Separator (Demucs)</h2>
        <p className="text-sm text-slate-400">Split songs cleanly into vocals, drums, bass, guitar, piano, and other stems.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 max-w-2xl space-y-4">
        <div className="flex gap-2">
          <input value={audioPath} onChange={(e) => setAudioPath(e.target.value)} placeholder="Upload or select audio file" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
            <Upload className="w-4 h-4" /> Upload
            <input type="file" accept="audio/*" className="hidden" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setAudioPath((await uploadStudioFile(f, "separator")).file_path);
            }} />
          </label>
        </div>
        <select value={model} onChange={(e) => setModel(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
          <option value="htdemucs">htdemucs (4 stems: vocals, drums, bass, other)</option>
          <option value="htdemucs_6s">htdemucs_6s (6 stems: +guitar, +piano)</option>
        </select>
        <button onClick={run} disabled={busy || !audioPath} className="w-full py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
          {busy ? "Separating stems..." : "Separate Audio"}
        </button>
        {err && <div className="text-xs text-rose-400">{err}</div>}
        {Object.keys(stems).length > 0 && (
          <div className="grid grid-cols-2 gap-2 pt-2">
            {Object.entries(stems).map(([stemName, path]) => (
              <div key={stemName} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between">
                <span className="text-sm capitalize">{stemName}</span>
                <div className="flex gap-2">
                  <button onClick={() => onPlayTrack({ title: `Stem: ${stemName}`, filePath: path })} className="text-sky-400"><Play className="w-4 h-4" /></button>
                  <a href={fileStreamUrl(path)} download className="text-slate-300"><Download className="w-4 h-4" /></a>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export const AudioEditorView: React.FC<{ onPlayTrack: (t: PlayableTrack) => void }> = ({ onPlayTrack }) => {
  const [inputPath, setInputPath] = useState("");
  const [startSec, setStartSec] = useState(0);
  const [endSec, setEndSec] = useState(30);
  const [gainDb, setGainDb] = useState(0);
  const [pitchSt, setPitchSt] = useState(0);
  const [tempo, setTempo] = useState(1.0);
  const [fadeInMs, setFadeInMs] = useState(0);
  const [fadeOutMs, setFadeOutMs] = useState(0);
  const [removeSilence, setRemoveSilence] = useState(false);
  const [outFmt, setOutFmt] = useState("wav");
  const [analysis, setAnalysis] = useState<any>(null);
  const [msg, setMsg] = useState("");

  const analyze = async (fp: string) => {
    const res = await apiRequest("/api/audio/analyze", { method: "POST", body: JSON.stringify({ file_path: fp }) });
    setAnalysis(res);
    setEndSec(res.duration_sec || 30);
  };

  const applyEdits = async () => {
    const ops: any[] = [{ type: "trim", start_sec: startSec, end_sec: endSec }];
    if (removeSilence) ops.push({ type: "remove_silence", top_db: 35 });
    if (Math.abs(gainDb) > 0.1) ops.push({ type: "gain", gain_db: gainDb });
    if (Math.abs(pitchSt) > 0.1) ops.push({ type: "pitch", semitones: pitchSt });
    if (Math.abs(tempo - 1.0) > 0.02) ops.push({ type: "tempo", rate: tempo });
    if (fadeInMs > 0 || fadeOutMs > 0) ops.push({ type: "fade", fade_in_ms: fadeInMs, fade_out_ms: fadeOutMs });

    const res = await apiRequest("/api/audio/edit", {
      method: "POST",
      body: JSON.stringify({ input_path: inputPath, operations: ops, output_format: outFmt }),
    });
    setAnalysis(res);
    setMsg(`Saved edited audio (${res.duration_sec}s, ${res.lufs ?? "?"} LUFS)`);
    onPlayTrack({ title: "Edited Track", filePath: res.output_path, peaks: res.waveform_peaks });
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Scissors className="w-6 h-6 text-sky-400" /> Non-Destructive Audio Editor</h2>
        <p className="text-sm text-slate-400">Trim, crop, fade, remove silence, adjust gain, pitch, tempo, and export WAV/MP3/FLAC while preserving originals.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 max-w-3xl space-y-4">
        <div className="flex gap-2">
          <input value={inputPath} onChange={(e) => setInputPath(e.target.value)} placeholder="Upload audio to edit" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
            <Upload className="w-4 h-4" /> Upload
            <input type="file" accept="audio/*" className="hidden" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const up = await uploadStudioFile(f, "editor");
              setInputPath(up.file_path);
              await analyze(up.file_path);
            }} />
          </label>
        </div>
        {analysis && (
          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs flex flex-wrap gap-4 text-slate-300">
            <span>Duration: {analysis.duration_sec}s</span>
            <span>SR: {analysis.sample_rate} Hz</span>
            <span>LUFS: {analysis.lufs ?? "N/A"}</span>
            <span>Peak: {analysis.peak_db} dB</span>
          </div>
        )}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div><label className="block text-xs text-slate-400 mb-1">Start (s)</label><input type="number" step={0.1} value={startSec} onChange={(e) => setStartSec(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">End (s)</label><input type="number" step={0.1} value={endSec} onChange={(e) => setEndSec(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Gain (dB)</label><input type="number" step={0.5} value={gainDb} onChange={(e) => setGainDb(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Pitch (st)</label><input type="number" step={0.5} value={pitchSt} onChange={(e) => setPitchSt(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Tempo (x)</label><input type="number" step={0.05} value={tempo} onChange={(e) => setTempo(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Fade In (ms)</label><input type="number" value={fadeInMs} onChange={(e) => setFadeInMs(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Fade Out (ms)</label><input type="number" value={fadeOutMs} onChange={(e) => setFadeOutMs(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm" /></div>
          <div><label className="block text-xs text-slate-400 mb-1">Format</label><select value={outFmt} onChange={(e) => setOutFmt(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 text-sm"><option value="wav">WAV</option><option value="mp3">MP3</option><option value="flac">FLAC</option></select></div>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={removeSilence} onChange={(e) => setRemoveSilence(e.target.checked)} /> Remove Silence</label>
        <button onClick={applyEdits} disabled={!inputPath} className="px-5 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">Apply Edits & Export</button>
        {msg && <div className="text-xs text-sky-300">{msg}</div>}
      </div>
    </div>
  );
};

export const AudioMasteringView: React.FC<{ onPlayTrack: (t: PlayableTrack) => void }> = ({ onPlayTrack }) => {
  const [inputPath, setInputPath] = useState("");
  const [preset, setPreset] = useState("streaming");
  const [eqLow, setEqLow] = useState(0);
  const [eqMid, setEqMid] = useState(0);
  const [eqHigh, setEqHigh] = useState(0);
  const [width, setWidth] = useState(1.0);
  const [reverb, setReverb] = useState(0.0);
  const [nr, setNr] = useState(false);
  const [outFmt, setOutFmt] = useState("wav");
  const [res, setRes] = useState<any>(null);

  const run = async () => {
    const data = await apiRequest("/api/audio/master", {
      method: "POST",
      body: JSON.stringify({
        input_path: inputPath,
        preset,
        eq_low_db: eqLow,
        eq_mid_db: eqMid,
        eq_high_db: eqHigh,
        stereo_width: width,
        reverb_wet: reverb,
        noise_reduce: nr,
        output_format: outFmt,
      }),
    });
    setRes(data);
    onPlayTrack({ title: `Mastered (${preset})`, filePath: data.output_path, peaks: data.waveform_peaks });
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Sliders className="w-6 h-6 text-purple-400" /> Audio Mastering Suite</h2>
        <p className="text-sm text-slate-400">3-band EQ, compression, true-peak limiter, stereo width, reverb, noise reduction, and LUFS presets.</p>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 max-w-2xl space-y-4">
        <div className="flex gap-2">
          <input value={inputPath} onChange={(e) => setInputPath(e.target.value)} placeholder="Upload audio to master" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
            <Upload className="w-4 h-4" /> Upload
            <input type="file" accept="audio/*" className="hidden" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setInputPath((await uploadStudioFile(f, "master")).file_path);
            }} />
          </label>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <select value={preset} onChange={(e) => setPreset(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            {["streaming", "youtube", "podcast", "voiceover", "bhajan", "rap", "cinematic", "custom"].map((p) => (
              <option key={p} value={p}>{p.toUpperCase()} Preset</option>
            ))}
          </select>
          <select value={outFmt} onChange={(e) => setOutFmt(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="wav">WAV</option><option value="mp3">MP3</option><option value="flac">FLAC</option>
          </select>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 text-xs">
          <div>Low EQ ({eqLow} dB)<input type="range" min={-6} max={6} step={0.5} value={eqLow} onChange={(e) => setEqLow(Number(e.target.value))} className="w-full" /></div>
          <div>Mid EQ ({eqMid} dB)<input type="range" min={-6} max={6} step={0.5} value={eqMid} onChange={(e) => setEqMid(Number(e.target.value))} className="w-full" /></div>
          <div>High EQ ({eqHigh} dB)<input type="range" min={-6} max={6} step={0.5} value={eqHigh} onChange={(e) => setEqHigh(Number(e.target.value))} className="w-full" /></div>
          <div>Stereo Width ({width}x)<input type="range" min={0.5} max={1.6} step={0.05} value={width} onChange={(e) => setWidth(Number(e.target.value))} className="w-full" /></div>
          <div>Reverb ({reverb})<input type="range" min={0} max={0.4} step={0.02} value={reverb} onChange={(e) => setReverb(Number(e.target.value))} className="w-full" /></div>
          <label className="flex items-center gap-2"><input type="checkbox" checked={nr} onChange={(e) => setNr(e.target.checked)} /> Spectral Denoise</label>
        </div>
        <button onClick={run} disabled={!inputPath} className="w-full py-2.5 rounded-xl bg-purple-500 hover:bg-purple-400 text-slate-950 font-semibold">Master & Export</button>
        {res && <div className="text-xs text-emerald-300">Mastered! Integrated LUFS: {res.lufs} | True Peak: {res.peak_db} dB</div>}
      </div>
    </div>
  );
};

export const LyricsVideoView: React.FC = () => {
  const [audioPath, setAudioPath] = useState("");
  const [title, setTitle] = useState("Magic AI Audio Studio");
  const [artist, setArtist] = useState("AI Vocal Studio");
  const [lyrics, setLyrics] = useState("Dheere dheere baadal chhaaye\nDil ke saaz gungunaaye");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [resolution, setResolution] = useState("1080p");
  const [bgPath, setBgPath] = useState("");
  const [accentColor, setAccentColor] = useState("#38bdf8");
  const [showWave, setShowWave] = useState(true);
  const [videoOut, setVideoOut] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const render = async () => {
    setBusy(true);
    setErr("");
    try {
      const res = await apiRequest("/api/lyrics-video/render", {
        method: "POST",
        body: JSON.stringify({
          audio_path: audioPath,
          title,
          artist,
          lyrics,
          aspect_ratio: aspectRatio,
          resolution,
          background_path: bgPath || null,
          accent_color: accentColor,
          show_waveform: showWave,
          async_job: false,
        }),
      });
      setVideoOut(res.output_path);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Film className="w-6 h-6 text-sky-400" /> Automatic Lyrics Video Generator (FFmpeg MP4)</h2>
        <p className="text-sm text-slate-400">Render 16:9, 9:16, or 1:1 MP4 videos up to 4K with animated karaoke highlights, waveform overlay, and GPU NVENC encoding.</p>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex gap-2">
            <input value={audioPath} onChange={(e) => setAudioPath(e.target.value)} placeholder="Upload song audio" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            <label className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs cursor-pointer flex items-center gap-1">
              <Upload className="w-4 h-4" /> Audio
              <input type="file" accept="audio/*" className="hidden" onChange={async (e) => {
                const f = e.target.files?.[0];
                if (f) setAudioPath((await uploadStudioFile(f, "video_audio")).file_path);
              }} />
            </label>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title" className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            <input value={artist} onChange={(e) => setArtist(e.target.value)} placeholder="Artist" className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
            <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="16:9">16:9 (YouTube / Landscape)</option>
              <option value="9:16">9:16 (Reels / Shorts)</option>
              <option value="1:1">1:1 (Square)</option>
            </select>
            <select value={resolution} onChange={(e) => setResolution(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
              <option value="720p">720p</option><option value="1080p">1080p</option><option value="4k">4K</option>
            </select>
          </div>
          <textarea rows={5} value={lyrics} onChange={(e) => setLyrics(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-sm" />
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <label className="flex items-center gap-2"><input type="checkbox" checked={showWave} onChange={(e) => setShowWave(e.target.checked)} /> Live Waveform</label>
            <label className="flex items-center gap-2">Accent <input type="color" value={accentColor} onChange={(e) => setAccentColor(e.target.value)} /></label>
            <label className="px-2.5 py-1.5 rounded bg-slate-800 cursor-pointer">
              Background Image/Video
              <input type="file" accept="image/*,video/*" className="hidden" onChange={async (e) => {
                const f = e.target.files?.[0];
                if (f) setBgPath((await uploadStudioFile(f, "video_bg")).file_path);
              }} />
            </label>
          </div>
          <button onClick={render} disabled={busy || !audioPath} className="w-full py-3 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">
            {busy ? "Rendering MP4..." : "Render Lyrics Video MP4"}
          </button>
          {err && <div className="text-xs text-rose-400">{err}</div>}
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 flex flex-col items-center justify-center">
          {videoOut ? (
            <div className="w-full space-y-3">
              <video controls src={fileStreamUrl(videoOut)} className="w-full rounded-lg border border-slate-800 bg-black" />
              <a href={fileStreamUrl(videoOut)} download className="block text-center py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs">Download MP4 Video</a>
            </div>
          ) : (
            <div className="text-sm text-slate-500 text-center">Rendered MP4 video preview will play here.</div>
          )}
        </div>
      </div>
    </div>
  );
};
