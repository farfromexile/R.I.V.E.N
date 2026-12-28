"""El Hareketi (Air Gestures) motoru ve servisi birim testleri."""

from __future__ import annotations

from pathlib import Path

from vision.gesture_engine import GestureEngine, HandSnapshot, _analyze_hand
from vision.gesture_service import DEFAULT_MAPPINGS, GESTURE_CATALOG, GestureService


def _make_open_palm_pts(cx: float = 0.5, cy: float = 0.65, scale_y: float = 0.18, aspect: float = 16.0 / 9.0) -> list[tuple[float, float]]:
    """16:9 karede dikey olarak kameraya dönük açık 5 parmaklı el landmark'ları üretir."""
    sx = scale_y / aspect
    sy = scale_y
    pts: list[tuple[float, float]] = [(cx, cy)] * 21
    # Bilek
    pts[0] = (cx, cy)
    # Başparmak (sol tarafa hafif açık)
    pts[1] = (cx - 0.35 * sx, cy - 0.25 * sy)
    pts[2] = (cx - 0.55 * sx, cy - 0.50 * sy)
    pts[3] = (cx - 0.72 * sx, cy - 0.72 * sy)
    pts[4] = (cx - 0.90 * sx, cy - 0.90 * sy)
    # İşaret
    pts[5] = (cx - 0.35 * sx, cy - 0.95 * sy)
    pts[6] = (cx - 0.38 * sx, cy - 1.35 * sy)
    pts[7] = (cx - 0.40 * sx, cy - 1.65 * sy)
    pts[8] = (cx - 0.42 * sx, cy - 1.92 * sy)
    # Orta
    pts[9] = (cx - 0.05 * sx, cy - 1.00 * sy)
    pts[10] = (cx - 0.05 * sx, cy - 1.45 * sy)
    pts[11] = (cx - 0.05 * sx, cy - 1.78 * sy)
    pts[12] = (cx - 0.05 * sx, cy - 2.08 * sy)
    # Yüzük
    pts[13] = (cx + 0.22 * sx, cy - 0.95 * sy)
    pts[14] = (cx + 0.24 * sx, cy - 1.35 * sy)
    pts[15] = (cx + 0.26 * sx, cy - 1.65 * sy)
    pts[16] = (cx + 0.28 * sx, cy - 1.92 * sy)
    # Serçe
    pts[17] = (cx + 0.45 * sx, cy - 0.85 * sy)
    pts[18] = (cx + 0.48 * sx, cy - 1.20 * sy)
    pts[19] = (cx + 0.51 * sx, cy - 1.45 * sy)
    pts[20] = (cx + 0.54 * sx, cy - 1.70 * sy)
    return pts


def _make_peace_pts(cx: float = 0.5, cy: float = 0.65, scale_y: float = 0.18, aspect: float = 16.0 / 9.0) -> list[tuple[float, float]]:
    """Zafer (işaret + orta açık, yüzük + serçe kapalı) landmark'ları."""
    pts = _make_open_palm_pts(cx, cy, scale_y, aspect)
    sx = scale_y / aspect
    sy = scale_y
    # Yüzük + serçe bükülü
    pts[14] = (cx + 0.20 * sx, cy - 0.70 * sy)
    pts[15] = (cx + 0.18 * sx, cy - 0.55 * sy)
    pts[16] = (cx + 0.18 * sx, cy - 0.45 * sy)
    pts[18] = (cx + 0.38 * sx, cy - 0.65 * sy)
    pts[19] = (cx + 0.36 * sx, cy - 0.50 * sy)
    pts[20] = (cx + 0.35 * sx, cy - 0.40 * sy)
    return pts


def _new_engine_without_mediapipe() -> GestureEngine:
    """MediaPipe model dosyasına ihtiyaç duymadan durum makinesi örneği oluşturur."""
    eng = GestureEngine.__new__(GestureEngine)
    eng._last_open_at = {}
    eng._open_streak = {}
    eng._fist_streak = {}
    eng._cooldowns = {}
    eng._two_open_since = None
    eng._two_open_last_seen = 0.0
    eng._two_open_fired = False
    eng._swipe_trails = {}
    eng._swipe_armed_until = {}
    eng._like_since = None
    eng._like_fired = False
    eng._dislike_since = None
    eng._dislike_fired = False
    from collections import deque
    eng._dial_points = deque(maxlen=14)
    eng._dial_accum_angle = 0.0
    eng._dial_prev_angle = None
    return eng


def test_widescreen_open_palm_is_detected_and_peace_removed() -> None:
    pts = _make_open_palm_pts(cx=0.35, cy=0.70)
    snap = _analyze_hand(0, "Sol", pts, aspect=16.0 / 9.0)
    assert snap.pose == "ACIK_EL"
    assert snap.palm_facing is True

    peace_snap = _analyze_hand(0, "Sag", _make_peace_pts(), aspect=16.0 / 9.0)
    assert peace_snap.pose != "ZAFER"


