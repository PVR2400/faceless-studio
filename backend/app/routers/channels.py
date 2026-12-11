"""Channels router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Channel
from ..schemas import ChannelCreate, ChannelOut

router = APIRouter(prefix="/channels", tags=["channels"])


@router.post("", response_model=ChannelOut, status_code=201)
async def create_channel(payload: ChannelCreate, db: AsyncSession = Depends(get_db)):
    ch = Channel(
        name=payload.name,
        language=payload.language,
        tts_provider=payload.tts_provider,
        voice_id=payload.voice_id,
        style_prompt=payload.style_prompt,
    )
    db.add(ch)
    await db.commit()
    await db.refresh(ch)
    return ch


@router.get("", response_model=list[ChannelOut])
async def list_channels(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Channel).order_by(Channel.created_at))
    return list(result.scalars().all())