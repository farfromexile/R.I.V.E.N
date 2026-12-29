"""OBS WebSocket v5 + Yerel Yayın Başlatma Makrosu birim testleri."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from backend.api.stream import (
    load_stream_preset,
    public_preset_view,
    save_stream_preset,
)
from integrations.obs_client import ObsWebSocketClient
from integrations.spotify_client import SpotifyClient


def test_obs_ws_v5_auth_hash() -> None:
    # OBS WebSocket v5 spesifikasyonuna göre SHA-256 base64 çift özet
    password = "secret"
    salt = "salt123"
    challenge = "chall456"
    expected_secret = base64.b64encode(
        hashlib.sha256((password + salt).encode("utf-8")).digest()
    ).decode("ascii")
    expected_auth = base64.b64encode(
        hashlib.sha256((expected_secret + challenge).encode("utf-8")).digest()
    ).decode("ascii")
    assert ObsWebSocketClient.compute_auth(password, salt, challenge) == expected_auth


def test_stream_preset_save_and_public_view_hides_password(tmp_path: Path) -> None:
    p = tmp_path / "stream_preset.json"
    save_stream_preset(
        {
            "obs_port": 4455,
            "obs_password": "local-only-password",
            "scene_name": "Test Sahne",
            "mic_input_name": "Mic/Aux",
            "desktop_input_name": "Masaüstü Ses",
            "mute_mic": True,
            "start_stream": True,
            "open_spotify": True,
            "spotify_playlist": "Ornek Liste",
        },
        path=p,
    )
    loaded = load_stream_preset(path=p)
    assert loaded["obs_password"] == "local-only-password"
    assert loaded["scene_name"] == "Test Sahne"

    # Boş parola gönderilirse mevcut parola korunmalı
    save_stream_preset({"obs_password": "", "scene_name": "Yeni Sahne"}, path=p)
    loaded2 = load_stream_preset(path=p)
    assert loaded2["obs_password"] == "local-only-password"
    assert loaded2["scene_name"] == "Yeni Sahne"

    # UI'a dönen public görünümde parola asla yer almamalı
    pub = public_preset_view(loaded2)
    assert "obs_password" not in pub
    assert pub["has_password"] is True


def test_spotify_playlist_turkish_normalization() -> None:
    assert SpotifyClient._norm_tr("Gece Şarkıları") == "gece sarkilari"
    assert SpotifyClient._norm_tr("  İSTANBUL  ") == "istanbul"
