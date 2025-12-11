# Run Locally on Your PC - Full System

## Quick Start (3 Steps)

### Step 1: Install Everything

```powershell
pip install -r requirements.txt
```

This installs all packages including MarianMT (takes 5 minutes).

---

### Step 2: Start Services (Open 3 PowerShell Windows)

**Window 1 - Text Ingestion:**
```powershell
cd "C:\distributed system project"
python services/text_ingestion_service.py
```

**Window 2 - Translation:**
```powershell
cd "C:\distributed system project"
python services/translation_service.py
```

**Window 3 - Feedback:**
```powershell
cd "C:\distributed system project"
python services/feedback_service.py
```

---

### Step 3: Test It

**New PowerShell window:**
```powershell
python test_api.py
```

---

## What You Get:

✅ **Real MarianMT translation** (AI models)
✅ **3 microservices** running
✅ **All design patterns** working
✅ **Full distributed system**
✅ **No fake/mock translation**

---

## URLs:

- Text Ingestion: `http://localhost:5001`
- Feedback Service: `http://localhost:5003`

---

## Requirements:

- ✅ Python installed (you have it)
- ✅ 4GB+ RAM (your PC has it)
- ✅ Internet (to download models first time)
- ❌ No Redis/MongoDB needed for basic testing

The system will work without Redis/MongoDB - it just won't save translations permanently. For demo purposes, that's fine!

