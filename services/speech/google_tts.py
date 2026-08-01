import os

from google.cloud import texttospeech
import json
from services.speech.cache import SpeechCache
from google.oauth2 import service_account
    
# gcp_json_str = os.environ.get("FIREBASE_CREDENTIALS_JSON")

# if gcp_json_str:
#     # 2. Parse the string into a Python dictionary
#     credentials_info = json.loads(gcp_json_str)
    
#     # 3. Create an explicit credentials object
#     gcp_credentials = service_account.Credentials.from_service_account_info(credentials_info)
# else:
#     # Fallback for local development (looks for local file path)
#     gcp_credentials = None

# client = texttospeech.TextToSpeechClient(credentials=gcp_credentials)

client = texttospeech.TextToSpeechClient()


def synthesize(text: str, language_code: str = "en-US", voice_name: str = "en-US-Neural2-F") -> bytes:
    if SpeechCache.exists(text, language_code, voice_name):
        return SpeechCache.load(
            text,
            language_code,
            voice_name,
        )

    input_text = texttospeech.SynthesisInput(text=text)

    voice = texttospeech.VoiceSelectionParams(
        language_code=language_code,
        name=voice_name
    )

    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.MP3
    )

    response = client.synthesize_speech(
        input=input_text,
        voice=voice,
        audio_config=audio_config
    )

    SpeechCache.save(text, language_code, voice_name, response.audio_content)

    return response.audio_content