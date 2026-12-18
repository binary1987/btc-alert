#!/usr/bin/env python3
import os
import json
import smtplib
from email.mime.text import MIMEText

from report import get_market_chart, send_telegram, write_text_atomic

STATE_FILE = "last_threshold.txt"
SHARED_PRICE_FILE = "shared_price_history.json"
STEP = 1000
SHARED_HISTORY_DAYS = 15  # margen de sobra, price_move_alert.py necesita al menos 8


def current_threshold(price):
    return int(price // STEP) * STEP


def read_last_threshold():
    """
    Ultimo escalon notificado, o None si no hay (primera vez) o el archivo esta
    vacio/corrupto: en ese caso se avisa en el log y el bot se recalibra solo
    en esta ejecucion en vez de quedarse roto para siempre.
    """
    if not os.path.exists(STATE_FILE):
        return None
    try:
        with open(STATE_FILE) as f:
            return int(f.read().strip())
    except ValueError:
        print(f"Aviso: {STATE_FILE} vacío o corrupto, se vuelve a calibrar el escalón sin avisar")
        return None


def write_last_threshold(value):
    write_text_atomic(STATE_FILE, str(value))


def write_shared_price_history(daily_closes):
    """
    Guarda los ultimos dias de precio en un archivo compartido, para que
    price_move_alert.py no tenga que volver a llamar a la API de CoinGecko.
    """
    write_text_atomic(SHARED_PRICE_FILE, json.dumps(daily_closes[-SHARED_HISTORY_DAYS:]))


def send_email(msg):
    user = os.environ.get("EMAIL_USER")
    pwd = os.environ.get("EMAIL_PASS")
    to = os.environ.get("EMAIL_TO", user)
    if not user or not pwd:
        return
    mail = MIMEText(msg)
    mail["Subject"] = "Alerta BTC"
    mail["From"] = user
    mail["To"] = to
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
        s.login(user, pwd)
        s.sendmail(user, [to], mail.as_string())


def main():
    prices, _ = get_market_chart(days=365)
    daily_closes = [p for _, p in prices]
    if not daily_closes:
        raise RuntimeError("CoinGecko devolvió una lista de precios vacía")
    price = daily_closes[-1]

    write_shared_price_history(daily_closes)

    threshold = current_threshold(price)
    last = read_last_threshold()

    print(f"Precio actual: {price} | Escalon actual: {threshold} | Ultimo notificado: {last}")

    if last is None:
        write_last_threshold(threshold)
        return

    if threshold != last:
        if threshold > last:
            msg = f"🟠 BTC 📈 a {threshold:,} $ (actual: {price:,.0f} $)"
        else:
            msg = f"🟠 BTC 📉 de {last:,} $ (actual: {price:,.0f} $)"
        print("AVISO:", msg)
        send_telegram(msg)
        # El email es secundario: si falla (Gmail, red) no debe impedir que
        # se guarde el escalon, porque Telegram ya ha salido y se duplicaria
        # el aviso en la siguiente ejecucion.
        try:
            send_email(msg)
        except Exception as e:
            print(f"Aviso: no se pudo enviar el email ({e})")
        write_last_threshold(threshold)


if __name__ == "__main__":
    main()
