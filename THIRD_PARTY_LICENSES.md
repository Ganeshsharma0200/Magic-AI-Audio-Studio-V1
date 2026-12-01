# Third-Party Licenses & Weight Provenance — Magic AI Audio Studio V1.0

Magic AI Audio Studio orchestrates multiple open-source repositories and pretrained AI model weights in isolated environments. Review both **code licenses** and **pretrained weight licenses** before commercial deployment.

## Core Default Stack (Permissive / Commercial-Friendly)

| Component | Official Repository | Code License | Weight License | Commercial Use | Notes |
|---|---|---|---|---|---|
| **ACE-Step 1.5** | https://github.com/ace-step/ACE-Step-1.5 | MIT | MIT | Yes | Verify originality of outputs; comply with copyright law. |
| **Chatterbox** | https://github.com/resemble-ai/chatterbox | MIT | MIT | Yes | Includes Resemble PerTh watermarking; use only authorized voices. |
| **RVC WebUI** | https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI | MIT | MIT (VCTK-based pretrained_v2) | Yes (code & base) | User-trained voice models depend on dataset rights & speaker authorization. |
| **Demucs** | https://github.com/facebookresearch/demucs | MIT | MIT | Yes | Audio source separation. |
| **Faster-Whisper** | https://github.com/SYSTRAN/faster-whisper | MIT | MIT | Yes | CTranslate2-converted Whisper weights. |
| **Ollama** | https://github.com/ollama/ollama | MIT | Model-dependent (e.g. Qwen2.5 Apache-2.0) | Yes (for Apache-2.0/MIT LLMs) | Verify each pulled Ollama model tag license. |
| **Audio DSP Stack** | `librosa` (ISC), `soundfile` (BSD-3), `scipy` (BSD-3), `pedalboard` (GPL-3.0), `pyloudnorm` (MIT), `pydub` (MIT) | Mixed (incl. GPL-3.0 `pedalboard`) | N/A | Review GPL-3.0 if distributing binaries | Keep `pedalboard` optional or comply with GPL-3.0 when redistributing. |
| **FFmpeg** | https://github.com/FFmpeg/FFmpeg | LGPL-2.1 / GPL-3.0 | N/A | Comply with LGPL/GPL | External system binary (`gyan.dev` full build is GPL-3.0). |

## Optional Opt-In Models (Check Restrictions!)

| Component | Official Repository | Code License | Weight License | Commercial Use | Notes |
|---|---|---|---|---|---|
| **OpenVoice V2** | https://github.com/myshell-ai/OpenVoice | MIT | MIT | Yes | Optional speech tone-color adapter. |
| **F5-TTS** | https://github.com/SWivid/F5-TTS | MIT | **CC-BY-NC-4.0** | **No (Weights)** | Non-commercial restriction on official Emilia-trained weights. |
| **AudioCraft / MusicGen** | https://github.com/facebookresearch/audiocraft | MIT | **CC-BY-NC-4.0** | **No (Weights)** | Non-commercial restriction on pretrained MusicGen/AudioGen weights. |
| **YuE** | https://github.com/multimodal-art-projection/YuE | Apache-2.0 | Apache-2.0 | Yes | Requires >=16-24 GB VRAM. |
| **HeartMuLa / heartlib** | https://github.com/HeartMuLa/heartlib | Apache-2.0 | Apache-2.0 | Yes | Large optional model. |

## Responsible Voice & Dataset Policy
Magic AI Audio Studio strictly prohibits unauthorized voice cloning, copyright scraping, or misrepresentation. Voice profiles and custom fine-tuning datasets require explicit user authorization metadata stored in SQLite.
