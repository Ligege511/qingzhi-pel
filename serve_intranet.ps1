#Requires -Version 5.1
<#
.SYNOPSIS
    在本机启动一个内网镜像：先构建发布目录，再用静态服务器在局域网内共享。

.EXAMPLE
    .\serve_intranet.ps1
    默认端口 8000，构建后监听 0.0.0.0，同网段设备可通过 http://<本机IP>:8000/ 访问。

.EXAMPLE
    .\serve_intranet.ps1 -Port 8080 -NoBuild
    用 8080 端口，跳过构建，直接服务已有的 _site 目录。
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$NoBuild
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$root = $PSScriptRoot
Set-Location $root

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) {
    Write-Host "✗ 没找到 python。装好 Python 后重新运行。" -ForegroundColor Red
    exit 1
}

if (-not $NoBuild) {
    Write-Host "▸ 构建发布目录 _site/" -ForegroundColor Cyan
    & $python "tools\build_site.py"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "✗ 构建失败，已中止。" -ForegroundColor Red
        exit 1
    }
}

if (-not (Test-Path (Join-Path $root "_site\index.html"))) {
    Write-Host "✗ 找不到 _site\index.html，请先运行 python tools\build_site.py。" -ForegroundColor Red
    exit 1
}

$lanIps = @(
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
        Select-Object -ExpandProperty IPAddress
)

Write-Host ""
Write-Host "  内网镜像已启动（同网段设备直接访问）：" -ForegroundColor White
foreach ($ip in $lanIps) {
    Write-Host "    http://${ip}:$Port/" -ForegroundColor Cyan
}
Write-Host "  本机访问：http://127.0.0.1:$Port/" -ForegroundColor DarkGray
Write-Host "  按 Ctrl+C 停止服务。" -ForegroundColor DarkGray
Write-Host ""

& $python -m http.server --directory _site --bind 0.0.0.0 $Port
