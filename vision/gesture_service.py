"""Riven El Hareketi (Air Gestures) Kalıcı Eşleştirme ve Arka Plan Servisi.

Her el hareketini (OPEN_TO_FIST, TWO_HANDS_OPEN, PALM_SWIPE_RIGHT, PALM_SWIPE_LEFT,
THUMBS_UP, THUMBS_DOWN, VOLUME_DIAL) kullanıcının seçtiği aksiyona bağlar:
  - play_media   : MP3 / WAV / MP4 dosyasını oynatır
  - hotkey       : Windows klavye kısayolu gönderir (OBS sahne/kamera/mikrofon vb.)
  - volume_dial  : BMW tarzı Windows ses artır/kıs (pycaw)
  - mute_toggle  : Windows ana sesini sessize al/aç
  - command      : Riven komutu / shell veya uygulama başlatma
  - none         : Devre dışı
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import cv2

from vision.gesture_engine import GestureEngine, GestureEvent, list_cameras

logger = logging.getLogger("riven.gestures")

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "data" / "gesture_mappings.json"

# Desteklenen el hareketleri kataloğu
GESTURE_CATALOG: list[dict[str, str]] = [
    {
        "id": "OPEN_TO_FIST",
        "title": "5 Parmak -> Yumruk",
        "description": "Avuç içi açıkken yumruk sıkma (OBS kamera/mikrofon kapatma vb.)",
    },
    {
        "id": "TWO_HANDS_OPEN",
        "title": "İki El Avuç İçi",
        "description": "İki elin avuç içini ekrana 0.35 sn gösterme (MP3/MP4 oynat, oynat/duraklat vb.)",
    },
    {
        "id": "PALM_SWIPE_RIGHT",
        "title": "Avuç İçi -> Sağa İtme",
        "description": "5 parmak avuç içini gösterip sağa itme (sonraki şarkı vb.)",
    },
    {
        "id": "PALM_SWIPE_LEFT",
        "title": "Avuç İçi -> Sola İtme",
        "description": "5 parmak avuç içini gösterip sola itme (önceki şarkı vb.)",
    },
    {
        "id": "VOLUME_DIAL",
        "title": "İşaret Parmağı Daire (BMW)",
        "description": "İşaret parmağını saat yönünde/tersine çevirerek ses kontrolü",
    },
    {
        "id": "THUMBS_UP",
        "title": "Like (Başparmak Yukarı)",
        "description": "Onaylama veya hızlı aksiyon",
    },
    {
        "id": "THUMBS_DOWN",
        "title": "Dislike (Başparmak Aşağı)",
        "description": "Reddetme, iptal veya durdurma",
    },
]

DEFAULT_MAPPINGS: dict[str, dict[str, Any]] = {
    "OPEN_TO_FIST": {
        "enabled": True,
        "action_type": "hotkey",
        "target": "ctrl+shift+m",
        "label": "OBS Kamera / Mikrofon Kısayolu",
    },
    "TWO_HANDS_OPEN": {
        "enabled": True,
        "action_type": "play_media",
        "target": "",
        "label": "MP3 / MP4 Dosyası Oynat",
    },
    "PALM_SWIPE_RIGHT": {
        "enabled": True,
        "action_type": "hotkey",
        "target": "media_next",
        "label": "Sonraki Şarkı",
    },
    "PALM_SWIPE_LEFT": {
        "enabled": True,
        "action_type": "hotkey",
        "target": "media_prev",
        "label": "Önceki Şarkı",
    },
    "VOLUME_DIAL": {
        "enabled": True,
        "action_type": "volume_dial",
        "target": "4",
        "label": "Windows Sesi (+/- %4)",
    },
    "THUMBS_UP": {
        "enabled": True,
        "action_type": "hotkey",
        "target": "enter",
        "label": "Onayla (Enter)",
    },
    "THUMBS_DOWN": {
        "enabled": True,
        "action_type": "hotkey",
        "target": "esc",
        "label": "Reddet / İptal (Esc)",
    },
}

# Windows Virtual-Key haritası (sıfır ekstra bağımlılıkla klavye kısayolu gönderimi)
_VK_MAP: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "enter": 0x0D, "return": 0x0D,
    "esc": 0x1B, "escape": 0x1B,
    "space": 0x20,
    "tab": 0x09,
    "backspace": 0x08,
    "delete": 0x2E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "media_stop": 0xB2,
    "media_play_pause": 0xB3,
    "volume_mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
}
for _i in range(1, 13):
    _VK_MAP[f"f{_i}"] = 0x6F + _i
for _ch in "abcdefghijklmnopqrstuvwxyz":
    _VK_MAP[_ch] = ord(_ch.upper())
for _d in "0123456789":
    _VK_MAP[_d] = ord(_d)


def send_hotkey(combo: str) -> bool:
    """Windows üzerinde 'ctrl+shift+m' veya 'media_next' gibi kısayolları gönderir."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        return False
    vks = [_VK_MAP[p] for p in parts if p in _VK_MAP]
    if not vks:
        return False
    try:
        user32 = ctypes.windll.user32
        KEYEVENTF_KEYUP = 0x0002
        for vk in vks:
            user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.03)
        for vk in reversed(vks):
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception as exc:
        logger.warning("Kısayol gönderilemedi (%s): %s", combo, exc)
        return False


