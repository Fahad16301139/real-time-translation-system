# Start All Services Locally (No Redis/MongoDB Needed for Testing)

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Starting Distributed Translation System" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Install packages if needed
Write-Host "Checking packages..." -ForegroundColor Yellow
$pipList = pip list 2>&1 | Out-String
if (-not ($pipList -match "transformers")) {
    Write-Host "Installing packages (this will take 5 minutes)..." -ForegroundColor Yellow
    pip install -r requirements.txt
}

Write-Host ""
Write-Host "Starting services..." -ForegroundColor Green
Write-Host ""

# Start Text Ingestion Service
Write-Host "1. Starting Text Ingestion Service (Port 5001)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; Write-Host '=== TEXT INGESTION SERVICE ===' -ForegroundColor Green; Write-Host 'Port: 5001' -ForegroundColor Yellow; Write-Host ''; python services/text_ingestion_service.py"
Start-Sleep -Seconds 3

# Start Translation Service  
Write-Host "2. Starting Translation Service..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; Write-Host '=== TRANSLATION SERVICE ===' -ForegroundColor Green; Write-Host 'Processing translations with MarianMT AI' -ForegroundColor Yellow; Write-Host ''; python services/translation_service.py"
Start-Sleep -Seconds 3

# Start Feedback Service
Write-Host "3. Starting Feedback Service (Port 5003)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; Write-Host '=== FEEDBACK SERVICE ===' -ForegroundColor Green; Write-Host 'Port: 5003' -ForegroundColor Yellow; Write-Host ''; python services/feedback_service.py"
Start-Sleep -Seconds 3

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "All Services Started!" -ForegroundColor Green  
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Services Running:" -ForegroundColor Cyan
Write-Host "  Text Ingestion:  http://localhost:5001" -ForegroundColor White
Write-Host "  Feedback:        http://localhost:5003" -ForegroundColor White
Write-Host ""
Write-Host "Test the system:" -ForegroundColor Cyan
Write-Host "  python test_api.py" -ForegroundColor Yellow
Write-Host ""
Write-Host "Demo credentials:" -ForegroundColor Cyan
Write-Host "  Username: demo_user" -ForegroundColor White
Write-Host "  Password: demo_password" -ForegroundColor White
Write-Host ""
Write-Host "NOTE: First translation is slow (downloads AI model)" -ForegroundColor Yellow
Write-Host "Wait 30 seconds after starting, then test!" -ForegroundColor Yellow
Write-Host ""
Write-Host "============================================" -ForegroundColor Green

