"""
Video Tools for ADK Pipeline.

Provides video combination and audio overlay capabilities.
"""

from pathlib import Path
from typing import Optional


def add_audio_to_video(
    video_path: str,
    audio_path: str,
    output_path: Optional[str] = None
) -> dict:
    """
    Add audio track to a video file.

    Args:
        video_path: Path to the input video
        audio_path: Path to the audio file
        output_path: Path for output (default: same dir as video with _narrated suffix)

    Returns:
        Dictionary with:
        - success: bool
        - output_path: path to the output video (if success)
        - error: error message (if failed)
    """
    try:
        from moviepy import VideoFileClip, AudioFileClip

        video_path = Path(video_path)
        audio_path = Path(audio_path)

        if not video_path.exists():
            return {"success": False, "error": f"Video bulunamadi: {video_path}"}
        if not audio_path.exists():
            return {"success": False, "error": f"Ses dosyasi bulunamadi: {audio_path}"}

        # Default output path
        if output_path is None:
            output_path = video_path.parent / f"{video_path.stem}_narrated.mp4"
        else:
            output_path = Path(output_path)

        # Load video and audio
        video = VideoFileClip(str(video_path))
        audio = AudioFileClip(str(audio_path))

        # Handle duration mismatch
        if audio.duration > video.duration:
            # EXTEND video by freezing last frame to match audio
            # Get the last frame as a still image
            from moviepy import ImageClip, concatenate_videoclips

            freeze_duration = audio.duration - video.duration
            last_frame = video.get_frame(video.duration - 0.01)  # Get last frame

            # Create a freeze frame clip
            freeze_clip = ImageClip(last_frame, duration=freeze_duration)
            freeze_clip = freeze_clip.with_fps(video.fps)

            # Concatenate video with freeze frame
            video = concatenate_videoclips([video, freeze_clip])
        elif video.duration > audio.duration:
            # Audio shorter than video - that's fine, just use as-is
            pass

        # Add audio to video
        video_with_audio = video.with_audio(audio)

        # Write output
        video_with_audio.write_videofile(
            str(output_path),
            codec="libx264",
            audio_codec="aac",
            logger=None  # Suppress output
        )

        # Cleanup
        video.close()
        audio.close()

        return {
            "success": True,
            "output_path": str(output_path)
        }

    except ImportError:
        return {
            "success": False,
            "error": "moviepy yuklu degil. 'pip install moviepy' calistirin."
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Video isleme hatasi: {str(e)}"
        }


def combine_videos(
    video_paths: list[str],
    output_path: str,
    transition_duration: float = 0.5
) -> dict:
    """
    Combine multiple video clips with fade transitions.

    Args:
        video_paths: List of paths to video files
        output_path: Path for the combined output
        transition_duration: Duration of fade transitions in seconds

    Returns:
        Dictionary with:
        - success: bool
        - output_path: path to combined video (if success)
        - total_duration: total video duration (if success)
        - error: error message (if failed)
    """
    if not video_paths:
        return {"success": False, "error": "Video listesi bos"}

    try:
        from moviepy import VideoFileClip, concatenate_videoclips
        from moviepy.video.fx import FadeIn, FadeOut

        clips = []
        for i, path in enumerate(video_paths):
            path = Path(path)
            if not path.exists():
                return {"success": False, "error": f"Video bulunamadi: {path}"}

            clip = VideoFileClip(str(path))

            # Add transitions (except for first and last)
            effects = []
            if i > 0:
                effects.append(FadeIn(transition_duration))
            if i < len(video_paths) - 1:
                effects.append(FadeOut(transition_duration))

            if effects:
                clip = clip.with_effects(effects)

            clips.append(clip)

        # Concatenate clips
        final = concatenate_videoclips(clips, method="compose")

        # Write output
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        final.write_videofile(
            str(output_path),
            codec="libx264",
            audio_codec="aac",
            logger=None
        )

        total_duration = final.duration

        # Cleanup
        for clip in clips:
            clip.close()
        final.close()

        return {
            "success": True,
            "output_path": str(output_path),
            "total_duration": total_duration
        }

    except ImportError:
        return {
            "success": False,
            "error": "moviepy yuklu degil. 'pip install moviepy' calistirin."
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Video birlestirme hatasi: {str(e)}"
        }


def get_video_info(video_path: str) -> dict:
    """
    Get information about a video file.

    Args:
        video_path: Path to the video file

    Returns:
        Dictionary with video information
    """
    try:
        from moviepy import VideoFileClip

        video_path = Path(video_path)
        if not video_path.exists():
            return {"success": False, "error": f"Video bulunamadi: {video_path}"}

        clip = VideoFileClip(str(video_path))

        info = {
            "success": True,
            "path": str(video_path),
            "duration": clip.duration,
            "size": (clip.w, clip.h),
            "fps": clip.fps,
            "has_audio": clip.audio is not None
        }

        clip.close()
        return info

    except Exception as e:
        return {"success": False, "error": str(e)}
