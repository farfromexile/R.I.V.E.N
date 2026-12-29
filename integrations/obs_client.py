"""OBS Studio WebSocket v5 hafif istemcisi.

Ekstra bağımlılık gerektirmez; proje ortamındaki `websockets` paketini kullanır.
Yalnızca ilgili sahneye geçer, belirtilen mikrofon girişini susturur (masaüstü
sesine dokunmaz) ve yayını başlatıp durdurabilir.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

try:
    import websockets
except ImportError:  # pragma: no cover
    websockets = None  # type: ignore[assignment]


class ObsWebSocketClient:
    """OBS Studio 28+ WebSocket v5 istemcisi."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4455,
        password: str = "",
        timeout: float = 6.0,
    ) -> None:
        self.host = (host or "127.0.0.1").strip()
        self.port = int(port or 4455)
        self.password = password or ""
        self.timeout = float(timeout)

    @property
    def url(self) -> str:
        return f"ws://{self.host}:{self.port}"

    @staticmethod
    def compute_auth(password: str, salt: str, challenge: str) -> str:
        secret = base64.b64encode(
            hashlib.sha256((password + salt).encode("utf-8")).digest()
        ).decode("ascii")
        auth = base64.b64encode(
            hashlib.sha256((secret + challenge).encode("utf-8")).digest()
        ).decode("ascii")
        return auth

    async def _run_batch(self, requests: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        if websockets is None:
            raise RuntimeError("websockets paketi kurulu değil.")

        results: list[dict[str, Any]] = []
        async with websockets.connect(self.url, open_timeout=self.timeout, close_timeout=2.0) as ws:
            # 1) Hello (op=0)
            hello_raw = await asyncio.wait_for(ws.recv(), timeout=self.timeout)
            hello = json.loads(hello_raw)
            if hello.get("op") != 0:
                raise RuntimeError(f"Beklenmeyen OBS Hello yanıtı: {hello}")

            identify_data: dict[str, Any] = {"rpcVersion": 1}
            auth_info = (hello.get("d") or {}).get("authentication")
            if auth_info:
                if not self.password:
                    raise RuntimeError("OBS WebSocket parola istiyor ancak parola girilmemiş.")
                identify_data["authentication"] = self.compute_auth(
                    self.password,
                    str(auth_info.get("salt", "")),
                    str(auth_info.get("challenge", "")),
                )

            # 2) Identify (op=1)
            await ws.send(json.dumps({"op": 1, "d": identify_data}))
            identified_raw = await asyncio.wait_for(ws.recv(), timeout=self.timeout)
            identified = json.loads(identified_raw)
            if identified.get("op") != 2:
                raise RuntimeError(f"OBS WebSocket kimlik doğrulama başarısız: {identified}")

            # 3) Sıralı Request (op=6)
            for req_type, req_data in requests:
                req_id = uuid.uuid4().hex
                payload: dict[str, Any] = {
                    "op": 6,
                    "d": {
                        "requestType": req_type,
                        "requestId": req_id,
                    },
                }
                if req_data:
                    payload["d"]["requestData"] = req_data
                await ws.send(json.dumps(payload))

                while True:
                    resp_raw = await asyncio.wait_for(ws.recv(), timeout=self.timeout)
                    resp = json.loads(resp_raw)
                    if resp.get("op") == 7 and (resp.get("d") or {}).get("requestId") == req_id:
                        results.append(resp.get("d") or {})
                        break
        return results

    def _exec(self, requests: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        return asyncio.run(self._run_batch(requests))

    def get_status(self) -> dict[str, Any]:
        if websockets is None:
            return {"ok": False, "connected": False, "error": "websockets paketi eksik"}
        try:
            res = self._exec([
                ("GetStreamStatus", {}),
                ("GetCurrentProgramScene", {}),
                ("GetSceneList", {}),
                ("GetInputList", {}),
            ])
            stream_data = res[0].get("responseData") or {}
            cur_scene = (res[1].get("responseData") or {}).get("currentProgramSceneName", "")
            scenes = [s.get("sceneName", "") for s in (res[2].get("responseData") or {}).get("scenes", [])]
            inputs = [
                {
                    "name": inp.get("inputName", ""),
                    "kind": inp.get("inputKind", ""),
                }
                for inp in (res[3].get("responseData") or {}).get("inputs", [])
            ]
            return {
                "ok": True,
                "connected": True,
                "streaming": bool(stream_data.get("outputActive", False)),
                "current_scene": cur_scene,
                "scenes": scenes,
                "inputs": inputs,
            }
        except Exception as exc:
            return {"ok": False, "connected": False, "error": str(exc)}

    def start_stream_routine(
        self,
        *,
        scene_name: str = "",
        mic_input_name: str = "",
        desktop_input_name: str = "",
        mute_mic: bool = True,
        start_stream: bool = True,
    ) -> dict[str, Any]:
        """OBS'te mikrofonu susturur, masaüstü sesini açık bırakır, sahneye geçer ve yayını başlatır."""
        if websockets is None:
            return {"ok": False, "error": "websockets paketi kurulu değil."}

        steps: list[dict[str, Any]] = []
        reqs: list[tuple[str, dict[str, Any]]] = []
        req_labels: list[str] = []

        if mute_mic and mic_input_name:
            reqs.append(("SetInputMute", {"inputName": mic_input_name, "inputMuted": True}))
            req_labels.append(f"Mikrofon susturuldu ({mic_input_name})")

        if desktop_input_name:
            reqs.append(("SetInputMute", {"inputName": desktop_input_name, "inputMuted": False}))
            req_labels.append(f"Masaüstü sesi açık ({desktop_input_name})")

        if scene_name:
            reqs.append(("SetCurrentProgramScene", {"sceneName": scene_name}))
            req_labels.append(f"Sahne açıldı ({scene_name})")

        if start_stream:
            reqs.append(("StartStream", {}))
            req_labels.append("Yayın başlatıldı")

        if not reqs:
            return {"ok": False, "error": "Uygulanacak OBS adımı tanımlı değil."}

        try:
            responses = self._exec(reqs)
            all_ok = True
            for label, resp in zip(req_labels, responses):
                rs = resp.get("requestStatus") or {}
                ok = bool(rs.get("result", False))
                code = rs.get("code")
                # StartStream zaten aktifse (code 500 = OutputRunning) başarılı say
                if not ok and code == 500 and "Yayın başlatıldı" in label:
                    ok = True
                    label = "Yayın zaten aktif"
                if not ok:
                    all_ok = False
                steps.append({
                    "step": label,
                    "ok": ok,
                    "comment": rs.get("comment", ""),
                })
            return {"ok": all_ok, "steps": steps}
        except Exception as exc:
            return {
                "ok": False,
                "error": f"OBS WebSocket bağlantı hatası ({self.url}): {exc}",
                "steps": steps,
            }


def read_local_obs_ws_config() -> dict[str, Any]:
    """Kullanıcının yerel AppData OBS WebSocket ayarlarını salt-okunur okur."""
    cfg_path = Path.home() / "AppData" / "Roaming" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    if not cfg_path.exists():
        return {}
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
