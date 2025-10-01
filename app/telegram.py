from typing import Optional, Dict, Any

import requests

from .config import settings

API_BASE = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"


def send_message(chat_id: str, text: str, reply_markup: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Send a message to Telegram admin chat."""
    if not settings.TELEGRAM_BOT_TOKEN or not chat_id:
        return None
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    resp = requests.post(f"{API_BASE}/sendMessage", json=payload, timeout=10)
    if resp.ok:
        return resp.json()
    return None


def answer_callback_query(callback_query_id: str, text: str = "", show_alert: bool = False) -> None:
    if not settings.TELEGRAM_BOT_TOKEN:
        return
    payload = {"callback_query_id": callback_query_id, "text": text, "show_alert": show_alert}
    try:
        requests.post(f"{API_BASE}/answerCallbackQuery", json=payload, timeout=10)
    except Exception:
        pass


def edit_message_reply_markup(chat_id: str, message_id: int, reply_markup: Optional[Dict[str, Any]] = None) -> None:
    if not settings.TELEGRAM_BOT_TOKEN:
        return
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "reply_markup": reply_markup or {"inline_keyboard": []},
    }
    try:
        requests.post(f"{API_BASE}/editMessageReplyMarkup", json=payload, timeout=10)
    except Exception:
        pass


def build_order_admin_keyboard(order_id: int) -> Dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "Запросить SMS", "callback_data": f"order:{order_id}:request_sms"},
                {"text": "Оплачено", "callback_data": f"order:{order_id}:mark_paid"},
                {"text": "Отменить", "callback_data": f"order:{order_id}:cancel"},
            ]
        ]
    }
