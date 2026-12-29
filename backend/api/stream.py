"""Yerel Yayın Başlatma Profili (OBS + Spotify) API uçları.

Kişisel sahne adı, mikrofon adı, çalma listesi ve OBS WebSocket parolası
yalnızca `.gitignore` altındaki `data/stream_preset.json` dosyasında tutulur;
depoya (GitHub) asla gönderilmez.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.auth import verify_bearer_token
from backend.models.state import AppState, get_app_state
from integrations.obs_client import ObsWebSocketClient, read_local_obs_ws_config

router = APIRouter(
    prefix="/api/stream",
    tags=["stream"],
    dependencies=[Depends(verify_bearer_token)],
)

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_PRESET_PATH = ROOT_DIR / "data" / "stream_preset.json"

DEFAULT_PRESET: dict[str, Any] = {
    "enabled": True,
    "obs_host": "127.0.0.1",
    "obs_port": 4455,
    "obs_password": "",
    "scene_name": "",
    "mic_input_name": "",
    "desktop_input_name": "",
    "mute_mic": True,
    "start_stream": True,
    "open_spotify": True,
    "spotify_playlist": "",
}


def load_stream_preset(path: Path = DEFAULT_PRESET_PATH) -> dict[str, Any]:
    data = dict(DEFAULT_PRESET)
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update({k: v for k, v in raw.items() if k in DEFAULT_PRESET})
        except Exception:
            pass
    # Parola yerel preset'te boşsa salt-okunur OBS config.json'dan al
    if not data.get("obs_password"):
        obs_cfg = read_local_obs_ws_config()
        if obs_cfg.get("server_password"):
            data["obs_password"] = str(obs_cfg["server_password"])
        if obs_cfg.get("server_port"):
            data["obs_port"] = int(obs_cfg["server_port"])
    return data


def save_stream_preset(updates: dict[str, Any], path: Path = DEFAULT_PRESET_PATH) -> dict[str, Any]:
    cur = load_stream_preset(path)
    for k, v in updates.items():
        if k in DEFAULT_PRESET and v is not None:
            # Parola alanı boş bırakılıp gönderilmediyse mevcut parolayı koru
            if k == "obs_password" and str(v) == "":
                continue
            cur[k] = v
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur


def public_preset_view(preset: dict[str, Any]) -> dict[str, Any]:
    """Parolayı dışarı vermeden UI'a gönderilecek güvenli özet."""
    out = dict(preset)
    out["has_password"] = bool(preset.get("obs_password"))
    out.pop("obs_password", None)
    return out


class StreamPresetUpdateRequest(BaseModel):
    enabled: bool | None = None
    obs_host: str | None = None
    obs_port: int | None = Field(default=None, ge=1, le=65535)
    obs_password: str | None = None
    scene_name: str | None = None
    mic_input_name: str | None = None
    desktop_input_name: str | None = None
    mute_mic: bool | None = None
    start_stream: bool | None = None
    open_spotify: bool | None = None
    spotify_playlist: str | None = None


def _is_process_running(exe_name: str) -> bool:
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/NH"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return exe_name.lower() in out.lower()
    except Exception:
        return False


def _launch_app_safe(app_name: str) -> tuple[bool, str]:
    try:
        from windows_control.launcher import launch_app

        res = launch_app(app_name, dry_run=False)
        if isinstance(res, dict):
            return bool(res.get("ok", False)), str(res.get("message") or res.get("error") or app_name)
        return True, f"{app_name} başlatıldı"
    except Exception as exc:
        return False, f"{app_name} açılamadı: {exc}"


