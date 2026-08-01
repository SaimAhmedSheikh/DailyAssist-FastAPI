from pathlib import Path
import hashlib

CACHE_DIR = Path("cache/tts")

CACHE_DIR.mkdir(parents=True, exist_ok=True)


class SpeechCache:

    @staticmethod
    def cache_key(
        text: str,
        language: str,
        voice: str,
    ) -> str:

        value = f"{language}:{voice}:{text}"

        return hashlib.sha256(
            value.encode("utf-8")
        ).hexdigest()

    @classmethod
    def get_path(
        cls,
        text: str,
        language: str,
        voice: str,
    ) -> Path:

        key = cls.cache_key(
            text,
            language,
            voice,
        )

        return CACHE_DIR / f"{key}.mp3"

    @classmethod
    def exists(
        cls,
        text: str,
        language: str,
        voice: str,
    ) -> bool:

        return cls.get_path(
            text,
            language,
            voice,
        ).exists()

    @classmethod
    def load(
        cls,
        text: str,
        language: str,
        voice: str,
    ) -> bytes:

        path = cls.get_path(
            text,
            language,
            voice,
        )

        return path.read_bytes()

    @classmethod
    def save(
        cls,
        text: str,
        language: str,
        voice: str,
        audio: bytes,
    ):

        path = cls.get_path(
            text,
            language,
            voice,
        )

        path.write_bytes(audio)