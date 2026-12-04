#Requires -Version 5.1
[CmdletBinding()]
param(
	[string]$TargetUrl = 'http://localhost:80',
	[string]$Remote = 'origin',
	[string]$Branch = 'gh-pages',
	[int]$StartupTimeoutSec = 60,
	[int]$MaxRetries = 3,
	[switch]$CopyPortalUrl,
	[switch]$SkipEnvSync,
	[switch]$SkipPush
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'tunnel_lib.ps1')

$repoRoot = Get-TunnelRepoRoot
$cloudflaredPath = Find-CloudflaredPath
if (-not $cloudflaredPath) {
	Write-Error 'cloudflared が見つかりません。winget install Cloudflare.cloudflared などでインストールしてから再実行してください。'
	exit 1
}

$pagesInfo = $null
try {
	$pagesInfo = Get-GitHubPagesInfo -RepoRoot $repoRoot -Remote $Remote
} catch {
	if (-not $SkipPush) {
		Write-Error $_.Exception.Message
		exit 1
	}
}

# ローカル vpsDB の起動チェック（応答がなくても警告のみで継続）
$localProbeUrl = $TargetUrl.TrimEnd('/') + '/favicon.png'
if (-not (Test-HttpEndpoint -Url $localProbeUrl -TimeoutSec 2)) {
	Write-Warning "ローカルの vpsDB ($TargetUrl) から応答がありません。docker compose up -d が起動しているか確認してください。"
}

$runId = [Guid]::NewGuid().ToString('N')
$stdoutLog = Join-Path ([System.IO.Path]::GetTempPath()) "vpsdb-cloudflared-$runId.out.log"
$stderrLog = Join-Path ([System.IO.Path]::GetTempPath()) "vpsdb-cloudflared-$runId.err.log"

$cloudflaredProc = $null
$portalPublished = $false
$envSynced = $false
$cleanedUp = $false
$treatCtrlCSet = $false

function Invoke-TunnelCleanup {
	if ($script:cleanedUp) {
		return
	}
	$script:cleanedUp = $true

	Write-Host ''
	Write-Host '[終了処理] トンネル停止とクリーンアップを実行しています...' -ForegroundColor Yellow

	if ($script:cloudflaredProc) {
		try {
			if (-not $script:cloudflaredProc.HasExited) {
				Stop-Process -Id $script:cloudflaredProc.Id -Force -ErrorAction SilentlyContinue
				$null = $script:cloudflaredProc.WaitForExit(3000)
			}
			Write-Host '  - cloudflared プロセスを停止しました。' -ForegroundColor DarkGray
		} catch {
			Write-Warning "cloudflared の停止中にエラーが発生しました: $($_.Exception.Message)"
		}
	}

	Remove-Item -LiteralPath $script:stdoutLog -Force -ErrorAction SilentlyContinue
	Remove-Item -LiteralPath $script:stderrLog -Force -ErrorAction SilentlyContinue

	if ($script:portalPublished -and -not $SkipPush) {
		try {
			$null = Publish-TunnelPortal -RepoRoot $script:repoRoot -TunnelUrl '' -Remote $Remote -Branch $Branch -BasePath $script:pagesInfo.BasePath
			Write-Host "  - GitHub Pages ($Branch) を「停止中」表示へ更新しました。" -ForegroundColor Green
		} catch {
			Write-Warning "GitHub Pages の停止中表示への更新に失敗しました: $($_.Exception.Message)"
			Write-Warning '  手動で復旧するには .\scripts\stop_tunnel.ps1 を実行してください。'
		}
	}

	if (-not $SkipEnvSync) {
		try {
			$envChanged = Update-EnvTunnelHost -RepoRoot $script:repoRoot -TunnelUrl ''
			if ($envChanged -or $script:envSynced) {
				Write-Host '  - .env から *.trycloudflare.com を削除しました。' -ForegroundColor DarkGray
				if (Sync-BackendContainer -RepoRoot $script:repoRoot) {
					Write-Host '  - backend コンテナへ設定を再反映しました。' -ForegroundColor Green
				}
			}
		} catch {
			Write-Warning ".env のクリーンアップに失敗しました: $($_.Exception.Message)"
		}
	}

	Write-Host '[完了] すべての終了処理が完了しました。' -ForegroundColor Cyan
}

