# One-time setup for the auto-apply kit (Windows 10/11, PowerShell 5.1+).
# Run from the kit folder:  powershell -ExecutionPolicy Bypass -File .\setup.ps1
# Installs: Python 3.12 (winget, if missing), uv, browser-harness (pinned), the Python packages in requirements.txt.
# Then runs the offline tests and prints what is left for the human to do (browser permissions, Gmail sign-in).
$ErrorActionPreference = "Stop"
$Kit = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Kit

function Step($t) { Write-Host ""; Write-Host "== $t" -ForegroundColor Cyan }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $local = Join-Path $env:USERPROFILE ".local\bin"
    if ($env:Path -notlike "*$local*") { $env:Path += ";$local" }
}
function Find-Python {
    foreach ($c in @("py -3.12", "python")) {
        try {
            $v = Invoke-Expression "$c --version" 2>$null
            if ($v -match "Python 3\.(1[1-9])") { return $c }
        } catch {}
    }
    return $null
}

Step "Python 3.12"
Refresh-Path
$py = Find-Python
if (-not $py) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget not found. Install Python 3.12 from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run setup.ps1 again."
    }
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    Refresh-Path
    $py = Find-Python
    if (-not $py) { throw "Python installed but not on PATH yet: close this window, open a new PowerShell and run setup.ps1 again." }
}
Write-Host "using: $py ->" (Invoke-Expression "$py --version")

Step "pip packages (requirements.txt)"
Invoke-Expression "$py -m pip install --upgrade pip --quiet"
Invoke-Expression "$py -m pip install -r `"$Kit\requirements.txt`" --quiet"

Step "uv + browser-harness (Chrome control over CDP)"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Invoke-Expression "$py -m pip install --user uv --quiet"
    Refresh-Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        $userScripts = Invoke-Expression "$py -c `"import site,os;print(os.path.join(os.path.dirname(site.getusersitepackages()),'Scripts'))`""
        $env:Path += ";$userScripts"
    }
}
uv tool install --python 3.12 "browser-harness==0.1.13"
uv tool update-shell | Out-Null
Refresh-Path
if (-not (Get-Command browser-harness -ErrorAction SilentlyContinue)) {
    Write-Warning "browser-harness is installed but not on PATH in this window. Open a new PowerShell before using ap.py."
}

Step "Folders"
foreach ($d in @("config", "data", "data\logs", "cv\output", "forms", "drafts", "pipeline\review")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Kit $d) | Out-Null
}

Step "Offline tests"
$env:PYTHONUTF8 = "1"
Push-Location (Join-Path $Kit "pipeline")
Invoke-Expression "$py test_rules.py"
Invoke-Expression "$py test_helpers.py"
Pop-Location
Push-Location (Join-Path $Kit "feeds")
Invoke-Expression "$py -m unittest test_feeds"
Pop-Location

Step "Browsers and Word"
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
            "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$firefox = @("$env:ProgramFiles\Mozilla Firefox\firefox.exe", "${env:ProgramFiles(x86)}\Mozilla Firefox\firefox.exe") |
           Where-Object { Test-Path $_ } | Select-Object -First 1
$word = $null; try { $word = New-Object -ComObject Word.Application; $word.Quit(); $word = "yes" } catch { $word = $null }
Write-Host ("Chrome : " + $(if ($chrome) { $chrome } else { "NOT FOUND - install Google Chrome (winget install -e --id Google.Chrome)" }))
Write-Host ("Firefox: " + $(if ($firefox) { $firefox } else { "NOT FOUND - install Firefox (winget install -e --id Mozilla.Firefox); used for Gmail codes" }))
Write-Host ("Word   : " + $(if ($word) { "found (CV PDFs are exported with it)" } else { "not found - CV PDFs must be saved by hand from the .docx" }))

Step "Done. Left for the human (once):"
Write-Host "1. Chrome: open chrome://inspect/#remote-debugging and tick the checkbox. The first ap.py command shows"
Write-Host "   'Allow remote debugging?' in Chrome: click Allow (again after every Chrome restart)."
Write-Host "2. Firefox (Gmail codes): run tools\start_firefox.ps1, then sign in to the candidate's Gmail in that window."
Write-Host "3. Put the candidate's filled form in forms\ and the current CV (PDF/DOCX) in cv\, then start your agentic AI (Claude Code, Codex, Gemini CLI, Cursor...) in this"
Write-Host "   folder and say: 'Read AGENTS.md and run prompts/01_ONBOARD.md'."
