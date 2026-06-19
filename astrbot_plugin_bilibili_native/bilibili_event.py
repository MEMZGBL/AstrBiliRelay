from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain
from astrbot.api.message_components import Plain
from astrbot.api.platform import AstrBotMessage, PlatformMetadata

from .bilibili_client import BilibiliApiError


class BilibiliMessageEvent(AstrMessageEvent):
    def __init__(
        self,
        message_str: str,
        message_obj: AstrBotMessage,
        platform_meta: PlatformMetadata,
        session_id: str,
        adapter,
        talker_id: int,
        session_type: int,
    ):
        super().__init__(message_str, message_obj, platform_meta, session_id)
        self.adapter = adapter
        self.talker_id = talker_id
        self.session_type = session_type

    async def send(self, message: MessageChain) -> None:
        parts: list[str] = []
        for comp in message.chain:
            if isinstance(comp, Plain):
                parts.append(comp.text)
        text = "".join(parts).strip()
        if text:
            try:
                await self.adapter.send_text(self.talker_id, text, self.session_type)
            except BilibiliApiError as exc:
                logger.warning(f"Bilibili private message send failed: {exc}")
                return
        await super().send(message)
