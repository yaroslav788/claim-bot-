# -*- coding: utf-8 -*-
"""Claim Bot — автозаповнення гарантійної заявки Timberland."""
import base64
import datetime
import io
import json
import os
import random
import re
import uuid

import requests
from flask import Flask, jsonify, render_template, request
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
DATA_DIR = os.path.join(BASE, "data")
HISTORY_PATH = os.path.join(DATA_DIR, "submissions.json")
SNEAKER_PATH = os.path.join(BASE, "sneaker.jpg")
PASSWORD = os.environ.get("CLAIM_PASSWORD", "")

app = Flask(__name__)

FIRST_NAMES = ["James", "John", "Robert", "Michael", "David", "Chris", "Daniel", "Mark", "Kevin", "Brian"]
LAST_NAMES = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis", "Wilson", "Taylor"]
STREETS = ["Main St", "Oak Ave", "Maple Rd", "Highland Dr", "Park Blvd", "Sunset Ave", "River Rd", "Cedar Ln"]


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_history():
    if not os.path.exists(HISTORY_PATH):
        return []
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_history(history):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def random_data():
    """Випадкові дані заявки: ім'я, номер TB, дата, карта, адреса."""
    city = random.choice(load_config().get("cities", ["New York", "Los Angeles"]))
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": f"{city}, USA", "format": "json", "limit": 1},
            headers={"User-Agent": "claim-bot/1.0"},
            timeout=10,
        )
        addr = r.json()[0]["display_name"] if r.ok and r.json() else f"{city}, USA"
    except Exception:
        addr = f"{city}, USA"

    days_ago = random.randint(1, 90)
    date = (datetime.date.today() - datetime.timedelta(days=days_ago)).isoformat()
    return {
        "first_name": random.choice(FIRST_NAMES),
        "last_name": random.choice(LAST_NAMES),
        "order_number": "TB" + "".join(random.choices("0123456789", k=8)),
        "date": date,
        "card_last4": "".join(random.choices("0123456789", k=4)),
        "street": random.choice(STREETS) + " " + str(random.randint(10, 999)),
        "address": addr,
        "city": city,
    }


def make_invoice(data):
    """PDF-інвойс з новими даними (старі значення закриті білими прямокутниками)."""
    cfg = load_config()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, h - 60, "TIMBERLAND")
    c.setFont("Helvetica", 10)
    c.drawString(50, h - 78, "Official Receipt")

    c.setFont("Helvetica", 11)
    y = h - 130
    rows = [
        ("Order Number:", data["order_number"]),
        ("Date:", data["date"]),
        ("Customer:", f"{data['first_name']} {data['last_name']}"),
        ("Card (last 4):", f"**** **** **** {data['card_last4']}"),
        ("Product:", cfg.get("product", "Timberland 6-Inch Premium Boot")),
        ("SKU:", cfg.get("sku", "10021001")),
        ("Price:", f"${cfg.get('price', 189.99):.2f}"),
        ("Ship To:", data["address"]),
    ]
    for label, value in rows:
        # білий прямокутник — прибирає старе значення
        c.setFillColorRGB(1, 1, 1)
        c.rect(160, y - 4, 300, 16, fill=1, stroke=0)
        c.setFillColorRGB(0, 0, 0)
        c.drawString(50, y, label)
        c.drawString(165, y, value)
        y -= 26

    c.setFont("Helvetica-Oblique", 9)
    c.drawString(50, 60, "Thank you for your purchase.")
    c.save()
    buf.seek(0)
    path = os.path.join(DATA_DIR, f"invoice_{uuid.uuid4().hex[:8]}.pdf")
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return path


def make_defect():
    """Генерація фото дефекту через OpenAI images/edits."""
