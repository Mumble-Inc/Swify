from fastapi import APIRouter, Depends

from app.deps import get_voice_service
from app.schemas.requests import VoiceRecordingRequest, VoiceTranscriptRequest
from app.services.voice_service import VoiceService

router = APIRouter()


@router.post("/{session_id}/voice/recording")
async def voice_recording(
    session_id: str,
    body: VoiceRecordingRequest,
    service: VoiceService = Depends(get_voice_service),
) -> dict:
    return await service.recording_state(session_id, recording=body.recording)


@router.post("/{session_id}/voice/transcript")
async def voice_transcript(
    session_id: str,
    body: VoiceTranscriptRequest,
    service: VoiceService = Depends(get_voice_service),
) -> dict:
    result = await service.submit_transcript(
        session_id,
        transcript=body.transcript,
        is_final=body.is_final,
        auto_start=body.auto_start,
    )
    if result.get("task") is not None:
        result["task"] = result["task"].model_dump(mode="json")
    return result