def test_two_hands_open_fires_with_dropout_tolerance() -> None:
    eng = _new_engine_without_mediapipe()
    left = _analyze_hand(0, "Sol", _make_open_palm_pts(cx=0.30, cy=0.70), aspect=16.0 / 9.0)
    right = _analyze_hand(1, "Sag", _make_open_palm_pts(cx=0.70, cy=0.70), aspect=16.0 / 9.0)

    t = 10.0
    fired: list[str] = []
    for step in range(15):
        t += 0.04
        # 5. karede anlık 1 karelik el kopmasını simüle et
        hands: list[HandSnapshot] = [left] if step == 5 else [left, right]
        res = eng.process_hands(hands, now=t, aspect=16.0 / 9.0)
        fired.extend(ev.kind for ev in res.events)

    assert "TWO_HANDS_OPEN" in fired
    assert "PALM_SWIPE_RIGHT" not in fired
    assert "PALM_SWIPE_LEFT" not in fired


def test_palm_swipe_right_and_left_without_rebound() -> None:
    eng = _new_engine_without_mediapipe()
    t = 20.0
    fired: list[str] = []

    # 1) 5 parmak göster (arming) -> sağa it -> ortaya geri getir (ters tetiklenmemeli)
    xs_right = [0.40, 0.40, 0.42, 0.48, 0.55, 0.63, 0.56, 0.48, 0.40]
    for x in xs_right:
        t += 0.05
        h = _analyze_hand(0, "Sag", _make_open_palm_pts(cx=x, cy=0.70), aspect=16.0 / 9.0)
        res = eng.process_hands([h], now=t, aspect=16.0 / 9.0)
        fired.extend(ev.kind for ev in res.events)

    assert fired == ["PALM_SWIPE_RIGHT"]

    # 2) Bekleme süresi geçtikten sonra sola it -> PALM_SWIPE_LEFT
    t += 1.30
    fired_left: list[str] = []
    xs_left = [0.60, 0.60, 0.57, 0.50, 0.42, 0.34]
    for x in xs_left:
        t += 0.05
        h = _analyze_hand(0, "Sag", _make_open_palm_pts(cx=x, cy=0.70), aspect=16.0 / 9.0)
        res = eng.process_hands([h], now=t, aspect=16.0 / 9.0)
        fired_left.extend(ev.kind for ev in res.events)

    assert fired_left == ["PALM_SWIPE_LEFT"]


def test_palm_swipe_survives_handedness_flip_and_windup() -> None:
    eng = _new_engine_without_mediapipe()
    t = 40.0
    fired: list[str] = []

    # 1) Avuç içi göster -> hafif sola geri çekil (wind-up) -> sağa it (etiket Sag->Sol dönse bile algılamalı!)
    seq = [
        ("Sag", 0.50),
        ("Sag", 0.50),
        ("Sag", 0.47),
        ("Sol", 0.53),
        ("Sol", 0.60),
    ]
    for label, x in seq:
        t += 0.05
        h = _analyze_hand(0, label, _make_open_palm_pts(cx=x, cy=0.70), aspect=16.0 / 9.0)
        res = eng.process_hands([h], now=t, aspect=16.0 / 9.0)
        fired.extend(ev.kind for ev in res.events)

    assert fired == ["PALM_SWIPE_RIGHT"]


def test_open_to_fist_survives_handedness_flip() -> None:
    eng = _new_engine_without_mediapipe()
    t = 60.0
    fired: list[str] = []

    open_h = _analyze_hand(0, "Sag", _make_open_palm_pts(cx=0.50, cy=0.70), aspect=16.0 / 9.0)
    # Yumruk: parmaklar kapalı, etiket Sol'a dönmüş olsa bile OPEN_TO_FIST tetiklenmeli
    fist_h = HandSnapshot(
        hand_id=0,
        handedness="Sol",
        landmarks=[(0.5, 0.7)] * 21,
        fingers=(False, False, False, False, False),
        pose="YUMRUK",
        palm_facing=True,
        palm_center=(0.5, 0.7),
        hand_size=0.18,
    )
    for h in [open_h, open_h, open_h, fist_h, fist_h]:
        t += 0.05
        res = eng.process_hands([h], now=t, aspect=16.0 / 9.0)
        fired.extend(ev.kind for ev in res.events)

    assert fired == ["OPEN_TO_FIST"]


def test_gesture_service_catalog_and_defaults(tmp_path: Path) -> None:
    ids = [c["id"] for c in GESTURE_CATALOG]
    assert "PEACE_HOLD" not in ids
    assert "PALM_SWIPE_RIGHT" in ids
    assert "PALM_SWIPE_LEFT" in ids
    assert DEFAULT_MAPPINGS["PALM_SWIPE_RIGHT"]["target"] == "media_next"
    assert DEFAULT_MAPPINGS["PALM_SWIPE_LEFT"]["target"] == "media_prev"

    svc = GestureService(config_path=tmp_path / "gestures.json")
    data = svc.get_mappings()
    returned_ids = [item["id"] for item in data["items"]]
    assert "PEACE_HOLD" not in returned_ids
    assert "PALM_SWIPE_RIGHT" in returned_ids
    assert "PALM_SWIPE_LEFT" in returned_ids