def play_media_file(file_path: str) -> tuple[bool, str]:
    """MP3 / WAV / MP4 dosyasını oynatır."""
    cleaned = file_path.strip().strip('"').strip("'")
    if not cleaned:
        return False, "Dosya yolu boş"
    p = Path(cleaned)
    if not p.exists():
        return False, f"Dosya bulunamadı: {cleaned}"

    ext = p.suffix.lower()
    try:
        if ext in (".mp3", ".wav", ".m4a", ".aac", ".ogg"):
            # Arka planda pencere açmadan WPF MediaPlayer ile ses çal
            ps_script = (
                "Add-Type -AssemblyName presentationCore; "
                f"$p = New-Object System.Windows.Media.MediaPlayer; "
                f"$p.Open([Uri]::new('{str(p).replace(chr(39), chr(39)*2)}')); "
                "$p.Play(); Start-Sleep -Milliseconds 300; "
                "while (-not $p.NaturalDuration.HasTimeSpan) { Start-Sleep -Milliseconds 100 }; "
                "$sec = [math]::Min(180, [int]$p.NaturalDuration.TimeSpan.TotalSeconds + 1); "
                "Start-Sleep -Seconds $sec; $p.Close()"
            )
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True, f"Ses oynatılıyor: {p.name}"
        else:
            # MP4 veya diğer medya dosyalarını varsayılan oynatıcıda aç
            os.startfile(str(p))  # type: ignore[attr-defined]
            return True, f"Medya açıldı: {p.name}"
    except Exception as exc:
        return False, f"Medya oynatma hatası: {exc}"


