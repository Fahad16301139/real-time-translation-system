# REDIS PUB/SUB PATTERN EXPLAINED

## 📍 Where Redis Code Is: `shared/message_queue.py`

---

## 🔄 COMPLETE FLOW WITH REDIS

```
USER SUBMITS TRANSLATION
        ↓
┌─────────────────────────────────────────────────────────────┐
│  TEXT INGESTION SERVICE (Terminal 1) - PUBLISHER           │
│  File: services/text_ingestion_service.py Line 162         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  message_queue.publish_translation_request(                │
│      translation_id="abc123",                              │
│      text="Hello",                                         │
│      source_lang="en",                                     │
│      target_lang="de"                                      │
│  )                                                         │
│                                                             │
│  ↓ Calls function in shared/message_queue.py Line 60      │
│                                                             │
│  def publish_translation_request(...):                     │
│      # Create message                                      │
│      message = {'translation_id': ..., 'text': ...}        │
│                                                             │
│      # PUBLISH to Redis channel                            │
│      self.redis_client.publish(                            │
│          'translation_requests',  ← Channel name           │
│          json.dumps(message)      ← Message data           │
│      )                                                     │
│                                                             │
│  Text Ingestion returns immediately (doesn't wait)         │
└─────────────────────────────────────────────────────────────┘
        ↓
        ↓ Message goes to Redis
        ▼
┌─────────────────────────────────────────────────────────────┐
│  REDIS (WSL) - MESSAGE BROKER                               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Channel: "translation_requests"                           │
│                                                             │
│  Message: {                                                │
│      "translation_id": "abc123",                           │
│      "text": "Hello",                                      │
│      "source_language": "en",                              │
│      "target_language": "de"                               │
│  }                                                         │
│                                                             │
│  Redis broadcasts to ALL subscribers on this channel       │
└─────────────────────────────────────────────────────────────┘
        ↓
        ↓ Message pushed to subscriber
        ▼
┌─────────────────────────────────────────────────────────────┐
│  TRANSLATION SERVICE (Terminal 2) - SUBSCRIBER              │
│  File: services/translation_service.py Line 313            │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  # When service starts, it subscribes:                     │
│  message_queue.subscribe_to_requests(                      │
│      handle_translation_request  ← Callback function       │
│  )                                                         │
│                                                             │
│  ↓ Calls function in shared/message_queue.py Line 148     │
│                                                             │
│  def subscribe_to_requests(callback):                      │
│      self._subscribe_to_channel(                           │
│          'translation_requests',  ← Listen to this channel │
│          callback                 ← Call this for messages │
│      )                                                     │
│                                                             │
│  ↓ Goes to shared/message_queue.py Line 183               │
│                                                             │
│  def _subscribe_to_channel(channel, callback):             │
│      # Subscribe to Redis channel                          │
│      self.pubsub.subscribe(channel)                        │
│                                                             │
│      # WAIT FOREVER for messages (blocking loop)           │
│      for message in self.pubsub.listen():                  │
│          if message['type'] == 'message':                  │
│              data = json.loads(message['data'])            │
│              callback(data)  ← Calls handle_translation... │
│                                                             │
│  ↓ Callback executes                                       │
│                                                             │
│  def handle_translation_request(data):                     │
│      # Extract data                                        │
│      translation_id = data['translation_id']               │
│      text = data['text']  # "Hello"                        │
│                                                             │
│      # TRANSLATE using AI                                  │
│      translated_text = self.engine.translate(...)          │
│      # Result: "Hallo"                                     │
│                                                             │
│      # Save to MongoDB                                     │
│      db.save_translation(...)                              │
│                                                             │
│      # Cache in Redis                                      │
│      message_queue.cache_translation(...)                  │
│                                                             │
│      # PUBLISH result (becomes publisher now!)             │
│      message_queue.publish_translation_result(             │
│          translation_id="abc123",                          │
│          translated_text="Hallo"                           │
│      )                                                     │
└─────────────────────────────────────────────────────────────┘
        ↓
        ↓ Result published to Redis
        ▼
┌─────────────────────────────────────────────────────────────┐
│  REDIS (WSL) - MESSAGE BROKER                               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Channel: "translation_results"  ← Different channel!      │
│                                                             │
│  Message: {                                                │
│      "translation_id": "abc123",                           │
│      "original_text": "Hello",                             │
│      "translated_text": "Hallo",                           │
│      "status": "completed"                                 │
│  }                                                         │
│                                                             │
│  Redis broadcasts to ALL subscribers on this channel       │
└─────────────────────────────────────────────────────────────┘
        ↓
        ↓ Message pushed to subscriber
        ▼
┌─────────────────────────────────────────────────────────────┐
│  FEEDBACK SERVICE (Terminal 3) - SUBSCRIBER                 │
│  File: services/feedback_service.py Line 106               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  # When service starts, subscribes in background thread:   │
│  def start_result_listener():                              │
│      message_queue.subscribe_to_results(                   │
│          handle_result  ← Callback function                │
│      )                                                     │
│                                                             │
│  ↓ Calls function in shared/message_queue.py Line 158     │
│                                                             │
│  def subscribe_to_results(callback):                       │
│      self._subscribe_to_channel(                           │
│          'translation_results',  ← Listen to this channel  │
│          callback                ← Call this for messages  │
│      )                                                     │
│                                                             │
│  ↓ Same _subscribe_to_channel as before (Line 183)        │
│                                                             │
│  def _subscribe_to_channel(channel, callback):             │
│      self.pubsub.subscribe(channel)                        │
│      for message in self.pubsub.listen():  ← WAITING       │
│          callback(data)  ← Calls handle_result()           │
│                                                             │
│  ↓ Callback executes                                       │
│                                                             │
│  def handle_result(data):                                  │
│      translation_id = data['translation_id']               │
│                                                             │
│      # NOTIFY OBSERVERS (Observer Pattern)                 │
│      translation_subject.translation_completed(data)       │
│                                                             │
│  ↓ Observer Pattern triggers (feedback_service.py Line 86)│
│                                                             │
│  class RealTimeFeedbackObserver:                           │
│      def deliver_feedback(self, data):                     │
│          user_id = data['user_id']                         │
│                                                             │
│          # STORE result in memory for user                 │
│          pending_translations[user_id].append(data)        │
│                                                             │
│  Now user can retrieve via GET /feedback/{id}             │
└─────────────────────────────────────────────────────────────┘
        ↓
        ↓ User's browser polls
        ▼
┌─────────────────────────────────────────────────────────────┐
│  BROWSER                                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Polls every 2 seconds:                                    │
│  GET /translation/abc123                                   │
│                                                             │
│  Text Ingestion Service queries MongoDB                    │
│  Returns: {"translated_text": "Hallo"}                     │
│                                                             │
│  User sees: "Hallo" ✅                                     │
└─────────────────────────────────────────────────────────────┘
```

