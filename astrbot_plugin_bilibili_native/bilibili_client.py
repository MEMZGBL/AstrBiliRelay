import json
import time
from typing import Any

import aiohttp

from .wbi import extract_key, sign_params

API_NAV = "https://api.bilibili.com/x/web-interface/nav"
API_SESSIONS = "https://api.vc.bilibili.com/session_svr/v1/session_svr/get_sessions"
API_MESSAGES = "https://api.vc.bilibili.com/svr_sync/v1/svr_sync/fetch_session_msgs"
API_SEND = "https://api.vc.bilibili.com/web_im/v1/web_im/send_msg"


class BilibiliApiError(RuntimeError):
    pass


class BilibiliClient:
    def __init__(
        self,
        sessdata: str,
        bili_jct: str,
        user_agent: str,
        device_id: str = "",
        timeout: int = 30,
    ):
        self.sessdata = sessdata
        self.bili_jct = bili_jct
        self.user_agent = user_agent
        self.device_id = device_id
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.session: aiohttp.ClientSession | None = None
        self.self_uid: int | None = None
        self.img_key = ""
        self.sub_key = ""

    async def __aenter__(self):
        await self.open()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.close()

    async def open(self):
        if self.session:
            return
        headers = {
            "User-Agent": self.user_agent,
            "Referer": "https://www.bilibili.com/",
            "Origin": "https://www.bilibili.com",
        }
        cookies = {
            "SESSDATA": self.sessdata,
            "bili_jct": self.bili_jct,
        }
        self.session = aiohttp.ClientSession(
            headers=headers,
            cookies=cookies,
            timeout=self.timeout,
        )

    async def close(self):
        if self.session:
            await self.session.close()
            self.session = None

    def _require_session(self) -> aiohttp.ClientSession:
        if not self.session:
            raise BilibiliApiError("client is not opened")
        return self.session

    async def _json(self, method: str, url: str, **kwargs) -> dict[str, Any]:
        session = self._require_session()
        async with session.request(method, url, **kwargs) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise BilibiliApiError(f"HTTP {resp.status}: {text[:200]}")
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise BilibiliApiError(f"invalid JSON: {text[:200]}") from exc
        if data.get("code") not in (0, None):
            raise BilibiliApiError(f"API code={data.get('code')} message={data.get('message')}")
        return data

    async def login_info(self) -> dict[str, Any]:
        data = await self._json("GET", API_NAV)
        payload = data.get("data") or {}
        if not payload.get("isLogin"):
            raise BilibiliApiError("Bilibili cookie is not logged in")
        self.self_uid = int(payload.get("mid") or 0)
        wbi_img = payload.get("wbi_img") or {}
        self.img_key = extract_key(wbi_img.get("img_url", ""))
        self.sub_key = extract_key(wbi_img.get("sub_url", ""))
        return payload

    def _signed(self, params: dict[str, Any]) -> dict[str, Any]:
        if self.img_key and self.sub_key:
            return sign_params(params, self.img_key, self.sub_key)
        return params

    async def get_sessions(self, begin_ts: int) -> list[dict[str, Any]]:
        params = {
            "session_type": 1,
            "group_fold": 1,
            "unfollow_fold": 0,
            "sort_rule": 2,
            "build": 0,
            "mobi_app": "web",
            "begin_ts": begin_ts,
        }
        data = await self._json("GET", API_SESSIONS, params=self._signed(params))
        payload = data.get("data") or {}
        return list(payload.get("session_list") or [])

    async def fetch_messages(
        self,
        talker_id: int,
        session_type: int = 1,
        begin_seqno: int = 0,
        size: int = 20,
    ) -> list[dict[str, Any]]:
        params = {
            "talker_id": talker_id,
            "session_type": session_type,
            "begin_seqno": begin_seqno,
            "size": size,
            "sender_device_id": self.device_id,
            "build": 0,
            "mobi_app": "web",
        }
        data = await self._json("GET", API_MESSAGES, params=self._signed(params))
        payload = data.get("data") or {}
        return list(payload.get("messages") or [])

    async def send_text(self, receiver_id: int, text: str, session_type: int = 1) -> dict[str, Any]:
        if not self.self_uid:
            raise BilibiliApiError("self uid is unknown")
        now_ms = int(time.time() * 1000)
        content = json.dumps({"content": text}, ensure_ascii=False)
        form = {
            "msg[sender_uid]": str(self.self_uid),
            "msg[receiver_id]": str(receiver_id),
            "msg[receiver_type]": str(session_type),
            "msg[msg_type]": "1",
            "msg[msg_status]": "0",
            "msg[content]": content,
            "msg[timestamp]": str(now_ms),
            "msg[new_face_version]": "0",
            "msg[dev_id]": self.device_id,
            "from_firework": "0",
            "build": "0",
            "mobi_app": "web",
            "csrf_token": self.bili_jct,
            "csrf": self.bili_jct,
        }
        return await self._json("POST", API_SEND, data=form)
