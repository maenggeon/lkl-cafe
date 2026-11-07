param([switch]$NoBuild)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    & docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop의 Linux 엔진을 먼저 시작해 주세요.' }
    if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
    & docker compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose 설정을 확인해 주세요.' }
    if ($NoBuild) { & docker compose up -d backend frontend }
    else { & docker compose up --build -d backend frontend }
    if ($LASTEXITCODE -ne 0) { throw '웹 서비스 시작에 실패했습니다.' }
    $binding = (& docker compose port frontend 80 | Select-Object -First 1).Trim()
    $frontPort = ($binding -split ':')[-1]
    $localUrl = "http://localhost:$frontPort"
    $healthy = $false
    for ($attempt=0; $attempt -lt 20; $attempt++) {
        try {
            $result = Invoke-RestMethod -Uri "$localUrl/api/health" -TimeoutSec 3
            if ($result.status -eq 'ok') { $healthy=$true; break }
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $healthy) { throw '시작은 완료했지만 API 연결을 확인하지 못했습니다. docker compose logs로 확인해 주세요.' }
    Write-Host "`n실행 완료: $localUrl"
    Write-Host '개발 관리자: admin / admin1234! (변경한 경우 해당 비밀번호 사용)'
    Write-Host '종료: docker compose stop'
} finally {
    Pop-Location
}
