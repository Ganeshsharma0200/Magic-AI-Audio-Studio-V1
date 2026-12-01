import React, { useEffect, useState } from "react";
import {
  Activity, AlertTriangle, CheckCircle2, Cpu, Database, Download, FolderOpen, HardDrive,
  ListChecks, Pause, Play, RefreshCw, RotateCcw, Search, Settings as SettingsIcon, Trash2, Upload, XCircle,
} from "lucide-react";
import { NavModuleId, PlayableTrack, SongRecord, StudioJob, TelemetryData, UILanguage, VoiceProfile } from "../types/studio";
import { apiRequest, fileStreamUrl } from "../services/api";

export const DashboardView: React.FC<{
  telemetry: TelemetryData | null;
  songs: SongRecord[];
  voices: VoiceProfile[];
  jobs: StudioJob[];
  onNavigate: (id: NavModuleId) => void;
  onPlayTrack: (t: PlayableTrack) => void;
}> = ({ telemetry, songs, voices, jobs, onNavigate, onPlayTrack }) => {
  const gpu = telemetry?.gpu;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-4">
        <div>
          <h2 className="text-2xl font-bold">Magic AI Audio Studio V1.0</h2>
          <p className="text-sm text-slate-400">Local-first music generation, persistent voice cloning, singing conversion, dubbing, mastering & training.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => onNavigate("song_gen")} className="px-4 py-2 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 text-sm font-semibold">+ New Song</button>
          <button onClick={() => onNavigate("voice_clone")} className="px-4 py-2 rounded-xl bg-purple-500 hover:bg-purple-400 text-slate-950 text-sm font-semibold">+ Clone Voice</button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><Cpu className="w-4 h-4 text-sky-400" /> GPU & VRAM</div>
          <div className="text-lg font-semibold mt-1 truncate">{gpu ? gpu.name : "CPU Fallback"}</div>
          <div className="text-xs text-slate-400 mt-1">{gpu ? `${gpu.vram_free_gb} / ${gpu.vram_total_gb} GB free (${telemetry?.hardware_tier})` : "No CUDA GPU detected"}</div>
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><Activity className="w-4 h-4 text-emerald-400" /> System Memory</div>
          <div className="text-lg font-semibold mt-1">{telemetry ? `${telemetry.ram_free_gb} / ${telemetry.ram_total_gb} GB Free` : "..."}</div>
          <div className="text-xs text-slate-400 mt-1">CPU Load: {telemetry?.cpu_percent ?? 0}% • Active GPU: {telemetry?.active_gpu_engine || "Idle"}</div>
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><HardDrive className="w-4 h-4 text-purple-400" /> Workspace Storage</div>
          <div className="text-lg font-semibold mt-1">{telemetry ? `${telemetry.disk_free_gb} GB Free` : "..."}</div>
          <div className="text-xs text-slate-400 mt-1">Songs: {songs.length} • Voices: {voices.length}</div>
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><ListChecks className="w-4 h-4 text-amber-400" /> Persistent Job Queue</div>
          <div className="text-lg font-semibold mt-1">{jobs.filter((j) => j.status === "queued" || j.status === "running").length} Active</div>
          <div className="text-xs text-slate-400 mt-1">{jobs.filter((j) => j.status === "completed").length} completed • {jobs.filter((j) => j.status === "failed").length} failed</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold mb-3">Recent Songs & Tracks</h3>
          <div className="space-y-2">
            {songs.slice(0, 6).map((s) => (
              <div key={s.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between">
                <div className="min-w-0">
                  <div className="text-sm font-medium truncate">{s.title}</div>
                  <div className="text-xs text-slate-400">{s.genre} • {s.language} • {Math.round(s.duration_sec)}s</div>
                </div>
                {s.output_path && (
                  <button onClick={() => onPlayTrack({ title: s.title, filePath: s.output_path })} className="p-2 rounded bg-sky-500/20 text-sky-400"><Play className="w-4 h-4" /></button>
                )}
              </div>
            ))}
            {songs.length === 0 && <p className="text-xs text-slate-500">Create your first song in AI Song Generator.</p>}
          </div>
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold mb-3">Recent Background Jobs</h3>
          <div className="space-y-2">
            {jobs.slice(0, 6).map((j) => (
              <div key={j.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                <div className="min-w-0">
                  <div className="font-medium truncate">{j.title}</div>
                  <div className="text-slate-400">{j.job_type} • {j.stage}</div>
                </div>
                <span className={`px-2 py-0.5 rounded capitalize ${j.status === "completed" ? "bg-emerald-500/20 text-emerald-300" : j.status === "failed" ? "bg-rose-500/20 text-rose-300" : "bg-sky-500/20 text-sky-300"}`}>
                  {j.status} {j.status === "running" ? `${j.progress_pct}%` : ""}
                </span>
              </div>
            ))}
            {jobs.length === 0 && <p className="text-xs text-slate-500">No queued jobs yet.</p>}
          </div>
        </div>
      </div>
    </div>
  );
};

