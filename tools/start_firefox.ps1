# Starts Firefox with WebDriver BiDi on port 9333, which the Gmail helpers (pipeline\ffmail.py, ffgmail.py, ffsend.py) use.
# Firefox must be fully closed first: if it is already running without the port, this only opens a new window
# of that instance and the port stays closed.
$ff = @("$env:ProgramFiles\Mozilla Firefox\firefox.exe", "${env:ProgramFiles(x86)}\Mozilla Firefox\firefox.exe") |
      Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $ff) { throw "Firefox not found. Install it: winget install -e --id Mozilla.Firefox" }
if (Get-Process firefox -ErrorAction SilentlyContinue) {
    $ok = (Test-NetConnection 127.0.0.1 -Port 9333 -WarningAction SilentlyContinue).TcpTestSucceeded
    if ($ok) { "Firefox is already running with port 9333 open."; exit 0 }
    throw "Firefox is running WITHOUT the debug port. Close every Firefox window, then run this script again."
}
Start-Process $ff -ArgumentList "--remote-debugging-port", "9333"
Start-Sleep 8
$ok = (Test-NetConnection 127.0.0.1 -Port 9333 -WarningAction SilentlyContinue).TcpTestSucceeded
if ($ok) { "Firefox started; port 9333 open. Sign in to the candidate's Gmail at https://mail.google.com/mail/u/0/" }
else { "Firefox started but port 9333 is not answering yet; wait a few seconds and check again." }
