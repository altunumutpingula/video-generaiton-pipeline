"""
TTS Tools for ADK Pipeline.

Provides Turkish text-to-speech using Gemini TTS API.
"""

import os
import wave
from pathlib import Path

from google import genai
from google.genai import types


def generate_turkish_audio(
    text: str,
    output_path: str,
    voice_name: str = "Orus"
) -> dict:
    """
    Generate Turkish TTS audio using Gemini.

    Args:
        text: Turkish text to convert to speech
        output_path: Path to save the audio file (.wav)
        voice_name: Voice to use (default: Orus for Turkish)

    Returns:
        Dictionary with:
        - success: bool
        - audio_path: path to generated audio (if success)
        - duration: audio duration in seconds (if success)
        - error: error message (if failed)
    """
    # Get API key
    api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return {
            "success": False,
            "error": "GOOGLE_API_KEY veya GEMINI_API_KEY bulunamadi"
        }

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-2.5-pro-preview-tts",
            contents=text,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name
                        )
                    )
                ),
            )
        )

        # Extract audio data
        audio_data = response.candidates[0].content.parts[0].inline_data.data

        # Ensure output directory exists
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Write audio file
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(audio_data)

        # Calculate duration
        duration = len(audio_data) / (24000 * 2)  # samples / (sample_rate * bytes_per_sample)

        return {
            "success": True,
            "audio_path": str(output_path),
            "duration": duration
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"TTS hatasi: {str(e)}"
        }


def estimate_speech_duration(text: str, words_per_minute: int = 150) -> float:
    """
    Estimate speech duration for Turkish text.

    Args:
        text: The text to estimate duration for
        words_per_minute: Speaking speed (default 150 for Turkish)

    Returns:
        Estimated duration in seconds
    """
    word_count = len(text.split())
    return (word_count / words_per_minute) * 60


def concatenate_audio_files(audio_paths: list[str], output_path: str) -> dict:
    """
    Concatenate multiple WAV audio files into one.

    Args:
        audio_paths: List of paths to WAV files
        output_path: Path for the combined output

    Returns:
        Dictionary with:
        - success: bool
        - audio_path: path to combined audio
        - duration: total duration in seconds
        - error: error message (if failed)
    """
    try:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Read all audio data
        all_frames = []
        sample_rate = 24000
        sample_width = 2
        channels = 1

        for path in audio_paths:
            path = Path(path)
            if not path.exists():
                return {"success": False, "error": f"Audio bulunamadi: {path}"}

            with wave.open(str(path), "rb") as wf:
                # Use first file's parameters
                if not all_frames:
                    sample_rate = wf.getframerate()
                    sample_width = wf.getsampwidth()
                    channels = wf.getnchannels()
                all_frames.append(wf.readframes(wf.getnframes()))

        # Write combined audio
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(sample_width)
            wf.setframerate(sample_rate)
            for frames in all_frames:
                wf.writeframes(frames)

        # Calculate total duration
        total_bytes = sum(len(f) for f in all_frames)
        duration = total_bytes / (sample_rate * sample_width * channels)

        return {
            "success": True,
            "audio_path": str(output_path),
            "duration": duration
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"Audio birlestirme hatasi: {str(e)}"
        }
