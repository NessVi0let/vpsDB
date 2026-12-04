#Requires -Version 5.1
[CmdletBinding()]
param(
	[string]$Remote = 'origin',
	[string]$Branch = 'gh-pages',
	[switch]$SkipEnvSync,
	[switch]$SkipPush
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'tunnel_lib.ps1')

$repoRoot = Get-TunnelRepoRoot

Write-Host '[1/3] 稼働中の Quick Tunnel (cloudflared) プロセスを確認しています...' -ForegroundColor Cyan
$stopped = Stop-QuickTunnelProcesses
if ($stopped -gt 0) {
	Write-Host "  -> $stopped 件の cloudflared プロセスを停止しました。" -ForegroundColor Green
} else {
	Write-Host '  -> 稼働中の Quick Tunnel プロセスはありませんでした。' -ForegroundColor DarkGray
}

if (-not $SkipPush) {
	Write-Host "[2/3] GitHub Pages ($Remote/$Branch) を「停止中」表示へ更新しています..." -ForegroundColor Cyan
	$pagesInfo = Get-GitHubPagesInfo -RepoRoot $repoRoot -Remote $Remote
	$null = Publish-TunnelPortal `
		-RepoRoot $repoRoot `
		-TunnelUrl '' `
		-Remote $Remote `
		-Branch $Branch `
		-BasePath $pagesInfo.BasePath
	Write-Host "  -> 更新完了: $($pagesInfo.PortalUrl)" -ForegroundColor Green
} else {
	Write-Host '[2/3] GitHub Pages の更新をスキップしました (-SkipPush)。' -ForegroundColor DarkGray
}

if (-not $SkipEnvSync) {
	Write-Host '[3/3] .env から *.trycloudflare.com を削除し backend へ反映しています...' -ForegroundColor Cyan
	$envChanged = Update-EnvTunnelHost -RepoRoot $repoRoot -TunnelUrl ''
	if ($envChanged) {
		Write-Host '  -> .env をクリーンアップしました。' -ForegroundColor Green
		if (Sync-BackendContainer -RepoRoot $repoRoot) {
			Write-Host '  -> backend コンテナへ設定を再反映しました。' -ForegroundColor Green
		}
	} else {
		Write-Host '  -> .env に *.trycloudflare.com の記述はありませんでした。' -ForegroundColor DarkGray
	}
} else {
	Write-Host '[3/3] .env / backend のクリーンアップをスキップしました (-SkipEnvSync)。' -ForegroundColor DarkGray
}

Write-Host '[完了] 停止・クリーンアップ処理が完了しました。' -ForegroundColor Cyan
