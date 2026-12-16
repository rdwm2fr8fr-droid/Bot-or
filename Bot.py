import os
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
ETAT = Path("dernier.txt")


def envoyer(texte):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": texte},
            timeout=20,
        )
    except requests.RequestException:
        # Ne pas afficher l'erreur brute : elle contient le token
        raise SystemExit("Connexion à Telegram impossible")
    if not r.ok:
        raise SystemExit(f"Erreur Telegram : {r.status_code} {r.text}")


def main():
    if os.environ.get("TEST") == "true":
        envoyer("✅ Bot Or activé")

    # GC=F = contrat à terme sur l'or (prix un peu différent du XAUUSD)
    df = yf.Ticker("GC=F").history(period="5d", interval="15m")
    if df.empty:
        print("Pas de données")
        return

    # Garder uniquement les bougies terminées
    maintenant = pd.Timestamp.now(tz=df.index.tz)
    duree = pd.Timedelta(minutes=15)
    df = df[df.index + duree <= maintenant]

    if len(df) < 50 or maintenant - (df.index[-1] + duree) > pd.Timedelta(minutes=30):
        print("Marché fermé ou données trop anciennes")
        return

    close = df["Close"]
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    perte = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + gain / perte)).iloc[-1]

    prec = close.shift()
    tr = pd.concat(
        [df["High"] - df["Low"], (df["High"] - prec).abs(), (df["Low"] - prec).abs()],
        axis=1,
    ).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]

    haut = ema9.iloc[-2] <= ema21.iloc[-2] and ema9.iloc[-1] > ema21.iloc[-1]
    bas = ema9.iloc[-2] >= ema21.iloc[-2] and ema9.iloc[-1] < ema21.iloc[-1]

    if haut and 50 < rsi < 65:
        sens, signe, icone = "BUY", 1, "🟢"
    elif bas and 35 < rsi < 50:
        sens, signe, icone = "SELL", -1, "🔴"
    else:
        print(f"Aucun signal (RSI {rsi:.0f})")
        return

    bougie = str(df.index[-1])
    if ETAT.exists() and ETAT.read_text() == bougie:
        print("Signal déjà envoyé")
        return

    prix = close.iloc[-1]
    envoyer(
        f"📊 Signal {sens} {icone}\n"
        f"Actif : OR (GC=F)\n"
        f"Prix : {prix:.2f}\n"
        f"SL : {prix - signe * 1.5 * atr:.2f}\n"
        f"TP : {prix + signe * 3 * atr:.2f}\n"
        f"RSI : {rsi:.0f} | Timeframe : 15m\n"
        f"⚠️ Signal indicatif, pas un conseil financier."
    )
    ETAT.write_text(bougie)


if __name__ == "__main__":
    main()
