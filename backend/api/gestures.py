"""El Hareketi (Air Gestures) yönetimi, kamera seçimi ve jest eşleştirme API uçları."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.auth import verify_bearer_token

router = APIRouter(
    prefix="/api/gestures",
    tags=["gestures"],
    dependencies=[Depends(verify_bearer_token)],
)

_service: Any = None


def get_gesture_service() -> Any:
    global _service
    if _service is None:
        from vision.gesture_service import GestureService

        _service = GestureService()
    return _service


class GestureStartRequest(BaseModel):
    camera_index: int | None = None
    camera_name: str | None = None


class GestureMappingUpdateRequest(BaseModel):
    camera_index: int | None = None
    camera_name: str | None = None
    mappings: dict[str, dict[str, Any]] = Field(default_factory=dict)


@router.get("/cameras")
async def list_available_cameras() -> dict[str, Any]:
    svc = get_gesture_service()
    cams = await asyncio.to_thread(svc.get_cameras)
    return {"cameras": cams}


@router.get("/status")
async def gesture_status() -> dict[str, Any]:
    svc = get_gesture_service()
    return svc.get_status()


@router.get("/mappings")
async def get_gesture_mappings() -> dict[str, Any]:
    svc = get_gesture_service()
    return svc.get_mappings()


@router.put("/mappings")
@router.post("/mappings")
async def update_gesture_mappings(body: GestureMappingUpdateRequest) -> dict[str, Any]:
    svc = get_gesture_service()
    return svc.update_mappings(
        mappings=body.mappings,
        camera_index=body.camera_index,
        camera_name=body.camera_name,
    )


@router.post("/start")
async def start_gestures(body: GestureStartRequest | None = None) -> dict[str, Any]:
    svc = get_gesture_service()
    cam_idx = body.camera_index if body else None
    cam_name = body.camera_name if body else None
    return svc.start(camera_index=cam_idx, camera_name=cam_name)


@router.post("/stop")
async def stop_gestures() -> dict[str, Any]:
    svc = get_gesture_service()
    return await asyncio.to_thread(svc.stop)


@router.post("/test/{gesture_id}")
async def test_gesture_action(gesture_id: str) -> dict[str, Any]:
    svc = get_gesture_service()
    return await asyncio.to_thread(svc.execute_action, gesture_id)
