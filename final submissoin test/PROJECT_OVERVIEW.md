# Distributed Translation System - Complete Overview

## 🏗️ System Architecture

### **3 Microservices (Independent Services)**

```
┌─────────────────────────────────────────────────────────────┐
│                    USER (Web Browser)                        │
└───────────────────────────┬─────────────────────────────────┘
                             │
                             │ HTTP Request
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  TEXT INGESTION SERVICE (Port 5001)                         │
│  - Receives text from user                                  │
│  - Serves web interface (HTML/JavaScript)                   │
│  - Validates input                                          │
│  - Publishes to Redis Queue                                 │
└───────────────────────────┬─────────────────────────────────┘
                             │
                             │ Redis Pub/Sub
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  TRANSLATION SERVICE (Port 5002)                            │
│  - Subscribes to Redis Queue                                │
│  - Uses MarianMT AI models (Hugging Face)                   │
│  - Translates text                                          │
│  - Saves to MongoDB                                         │
│  - Publishes result to Redis                                │
└───────────────────────────┬─────────────────────────────────┘
                             │
                             │ Redis Pub/Sub (Observer Pattern)
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  FEEDBACK SERVICE (Port 5003)                               │
│  - Observes translation completion                          │
│  - Provides REST API for fetching results                   │
│  - Real-time status updates                                 │
└─────────────────────────────────────────────────────────────┘
```

### **Supporting Infrastructure**

- **Redis**: Message queue for async communication between services
- **MongoDB Atlas**: Database for storing all translations
- **Shared Modules**: Reusable code (auth, rate limiting, circuit breaker, etc.)

---

## 🔄 How It Works (Step-by-Step Flow)

### **Step 1: User Submits Text**
- User opens `http://localhost:5001/translate` in browser
- Enters text: "Hello, how are you?"
- Selects languages: English → German
- Clicks "Translate" button

### **Step 2: Text Ingestion Service**
- Receives POST request to `/api/translate`
- Validates input (rate limiting, JWT auth)
- Generates unique `translation_id`
- Publishes message to Redis channel `translation_requests`:
  ```json
  {
    "translation_id": "abc-123",
    "text": "Hello, how are you?",
    "source_language": "en",
    "target_language": "de",
    "user_id": "demo_user"
  }
  ```
- Returns `translation_id` to user immediately

### **Step 3: Translation Service**
- Subscribes to Redis channel `translation_requests`
- Receives message from queue
- Loads appropriate MarianMT model (e.g., `Helsinki-NLP/opus-mt-en-de`)
- Translates text: "Hello, how are you?" → "Hallo, wie geht's dir?"
- Saves to MongoDB Atlas:
  ```json
  {
    "translation_id": "abc-123",
    "original_text": "Hello, how are you?",
    "translated_text": "Hallo, wie geht's dir?",
    "status": "completed"
  }
  ```
- Publishes result to Redis channel `translation_results`

### **Step 4: Feedback Service (Observer Pattern)**
- Observes Redis channel `translation_results`
- Detects translation completion
- Updates internal state

### **Step 5: User Fetches Result**
- Frontend JavaScript polls `/api/translation/<id>` every 2 seconds
- Text Ingestion Service queries MongoDB for status
- Returns result when `status: "completed"`
- Frontend displays translated text

---

## 📁 File Structure & What Each File Does

### **Root Directory**

| File | Purpose |
|------|---------|
| `config.py` | **Configuration**: All settings (Redis, MongoDB, ports, API keys) |
| `requirements.txt` | **Dependencies**: Python packages needed (Flask, transformers, etc.) |
| `start.py` | **Cloud Deployment**: Wrapper script for Railway/Render |
| `test_api.py` | **Testing**: Script to test the API endpoints |
| `start_everything.ps1` | **Local Start**: PowerShell script to start all 3 services |

### **`services/` - Microservices**

| File | Purpose | Port |
|------|---------|------|
| `text_ingestion_service.py` | **Entry Point**: Receives user requests, serves web UI, publishes to Redis | 5001 |
| `translation_service.py` | **Translation Engine**: Subscribes to Redis, uses MarianMT AI, saves to MongoDB | 5002 |
| `feedback_service.py` | **Observer**: Monitors translation completion, provides status API | 5003 |

### **`shared/` - Reusable Modules**

| File | Purpose |
|------|---------|
| `auth.py` | **JWT Authentication**: Login, token generation, user validation |
| `rate_limiter.py` | **Rate Limiting**: Prevents API abuse (60 requests/minute) |
| `circuit_breaker.py` | **Circuit Breaker**: Protects services from cascading failures |
| `ambassador.py` | **Ambassador Pattern**: Handles external API calls (Google Translate fallback) |
| `message_queue.py` | **Redis Wrapper**: Pub/sub operations, caching |
| `database.py` | **MongoDB Wrapper**: Save/retrieve translations |
| `observer_pattern.py` | **Observer Pattern**: Notifies feedback service when translation completes |

