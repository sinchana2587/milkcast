<#
  MILKCAST - local development PostgreSQL helper (Windows / PowerShell).

  Runs an ISOLATED PostgreSQL cluster inside .local/pgdata on port 5433 so it never
  touches any other PostgreSQL installation on this machine.

  Usage:
    .\scripts\dev-db.ps1 init     # one-time: initdb + create milkcast & milkcast_test databases
    .\scripts\dev-db.ps1 start
    .\scripts\dev-db.ps1 stop
    .\scripts\dev-db.ps1 status

  Configuration (environment variables, optional):
    PG_BIN   Folder containing initdb.exe / pg_ctl.exe / psql.exe   (default: D:\pgsql\pgsql\bin, then PATH)
    PG_PORT  Port for the dev cluster                                (default: 5433)

  The generated superuser password is written to .local/pgpass.txt (git-ignored).
  Copy it into backend/.env DATABASE_URL. DEVELOPMENT USE ONLY.
#>
param([Parameter(Position = 0)][ValidateSet("init", "start", "stop", "status")][string]$Command = "status")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Local = Join-Path $Root ".local"
$Data = Join-Path $Local "pgdata"
$Log = Join-Path $Local "postgres.log"
$PwFile = Join-Path $Local "pgpass.txt"
$Port = if ($env:PG_PORT) { $env:PG_PORT } else { "5433" }

$Bin = $env:PG_BIN
if (-not $Bin) {
    if (Test-Path "D:\pgsql\pgsql\bin\pg_ctl.exe") { $Bin = "D:\pgsql\pgsql\bin" }
    else {
        $cmd = Get-Command pg_ctl.exe -ErrorAction SilentlyContinue
        if ($cmd) { $Bin = Split-Path $cmd.Source } else { throw "PostgreSQL binaries not found. Set PG_BIN." }
    }
}

New-Item -ItemType Directory -Force $Local | Out-Null

switch ($Command) {
    "init" {
        if (Test-Path (Join-Path $Data "PG_VERSION")) { Write-Host "Cluster already initialised at $Data"; break }
        $chars = [char[]]((48..57) + (65..90) + (97..122))
        $pw = -join (1..24 | ForEach-Object { $chars | Get-Random })
        [IO.File]::WriteAllText($PwFile, $pw)
        & "$Bin\initdb.exe" -D $Data -U milkcast "--pwfile=$PwFile" -A scram-sha-256 -E UTF8 --locale=C
        if ($LASTEXITCODE -ne 0) { throw "initdb failed" }
        Add-Content (Join-Path $Data "postgresql.conf") "`nport = $Port`nlisten_addresses = 'localhost'`ntimezone = 'UTC'`n"
        & "$Bin\pg_ctl.exe" -D $Data -l $Log -w start
        $env:PGPASSWORD = $pw
        & "$Bin\createdb.exe" -h localhost -p $Port -U milkcast milkcast
        & "$Bin\createdb.exe" -h localhost -p $Port -U milkcast milkcast_test
        Write-Host ""
        Write-Host "Dev cluster ready on port $Port. Password stored in $PwFile"
        Write-Host "DATABASE_URL=postgresql+psycopg://milkcast:$pw@localhost:$Port/milkcast"
    }
    "start" { & "$Bin\pg_ctl.exe" -D $Data -l $Log -w start }
    "stop" { & "$Bin\pg_ctl.exe" -D $Data -w stop }
    "status" { & "$Bin\pg_ctl.exe" -D $Data status }
}
