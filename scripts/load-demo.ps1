param([switch]$VerifyOnly, [switch]$Remove)
# 실행 중인 DB 컨테이너에 데모 데이터(db/demo/demo_data.sql)를 넣고 검증 결과를 출력한다.
# 다시 실행하면 기존 데모 데이터(login_id 'demo_' 회원, bean_code 'D-' 원두)를 지우고 새로 넣는다.
# -Remove: 데모 데이터만 지운다. -VerifyOnly: 검증만 한다.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$previousEncoding = [Console]::OutputEncoding
Push-Location -LiteralPath $projectRoot
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # mysql 출력의 한글이 깨지지 않도록
    $running = & docker compose ps --status running --services
    if ($LASTEXITCODE -ne 0 -or $running -notcontains 'db') { throw 'db 컨테이너가 실행 중이 아닙니다. 먼저 .\scripts\start-local.ps1 을 실행해 주세요.' }

    function Invoke-DemoSql([string]$File, [string]$Options = '') {
        # PowerShell 5.1 파이프는 한글을 깨뜨리므로 파일을 컨테이너에 복사한 뒤 컨테이너 안에서 실행한다.
        & docker compose cp "db/demo/$File" "db:/tmp/$File" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "$File 을 컨테이너로 복사하지 못했습니다." }
        # 출력은 화면으로만 보내고, 함수의 반환값은 종료 코드 하나만 남긴다.
        & docker compose exec -T db sh -c "MYSQL_PWD=`$MYSQL_PASSWORD mysql --default-character-set=utf8mb4 $Options -u`$MYSQL_USER `$MYSQL_DATABASE < /tmp/$File; status=`$?; rm -f /tmp/$File; exit `$status" | Out-Host
        return $LASTEXITCODE
    }

    if ($Remove) {
        Write-Host '데모 데이터를 지우는 중…'
        if ((Invoke-DemoSql 'remove_demo.sql' '-t') -ne 0) {
            throw '데모 데이터를 지우지 못했습니다. 변경 사항은 모두 롤백되었습니다. foreign key 오류라면 직접 만든 레시피가 데모 원두(D-)를 쓰고 있는 경우입니다.'
        }
        Write-Host '완료. 데모 데이터를 모두 지웠습니다.'
        return
    }
    if (-not $VerifyOnly) {
        Write-Host '데모 데이터를 넣는 중… (기존 데모 데이터는 지우고 다시 넣습니다)'
        if ((Invoke-DemoSql 'demo_data.sql') -ne 0) {
            throw @'
데모 데이터를 넣지 못했습니다. 변경 사항은 모두 롤백되었습니다.
- demo_requires_seed_prices_and_options 오류: 기존 시드 원두 가격이나 무게/분쇄도 옵션이 바뀌었습니다. db/demo/README.md 참고
- foreign key 오류: 직접 만든 레시피가 데모 원두(D-)를 쓰고 있어 데모 원두를 지울 수 없습니다.
'@
        }
        Write-Host '완료. 검증 결과:'
    }
    if ((Invoke-DemoSql 'verify_demo.sql' '-t') -ne 0) { throw '검증 쿼리를 실행하지 못했습니다.' }
    Write-Host '테스트 계정: db/demo/README.md (데모 계정 비밀번호 demo1234!)'
} finally {
    [Console]::OutputEncoding = $previousEncoding
    Pop-Location
}
