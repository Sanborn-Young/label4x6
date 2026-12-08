# Installs Label 4x6 for ALL Windows users and adds it to the Start menu.
#   - program + icon + its own libraries go to C:\ProgramData\Label4x6 (every account can read it)
#   - shortcut "Label 4x6" goes in the all-users Start menu (asks once for admin via UAC)
# Rerun any time to update. By default it installs label4x6.py from this folder;
# pass -Source "path\to\script.py" to install a different copy.
#
# Run:  right-click install.ps1 > "Run with PowerShell"
#   or: powershell -ExecutionPolicy Bypass -File .\install.ps1
param([string]$Source)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$dest = 'C:\ProgramData\Label4x6'

if (-not $Source) { $Source = Join-Path $here 'label4x6.py' }
if (-not (Test-Path $Source)) { throw "Program not found: $Source" }
$python  = (Get-Command python.exe).Source
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
Write-Host "Installing $Source"
Write-Host "Using $pythonw"

New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item $Source "$dest\label4x6.pyw" -Force
Copy-Item "$here\label4x6.ico" "$dest\label4x6.ico" -Force

# private copy of the libraries, so it works for users who never pip-installed anything
& $python -s -m pip install --disable-pip-version-check --upgrade --target "$dest\lib" pymupdf pillow pywin32
if ($LASTEXITCODE) { throw "pip failed ($LASTEXITCODE)" }

# check it starts with ONLY the bundled libraries (-s = ignore this user's own packages)
& $python -s -c "import runpy,sys; sys.argv=['x']; g=runpy.run_path(r'$dest\label4x6.pyw', run_name='check'); import pymupdf, PIL, win32print; print('libraries OK:', pymupdf.__file__)"
if ($LASTEXITCODE) { throw "installed copy failed to load" }

# build the shortcut locally, then put it in the all-users Start menu (needs admin)
$tmp = Join-Path $env:TEMP 'Label 4x6.lnk'
$sh = New-Object -ComObject WScript.Shell
$l = $sh.CreateShortcut($tmp)
$l.TargetPath = $pythonw
$l.Arguments = "-s `"$dest\label4x6.pyw`""
$l.WorkingDirectory = $dest
$l.IconLocation = "$dest\label4x6.ico,0"
$l.Description = 'Crop a shipping-label PDF to 4x6 and print it on a label printer'
$l.Save()

$menu = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    Copy-Item $tmp $menu -Force
} else {
    Write-Host 'Asking Windows for admin rights to add the all-users Start menu shortcut...'
    $p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -WindowStyle Hidden -ArgumentList @(
        '-NoProfile', '-Command', "Copy-Item -LiteralPath '$tmp' -Destination '$menu' -Force")
    if ($p.ExitCode) { throw "Could not add the Start menu shortcut (exit $($p.ExitCode))" }
}
Remove-Item $tmp
if (Test-Path "$menu\Label 4x6.lnk") { Write-Host "Done: Start menu > Label 4x6  ($menu\Label 4x6.lnk)" }
else { throw 'Shortcut not found in the Start menu folder' }
