# Run this ONCE in each PowerShell window before starting services
$env:MONGODB_URI="mongodb+srv://fahadc6224_db_user:CQE3IuG4Bl73cIx8@cluster0.u5s2iej.mongodb.net/?appName=Cluster0"
$env:REDIS_HOST="localhost"
Write-Host "Environment variables set!" -ForegroundColor Green
Write-Host "MongoDB: $env:MONGODB_URI" -ForegroundColor Cyan
Write-Host "Redis: $env:REDIS_HOST" -ForegroundColor Cyan

