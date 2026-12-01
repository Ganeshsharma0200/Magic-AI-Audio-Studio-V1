<#
.SYNOPSIS
    Automated installer for Magic AI Audio Studio V1.0 on Windows 10/11.
#>
param(
    [ValidateSet("Minimal", "Recommended", "Full", "Custom")]
    [string]$Mode = "Recommended",
    [string[]]$Models = @(),
    [string]$ModelsDir = "",
    [switch]$SkipModels,
    [switch]$CpuOnly,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$StudioRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $StudioRoot

$env:HF_HOME = Join-Path $StudioRoot "model_cache\huggingface"
$env:HUGGINGFACE_HUB_CACHE = Join-Path $StudioRoot "model_cache\huggingface\hub"
$env:TORCH_HOME = Join-Path $StudioRoot "model_cache\torch"
$env:UV_CACHE_DIR = Join-Path $StudioRoot "model_cache\uv_cache"
$env:PIP_CACHE_DIR = Join-Path $StudioRoot "model_cache\pip_cache"

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  Magic AI Audio Studio V1.0 - Automated Installer" -ForegroundColor Cyan
Write-Host "  Mode: $Mode | Root: $StudioRoot" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

function Ensure-Tool {
    param([string]$Cmd, [string]$WingetId, [string]$FriendlyName)
    if (Get-Command $Cmd -ErrorAction SilentlyContinue) {
        return $true
    }
    Write-Host "[WARN] $FriendlyName ($Cmd) not found on PATH." -ForegroundColor Yellow
    if ($NonInteractive) {
        $reply = "Y"
    } else {
        $reply = Read-Host "Install $FriendlyName from official source via winget ($WingetId)? [Y/n]"
    }
    if ($reply -eq "" -or $reply -match "^[Yy]") {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            winget install --id $WingetId --exact --accept-package-agreements --accept-source-agreements
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
            return (Get-Command $Cmd -ErrorAction SilentlyContinue) -ne $null
        } else {
            Write-Host "[ERROR] winget not available. Please install $FriendlyName manually." -ForegroundColor Red
            return $false
        }
    }
    return $false
}

Ensure-Tool -Cmd "git" -WingetId "Git.Git" -FriendlyName "Git" | Out-Null
Ensure-Tool -Cmd "python" -WingetId "Python.Python.3.11" -FriendlyName "Python 3.11" | Out-Null
Ensure-Tool -Cmd "ffmpeg" -WingetId "Gyan.FFmpeg" -FriendlyName "FFmpeg" | Out-Null
Ensure-Tool -Cmd "node" -WingetId "OpenJS.NodeJS.LTS" -FriendlyName "Node.js LTS" | Out-Null

# Locate or install uv
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCmd) {
    $uvCandidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python310\Scripts\uv.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\Scripts\uv.exe",
        "$env:USERPROFILE\.local\bin\uv.exe"
    )
    foreach ($c in $uvCandidates) {
        if (Test-Path $c) { $uvCmd = $c; break }
    }
}
if (-not $uvCmd) {
    Write-Host "[INFO] Installing uv from https://astral.sh/uv/install.ps1..." -ForegroundColor Yellow
    Invoke-Expression "& { $(Invoke-RestMethod https://astral.sh/uv/install.ps1) }"
}

Write-Host "`n[1/5] Running hardware inspection..." -ForegroundColor Green
python "$StudioRoot\hardware_check.py" --save "$StudioRoot\config\hardware_profile.json"

Write-Host "`n[2/5] Running environment inspection..." -ForegroundColor Green
python "$StudioRoot\environment_check.py"

Write-Host "`n[3/5] Provisioning isolated Python environments and official repositories..." -ForegroundColor Green
$modeLower = $Mode.ToLower()
$envsToSetup = @("backend", "whisper")
if ($modeLower -eq "minimal") {
    $envsToSetup = @("backend", "ace_step", "whisper")
} elseif ($modeLower -eq "recommended" -or $modeLower -eq "full") {
    $envsToSetup = @("backend", "ace_step", "chatterbox", "rvc", "demucs", "whisper")
}

$setupArgs = @("$StudioRoot\scripts\setup_environments.py", "--envs") + $envsToSetup + @("--with-frontend")
if ($CpuOnly) { $setupArgs += "--cpu-only" }
python @setupArgs
if ($LASTEXITCODE -ne 0) { throw "Environment setup failed." }

# Build frontend production bundle if present
if (Test-Path "$StudioRoot\frontend\package.json") {
    Write-Host "`n[3b/5] Building frontend UI bundle..." -ForegroundColor Green
    Push-Location "$StudioRoot\frontend"
    npm run build
    Pop-Location
}

if (-not $SkipModels) {
    Write-Host "`n[4/5] Downloading verified AI model weights ($Mode)..." -ForegroundColor Green
    $dlArgs = @("$StudioRoot\download_models.py", "--mode", $modeLower)
    if ($Models.Count -gt 0) {
        $dlArgs += @("--models") + $Models
    }
    if ($ModelsDir -ne "") {
        $dlArgs += @("--models-dir", $ModelsDir)
    }
    python @dlArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARN] One or more model downloads encountered issues. Re-run repair.bat or download_models.py to resume." -ForegroundColor Yellow
    }
} else {
    Write-Host "`n[4/5] Skipping model downloads (-SkipModels)." -ForegroundColor Yellow
}

Write-Host "`n[5/5] Verifying installation..." -ForegroundColor Green
$backendPy = Join-Path $StudioRoot "environments\backend\Scripts\python.exe"
if (Test-Path $backendPy) {
    & $backendPy "$StudioRoot\verify_installation.py" --mode $modeLower
} else {
    python "$StudioRoot\verify_installation.py" --mode $modeLower
}

Write-Host "`n=====================================================" -ForegroundColor Cyan
Write-Host "  Installation finished! Run start.bat to launch." -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan
