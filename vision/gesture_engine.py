"""Riven El Hareketi (Air Gestures) Algılama Motoru.

MediaPipe Tasks API (HandLandmarker) kullanarak:
- İki ele kadar eşzamanlı el takibi (16:9 en-boy oranı düzeltmeli)
- 5 Parmak Açık -> Yumruk Sıkma geçişi (OBS Kamera/Mikrofon Kapatma gibi aksiyonlar için)
- Çift El Avuç İçi Ekrana Dönük (Özel komut / mod aktivasyonu)
- 5 Parmak Avuç İçi -> Sağa / Sola İtme (Sonraki / Önceki şarkı)
- BMW Tarzı İşaret Parmağı Dairesel Ses Kontrolü (Saat yönü: artır, tersi: kıs)
- Like / Dislike (Onay / Red)
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "models" / "hand_landmarker.task"

# MediaPipe 21 el eklem bağlantıları (çizim için)
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # Başparmak
    (0, 5), (5, 6), (6, 7), (7, 8),          # İşaret
    (5, 9), (9, 10), (10, 11), (11, 12),     # Orta
    (9, 13), (13, 14), (14, 15), (15, 16),   # Yüzük
    (13, 17), (17, 18), (18, 19), (19, 20),  # Serçe
    (0, 17),                                  # Avuç tabanı
)


def list_cameras(max_index: int = 6) -> list[tuple[int, str]]:
    """Windows'taki kameraları gerçek DirectShow adlarıyla listeler (DroidCam dahil)."""
    try:
        from pygrabber.dshow_graph import FilterGraph  # type: ignore

        graph = FilterGraph()
        devices = graph.get_input_devices()
        if devices:
            return [(idx, str(name)) for idx, name in enumerate(devices)]
    except Exception:
        pass

    # Fallback: OpenCV ile çalışan index'leri tara
    found: list[tuple[int, str]] = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            ok, _ = cap.read()
            if ok:
                found.append((idx, f"Kamera {idx}"))
            cap.release()
    return found


@dataclass
class HandSnapshot:
    hand_id: int
    handedness: str  # "Sol" | "Sag"
    landmarks: list[tuple[float, float]]
    fingers: tuple[bool, bool, bool, bool, bool]  # [basparmak, isaret, orta, yuzuk, serce]
    pose: str  # ACIK_EL | YUMRUK | ISARET | LIKE | DISLIKE | DIGER
    palm_facing: bool
    palm_center: tuple[float, float]
    hand_size: float = 0.2


@dataclass
class GestureEvent:
    kind: str  # OPEN_TO_FIST | TWO_HANDS_OPEN | PALM_SWIPE_RIGHT | PALM_SWIPE_LEFT | VOLUME_UP | VOLUME_DOWN | THUMBS_UP | THUMBS_DOWN
    label: str
    timestamp: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class FrameResult:
    hands: list[HandSnapshot]
    events: list[GestureEvent]
    two_hands_open_active: bool = False
    dial_active: bool = False
    dial_center: tuple[float, float] | None = None
    dial_trail: list[tuple[float, float]] = field(default_factory=list)


def _dist(a: tuple[float, float], b: tuple[float, float], aspect: float = 1.0) -> float:
    return math.hypot((a[0] - b[0]) * aspect, a[1] - b[1])


def _analyze_hand(
    hand_id: int,
    handedness: str,
    pts: list[tuple[float, float]],
    aspect: float = 16.0 / 9.0,
) -> HandSnapshot:
    wrist = pts[0]
    hand_size = max(1e-4, _dist(wrist, pts[9], aspect))

    def is_ext(mcp: int, pip: int, tip: int) -> bool:
        d_tip = _dist(pts[tip], wrist, aspect)
        d_pip = _dist(pts[pip], wrist, aspect)
        d_mcp = _dist(pts[mcp], wrist, aspect)
        return d_tip > d_pip * 1.02 and d_tip > d_mcp * 1.08

    idx_ext = is_ext(5, 6, 8)
    mid_ext = is_ext(9, 10, 12)
    ring_ext = is_ext(13, 14, 16)
    pinky_ext = is_ext(17, 18, 20)
    thumb_ext = (
        _dist(pts[4], pts[17], aspect) > _dist(pts[3], pts[17], aspect) * 1.04
        and _dist(pts[4], pts[5], aspect) > hand_size * 0.34
    )

    fingers = (thumb_ext, idx_ext, mid_ext, ring_ext, pinky_ext)
    open_four = sum((idx_ext, mid_ext, ring_ext, pinky_ext))

    # En-boy oranı düzeltilmiş avuç genişliği: dikey açık avuç ~0.70-0.88, eğik ~0.35-0.60, yan el < 0.25
    palm_width = _dist(pts[5], pts[17], aspect)
    palm_facing = (palm_width / hand_size) > 0.30

    # 4 ana parmak açık VEYA işaret+orta+yüzük açık (NVIDIA Broadcast arka plan bulanıklığında serçe kırpılmasına karşı)
    if open_four == 4 or (idx_ext and mid_ext and ring_ext and (thumb_ext or palm_facing)):
        pose = "ACIK_EL"
    elif open_four == 0:
        # Gerçek Like/Dislike ayrımı: başparmak ucu hem boğumdan hem işaret kökünden belirgin uzak olmalı (normal yumruk çalmasın)
        thumb_far = _dist(pts[4], pts[5], aspect) > hand_size * 0.44
        if (
            thumb_ext
            and thumb_far
            and pts[4][1] < pts[3][1] - hand_size * 0.10
            and pts[4][1] < pts[5][1] - hand_size * 0.16
        ):
            pose = "LIKE"
        elif (
            thumb_ext
            and thumb_far
            and pts[4][1] > pts[3][1] + hand_size * 0.10
            and pts[4][1] > pts[5][1] + hand_size * 0.16
        ):
            pose = "DISLIKE"
        else:
            pose = "YUMRUK"
    elif idx_ext and not mid_ext and not ring_ext and not pinky_ext:
        pose = "ISARET"
    else:
        pose = "DIGER"

    palm_center = (
        (pts[0][0] + pts[5][0] + pts[9][0] + pts[13][0] + pts[17][0]) / 5.0,
        (pts[0][1] + pts[5][1] + pts[9][1] + pts[13][1] + pts[17][1]) / 5.0,
    )

    return HandSnapshot(
        hand_id=hand_id,
        handedness=handedness,
        landmarks=pts,
        fingers=fingers,
        pose=pose,
        palm_facing=palm_facing,
        palm_center=palm_center,
        hand_size=hand_size,
    )


