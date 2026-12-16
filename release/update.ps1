<#
Puts the newest released Socks on this computer: Socks.exe and SocksCmd.exe.

    .\release\update.ps1          update now, if there is anything newer
    .\release\update.ps1 -Wait    right after pushing a tag: wait for the release, then update

It needs no gh and no Python. The database and timesheets are never touched.
#>
param(
    [switch]$Wait,
    [int]$Minutes = 30
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the progress bar makes downloads many times slower

$Repo = 'ShawnEvans77/Socks'
$Key = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E3B0B0D-3C0B-4C39-9F0B-50C5A1D6C7E1}_is1'

function Get-Installed {
    foreach ($root in 'HKCU:', 'HKLM:') {
        $found = Get-ItemProperty "$root\$Key" -ErrorAction SilentlyContinue
        if ($found.DisplayVersion) { return [version]$found.DisplayVersion }
    }
    [version]'0.0.0'
}

function Get-Latest {
    $release = Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ 'User-Agent' = 'socks-update' }
    $asset = $release.assets | Where-Object name -eq 'SocksSetup.exe'
    if (-not $asset) { return $null }
    [pscustomobject]@{ Version = [version]$release.tag_name.TrimStart('v'); Url = $asset.browser_download_url; Size = $asset.size }
}

$installed = Get-Installed
$shown = if ($installed -eq [version]'0.0.0') { 'not installed' } else { "$installed" }
Write-Host "  Socks on this computer: $shown"

$latest = Get-Latest
if ($Wait) {
    $until = (Get-Date).AddMinutes($Minutes)
    while (-not $latest -or $latest.Version -le $installed) {
        if ((Get-Date) -gt $until) { Write-Host "  No new release after $Minutes minutes. Check the Actions tab on GitHub."; exit 1 }
        Write-Host "  Waiting for the release to finish building..." -NoNewline
        Start-Sleep 30
        Write-Host "`r" -NoNewline
        $latest = Get-Latest
    }
    Write-Host ''
}

if (-not $latest -or $latest.Version -le $installed) {
    Write-Host '  Already up to date.' -ForegroundColor Green
    exit 0
}

$setup = Join-Path $env:TEMP "SocksSetup-$($latest.Version).exe"
Write-Host ("  Downloading {0} ({1:N1} MB)..." -f $latest.Version, ($latest.Size / 1MB))
Invoke-WebRequest $latest.Url -OutFile $setup
if ((Get-Item $setup).Length -ne $latest.Size) { Remove-Item $setup; throw 'The download was cut short. Run the script again.' }

Write-Host '  Installing (an open Socks window will close)...'
# On an update the installer keeps the shortcuts chosen last time.
$run = Start-Process $setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
Remove-Item $setup -ErrorAction SilentlyContinue
if ($run.ExitCode -ne 0) { throw "The installer stopped with code $($run.ExitCode)." }

$now = Get-Installed
if ($now -ne $latest.Version) { throw "Expected $($latest.Version), but $now is installed." }
Write-Host "  Socks $now is installed." -ForegroundColor Green
