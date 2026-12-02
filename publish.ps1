#Requires -Version 5.1
<#
.SYNOPSIS
    一条命令发布：CSV → records.js → 提交 → 推送 → GitHub Actions 自动部署。

.EXAMPLE
    .\publish.ps1
    自动生成提交信息，例如「更新数据 2026-12-02 15:30」。

.EXAMPLE
    .\publish.ps1 "补充 12 月微博动态"
    使用自定义提交信息。

.EXAMPLE
    .\publish.ps1 -Preview
    只在本地重建 records.js，不提交也不推送。适合改完先看效果。
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Message,

    [switch]$Preview
)

$ErrorActionPreference = "Stop"

# 让子进程与原生命令都用 UTF-8，避免中文乱码
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$root = $PSScriptRoot
Set-Location $root

function Write-Step($text) { Write-Host ""; Write-Host "▸ $text" -ForegroundColor Cyan }
function Write-Ok($text)   { Write-Host "  $text" -ForegroundColor Green }
function Write-Note($text) { Write-Host "  $text" -ForegroundColor DarkGray }
function Stop-WithError($text) {
    Write-Host ""
    Write-Host "✗ $text" -ForegroundColor Red
    exit 1
}

# git 常把正常提示写到 stderr，配合 $ErrorActionPreference = "Stop" 会被当成异常中断。
# 统一走这个包装：临时放宽策略，并显式返回退出码。
function Invoke-Git {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$GitArgs)
    $previous = $ErrorActionPreference
    $script:ErrorActionPreference = "Continue"
    try {
        $output = & $git @GitArgs 2>&1
        $code = $LASTEXITCODE
    }
    finally {
        $script:ErrorActionPreference = $previous
    }
    return [pscustomobject]@{ Output = $output; Code = $code }
}

# ---------- 1. 定位工具 ----------

Write-Step "检查环境"

$git = (Get-Command git -ErrorAction SilentlyContinue).Source
if (-not $git) {
    $portable = Join-Path $env:LOCALAPPDATA "Programs\Git\cmd\git.exe"
    if (Test-Path $portable) { $git = $portable }
}
if (-not $git) { Stop-WithError "没找到 git。重新打开一个终端窗口再试；若仍不行请重装 Git。" }

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { Stop-WithError "没找到 python。装好 Python 后重新打开终端。" }

Write-Ok "git $(& $git --version)"

# ---------- 2. 重建数据 ----------

Write-Step "重建 records.js"

& $python "tools\csv_to_records.py"
if ($LASTEXITCODE -ne 0) {
    Stop-WithError "生成失败，已中止，没有提交任何内容。请按上面的报错修改 data\records.csv 后重试。"
}

if ($Preview) {
    Write-Note ""
    Write-Ok "预览模式：已跳过提交。双击 index.html 即可查看效果。"
    exit 0
}

# ---------- 3. 检查仓库 ----------

Write-Step "检查仓库"

$gitDir = Join-Path $root ".git"
if (-not (Test-Path $gitDir)) {
    & $git init | Out-Null
    Write-Ok "已初始化本地仓库"
}

$name = (Invoke-Git config user.name).Output
if (-not $name) {
    Invoke-Git config --global user.name "Ligege511" | Out-Null
    Invoke-Git config --global user.email "Ligege511@users.noreply.github.com" | Out-Null
    Write-Ok "已设置提交身份"
}

$remotes = @(& $git remote)
if ($remotes -notcontains "origin") {
    Write-Note ""
    Write-Note "还没有关联 GitHub 仓库。请先在 GitHub 网页上新建一个空仓库："
    Write-Note "  Settings 里不要勾选 Add a README / Add .gitignore / Choose a license"
    Write-Note ""
    Write-Note "建好后执行下面这一行，然后重新运行 .\publish.ps1 ："
    Write-Host ""
    Write-Host "    git remote add origin https://github.com/Ligege511/qingzhi-pel.git" -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

$remoteUrl = (& $git remote get-url origin).Trim()

# ---------- 4. 提交 ----------

Write-Step "提交改动"

$add = Invoke-Git add -A
if ($add.Code -ne 0) { Stop-WithError "git add 失败：$($add.Output | Out-String)" }

$staged = @((Invoke-Git diff --cached --name-only).Output | Where-Object { $_ })

if ($staged.Count -eq 0) {
    Write-Ok "没有改动，无需提交"
}
else {
    if (-not $Message) { $Message = "更新数据 " + (Get-Date -Format "yyyy-MM-dd HH:mm") }
    $commit = Invoke-Git commit -m $Message
    if ($commit.Code -ne 0) { Stop-WithError "提交失败：$($commit.Output | Out-String)" }
    Write-Ok "已提交 $($staged.Count) 个文件：$Message"
}

# ---------- 5. 推送 ----------

Write-Step "推送到 GitHub"

$branch = (& $git rev-parse --abbrev-ref HEAD).Trim()
$hasUpstream = (Invoke-Git config --get "branch.$branch.remote").Code -eq 0

if ($hasUpstream) {
    $push = Invoke-Git push
}
else {
    $push = Invoke-Git push -u origin $branch
}

if ($push.Code -ne 0) {
    Write-Host ""
    Write-Host "✗ 推送失败。常见原因：" -ForegroundColor Red
    Write-Host "    · 第一次推送会弹出浏览器让你登录 GitHub，没弹就重跑一次" -ForegroundColor DarkGray
    Write-Host "    · 网络不通：试试 git config --global http.proxy http://127.0.0.1:端口" -ForegroundColor DarkGray
    Write-Host "    · 仓库不是空的：GitHub 上新建仓库时不要勾选任何初始化文件" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host ($push.Output | Out-String) -ForegroundColor DarkGray
    exit 1
}

Write-Ok "推送完成"

# ---------- 6. 提示线上地址 ----------

Write-Step "完成"

$pagesUrl = ""
if ($remoteUrl -match "github\.com[:/](?<owner>[^/]+)/(?<repo>[^/]+?)(\.git)?$") {
    $owner = $Matches["owner"]
    $repo = $Matches["repo"]
    $pagesUrl = "https://$($owner.ToLower()).github.io/$repo/"
}

if ($pagesUrl) {
    Write-Host "  线上地址   $pagesUrl" -ForegroundColor White
    Write-Note "GitHub Actions 大约 40 秒后构建完成，稍等一下刷新。"
}
else {
    Write-Note "远程地址不是 GitHub，跳过线上地址推算。"
}

Write-Note ""
Write-Note "首次发布还需要一次性操作：仓库 Settings → Pages → Source 选「GitHub Actions」。"
