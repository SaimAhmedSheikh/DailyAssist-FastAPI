# migrate_prod.ps1
$ErrorActionPreference = "Stop"

Write-Host "⚠️  About to migrate PRODUCTION database" -ForegroundColor Yellow
$confirm = Read-Host "Type 'yes' to continue"
if ($confirm -ne "yes") { exit 1 }

# Load prod URL from a separate, gitignored env file — never hardcode it
# .env.prod should contain a line like: DATABASE_URL=postgresql://user:pass@host/db
Get-Content ".env.prod" | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]*)\s*=\s*(.*)\s*$') {
        [System.Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim())
    }
}

if (-not $env:DATABASE_URL) {
    Write-Host "❌ DATABASE_URL not set. Check .env.prod" -ForegroundColor Red
    exit 1
}

# Make sure backups folder exists
New-Item -ItemType Directory -Force -Path "backups" | Out-Null

Write-Host "📦 Backing up..." -ForegroundColor Cyan
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
pg_dump $env:DATABASE_URL > "backups/backup_$timestamp.sql"

if ([string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
    Write-Host "DATABASE_URL is empty!" -ForegroundColor Red
}
Write-Host "🔍 Current revision on prod:" -ForegroundColor Cyan
alembic current

Write-Host "📋 Pending migrations:" -ForegroundColor Cyan
alembic history --indicate-current

Write-Host "🔎 SQL preview (no changes applied):" -ForegroundColor Cyan
alembic upgrade head --sql

$confirm2 = Read-Host "SQL looks correct? Type 'yes' to apply"
if ($confirm2 -ne "yes") { exit 1 }

Write-Host "🚀 Applying migration..." -ForegroundColor Green
alembic upgrade head

Write-Host "✅ Done. New revision:" -ForegroundColor Green
alembic current