def execute_stream_start(state: AppState, preset_path: Path = DEFAULT_PRESET_PATH) -> dict[str, Any]:
    """OBS mikrofon susturma + sahne geçişi + yayın başlatma + Spotify playlist."""
    preset = load_stream_preset(preset_path)
    results: list[dict[str, Any]] = []
    overall_ok = True

    # 1) OBS açık değilse aç ve WebSocket hazır olana kadar kısa bekle
    obs_client = ObsWebSocketClient(
        host=str(preset.get("obs_host") or "127.0.0.1"),
        port=int(preset.get("obs_port") or 4455),
        password=str(preset.get("obs_password") or ""),
    )
    obs_ws_cfg = read_local_obs_ws_config()
    if obs_ws_cfg and obs_ws_cfg.get("server_enabled") is False:
        results.append({
            "step": "OBS WebSocket",
            "ok": False,
            "detail": (
                "OBS WebSocket sunucusu kapalı. OBS → Araçlar → WebSocket Sunucu Ayarları "
                "bölümünden 'WebSocket sunucusunu etkinleştir' kutusunu işaretleyin."
            ),
        })
        overall_ok = False
    else:
        if not _is_process_running("obs64.exe"):
            ok_obs_launch, msg_obs_launch = _launch_app_safe("obs")
            results.append({"step": "OBS Başlatma", "ok": ok_obs_launch, "detail": msg_obs_launch})
            if ok_obs_launch:
                # OBS WebSocket ayağa kalkana kadar en fazla 12 sn bekle
                for _ in range(12):
                    time.sleep(1.0)
                    st = obs_client.get_status()
                    if st.get("connected"):
                        break

        obs_res = obs_client.start_stream_routine(
            scene_name=str(preset.get("scene_name") or ""),
            mic_input_name=str(preset.get("mic_input_name") or ""),
            desktop_input_name=str(preset.get("desktop_input_name") or ""),
            mute_mic=bool(preset.get("mute_mic", True)),
            start_stream=bool(preset.get("start_stream", True)),
        )
        if obs_res.get("steps"):
            for s in obs_res["steps"]:
                results.append({
                    "step": s.get("step", "OBS"),
                    "ok": bool(s.get("ok", False)),
                    "detail": s.get("comment") or ("Tamamlandı" if s.get("ok") else "Başarısız"),
                })
        if not obs_res.get("ok", False):
            overall_ok = False
            if obs_res.get("error"):
                results.append({
                    "step": "OBS Bağlantı",
                    "ok": False,
                    "detail": str(obs_res["error"]),
                })

    # 2) Spotify aç + çalma listesini başlat
    playlist_name = str(preset.get("spotify_playlist") or "").strip()
    if preset.get("open_spotify", True):
        was_running = _is_process_running("Spotify.exe")
        if not was_running:
            ok_sp_launch, msg_sp_launch = _launch_app_safe("spotify")
            results.append({"step": "Spotify Başlatma", "ok": ok_sp_launch, "detail": msg_sp_launch})
            if ok_sp_launch:
                time.sleep(3.5)

        if playlist_name:
            sp_client = state.spotify
            if sp_client is None:
                overall_ok = False
                results.append({
                    "step": "Spotify Playlist",
                    "ok": False,
                    "detail": "Spotify istemcisi yüklü değil.",
                })
            else:
                pl_res = sp_client.play_playlist(playlist_name)
                if not pl_res.get("ok") and not was_running:
                    # Spotify cihazı henüz aktif olmadıysa kısa bekleyip 1 kez daha dene
                    time.sleep(2.5)
                    pl_res = sp_client.play_playlist(playlist_name)
                ok_pl = bool(pl_res.get("ok", False))
                if not ok_pl:
                    overall_ok = False
                results.append({
                    "step": "Spotify Playlist",
                    "ok": ok_pl,
                    "detail": str(pl_res.get("message") or pl_res.get("error") or playlist_name),
                })

    summary_lines = [
        f"{'✓' if r['ok'] else '✗'} {r['step']}: {r['detail']}"
        for r in results
    ]
    return {
        "ok": overall_ok,
        "steps": results,
        "message": "\n".join(summary_lines) if summary_lines else "Çalıştırılacak yayın adımı yok.",
    }


@router.get("/preset")
async def get_stream_preset_endpoint() -> dict[str, Any]:
    preset = load_stream_preset()
    return {"ok": True, "preset": public_preset_view(preset)}


@router.post("/preset")
@router.put("/preset")
async def update_stream_preset_endpoint(body: StreamPresetUpdateRequest) -> dict[str, Any]:
    saved = save_stream_preset(body.model_dump(exclude_none=True))
    return {"ok": True, "preset": public_preset_view(saved)}


@router.get("/status")
async def stream_status_endpoint() -> dict[str, Any]:
    preset = load_stream_preset()
    obs_cfg = read_local_obs_ws_config()
    obs_client = ObsWebSocketClient(
        host=str(preset.get("obs_host") or "127.0.0.1"),
        port=int(preset.get("obs_port") or 4455),
        password=str(preset.get("obs_password") or ""),
    )
    obs_status = await asyncio.to_thread(obs_client.get_status)
    return {
        "ok": True,
        "obs_ws_enabled_in_config": obs_cfg.get("server_enabled"),
        "obs": obs_status,
        "preset": public_preset_view(preset),
    }


@router.post("/start")
async def start_stream_endpoint(state: AppState = Depends(get_app_state)) -> dict[str, Any]:
    res = await asyncio.to_thread(execute_stream_start, state)
    state.log_command(source="api", command="stream:start", result=res)
    await state.event_bus.publish("command.stream_start", res, source="api")
    return res
