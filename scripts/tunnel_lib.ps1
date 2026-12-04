#Requires -Version 5.1
Set-StrictMode -Version Latest

function Get-TunnelRepoRoot {
	return (Resolve-Path (Split-Path -Parent $PSScriptRoot)).Path
}

function Find-CloudflaredPath {
	$cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
	if ($cmd -and $cmd.Source) {
		return $cmd.Source
	}

	$candidates = @(
		(Join-Path $env:ProgramFiles 'cloudflared\cloudflared.exe'),
		(Join-Path ${env:ProgramFiles(x86)} 'cloudflared\cloudflared.exe'),
		(Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\cloudflared.exe')
	)
	foreach ($candidate in $candidates) {
		if ($candidate -and (Test-Path -LiteralPath $candidate)) {
			return $candidate
		}
	}

	return $null
}

function Invoke-GitText {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot,
		[Parameter(Mandatory = $true)]
		[string[]]$Arguments,
		[string]$StdInText = $null
	)

	$psi = New-Object System.Diagnostics.ProcessStartInfo
	$psi.FileName = 'git'
	$psi.WorkingDirectory = $RepoRoot
	$psi.UseShellExecute = $false
	$psi.RedirectStandardOutput = $true
	$psi.RedirectStandardError = $true
	$psi.RedirectStandardInput = ($null -ne $StdInText)
	$psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
	$psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)

	$escapedArgs = foreach ($arg in $Arguments) {
		if ($arg -match '[\s"]') {
			'"' + ($arg -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
		} else {
			$arg
		}
	}
	$psi.Arguments = ($escapedArgs -join ' ')

	$proc = New-Object System.Diagnostics.Process
	$proc.StartInfo = $psi
	[void]$proc.Start()

	if ($null -ne $StdInText) {
		$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
		$writer = New-Object System.IO.StreamWriter($proc.StandardInput.BaseStream, $utf8NoBom)
		$writer.Write($StdInText)
		$writer.Flush()
		$writer.Close()
	}

	$stdout = $proc.StandardOutput.ReadToEnd()
	$stderr = $proc.StandardError.ReadToEnd()
	$proc.WaitForExit()

	return [PSCustomObject]@{
		ExitCode = $proc.ExitCode
		StdOut   = $stdout
		StdErr   = $stderr
	}
}

function Get-GitHubPagesInfo {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot,
		[string]$Remote = 'origin'
	)

	$res = Invoke-GitText -RepoRoot $RepoRoot -Arguments @('remote', 'get-url', $Remote)
	if ($res.ExitCode -ne 0) {
		throw "Git リモート '$Remote' の URL を取得できませんでした: $($res.StdErr.Trim())"
	}

	$remoteUrl = $res.StdOut.Trim()
	$owner = $null
	$repo = $null

	if ($remoteUrl -match 'github\.com[:/](?<owner>[^/]+)/(?<repo>[^/]+?)(?:\.git)?/?$') {
		$owner = $Matches['owner']
		$repo = $Matches['repo']
	} else {
		throw "GitHub リポジトリ URL を解析できませんでした: $remoteUrl"
	}

	$ownerLower = $owner.ToLowerInvariant()
	$isUserSite = $repo.ToLowerInvariant() -eq "$ownerLower.github.io"
	$basePath = if ($isUserSite) { '' } else { "/$repo" }
	$portalUrl = if ($isUserSite) {
		"https://$ownerLower.github.io/"
	} else {
		"https://$ownerLower.github.io/$repo/"
	}

	return [PSCustomObject]@{
		Owner     = $owner
		Repo      = $repo
		BasePath  = $basePath
		PortalUrl = $portalUrl
		RemoteUrl = $remoteUrl
	}
}

