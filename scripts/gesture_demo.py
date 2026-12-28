"""Riven El Hareketi (Air Gestures) Canlı Demo Penceresi.

Kullanım:
    .\.venv\Scripts\python.exe scripts\gesture_demo.py
    .\.venv\Scripts\python.exe scripts\gesture_demo.py --camera 1

Kısayollar (pencere açıkken):
    C : Kameralar arasında geçiş yap (DroidCam, Webcam vb.)
    V : Gerçek Windows ses kontrolünü aç/kapa (varsayılan: sadece demo simülasyonu)
    Q / ESC : Çıkış
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vision.gesture_engine import HAND_CONNECTIONS, GestureEngine, list_cameras

# Crimson Lab (BGR formatında)
COL_BG = (10, 8, 9)
COL_CORAL = (122, 92, 242)   # #F25C7A
COL_LIME = (120, 235, 200)   # #C8EB78
COL_CYAN = (212, 197, 78)    # #4EC5D4
COL_WHITE = (240, 240, 245)
COL_MUTED = (150, 150, 160)


class WindowsVolumeBridge:
    """pycaw üzerinden Windows Master Volume kontrolü (opsiyonel)."""

    def __init__(self) -> None:
        self._volume = None
        self.available = False
        try:
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            devices = AudioUtilities.GetSpeakers()
            if hasattr(devices, "EndpointVolume"):
                self._volume = devices.EndpointVolume
            else:
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._volume = cast(interface, POINTER(IAudioEndpointVolume))
            self.available = True
        except Exception as exc:
            print(f"[uyari] pycaw baslatilamadi (sadece demo sesi aktif): {exc}")

    def get_percent(self) -> int:
        if not self.available or self._volume is None:
            return 50
        return int(round(self._volume.GetMasterVolumeLevelScalar() * 100))

    def change_by(self, delta: int) -> int:
        if not self.available or self._volume is None:
            return 50
        cur = self._volume.GetMasterVolumeLevelScalar()
        nxt = max(0.0, min(1.0, cur + (delta / 100.0)))
        self._volume.SetMasterVolumeLevelScalar(nxt, None)
        return int(round(nxt * 100))


def open_camera(index: int, name: str = "") -> cv2.VideoCapture:
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(index)
    # NVIDIA Broadcast ve benzeri sanal kameralar 1920x1080 dışında siyah kare verebiliyor
    if "nvidia" in name.lower() or "obs" in name.lower():
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    else:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)
    return cap


def main() -> int:
    parser = argparse.ArgumentParser(description="Riven El Hareketi Demo")
    parser.add_argument("--camera", type=int, default=None, help="Başlangıç kamera index'i")
    parser.add_argument("--real-volume", action="store_true", help="Gerçek Windows ses kontrolünü açık başlat")
    args = parser.parse_args()

    cameras = list_cameras()
    if not cameras:
        print("Hic kamera bulunamadi! DroidCam veya web kameranizin acik oldugundan emin olun.")
        return 1

    print("\n=== Bulunan Kameralar ===")
    for idx, name in cameras:
        print(f"  [{idx}] {name}")
    print("=========================\n")

    cam_pos = 0
    if args.camera is not None:
        for pos, (idx, _) in enumerate(cameras):
            if idx == args.camera:
                cam_pos = pos
                break

    engine = GestureEngine()
    vol_bridge = WindowsVolumeBridge()
    real_volume = args.real_volume and vol_bridge.available
    demo_volume = vol_bridge.get_percent() if vol_bridge.available else 50

    cap = open_camera(cameras[cam_pos][0], cameras[cam_pos][1])
    event_log: deque[tuple[str, str]] = deque(maxlen=5)
    flash_text = ""
    flash_until = 0.0
    flash_color = COL_LIME
    muted_sim = False

    win_name = "RIVEN - El Hareketi Demo (C: Kamera | V: Gercek Ses | Q: Cikis)"
    cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win_name, 1280, 720)

    prev_t = time.monotonic()
    fps = 0.0

    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                time.sleep(0.05)
                continue

            if frame.shape[1] > 1280:
                frame = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_LINEAR)
            frame = cv2.flip(frame, 1)
            h, w, _ = frame.shape
            res = engine.process_bgr(frame)

            now = time.monotonic()
            dt = max(1e-4, now - prev_t)
            fps = fps * 0.85 + (1.0 / dt) * 0.15
            prev_t = now

            # Olayları işle
            for ev in res.events:
                ts = time.strftime("%H:%M:%S")
                event_log.appendleft((ts, ev.label))
                print(f"[{ts}] {ev.kind}: {ev.label}")

                if ev.kind == "OPEN_TO_FIST":
                    muted_sim = not muted_sim
                    flash_text = "OBS KAMERA + MIKROFON: KAPATILDI!" if muted_sim else "OBS KAMERA + MIKROFON: ACILDI!"
                    flash_color = COL_CORAL if muted_sim else COL_LIME
                    flash_until = now + 2.0
                elif ev.kind == "TWO_HANDS_OPEN":
                    flash_text = "CIFT EL ACIK ALGILANDI!"
                    flash_color = COL_CYAN
                    flash_until = now + 2.0
                elif ev.kind == "PALM_SWIPE_RIGHT":
                    flash_text = "SAGA ITME -> SONRAKI SARKI!"
                    flash_color = COL_CYAN
                    flash_until = now + 1.5
                elif ev.kind == "PALM_SWIPE_LEFT":
                    flash_text = "SOLA ITME -> ONCEKI SARKI!"
                    flash_color = COL_CORAL
                    flash_until = now + 1.5
                elif ev.kind == "THUMBS_UP":
                    flash_text = "ONAYLANDI! (LIKE / THUMBS UP)"
                    flash_color = COL_LIME
                    flash_until = now + 1.8
                elif ev.kind == "THUMBS_DOWN":
                    flash_text = "REDDEDILDI! (DISLIKE / THUMBS DOWN)"
                    flash_color = COL_CORAL
                    flash_until = now + 1.8
                elif ev.kind in ("VOLUME_UP", "VOLUME_DOWN"):
                    delta = int(ev.meta.get("delta", 0))
                    if real_volume:
                        demo_volume = vol_bridge.change_by(delta)
                    else:
                        demo_volume = max(0, min(100, demo_volume + delta))

            # El iskeletlerini çiz
            for hand in res.hands:
                pts_px = [(int(x * w), int(y * h)) for x, y in hand.landmarks]
                line_col = COL_CYAN if hand.pose == "ACIK_EL" else (COL_CORAL if hand.pose == "YUMRUK" else COL_LIME)
                for a, b in HAND_CONNECTIONS:
                    cv2.line(frame, pts_px[a], pts_px[b], line_col, 2)
                for idx_pt, (px, py) in enumerate(pts_px):
                    r = 6 if idx_pt in (4, 8, 12, 16, 20) else 3
                    cv2.circle(frame, (px, py), r, COL_WHITE, -1)

                # El etiketi
                cx, cy = int(hand.palm_center[0] * w), int(hand.palm_center[1] * h)
                tag = f"{hand.handedness}: {hand.pose}"
                if hand.palm_facing:
                    tag += " [AVUC]"
                cv2.putText(frame, tag, (max(10, cx - 70), max(30, cy - 30)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, line_col, 2, cv2.LINE_AA)

            # BMW dairesel izini çiz
            if res.dial_active and len(res.dial_trail) >= 2:
                trail_px = [(int(x * w), int(y * h)) for x, y in res.dial_trail]
                for i in range(1, len(trail_px)):
                    cv2.line(frame, trail_px[i - 1], trail_px[i], COL_CYAN, 3)
                if res.dial_center:
                    dcx, dcy = int(res.dial_center[0] * w), int(res.dial_center[1] * h)
                    cv2.circle(frame, (dcx, dcy), 5, COL_CORAL, -1)
                    cv2.putText(frame, "BMW SES HALKASI", (dcx - 65, dcy - 20),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, COL_CYAN, 2, cv2.LINE_AA)

            # Üst bilgi bandı
            overlay = frame.copy()
            cv2.rectangle(overlay, (0, 0), (w, 72), COL_BG, -1)
            cv2.rectangle(overlay, (0, h - 145), (w, h), COL_BG, -1)
            cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

            cam_idx, cam_name = cameras[cam_pos]
            cv2.putText(frame, f"RIVEN AIR GESTURES DEMO  |  Kamera [{cam_idx}]: {cam_name}",
                        (16, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.68, COL_WHITE, 2, cv2.LINE_AA)
            vol_mode_txt = "GERCEK WINDOWS SESI" if real_volume else "DEMO SESI (V ile ac)"
            cv2.putText(frame, f"FPS: {fps:.1f}  |  El: {len(res.hands)}  |  Mod: {vol_mode_txt}",
                        (16, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.56, COL_CYAN, 1, cv2.LINE_AA)

            # Sağda ses barı
            bar_x1, bar_x2 = w - 58, w - 24
            bar_y1, bar_y2 = 100, h - 180
            cv2.rectangle(frame, (bar_x1, bar_y1), (bar_x2, bar_y2), COL_MUTED, 2)
            fill_y = int(bar_y2 - (bar_y2 - bar_y1) * (demo_volume / 100.0))
            cv2.rectangle(frame, (bar_x1 + 2, fill_y), (bar_x2 - 2, bar_y2 - 2), COL_LIME, -1)
            cv2.putText(frame, f"{demo_volume}%", (bar_x1 - 14, bar_y2 + 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, COL_LIME, 2, cv2.LINE_AA)

            # Ortada büyük tetikleme bildirimi (flash)
            if now < flash_until and flash_text:
                (tw, th), _ = cv2.getTextSize(flash_text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 3)
                tx = max(20, (w - tw) // 2)
                ty = 125
                cv2.rectangle(frame, (tx - 16, ty - th - 14), (tx + tw + 16, ty + 14), COL_BG, -1)
                cv2.rectangle(frame, (tx - 16, ty - th - 14), (tx + tw + 16, ty + 14), flash_color, 2)
                cv2.putText(frame, flash_text, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 1.0, flash_color, 3, cv2.LINE_AA)

            # Alt olay günlüğü + rehber
            cv2.putText(
                frame,
                "Jestler: [5->Yumruk]: Kapat/Mute | [2 El Avuc]: Cift El | [Avuc Saga/Sola It]: Sonraki/Onceki Sarki | [Isaret Daire]: Ses | [Like/Dislike]: Onay/Red",
                (16, h - 118), cv2.FONT_HERSHEY_SIMPLEX, 0.48, COL_LIME, 1, cv2.LINE_AA,
            )
            for row_i, (ts, msg) in enumerate(event_log):
                cv2.putText(frame, f"[{ts}] {msg}", (16, h - 92 + row_i * 20),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.50, COL_WHITE if row_i == 0 else COL_MUTED, 1, cv2.LINE_AA)

            cv2.imshow(win_name, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            elif key in (ord("c"), ord("C")) and len(cameras) > 1:
                cap.release()
                cam_pos = (cam_pos + 1) % len(cameras)
                cap = open_camera(cameras[cam_pos][0], cameras[cam_pos][1])
                event_log.appendleft((time.strftime("%H:%M:%S"), f"Kamera degisti: {cameras[cam_pos][1]}"))
            elif key in (ord("v"), ord("V")) and vol_bridge.available:
                real_volume = not real_volume
                if real_volume:
                    demo_volume = vol_bridge.get_percent()
                event_log.appendleft((time.strftime("%H:%M:%S"), f"Gercek Windows Sesi: {'ACIK' if real_volume else 'KAPALI'}"))
    finally:
        cap.release()
        engine.close()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
