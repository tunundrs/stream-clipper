param(
    [Parameter(Mandatory = $true)]
    [string]$Url,
    [string]$Out = "",
    [string]$Model = "small",
    [switch]$Zoom,
    [switch]$Cover,
    [string]$Banner = "",
    [double]$Start = -1,
    [double]$End = -1
)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"

$cliArgs = @("-m", "clipper", "--url", $Url, "--model", $Model)
if ($Out) { $cliArgs += @("--out", $Out) }
if ($Zoom) { $cliArgs += "--zoom" }
if ($Cover) { $cliArgs += @("--fit", "cover") }
if ($Banner) { $cliArgs += @("--banner", $Banner) }
if ($Start -ge 0) { $cliArgs += @("--start", "$Start") }
if ($End -ge 0) { $cliArgs += @("--end", "$End") }

Push-Location $root
try {
    & $python @cliArgs
} finally {
    Pop-Location
}