function Render-PortalFiles {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot,
		[Parameter(Mandatory = $true)]
		[string]$OutputDir,
		[string]$TunnelUrl = '',
		[string]$BasePath = '',
		[string]$UpdatedAt = ''
	)

	if (-not $UpdatedAt) {
		$UpdatedAt = [DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
	}

	$templatePath = Join-Path $RepoRoot 'scripts\portal\index.html'
	if (-not (Test-Path -LiteralPath $templatePath)) {
		throw "ポータル HTML テンプレートが見つかりません: $templatePath"
	}

	$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
	$template = [System.IO.File]::ReadAllText($templatePath, $utf8NoBom)

	$cleanUrl = if ($TunnelUrl) { $TunnelUrl.Trim().TrimEnd('/') } else { '' }
	$status = if ($cleanUrl) { 'online' } else { 'offline' }
	$escapedUrl = [System.Net.WebUtility]::HtmlEncode($cleanUrl)

	if ($cleanUrl) {
		$noscriptMeta = "<noscript><meta http-equiv=`"refresh`" content=`"0; url=$escapedUrl`" /></noscript>"
		$noscriptBody = "現在テストサーバーは公開中です。<a href=`"$escapedUrl`">$escapedUrl</a> へ移動してください。"
	} else {
		$noscriptMeta = ''
		$noscriptBody = '現在テストサーバーは停止中です。管理者がサーバーを起動してから再度アクセスしてください。'
	}

	$renderedHtml = $template.
		Replace('{{TUNNEL_URL}}', $escapedUrl).
		Replace('{{BASE_PATH}}', $BasePath).
		Replace('{{UPDATED_AT}}', $UpdatedAt).
		Replace('{{STATUS}}', $status).
		Replace('{{NOSCRIPT_META}}', $noscriptMeta).
		Replace('{{NOSCRIPT_BODY}}', $noscriptBody)

	$null = New-Item -ItemType Directory -Path $OutputDir -Force

	[System.IO.File]::WriteAllText((Join-Path $OutputDir 'index.html'), $renderedHtml, $utf8NoBom)
	[System.IO.File]::WriteAllText((Join-Path $OutputDir '404.html'), $renderedHtml, $utf8NoBom)
	[System.IO.File]::WriteAllText((Join-Path $OutputDir '.nojekyll'), '', $utf8NoBom)

	$jsonObj = [ordered]@{
		status    = $status
		url       = $cleanUrl
		basePath  = $BasePath
		updatedAt = $UpdatedAt
	}
	$jsonText = ($jsonObj | ConvertTo-Json -Compress) + "`n"
	[System.IO.File]::WriteAllText((Join-Path $OutputDir 'tunnel.json'), $jsonText, $utf8NoBom)

	$faviconSource = Join-Path $RepoRoot 'frontend\static\favicon.png'
	if (Test-Path -LiteralPath $faviconSource) {
		Copy-Item -LiteralPath $faviconSource -Destination (Join-Path $OutputDir 'favicon.png') -Force
	}

	return [PSCustomObject]@{
		Status    = $status
		Url       = $cleanUrl
		BasePath  = $BasePath
		UpdatedAt = $UpdatedAt
	}
}

function Publish-TunnelPortal {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot,
		[string]$TunnelUrl = '',
		[string]$Remote = 'origin',
		[string]$Branch = 'gh-pages',
		[string]$BasePath = '',
		[switch]$DryRun
	)

	if (-not $BasePath) {
		try {
			$pagesInfo = Get-GitHubPagesInfo -RepoRoot $RepoRoot -Remote $Remote
			$BasePath = $pagesInfo.BasePath
		} catch {
			$BasePath = ''
		}
	}

	$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ('vpsdb-portal-' + [Guid]::NewGuid().ToString('N'))
	try {
		$renderInfo = Render-PortalFiles -RepoRoot $RepoRoot -OutputDir $tempDir -TunnelUrl $TunnelUrl -BasePath $BasePath

		$files = Get-ChildItem -LiteralPath $tempDir -File | Sort-Object Name
		$treeLines = New-Object System.Collections.Generic.List[string]
		foreach ($file in $files) {
			$hashRes = Invoke-GitText -RepoRoot $RepoRoot -Arguments @('hash-object', '-w', '--', $file.FullName)
			if ($hashRes.ExitCode -ne 0) {
				throw "git hash-object に失敗しました ($($file.Name)): $($hashRes.StdErr.Trim())"
			}
			$blobSha = $hashRes.StdOut.Trim()
			$treeLines.Add("100644 blob $blobSha`t$($file.Name)")
		}

		$mktreeInput = ($treeLines -join "`n") + "`n"
		$treeRes = Invoke-GitText -RepoRoot $RepoRoot -Arguments @('mktree') -StdInText $mktreeInput
		if ($treeRes.ExitCode -ne 0) {
			throw "git mktree に失敗しました: $($treeRes.StdErr.Trim())"
		}
		$treeSha = $treeRes.StdOut.Trim()

		$commitMessage = if ($renderInfo.Url) {
			"Quick Tunnel 公開 URL を更新 ($($renderInfo.UpdatedAt))"
		} else {
			"Quick Tunnel 停止状態へ更新 ($($renderInfo.UpdatedAt))"
		}

		$commitRes = Invoke-GitText -RepoRoot $RepoRoot -Arguments @('-c', 'commit.gpgsign=false', 'commit-tree', $treeSha, '-m', $commitMessage)
		if ($commitRes.ExitCode -ne 0) {
			throw "git commit-tree に失敗しました: $($commitRes.StdErr.Trim())"
		}
		$commitSha = $commitRes.StdOut.Trim()

		if (-not $DryRun) {
			$refSpec = "${commitSha}:refs/heads/$Branch"
			$pushRes = Invoke-GitText -RepoRoot $RepoRoot -Arguments @('push', '--force', $Remote, $refSpec)
			if ($pushRes.ExitCode -ne 0) {
				throw "git push ($Remote $Branch) に失敗しました: $($pushRes.StdErr.Trim())"
			}
		}

		return [PSCustomObject]@{
			CommitSha = $commitSha
			TreeSha   = $treeSha
			Status    = $renderInfo.Status
			Url       = $renderInfo.Url
			UpdatedAt = $renderInfo.UpdatedAt
			Branch    = $Branch
			Remote    = $Remote
			DryRun    = [bool]$DryRun
		}
	} finally {
		if (Test-Path -LiteralPath $tempDir) {
			Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
		}
	}
}