class _VolumeController:
    """Thread-safe pycaw Windows Master Volume kontrolü."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def _with_endpoint(self, fn: Any) -> Any:
        with self._lock:
            import comtypes
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            comtypes.CoInitialize()
            try:
                devices = AudioUtilities.GetSpeakers()
                if hasattr(devices, "EndpointVolume"):
                    vol = devices.EndpointVolume
                else:
                    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    vol = cast(interface, POINTER(IAudioEndpointVolume))
                return fn(vol)
            finally:
                comtypes.CoUninitialize()

    def change_by(self, delta_percent: int) -> int:
        def _op(vol: Any) -> int:
            cur = vol.GetMasterVolumeLevelScalar()
            nxt = max(0.0, min(1.0, cur + delta_percent / 100.0))
            vol.SetMasterVolumeLevelScalar(nxt, None)
            return int(round(nxt * 100))

        return int(self._with_endpoint(_op))

    def toggle_mute(self) -> bool:
        def _op(vol: Any) -> bool:
            cur = bool(vol.GetMute())
            vol.SetMute(0 if cur else 1, None)
            return not cur

        return bool(self._with_endpoint(_op))


class GestureService:
    """Riven arka plan el takibi ve özelleştirilebilir aksiyon yürütücüsü."""

    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
        self.config_path = config_path
        self._lock = threading.Lock()
        self._running = False
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._vol = _VolumeController()

        self._camera_index: int = 4
        self._camera_name: str = "Camera (NVIDIA Broadcast)"
        self._mappings: dict[str, dict[str, Any]] = {}
        self._recent_events: deque[dict[str, Any]] = deque(maxlen=25)
        self._detected_hands: list[dict[str, Any]] = []
        self._fps: float = 0.0
        self._last_error: str | None = None

        self._load_config()

    def _load_config(self) -> None:
        self._mappings = {k: dict(v) for k, v in DEFAULT_MAPPINGS.items()}
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(raw.get("camera_index"), int):
                    self._camera_index = raw["camera_index"]
                if isinstance(raw.get("camera_name"), str):
                    self._camera_name = raw["camera_name"]
                saved_map = raw.get("mappings")
                if isinstance(saved_map, dict):
                    for gid, val in saved_map.items():
                        if gid in self._mappings and isinstance(val, dict):
                            self._mappings[gid].update(val)
            except Exception as exc:
                logger.warning("Jest ayarları okunamadı: %s", exc)

    def _save_config(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "camera_index": self._camera_index,
            "camera_name": self._camera_name,
            "mappings": self._mappings,
        }
        self.config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_cameras(self) -> list[dict[str, Any]]:
        return [{"index": idx, "name": name} for idx, name in list_cameras()]

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "camera_index": self._camera_index,
                "camera_name": self._camera_name,
                "fps": round(self._fps, 1),
                "last_error": self._last_error,
                "detected_hands": list(self._detected_hands),
                "recent_events": list(self._recent_events),
            }

    def get_mappings(self) -> dict[str, Any]:
        with self._lock:
            items = []
            for meta in GESTURE_CATALOG:
                gid = meta["id"]
                cfg = self._mappings.get(gid, {})
                items.append({**meta, **cfg})
            return {
                "camera_index": self._camera_index,
                "camera_name": self._camera_name,
                "items": items,
            }

    def update_mappings(
        self,
        mappings: dict[str, dict[str, Any]] | None = None,
        camera_index: int | None = None,
        camera_name: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if camera_index is not None:
                self._camera_index = int(camera_index)
            if camera_name is not None:
                self._camera_name = str(camera_name)
            if mappings:
                for gid, val in mappings.items():
                    if gid in self._mappings and isinstance(val, dict):
                        self._mappings[gid].update(
                            {
                                "enabled": bool(val.get("enabled", self._mappings[gid].get("enabled", True))),
                                "action_type": str(val.get("action_type", self._mappings[gid].get("action_type", "none"))),
                                "target": str(val.get("target", self._mappings[gid].get("target", ""))),
                                "label": str(val.get("label", self._mappings[gid].get("label", ""))),
                            }
                        )
            self._save_config()
        return self.get_mappings()

    def execute_action(self, gesture_id: str, delta: int | None = None) -> dict[str, Any]:
        """Bir jest için atanmış aksiyonu çalıştırır."""
        with self._lock:
            cfg = dict(self._mappings.get(gesture_id, {}))

        if not cfg or not cfg.get("enabled", False):
            return {"ok": False, "detail": "Jest devre dışı"}

        action_type = cfg.get("action_type", "none")
        target = str(cfg.get("target", "")).strip()
        ok = False
        detail = ""

        if action_type == "none":
            return {"ok": False, "detail": "Aksiyon atanmamış"}
        elif action_type == "play_media":
            ok, detail = play_media_file(target)
        elif action_type == "hotkey":
            ok = send_hotkey(target)
            detail = f"Kısayol gönderildi: {target}" if ok else f"Geçersiz kısayol: {target}"
        elif action_type == "volume_dial":
            step = delta if delta is not None else int(target or "4")
            try:
                pct = self._vol.change_by(step)
                ok = True
                detail = f"Windows sesi: %{pct}"
            except Exception as exc:
                detail = f"Ses hatası: {exc}"
        elif action_type == "mute_toggle":
            try:
                muted = self._vol.toggle_mute()
                ok = True
                detail = "Ses kapatıldı (Mute)" if muted else "Ses açıldı"
            except Exception as exc:
                detail = f"Mute hatası: {exc}"
        elif action_type == "command":
            if target:
                try:
                    subprocess.Popen(target, shell=True)
                    ok = True
                    detail = f"Komut çalıştırıldı: {target}"
                except Exception as exc:
                    detail = f"Komut hatası: {exc}"
            else:
                detail = "Komut boş"
        else:
            detail = f"Bilinmeyen aksiyon: {action_type}"

        rec = {
            "time": time.strftime("%H:%M:%S"),
            "gesture_id": gesture_id,
            "action_type": action_type,
            "ok": ok,
            "detail": detail,
        }
        with self._lock:
            self._recent_events.appendleft(rec)
        return rec

    def start(self, camera_index: int | None = None, camera_name: str | None = None) -> dict[str, Any]:
        with self._lock:
            if camera_index is not None:
                self._camera_index = int(camera_index)
            if camera_name is not None:
                self._camera_name = str(camera_name)
            self._save_config()

            if self._running:
                return self.get_status()
            self._running = True
            self._last_error = None
            self._stop_evt.clear()
            self._thread = threading.Thread(target=self._loop, name="riven-gestures", daemon=True)
            self._thread.start()
        return self.get_status()

    def stop(self) -> dict[str, Any]:
        self._stop_evt.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=3.0)
        with self._lock:
            self._running = False
            self._fps = 0.0
        return self.get_status()

    def _loop(self) -> None:
        cam_idx = self._camera_index
        cam_name = self._camera_name
        cap: cv2.VideoCapture | None = None
        engine: GestureEngine | None = None

        try:
            engine = GestureEngine()
            cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(cam_idx)
            if not cap.isOpened():
                raise RuntimeError(f"Kamera açılamadı (index={cam_idx})")

            if "nvidia" in cam_name.lower() or "obs" in cam_name.lower():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
            else:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            cap.set(cv2.CAP_PROP_FPS, 30)

            prev = time.monotonic()
            while not self._stop_evt.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.05)
                    continue

                if frame.shape[1] > 960:
                    frame = cv2.resize(frame, (960, 540), interpolation=cv2.INTER_LINEAR)
                frame = cv2.flip(frame, 1)

                res = engine.process_bgr(frame)
                now = time.monotonic()
                dt = max(1e-4, now - prev)
                self._fps = self._fps * 0.85 + (1.0 / dt) * 0.15
                prev = now

                hand_summary = [
                    {
                        "hand": h.handedness,
                        "pose": h.pose,
                        "open_fingers": sum(1 for f in h.fingers if f),
                        "palm_facing": h.palm_facing,
                    }
                    for h in res.hands
                ]
                with self._lock:
                    self._detected_hands = hand_summary

                for ev in res.events:
                    self._dispatch_event(ev)
        except Exception as exc:
            logger.exception("El kontrolü arka plan döngüsü hatası: %s", exc)
            with self._lock:
                self._last_error = str(exc)
        finally:
            if cap is not None:
                cap.release()
            if engine is not None:
                engine.close()
            with self._lock:
                self._running = False
                self._fps = 0.0
                self._detected_hands = []

    def _dispatch_event(self, ev: GestureEvent) -> None:
        if ev.kind == "VOLUME_UP":
            step = int(self._mappings.get("VOLUME_DIAL", {}).get("target") or "4")
            self.execute_action("VOLUME_DIAL", delta=abs(step))
        elif ev.kind == "VOLUME_DOWN":
            step = int(self._mappings.get("VOLUME_DIAL", {}).get("target") or "4")
            self.execute_action("VOLUME_DIAL", delta=-abs(step))
        else:
            self.execute_action(ev.kind)
