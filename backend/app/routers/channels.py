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


@router.patch("/{channel_id}", response_model=ChannelOut)
async def patch_channel(channel_id: int, payload: dict, db: AsyncSession = Depends(get_db)):
    ch = await db.get(Channel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found")
    for field in ("name", "language", "tts_provider", "voice_id", "style_prompt"):
        if field in payload:
            setattr(ch, field, payload[field])
    await db.commit()
    await db.refresh(ch)
    return ch