---

## 📦 KEY REDIS FUNCTIONS IN `shared/message_queue.py`

### **1. PUBLISH (Line 60-106)**
```python
def publish_translation_request(translation_id, text, source_lang, target_lang):
    """
    WHO CALLS: Text Ingestion Service
    WHAT IT DOES: Sends message to Redis channel "translation_requests"
    WHO RECEIVES: Translation Service (listening on that channel)
    """
    message = {'translation_id': translation_id, 'text': text, ...}
    self.redis_client.publish('translation_requests', json.dumps(message))
```

### **2. SUBSCRIBE (Line 183-219)**
```python
def _subscribe_to_channel(channel, callback):
    """
    WHAT IT DOES: 
    - Connects to Redis channel
    - BLOCKS and waits forever for messages
    - When message arrives, calls callback function
    
    THIS IS PUSH-BASED, NOT POLL-BASED!
    Redis pushes messages to subscribers immediately.
    """
    self.pubsub.subscribe(channel)  # Start listening
    
    for message in self.pubsub.listen():  # Wait forever (blocking)
        if message['type'] == 'message':
            data = json.loads(message['data'])
            callback(data)  # Process message
```

### **3. PUBLISH RESULT (Line 132-179)**
```python
def publish_translation_result(translation_id, translated_text):
    """
    WHO CALLS: Translation Service
    WHAT IT DOES: Sends message to Redis channel "translation_results"
    WHO RECEIVES: Feedback Service (listening on that channel)
    """
    message = {'translation_id': translation_id, 'translated_text': translated_text, ...}
    self.redis_client.publish('translation_results', json.dumps(message))
```

