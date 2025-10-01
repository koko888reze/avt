import os
from typing import Optional

from fastapi import FastAPI, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from .config import settings
from .db import Base, engine, get_db
from .models import Bus, Order
from .telegram import (
    send_message,
    build_order_admin_keyboard,
    answer_callback_query,
    edit_message_reply_markup,
)

app = FastAPI(title="AVTOBUS Poland")

BASE_DIR = os.path.dirname(__file__)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    # Seed example buses
    db = next(get_db())
    try:
        if db.query(Bus).count() == 0:
            buses = [
                Bus(
                    title="MAN Lion's Coach 2018",
                    description="Комфортабельный автобус, 55 мест.",
                    price=350000,
                    location="Warszawa",
                    image_url="https://picsum.photos/seed/man/800/400",
                ),
                Bus(
                    title="Setra S 416 GT-HD 2016",
                    description="Отличное состояние, евро 6.",
                    price=420000,
                    location="Kraków",
                    image_url="https://picsum.photos/seed/setra/800/400",
                ),
                Bus(
                    title="Mercedes-Benz Tourismo 2015",
                    description="Надежный автобус для дальних поездок.",
                    price=390000,
                    location="Gdańsk",
                    image_url="https://picsum.photos/seed/merc/800/400",
                ),
            ]
            db.add_all(buses)
            db.commit()
    finally:
        db.close()


@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    buses = db.query(Bus).all()
    return templates.TemplateResponse("index.html", {"request": request, "buses": buses})


@app.get("/bus/{bus_id}", response_class=HTMLResponse)
def bus_detail(bus_id: int, request: Request, db: Session = Depends(get_db)):
    bus = db.get(Bus, bus_id)
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    return templates.TemplateResponse("bus_detail.html", {"request": request, "bus": bus})


@app.post("/order")
def create_order(
    request: Request,
    bus_id: int = Form(...),
    customer_name: str = Form(...),
    phone: str = Form(...),
    email: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    bus = db.get(Bus, bus_id)
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")

    order = Order(
        bus_id=bus_id,
        customer_name=customer_name,
        phone=phone,
        email=email,
        status="pending_payment",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    # Notify admin via Telegram
    text = (
        f"🚌 Новый заказ #{order.id}\n"
        f"Модель: <b>{bus.title}</b>\n"
        f"Цена: {bus.price} PLN\n"
        f"Клиент: {customer_name}\n"
        f"Телефон: {phone}\n"
        f"Email: {email or '-'}\n\n"
        f"Статус: {order.status}"
    )
    if settings.TELEGRAM_ADMIN_CHAT_ID:
        resp = send_message(
            settings.TELEGRAM_ADMIN_CHAT_ID,
            text,
            reply_markup=build_order_admin_keyboard(order.id),
        )
        if resp and resp.get("ok"):
            result = resp.get("result", {})
            order.telegram_message_id = result.get("message_id")
            chat = result.get("chat", {})
            order.telegram_chat_id = str(chat.get("id")) if chat else None
            db.add(order)
            db.commit()

    return RedirectResponse(url=f"/order/{order.id}", status_code=303)


@app.get("/order/{order_id}", response_class=HTMLResponse)
def order_status(order_id: int, request: Request, db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    bus = db.get(Bus, order.bus_id)
    return templates.TemplateResponse(
        "order_status.html", {"request": request, "order": order, "bus": bus}
    )


@app.post("/order/{order_id}/sms")
def submit_sms(order_id: int, sms_code: str = Form(...), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    order.sms_code = sms_code
    order.status = "sms_provided"
    db.add(order)
    db.commit()

    # Notify admin in Telegram
    if settings.TELEGRAM_ADMIN_CHAT_ID:
        msg = f"🔐 Код из SMS для заказа #{order.id}: <b>{sms_code}</b>"
        send_message(settings.TELEGRAM_ADMIN_CHAT_ID, msg)

    return RedirectResponse(url=f"/order/{order.id}", status_code=303)


@app.post("/telegram/webhook/{token}")
async def telegram_webhook(token: str, update: dict, db: Session = Depends(get_db)):
    # Basic token check for the webhook path
    if token != settings.TELEGRAM_BOT_TOKEN or not token:
        return JSONResponse(status_code=403, content={"ok": False})

    callback = update.get("callback_query")
    if callback:
        data = callback.get("data", "")
        cq_id = callback.get("id")
        message = callback.get("message", {})
        chat = message.get("chat", {})
        chat_id = str(chat.get("id")) if chat else None
        message_id = message.get("message_id")

        parts = data.split(":")
        if len(parts) == 3 and parts[0] == "order":
            try:
                order_id = int(parts[1])
            except ValueError:
                order_id = None
            action = parts[2]

            if order_id is not None:
                order = db.get(Order, order_id)
                if not order:
                    if cq_id:
                        answer_callback_query(cq_id, "Заказ не найден", show_alert=True)
                    return {"ok": True}

                if action == "request_sms":
                    order.status = "sms_requested"
                    db.add(order)
                    db.commit()
                    if cq_id:
                        answer_callback_query(cq_id, "На сайте появилось поле для кода SMS")
                elif action == "mark_paid":
                    order.status = "paid"
                    db.add(order)
                    db.commit()
                    if cq_id:
                        answer_callback_query(cq_id, "Заказ отмечен как оплаченный ✅")
                    if chat_id and message_id:
                        edit_message_reply_markup(chat_id, message_id, reply_markup={"inline_keyboard": []})
                elif action == "cancel":
                    order.status = "cancelled"
                    db.add(order)
                    db.commit()
                    if cq_id:
                        answer_callback_query(cq_id, "Заказ отменён")
                    if chat_id and message_id:
                        edit_message_reply_markup(chat_id, message_id, reply_markup={"inline_keyboard": []})

        return {"ok": True}

    # Ignore plain messages for now
    return {"ok": True}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
