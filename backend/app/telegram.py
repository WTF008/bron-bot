"""Telegram Bot API bilan ishlash uchun yengil async klient (httpx)."""

import asyncio
import itertools
import json
import logging
from typing import Any

import httpx

from .config import BOT_TOKEN, TELEGRAM_DRY_RUN

log = logging.getLogger("telegram")

API = f"https://api.telegram.org/bot{BOT_TOKEN}"

# Testlar uchun: DRY_RUN rejimida yuborilgan barcha so'rovlar shu yerga yoziladi
SENT: list[dict[str, Any]] = []
_fake_ids = itertools.count(1000)

_client: httpx.AsyncClient | None = None
# Telegram limiti ~30 xabar/soniya — bir vaqtda 15 tadan ko'p yubormaymiz
_send_sem = asyncio.Semaphore(15)


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=10.0))
    return _client


async def close() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def call(method: str, **params: Any) -> Any:
    params = {k: v for k, v in params.items() if v is not None}
    for key in ("reply_markup", "commands", "menu_button"):
        if key in params and not isinstance(params[key], str):
            params[key] = json.dumps(params[key], ensure_ascii=False)

    if TELEGRAM_DRY_RUN:
        SENT.append({"method": method, **params})
        log.info("[dry-run] %s %s", method, {k: v for k, v in params.items() if k != "text"})
        if method in ("sendMessage", "editMessageText"):
            return {"message_id": next(_fake_ids)}
        return True

    async with _send_sem:
        for attempt in range(3):
            try:
                r = await _get_client().post(f"{API}/{method}", data=params)
                data = r.json()
            except Exception as e:  # tarmoq xatosi
                log.warning("Telegram %s xato: %s", method, e)
                await asyncio.sleep(1 + attempt)
                continue
            if data.get("ok"):
                return data.get("result")
            code = data.get("error_code")
            if code == 429:
                retry = data.get("parameters", {}).get("retry_after", 1)
                await asyncio.sleep(min(retry, 10))
                continue
            # 400 "message is not modified", 403 "bot was blocked" va h.k. — qayta urinmaymiz
            log.info("Telegram %s rad etdi: %s", method, data.get("description"))
            return None
    return None


async def send_message(chat_id: int | str, text: str, reply_markup: dict | None = None) -> dict | None:
    return await call(
        "sendMessage",
        chat_id=chat_id,
        text=text,
        parse_mode="HTML",
        disable_web_page_preview="true",
        reply_markup=reply_markup,
    )


async def edit_message_text(
    chat_id: int | str, message_id: int, text: str, reply_markup: dict | None = None
) -> Any:
    return await call(
        "editMessageText",
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        parse_mode="HTML",
        disable_web_page_preview="true",
        reply_markup=reply_markup,
    )


async def answer_callback(callback_id: str, text: str = "", show_alert: bool = False) -> Any:
    return await call(
        "answerCallbackQuery",
        callback_query_id=callback_id,
        text=text[:200],
        show_alert="true" if show_alert else "false",
    )


# ---- Klaviatura yordamchilari ----

def kb(*rows: list[dict]) -> dict:
    return {"inline_keyboard": [row for row in rows if row]}


def btn(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


def url_btn(text: str, url: str) -> dict:
    return {"text": text, "url": url}


def webapp_btn(text: str, url: str) -> dict:
    return {"text": text, "web_app": {"url": url}}
