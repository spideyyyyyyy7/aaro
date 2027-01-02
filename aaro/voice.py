"""Tamil-first speech-to-text engine (long natural pause tolerance; TTS off by default)."""

from __future__ import annotations

import queue
import threading

try:
    import speech_recognition as sr

    HAS_STT = True
except ImportError:
    sr = None
    HAS_STT = False

try:
    import pyttsx3

    HAS_TTS = True
except ImportError:
    pyttsx3 = None
    HAS_TTS = False

try:
    import pyaudio

    HAS_PYAUDIO = True
except ImportError:
    pyaudio = None
    HAS_PYAUDIO = False


class VoiceEngine:
    def __init__(self, language: str = "ta-IN", tts_enabled: bool = False) -> None:
        self.language = language
        self.tts_enabled = tts_enabled
        self.recognizer = sr.Recognizer() if HAS_STT else None
        if self.recognizer is not None:
            # Natural pause tolerance so Tamil sentences do not cut off mid-thought
            self.recognizer.operation_timeout = 15
            self.recognizer.pause_threshold = 1.6
            self.recognizer.non_speaking_duration = 0.8
            self.recognizer.phrase_threshold = 0.25
            self.recognizer.dynamic_energy_threshold = True
        self._tts_queue: queue.Queue[str] = queue.Queue()
        self._tts_worker: threading.Thread | None = None
        self._tts_lock = threading.Lock()

    @property
    def stt_available(self) -> bool:
        return HAS_STT and self.recognizer is not None and HAS_PYAUDIO

    @property
    def tts_available(self) -> bool:
        return HAS_TTS

    def set_language(self, language: str) -> None:
        if language:
            self.language = language.strip()

    def set_tts_enabled(self, enabled: bool) -> None:
        self.tts_enabled = bool(enabled)

    def set_pause_threshold(self, seconds: float) -> None:
        if self.recognizer is not None:
            val = max(0.6, min(4.0, float(seconds)))
            self.recognizer.pause_threshold = val
            self.recognizer.non_speaking_duration = min(val * 0.55, 1.2)

    def listen_once(
        self, timeout: float = 10.0, phrase_time_limit: float = 25.0
    ) -> tuple[str | None, str | None]:
        if not HAS_STT or sr is None or self.recognizer is None:
            return None, "Install SpeechRecognition + PyAudio for microphone input."
        if not HAS_PYAUDIO:
            return None, "PyAudio is not installed (optional voice input)."
        try:
            with sr.Microphone() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.35)
                audio = self.recognizer.listen(
                    source, timeout=timeout, phrase_time_limit=phrase_time_limit
                )
            text = self.recognizer.recognize_google(audio, language=self.language)
            return text, None
        except sr.WaitTimeoutError:
            return None, "No speech detected."
        except sr.UnknownValueError:
            return None, "Could not understand speech."
        except Exception as exc:
            return None, f"Mic error: {exc}"

    def _ensure_tts_worker(self) -> None:
        with self._tts_lock:
            if self._tts_worker is not None and self._tts_worker.is_alive():
                return
            self._tts_worker = threading.Thread(target=self._tts_loop, daemon=True)
            self._tts_worker.start()

    def _tts_loop(self) -> None:
        while True:
            text = self._tts_queue.get()
            if not text:
                self._tts_queue.task_done()
                continue
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", 182)
                engine.say(text[:350])
                engine.runAndWait()
                engine.stop()
            except Exception:
                pass
            finally:
                self._tts_queue.task_done()

    def speak(self, text: str) -> None:
        if not self.tts_enabled or not self.tts_available or not text:
            return
        msg = str(text).strip()
        if not msg:
            return
        while not self._tts_queue.empty():
            try:
                self._tts_queue.get_nowait()
                self._tts_queue.task_done()
            except queue.Empty:
                break
        self._ensure_tts_worker()
        self._tts_queue.put(msg)