### **4. SUBSCRIBE TO RESULTS (Line 158-181)**
```python
def subscribe_to_results(callback):
    """
    WHO CALLS: Feedback Service
    WHAT IT DOES: Listens to Redis channel "translation_results"
    CALLS: handle_result() in feedback_service.py when message arrives
    """
    self._subscribe_to_channel('translation_results', callback)
```

---

## 🎯 HOW FEEDBACK SERVICE NOTIFIES

### **Feedback Service Does TWO Things:**

**1. Receives from Redis (Pub/Sub Pattern)**
```python
# feedback_service.py Line 106-122
def listen():
    # SUBSCRIBE to Redis channel "translation_results"
    message_queue.subscribe_to_results(handle_result)
    
    def handle_result(data):
        # Message received from Redis!
        translation_id = data['translation_id']
        translated_text = data['translated_text']
        
        # NOTIFY all observers
        translation_subject.translation_completed(data)
```

**2. Notifies Observers (Observer Pattern)**
```python
# feedback_service.py Line 59-72
class RealTimeFeedbackObserver:
    def deliver_feedback(self, data):
        """
        Called automatically by Observer Pattern
        Stores result for user to retrieve
        """
        user_id = data['user_id']
        
        # STORE in memory (this is the "notification")
        pending_translations[user_id].append(data)
        
        # Now user can GET /feedback/{translation_id}
```

---

## 🔑 KEY POINTS

### **Text Ingestion Service:**
- ✅ **PUBLISHES** to `translation_requests` channel
- ❌ Does NOT subscribe to anything
- **File:** `text_ingestion_service.py` Line 162
- **Redis function:** `publish_translation_request()` Line 60

### **Translation Service:**
- ✅ **SUBSCRIBES** to `translation_requests` channel
- ✅ **PUBLISHES** to `translation_results` channel
- **File:** `translation_service.py` Line 313, 341
- **Redis functions:** `subscribe_to_requests()` Line 148, `publish_translation_result()` Line 132

### **Feedback Service:**
- ✅ **SUBSCRIBES** to `translation_results` channel
- ✅ **NOTIFIES** observers (Observer Pattern, NOT Redis)
- **File:** `feedback_service.py` Line 106
- **Redis function:** `subscribe_to_results()` Line 158
- **Observer function:** `deliver_feedback()` Line 59

---

## 💡 TWO PATTERNS WORKING TOGETHER

### **Redis Pub/Sub Pattern (Service-to-Service)**
```
Text Ingestion → Redis → Translation Service
Translation Service → Redis → Feedback Service
```

### **Observer Pattern (Within Feedback Service)**
```
Redis → handle_result() → translation_subject.notify()
     → RealTimeFeedbackObserver.deliver_feedback()
     → pending_translations[user_id] = data
```

**Feedback Service receives via Redis Pub/Sub, then notifies observers via Observer Pattern!**

---

## 📍 SUMMARY: WHERE IS REDIS USED?

| Service | Uses Redis For | File Location | Line |
|---------|---------------|---------------|------|
| **Text Ingestion** | Publish requests | `text_ingestion_service.py` | 162 |
| **Translation** | Subscribe to requests | `translation_service.py` | 313 |
| **Translation** | Publish results | `translation_service.py` | 341 |
| **Translation** | Cache translations | `translation_service.py` | 323 |
| **Feedback** | Subscribe to results | `feedback_service.py` | 106 |

**All Redis code implementation: `shared/message_queue.py`** (361 lines)





