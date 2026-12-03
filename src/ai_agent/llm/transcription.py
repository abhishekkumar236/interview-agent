from abc import ABC, abstractmethod


class Transcriber(ABC):
    """Turns recorded speech into text."""

    @abstractmethod
    async def transcribe(self, wav_audio: bytes, context: str = "") -> str:
        """
        WAV bytes in, the words spoken out. "" when there is no speech
        (silence, noise), so the caller can tell the user we heard nothing.
        `context` (e.g. the question being answered) helps spell names and terms;
        "Kestrel Foods" in the question keeps it from becoming "Castral Foods".
        """