try {
	Write-Host "[1/4] Quick Tunnel を起動しています ($TargetUrl)..." -ForegroundColor Cyan
	$tunnelUrl = $null
	$urlRegex = [regex]'https://[a-z0-9-]+\.trycloudflare\.com'
	$retryDelays = @(15, 30, 60)

	for ($attempt = 0; $attempt -le $MaxRetries; $attempt++) {
		Remove-Item -LiteralPath $stdoutLog -Force -ErrorAction SilentlyContinue
		Remove-Item -LiteralPath $stderrLog -Force -ErrorAction SilentlyContinue

		$cloudflaredProc = Start-Process `
			-FilePath $cloudflaredPath `
			-ArgumentList @('tunnel', '--url', $TargetUrl, '--no-autoupdate') `
			-RedirectStandardOutput $stdoutLog `
			-RedirectStandardError $stderrLog `
			-NoNewWindow `
			-PassThru

		$deadline = (Get-Date).AddSeconds($StartupTimeoutSec)
		$combined = ''

		while ((Get-Date) -lt $deadline) {
			$combined = (Read-SharedTextFile -Path $stderrLog) + "`n" + (Read-SharedTextFile -Path $stdoutLog)
			$match = $urlRegex.Match($combined)
			if ($match.Success) {
				$tunnelUrl = $match.Value
				break
			}
			if ($cloudflaredProc.HasExited) {
				break
			}
			Start-Sleep -Milliseconds 250
		}

		if ($tunnelUrl) {
			break
		}

		$isRateLimited = $combined -match 'status 429|Too Many Requests|Tunnelstore request failed'
		if ($isRateLimited -and $attempt -lt $MaxRetries) {
			$waitSec = $retryDelays[[Math]::Min($attempt, $retryDelays.Count - 1)]
			Write-Warning "Cloudflare 側の一時的なレート制限 (HTTP 429) を検知しました。${waitSec} 秒後に自動再試行します ($($attempt + 1)/$MaxRetries)..."
			Start-Sleep -Seconds $waitSec
			continue
		}

		if ($isRateLimited) {
			throw "Cloudflare Quick Tunnel 側のレート制限 (HTTP 429) により URL を発行できませんでした。数分待ってから再実行してください。`n$combined"
		}
		if ($cloudflaredProc.HasExited) {
			throw "cloudflared が URL 発行前に終了しました (終了コード: $($cloudflaredProc.ExitCode))。`n$combined"
		}
		throw "タイムアウト (${StartupTimeoutSec}秒) のため Quick Tunnel URL を取得できませんでした。"
	}

	Write-Host "  -> 発行された URL: $tunnelUrl" -ForegroundColor Green

	if (-not $SkipEnvSync) {
		Write-Host '[2/4] .env の許可ホスト / CSRF 設定を更新し backend へ反映しています...' -ForegroundColor Cyan
		$envChanged = Update-EnvTunnelHost -RepoRoot $repoRoot -TunnelUrl $tunnelUrl
		$envSynced = $true
		if ($envChanged) {
			$null = Sync-BackendContainer -RepoRoot $repoRoot
		}
	} else {
		Write-Host '[2/4] .env / backend の同期をスキップしました (-SkipEnvSync)。' -ForegroundColor DarkGray
	}

	Write-Host '[3/4] トンネルの開通を確認しています...' -ForegroundColor Cyan
	$probeReady = $false
	$probeDeadline = (Get-Date).AddSeconds(15)
	$tunnelProbeUrl = "$tunnelUrl/favicon.png"
	while ((Get-Date) -lt $probeDeadline) {
		if (Test-HttpEndpoint -Url $tunnelProbeUrl -TimeoutSec 3) {
			$probeReady = $true
			break
		}
		if ($cloudflaredProc.HasExited) {
			throw "開通確認中に cloudflared が終了しました (終了コード: $($cloudflaredProc.ExitCode))。"
		}
		Start-Sleep -Milliseconds 1000
	}
	if ($probeReady) {
		Write-Host '  -> トンネル経由の疎通を確認しました。' -ForegroundColor Green
	} else {
		Write-Warning '  -> DNS 反映待ちまたはローカルサーバー未起動のため疎通確認がタイムアウトしましたが、続行します。'
	}

	if (-not $SkipPush) {
		Write-Host "[4/4] GitHub Pages ($Remote/$Branch) のポータルを更新しています..." -ForegroundColor Cyan
		$null = Publish-TunnelPortal `
			-RepoRoot $repoRoot `
			-TunnelUrl $tunnelUrl `
			-Remote $Remote `
			-Branch $Branch `
			-BasePath $pagesInfo.BasePath
		$portalPublished = $true
	} else {
		Write-Host '[4/4] GitHub Pages の更新をスキップしました (-SkipPush)。' -ForegroundColor DarkGray
	}

	$clipboardUrl = if ($CopyPortalUrl -and $pagesInfo) { $pagesInfo.PortalUrl } else { $tunnelUrl }
	$clipboardLabel = if ($CopyPortalUrl -and $pagesInfo) { '固定ポータル URL' } else { '一時トンネル URL' }
	try {
		Set-Clipboard -Value $clipboardUrl
		$clipboardNote = "（$clipboardLabel をクリップボードにコピー済み）"
	} catch {
		$clipboardNote = '（クリップボードへのコピーはスキップされました）'
	}

	Write-Host ''
	Write-Host '============================================================' -ForegroundColor Green
	if ($portalPublished) {
		Write-Host ' GitHub Pages 更新完了・公開中（Ctrl+C または Q で終了）' -ForegroundColor Green
	} else {
		Write-Host ' Quick Tunnel 公開中（Ctrl+C または Q で終了）' -ForegroundColor Green
	}
	Write-Host '============================================================' -ForegroundColor Green
	if ($pagesInfo) {
		Write-Host " 固定ポータル URL : $($pagesInfo.PortalUrl)" -ForegroundColor Cyan
		Write-Host "   ※ GitHub Pages の反映には通常 15〜60 秒かかります" -ForegroundColor DarkGray
		Write-Host "   ※ 任意のページもそのまま共有できます (例: $($pagesInfo.PortalUrl)work/1)" -ForegroundColor DarkGray
	}
	Write-Host " 一時トンネル URL : $tunnelUrl" -ForegroundColor White
	Write-Host " $clipboardNote" -ForegroundColor DarkGray
	Write-Host '============================================================' -ForegroundColor Green
	Write-Host ''

	if (-not [Console]::IsInputRedirected) {
		[Console]::TreatControlCAsInput = $true
		$treatCtrlCSet = $true
	}

	while (-not $cloudflaredProc.HasExited) {
		if ($treatCtrlCSet -and [Console]::KeyAvailable) {
			$key = [Console]::ReadKey($true)
			$isCtrlC = ($key.Key -eq [ConsoleKey]::C) -and (($key.Modifiers -band [ConsoleModifiers]::Control) -ne 0)
			$isQuit = ($key.Key -eq [ConsoleKey]::Q) -and ($key.Modifiers -eq 0)
			if ($isCtrlC -or $isQuit) {
				break
			}
		}
		Start-Sleep -Milliseconds 200
	}

	if ($cloudflaredProc.HasExited) {
		Write-Warning "cloudflared プロセスが予期せず終了しました (終了コード: $($cloudflaredProc.ExitCode))。"
	}
} finally {
	if ($treatCtrlCSet) {
		try {
			[Console]::TreatControlCAsInput = $false
		} catch {
			# ignore
		}
	}
	Invoke-TunnelCleanup
}
