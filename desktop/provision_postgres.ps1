# Automatic, safe, idempotent PostgreSQL 18.7 provisioning for الفخامة موبايل.
# Never logs or prints passwords; never modifies existing databases.
param(
    [string]$AppDir = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
$pgService = 'postgresql-x64-18'
$pgInstaller = Join-Path $AppDir 'vendors\postgresql-18.7-1-windows-x64.exe'
$pgPort = 5432
$dbName = 'alfakhama_saas'
$dbUser = 'alfakhama_app'

function New-StrongPassword([int]$Length = 24) {
    $chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    $bytes = New-Object byte[] $Length
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Add-PgPassEntry([string]$HostName, [int]$Port, [string]$Db, [string]$User, [string]$Password) {
    $dir = Join-Path $env:APPDATA 'postgresql'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $file = Join-Path $dir 'pgpass.conf'
    $entry = "${HostName}:${Port}:${Db}:${User}:${Password}"
    if (Test-Path $file) {
        $existing = [System.IO.File]::ReadAllText($file, [System.Text.Encoding]::ASCII)
        if ($existing -match [regex]::Escape("${HostName}:${Port}:${Db}:${User}:")) {
            return
        }
        $existing = $existing.TrimEnd("`r", "`n")
        [System.IO.File]::WriteAllText($file, "${existing}`n${entry}`n", [System.Text.Encoding]::ASCII)
    } else {
        [System.IO.File]::WriteAllText($file, "${entry}`n", [System.Text.Encoding]::ASCII)
    }
}

$svc = Get-Service -Name $pgService -ErrorAction SilentlyContinue
if (-not $svc) {
    if (-not (Test-Path $pgInstaller)) {
        Write-Error 'مثبّت PostgreSQL 18.7 غير موجود داخل مجلد vendors.'
        exit 1
    }
    $superPass = New-StrongPassword 28
    $appPass = New-StrongPassword 24

    $proc = Start-Process -FilePath $pgInstaller -ArgumentList @(
        '--mode', 'unattended',
        '--unattendedmodeui', 'none',
        '--superpassword', $superPass,
        '--servicename', $pgService,
        '--serviceport', "$pgPort",
        '--serverport', "$pgPort"
    ) -Wait -PassThru -NoNewWindow

    if ($proc.ExitCode -ne 0) {
        Write-Error "فشل تثبيت PostgreSQL (رمز الخروج: $($proc.ExitCode))."
        exit $proc.ExitCode
    }

    $psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
    $env:PGPASSWORD = $superPass
    try {
        & $psql -h 127.0.0.1 -p $pgPort -U postgres -d postgres -v ON_ERROR_STOP=1 -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$dbUser') THEN CREATE ROLE $dbUser LOGIN PASSWORD '$appPass'; END IF; END \$\$;"
        $exists = & $psql -h 127.0.0.1 -p $pgPort -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$dbName';"
        if ($exists.Trim() -ne '1') {
            & $psql -h 127.0.0.1 -p $pgPort -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $dbName OWNER $dbUser;"
        }
        Add-PgPassEntry '127.0.0.1' $pgPort $dbName $dbUser $appPass
    } finally {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    }
} else {
    if ($svc.Status -ne 'Running') {
        Start-Service -Name $pgService -ErrorAction SilentlyContinue
    }
}

exit 0
