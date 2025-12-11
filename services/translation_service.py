"""
Translation Service
Uses pre-trained translation models (MarianMT from Hugging Face)
Processes translation requests from the message queue
"""
import sys
import os
# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging
import threading
import time
from typing import Dict, Any, Optional
from transformers import MarianMTModel, MarianTokenizer
import torch

from config import config
from shared.message_queue import message_queue
from shared.database import db
from shared.observer_pattern import translation_subject
from shared.circuit_breaker import translation_service_breaker
from shared.ambassador import translation_ambassador, AmbassadorException

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TranslationEngine:
    """
    TRANSLATION ENGINE - The AI brain that translates text
    Uses MarianMT neural translation models from Hugging Face
    These are pre-trained transformer models (like GPT but for translation)
    Supports multiple language pairs: en-de, en-fr, en-es, etc.
    """
    
    def __init__(self):
        """Initialize the translation engine"""
        # Dictionary to store loaded models (so we don't reload them each time)
        self.models: Dict[str, MarianMTModel] = {}  # Key: "en-de", Value: loaded model
        self.tokenizers: Dict[str, MarianTokenizer] = {}  # Tokenizers convert text to numbers
        
        # Check if GPU available (cuda) or use CPU
        # GPU is much faster but we use CPU since most students don't have GPU
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Translation engine using device: {self.device}")
    
    def _get_model_name(self, source_lang: str, target_lang: str) -> str:
        """
        Get the appropriate MarianMT model name for language pair.
        
        Args:
            source_lang: Source language code
            target_lang: Target language code
            
        Returns:
            Model name
        """
        # Map of language pairs to MarianMT models
        model_map = {
            ('en', 'de'): 'Helsinki-NLP/opus-mt-en-de',
            ('en', 'fr'): 'Helsinki-NLP/opus-mt-en-fr',
            ('en', 'es'): 'Helsinki-NLP/opus-mt-en-es',
            ('en', 'it'): 'Helsinki-NLP/opus-mt-en-it',
            ('en', 'pt'): 'Helsinki-NLP/opus-mt-en-pt',
            ('en', 'ru'): 'Helsinki-NLP/opus-mt-en-ru',
            ('en', 'zh'): 'Helsinki-NLP/opus-mt-en-zh',
            ('en', 'ja'): 'Helsinki-NLP/opus-mt-en-jap',
            ('de', 'en'): 'Helsinki-NLP/opus-mt-de-en',
            ('fr', 'en'): 'Helsinki-NLP/opus-mt-fr-en',
            ('es', 'en'): 'Helsinki-NLP/opus-mt-es-en',
            ('it', 'en'): 'Helsinki-NLP/opus-mt-it-en',
        }
        
        return model_map.get((source_lang, target_lang), 'Helsinki-NLP/opus-mt-en-de')
    
    def load_model(self, source_lang: str, target_lang: str) -> bool:
        """
        Load AI translation model from Hugging Face
        FIRST TIME: Downloads ~300MB model from internet (takes 30-60 seconds)
        AFTER THAT: Loads from cache (~2 seconds)
        
        Args:
            source_lang: Source language code (e.g., "en" for English)
            target_lang: Target language code (e.g., "de" for German)
            
        Returns:
            True if loaded successfully, False if failed
        """
        model_key = f"{source_lang}-{target_lang}"  # "en-de"
        
        # Check if already loaded (don't load twice)
        if model_key in self.models:
            logger.debug(f"Model {model_key} already loaded")
            return True
        
        try:
            # Get the Hugging Face model name (e.g., "Helsinki-NLP/opus-mt-en-de")
            model_name = self._get_model_name(source_lang, target_lang)
            logger.info(f"Loading model: {model_name}")
            
            # Download/load the tokenizer (converts words to numbers)
            tokenizer = MarianTokenizer.from_pretrained(model_name)
            
            # Download/load the actual neural network model
            model = MarianMTModel.from_pretrained(model_name)
            
            # Move model to GPU or CPU
            model.to(self.device)
            
            # Set to evaluation mode (not training mode)
            model.eval()
            
            # Store in memory for future use
            self.tokenizers[model_key] = tokenizer
            self.models[model_key] = model
            
            logger.info(f"Model {model_key} loaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load model {model_key}: {str(e)}")
            return False
    
    def translate(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        use_external_api: bool = False
    ) -> Optional[str]:
        """
        MAIN TRANSLATION METHOD - Translates text using AI
        
        STRATEGY:
        1. Try local MarianMT model first (free, private, offline)
        2. If fails, fallback to Google Translate API (costs money, needs internet)
        
        Uses Circuit Breaker pattern: if local model fails 5 times in a row,
        it stops trying for 60 seconds to avoid wasting time
        
        Args:
            text: Text to translate ("Hello, how are you?")
            source_lang: Source language ("en")
            target_lang: Target language ("de")
            use_external_api: If True, use Google Translate as backup
            
        Returns:
            Translated text ("Hallo, wie geht es dir?") or None if fails
        """
        # STEP 1: Try local AI model first (Circuit Breaker Pattern)
        try:
            result = translation_service_breaker.call(
                self._translate_local,  # Call our local translation method
                text,
                source_lang,
                target_lang
            )
            
            if result:
                return result  # Success! Return translation
                
        except Exception as e:
            logger.warning(f"Local translation failed: {str(e)}")
        
        # STEP 2: Fallback to external API (Ambassador Pattern)
        # Only if we have Google Translate API key configured
        if use_external_api and config.GOOGLE_TRANSLATE_API_KEY:
            try:
                logger.info("Attempting external API translation")
                # Use ambassador (wrapper) to call Google Translate API
                result = translation_ambassador.translate(text, source_lang, target_lang)
                return result.get('translated_text')
                
            except AmbassadorException as e:
                logger.error(f"External API translation failed: {str(e)}")
        
        # Both failed - return None
        return None
    
    def _translate_local(
        self,
        text: str,
        source_lang: str,
        target_lang: str
    ) -> Optional[str]:
        """
        Translate using local MarianMT AI model (the actual neural network translation)
        
        HOW IT WORKS:
        1. Convert text to numbers (tokenization)
        2. Feed numbers into neural network
        3. Neural network outputs numbers
        4. Convert numbers back to text
        
        This is what makes your project "AI-powered"!
        
        Args:
            text: Text to translate ("Hello")
            source_lang: Source language ("en")
            target_lang: Target language ("de")
            
        Returns:
            Translated text ("Hallo") or None if fails
        """
        model_key = f"{source_lang}-{target_lang}"
        
        # Load model if not already in memory
        if model_key not in self.models:
            if not self.load_model(source_lang, target_lang):
                raise Exception(f"Failed to load model for {model_key}")
        
        # Get the tokenizer and model from memory
        tokenizer = self.tokenizers[model_key]
        model = self.models[model_key]
        
        try:
            # STEP 1: Tokenization - Convert text to numbers (tokens)
            # "Hello" -> [101, 2002, 103] (example numbers)
            inputs = tokenizer(text, return_tensors="pt", padding=True, truncation=True)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            # STEP 2: Neural network translation - Feed tokens through transformer model
            # This is where the AI magic happens! The model learned patterns from millions of sentence pairs
            with torch.no_grad():  # Don't calculate gradients (we're not training)
                translated = model.generate(**inputs)
            
            # STEP 3: Decode - Convert numbers back to text
            # [201, 202, 203] -> "Hallo" (example)
            translated_text = tokenizer.decode(translated[0], skip_special_tokens=True)
            
            logger.debug(f"Translated: {text[:50]}... -> {translated_text[:50]}...")
            return translated_text
            
        except Exception as e:
            logger.error(f"Translation error: {str(e)}")
            raise