function Update-EnvTunnelHost {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot,
		[string]$TunnelUrl = '',
		[string]$EnvPath = ''
	)

	if (-not $EnvPath) {
		$EnvPath = Join-Path $RepoRoot '.env'
	}
	if (-not (Test-Path -LiteralPath $EnvPath)) {
		return $false
	}

	$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
	$rawText = [System.IO.File]::ReadAllText($EnvPath, $utf8NoBom)
	$eol = if ($rawText.Contains("`r`n")) { "`r`n" } else { "`n" }
	$hadTrailingNewline = $rawText.EndsWith("`n")

	$lines = $rawText -split "\r?\n"
	if ($hadTrailingNewline -and $lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq '') {
		$lines = $lines[0..($lines.Count - 2)]
	}

	$tunnelHost = ''
	$tunnelOrigin = ''
	if ($TunnelUrl) {
		$uri = [Uri]$TunnelUrl.Trim()
		$tunnelHost = $uri.Host
		$tunnelOrigin = "$($uri.Scheme)://$($uri.Host)"
	}

	$newLines = New-Object System.Collections.Generic.List[string]
	foreach ($line in $lines) {
		if ($line -match '^OTODB_ALLOWED_HOSTS=(.*)$') {
			$items = @($Matches[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object {
				$_ -ne '' -and $_ -notmatch '(?i)(^|\.)trycloudflare\.com$'
			})
			if ($tunnelHost -and ($items -notcontains $tunnelHost)) {
				$items += $tunnelHost
			}
			$newLines.Add('OTODB_ALLOWED_HOSTS=' + ($items -join ','))
		} elseif ($line -match '^OTODB_CSRF_TRUSTED_ORIGINS=(.*)$') {
			$items = @($Matches[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object {
				$_ -ne '' -and $_ -notmatch '(?i)^https?://([a-z0-9-]+\.)?trycloudflare\.com(:\d+)?/?$'
			})
			if ($tunnelOrigin -and ($items -notcontains $tunnelOrigin)) {
				$items += $tunnelOrigin
			}
			$newLines.Add('OTODB_CSRF_TRUSTED_ORIGINS=' + ($items -join ','))
		} else {
			$newLines.Add($line)
		}
	}

	$updatedText = ($newLines -join $eol) + $(if ($hadTrailingNewline) { $eol } else { '' })
	if ($updatedText -ceq $rawText) {
		return $false
	}

	[System.IO.File]::WriteAllText($EnvPath, $updatedText, $utf8NoBom)
	return $true
}

function Sync-BackendContainer {
	param(
		[Parameter(Mandatory = $true)]
		[string]$RepoRoot
	)

	$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
	if (-not $dockerCmd) {
		Write-Warning 'docker コマンドが見つからないため backend コンテナの再反映をスキップしました。'
		return $false
	}

	Push-Location $RepoRoot
	try {
		$output = & docker compose up -d --no-build --no-deps backend 2>&1
		if ($LASTEXITCODE -ne 0) {
			Write-Warning ("backend コンテナの更新に失敗しました: " + ($output -join ' '))
			return $false
		}
		return $true
	} finally {
		Pop-Location
	}
}

function Test-HttpEndpoint {
	param(
		[Parameter(Mandatory = $true)]
		[string]$Url,
		[int]$TimeoutSec = 3
	)

	$prevProgress = $ProgressPreference
	$ProgressPreference = 'SilentlyContinue'
	try {
		if ($PSVersionTable.PSVersion.Major -lt 6) {
			[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
		}
		$resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec -ErrorAction Stop
		return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
	} catch {
		return $false
	} finally {
		$ProgressPreference = $prevProgress
	}
}

function Read-SharedTextFile {
	param(
		[Parameter(Mandatory = $true)]
		[string]$Path
	)

	if (-not (Test-Path -LiteralPath $Path)) {
		return ''
	}

	$fs = $null
	$sr = $null
	try {
		$fs = [System.IO.File]::Open(
			$Path,
			[System.IO.FileMode]::Open,
			[System.IO.FileAccess]::Read,
			[System.IO.FileShare]::ReadWrite
		)
		$sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8)
		return $sr.ReadToEnd()
	} catch {
		return ''
	} finally {
		if ($sr) { $sr.Dispose() }
		if ($fs) { $fs.Dispose() }
	}
}

function Stop-QuickTunnelProcesses {
	$stopped = 0
	try {
		$procs = Get-CimInstance Win32_Process -Filter "Name = 'cloudflared.exe'" -ErrorAction SilentlyContinue
		foreach ($p in $procs) {
			if ($p.CommandLine -and $p.CommandLine -match '--url\b') {
				Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
				$stopped++
			}
		}
	} catch {
		$procs = Get-Process -Name cloudflared -ErrorAction SilentlyContinue
		foreach ($p in $procs) {
			Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
			$stopped++
		}
	}
	return $stopped
}
