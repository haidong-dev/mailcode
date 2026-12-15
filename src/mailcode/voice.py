"""Optional zero-dependency voice-memo transcription hook for MailCode."""

from __future__ import annotations

import logging
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

log = logging.getLogger("mailcode.voice")

AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".ogg", ".opus", ".flac", ".aac", ".webm"}


def is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTS


def _auto_detect_whisper_cmd(audio_path: Path, out_dir: Path) -> Optional[List[str]]:
    """Detect common local Whisper CLIs without requiring any Python dependencies."""
    if shutil.which("whisper-cli"):
        return ["whisper-cli", "-f", str(audio_path), "--no-timestamps"]
    if shutil.which("mlx_whisper"):
        return ["mlx_whisper", str(audio_path), "--output-dir", str(out_dir), "--output-format", "txt"]
    if shutil.which("whisper"):
        return ["whisper", str(audio_path), "--output_dir", str(out_dir), "--output_format", "txt"]
    return None


def transcribe_audio_file(hook_cmd: str, audio_path: Path, timeout: int = 180) -> Optional[str]:
    """
    Transcribe an audio attachment using either:
      - `hook_cmd == "auto"`: auto-detect local `whisper-cli`, `mlx_whisper`, or `whisper`.
      - Custom shell command receiving `{file}` placeholder or file path as $1, printing text to stdout.
    Returns stripped transcript text or None on failure/disabled.
    """
    cmd_str = (hook_cmd or "").strip()
    if not cmd_str or not audio_path.is_file():
        return None

    try:
        if cmd_str.lower() == "auto":
            with tempfile.TemporaryDirectory(prefix="mailcode-voice-") as tmp:
                out_dir = Path(tmp)
                argv = _auto_detect_whisper_cmd(audio_path, out_dir)
                if not argv:
                    log.debug("voice_transcribe_hook=auto but no local whisper CLI found on PATH")
                    return None
                proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
                if proc.returncode != 0:
                    log.warning("Auto whisper failed for %s: %s", audio_path.name, (proc.stderr or "")[:200])
                    return None
                txt_file = out_dir / f"{audio_path.stem}.txt"
                if txt_file.is_file():
                    text = txt_file.read_text(encoding="utf-8", errors="replace").strip()
                    if text:
                        return text
                return (proc.stdout or "").strip() or None

        if "{file}" in cmd_str:
            rendered = cmd_str.replace("{file}", shlex.quote(str(audio_path)))
            proc = subprocess.run(rendered, shell=True, capture_output=True, text=True, timeout=timeout)
        else:
            argv = shlex.split(cmd_str) + [str(audio_path)]
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)

        if proc.returncode != 0:
            log.warning(
                "voice_transcribe_hook failed (exit %d) for %s: %s",
                proc.returncode,
                audio_path.name,
                (proc.stderr or proc.stdout).strip()[:250],
            )
            return None
        return (proc.stdout or "").strip() or None
    except Exception as exc:
        log.warning("voice_transcribe_hook exception for %s: %s", audio_path.name, exc)
        return None


def transcribe_attachments(
    hook_cmd: str, attachments: List[Path]
) -> List[Tuple[Path, str]]:
    """Transcribe all audio attachments when hook_cmd is enabled. Returns [(path, transcript)]."""
    if not (hook_cmd or "").strip():
        return []
    results: List[Tuple[Path, str]] = []
    for fpath in attachments:
        if is_audio_file(fpath):
            text = transcribe_audio_file(hook_cmd, fpath)
            if text:
                results.append((fpath, text))
    return results