class TranslationWorker:
    """
    Worker that processes translation requests from the message queue.
    """
    
    def __init__(self):
        self.engine = TranslationEngine()
        self.running = False
        self.worker_thread: Optional[threading.Thread] = None
    
    def start(self):
        """Start the translation worker"""
        self.running = True
        self.worker_thread = threading.Thread(target=self._process_requests)
        self.worker_thread.daemon = True
        self.worker_thread.start()
        logger.info("Translation worker started")
    
    def stop(self):
        """Stop the translation worker"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)
        logger.info("Translation worker stopped")
    
    def _process_requests(self):
        """
        MAIN WORKER LOOP - Listens to Redis queue and processes translation requests
        This runs in a background thread continuously
        Waits for messages from Text Ingestion Service (Terminal 1)
        """
        logger.info("Worker thread started, listening for translation requests")
        
        def handle_translation_request(data: Dict[str, Any]):
            """
            Handle a single translation request from Redis queue
            This function is called every time a message arrives
            """
            logger.info(f"Received message data: {data}")
            
            # Extract data from the message
            translation_id = data.get('translation_id')  # "abc123"
            text = data.get('text')  # "Hello, how are you?"
            source_lang = data.get('source_language')  # "en"
            target_lang = data.get('target_language')  # "de"
            user_id = data.get('user_id')  # "demo_user"
            metadata = data.get('metadata', {})
            
            logger.info(f"Processing translation request {translation_id}")
            
            try:
                # STEP 1: Update status in MongoDB to 'processing'
                db.update_translation_status(translation_id, 'processing')
                
                # STEP 2: Perform actual AI translation (this is the slow part: 1-5 seconds)
                translated_text = self.engine.translate(
                    text=text,
                    source_lang=source_lang,
                    target_lang=target_lang,
                    use_external_api=True  # Use Google Translate as backup if local model fails
                )
                
                if not translated_text:
                    raise Exception("Translation returned empty result")
                
                # STEP 3: Save result to MongoDB (so Text Ingestion Service can retrieve it)
                db.save_translation(
                    translation_id=translation_id,
                    original_text=text,
                    translated_text=translated_text,  # "Hallo, wie geht es dir?"
                    source_language=source_lang,
                    target_language=target_lang,
                    user_id=user_id,
                    metadata=metadata
                )
                
                # STEP 4: Cache in Redis (next time same text = instant result)
                message_queue.cache_translation(
                    text=text,
                    source_lang=source_lang,
                    target_lang=target_lang,
                    translated_text=translated_text
                )
                
                # STEP 5: Notify observers - Observer Pattern
                # This tells Feedback Service (Terminal 3) that translation is done
                translation_data = {
                    'translation_id': translation_id,
                    'original_text': text,
                    'translated_text': translated_text,
                    'source_language': source_lang,
                    'target_language': target_lang,
                    'user_id': user_id,
                    'metadata': metadata
                }
                translation_subject.translation_completed(translation_data)
                
                # STEP 6: Publish result back to Redis queue
                # Feedback Service listens to this channel
                message_queue.publish_translation_result(
                    translation_id=translation_id,
                    original_text=text,
                    translated_text=translated_text,
                    source_lang=source_lang,
                    target_lang=target_lang,
                    user_id=user_id,
                    metadata=metadata
                )
                
                logger.info(f"Translation {translation_id} completed successfully")
                
            except Exception as e:
                # Translation failed - save error to database
                error_msg = str(e)
                logger.error(f"Translation {translation_id} failed: {error_msg}")
                db.update_translation_status(translation_id, 'failed', error_msg)
        
        # Subscribe to Redis channel "translation_requests"
        # This blocks and waits for messages forever
        try:
            message_queue.subscribe_to_requests(handle_translation_request)
        except Exception as e:
            logger.error(f"Worker thread error: {str(e)}")
            time.sleep(5)  # Wait before attempting to reconnect


def main():
    """Main entry point for the translation service"""
    logger.info("Starting Translation Service")
    
    # Create and start translation worker
    worker = TranslationWorker()
    worker.start()
    
    try:
        # Keep the service running
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down Translation Service")
        worker.stop()


if __name__ == '__main__':
    main()

