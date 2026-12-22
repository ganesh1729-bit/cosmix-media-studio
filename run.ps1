param(
    [switch]$Tunnel,
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$VenvScripts = Join-Path $ProjectRoot ".venv\Scripts"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found at $VenvPython"
    exit 1
}

# Ensure venv Scripts (including deno.exe) are on PATH for yt-dlp subprocesses
$env:PATH = "$VenvScripts;$env:PATH"

Write-Host "Checking Cosmix engine health..." -ForegroundColor Cyan
& $VenvPython -c "import core, sys; h = core.health_check(); print(f'yt-dlp={h.yt_dlp_version} ffmpeg={h.ffmpeg_available} ffprobe={h.ffprobe_available} deno={h.deno_available}'); sys.exit(0 if h.ok else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Engine health check failed. Verify ffmpeg, ffprobe, and yt-dlp are installed."
    exit 1
}

if ($Tunnel) {
    $cf = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($cf) {
        Write-Host "Starting Cloudflare Quick Tunnel -> http://localhost:$Port ..." -ForegroundColor Green
        Start-Process -FilePath $cf.Source -ArgumentList "tunnel", "--url", "http://localhost:$Port" -NoNewWindow
    } else {
        Write-Host "cloudflared not found on PATH. Install it and run:" -ForegroundColor Yellow
        Write-Host "  cloudflared tunnel --url http://localhost:$Port" -ForegroundColor Yellow
    }
}

Write-Host "Starting Cosmix on http://127.0.0.1:$Port ..." -ForegroundColor Green
& $VenvPython -m uvicorn server:app --host 127.0.0.1 --port $Port
