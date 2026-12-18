"use client";

import { useParams } from "next/navigation";
import ChannelsView from "../ChannelsView";

export default function ChannelDetailPage() {
  const { id } = useParams<{ id: string }>();
  return <ChannelsView channelId={Number(id)} />;
}
