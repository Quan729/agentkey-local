[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Codex', 'Claude')]
    [string]$Client,
    [Parameter(Mandatory)]
    [string]$Project
)
$ErrorActionPreference = 'Stop'
$target = Get-Item -LiteralPath $Project
if (-not $target.PSIsContainer -or $target.PSProvider.Name -ne 'FileSystem') {
    throw 'Choose an existing local project folder.'
}
$source = Join-Path $PSScriptRoot '..\skills\agentkey-local\SKILL.md'
if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw 'Missing skill source.' }
$first = if ($Client -eq 'Codex') { '.agents' } else { '.claude' }
$folder = $target.FullName
foreach ($part in @($first, 'skills', 'agentkey-local')) {
    $folder = Join-Path $folder $part
    if (Test-Path -LiteralPath $folder) {
        $existing = Get-Item -LiteralPath $folder -Force
        if (-not $existing.PSIsContainer -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Refusing to follow a link or replace a file.'
        }
    } else {
        [void][IO.Directory]::CreateDirectory($folder)
    }
}
$file = Join-Path $folder 'SKILL.md'
[IO.File]::Copy($source, $file, $false)
Write-Output $file