class GestureEngine:
    """Kare bazlı MediaPipe el takibi ve dinamik jest tanıma motoru."""

    def __init__(self, model_path: Path | str = DEFAULT_MODEL_PATH) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(f"MediaPipe modeli bulunamadı: {model_path}")

        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.45,
            min_hand_presence_confidence=0.45,
            min_tracking_confidence=0.45,
        )
        self._detector = mp_vision.HandLandmarker.create_from_options(options)
        self._start_ts = time.monotonic()
        self._last_ms = -1

        # El bazlı (Sol/Sag) 5 Parmak -> Yumruk geçiş durumu
        self._last_open_at: dict[str, float] = {}
        self._open_streak: dict[str, int] = {}
        self._fist_streak: dict[str, int] = {}
        self._cooldowns: dict[str, float] = {}

        # Çift el açık tutma durumu (kısa kare kopmalarına toleranslı)
        self._two_open_since: float | None = None
        self._two_open_last_seen: float = 0.0
        self._two_open_fired: bool = False

        # 5 Parmak Avuç İçi -> Sağa / Sola İtme (PALM_SWIPE_RIGHT / LEFT)
        self._swipe_trails: dict[str, deque[tuple[float, float, float]]] = {}
        self._swipe_armed_until: dict[str, float] = {}

        # Like ve Dislike tutma durumları
        self._like_since: float | None = None
        self._like_fired: bool = False
        self._dislike_since: float | None = None
        self._dislike_fired: bool = False

        # BMW dairesel işaret parmağı takibi
        self._dial_points: deque[tuple[float, float]] = deque(maxlen=14)
        self._dial_accum_angle: float = 0.0
        self._dial_prev_angle: float | None = None

    def close(self) -> None:
        self._detector.close()

    def _can_fire(self, key: str, cooldown: float, now: float) -> bool:
        last = self._cooldowns.get(key, 0.0)
        if now - last >= cooldown:
            self._cooldowns[key] = now
            return True
        return False

    def process_bgr(self, bgr_frame: Any) -> FrameResult:
        """Ayna çevrilmiş BGR kareyi işler ve tespit edilen ellerle olayları döndürür."""
        now = time.monotonic()
        ts_ms = int((now - self._start_ts) * 1000)
        if ts_ms <= self._last_ms:
            ts_ms = self._last_ms + 1
        self._last_ms = ts_ms

        fh, fw = bgr_frame.shape[:2]
        aspect = (fw / float(fh)) if fh > 0 else (16.0 / 9.0)

        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._detector.detect_for_video(mp_img, ts_ms)

        hands: list[HandSnapshot] = []
        if result.hand_landmarks:
            for i, lm_list in enumerate(result.hand_landmarks):
                raw_label = "Right"
                if result.handedness and i < len(result.handedness) and result.handedness[i]:
                    raw_label = result.handedness[i][0].category_name
                # Kare yatay çevrili (ayna) olduğundan etiket okunurluğunu sadeleştir
                tr_label = "Sol" if raw_label == "Right" else "Sag"
                pts = [(lm.x, lm.y) for lm in lm_list]
                hands.append(_analyze_hand(i, tr_label, pts, aspect=aspect))

        return self.process_hands(hands, now=now, aspect=aspect)

    def process_hands(
        self,
        hands: list[HandSnapshot],
        now: float | None = None,
        aspect: float = 16.0 / 9.0,
    ) -> FrameResult:
        """Algılanan el anlık görüntülerinden jest olaylarını üretir."""
        if now is None:
            now = time.monotonic()

        events: list[GestureEvent] = []

        # 1) 5 Parmak Açık -> Yumruk Sıkma (OPEN_TO_FIST)
        # Tek el varken "SINGLE" anahtarı kullanılır (yumruk kapatırken MediaPipe Sol/Sag etiketini çevirse bile kopmaz)
        single_mode = len(hands) == 1
        seen_keys: set[str] = set()
        for h in hands:
            key = "SINGLE" if single_mode else h.handedness
            seen_keys.add(key)
            if h.pose == "ACIK_EL":
                self._open_streak[key] = self._open_streak.get(key, 0) + 1
                self._fist_streak[key] = 0
                if self._open_streak[key] >= 2:
                    self._last_open_at[key] = now
            elif h.pose == "YUMRUK":
                self._fist_streak[key] = self._fist_streak.get(key, 0) + 1
                self._open_streak[key] = 0
                open_at = self._last_open_at.get(key, 0.0)
                if self._fist_streak[key] >= 2 and (now - open_at) <= 1.4:
                    self._last_open_at[key] = 0.0
                    self._swipe_trails.clear()
                    self._swipe_armed_until.clear()
                    if self._can_fire("OPEN_TO_FIST", 1.2, now):
                        # Yumruk kapanırken/açılırken yanlışlıkla Like tetiklenmesini engelle
                        self._cooldowns["THUMBS_UP"] = now - 0.5
                        self._cooldowns["THUMBS_DOWN"] = now - 0.5
                        events.append(
                            GestureEvent(
                                kind="OPEN_TO_FIST",
                                label=f"KAPAT / MUTE ({h.handedness} El: 5 Parmak -> Yumruk)",
                                meta={"hand": h.handedness},
                            )
                        )
            else:
                self._open_streak[key] = 0
                self._fist_streak[key] = 0

        for stale in list(self._open_streak.keys()):
            if stale not in seen_keys:
                self._open_streak[stale] = 0
                self._fist_streak[stale] = 0

        # 2) İki El Avuç İçi Ekrana Dönük (TWO_HANDS_OPEN)
        two_open = (
            len(hands) == 2
            and all(h.pose == "ACIK_EL" for h in hands)
        )
        if two_open:
            self._two_open_last_seen = now
            if self._two_open_since is None:
                self._two_open_since = now
            elif not self._two_open_fired and (now - self._two_open_since) >= 0.35:
                self._two_open_fired = True
                if self._can_fire("TWO_HANDS_OPEN", 1.5, now):
                    events.append(
                        GestureEvent(
                            kind="TWO_HANDS_OPEN",
                            label="CIFT EL ACIK (Avuc Icleri Ekrana Donuk)",
                        )
                    )
        elif self._two_open_since is not None and (now - self._two_open_last_seen) <= 0.28:
            # Kısa kare kopmalarında (NVIDIA Broadcast / 2 el takibi) sayacı sıfırlama
            pass
        else:
            self._two_open_since = None
            self._two_open_fired = False

        # 3) 5 Parmak Avuç İçi -> Sağa / Sola İtme (PALM_SWIPE_RIGHT / PALM_SWIPE_LEFT)
        two_open_grace = two_open or (
            self._two_open_since is not None and (now - self._two_open_last_seen) <= 0.28
        )
        if not two_open_grace and len(hands) == 1:
            h = hands[0]
            skey = "SINGLE"
            if h.pose == "ACIK_EL" and self._open_streak.get(skey, 0) >= 2:
                self._swipe_armed_until[skey] = now + 0.85

            armed = now <= self._swipe_armed_until.get(skey, 0.0)
            if armed and h.pose not in ("YUMRUK", "ISARET"):
                trail = self._swipe_trails.setdefault(skey, deque(maxlen=28))
                cx, cy = h.palm_center
                trail.append((now, cx, cy))
                while trail and (now - trail[0][0]) > 0.55:
                    trail.popleft()

                if len(trail) >= 3:
                    # İtme öncesi hafif geri çekilme (wind-up) olsa bile doğru algılamak için penceredeki min/max X noktalarına bak
                    min_pt = min(trail, key=lambda p: p[1])
                    max_pt = max(trail, key=lambda p: p[1])
                    dx_right = cx - min_pt[1]
                    dt_right = now - min_pt[0]
                    dy_right = cy - min_pt[2]

                    dx_left = cx - max_pt[1]  # negatif değer
                    dt_left = now - max_pt[0]
                    dy_left = cy - max_pt[2]

                    min_dx = 0.105  # Ekran genişliğinin ~%10.5'i kadar rahat itme
                    right_ok = (
                        dt_right >= 0.04
                        and dt_right <= 0.55
                        and dx_right >= min_dx
                        and (dx_right * aspect) >= abs(dy_right) * 1.25
                        and (dx_right / dt_right) >= 0.24
                    )
                    left_ok = (
                        dt_left >= 0.04
                        and dt_left <= 0.55
                        and (-dx_left) >= min_dx
                        and ((-dx_left) * aspect) >= abs(dy_left) * 1.25
                        and ((-dx_left) / dt_left) >= 0.24
                    )

                    if right_ok or left_ok:
                        # Ortak PALM_SWIPE bekleme süresi: el ortaya dönerken ters tetiklenmeyi engeller
                        if self._can_fire("PALM_SWIPE", 1.15, now):
                            trail.clear()
                            self._swipe_armed_until[skey] = 0.0
                            self._last_open_at[skey] = 0.0
                            if right_ok and (not left_ok or dx_right >= -dx_left):
                                events.append(
                                    GestureEvent(
                                        kind="PALM_SWIPE_RIGHT",
                                        label="SAGA ITME (Sonraki Sarki)",
                                        meta={"hand": h.handedness, "dx": round(dx_right, 3)},
                                    )
                                )
                            else:
                                events.append(
                                    GestureEvent(
                                        kind="PALM_SWIPE_LEFT",
                                        label="SOLA ITME (Onceki Sarki)",
                                        meta={"hand": h.handedness, "dx": round(dx_left, 3)},
                                    )
                                )
            elif not armed:
                self._swipe_trails.clear()
        else:
            self._swipe_trails.clear()
            self._swipe_armed_until.clear()

        # 3b) Like (THUMBS_UP) 0.55 sn tutma -> Onayla
        has_like = any(h.pose == "LIKE" for h in hands) and not two_open_grace
        if has_like:
            if self._like_since is None:
                self._like_since = now
            elif not self._like_fired and (now - self._like_since) >= 0.55:
                self._like_fired = True
                if self._can_fire("THUMBS_UP", 1.2, now):
                    events.append(
                        GestureEvent(
                            kind="THUMBS_UP",
                            label="LIKE / ONAYLA (Thumbs Up)",
                        )
                    )
        else:
            self._like_since = None
            self._like_fired = False

        # 3c) Dislike (THUMBS_DOWN) 0.55 sn tutma -> Reddet
        has_dislike = any(h.pose == "DISLIKE" for h in hands) and not two_open_grace
        if has_dislike:
            if self._dislike_since is None:
                self._dislike_since = now
            elif not self._dislike_fired and (now - self._dislike_since) >= 0.55:
                self._dislike_fired = True
                if self._can_fire("THUMBS_DOWN", 1.2, now):
                    events.append(
                        GestureEvent(
                            kind="THUMBS_DOWN",
                            label="DISLIKE / REDDET (Thumbs Down)",
                        )
                    )
        else:
            self._dislike_since = None
            self._dislike_fired = False

        # 4) BMW Tarzı İşaret Parmağı Dairesel Ses Kontrolü
        index_hands = [h for h in hands if h.pose == "ISARET"]
        dial_active = len(index_hands) == 1 and len(hands) == 1
        dial_center: tuple[float, float] | None = None

        if dial_active:
            tip = index_hands[0].landmarks[8]
            self._dial_points.append(tip)
            if len(self._dial_points) >= 8:
                cx = sum(p[0] for p in self._dial_points) / len(self._dial_points)
                cy = sum(p[1] for p in self._dial_points) / len(self._dial_points)
                dial_center = (cx, cy)
                radii = [math.hypot((p[0] - cx) * aspect, p[1] - cy) for p in self._dial_points]
                avg_r = sum(radii) / len(radii)

                # Parmak gerçekten belirli bir çapta daire çiziyorsa açıyı hesapla
                if avg_r >= 0.028:
                    angle = math.atan2(tip[1] - cy, (tip[0] - cx) * aspect)
                    if self._dial_prev_angle is not None:
                        delta = angle - self._dial_prev_angle
                        # -pi..pi sarma düzeltmesi
                        if delta > math.pi:
                            delta -= 2 * math.pi
                        elif delta < -math.pi:
                            delta += 2 * math.pi
                        # Aşırı ani sıçramaları (gürültü) yoksay
                        if abs(delta) < 1.2:
                            self._dial_accum_angle += delta
                            step = 0.42  # ~24 derece = 1 ses adımı
                            if self._dial_accum_angle >= step:
                                self._dial_accum_angle -= step
                                events.append(
                                    GestureEvent(
                                        kind="VOLUME_UP",
                                        label="BMW SES ARTIR (+4%)",
                                        meta={"delta": 4},
                                    )
                                )
                            elif self._dial_accum_angle <= -step:
                                self._dial_accum_angle += step
                                events.append(
                                    GestureEvent(
                                        kind="VOLUME_DOWN",
                                        label="BMW SES KIS (-4%)",
                                        meta={"delta": -4},
                                    )
                                )
                    self._dial_prev_angle = angle
                else:
                    self._dial_prev_angle = None
        else:
            self._dial_points.clear()
            self._dial_accum_angle = 0.0
            self._dial_prev_angle = None

        return FrameResult(
            hands=hands,
            events=events,
            two_hands_open_active=two_open,
            dial_active=dial_active,
            dial_center=dial_center,
            dial_trail=list(self._dial_points),
        )
