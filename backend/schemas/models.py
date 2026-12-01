"""Pydantic v2 API schemas for Magic AI Audio Studio."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    tags: List[str] = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    tags: Optional[List[str]] = None


class LyricsGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    language: str = "hi"
    genre: str = "romantic"
    mood: str = "emotional"
    structure: List[str] = Field(
        default_factory=lambda: ["intro", "verse", "pre-chorus", "chorus", "verse", "bridge", "chorus", "outro"]
    )
    model: Optional[str] = None
    task: str = "lyrics"  # lyrics | script | translate | enhance_prompt | song_blueprint


class SongGenerateRequest(BaseModel):
    project_id: str = "default"
    mode: str = "simple"  # simple | advanced
    title: Optional[str] = None
    prompt: str = ""
    lyrics: str = ""
    style: str = ""
    genre: str = "bollywood"
    mood: str = "romantic"
    language: str = "hi"
    vocal_type: str = "male"
    instrumental_only: bool = False
    voice_profile_id: Optional[str] = None
    duration_sec: float = Field(default=60.0, ge=10.0, le=600.0)
    bpm: Optional[int] = Field(default=None, ge=30, le=260)
    key_scale: str = ""
    time_signature: str = ""
    instruments: List[str] = Field(default_factory=list)
    vocal_intensity: float = Field(default=1.0, ge=0.0, le=2.0)
    music_intensity: float = Field(default=1.0, ge=0.0, le=2.0)
    seed: int = -1
    steps: int = Field(default=8, ge=1, le=200)
    guidance_scale: float = Field(default=7.0, ge=1.0, le=20.0)
    engine: str = "ace_step"  # ace_step | audiocraft | yue | heartmula
    task_type: str = "text2music"  # text2music | cover | repaint | extract | lego | complete
    src_audio_path: Optional[str] = None
    reference_audio_path: Optional[str] = None
    lora_path: Optional[str] = None
    lora_scale: float = 1.0
    variations: int = Field(default=1, ge=1, le=4)
    output_format: str = "wav"  # wav | mp3 | flac
    rvc_pitch_shift: Optional[int] = None
    rvc_index_rate: float = 0.75
    auto_plan_with_ollama: bool = True
    async_job: bool = True


class VoiceProfileCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    voice_type: str = "both"  # speech | singing | both
    language: str = "hi"
    description: str = ""
    authorization_confirmed: bool = False
    authorization_note: str = ""
    source_audio_path: str
    default_pitch: int = 0
    preprocess: bool = True
    extract_chatterbox_embedding: bool = True


class VoiceProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    voice_type: Optional[str] = None
    language: Optional[str] = None
    description: Optional[str] = None
    default_pitch: Optional[int] = None
    rvc_checkpoint_path: Optional[str] = None
    rvc_index_path: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None


class VoiceoverRequest(BaseModel):
    project_id: str = "default"
    text: str = Field(..., min_length=1)
    voice_profile_id: Optional[str] = None
    language: str = "hi"
    engine: str = "chatterbox"  # chatterbox | chatterbox_turbo | openvoice | f5_tts
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch_semitones: float = Field(default=0.0, ge=-12.0, le=12.0)
    pause_ms: int = Field(default=250, ge=0, le=3000)
    exaggeration: float = Field(default=0.5, ge=0.0, le=1.5)
    cfg_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    output_format: str = "wav"
    export_segments: bool = False
    generate_srt: bool = False
    dialogue_turns: Optional[List[Dict[str, Any]]] = None
    async_job: bool = True


class SingingConvertRequest(BaseModel):
    project_id: str = "default"
    source_audio_path: str
    voice_profile_id: str
    pitch_shift: int = 0
    f0_method: str = "rmvpe"
    index_rate: float = Field(default=0.75, ge=0.0, le=1.0)
    rms_mix_rate: float = Field(default=0.5, ge=0.0, le=1.0)
    protect: float = Field(default=0.33, ge=0.0, le=0.5)
    separate_instrumental: bool = True
    vocal_gain_db: float = 0.0
    instrumental_gain_db: float = 0.0
    output_format: str = "wav"
    async_job: bool = True


class SeparateRequest(BaseModel):
    project_id: str = "default"
    audio_path: str
    model: str = "htdemucs"  # htdemucs | htdemucs_6s
    stems: Optional[List[str]] = None
    output_format: str = "wav"
    async_job: bool = True


class TranscribeRequest(BaseModel):
    audio_path: str
    model_size: str = "small"
    language: Optional[str] = None
    word_timestamps: bool = True
    export_srt: bool = True


class DubbingRequest(BaseModel):
    project_id: str = "default"
    media_path: str
    target_language: str = "hi"
    source_language: Optional[str] = None
    voice_profile_id: Optional[str] = None
    preserve_background: bool = True
    export_srt: bool = True
    output_format: str = "wav"  # wav | mp3 | mp4
    async_job: bool = True


class AudioEditRequest(BaseModel):
    project_id: str = "default"
    input_path: str
    operations: List[Dict[str, Any]]
    output_format: str = "wav"


class MasteringRequest(BaseModel):
    project_id: str = "default"
    input_path: str
    preset: str = "streaming"  # youtube | podcast | streaming | voiceover | bhajan | rap | cinematic | custom
    target_lufs: Optional[float] = None
    true_peak_db: float = -1.0
    eq_low_db: float = 0.0
    eq_mid_db: float = 0.0
    eq_high_db: float = 0.0
    compressor_threshold_db: float = -18.0
    compressor_ratio: float = 2.5
    stereo_width: float = 1.0
    reverb_wet: float = 0.0
    noise_reduce: bool = False
    output_format: str = "wav"


class LyricsVideoRequest(BaseModel):
    project_id: str = "default"
    audio_path: str
    title: str = "Magic AI Audio Studio"
    artist: str = "AI Vocal Studio"
    lyrics: str = ""
    srt_path: Optional[str] = None
    aspect_ratio: str = "16:9"  # 16:9 | 9:16 | 1:1
    resolution: str = "1080p"  # 720p | 1080p | 4k
    background_path: Optional[str] = None
    bg_color: str = "#0b1020"
    accent_color: str = "#38bdf8"
    text_color: str = "#f8fafc"
    watermark: str = "Magic AI Audio Studio"
    show_waveform: bool = True
    use_gpu_encoder: bool = True
    async_job: bool = True


class DatasetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    kind: str = "singing"  # music | singing | speech | audio_transcript | instrumental
    language: str = "hi"
    license: str = "Authorized Personal / Custom"
    provenance: str = "User-authorized local recording"
    folder_path: Optional[str] = None


class TrainingStartRequest(BaseModel):
    domain: str  # music | singing | speech
    name: str
    dataset_id: str
    voice_profile_id: Optional[str] = None
    engine: str = "rvc"  # ace_step | rvc | speech_adapter
    epochs: int = Field(default=20, ge=1, le=1000)
    batch_size: int = Field(default=4, ge=1, le=32)
    gradient_accumulation: int = Field(default=1, ge=1, le=32)
    learning_rate: float = 1e-4
    mixed_precision: str = "fp16"
    gradient_checkpointing: bool = True
    lora_rank: int = 16
    lora_alpha: int = 32
    adapter_type: str = "lora"  # lora | lokr
    save_every_n_epochs: int = 5
    sample_rate: int = 40000
    f0_method: str = "rmvpe"
    seed: int = 42


class BulkBatchRequest(BaseModel):
    project_id: str = "default"
    items: List[Dict[str, Any]]
