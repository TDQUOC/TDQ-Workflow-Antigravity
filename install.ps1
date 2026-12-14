# TDQ-Workflow Antigravity User-Level One-Click Installer for Windows
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$NoEnable,
    [switch]$Update,
    [switch]$WithRtk,
    [switch]$SkipRtk,
    [switch]$WithCaveman,
    [switch]$SkipCaveman
)
$params = @()
if ($DryRun) { $params += "--dry-run" }
if ($NoEnable) { $params += "--no-enable" }
if ($Update) { $params += "--update" }
if ($WithRtk) { $params += "--with-rtk" }
if ($SkipRtk) { $params += "--skip-rtk" }
if ($WithCaveman) { $params += "--with-caveman" }
if ($SkipCaveman) { $params += "--skip-caveman" }

function Test-WindowsAppsStub {
    param([string]$CandidatePath)
    if ([string]::IsNullOrWhiteSpace($CandidatePath)) { return $false }
    return ($CandidatePath.ToLowerInvariant().Contains("windowsapps"))
}

function Resolve-NonStubExe {
    param([string[]]$Names)
    foreach ($name in $Names) {
        $cmds = Get-Command -Name $name -CommandType Application -All -ErrorAction SilentlyContinue
        foreach ($cmd in $cmds) {
            if (-not (Test-WindowsAppsStub $cmd.Source)) {
                return $cmd.Source
            }
        }
    }
    return $null
}

$pyLauncher = Resolve-NonStubExe @("py")
if ($pyLauncher) {
    & $pyLauncher -3 "$PSScriptRoot\install.py" @params
    exit $LASTEXITCODE
}

$pythonExe = Resolve-NonStubExe @("python", "python3")
if ($pythonExe) {
    & $pythonExe "$PSScriptRoot\install.py" @params
    exit $LASTEXITCODE
}

Write-Error "Real Python 3 interpreter is required but was not found on PATH (WindowsApps stub skipped)."
exit 1