### **`static/` - Frontend Files**

| File | Purpose |
|------|---------|
| `translate.html` | **Web Interface**: User-facing HTML/JavaScript for translation |
| `index.html` | Old version (not used) |
| `app.html` | Old version (not used) |
| `test.html` | Simple test page |

### **Cloud Deployment Files**

| File | Purpose |
|------|---------|
| `Procfile` | Railway deployment config |
| `render.yaml` | Render deployment config |
| `railway.json` | Railway settings |
| `runtime.txt` | Python version for cloud |

---

## 🚀 How to Start/Run the System

### **Prerequisites**

1. **Python 3.8+** installed
2. **Redis** running (WSL: `wsl redis-server --bind 0.0.0.0 --protected-mode no`)
3. **MongoDB Atlas** account (free tier works)
4. **Internet connection** (to download AI models first time)

### **Step 1: Install Dependencies**

```powershell
pip install -r requirements.txt
```

**Takes 5-10 minutes** (downloads MarianMT models)

### **Step 2: Configure MongoDB**

Edit `config.py` or create `.env` file:
```python
MONGODB_URI = "mongodb+srv://username:password@cluster0.xxxxx.mongodb.net/"
```

### **Step 3: Start Redis (WSL)**

```powershell
wsl redis-server --bind 0.0.0.0 --protected-mode no
```

### **Step 4: Start All Services**

**Option A: Use PowerShell Script**
```powershell
.\start_everything.ps1
```

**Option B: Manual (3 PowerShell Windows)**

**Window 1 - Text Ingestion:**
```powershell
python services/text_ingestion_service.py
```

**Window 2 - Translation:**
```powershell
python services/translation_service.py
```

**Window 3 - Feedback:**
```powershell
python services/feedback_service.py
```

### **Step 5: Open Web Interface**

Open browser: `http://localhost:5001/translate`

---

## 🔑 Key Design Patterns Implemented

### **1. Observer Pattern**
- **Where**: `shared/observer_pattern.py`
- **How**: Feedback Service observes Translation Service completion
- **Why**: Decouples services, enables real-time notifications

### **2. Circuit Breaker**
- **Where**: `shared/circuit_breaker.py`
- **How**: Prevents cascading failures when Translation Service is down
- **Why**: System resilience, graceful degradation

### **3. Ambassador Pattern**
- **Where**: `shared/ambassador.py`
- **How**: Wraps external API calls (Google Translate) with retries, logging
- **Why**: Centralized external API management

### **4. Rate Limiting**
- **Where**: `shared/rate_limiter.py`
- **How**: Limits requests per minute/hour
- **Why**: Prevents abuse, protects services

### **5. JWT Authentication**
- **Where**: `shared/auth.py`
- **How**: Token-based authentication for API access
- **Why**: Secure API access

---

## 🌐 Communication Patterns

### **Synchronous (REST API)**
- User → Text Ingestion Service (HTTP POST/GET)
- User → Feedback Service (HTTP GET status)

### **Asynchronous (Redis Pub/Sub)**
- Text Ingestion → Translation Service (Redis channel)
- Translation Service → Feedback Service (Redis channel)

### **Database (MongoDB)**
- Translation Service saves results
- Text Ingestion Service queries for status

---

## 📊 Data Flow Summary

```
User Input
    ↓
Text Ingestion (validates, generates ID)
    ↓
Redis Queue (async message)
    ↓
Translation Service (AI translation)
    ↓
MongoDB (saves result)
    ↓
Redis Pub/Sub (notifies observer)
    ↓
Feedback Service (observes completion)
    ↓
User Polls API (gets result)
    ↓
Display Translation
```

---

## ✅ What You Need to Do to Open It

1. **Install Python packages**: `pip install -r requirements.txt`
2. **Set MongoDB URI** in `config.py` (get from MongoDB Atlas)
3. **Start Redis** in WSL: `wsl redis-server --bind 0.0.0.0 --protected-mode no`
4. **Start 3 services** (use `start_everything.ps1` or manual)
5. **Open browser**: `http://localhost:5001/translate`
6. **Test**: Enter text, select languages, click Translate!

---

## 🐛 Common Issues

- **Redis connection error**: Make sure Redis is running in WSL
- **MongoDB connection error**: Check `MONGODB_URI` in `config.py`
- **Translation slow first time**: AI model downloading (wait 30 seconds)
- **404 on web page**: Make sure Text Ingestion Service is running on port 5001

---

## 📝 Notes

- **First translation is slow** (downloads AI model ~500MB)
- **All translations saved** to MongoDB Atlas (check cloud.mongodb.com)
- **System is truly distributed** (3 independent services, Redis, MongoDB)
- **No Docker needed** (runs directly with Python)

