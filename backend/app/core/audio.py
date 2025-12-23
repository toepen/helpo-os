from __future__ import annotations

from openai import AsyncOpenAI

from app.core.config import settings


_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


async def transcribe_audio(audio_bytes: bytes, *, language: str = "de", filename: str = "voice_note.ogg") -> str:
    """
    Transcribe audio bytes using OpenAI Whisper.
    """
    client = _get_client()
    transcript = await client.audio.transcriptions.create(
        model="whisper-1",
        file=(filename, audio_bytes),
        language=language,
    )
    return transcript.text or ""


async def generate_voice_reply(
    text: str,
    *,
    voice: str = "alloy",
    model: str = "tts-1",
    response_format: str = "mp3",
) -> bytes:
    """
    Convert text to speech using OpenAI TTS.
    """
    client = _get_client()
    response = await client.audio.speech.create(
        model=model,
        voice=voice,
        input=text,
        response_format=response_format,
    )
    return response.content
