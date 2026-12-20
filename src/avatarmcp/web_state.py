"""Shared live state for the web UI.

The MCP tools behind the Emotion/Animation/Audio/Control pages only forward commands over
OSC (to VRChat/Unity) and keep no state. This module remembers what the web pages set, so
they can poll it back, and the browser Avatar page renders it: expressions, animation clips,
manual bone rotations and text-to-speech all show up on the 3D avatar.

Everything here is plain Python (no FastAPI), which keeps it easy to test.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any

# --- Emotion -------------------------------------------------------------------------------

EMOTION_KEYS = ("joy", "sorrow", "angry", "surprised", "disgust", "fear")
EXPRESSION_KEYS = (
    *EMOTION_KEYS,
    "blink",
    "blink_l",
    "blink_r",
    "look_up",
    "look_down",
    "look_left",
    "look_right",
    "mouth_a",
    "mouth_i",
    "mouth_u",
    "mouth_e",
    "mouth_o",
)


@dataclass
class EmotionState:
    dominant: str = "neutral"
    intensity: float = 0.0
    expressions: dict[str, float] = field(default_factory=lambda: dict.fromkeys(EXPRESSION_KEYS, 0.0))
    auto_blink: bool = True
    auto_eye_movement: bool = True
    voice_reactive: bool = False

    def recompute_dominant(self) -> None:
        best = max(EMOTION_KEYS, key=lambda k: self.expressions.get(k, 0.0))
        value = self.expressions.get(best, 0.0)
        self.dominant, self.intensity = (best, value) if value > 0.05 else ("neutral", 0.0)


# --- Animation ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Clip:
    name: str
    duration_sec: float
    loop: bool
    category: str
    tags: tuple[str, ...]


# Clips the browser Avatar page knows how to perform (procedurally, no animation files needed).
CLIPS: tuple[Clip, ...] = (
    Clip("Idle_Breathe", 3.0, True, "Idle", ("idle", "ambient")),
    Clip("Idle_LookAround", 5.5, True, "Idle", ("idle", "ambient")),
    Clip("Wave_Friendly", 2.1, False, "Greet", ("gesture", "social")),
    Clip("Bow_Formal", 2.8, False, "Greet", ("gesture", "social")),
    Clip("Nod_Yes", 1.6, False, "Greet", ("gesture", "social")),
    Clip("Dance_BeatSync", 8.0, True, "Dance", ("dance", "social")),
    Clip("Dance_Sway", 4.0, True, "Dance", ("dance", "ambient")),
    Clip("Think_HeadTilt", 3.2, False, "Emote", ("emote",)),
    Clip("Victory_Pose", 2.0, False, "Emote", ("emote", "social")),
    Clip("Shake_No", 1.6, False, "Emote", ("emote",)),
    Clip("Point_Forward", 1.5, False, "Gesture", ("gesture",)),
    Clip("Clap_Enthusiastic", 2.5, True, "Gesture", ("gesture", "social")),
    Clip("Walk_Cycle", 1.0, True, "Locomotion", ("loco",)),
    Clip("Run_Cycle", 0.7, True, "Locomotion", ("loco",)),
    Clip("T_Pose", 1.0, True, "Pose", ("pose",)),
    Clip("A_Pose", 1.0, True, "Pose", ("pose",)),
)
_CLIPS_BY_KEY = {re.sub(r"[^a-z0-9]", "", c.name.lower()): c for c in CLIPS}
# Names the Control Center's pose buttons send.
_ALIASES = {
    "tpose": "T_Pose",
    "apose": "A_Pose",
    "wave": "Wave_Friendly",
    "point": "Point_Forward",
    "bow": "Bow_Formal",
    "danceidle": "Dance_Sway",
    "dance": "Dance_Sway",
    "victory": "Victory_Pose",
    "thinking": "Think_HeadTilt",
    "think": "Think_HeadTilt",
    "idle": "Idle_Breathe",
    "nod": "Nod_Yes",
    "clap": "Clap_Enthusiastic",
    "walk": "Walk_Cycle",
    "run": "Run_Cycle",
}


def resolve_clip(name: str | None) -> Clip | None:
    """Find a clip by exact name, loose spelling ("Dance Idle", "t-pose") or alias."""
    if not name:
        return None
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    if key in _CLIPS_BY_KEY:
        return _CLIPS_BY_KEY[key]
    alias = _ALIASES.get(key)
    return _CLIPS_BY_KEY[re.sub(r"[^a-z0-9]", "", alias.lower())] if alias else None


@dataclass
class Playback:
    current_clip: str | None = None
    playing: bool = False
    speed: float = 1.0
    loop: bool = False
    started_at: float = 0.0  # time.monotonic() when the current play started
    paused_progress: float = 0.0
    play_id: int = 0  # bumped on every play, so clients can tell a restart from "still playing"


# --- Audio ----------------------------------------------------------------------------------


@dataclass
class AudioState:
    mic_active: bool = False
    mic_volume: float = 0.0
    tts_active: bool = False
    tts_voice: str = "Nova"
    tts_speed: float = 1.0
    tts_pitch: float = 1.0
    spatial_audio: bool = True
    voice_changer: bool = False
    voice_changer_preset: str = "Bypass"
    output_device: str = "Default"
    ambient_volume: float = 0.0


def _clamp01(v: Any) -> float:
    return max(0.0, min(1.0, float(v)))


class WebState:
    """All mutable web-UI state, guarded by one lock (requests run on several threads)."""

    def __init__(self, clock: Any = time.monotonic):
        self._clock = clock
        self._lock = threading.RLock()
        self.emotion = EmotionState()
        self.playback = Playback()
        self.audio = AudioState()
        self.bone_overrides: dict[str, dict[str, float]] = {}
        self.speech: dict[str, Any] | None = None
        self._speech_until = 0.0
        self._speech_seq = 0
        self.viewer_report: dict[str, Any] | None = None
        self.viewer_report_at: float | None = None

    # ---- emotion ----
    def emotion_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return asdict(self.emotion)

    def reset_emotion(self) -> None:
        with self._lock:
            flags = (self.emotion.auto_blink, self.emotion.auto_eye_movement, self.emotion.voice_reactive)
            self.emotion = EmotionState(auto_blink=flags[0], auto_eye_movement=flags[1], voice_reactive=flags[2])

    def set_expressions(self, values: dict[str, Any]) -> None:
        with self._lock:
            for key, val in values.items():
                if key in self.emotion.expressions:
                    self.emotion.expressions[key] = _clamp01(val)
            self.emotion.recompute_dominant()

    def apply_preset(self, preset: str) -> None:
        with self._lock:
            for key in self.emotion.expressions:
                if key in EMOTION_KEYS:
                    self.emotion.expressions[key] = 1.0 if key == preset else 0.0
            self.emotion.recompute_dominant()

    # ---- animation ----
    def _progress(self) -> float:
        pb = self.playback
        clip = resolve_clip(pb.current_clip)
        if not clip:
            return 0.0
        if not pb.playing:
            return pb.paused_progress
        raw = (self._clock() - pb.started_at) * pb.speed / clip.duration_sec
        if pb.loop:
            return raw % 1.0
        if raw >= 1.0:  # one-shot finished
            pb.playing = False
            pb.paused_progress = 1.0
            return 1.0
        return raw

    def playback_snapshot(self) -> dict[str, Any]:
        with self._lock:
            progress = self._progress()
            pb = self.playback
            return {
                "current_clip": pb.current_clip,
                "playing": pb.playing,
                "progress": round(progress, 4),
                "speed": pb.speed,
                "loop": pb.loop,
                "play_id": pb.play_id,
            }

    def play(self, name: str | None, loop: bool | None = None, speed: float | None = None) -> Clip | None:
        clip = resolve_clip(name)
        if clip is None:
            return None
        with self._lock:
            self.playback.current_clip = clip.name
            self.playback.playing = True
            self.playback.loop = clip.loop if loop is None else bool(loop)
            if speed:
                self.playback.speed = max(0.1, min(4.0, float(speed)))
            self.playback.started_at = self._clock()
            self.playback.paused_progress = 0.0
            self.playback.play_id += 1
        return clip

    def stop(self) -> None:
        with self._lock:
            self.playback.playing = False
            self.playback.paused_progress = 0.0

    def step(self, direction: int) -> Clip:
        with self._lock:
            names = [c.name for c in CLIPS]
            cur = self.playback.current_clip
            idx = names.index(cur) if cur in names else (-1 if direction > 0 else 0)
            clip = CLIPS[(idx + direction) % len(CLIPS)]
        self.play(clip.name)
        return clip

    def set_loop(self, loop: bool) -> None:
        with self._lock:
            self.playback.loop = bool(loop)

    def set_speed(self, speed: float) -> None:
        with self._lock:
            # Keep the current position when the speed changes.
            progress = self._progress()
            clip = resolve_clip(self.playback.current_clip)
            self.playback.speed = max(0.1, min(4.0, float(speed)))
            if clip and self.playback.playing:
                self.playback.started_at = self._clock() - progress * clip.duration_sec / self.playback.speed

    # ---- audio / speech ----
    def audio_snapshot(self) -> dict[str, Any]:
        with self._lock:
            self.audio.tts_active = self._clock() < self._speech_until
            return asdict(self.audio)

    def patch_audio(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for key, val in updates.items():
                if not hasattr(self.audio, key) or key == "tts_active":
                    continue
                current = getattr(self.audio, key)
                if isinstance(current, bool):
                    setattr(self.audio, key, bool(val))
                elif isinstance(current, float):
                    setattr(self.audio, key, float(val))
                else:
                    setattr(self.audio, key, str(val))
        return self.audio_snapshot()

    def say(self, text: str) -> dict[str, Any]:
        with self._lock:
            self._speech_seq += 1
            speed = self.audio.tts_speed or 1.0
            self.speech = {
                "id": self._speech_seq,
                "text": text,
                "voice": self.audio.tts_voice,
                "rate": speed,
                "pitch": self.audio.tts_pitch,
            }
            # Rough speaking-time estimate so the Audio page can show "speaking".
            self._speech_until = self._clock() + max(1.0, 0.065 * len(text) / speed)
            return dict(self.speech)

    # ---- manual bones ----
    def set_bones(self, bones: dict[str, Any]) -> None:
        with self._lock:
            cleaned = {}
            for bone, rot in (bones or {}).items():
                if isinstance(rot, dict):
                    cleaned[str(bone)] = {ax: float(rot.get(ax, 0.0)) for ax in ("x", "y", "z")}
            self.bone_overrides = {b: r for b, r in cleaned.items() if any(abs(v) > 1e-6 for v in r.values())}

    # ---- what the Avatar page renders ----
    def live_snapshot(self) -> dict[str, Any]:
        with self._lock:
            pb = self.playback_snapshot()
            clip = resolve_clip(pb["current_clip"])
            return {
                "emotion": self.emotion_snapshot(),
                "playback": {**pb, "duration_sec": clip.duration_sec if clip else 0.0},
                "bones": {b: dict(r) for b, r in self.bone_overrides.items()},
                "speech": dict(self.speech) if self.speech else None,
            }

    # ---- visualizer (reported by the Avatar page) ----
    def report_viewer(self, report: dict[str, Any]) -> None:
        with self._lock:
            self.viewer_report = report
            self.viewer_report_at = time.time()

    # ---- MCP tool calls from the pages ----
    def apply_tool_call(self, tool: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, bool]:
        """Update state for a page's tool call.

        Returns (arguments to forward to the MCP tool, web-only result or None, applied).
        A web-only result means the operation exists only here and must not be forwarded.
        ``applied`` says whether the call changed what the browser Avatar page renders.
        """
        op = args.get("operation")
        forward = dict(args)
        applied = False
        if tool == "emotion_manager":
            if op == "apply_personality" and args.get("preset"):
                self.apply_preset(str(args["preset"]))
                applied = True
            elif op == "micro_expressions" and "key" in args:
                self.set_expressions({str(args["key"]): args.get("value", 0.0)})
                applied = True
            elif op == "state_machine":
                with self._lock:
                    for flag in ("auto_blink", "auto_eye_movement", "voice_reactive"):
                        if flag in args:
                            setattr(self.emotion, flag, bool(args[flag]))
                            applied = True
        elif tool == "animation_manager":
            if op == "play":
                requested = args.get("clip") or args.get("name") or args.get("animation_name")
                clip = self.play(requested, args.get("loop"), args.get("speed"))
                forward["name"] = clip.name if clip else requested
                applied = clip is not None
            elif op == "stop":
                self.stop()
                applied = True
            elif op in ("prev", "next"):
                clip = self.step(-1 if op == "prev" else 1)
                return forward, {"status": "success", "message": f"Playing '{clip.name}'", "clip": clip.name}, True
            elif op == "loop":
                self.set_loop(bool(args.get("loop")))
                return forward, {"status": "success", "message": "Loop updated", "loop": self.playback.loop}, True
            elif op == "speed":
                self.set_speed(float(args.get("speed", 1.0)))
                return forward, {"status": "success", "message": "Speed updated", "speed": self.playback.speed}, True
        elif tool == "audio_manager" and op == "singing_synthesize" and args.get("lyrics"):
            self.say(str(args["lyrics"]))
            applied = True
        elif tool == "unity_integration":
            if op == "set_expression" and isinstance(args.get("expressions"), dict):
                self.set_expressions(args["expressions"])
                applied = True
            elif op == "control_animation" and isinstance(args.get("bones"), dict):
                self.set_bones(args["bones"])
                applied = True
        return forward, None, applied


web_state = WebState()