export const TrainingStudioView: React.FC<{ voices: VoiceProfile[] }> = ({ voices }) => {
  const [sessions, setSessions] = useState<any[]>([]);
  const [notebooks, setNotebooks] = useState<string[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [domain, setDomain] = useState<"music" | "singing" | "speech">("singing");
  const [name, setName] = useState("My Custom Voice Model");
  const [datasetId, setDatasetId] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [epochs, setEpochs] = useState(20);
  const [batchSize, setBatchSize] = useState(4);
  const [lr, setLr] = useState(0.0001);
  const [loraRank, setLoraRank] = useState(16);
  const [adapterType, setAdapterType] = useState("lora");
  const [selectedLogs, setSelectedLogs] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    const [tr, ds] = await Promise.all([apiRequest("/api/training/sessions"), apiRequest("/api/datasets")]);
    setSessions(tr.sessions || []);
    setNotebooks(tr.notebooks || []);
    setDatasets(ds.datasets || []);
  };
  useEffect(() => { load(); }, []);

  const start = async () => {
    setMsg("");
    try {
      const s = await apiRequest("/api/training/start", {
        method: "POST",
        body: JSON.stringify({
          domain,
          name,
          dataset_id: datasetId,
          voice_profile_id: voiceId || null,
          engine: domain === "music" ? "ace_step" : domain === "singing" ? "rvc" : "chatterbox_adapter",
          epochs,
          batch_size: batchSize,
          learning_rate: lr,
          lora_rank: loraRank,
          lora_alpha: loraRank * 2,
          adapter_type: adapterType,
        }),
      });
      setMsg(`Started training session ${s.id}`);
      load();
    } catch (e: any) {
      setMsg(`Error: ${e.message}`);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="text-2xl font-bold">Model Training Studio (Music LoRA, Singing RVC, Speech)</h2>
          <p className="text-sm text-slate-400">Real fine-tuning orchestration with live epoch logs, checkpoint management, and portable Kaggle/Colab notebooks.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {notebooks.map((nb) => (
            <a key={nb} href={`/api/training/notebooks/${encodeURIComponent(nb)}`} download className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs flex items-center gap-1">
              <Download className="w-3.5 h-3.5" /> {nb}
            </a>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-3">
          <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded-lg">
            {(["music", "singing", "speech"] as const).map((d) => (
              <button key={d} onClick={() => setDomain(d)} className={`py-1.5 rounded text-xs capitalize ${domain === d ? "bg-sky-500 text-slate-950 font-semibold" : "text-slate-400"}`}>
                {d}
              </button>
            ))}
          </div>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Training Run Name" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Select Dataset...</option>
            {datasets.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.stats?.approved_items || 0} clips)</option>)}
          </select>
          <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Attach to Voice Profile (Optional)</option>
            {voices.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div>Epochs<input type="number" value={epochs} onChange={(e) => setEpochs(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 mt-1" /></div>
            <div>Batch Size<input type="number" value={batchSize} onChange={(e) => setBatchSize(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 mt-1" /></div>
            <div>LR<input type="number" step={0.0001} value={lr} onChange={(e) => setLr(Number(e.target.value))} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 mt-1" /></div>
            {domain === "music" && (
              <div>Adapter<select value={adapterType} onChange={(e) => setAdapterType(e.target.value)} className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1.5 mt-1"><option value="lora">LoRA</option><option value="lokr">LoKr</option></select></div>
            )}
          </div>
          {domain === "speech" && (
            <div className="text-[11px] text-amber-300 bg-amber-950/30 border border-amber-800/50 p-2 rounded">
              Chatterbox runs speaker conditioning & multi-clip validation locally; full T3 weight fine-tuning is provided in the downloadable Colab/Kaggle notebook.
            </div>
          )}
          <button onClick={start} disabled={!datasetId} className="w-full py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold">Start Training</button>
          {msg && <div className="text-xs text-sky-300">{msg}</div>}
        </div>

        <div className="lg:col-span-2 bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex justify-between items-center">
            <h3 className="text-sm font-semibold">Training Sessions & Checkpoints</h3>
            <button onClick={load} className="text-xs text-sky-400 flex items-center gap-1"><RefreshCw className="w-3.5 h-3.5" /> Refresh</button>
          </div>
          <div className="space-y-2 max-h-64 overflow-auto">
            {sessions.map((s) => (
              <div key={s.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                <div>
                  <div className="font-semibold text-sm">{s.name} ({s.domain} • {s.engine})</div>
                  <div className="text-slate-400">Epoch {s.current_epoch}/{s.total_epochs} • Status: {s.status} {s.latest_checkpoint ? `• ${s.latest_checkpoint.split(/[\\/]/).pop()}` : ""}</div>
                  {s.error && <div className="text-rose-400 mt-1">{s.error}</div>}
                </div>
                <div className="flex gap-2">
                  <button onClick={async () => setSelectedLogs((await apiRequest(`/api/training/${s.id}/logs`)).logs || "No logs yet.")} className="px-2.5 py-1 rounded bg-slate-800">Logs</button>
                  {s.status === "running" && (
                    <button onClick={async () => { await apiRequest(`/api/training/${s.id}/stop`, { method: "POST" }); load(); }} className="px-2.5 py-1 rounded bg-rose-900/60 text-rose-200">Stop</button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {selectedLogs && (
            <pre className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono max-h-48 overflow-auto whitespace-pre-wrap">{selectedLogs}</pre>
          )}
        </div>
      </div>
    </div>
  );
};

export const DatasetManagerView: React.FC = () => {
  const [datasets, setDatasets] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [items, setItems] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("singing");
  const [lang, setLang] = useState("hi");
  const [license, setLicense] = useState("Authorized Personal Recording");
  const [msg, setMsg] = useState("");

  const load = async () => setDatasets((await apiRequest("/api/datasets")).datasets || []);
  useEffect(() => { load(); }, []);

  const selectDs = async (id: string) => {
    const res = await apiRequest(`/api/datasets/${id}`);
    setSelected(res.dataset);
    setItems(res.items || []);
  };

  const create = async () => {
    if (!name.trim()) return;
    const ds = await apiRequest("/api/datasets", { method: "POST", body: JSON.stringify({ name, kind, language: lang, license }) });
    setName("");
    await load();
    await selectDs(ds.id);
  };

  const importFiles = async (files: FileList) => {
    if (!selected) return;
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    const res = await fetch(`/api/datasets/${selected.id}/import-files`, { method: "POST", body: fd });
    const data = await res.json();
    setMsg(`Imported ${data.imported}, duplicates skipped ${data.duplicates_skipped}, corrupted ${data.corrupted}`);
    selectDs(selected.id);
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Database className="w-6 h-6 text-sky-400" /> Dataset Manager</h2>
        <p className="text-sm text-slate-400">Create authorized singing/speech/music datasets, check quality/duplicates, segment, Whisper transcribe, split, and export.</p>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-3">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="New Dataset Name" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <select value={kind} onChange={(e) => setKind(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-xs">
              <option value="singing">Singing</option><option value="speech">Speech</option><option value="music">Music</option><option value="instrumental">Instrumental</option>
            </select>
            <input value={lang} onChange={(e) => setLang(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-2 py-2 text-xs" />
          </div>
          <input value={license} onChange={(e) => setLicense(e.target.value)} placeholder="License / Provenance" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs" />
          <button onClick={create} className="w-full py-2 rounded-lg bg-sky-500 text-slate-950 font-semibold text-sm">Create Dataset</button>
          <div className="space-y-1.5 pt-2 border-t border-slate-800">
            {datasets.map((d) => (
              <button key={d.id} onClick={() => selectDs(d.id)} className={`w-full text-left p-2.5 rounded-lg text-xs border ${selected?.id === d.id ? "bg-sky-500/20 border-sky-500/40" : "bg-slate-950 border-slate-800"}`}>
                <div className="font-semibold">{d.name}</div>
                <div className="text-slate-400">{d.kind} • {d.stats?.total_items || 0} files • {d.stats?.total_duration_sec || 0}s</div>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4">
          {selected ? (
            <>
              <div className="flex flex-wrap justify-between items-center gap-2">
                <div>
                  <h3 className="font-semibold">{selected.name}</h3>
                  <div className="text-xs text-slate-400">License: {selected.license} • {items.length} items</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <label className="px-3 py-1.5 rounded bg-sky-500 text-slate-950 text-xs font-semibold cursor-pointer flex items-center gap-1">
                    <Upload className="w-3.5 h-3.5" /> Add Audio Files
                    <input type="file" multiple accept="audio/*" className="hidden" onChange={(e) => e.target.files && importFiles(e.target.files)} />
                  </label>
                  <button onClick={async () => { await apiRequest(`/api/datasets/${selected.id}/segment`, { method: "POST" }); selectDs(selected.id); }} className="px-2.5 py-1.5 rounded bg-slate-800 text-xs">Segment Long</button>
                  <button onClick={async () => { await apiRequest(`/api/datasets/${selected.id}/transcribe`, { method: "POST" }); selectDs(selected.id); }} className="px-2.5 py-1.5 rounded bg-slate-800 text-xs">Whisper Transcribe</button>
                  <button onClick={async () => { await apiRequest(`/api/datasets/${selected.id}/split`, { method: "POST" }); selectDs(selected.id); }} className="px-2.5 py-1.5 rounded bg-slate-800 text-xs">Split 85/10/5</button>
                  <a href={`/api/datasets/${selected.id}/export?fmt=huggingface`} download className="px-2.5 py-1.5 rounded bg-slate-800 text-xs">Export HF</a>
                </div>
              </div>
              {msg && <div className="text-xs text-sky-300">{msg}</div>}
              <div className="space-y-2 max-h-96 overflow-auto">
                {items.map((it) => (
                  <div key={it.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                    <div className="flex justify-between">
                      <span className="font-medium truncate">{it.file_path.split(/[\\/]/).pop()}</span>
                      <span className="text-slate-400">{it.duration_sec}s • {it.sample_rate}Hz • [{it.split}]</span>
                    </div>
                    <input
                      defaultValue={it.transcript}
                      placeholder="Transcript..."
                      onBlur={(e) => apiRequest(`/api/datasets/items/${it.id}`, { method: "PATCH", body: JSON.stringify({ transcript: e.target.value }) })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1 text-xs"
                    />
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="text-sm text-slate-500">Select or create a dataset on the left.</div>
          )}
        </div>
      </div>
    </div>
  );
};

export const BulkQueueView: React.FC<{ jobs: StudioJob[]; voices: VoiceProfile[]; onRefresh: () => void; onPlayTrack: (t: PlayableTrack) => void }> = ({
  jobs,
  voices,
  onRefresh,
  onPlayTrack,
}) => {
  const [batchType, setBatchType] = useState<"song" | "voiceover">("song");
  const [voiceId, setVoiceId] = useState("");
  const [lang, setLang] = useState("hi");
  const [lines, setLines] = useState("Romantic acoustic Hindi sunset song\nUpbeat Punjabi dhol celebration beat\nPeaceful morning Shiv bhajan with bansuri");
  const [msg, setMsg] = useState("");

  const enqueueBatch = async () => {
    const prompts = lines.split("\n").map((s) => s.trim()).filter(Boolean);
    if (!prompts.length) return;
    const items = prompts.map((p, idx) => ({
      job_type: batchType,
      title: `Batch ${batchType} #${idx + 1}: ${p.slice(0, 32)}`,
      resource_class: "gpu_heavy",
      payload: batchType === "song"
        ? { prompt: p, language: lang, voice_profile_id: voiceId || null, duration_sec: 30, mode: "simple" }
        : { text: p, language: lang, voice_profile_id: voiceId || null },
    }));
    const res = await apiRequest("/api/jobs/batch", { method: "POST", body: JSON.stringify({ items }) });
    setMsg(`Enqueued ${res.enqueued} persistent jobs.`);
    onRefresh();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="text-2xl font-bold">Bulk Generation & Persistent Queue</h2>
          <p className="text-sm text-slate-400">SQLite-backed queue surviving crashes/restarts. Runs 1 heavy GPU job at a time safely on 6GB VRAM.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={async () => { await apiRequest("/api/jobs/queue/pause", { method: "POST" }); onRefresh(); }} className="px-3 py-1.5 rounded-lg bg-slate-800 text-xs flex items-center gap-1"><Pause className="w-3.5 h-3.5" /> Pause Queue</button>
          <button onClick={async () => { await apiRequest("/api/jobs/queue/resume", { method: "POST" }); onRefresh(); }} className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs flex items-center gap-1"><Play className="w-3.5 h-3.5" /> Resume Queue</button>
          <button onClick={async () => { await apiRequest("/api/jobs/restart-interrupted", { method: "POST" }); onRefresh(); }} className="px-3 py-1.5 rounded-lg bg-amber-600 text-white text-xs flex items-center gap-1"><RotateCcw className="w-3.5 h-3.5" /> Restart Interrupted</button>
          <button onClick={async () => {
            const res = await fetch("/api/jobs/export-zip", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
            const blob = await res.blob();
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = "batch_results.zip";
            a.click();
          }} className="px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs flex items-center gap-1"><Download className="w-3.5 h-3.5" /> Export ZIP</button>
        </div>
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <select value={batchType} onChange={(e) => setBatchType(e.target.value as any)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="song">Batch Songs (ACE-Step)</option><option value="voiceover">Batch Voiceovers (Chatterbox)</option>
          </select>
          <select value={lang} onChange={(e) => setLang(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="hi">Hindi</option><option value="en">English</option><option value="pa">Punjabi</option>
          </select>
          <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Default Voice</option>
            {voices.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
        </div>
        <textarea rows={4} value={lines} onChange={(e) => setLines(e.target.value)} placeholder="One prompt or script per line (10, 50, 100+ items)..." className="w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-sm font-mono" />
        <button onClick={enqueueBatch} className="px-5 py-2 rounded-xl bg-sky-500 text-slate-950 font-semibold text-sm">Enqueue Batch</button>
        {msg && <span className="ml-3 text-xs text-sky-300">{msg}</span>}
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-2 max-h-[420px] overflow-auto">
        {jobs.map((j) => (
          <div key={j.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="min-w-0 flex-1">
              <div className="font-semibold text-sm truncate">{j.title}</div>
              <div className="text-slate-400">{j.id} • {j.status} • {j.stage} ({j.progress_pct}%) {j.error ? `— ${j.error}` : ""}</div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {j.output_path && <button onClick={() => onPlayTrack({ title: j.title, filePath: j.output_path! })} className="px-2 py-1 rounded bg-sky-500/20 text-sky-300">Play</button>}
              {j.status === "queued" && <button onClick={async () => { await apiRequest(`/api/jobs/${j.id}/pause`, { method: "POST" }); onRefresh(); }} className="px-2 py-1 rounded bg-slate-800">Pause</button>}
              {["paused", "failed", "cancelled"].includes(j.status) && <button onClick={async () => { await apiRequest(`/api/jobs/${j.id}/resume`, { method: "POST" }); onRefresh(); }} className="px-2 py-1 rounded bg-emerald-800/60">Resume</button>}
              <button onClick={async () => { await apiRequest(`/api/jobs/${j.id}/retry`, { method: "POST" }); onRefresh(); }} className="px-2 py-1 rounded bg-slate-800">Retry</button>
              <button onClick={async () => { await apiRequest(`/api/jobs/${j.id}/duplicate`, { method: "POST" }); onRefresh(); }} className="px-2 py-1 rounded bg-slate-800">Dup</button>
              {["queued", "running"].includes(j.status) && <button onClick={async () => { await apiRequest(`/api/jobs/${j.id}/cancel`, { method: "POST" }); onRefresh(); }} className="px-2 py-1 rounded bg-rose-900/50 text-rose-200">Cancel</button>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const ProjectLibraryView: React.FC<{ onPlayTrack: (t: PlayableTrack) => void }> = ({ onPlayTrack }) => {
  const [projects, setProjects] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [newName, setNewName] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    const [p, a] = await Promise.all([apiRequest("/api/projects"), apiRequest("/api/assets")]);
    setProjects(p.projects || []);
    setAssets(a.assets || []);
  };
  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h2 className="text-2xl font-bold flex items-center gap-2"><FolderOpen className="w-6 h-6 text-sky-400" /> Project & Asset Library</h2>
        <button onClick={async () => { const b = await apiRequest("/api/system/backup", { method: "POST" }); setMsg(`SQLite backup saved: ${b.backup_path}`); }} className="px-3 py-1.5 rounded-lg bg-slate-800 text-xs">Backup SQLite DB</button>
      </div>
      {msg && <div className="text-xs text-emerald-300">{msg}</div>}
      <div className="flex gap-2 max-w-md">
        <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="New Project Name" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
        <button onClick={async () => { if (!newName.trim()) return; await apiRequest("/api/projects", { method: "POST", body: JSON.stringify({ name: newName }) }); setNewName(""); load(); }} className="px-4 py-2 rounded-lg bg-sky-500 text-slate-950 font-semibold text-sm">Create</button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {projects.map((p) => (
          <div key={p.id} className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 flex justify-between items-center">
            <div>
              <div className="font-semibold">{p.name}</div>
              <div className="text-xs text-slate-400">{p.status} • {p.id}</div>
            </div>
            {p.id !== "default" && (
              <button onClick={async () => { if (confirm(`Delete project '${p.name}'?`)) { await apiRequest(`/api/projects/${p.id}`, { method: "DELETE" }); load(); } }} className="text-rose-400"><Trash2 className="w-4 h-4" /></button>
            )}
          </div>
        ))}
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold mb-3">All Audio Assets ({assets.length})</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {assets.map((a) => (
            <div key={a.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between gap-2 text-xs">
              <div className="min-w-0">
                <div className="font-medium truncate">{a.filename}</div>
                <div className="text-slate-400">{a.kind} • {a.duration_sec}s • {a.format}</div>
              </div>
              <div className="flex gap-1.5 shrink-0">
                <button onClick={() => onPlayTrack({ title: a.filename, filePath: a.file_path })} className="p-1.5 rounded bg-sky-500/20 text-sky-400"><Play className="w-3.5 h-3.5" /></button>
                <a href={fileStreamUrl(a.file_path)} download className="p-1.5 rounded bg-slate-800 text-slate-300"><Download className="w-3.5 h-3.5" /></a>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const ModelManagerView: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [hfQuery, setHfQuery] = useState("ACE-Step");
  const [hfResults, setHfResults] = useState<any[]>([]);

  const load = async () => setData(await apiRequest("/api/models"));
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, []);

  const searchHf = async () => {
    const res = await apiRequest(`/api/huggingface/search?query=${encodeURIComponent(hfQuery)}`);
    setHfResults(res.results || []);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="text-2xl font-bold">Model Manager & Hugging Face Discovery</h2>
          <p className="text-sm text-slate-400">Verified official models, exact licenses, commercial notices, VRAM compatibility, and opt-in alternatives.</p>
        </div>
        {data?.storage && (
          <div className="text-xs bg-slate-900 border border-slate-800 px-3 py-2 rounded-lg">
            Models/Cache: {data.storage.models_and_cache_gb} GB • Drive Free: {data.storage.drive_free_gb} GB
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(data?.models || []).map((m: any) => {
          const verified = m.status?.verified;
          const dl = m.download;
          return (
            <div key={m.id} className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-2.5">
              <div className="flex justify-between items-start gap-2">
                <div>
                  <div className="font-semibold text-sm">{m.name}</div>
                  <div className="text-xs text-slate-400">{m.expected_size_gb} GB • Min {m.min_vram_gb} GB VRAM • License: {m.license}</div>
                </div>
                <span className={`text-[11px] px-2 py-0.5 rounded ${verified ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-800 text-slate-300"}`}>
                  {verified ? "Installed" : m.opt_in_only ? "Opt-In" : "Not Installed"}
                </span>
              </div>
              {!m.commercial_use && (
                <div className="text-[11px] text-amber-300 flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5" /> {m.license_notes}</div>
              )}
              {dl && dl.status === "downloading" && (
                <div className="text-xs text-sky-300">Downloading {dl.current_file}: {dl.progress_pct}% @ {dl.speed_mb_s} MB/s</div>
              )}
              <div className="flex gap-2 pt-1">
                <button onClick={async () => { await apiRequest(`/api/models/${m.id}/download`, { method: "POST" }); load(); }} className="px-3 py-1 rounded bg-sky-500 text-slate-950 font-semibold text-xs">
                  {verified ? "Reinstall" : "Download"}
                </button>
                <button onClick={async () => { await apiRequest(`/api/models/${m.id}/verify`, { method: "POST" }); load(); }} className="px-3 py-1 rounded bg-slate-800 text-xs">Verify</button>
                {verified && m.source_type !== "system_binary" && m.source_type !== "ollama" && (
                  <button onClick={async () => { if (confirm(`Delete weights for ${m.name}?`)) { await apiRequest(`/api/models/${m.id}`, { method: "DELETE" }); load(); } }} className="px-3 py-1 rounded bg-rose-900/40 text-rose-300 text-xs">Delete</button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-semibold">Search Hugging Face Hub</h3>
        <div className="flex gap-2 max-w-lg">
          <input value={hfQuery} onChange={(e) => setHfQuery(e.target.value)} className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
          <button onClick={searchHf} className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm flex items-center gap-1"><Search className="w-4 h-4" /> Search</button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {hfResults.map((r) => (
            <div key={r.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs flex justify-between">
              <span className="font-mono">{r.id}</span>
              <span className="text-slate-400">↓ {r.downloads}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const DownloadManagerView: React.FC = () => {
  const [dl, setDl] = useState<any>(null);
  const load = async () => setDl(await apiRequest("/api/downloads"));
  useEffect(() => { load(); const t = setInterval(load, 2500); return () => clearInterval(t); }, []);

  return (
    <div className="space-y-5">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold">Resumable Download Manager</h2>
        <button onClick={load} className="px-3 py-1.5 rounded-lg bg-slate-800 text-xs">Refresh</button>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-semibold">Active & Recent Transfers</h3>
        {(dl?.tasks || []).map((t: any) => (
          <div key={t.model_id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="font-semibold text-sm">{t.model_id} ({t.status})</span>
              <span>{t.progress_pct}% • {t.speed_mb_s} MB/s • ETA {t.eta_seconds ?? "?"}s</span>
            </div>
            <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
              <div className="h-full bg-sky-500 transition-all" style={{ width: `${t.progress_pct}%` }} />
            </div>
            <div className="flex gap-2">
              {t.status === "downloading" && <button onClick={() => apiRequest(`/api/models/${t.model_id}/pause`, { method: "POST" })} className="px-2 py-1 rounded bg-amber-600 text-white">Pause</button>}
              {["paused", "failed", "cancelled"].includes(t.status) && <button onClick={() => apiRequest(`/api/models/${t.model_id}/download`, { method: "POST" })} className="px-2 py-1 rounded bg-sky-500 text-slate-950 font-semibold">Resume</button>}
              <button onClick={() => apiRequest(`/api/models/${t.model_id}/cancel`, { method: "POST" })} className="px-2 py-1 rounded bg-rose-900/60 text-rose-200">Cancel</button>
            </div>
          </div>
        ))}
        {(dl?.tasks || []).length === 0 && <p className="text-xs text-slate-500">No active transfers. Trigger model downloads from Model Manager.</p>}
      </div>
    </div>
  );
};

export const SettingsView: React.FC<{
  uiLang: UILanguage;
  setUiLang: (l: UILanguage) => void;
  dark: boolean;
  setDark: (b: boolean) => void;
}> = ({ uiLang, setUiLang, dark, setDark }) => {
  const [settings, setSettings] = useState<any>({});
  const [msg, setMsg] = useState("");
  useEffect(() => { apiRequest("/api/settings").then(setSettings); }, []);

  const save = async () => {
    await apiRequest("/api/settings", { method: "PUT", body: JSON.stringify(settings) });
    setMsg("Settings persisted to SQLite.");
  };

  return (
    <div className="space-y-5 max-w-2xl">
      <h2 className="text-2xl font-bold flex items-center gap-2"><SettingsIcon className="w-6 h-6 text-sky-400" /> Studio Settings</h2>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-4 text-sm">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">UI Language</label>
            <select value={uiLang} onChange={(e) => setUiLang(e.target.value as UILanguage)} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2">
              <option value="en">English</option><option value="hi">हिन्दी (Hindi)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Theme</label>
            <select value={dark ? "dark" : "light"} onChange={(e) => setDark(e.target.value === "dark")} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2">
              <option value="dark">Dark Studio</option><option value="light">Light Studio</option>
            </select>
          </div>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Custom Models Directory (optional)</label>
          <input value={settings.custom_models_dir || ""} onChange={(e) => setSettings({ ...settings, custom_models_dir: e.target.value })} placeholder="Default: Magic-AI-Audio-Studio/models" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2" />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Hugging Face Access Token (optional, for private/gated models only)</label>
          <input type="password" value={settings.hf_token || ""} onChange={(e) => setSettings({ ...settings, hf_token: e.target.value })} placeholder="hf_..." className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2" />
        </div>
        <button onClick={save} className="px-5 py-2 rounded-xl bg-sky-500 text-slate-950 font-semibold">Save Settings</button>
        {msg && <div className="text-xs text-emerald-300">{msg}</div>}
      </div>
    </div>
  );
};

export const SystemMonitorView: React.FC<{ telemetry: TelemetryData | null }> = ({ telemetry }) => {
  const [hw, setHw] = useState<any>(null);
  useEffect(() => { apiRequest("/api/system/hardware").then(setHw); }, []);
  return (
    <div className="space-y-5">
      <h2 className="text-2xl font-bold flex items-center gap-2"><Activity className="w-6 h-6 text-emerald-400" /> Hardware & Resource Monitor</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-2 text-sm">
          <h3 className="font-semibold text-sky-400">Live Telemetry</h3>
          <div>CPU Load: {telemetry?.cpu_percent ?? 0}%</div>
          <div>RAM: {telemetry?.ram_free_gb} GB free / {telemetry?.ram_total_gb} GB total ({telemetry?.ram_percent}%)</div>
          <div>GPU: {telemetry?.gpu?.name || "None"}</div>
          <div>VRAM: {telemetry?.gpu ? `${telemetry.gpu.vram_used_mb} / ${telemetry.gpu.vram_total_mb} MiB` : "N/A"}</div>
          <div>GPU Temp: {telemetry?.gpu?.temperature_c ?? "N/A"} °C • GPU Util: {telemetry?.gpu?.utilization_pct ?? "N/A"}%</div>
          <div>Active GPU Lock Owner: {telemetry?.active_gpu_engine || "None (Idle)"}</div>
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-2 text-xs">
          <h3 className="font-semibold text-sm text-purple-400">Detected Optimization Tier</h3>
          <pre className="whitespace-pre-wrap font-mono text-slate-300">{JSON.stringify(hw?.report?.recommended_profile || {}, null, 2)}</pre>
        </div>
      </div>
    </div>
  );
};

export const LogsDiagnosticsView: React.FC = () => {
  const [env, setEnv] = useState<any>(null);
  const [logs, setLogs] = useState<Record<string, string>>({});
  const load = async () => {
    const [e, l] = await Promise.all([apiRequest("/api/system/environment"), apiRequest("/api/system/logs")]);
    setEnv(e);
    setLogs(l.files || {});
  };
  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-5">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold">Logs & Diagnostics</h2>
        <button onClick={load} className="px-3 py-1.5 rounded-lg bg-slate-800 text-xs">Refresh Diagnostics</button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-2 text-xs">
          <h3 className="font-semibold text-sm">Isolated Environments</h3>
          {Object.entries(env?.environments || {}).map(([name, info]: any) => (
            <div key={name} className="flex justify-between items-center py-1 border-b border-slate-800/60">
              <span>{name}</span>
              <span className="flex items-center gap-1">
                {info.exists ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> : <XCircle className="w-3.5 h-3.5 text-slate-500" />}
                {info.python_version || (info.required ? "Missing" : "Optional")}
              </span>
            </div>
          ))}
        </div>
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-2 text-xs">
          <h3 className="font-semibold text-sm">System Tools</h3>
          {Object.entries(env?.tools || {}).map(([name, info]: any) => (
            <div key={name} className="flex justify-between py-1 border-b border-slate-800/60">
              <span>{name}</span>
              <span className="text-slate-300 truncate max-w-[260px]">{info.version || "Missing"}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-3">
        <h3 className="font-semibold text-sm">Recent Application Logs</h3>
        {Object.entries(logs).map(([fname, txt]) => (
          <div key={fname}>
            <div className="text-xs font-semibold text-sky-400 mb-1">{fname}</div>
            <pre className="p-3 rounded bg-slate-950 border border-slate-800 text-[11px] font-mono max-h-60 overflow-auto whitespace-pre-wrap">{txt}</pre>
          </div>
        ))}
      </div>
    </div>
  );
};
