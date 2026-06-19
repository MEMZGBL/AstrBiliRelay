import asyncio
import json
import time
from typing import Any

from astrbot.api import logger
from astrbot.api.event import MessageChain
from astrbot.api.message_components import Plain
from astrbot.api.platform import (
    AstrBotMessage,
    MessageMember,
    MessageType,
    Platform,
    PlatformMetadata,
    register_platform_adapter,
)
from astrbot.core.platform.message_session import MessageSesion

from .bilibili_client import BilibiliApiError, BilibiliClient
from .bilibili_event import BilibiliMessageEvent


DEFAULT_CONFIG = {
    "id": "bilibili_dm",
    "type": "bilibili_native",
    "enable": False,
    "SESSDATA": "",
    "bili_jct": "",
    "device_id": "",
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "polling_interval": 5,
    "message_batch_size": 20,
    "ignore_self_message": True,
}

CONFIG_METADATA = {
    "SESSDATA": {
        "description": "SESSDATA",
        "type": "string",
        "hint": "Bilibili login cookie. Keep it secret.",
    },
    "bili_jct": {
        "description": "bili_jct",
        "type": "string",
        "hint": "Bilibili CSRF cookie. Keep it secret.",
    },
    "device_id": {
        "description": "Device ID",
        "type": "string",
        "hint": "Any stable UUID-like string.",
    },
    "polling_interval": {
        "description": "Polling interval seconds",
        "type": "int",
        "hint": "Default 5 seconds.",
    },
}


def _timestamp(raw: Any) -> int:
    try:
        value = int(float(raw))
    except Exception:
        return int(time.time())
    if value > 10**12:
        value //= 1000
    return value


def _parse_text_message(raw: dict[str, Any]) -> str:
    if raw.get("msg_type") != 1:
        return ""
    content = raw.get("content") or ""
    if isinstance(content, dict):
        return str(content.get("content") or "")
    if isinstance(content, str):
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                return str(data.get("content") or "")
        except json.JSONDecodeError:
            return content
    return ""


@register_platform_adapter(
    "bilibili_native",
    "Native Bilibili private message adapter",
    default_config_tmpl=DEFAULT_CONFIG,
    config_metadata=CONFIG_METADATA,
    support_streaming_message=False,
    adapter_display_name="Bilibili Native",
)
class BilibiliNativeAdapter(Platform):
    def __init__(
        self,
        platform_config: dict,
        platform_settings: dict,
        event_queue: asyncio.Queue,
    ):
        super().__init__(platform_config, event_queue)
        self.settings = platform_settings
        self.client: BilibiliClient | None = None
        self._running = False
        self._self_uid = 0
        self._last_seq: dict[int, int] = {}

    def meta(self) -> PlatformMetadata:
        return PlatformMetadata(
            name="bilibili_native",
            description="Native Bilibili private message adapter",
            id=self.config.get("id", "bilibili_dm"),
            default_config_tmpl={**DEFAULT_CONFIG, **self.config},
            adapter_display_name="Bilibili Native",
            support_streaming_message=False,
        )

    async def run(self) -> None:
        if not self.config.get("SESSDATA") or not self.config.get("bili_jct"):
            logger.error("[BilibiliNative] Missing SESSDATA or bili_jct")
            return
        self.client = BilibiliClient(
            sessdata=self.config["SESSDATA"],
            bili_jct=self.config["bili_jct"],
            user_agent=self.config.get("user_agent") or DEFAULT_CONFIG["user_agent"],
            device_id=self.config.get("device_id", ""),
        )
        await self.client.open()
        try:
            info = await self.client.login_info()
        except Exception as exc:
            logger.error(f"[BilibiliNative] Login failed: {exc}")
            await self.client.close()
            return

        self._self_uid = int(info.get("mid") or 0)
        self.client_self_id = str(self._self_uid)
        self._running = True
        begin_ts = int(time.time())
        logger.info(f"[BilibiliNative] Logged in as UID {self._self_uid}")

        while self._running:
            try:
                await self._poll_once(begin_ts)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(f"[BilibiliNative] Poll failed: {exc}")
            await asyncio.sleep(int(self.config.get("polling_interval", 5)))

    async def terminate(self) -> None:
        self._running = False
        if self.client:
            await self.client.close()
            self.client = None

    async def _poll_once(self, begin_ts: int) -> None:
        if not self.client:
            return
        sessions = await self.client.get_sessions(begin_ts)
        for sess in sessions:
            talker_id = int(sess.get("talker_id") or 0)
            if not talker_id:
                continue
            session_type = int(sess.get("session_type") or 1)
            ack_seqno = int(sess.get("ack_seqno") or 0)
            begin_seqno = self._last_seq.get(talker_id, max(0, ack_seqno - 20))
            messages = await self.client.fetch_messages(
                talker_id=talker_id,
                session_type=session_type,
                begin_seqno=begin_seqno,
                size=int(self.config.get("message_batch_size", 20)),
            )
            for msg in sorted(messages, key=lambda item: int(item.get("msg_seqno") or 0)):
                await self._handle_message(talker_id, session_type, msg)

    async def _handle_message(
        self,
        talker_id: int,
        session_type: int,
        raw: dict[str, Any],
    ) -> None:
        seq = int(raw.get("msg_seqno") or 0)
        if seq <= self._last_seq.get(talker_id, 0):
            return
        self._last_seq[talker_id] = seq

        sender_uid = int(raw.get("sender_uid") or 0)
        if self.config.get("ignore_self_message", True) and sender_uid == self._self_uid:
            return

        text = _parse_text_message(raw)
        if not text:
            return

        message = AstrBotMessage()
        message.type = MessageType.FRIEND_MESSAGE
        message.self_id = str(self._self_uid)
        message.session_id = str(talker_id)
        message.message_id = f"bili-{talker_id}-{seq}"
        message.sender = MessageMember(user_id=str(sender_uid), nickname=str(sender_uid))
        message.message = [Plain(text)]
        message.message_str = text
        message.raw_message = raw
        message.timestamp = _timestamp(raw.get("timestamp"))

        event = BilibiliMessageEvent(
            message_str=text,
            message_obj=message,
            platform_meta=self.meta(),
            session_id=str(talker_id),
            adapter=self,
            talker_id=talker_id,
            session_type=session_type,
        )
        self.commit_event(event)

    async def send_text(self, talker_id: int, text: str, session_type: int = 1) -> None:
        if not self.client:
            raise BilibiliApiError("Bilibili client is not running")
        await self.client.send_text(talker_id, text, session_type)

    async def send_by_session(
        self,
        session: MessageSesion,
        message_chain: MessageChain,
    ) -> None:
        parts = []
        for comp in message_chain.chain:
            if isinstance(comp, Plain):
                parts.append(comp.text)
        text = "".join(parts).strip()
        if text:
            await self.send_text(int(session.session_id), text)
        await super().send_by_session(session, message_chain)
