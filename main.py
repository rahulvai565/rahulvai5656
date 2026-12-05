import requests
import time
import json
import os
import copy
import uuid
import threading
import random
import re
import html
import unicodedata
import io
import hashlib
import pyotp
from http.server import BaseHTTPRequestHandler, HTTPServer
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None
from urllib.parse import urljoin, urlparse, parse_qs
from pymongo import MongoClient
from dotenv import load_dotenv

# Load .env from the same folder as this file (not the current working folder).
# override=True makes the .env file win over an empty value set in the panel.
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_BASE_DIR, ".env")
load_dotenv(_ENV_PATH, override=True)

# ==========================================
# Configuration (Token & Owner ID)
# ==========================================
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError(
        "TELEGRAM_BOT_TOKEN is required. Put a file named exactly .env in "
        f"{_BASE_DIR} (looked for: {_ENV_PATH}) or set TELEGRAM_BOT_TOKEN in the panel's Environment Variables."
    )
BASE_URL = f"https://api.telegram.org/bot{TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{TOKEN}/"

try:
    OWNER_ID = int(os.environ.get("OWNER_ID", "").strip())
except (TypeError, ValueError):
    raise RuntimeError("OWNER_ID must be set to a numeric Telegram user ID in .env or Replit Secrets")
BOT_USERNAME = ""
LEGACY_DB_FILE = "bot_data.json"

# ==========================================
# Default OTP group (Popular OTP Group) - used only when nothing is configured.
# ==========================================
DEFAULT_OTP_CHAT_ID = "-1004432191945"
DEFAULT_OTP_USERNAME = "@Popular_Otp_Group"
DEFAULT_OTP_LINK = "https://t.me/Popular_Otp_Group"
OTP_WORK_SERVICE_LABEL = "OTP WORK"
OTP_WORK_ICON_ID = "5456623351042694411"
# Telegram message effects. If Telegram rejects an effect on any client/account,
# the bot falls back to normal send so delivery never breaks.
# NOTE: Telegram only allows BOT accounts to use the 6 "free" effect ids below.
# Every other effect id in the Telegram app's effect picker is Premium-only,
# and a bot account can never hold Telegram Premium (regardless of whether the
# bot owner personally has Premium) - any non-free id always fails with
# "PREMIUM_ACCOUNT_REQUIRED". Only use ids from this verified set:
#   🔥 5104841245755180586   👍 5107584321108051014   👎 5104858069142078462
#   🎉 5046509860389126442   ❤️ 5159385139981059251   💩 5046589136895476101
PROFILE_MESSAGE_EFFECT_ID = "5159385139981059251"  # ❤️ Love — MY PROFILE effect
# (old value "5260350432311529401" was NOT one of the 6 free ids, so it was
# silently failing on every send and falling back to a plain message.)
# 🎉 Celebrate effect — full-screen confetti animation on OTP receive in user inbox
DEFAULT_CELEBRATION_EFFECT_ID = "5046509860389126442"
OLD_DEFAULT_CELEBRATION_EFFECT_ID = "5104841245755180586"  # old 🔥 fire default
PREV_DEFAULT_CELEBRATION_EFFECT_ID = "5717331924653965329"  # previous celebration default
# PNV25 item 7: generic "this is about a country" icon, used everywhere a
# country is referenced without one specific national flag (Traffic's
# "Countries:" line, every "SELECT COUNTRY" prompt, and the default flag
# shown next to a number/country button when no specific per-country flag
# emoji has been configured yet). Replaces the previous id everywhere it was
# hardcoded, per admin request.
DEFAULT_COUNTRY_ICON_ID = "6323305098055255968"
ALLOWED_WITHDRAWAL_METHODS = ("bKash", "Nagad", "Binance")

# ==========================================
# Premium Emoji Database
# ==========================================
def _premium_on():
    """Premium Emoji master switch (Popular Control). Default ON.

    Safe to call even during module import (before bot_settings exists).
    """
    try:
        return bool(bot_settings.get("premium_emoji_on", True))
    except Exception:
        return True


PEM_PREMIUM = {
    "ok": '<tg-emoji emoji-id="5352694861990501856">✅</tg-emoji>',
    "no": '<tg-emoji emoji-id="6267000941547885720">❌</tg-emoji>',
    "warn": '<tg-emoji emoji-id="5336944168944047463">⚠️</tg-emoji>',
    "admin": '<tg-emoji emoji-id="5353032893096567467">📊</tg-emoji>',
    "user": '<tg-emoji emoji-id="5256143829672672750">👤</tg-emoji>',
    "file": '<tg-emoji emoji-id="5352721946054268944">📁</tg-emoji>',
    "rocket": '<tg-emoji emoji-id="5352597830089347330">🚀</tg-emoji>',
    "graph": '<tg-emoji emoji-id="5352877703043258544">📊</tg-emoji>',
    "money": '<tg-emoji emoji-id="6170133172571871701">💰</tg-emoji>',
    "gift": '<tg-emoji emoji-id="5420396762189831222">🎁</tg-emoji>',
    # PNV25 item 5: custom emoji id 5337302974806922068 was meant to be a
    # premium animated 💬, but the Telegram side actually renders it as the
    # 1xBet dice/logo graphic instead - it showed up as "1xBet" in Contact
    # Support, Chat With User, OTP stats, and many other generic places that
    # have nothing to do with that brand. Disabled the premium wrapper for
    # this one entry (always plain 💬) until a verified-correct id is
    # confirmed and re-added - safe over showing a wrong brand logo.
    "msg": "\U0001F4AC",
    "gear": '<tg-emoji emoji-id="5420155432272438703">⚙️</tg-emoji>',
    "link": '<tg-emoji emoji-id="5420517437885943844">🔗</tg-emoji>',
    "trash": '<tg-emoji emoji-id="5422557736330106570">🗑</tg-emoji>',
    "upload": '<tg-emoji emoji-id="5353001161878182134">📤</tg-emoji>',
    "world": '<tg-emoji emoji-id="5336972142066047577">🌐</tg-emoji>',
    "lock": '<tg-emoji emoji-id="5353022963132174959">🔐</tg-emoji>',
    "phone": '<tg-emoji emoji-id="4969841369850840381">📱</tg-emoji>',
    "num": '<tg-emoji emoji-id="5352862640592949843">🔢</tg-emoji>',
    "pin": '<tg-emoji emoji-id="5352922460897452503">📍</tg-emoji>',
    "star": '<tg-emoji emoji-id="5352552689983067014">✨</tg-emoji>',
    "hi": '<tg-emoji emoji-id="5353027129250453493">👋</tg-emoji>',
    "cash": '<tg-emoji emoji-id="5902021634415398787">💵</tg-emoji>'
}

PEM_PLAIN = {
    "ok": "\u2705",
    "no": "\u274C",
    "warn": "\u26A0\uFE0F",
    "admin": "\U0001F4CA",
    "user": "\U0001F464",
    "file": "\U0001F4C1",
    "rocket": "\U0001F680",
    "graph": "\U0001F4CA",
    "money": "\U0001F4B0",
    "gift": "\U0001F381",
    "msg": "\U0001F4AC",
    "gear": "\u2699\uFE0F",
    "link": "\U0001F517",
    "trash": "\U0001F5D1\uFE0F",
    "upload": "\U0001F4E4",
    "world": "\U0001F30D",
    "lock": "\U0001F510",
    "phone": "\U0001F4F1",
    "num": "\U0001F522",
    "pin": "\U0001F4CD",
    "star": "\u2728",
    "hi": "\U0001F44B",
    "cash": "\U0001F4B5"
}


class _PEMProxy:
    """Toggle-aware PEM reader: premium tag when ON, plain emoji when OFF.

    Supports the same access patterns as the old dict (PEM['ok'], PEM.get()).
    """

    def __getitem__(self, key):
        if _premium_on():
            return PEM_PREMIUM[key]
        return PEM_PLAIN.get(key, PEM_PREMIUM[key])

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key):
        return key in PEM_PREMIUM


PEM = _PEMProxy()

GLOBAL_BODY_EMOJIS = {
    "➖": "5870818207383686839", "🚫": "5334807341109908955", "😒": "5334763399299506604",
    "🖥": "5334880948259427772", "🌐": "5334590977837403844", "🌟": "5337102391244263212",
    "🕓": "5336983442125001376", "⌛": "4958503072801228000",
    # PNV25 item 5: "💬" deliberately removed from this auto-wrap table - its
    # id (5337302974806922068) actually renders as the 1xBet logo, not a
    # chat bubble, and was silently stamping that logo onto any plain 💬 in
    # ANY message body. Plain 💬 text now stays plain everywhere until an
    # admin uploads a verified-correct id for it via Body Emoji settings
    # (premium_body_emojis overrides this table on the same glyph).
    "🔐": "5337255927735163754", "🍏": "6217644551771790254", "❔": "5336850036145823599",
    "⚠️": "5336944168944047463", "🔥": "5337267511261960341", "💸": "5348469219761626211",
    "🥚": "5348390922507817684", "👨‍⚖": "5334763399299506604", "🐁": "5348494358205207761",
    "🧻": "5348486915026884464", "⚗": "5346311574221000149", "🛴": "5348075478634766440",
    "📊": "5353032893096567467", "🔢": "5352862640592949843", "👤": "5352861489541714456",
    "📁": "5352721946054268944", "🚀": "5352597830089347330", "💎": "5352838545826420397",
    "📍": "5352922460897452503", "👋": "5353027129250453493", "✅": "5352694861990501856",
    "1️⃣": "5352651766288652742", "2️⃣": "5355186458418257716", "3️⃣": "5352867219028091093",
    "4️⃣": "5352566657216714037", "5️⃣": "5353086880835474989", "6️⃣": "5354859211975071385",
    "7️⃣": "5352859127309707652", "8️⃣": "5352957533600389988", "9️⃣": "5353060913463204207",
    "🔤": "5352727417842606016", "📣": "5352980533150259581", "📤": "5353001161878182134",
    "✨": "5352552689983067014", "🔹": "5352638632278660622", "🎙": "5355102594886833928",
    "💴": "5352985330628730418", "📅": "5352585194295564660", "📴": "5352974971167611327",
    # PNV26 item 3: "📱" used to share an id with "🍏" below (6217644551771790254) -
    # whichever graphic that id actually is, it is NOT a generic phone icon, and
    # it was the reason an unmatched/unknown service in the OTP inbox silently
    # looked like a different app's logo instead of a plain phone. Pointed at
    # the SAME id already used (and confirmed working) for PEM['phone'] below.
    "✏️": "5395444784611480792", "📱": "4969841369850840381", "🔗": "5420517437885943844",
    "❌": "5420130255174145507", "⚙️": "5420155432272438703", "🫂": "5420145051336485498",
    "➕": "5420323438508155202", "🗑": "5422557736330106570", "🎁": "5420396762189831222",
    "➤": "5420618897898381296", "🏢": "5420156334215565595", "💳": "5190899075968441286",
    "📝": "5192739271886282680", "🛡": "5190447043545438788", "🤝": "5192805934073685937",
    # PNV26 item 10: "💰" (and the same id hardcoded on 6 admin buttons -
    # Manage/Top10/Check Balance, Payment Admins, Pending Withdrawals, OTP
    # Reward) used to be 5190576863226933563, which actually rendered as the
    # 1xBet logo instead of a money bag - most visibly on the stock-upload
    # broadcast card's OTP RATE line. Replaced everywhere with the id given.
    "💰": "6170133172571871701", "👀": "5190645917711114179", "🕹": "5193100774988617665",
    "🟢": "5192812028632274956", "🧪": "5190781475468915802", "🎨": "5190751148704833975",
    "📂": "5257969839313526622", "🌍": DEFAULT_COUNTRY_ICON_ID, "📌": "5318986077455795572",
    "📢": "5789428375261023681", "🆔": "5352862640592949843", "📈": "5352877703043258544",
    "🔔": "5352980533150259581", "🏦": "5348469219761626211", "🧾": "5192739271886282680",
    "👨‍⚖️": "5334763399299506604"
}

# ==========================================
# 🌍 Comprehensive World Country Database
# ==========================================
COUNTRY_DB = {
    "1":   {"iso": "US", "name": "United States"},
    "7":   {"iso": "RU", "name": "Russia"},
    "20":  {"iso": "EG", "name": "Egypt"},
    "27":  {"iso": "ZA", "name": "South Africa"},
    "30":  {"iso": "GR", "name": "Greece"},
    "31":  {"iso": "NL", "name": "Netherlands"},
    "32":  {"iso": "BE", "name": "Belgium"},
    "33":  {"iso": "FR", "name": "France"},
    "34":  {"iso": "ES", "name": "Spain"},
    "36":  {"iso": "HU", "name": "Hungary"},
    "39":  {"iso": "IT", "name": "Italy"},
    "40":  {"iso": "RO", "name": "Romania"},
    "41":  {"iso": "CH", "name": "Switzerland"},
    "43":  {"iso": "AT", "name": "Austria"},
    "44":  {"iso": "GB", "name": "United Kingdom"},
    "45":  {"iso": "DK", "name": "Denmark"},
    "46":  {"iso": "SE", "name": "Sweden"},
    "47":  {"iso": "NO", "name": "Norway"},
    "48":  {"iso": "PL", "name": "Poland"},
    "49":  {"iso": "DE", "name": "Germany"},
    "51":  {"iso": "PE", "name": "Peru"},
    "52":  {"iso": "MX", "name": "Mexico"},
    "53":  {"iso": "CU", "name": "Cuba"},
    "54":  {"iso": "AR", "name": "Argentina"},
    "55":  {"iso": "BR", "name": "Brazil"},
    "56":  {"iso": "CL", "name": "Chile"},
    "57":  {"iso": "CO", "name": "Colombia"},
    "58":  {"iso": "VE", "name": "Venezuela"},
    "60":  {"iso": "MY", "name": "Malaysia"},
    "61":  {"iso": "AU", "name": "Australia"},
    "62":  {"iso": "ID", "name": "Indonesia"},
    "63":  {"iso": "PH", "name": "Philippines"},
    "64":  {"iso": "NZ", "name": "New Zealand"},
    "65":  {"iso": "SG", "name": "Singapore"},
    "66":  {"iso": "TH", "name": "Thailand"},
    "81":  {"iso": "JP", "name": "Japan"},
    "82":  {"iso": "KR", "name": "South Korea"},
    "84":  {"iso": "VN", "name": "Vietnam"},
    "86":  {"iso": "CN", "name": "China"},
    "90":  {"iso": "TR", "name": "Turkey"},
    "91":  {"iso": "IN", "name": "India"},
    "92":  {"iso": "PK", "name": "Pakistan"},
    "93":  {"iso": "AF", "name": "Afghanistan"},
    "94":  {"iso": "LK", "name": "Sri Lanka"},
    "95":  {"iso": "MM", "name": "Myanmar"},
    "98":  {"iso": "IR", "name": "Iran"},
    "212": {"iso": "MA", "name": "Morocco"},
    "213": {"iso": "DZ", "name": "Algeria"},
    "216": {"iso": "TN", "name": "Tunisia"},
    "218": {"iso": "LY", "name": "Libya"},
    "220": {"iso": "GM", "name": "Gambia"},
    "221": {"iso": "SN", "name": "Senegal"},
    "222": {"iso": "MR", "name": "Mauritania"},
    "223": {"iso": "ML", "name": "Mali"},
    "224": {"iso": "GN", "name": "Guinea"},
    "225": {"iso": "CI", "name": "Ivory Coast"},
    "226": {"iso": "BF", "name": "Burkina Faso"},
    "227": {"iso": "NE", "name": "Niger"},
    "228": {"iso": "TG", "name": "Togo"},
    "229": {"iso": "BJ", "name": "Benin"},
    "230": {"iso": "MU", "name": "Mauritius"},
    "231": {"iso": "LR", "name": "Liberia"},
    "232": {"iso": "SL", "name": "Sierra Leone"},
    "233": {"iso": "GH", "name": "Ghana"},
    "234": {"iso": "NG", "name": "Nigeria"},
    "235": {"iso": "TD", "name": "Chad"},
    "236": {"iso": "CF", "name": "Central African Republic"},
    "237": {"iso": "CM", "name": "Cameroon"},
    "238": {"iso": "CV", "name": "Cape Verde"},
    "239": {"iso": "ST", "name": "Sao Tome and Principe"},
    "240": {"iso": "GQ", "name": "Equatorial Guinea"},
    "241": {"iso": "GA", "name": "Gabon"},
    "242": {"iso": "CG", "name": "Congo"},
    "243": {"iso": "CD", "name": "DR Congo"},
    "244": {"iso": "AO", "name": "Angola"},
    "245": {"iso": "GW", "name": "Guinea-Bissau"},
    "248": {"iso": "SC", "name": "Seychelles"},
    "249": {"iso": "SD", "name": "Sudan"},
    "250": {"iso": "RW", "name": "Rwanda"},
    "251": {"iso": "ET", "name": "Ethiopia"},
    "252": {"iso": "SO", "name": "Somalia"},
    "253": {"iso": "DJ", "name": "Djibouti"},
    "254": {"iso": "KE", "name": "Kenya"},
    "255": {"iso": "TZ", "name": "Tanzania"},
    "256": {"iso": "UG", "name": "Uganda"},
    "257": {"iso": "BI", "name": "Burundi"},
    "258": {"iso": "MZ", "name": "Mozambique"},
    "260": {"iso": "ZM", "name": "Zambia"},
    "261": {"iso": "MG", "name": "Madagascar"},
    "263": {"iso": "ZW", "name": "Zimbabwe"},
    "264": {"iso": "NA", "name": "Namibia"},
    "265": {"iso": "MW", "name": "Malawi"},
    "266": {"iso": "LS", "name": "Lesotho"},
    "267": {"iso": "BW", "name": "Botswana"},
    "268": {"iso": "SZ", "name": "Eswatini"},
    "269": {"iso": "KM", "name": "Comoros"},
    "290": {"iso": "SH", "name": "Saint Helena"},
    "291": {"iso": "ER", "name": "Eritrea"},
    "297": {"iso": "AW", "name": "Aruba"},
    "298": {"iso": "FO", "name": "Faroe Islands"},
    "299": {"iso": "GL", "name": "Greenland"},
    "350": {"iso": "GI", "name": "Gibraltar"},
    "351": {"iso": "PT", "name": "Portugal"},
    "352": {"iso": "LU", "name": "Luxembourg"},
    "353": {"iso": "IE", "name": "Ireland"},
    "354": {"iso": "IS", "name": "Iceland"},
    "355": {"iso": "AL", "name": "Albania"},
    "356": {"iso": "MT", "name": "Malta"},
    "357": {"iso": "CY", "name": "Cyprus"},
    "358": {"iso": "FI", "name": "Finland"},
    "359": {"iso": "BG", "name": "Bulgaria"},
    "370": {"iso": "LT", "name": "Lithuania"},
    "371": {"iso": "LV", "name": "Latvia"},
    "372": {"iso": "EE", "name": "Estonia"},
    "373": {"iso": "MD", "name": "Moldova"},
    "374": {"iso": "AM", "name": "Armenia"},
    "375": {"iso": "BY", "name": "Belarus"},
    "376": {"iso": "AD", "name": "Andorra"},
    "377": {"iso": "MC", "name": "Monaco"},
    "378": {"iso": "SM", "name": "San Marino"},
    "380": {"iso": "UA", "name": "Ukraine"},
    "381": {"iso": "RS", "name": "Serbia"},
    "382": {"iso": "ME", "name": "Montenegro"},
    "385": {"iso": "HR", "name": "Croatia"},
    "386": {"iso": "SI", "name": "Slovenia"},
    "387": {"iso": "BA", "name": "Bosnia and Herzegovina"},
    "389": {"iso": "MK", "name": "North Macedonia"},
    "420": {"iso": "CZ", "name": "Czech Republic"},
    "421": {"iso": "SK", "name": "Slovakia"},
    "423": {"iso": "LI", "name": "Liechtenstein"},
    "500": {"iso": "FK", "name": "Falkland Islands"},
    "501": {"iso": "BZ", "name": "Belize"},
    "502": {"iso": "GT", "name": "Guatemala"},
    "503": {"iso": "SV", "name": "El Salvador"},
    "504": {"iso": "HN", "name": "Honduras"},
    "505": {"iso": "NI", "name": "Nicaragua"},
    "506": {"iso": "CR", "name": "Costa Rica"},
    "507": {"iso": "PA", "name": "Panama"},
    "509": {"iso": "HT", "name": "Haiti"},
    "591": {"iso": "BO", "name": "Bolivia"},
    "592": {"iso": "GY", "name": "Guyana"},
    "593": {"iso": "EC", "name": "Ecuador"},
    "595": {"iso": "PY", "name": "Paraguay"},
    "597": {"iso": "SR", "name": "Suriname"},
    "598": {"iso": "UY", "name": "Uruguay"},
    "670": {"iso": "TL", "name": "East Timor"},
    "673": {"iso": "BN", "name": "Brunei"},
    "675": {"iso": "PG", "name": "Papua New Guinea"},
    "676": {"iso": "TO", "name": "Tonga"},
    "677": {"iso": "SB", "name": "Solomon Islands"},
    "678": {"iso": "VU", "name": "Vanuatu"},
    "679": {"iso": "FJ", "name": "Fiji"},
    "680": {"iso": "PW", "name": "Palau"},
    "682": {"iso": "CK", "name": "Cook Islands"},
    "685": {"iso": "WS", "name": "Samoa"},
    "686": {"iso": "KI", "name": "Kiribati"},
    "688": {"iso": "TV", "name": "Tuvalu"},
    "689": {"iso": "PF", "name": "French Polynesia"},
    "691": {"iso": "FM", "name": "Micronesia"},
    "692": {"iso": "MH", "name": "Marshall Islands"},
    "850": {"iso": "KP", "name": "North Korea"},
    "852": {"iso": "HK", "name": "Hong Kong"},
    "853": {"iso": "MO", "name": "Macau"},
    "855": {"iso": "KH", "name": "Cambodia"},
    "856": {"iso": "LA", "name": "Laos"},
    "880": {"iso": "BD", "name": "Bangladesh"},
    "886": {"iso": "TW", "name": "Taiwan"},
    "960": {"iso": "MV", "name": "Maldives"},
    "961": {"iso": "LB", "name": "Lebanon"},
    "962": {"iso": "JO", "name": "Jordan"},
    "963": {"iso": "SY", "name": "Syria"},
    "964": {"iso": "IQ", "name": "Iraq"},
    "965": {"iso": "KW", "name": "Kuwait"},
    "966": {"iso": "SA", "name": "Saudi Arabia"},
    "967": {"iso": "YE", "name": "Yemen"},
    "968": {"iso": "OM", "name": "Oman"},
    "970": {"iso": "PS", "name": "Palestine"},
    "971": {"iso": "AE", "name": "United Arab Emirates"},
    "972": {"iso": "IL", "name": "Israel"},
    "973": {"iso": "BH", "name": "Bahrain"},
    "974": {"iso": "QA", "name": "Qatar"},
    "975": {"iso": "BT", "name": "Bhutan"},
    "976": {"iso": "MN", "name": "Mongolia"},
    "977": {"iso": "NP", "name": "Nepal"},
    "992": {"iso": "TJ", "name": "Tajikistan"},
    "993": {"iso": "TM", "name": "Turkmenistan"},
    "994": {"iso": "AZ", "name": "Azerbaijan"},
    "995": {"iso": "GE", "name": "Georgia"},
    "996": {"iso": "KG", "name": "Kyrgyzstan"},
    "998": {"iso": "UZ", "name": "Uzbekistan"},
}


NEW_WELCOME_TEXT = (
    "🔥 𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐐𝐔𝐈𝐂𝐊 𝐎𝐓𝐏 𝐇𝐔𝐁 💎\n\n"
    "👋 𝐇𝐞𝐥𝐥𝐨 {first_name}!\n"
    "💬 𝐅𝐚𝐬𝐭 &amp; 𝐄𝐚𝐬𝐲 𝐎𝐓𝐏 𝐒𝐞𝐫𝐯𝐢𝐜𝐞.\n\n"
    "❤️ 𝐄𝐧𝐣𝐨𝐲 𝐎𝐮𝐫 𝐒𝐞𝐫𝐯𝐢𝐜𝐞!"
)
OLD_WELCOME_TEXT = (
        "<b>═══════════════════</b>\n"
        "<b>👑 NUMBER BOT</b>\n"
        "<b>═══════════════════</b>\n"
        f"{PEM['rocket']} <b>Welcome to Number &amp; OTP Service</b>\n"
        "<b>───────────────────</b>\n"
        f"{PEM['ok']} <b>Choose an option below</b>\n"
        "<b>to continue using the bot.</b>\n"
        "<b>───────────────────</b>\n"
        "💎 <b>Premium OTP Service</b>"
    )

DEFAULT_CUSTOM_MESSAGES = {
    "start": {"text": NEW_WELCOME_TEXT, "buttons": []},
    "get_number": {"text": f"{PEM['pin']} Select a service:", "buttons": []},
    "select_country": {"text": f"📌 Select a country for {{service}}:", "buttons": []}, 
    "search_number": {"text": f"{PEM['num']} <b>Search Number</b>\n\nEnter 3 to 9 digits to search for a number (e.g., 880, 9227373):", "buttons": []},
    "traffic": {"text": f"{PEM['graph']} <b>Traffic Overview</b>\n\n{PEM['ok']} Available Numbers: {{avail}}\n{PEM['rocket']} Assigned Numbers: {{assigned}}", "buttons": []},
    "refer": {"text": f"➖➖➖➖➖➖➖\n« {PEM['gift']} REFER & EARN »\n➖➖➖➖➖➖➖\n{PEM['link']} YOUR LINK:\n<code>{{ref_link}}</code>\n➖➖➖➖➖➖➖\n{PEM['user']} TOTAL REFERS: <b>{{total_ref}}</b>\n➖➖➖➖➖➖➖\n{PEM['money']} PER REFER: <b>{{ref_reward}} ৳</b>\n➖➖➖➖➖➖➖", "buttons": []},
    "withdrawal": {"text": "➖➖➖➖➖➖➖\n《 😒 WITHDRAWAL 》\n➖➖➖➖➖➖➖\n👋 Total Otp: {total_otp}\n➖➖➖➖➖➖➖\n🫂 Total Reffer :{total_ref}\n➖➖➖➖➖➖➖\n📅 BALANCE: {bal}৳\n➖➖➖➖➖➖➖\n🔐 MINIMUM: {min_w} ৳\n➖➖➖➖➖➖➖\nSELECT METHOD:", "buttons": []},
    "support": {"text": f"{PEM['msg']} Contact us for any help:", "buttons": []}
}

# Support screen: quote-style (blockquote) message with the user's premium emojis.
SUPPORT_DEFAULT_TEXT = (
    '<blockquote>'
    '<tg-emoji emoji-id="5438511323631609540">📞</tg-emoji> '
    '<b>𝐂𝐨𝐧𝐭𝐚𝐜𝐭 𝐒𝐮𝐩𝐩𝐨𝐫𝐭</b>'
    '<tg-emoji emoji-id="6267097569722111582">👑</tg-emoji>'
    '\n\n'
    '<tg-emoji emoji-id="5217822164362739968">👑</tg-emoji> '
    '<b>এডমিন অনলাইনে থাকলে অবশ্যই আপনার মেসেজের রিপ্লাই দিবে, '
    'তাই বারবার মেসেজ না করে অপেক্ষা করুন। ধন্যবাদ।</b> '
    '<tg-emoji emoji-id="6264720734820505831">🤝</tg-emoji>'
    '</blockquote>'
)

# Premium emoji IDs used by the forwarded LIVE OTP card.
# "service" is the internal key for the card's SENDER label.
# Custom emoji shown IN THE MIDDLE of the masked group-card number, i.e.
# "143 <this emoji> 02" - the hidden digits are replaced by it, so the full
# number is still never shown in the OTP forward group.
GROUP_NUMBER_MID_EMOJI_ID = "6224489303712472312"
GROUP_NUMBER_MID_EMOJI_CHAR = "🧙"  # single-codepoint mage, carries the tag
# Carrier glyphs for the NUMBER / SENDER label icons.  They are plain module
# constants on purpose: "f-string expression part cannot include a backslash"
# is a hard SyntaxError below Python 3.12 and the hosting image runs 3.11.
GROUP_NUMBER_LABEL_CHAR = "🔢"
GROUP_SERVICE_LABEL_CHAR = "🧙"

DEFAULT_GROUP_LABEL_EMOJIS = {
    "title": "5224607267797606837",
    "country": "5447410659077661506",
    "number": "5404435834789187002",
    "otp": "5443038326535759644",
    "service": "6118209143972040877",
}

# ==========================================
# Database Mode (MongoDB)
# ==========================================
MONGODB_URI = os.environ.get("MONGODB_URI", "").strip()
if not MONGODB_URI:
    raise RuntimeError("MONGODB_URI is required in .env or Replit Secrets")

mongo_client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
mongo_client.admin.command("ping")
try:
    mongo_db = mongo_client.get_default_database()
except Exception:
    mongo_db = mongo_client["telegram_bot"]

mongo_state_collection = mongo_db["bot_state"]
mongo_users_collection = mongo_db["users"]
mongo_withdrawals_collection = mongo_db["withdrawals"]
mongo_known_users_collection = mongo_db["known_users"]
# PNV19 Leaderboard: one doc per OTP-delivery event. A TTL index on "at" lets
# MongoDB itself auto-delete events older than 24h - no cleanup code needed,
# and it survives bot restarts (unlike an in-memory counter).
mongo_otp_events_collection = mongo_db["otp_events"]
try:
    mongo_otp_events_collection.create_index("at", expireAfterSeconds=86400)
except Exception:
    pass
mongo_state_lock = threading.RLock()

# PNV26 item 8: hardcoded total space cap shown on the Database screen (admin
# explicitly declined an admin-editable setting for this - "i already said
# 500 mb, so use this and show space used").
DB_TOTAL_CAP_MB = 500

# All Telegram updates are received by a worker pool.  Without a per-chat
# lock, two fast clicks can read the same stock item/session and both mutate
# it.  Keep the lock separate from the Mongo lock: one protects bot actions,
# the other protects persistence.
_chat_operation_locks = {}
_chat_operation_locks_guard = threading.Lock()
_callback_seen = set()
_callback_seen_order = deque()
_callback_seen_lock = threading.Lock()
_message_seen = set()
_message_seen_order = deque()
_message_seen_lock = threading.Lock()
_state_save_lock = threading.RLock()
# A chat lock only serializes actions from the same user.  This second lock
# serializes stock claims across different users, so two users can never claim
# the same local number during the same update burst.
_number_allocation_lock = threading.RLock()
_CALLBACK_SEEN_CAP = 10000

def _chat_operation_lock(chat_id):
    with _chat_operation_locks_guard:
        lock = _chat_operation_locks.get(chat_id)
        if lock is None:
            lock = threading.RLock()
            _chat_operation_locks[chat_id] = lock
        return lock

print(f"✅ Connected to MongoDB database: {mongo_db.name}")

bot_settings = {
    "admins": [OWNER_ID],
    "panels": [], 
    "fw_groups": [], 
    "otp_link": DEFAULT_OTP_LINK,
    "withdraw_on": True,
    "min_withdraw": 30.0,
    "otp_reward": 0.1,
    "refer_reward": 0.2,
    "cooldown": 10,
    "num_req": 3,
    "num_share": 1, 
    "support_link": "https://t.me/your_support",
    "bot_bio": "",  # empty by default; admin sets it from Popular Control -> BOT BIO
    "w_methods": list(ALLOWED_WITHDRAWAL_METHODS),
    "w_group": "", 
    
    "country_otp_rewards": {},
    "otp_work_reward": 0.1,
    "otp_work_country_rewards": {},
    "service_limits": {},  # PNV22 item 11: {iso: [service, ...]} - OTP still delivered, balance NOT credited
    "hold_balance_on": False,
    "leaderboard_on": False,
    "otp_relay_paused": False,
    "maintenance_mode": False,
    "payment_admins": [],  # PNV22 item 2: empty = falls back to OWNER_ID only
    "fj_on": False,
    "fj_channels": [], 
    "nexa_keys": [], 
    "search_countries": [],
    "nexa_services": {},
    "voltx_services": {},
    "premium_flags": {
        "1": {"char": "🇺🇸", "iso": "US", "name": "United States", "id": "5913463998522592692"},
        "880": {"char": "🇧🇩", "iso": "BD", "name": "Bangladesh", "id": "5911365056594973179"},
        "91": {"char": "🇮🇳", "iso": "IN", "name": "India", "id": "5913754823643107921"},
        "92": {"char": "🇵🇰", "iso": "PK", "name": "Pakistan", "id": "5913705895375672082"},
        "44": {"char": "🇬🇧", "iso": "GB", "name": "United Kingdom", "id": "5913443365499703513"}
    },
    "premium_apps": {
        "FACEBOOK": {"char": "📘", "id": "6217508414193409446", "name": "Facebook"},
        "INSTAGRAM": {"char": "📷", "id": "6217644551771790254", "name": "Instagram"},
        "TIKTOK": {"char": "🎵", "id": "6217225264179453559", "name": "TikTok"},
        "WHATSAPP": {"char": "💬", "id": "6217506429918518926", "name": "WhatsApp"},
        "IMO": {"char": "📞", "id": "5337155807752524558", "name": "Imo"},
        "GOOGLE": {"char": "🌐", "id": "5335010201005231986", "name": "Google"}
    },
    "custom_messages": DEFAULT_CUSTOM_MESSAGES.copy(),
    "premium_emoji_on": True,  # PNV04: toggle is real now (was ignored before)
    "premium_body_emojis": {},  # general emoji category: shows everywhere in texts
    "otp_inbox_effect_id": DEFAULT_CELEBRATION_EFFECT_ID,
    "utc_offset": 0,
    "group_label_emojis": DEFAULT_GROUP_LABEL_EMOJIS.copy(),
}


number_batches = {}
used_numbers_list = []
used_numbers_timestamps = {}  # PNV22 item 13: number_key -> epoch time first marked used (for the 7-day prune)
local_assigned_numbers = {}  # number digits -> current user id
nexa_assigned_numbers = {} 
voltx_assigned_numbers = {}  # 🌟 VoltX number tracking
# PNV19: "recall" registry - when a number's active routing entry is removed
# (user changed service/country/got a new number), the owner is kept here for
# a 10-minute grace window so a late-arriving OTP still reaches the right
# user's inbox + reward instead of being silently lost. In-memory only (by
# design - a short TTL cache, not meant to survive a restart).
_RECALL_GRACE_SECONDS = 600
_recently_expired_numbers = {}  # number digits -> {"owner": user_id, "expires_at": ts}
NEXA_BASE_URL = "http://63.141.255.227"
total_uploaded_stats = 0
total_assigned_stats = 0
processed_otps = set()
processed_otps_order = deque()  # FIFO eviction — prevents duplicate OTP delivery after clear
recent_traffic = []
user_banned_cache = {}
otp_received_numbers = set()
OTP_RECEIVED_CAP = 5000  # 🌟 Memory cap — prevents unbounded growth on long-running hosts
otp_received_order = deque()  # tracks insertion order so we can evict the oldest entries
recent_otp_events = deque(maxlen=10)  # last 10 OTP deliveries: user + last-3 digits + exact time

# ==========================================
# Test Simulation State
# ==========================================
# Keyed by sim_id -> {flag, iso, platform, dial_code, lang, stop_event, running, total_sent, start_time}
active_test_simulations = {}

def _track_processed_otp(uid):
    """Add a unique_id to processed_otps with FIFO eviction (no dangerous clear())."""
    global processed_otps, processed_otps_order
    processed_otps.add(uid)
    processed_otps_order.append(uid)
    while len(processed_otps_order) > 20000:  # PNV19: raised from 5000 to cut flood/resend risk on busy hosts
        oldest = processed_otps_order.popleft()
        processed_otps.discard(oldest)

def _track_otp_received(num):
    """Add a number to otp_received_numbers with a hard memory cap (FIFO eviction)."""
    global otp_received_numbers, otp_received_order
    if not num or num in otp_received_numbers:
        return
    otp_received_numbers.add(num)
    otp_received_order.append(num)
    while len(otp_received_order) > OTP_RECEIVED_CAP:
        oldest = otp_received_order.popleft()
        otp_received_numbers.discard(oldest)

def _track_otp_event(user_id, num):
    """Remember one delivered OTP (user + last 3 number digits + exact receive time)."""
    try:
        digits = re.sub(r"\D", "", str(num or ""))
        try:
            uid_val = int(user_id)
        except (TypeError, ValueError):
            uid_val = user_id
        recent_otp_events.append({
            "user_id": uid_val,
            "n3": digits[-3:] if digits else "",
            "ts": time.time(),
        })
    except Exception:
        pass

def _fmt_otp_time(ts):
    try:
        if ZoneInfo:
            dt = datetime.fromtimestamp(float(ts), ZoneInfo("Asia/Dhaka"))
        else:
            dt = datetime.fromtimestamp(float(ts))
        return dt.strftime("%d %b %Y \u00b7 %I:%M:%S %p")
    except Exception:
        return str(ts)

panel_warmup_done = False
nexa_warmup_done = False
# PNV19: admin "Mark Backlog As Seen" re-arms this to True; global_sms_listener
# reads it fresh every loop pass (same pattern as per-panel needs_warmup) and
# clears it after skipping exactly one pass of nexa's backlog.
nexa_needs_warmup = False

# Active HTTP sessions for Auto Captcha Panels
panel_sessions = {}
panel_sessions_lock = threading.RLock()
panel_login_locks = {}

def _normalize_panel_url(value):
    value = (value or "").strip()
    if value and not value.startswith(("http://", "https://")):
        value = "http://" + value
    return value

def _panel_login_endpoint(value):
    """Return a usable login endpoint without damaging an existing query string."""
    login_url = _normalize_panel_url(value)
    if not login_url:
        return ""

    parsed = urlparse(login_url)
    path = (parsed.path or "").rstrip("/")
    last_part = path.rsplit("/", 1)[-1].lower()
    login_names = ("login", "signin", "sign-in", "auth")

    # A query string makes endswith('/login') checks unreliable.  Inspect the
    # path instead, so /login.php?next=... is not changed to /login/login.
    if not (last_part.startswith(login_names) or last_part.endswith(".php")):
        clean_url = login_url.split("?", 1)[0].split("#", 1)[0].rstrip("/")
        login_url = f"{clean_url}/login"
    return login_url

def _default_panel_check_url(login_url):
    login_url = _normalize_panel_url(login_url)
    parsed = urlparse(login_url)
    path = parsed.path or ""
    login_pos = path.lower().find("/login")
    base_path = path[:login_pos] if login_pos >= 0 else path.rsplit("/", 1)[0]
    base = f"{parsed.scheme}://{parsed.netloc}{base_path.rstrip('/')}"
    return f"{base}/client/SMSCDRStats"

def _response_is_login_page(response):
    if response is None:
        return True

    if response.status_code in (401, 403):
        return True

    final_url = str(getattr(response, "url", "")).lower()
    final_path = urlparse(final_url).path.lower()
    if re.search(r"/(?:login|signin|sign-in|auth)(?:[^/]*)?/?$", final_path):
        return True

    try:
        soup = BeautifulSoup(response.text, "html.parser")
        visible_text = soup.get_text(" ", strip=True).lower()
        has_password_input = bool(soup.find("input", {"type": "password"}))
        title = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
        explicit_login_text = any(phrase in visible_text for phrase in (
            "sign in to your account",
            "please sign in",
            "login to your account",
            "login here",
            "log in",
            "sign in",
            "invalid username or password",
            "username or password",
        ))
        if has_password_input and explicit_login_text:
            return True
        if has_password_input and any(word in title for word in ("login", "sign in", "signin")):
            return True

        # A few panels do not use a password input (they use a custom
        # text/input widget), but still expose a form whose action is login.
        for form in soup.find_all("form"):
            form_blob = " ".join([
                str(form.get("action") or ""),
                form.get_text(" ", strip=True),
            ]).lower()
            if any(word in form_blob for word in ("login", "signin", "sign-in")):
                if any(word in form_blob for word in ("password", "username", "captcha")):
                    return True
    except Exception:
        return False
    return False

def _get_panel_login_lock(idx):
    with panel_sessions_lock:
        return panel_login_locks.setdefault(idx, threading.Lock())

def _drop_panel_session(idx):
    """Close and forget a panel session without letting cleanup hide errors."""
    with panel_sessions_lock:
        session = panel_sessions.pop(idx, None)
    if session is not None:
        try:
            session.close()
        except Exception:
            pass

def _solve_math_captcha(page_html):
    """Solve the simple arithmetic captchas used by these panels."""
    raw_text = html.unescape(page_html or "")
    soup = BeautifulSoup(raw_text, "html.parser")
    visible_text = soup.get_text(" ", strip=True)
    candidates = [raw_text, visible_text]

    # Prefer expressions near captcha wording, then fall back to the first
    # arithmetic expression on the page.
    captcha_context = re.findall(
        r"(?is)(?:captcha|security|verification|verify|what\s+is|answer).{0,100}",
        visible_text,
    )
    candidates = captcha_context + candidates
    expression = None
    for candidate in candidates:
        match = re.search(r"(\d+)\s*([+\-*x×])\s*(\d+)", candidate, re.I)
        if match:
            expression = match
            break

    if not expression:
        return None

    first, operator, second = int(expression.group(1)), expression.group(2).lower(), int(expression.group(3))
    if operator == "+":
        return str(first + second)
    if operator == "-":
        return str(first - second)
    return str(first * second)

# 🌟 sAjaxSource (AJAX/DataTable) and Fallback HTML Parser Helper Function
def fetch_cpt_panel_cdrs(p, session, check_url):
    check_url = _normalize_panel_url(check_url) or _default_panel_check_url(p.get("login_url", ""))
    res = session.get(check_url, headers={"Referer": check_url}, timeout=15)
    html_text = res.text
    
    # Check if session expired or redirected to login page
    if _response_is_login_page(res):
        raise Exception("Session expired")
    if res.status_code >= 400:
        raise Exception(f"Panel HTTP {res.status_code}")
        
    soup = BeautifulSoup(html_text, 'html.parser')

    # Count columns from HTML table header (to set iColumns correctly)
    detected_col_count = 7
    for table in soup.find_all('table'):
        header_rows = table.find_all('tr')
        if header_rows:
            first_row_cols = header_rows[0].find_all(['th', 'td'])
            if len(first_row_cols) > detected_col_count:
                detected_col_count = len(first_row_cols)
                break

    s_ajax_source = ""
    for script in soup.find_all("script"):
        script_text = script.string or ""
        # Pattern 1: sAjaxSource (legacy DataTables)
        match = re.search(r'sAjaxSource"?\s*:\s*"([^"]+)"', script_text)
        if match:
            s_ajax_source = match.group(1)
            break
        # Pattern 2: ajax: "url" (DataTables 1.10+)
        match = re.search(r'["\']ajax["\']\s*:\s*["\']([^"\']+)["\']', script_text)
        if match:
            s_ajax_source = match.group(1)
            break
        # Pattern 3: ajax: { url: "..." }
        match = re.search(r'["\']?ajax["\']?\s*:\s*\{[^}]*["\']?url["\']?\s*:\s*["\']([^"\']+)["\']', script_text)
        if match:
            s_ajax_source = match.group(1)
            break
        # Pattern 4: url: "..." inside DataTable/dataTable call context
        if 'DataTable' in script_text or 'dataTable' in script_text:
            match = re.search(r'"url"\s*:\s*"([^"]+)"', script_text)
            if match:
                s_ajax_source = match.group(1)
                break
            
    results = []
    
    n_col_name = p.get("num_col_name", "number").lower()
    m_col_name = p.get("msg_col_name", "message").lower()
    n_idx = _safe_column_index(p.get("num_col_idx"), 1)
    m_idx = _safe_column_index(p.get("msg_col_idx"), 2)

    # 5.1 If sAjaxSource AJAX link is found
    if s_ajax_source:
        # urljoin handles absolute, root-relative and ../ AJAX paths and
        # avoids malformed URLs when the panel lives under a subdirectory.
        full_ajax_url = urljoin(check_url, s_ajax_source)

        if "iDisplayLength" not in full_ajax_url:
            col_search = "&".join([f"sSearch_{i}=&bRegex_{i}=false&bSearchable_{i}=true&bSortable_{i}=true" for i in range(detected_col_count)])
            query_params = f"sEcho=1&iColumns={detected_col_count}&iDisplayStart=0&iDisplayLength=9999&sSearch=&bRegex=false&iSortingCols=1&iSortCol_0=0&sSortDir_0=desc&{col_search}"
            divider = "&" if "?" in full_ajax_url else "?"
            full_ajax_url += f"{divider}{query_params}"

        ajax_headers = {
            "Referer": check_url,
            "X-Requested-With": "XMLHttpRequest"
        }
        
        ajax_res = session.get(full_ajax_url, headers=ajax_headers, timeout=15)
        if _response_is_login_page(ajax_res):
            raise Exception("Session expired")
        if ajax_res.status_code >= 400:
            raise Exception(f"Panel AJAX HTTP {ajax_res.status_code}")
        # Rate limit detection — wait and retry once
        rate_limit_phrases = ["too many times", "try again", "rate limit", "slow down", "429", "blocked"]
        if not ajax_res.text.strip():
            raise Exception("AJAX URL returned empty response. Check your Msg Link / check_url setting.")
        if any(ph in ajax_res.text.lower() for ph in rate_limit_phrases) and ajax_res.text.strip()[0] != '{':
            time.sleep(6)
            ajax_res = session.get(full_ajax_url, headers=ajax_headers, timeout=15)
            if _response_is_login_page(ajax_res):
                raise Exception("Session expired")
            if ajax_res.status_code >= 400:
                raise Exception(f"Panel AJAX HTTP {ajax_res.status_code}")
        try:
            data_dict = ajax_res.json()
        except Exception:
            raise Exception(f"AJAX response is not valid JSON. Got: {ajax_res.text[:120]!r}")
        rows = data_dict.get("aaData", [])
        for row_val in rows:
            if not isinstance(row_val, list):
                continue
                
            if len(row_val) < max(n_idx, m_idx) + 1:
                continue
                
            num_val = row_val[n_idx] if (0 <= n_idx < len(row_val)) else row_val[2]
            msg_val = row_val[m_idx] if (0 <= m_idx < len(row_val)) else row_val[4]
            
            clean_num = re.sub(r'\D', '', str(num_val))
            if clean_num and 5 <= len(clean_num) <= 18:
                # PNV23: "send even with no code" - otp may now be "".
                otp = extract_otp_code(msg_val) or ""
                if not otp:
                    _log_otp_extract_miss("cpt_cdrs_json", msg_val)
                if len(str(msg_val)) > 4:
                    results.append({"number": clean_num, "message": msg_val, "otp": otp})
                    
    else:
        # 5.2 Backup logic to read from direct HTML table
        tables = soup.find_all('table')
        for table in tables:
            rows = table.find_all('tr')
            if not rows: continue
            
            final_n_idx = n_idx
            final_m_idx = m_idx
            
            header_cells = rows[0].find_all(['th', 'td'])
            for i, cell in enumerate(header_cells):
                c_text = cell.get_text(strip=True).lower()
                if n_col_name in c_text: final_n_idx = i
                if m_col_name in c_text: final_m_idx = i

            for row in rows:
                cols = row.find_all(['td', 'th'])
                if all(c.name == 'th' for c in cols): continue
                
                if len(cols) > max(final_n_idx, final_m_idx):
                    num_text = cols[final_n_idx].get_text(separator=" ", strip=True)
                    msg_text = cols[final_m_idx].get_text(separator=" ", strip=True)
                    
                    clean_num = re.sub(r'\D', '', num_text)
                    if clean_num and 5 <= len(clean_num) <= 18:
                        # PNV23: "send even with no code" - otp may now be "".
                        otp = extract_otp_code(msg_text) or ""
                        if not otp:
                            _log_otp_extract_miss("cpt_cdrs_html", msg_text)
                        if len(msg_text) > 4:
                            results.append({"number": clean_num, "message": msg_text, "otp": otp})
                            
    return results, html_text

# Track active number sessions to expire them automatically
user_active_sessions = {}

def _number_key(value):
    """Return one stable key for a phone number, regardless of display format."""
    return re.sub(r"\D", "", str(value or ""))

def _clean_number(value):
    key = _number_key(value)
    return f"+{key}" if key else ""

def _canonical_label(value):
    """Labels are stored consistently so the same stock cannot split by case."""
    return " ".join(str(value or "").strip().split()).upper()

def _ci_get(mapping, name):
    """PNV04: case-insensitive dict lookup for platform/country names.
    Returns (found, value). One platform name must hit the same data whether
    it was saved as Facebook, FACEBOOK or facebook."""
    if not isinstance(mapping, dict):
        return False, None
    val = mapping.get(name)
    if val is not None:
        return True, val
    want = str(name or "").strip().upper()
    for k, v in mapping.items():
        if str(k).strip().upper() == want:
            return True, v
    return False, None

def _safe_column_index(value, default):
    """Return a non-negative zero-based column index without crashing on bad config."""
    if value in (None, ""):
        return default
    try:
        return max(0, int(value) - 1)
    except (TypeError, ValueError):
        return default

def _number_matches(left, right):
    """Compare complete canonical numbers only; never use a suffix match."""
    left_key = _number_key(left)
    right_key = _number_key(right)
    return bool(left_key and right_key and left_key == right_key)

def _number_is_in_map(number, mapping):
    key = _number_key(number)
    if not key:
        return False
    # O(1) fast path first.  The old code ran a regex over EVERY map entry on
    # every lookup (O(stock x assigned) per Get Number click -> the 5-10s lag
    # that got worse as the data grew).
    if key in (mapping or {}):
        return True
    return any(_number_key(stored) == key for stored in (mapping or {}).keys())

def _remove_number_from_map(number, mapping, owner_id=None):
    key = _number_key(number)
    if not key or mapping is None:
        return False
    # O(1) fast path (map keys are digit-normalized at load and at claim time).
    if key in mapping and (owner_id is None or str(mapping[key]) == str(owner_id)):
        del mapping[key]
        return True
    removed = False
    for stored, stored_owner in list(mapping.items()):
        if _number_key(stored) == key and (
            owner_id is None or str(stored_owner) == str(owner_id)
        ):
            del mapping[stored]
            removed = True
    return removed

def _remember_recall_owner(number, owner_id):
    """PNV19: called right before a number's active routing entry is wiped
    (expire_previous_number). Keeps the owner on file for 10 more minutes so a
    late OTP for this exact number still finds its way to the right user."""
    key = _number_key(number)
    if not key or owner_id is None:
        return
    _recently_expired_numbers[key] = {
        "owner": owner_id,
        "expires_at": time.time() + _RECALL_GRACE_SECONDS,
    }
    # Opportunistic prune - keeps this dict bounded without a dedicated
    # cleanup thread. Cheap: only runs when a number actually expires.
    now = time.time()
    for k in [k for k, v in _recently_expired_numbers.items() if v.get("expires_at", 0) < now]:
        _recently_expired_numbers.pop(k, None)

def _recall_expired_owner(number):
    """PNV19: last-resort owner lookup for OTP delivery - returns the owner of
    a number that was claimed and then expired/replaced within the last 10
    minutes, or None if nobody claimed it recently or the window passed."""
    key = _number_key(number)
    if not key:
        return None
    rec = _recently_expired_numbers.get(key)
    if not rec:
        return None
    if time.time() > rec.get("expires_at", 0):
        _recently_expired_numbers.pop(key, None)
        return None
    return rec.get("owner")

# Consumed-number ledger with an O(1) lookup cache.  Rebuilding this set used
# to run TWO regexes per used number on EVERY claim while used_numbers_list
# keeps growing forever - so every Get Number click got slower every week.
_consumed_keys_cache = None

def _consumed_number_keys():
    global _consumed_keys_cache
    if _consumed_keys_cache is None:
        _consumed_keys_cache = {
            _number_key(number)
            for number in (used_numbers_list or [])
            if _number_key(number)
        }
    return _consumed_keys_cache

def _invalidate_consumed_cache():
    # Full rebuild only after bulk reload/repair (startup).
    global _consumed_keys_cache
    _consumed_keys_cache = None

def _mark_number_used_now(key):
    """PNV22 item 13: stamp when a number entered used_numbers_list, so the
    7-day prune loop knows which entries are old enough to release. Never
    overwrites an existing (earlier) timestamp."""
    try:
        k = _number_key(key)
        if k:
            used_numbers_timestamps.setdefault(k, time.time())
    except Exception:
        pass

# ==========================================
# PNV04: Per-batch OTP counting (Stock Status)
# ==========================================
# Every stock file (batch) counts the OTPs of ITS OWN numbers only. Claimed
# numbers are remembered in batch["used_keys"], incoming OTPs land in
# batch["otp_nums"] (unique digit keys). A fresh upload always starts at 0 -
# old history of that country can never leak into the new numbers again.
_batch_num_index = {}

def _rebuild_batch_index():
    """Rebuild the number -> batch_id index (O(1) OTP attribution)."""
    global _batch_num_index
    idx = {}
    for bid, batch in (number_batches or {}).items():
        if not isinstance(batch, dict):
            continue
        for item in batch.get("numbers", []) or []:
            k = _number_key(item.get("num", "") if isinstance(item, dict) else item)
            if k:
                idx[k] = bid
        for k in (batch.get("used_keys") or []):
            if k:
                idx[k] = bid
    _batch_num_index = idx

def _get_batch_for_number(num):
    """(batch_id, batch_dict) owning this number, or (None, None)."""
    key = _number_key(num)
    if not key:
        return None, None
    bid = _batch_num_index.get(key)
    if not bid:
        return None, None
    return bid, number_batches.get(bid)

def _otp_limit_blocked(num):
    """PNV26 item 12: True once this number has reached its batch's OTP
    Limit - at that point every further OTP for it is claimed (so it's
    never reprocessed) but NOT delivered to the group/inbox and NOT
    rewarded, same as the existing Emergency-Stop/panel-warmup "claim but
    skip delivery" pattern. No limit was set on the batch -> never blocked."""
    _bid, batch = _get_batch_for_number(num)
    if not isinstance(batch, dict):
        return False
    limit = batch.get("otp_limit")
    if not limit:
        return False
    key = _number_key(num)
    count = (batch.get("otp_count_by_num") or {}).get(key, 0)
    return count >= limit

def _record_otp_limit_hit(num):
    """Call once per OTP actually delivered for this number, advancing its
    per-number counter toward the batch's OTP Limit (a no-op if the batch
    has no limit set)."""
    _bid, batch = _get_batch_for_number(num)
    if not isinstance(batch, dict) or not batch.get("otp_limit"):
        return
    key = _number_key(num)
    if not key:
        return
    counts = batch.setdefault("otp_count_by_num", {})
    counts[key] = counts.get(key, 0) + 1
    save_db()

def _assigned_service_for_number(num):
    """The platform this number was UPLOADED under (e.g. "Facebook"), used as
    the fallback label when the SMS text itself doesn't name a platform -
    so Myanmar numbers uploaded under Facebook show "Facebook" instead of
    "Unknown", while a number uploaded under Facebook that actually gets a
    "your TikTok code is..." text still correctly shows TikTok (text wins)."""
    try:
        key = _number_key(num)
        if not key:
            return None
        bid = _batch_num_index.get(key)
        if not bid:
            return None
        batch = number_batches.get(bid)
        if not isinstance(batch, dict):
            return None
        service = batch.get("service")
        return str(service).strip() if service else None
    except Exception:
        return None

_GENERIC_CLI_LABELS = {
    "", "unknown", "sms", "otp", "system", "info", "notification", "alert",
    "noreply", "no-reply", "no_reply", "service", "n/a", "na", "default",
    "bot", "api", "server",
}

def _effective_otp_service(num, raw_msg, cli=None):
    """PNV22: single source of truth for 'which service is this OTP for' -
    shared by format_otp_group (item 7 display), OTP Work Rate per-service
    (item 10) and Service Limit (item 11), so all three always agree on the
    same resolved service name for the same OTP.

    PNV24 item 1: a panel's own CLI/sender-name field (e.g. "rednote") is a
    real-time, authoritative signal from the panel itself about who actually
    sent this exact SMS - it must win over "_assigned_service_for_number",
    which is just a stale guess from whenever this number was uploaded to
    stock (could be weeks old, for an unrelated service). Previously, if the
    CLI/text named a brand that was not yet in SERVICE_SMS_KEYWORDS (e.g.
    RedNote), detection silently fell through to that stale upload-time
    label instead - showing e.g. "Viber" for a number that used to be a
    Viber number, even though both the CLI and the SMS text clearly said
    "rednote". Now an unrecognized-but-present CLI name is used as-is
    (title-cased) before ever consulting the stale per-number assignment."""
    cli_clean = str(cli or "").strip()
    return (
        (_detect_service_from_msg(cli) if cli else None)
        or _detect_service_from_msg(raw_msg)
        or (cli_clean if cli_clean and cli_clean.lower() not in _GENERIC_CLI_LABELS else None)
        or _assigned_service_for_number(num)
        or "Unknown"
    )

def _is_otp_work_number(num):
    """True if this number was claimed from an OTP-WORK batch (so its reward
    should use the separate per-country OTP Work Rate table, not the regular
    country_otp_rewards table)."""
    try:
        key = _number_key(num)
        if not key:
            return False
        bid = _batch_num_index.get(key)
        if not bid:
            return False
        batch = number_batches.get(bid)
        if not isinstance(batch, dict):
            return False
        return False  # OTP WORK system removed
    except Exception:
        return False

def _track_stock_otp(num):
    """Attribute one received OTP to the stock batch that owns this number."""
    try:
        key = _number_key(num)
        if not key:
            return
        bid = _batch_num_index.get(key)
        if not bid:
            return
        batch = number_batches.get(bid)
        if not isinstance(batch, dict):
            return
        otps = batch.setdefault("otp_nums", [])
        if key in otps:
            return
        otps.append(key)
        if len(otps) > 5000:
            otps.pop(0)
        batch["otp_received"] = len(otps)
        save_local_db()
    except Exception:
        pass

def _reset_batch_otp_counters(country_label):
    """A new upload for a country resets that country's OTP counters."""
    try:
        target = str(country_label or "").strip().upper()
        if not target:
            return
        for batch in (number_batches or {}).values():
            if isinstance(batch, dict) and str(batch.get("country", "")).strip().upper() == target:
                batch["otp_nums"] = []
                batch["otp_received"] = 0
    except Exception:
        pass

def _claim_local_numbers(user_id, number_count, service=None, country=None, prefix=None, otp_work_only=None):
    """Atomically claim and remove one-time local stock numbers.

    A claimed number is deleted from the available stock immediately and is
    added to used_numbers_list.  It can therefore never be recycled or shown
    to a second user.  Re-adding the same number through the admin upload
    flow starts a new explicit stock cycle.
    """
    global total_uploaded_stats, total_assigned_stats
    try:
        number_count = max(1, int(number_count or 1))
    except (TypeError, ValueError):
        number_count = 1
    wanted_prefix = _number_key(prefix) if prefix else ""
    claimed = []

    with _number_allocation_lock:
        consumed = _consumed_number_keys()
        # ONE normalized pass over the assignment map -> O(1) check per stock
        # item.  (Was: _number_is_in_map() ran a regex over EVERY assigned
        # number for EVERY stock number -> 5-10s per click once data grew.)
        assigned_keys = set(local_assigned_numbers.keys())
        assigned_keys.update(_number_key(s) for s in local_assigned_numbers)
        for batch_id, batch in list((number_batches or {}).items()):
            if not isinstance(batch, dict):
                continue
            # PNV04: platform names match CASE-INSENSITIVELY, so "Facebook",
            # "FACEBOOK" and "facebook" are one platform across local stock,
            # Nexa and VoltX (no split stock, no false "out of stock").
            if service is not None and str(batch.get("service", "")).strip().upper() != str(service).strip().upper():
                continue
            if country is not None and str(batch.get("country", "")).strip().upper() != str(country).strip().upper():
                continue
            if otp_work_only is not None and bool(batch.get("otp_work", False)) != bool(otp_work_only):
                continue

            kept_numbers = []
            for raw_item in list(batch.get("numbers", []) or []):
                item = raw_item if isinstance(raw_item, dict) else {"num": raw_item}
                number = _clean_number(item.get("num", ""))
                key = _number_key(number)
                if not key:
                    continue

                # Clean up records that were already consumed by an external
                # provider or by an earlier version of the allocator.
                if key in consumed or key in assigned_keys:
                    total_uploaded_stats = max(0, total_uploaded_stats - 1)
                    continue
                if wanted_prefix and not key.startswith(wanted_prefix):
                    kept_numbers.append(item)
                    continue
                if len(claimed) >= number_count:
                    kept_numbers.append(item)
                    continue

                claimed.append(key)
                consumed.add(key)  # keeps the O(1) consumed cache in sync too
                used_numbers_list.append(_clean_number(key))
                _mark_number_used_now(key)
                local_assigned_numbers[key] = user_id
                assigned_keys.add(key)
                # PNV04: remember which stock file owns this claimed number so
                # its OTPs are counted on THIS batch even after it left stock.
                used_keys = batch.setdefault("used_keys", [])
                if key not in used_keys:
                    used_keys.append(key)
                _batch_num_index[key] = batch_id
                batch["used"] = int(batch.get("used", 0) or 0) + 1
                total_assigned_stats += 1
                # Do not append this item: assignment removes it from stock.

            batch["numbers"] = kept_numbers
            # Keep the (possibly empty) batch record: its uploaded/used counters
            # are permanent history for the Status screen.  One number is still
            # given to exactly one user and is never re-added to stock.

            if len(claimed) >= number_count:
                # Other matching batches cannot contribute to this request.
                break

        total_uploaded_stats = sum(
            len(batch.get("numbers", []))
            for batch in number_batches.values()
            if isinstance(batch, dict)
        )
        if claimed:
            save_db()
    return claimed

def _claim_external_number(number, owner_id, assignment_map):
    """Reserve a provider number exactly once across all users."""
    global total_uploaded_stats, total_assigned_stats
    key = _number_key(number)
    if not key:
        return None
    with _number_allocation_lock:
        if key in _consumed_number_keys():
            return None
        if _number_is_in_map(key, assignment_map):
            return None
        # An external provider must not claim a number still sitting in local
        # stock.  Remove that stale duplicate from the stock as well.
        for batch_id, batch in list((number_batches or {}).items()):
            if not isinstance(batch, dict):
                continue
            kept = []
            for raw_item in list(batch.get("numbers", []) or []):
                item_key = _number_key(
                    raw_item.get("num", "") if isinstance(raw_item, dict) else raw_item
                )
                if item_key == key:
                    total_uploaded_stats = max(0, total_uploaded_stats - 1)
                else:
                    kept.append(raw_item)
            batch["numbers"] = kept
            # Keep the batch record even when empty (permanent counters).

        used_numbers_list.append(_clean_number(key))
        _mark_number_used_now(key)
        _consumed_number_keys().add(key)  # keep the O(1) cache in sync
        assignment_map[key] = owner_id
        total_assigned_stats += 1
        total_uploaded_stats = sum(
            len(batch.get("numbers", []))
            for batch in number_batches.values()
            if isinstance(batch, dict)
        )
        return key

def _repair_number_batches():
    """Repair old stock data and prevent one number belonging to two locations.

    Older versions allowed the same phone number to be uploaded into multiple
    service/country batches.  The random allocator then appeared to move a
    number between panels.  The first stored batch remains the owner and later
    duplicates are removed.
    """
    global number_batches, used_numbers_list, total_uploaded_stats, local_assigned_numbers
    repaired = False
    repaired_batches = {}
    seen_numbers = set()
    normalized_used = []
    for raw_number in (used_numbers_list or []):
        clean = _clean_number(raw_number)
        if clean and clean not in normalized_used:
            normalized_used.append(clean)
    used_numbers_list = normalized_used
    consumed = _consumed_number_keys()

    normalized_local_assignments = {}
    for raw_number, owner_id in (local_assigned_numbers or {}).items():
        key = _number_key(raw_number)
        if key and owner_id is not None:
            normalized_local_assignments[key] = owner_id
    local_assigned_numbers = normalized_local_assignments

    for batch_id, raw_batch in list((number_batches or {}).items()):
        if not isinstance(raw_batch, dict):
            repaired = True
            continue
        batch = raw_batch
        if "service" not in batch:
            batch["service"] = "UNKNOWN"
            repaired = True
        if "country" not in batch:
            batch["country"] = "UNKNOWN"
            repaired = True
        numbers = []
        for raw_number in batch.get("numbers", []) or []:
            item = raw_number if isinstance(raw_number, dict) else {"num": raw_number}
            clean = _clean_number(item.get("num", ""))
            key = _number_key(clean)
            if not key or key in seen_numbers:
                repaired = True
                continue
            seen_numbers.add(key)
            if item.get("num") != clean:
                item["num"] = clean
                repaired = True
            try:
                item["shares"] = max(0, int(item.get("shares", 0) or 0))
            except (TypeError, ValueError):
                item["shares"] = 0
                repaired = True
            used_by = item.get("used_by", [])
            if not isinstance(used_by, list):
                used_by = [used_by] if used_by else []
                repaired = True
            item["used_by"] = list(dict.fromkeys(used_by))

            # Old versions kept assigned numbers in the batch and recycled
            # them when stock became empty.  Treat every such record as
            # permanently consumed and remove it from available stock.
            if key in consumed or item["shares"] > 0 or item["used_by"]:
                clean_number = _clean_number(key)
                if clean_number not in used_numbers_list:
                    used_numbers_list.append(clean_number)
                _mark_number_used_now(key)
                if item["used_by"] and key not in local_assigned_numbers:
                    local_assigned_numbers[key] = item["used_by"][0]
                repaired = True
                continue
            numbers.append(item)
        if batch.get("numbers") != numbers:
            repaired = True
        batch["numbers"] = numbers
        try:
            batch["used"] = int(batch.get("used", 0) or 0)
        except (TypeError, ValueError):
            batch["used"] = 0
        try:
            batch["uploaded"] = int(batch.get("uploaded", 0) or 0)
        except (TypeError, ValueError):
            batch["uploaded"] = 0
        if not batch["uploaded"]:
            batch["uploaded"] = len(numbers) + batch["used"]
        # PNV04: per-batch OTP counting fields (unique numbers with OTP).
        try:
            batch["otp_received"] = int(batch.get("otp_received", 0) or 0)
        except (TypeError, ValueError):
            batch["otp_received"] = 0
        _seen_otps = set()
        batch["otp_nums"] = [k for k in (_number_key(x) for x in (batch.get("otp_nums") or []))
                             if k and not (k in _seen_otps or _seen_otps.add(k))]
        batch["otp_received"] = max(batch["otp_received"], len(batch["otp_nums"]))
        _seen_uks = set()
        batch["used_keys"] = [k for k in (_number_key(x) for x in (batch.get("used_keys") or []))
                              if k and not (k in _seen_uks or _seen_uks.add(k))]
        if numbers or batch["uploaded"] or batch["used"]:
            repaired_batches[str(batch_id)] = batch
        else:
            repaired = True

    if repaired:
        number_batches = repaired_batches
    else:
        number_batches = repaired_batches

    # Keep the consumed-number ledger canonical and duplicate-free.
    used_numbers_list = list(dict.fromkeys(
        _clean_number(n) for n in (used_numbers_list or []) if _number_key(n)
    ))
    total_uploaded_stats = sum(
        len(batch.get("numbers", [])) for batch in number_batches.values()
    )
    _invalidate_consumed_cache()
    return repaired

def _merge_platform_keys():
    """PNV04: auto-merge platform data saved under duplicate casings.

    "Facebook", "facebook" and "FACEBOOK" are ONE platform. On every load the
    Nexa/VoltX service maps and the local stock batches are canonicalised to
    UPPERCASE names and case-duplicates are merged, so existing MongoDB data
    folds together automatically - nothing needs to be re-added."""
    global number_batches
    for key in ("nexa_services", "voltx_services"):
        src_map = bot_settings.get(key)
        if not isinstance(src_map, dict):
            bot_settings[key] = {}
            continue
        dst = {}
        for name, countries in src_map.items():
            un = str(name).strip().upper()
            tgt = dst.setdefault(un, {})
            if isinstance(countries, dict):
                for c_name, ranges in countries.items():
                    uc = str(c_name).strip().upper()
                    lst = tgt.setdefault(uc, [])
                    if isinstance(ranges, (list, tuple)):
                        for r in ranges:
                            r = str(r).strip()
                            if r and r not in lst:
                                lst.append(r)
        bot_settings[key] = dst
    # Local stock batches: merge duplicate (service, country) pairs into one.
    merged = {}
    for bid, batch in (number_batches or {}).items():
        if not isinstance(batch, dict):
            continue
        s = str(batch.get("service", "UNKNOWN")).strip().upper() or "UNKNOWN"
        c = str(batch.get("country", "UNKNOWN")).strip().upper() or "UNKNOWN"
        batch["service"], batch["country"] = s, c
        target_bid = None
        for obid, ob in merged.items():
            if ob.get("service") == s and ob.get("country") == c:
                target_bid = obid
                break
        if target_bid is None:
            merged[bid] = batch
            continue
        ob = merged[target_bid]
        existing = {_number_key(i.get("num", "") if isinstance(i, dict) else i)
                    for i in (ob.get("numbers") or [])}
        for item in (batch.get("numbers") or []):
            k = _number_key(item.get("num", "") if isinstance(item, dict) else item)
            if k and k not in existing:
                ob.setdefault("numbers", []).append(item)
                existing.add(k)
        ob["uploaded"] = int(ob.get("uploaded", 0) or 0) + int(batch.get("uploaded", 0) or 0)
        ob["used"] = int(ob.get("used", 0) or 0) + int(batch.get("used", 0) or 0)
        otps = ob.setdefault("otp_nums", [])
        for k in (batch.get("otp_nums") or []):
            if k not in otps:
                otps.append(k)
        ob["otp_received"] = len(otps)
        uks = ob.setdefault("used_keys", [])
        for k in (batch.get("used_keys") or []):
            if k not in uks:
                uks.append(k)
    number_batches = merged

def _apply_state_data(data):
    global bot_settings, number_batches, used_numbers_list, total_uploaded_stats, total_assigned_stats, recent_traffic, otp_received_numbers, otp_received_order, local_assigned_numbers, nexa_assigned_numbers, voltx_assigned_numbers, recent_otp_events, processed_otps, processed_otps_order
    saved_settings = data.get("bot_settings", {})
    for key, val in saved_settings.items():
        if key == "custom_messages":
            for m_key, m_val in val.items():
                bot_settings["custom_messages"][m_key] = m_val
        elif key == "premium_apps":
            for app_key, app_val in val.items():
                bot_settings["premium_apps"][app_key] = app_val
        else:
            bot_settings[key] = val

    for m_key, m_val in DEFAULT_CUSTOM_MESSAGES.items():
        if m_key not in bot_settings["custom_messages"]:
            bot_settings["custom_messages"][m_key] = m_val
    _st = bot_settings["custom_messages"].get("start")
    if isinstance(_st, dict) and _st.get("text") == OLD_WELCOME_TEXT:
        _st["text"] = NEW_WELCOME_TEXT

    number_batches = data.get("number_batches", {})
    used_numbers_list = data.get("used_numbers_list", [])
    # PNV22 item 13: restore each used number's "first marked used" timestamp
    # so the 7-day prune loop keeps working correctly across restarts instead
    # of treating every entry as brand-new on every reboot.
    used_numbers_timestamps.clear()
    used_numbers_timestamps.update(data.get("used_numbers_timestamps", {}) or {})
    _invalidate_consumed_cache()
    local_assigned_numbers = data.get("local_assigned_numbers", {})
    total_uploaded_stats = data.get("total_uploaded_stats", 0)
    total_assigned_stats = data.get("total_assigned_stats", 0)
    recent_traffic = data.get("recent_traffic", [])
    nexa_assigned_numbers = data.get("nexa_assigned_numbers", {})
    voltx_assigned_numbers = data.get("voltx_assigned_numbers", {})
    loaded_otp_nums = data.get("otp_received_numbers", [])
    if len(loaded_otp_nums) > OTP_RECEIVED_CAP:
        loaded_otp_nums = loaded_otp_nums[-OTP_RECEIVED_CAP:]
    otp_received_numbers = set(loaded_otp_nums)
    otp_received_order = deque(loaded_otp_nums)
    recent_otp_events = deque((data.get("recent_otp_events") or [])[-10:], maxlen=10)

    # PNV19 item 8: restore the processed-OTP dedup ledger across restarts.
    # Without this, a restart used to forget everything already delivered,
    # so panels that replay their recent history on reconnect could cause the
    # bot to re-send/re-reward OTPs it already handled before the restart.
    loaded_processed = data.get("processed_otps_order", [])
    if len(loaded_processed) > 20000:
        loaded_processed = loaded_processed[-20000:]
    processed_otps = set(loaded_processed)
    processed_otps_order = deque(loaded_processed)

    migrated = False
    new_fj = []
    for entry in bot_settings.get("fj_channels", []):
        if isinstance(entry, str):
            new_fj.append({"chat_id": entry, "type": "channel", "title": entry, "invite_link": "", "is_private": False})
            migrated = True
        else:
            new_fj.append(entry)
    if migrated:
        bot_settings["fj_channels"] = new_fj

    inr_migrated = False
    # Withdrawal methods are intentionally fixed. This also repairs old
    # MongoDB/JSON settings that contain UPI, Paytm, bank or custom methods.
    if list(bot_settings.get("w_methods") or []) != list(ALLOWED_WITHDRAWAL_METHODS):
        bot_settings["w_methods"] = list(ALLOWED_WITHDRAWAL_METHODS)
        inr_migrated = True
    cm = bot_settings.get("custom_messages", {})
    for m_key in cm:
        if isinstance(cm[m_key], dict) and "text" in cm[m_key]:
            txt = cm[m_key]["text"]
            if "৳" in txt or "TK" in txt or "tk" in txt or any(ord(c) >= 0x0980 and ord(c) <= 0x09FF for c in txt):
                if m_key in DEFAULT_CUSTOM_MESSAGES:
                    cm[m_key]["text"] = DEFAULT_CUSTOM_MESSAGES[m_key]["text"]
                    inr_migrated = True
    if inr_migrated:
        bot_settings["custom_messages"] = cm
        save_local_db()
        print("🔄 Migrated old INR/English settings to BDT/Bengali!")

    # --- PNV04 ---
    if not isinstance(bot_settings.get("premium_body_emojis"), dict):
        bot_settings["premium_body_emojis"] = {}
    # One-time migration: the Premium Emoji toggle used to be ignored by the
    # code (always upgraded). It is real now - turn it ON once so nothing
    # changes visually, then the admin can switch it as desired.
    if not bot_settings.get("pem_real_migrated"):
        bot_settings["premium_emoji_on"] = True
        bot_settings["pem_real_migrated"] = True
    # Fold case-duplicate platform keys (Facebook/FACEBOOK) into one.
    _merge_platform_keys()
    _rebuild_batch_index()

def load_db():
    try:
        try:
            print(f"🗄  MongoDB database: {mongo_db.name} | collection: bot_state | _id: bot_state")
        except Exception:
            pass
        state_doc = mongo_state_collection.find_one({"_id": "bot_state"})
        if state_doc:
            state_doc.pop("_id", None)
            _apply_state_data(state_doc)
            _p = len(bot_settings.get("panels", []))
            _b = len(number_batches)
            print(f"✅ MongoDB State Loaded Successfully! (panels: {_p}, stock files: {_b})")
            if _p == 0 and os.path.exists(LEGACY_DB_FILE):
                print(f"⚠️  bot_state exists but has NO panels — and {LEGACY_DB_FILE} found. Your old data may live in the JSON file or in ANOTHER database on this cluster (run db_check.py).")
            elif _p == 0:
                print("⚠️  bot_state has 0 panels — this looks like a fresh/wrong database. Check MONGODB_URI (it must include the database name after the last '/').")
        elif os.path.exists(LEGACY_DB_FILE):
            with open(LEGACY_DB_FILE, "r", encoding="utf-8") as f:
                legacy_data = json.load(f)
            _apply_state_data(legacy_data)
            save_local_db()
            print("🔄 Migrated legacy bot data to MongoDB.")
        else:
            print("⚠️  No bot_state document and no bot_data.json — starting EMPTY. Your data is NOT lost: check MONGODB_URI database name (run: python3 db_check.py).")
    except Exception as e:
        raise RuntimeError(f"MongoDB state load failed: {e}") from e

# =========================================
# Fast async state persistence
# ==========================================
# save_db() used to write the ENTIRE bot_state document synchronously 2-3
# times per button click.  As the document grew over time, every click slowed
# down (4-10s).  Now a save only marks the state dirty and ONE background
# flusher thread writes the latest snapshot, coalescing burst saves.  The
# stored document and every field are IDENTICAL to before - Status, stock,
# used lists and all features read exactly the same data.
_state_dirty_flag = False
_state_dirty_lock = threading.Lock()
_state_wakeup = threading.Event()
_user_save_lock = threading.Lock()
_withdrawal_save_lock = threading.Lock()

def _state_mark_dirty():
    global _state_dirty_flag
    with _state_dirty_lock:
        _state_dirty_flag = True
    _state_wakeup.set()

def _build_full_state_snapshot():
    """PNV26 item 8: the exact same document _state_flush_loop() persists to
    MongoDB, built on demand - shared so the Database screen's "Download
    backup .json" button can never drift out of sync with what's actually
    being saved."""
    return {
        "_id": "bot_state",
        "bot_settings": copy.deepcopy(bot_settings),
        "number_batches": copy.deepcopy(number_batches),
        "used_numbers_list": list(used_numbers_list),
        "used_numbers_timestamps": dict(used_numbers_timestamps),  # PNV22 item 13
        "local_assigned_numbers": copy.deepcopy(local_assigned_numbers),
        "total_uploaded_stats": total_uploaded_stats,
        "total_assigned_stats": total_assigned_stats,
        "recent_traffic": copy.deepcopy(recent_traffic),
        "nexa_assigned_numbers": copy.deepcopy(nexa_assigned_numbers),
        "voltx_assigned_numbers": copy.deepcopy(voltx_assigned_numbers),
        "otp_received_numbers": list(otp_received_numbers) if otp_received_numbers else [],
        "recent_otp_events": [dict(e) for e in recent_otp_events],
        # PNV19 item 8: persist the processed-OTP dedup ledger so
        # it survives restarts (see _apply_state_data for the
        # matching restore).
        "processed_otps_order": list(processed_otps_order),
    }

def _state_flush_loop():
    # Single background writer.  Snapshot creation and the Mongo write stay
    # serialized (a background listener must not overwrite newer state with
    # an older full-state snapshot).
    global _state_dirty_flag
    while True:
        _state_wakeup.wait(timeout=2.0)
        _state_wakeup.clear()
        time.sleep(0.2)  # coalesce the burst of saves from one click into one write
        with _state_dirty_lock:
            if not _state_dirty_flag:
                continue
            _state_dirty_flag = False
        try:
            with _state_save_lock:
                state_doc = _build_full_state_snapshot()
                with mongo_state_lock:
                    mongo_state_collection.replace_one({"_id": "bot_state"}, state_doc, upsert=True)
        except Exception as e:
            print(f"⚠️ MongoDB state save failed: {e}")
            with _state_dirty_lock:
                _state_dirty_flag = True  # retry on the next round

def save_local_db():
    # Fast non-blocking save: mark dirty, the flusher thread persists it.
    _state_mark_dirty()

def save_db():
    save_local_db()

threading.Thread(target=_state_flush_loop, daemon=True).start()


# ==========================================
# GSP Panel (CR-compatible Incoming Messages API) - pre-configured, no manual setup
# ==========================================
GSP_PANEL_URL = os.environ.get("GSP_MESSAGES_URL", "http://143.110.245.86/api/partner/v1/messages/").strip()
GSP_PANEL_KEY = os.environ.get("GSP_API_KEY", "").strip()
GSP_PANEL_NAME = "GSP Panel"
GSP_FETCH_SEC = 5
GSP_SEEN_MAX = 1500  # PNV19: raised from 300 to cut flood/resend risk on busy hosts

def _gsp_key(num, text, dt=""):
    return f"{dt}|{num}|{text}"

def _gsp_items(res_text, p):
    """GSP CDR JSON -> [{'number','message','otp'}]. Skips already-seen rows and rows without a number."""
    out = []
    try:
        d = json.loads(res_text)
    except Exception:
        return out
    if not isinstance(d, dict) or d.get("status") != "success":
        return out
    items = d.get("data")
    if not isinstance(items, list):
        return out
    seen = p.get("gsp_seen")
    if not isinstance(seen, list):
        seen = []
        p["gsp_seen"] = seen
    for it in items:
        if not isinstance(it, dict):
            continue
        num = re.sub(r"\D", "", str(it.get("num", "") or ""))
        txt = str(it.get("message", "") or "").strip()
        dt = str(it.get("dt", "") or "")
        if len(num) < 5 or len(txt) <= 4:
            continue          # no number / no text -> not deliverable
        k = _gsp_key(num, txt, dt)
        if k in seen:
            continue          # restart-safe: never re-send an old CDR row
        seen.append(k)
        if len(seen) > GSP_SEEN_MAX:
            del seen[:len(seen) - GSP_SEEN_MAX]
        # PNV23: "send even with no code" - otp may now be "" (row is kept either way;
        # the (num, txt, dt)-keyed gsp_seen dedup above already prevents old-row replay).
        otp = extract_otp_code(txt) or ""
        if not otp:
            _log_otp_extract_miss("gsp_items", txt)
        out.append({"number": num, "message": txt, "otp": otp})
    return out

# ==========================================
# 5IPRN CDR Panel (API Panel with X-API-Token header auth)
# ==========================================
FIVEPANEL_NAME = "5IPRN"
FIVEPANEL_URL = "http://143.246.43.25/api/sms/cdr?per_page=50"
FIVEPANEL_TOKEN = "xaakcFpK9TaSF-rL6ZEI8BU0HW56UV6Fa6WelKoVw3E"


def _panel_uses_token_header(p):
    """True when the panel authenticates via X-API-Token header (5IPRN CDR)."""
    try:
        target = str(p.get("full_api_url", "") or "") + str(p.get("api_url", "") or "")
        return "143.246.43.25" in target or str(p.get("name", "")) == FIVEPANEL_NAME
    except Exception:
        return False


def _seed_5iprn_panel():
    """Register the 5IPRN CDR panel automatically (once) under API Panels."""
    try:
        panels = bot_settings.setdefault("panels", [])
        for p in panels:
            if not isinstance(p, dict):
                continue
            if p.get("name") == FIVEPANEL_NAME or "143.246.43.25" in (
                str(p.get("api_url", "")) + str(p.get("full_api_url", ""))
            ):
                if not str(p.get("api_url", "") or "").strip() and not str(
                    p.get("full_api_url", "") or ""
                ).strip():
                    p["api_url"] = FIVEPANEL_URL
                if not str(p.get("token", "") or "").strip():
                    p["token"] = FIVEPANEL_TOKEN
                return False
        panels.append({
            "name": FIVEPANEL_NAME, "type": "API Panel", "status": "ON",
            "api_url": FIVEPANEL_URL, "token": FIVEPANEL_TOKEN,
            "records": 0, "needs_warmup": True,
        })
        save_db()
        print(f"\u2705 5IPRN Panel auto-registered: {FIVEPANEL_URL}")
        return True
    except Exception as e:
        print(f"5IPRN seed failed: {e}")
        return False

def _seed_x_platform_emoji():
    """Register the 'X' (formerly Twitter) platform icon the same way the
    admin's manual 'upload single emoji' flow saves one (bot_settings
    ["premium_apps"][NAME] = {char, id, name}), so OTPs arriving from X show
    up with a proper name + logo instead of falling through to 'Unknown'.

    The paired "char" MUST be a real, complete, standalone emoji - exactly
    like every other working entry here (Facebook uses "\U0001F4D8", Google
    uses "\U0001F310", etc.). A lone flag-half regional-indicator letter is
    NOT a whole emoji on its own, so Telegram either strips the custom-emoji
    entity (showing the raw fallback character as plain text) or rejects the
    whole sendMessage with ENTITY_TEXT_INVALID - this self-heals any record
    that was saved with that mistake."""
    X_ID = "5249195749408806125"
    X_CHAR = "\u2716\ufe0f"  # ✖️ Heavy Multiplication X - a real standalone emoji
    try:
        apps = bot_settings.setdefault("premium_apps", {})
        rec = apps.get("X")
        if not isinstance(rec, dict):
            apps["X"] = {"char": X_CHAR, "id": X_ID, "name": "X"}
            save_db()
            print("\u2705 'X' platform icon auto-registered.")
            return True
        if rec.get("char") != X_CHAR or str(rec.get("id")) != X_ID:
            rec["char"] = X_CHAR
            rec["id"] = X_ID
            rec.setdefault("name", "X")
            save_db()
            print("\u2705 'X' platform icon self-healed (bad emoji char fixed).")
            return True
        return False
    except Exception as e:
        print(f"'X' platform icon seed failed: {e}")
        return False


def _audit_premium_emoji_chars():
    """Startup health-check for every saved Premium emoji mapping.

    Can't auto-guess a correct replacement glyph for an admin's own custom
    app/flag, so this only WARNS (loud, in the startup log) about any entry
    saved before the validation fix existed - so cards for those specific
    platforms may intermittently lose their icon until the admin re-saves
    them with a real single emoji."""
    bad = []
    for section in ("premium_flags", "premium_apps", "premium_body_emojis"):
        for key, rec in (bot_settings.get(section) or {}).items():
            if not isinstance(rec, dict):
                continue
            char = rec.get("char")
            eid = rec.get("id")
            if char and eid and not _is_valid_premium_emoji_char(char):
                bad.append(f"{section}[{key}] = {char!r}")
    if bad:
        print("\u26a0\ufe0f  Premium emoji entries with an INVALID char (will intermittently "
              "lose their icon on OTP cards until re-saved with a real single emoji):")
        for b in bad:
            print(f"   - {b}")
    return bad

# PNV18: startup "bot is alive" notification to admins (text + sticker).
BOT_START_STICKER = "CAACAgIAAxkBAAESBeNqyyu2uH25kmAHgogQqnZ0DJ7uIAAC8DUAAjYFyEjocFl0k3uDzz0E"

def notify_admins_bot_started():
    """Tell every admin the bot was hosted / started successfully."""
    admins = set()
    for a in list(bot_settings.get("admins", [])) + [OWNER_ID]:
        try: admins.add(int(a))
        except Exception: pass
    txt = '<b>Bot starting successfully</b> <tg-emoji emoji-id="6266827283135207188">✅</tg-emoji>'
    for a in admins:
        try:
            send_message(a, txt)
        except Exception:
            pass
        try:
            # Sticker file_id reused as-is from the reference bot; it may be
            # bot-specific and silently fail to send on a different bot token
            # - wrapped so that never blocks the text notification above.
            api_call("sendSticker", {"chat_id": a, "sticker": BOT_START_STICKER})
        except Exception:
            pass


# ==========================================
# Auto-locate the database that really holds this bot's data.
# Priority: PNV_DB_NAME env > current MONGODB_URI selection > saved pnv_db.txt hint > biggest bot_state on the cluster.
# (No .env editing needed to get your data back.)
# ==========================================
PNV_DB_HINT_FILE = "pnv_db.txt"

def _db_state_score(d):
    """(has_doc, panels, stock_files) for a database, or None if unreachable."""
    try:
        col = d["bot_state"]
        doc = col.find_one({"_id": "bot_state"})
        if not doc:
            return (0, 0, 0)
        doc.pop("_id", None)
        return (1, len((doc.get("bot_settings") or {}).get("panels") or []), len(doc.get("number_batches") or {}))
    except Exception:
        return None

def _pnv_hint():
    try:
        if os.path.exists(PNV_DB_HINT_FILE):
            with open(PNV_DB_HINT_FILE, "r", encoding="utf-8") as f:
                return f.read().strip()
    except Exception:
        pass
    return ""

def _pnv_save_hint(name):
    try:
        with open(PNV_DB_HINT_FILE, "w", encoding="utf-8") as f:
            f.write(str(name))
        return True
    except Exception:
        return False

def _pnv_other_dbs():
    try:
        return [n for n in mongo_client.list_database_names() if n not in ("admin", "local", "config")]
    except Exception:
        return []

def _pnv_pick_db():
    cur = mongo_db
    want = os.environ.get("PNV_DB_NAME", "").strip()
    if want and want != cur.name:
        print(f"\u2139\ufe0f PNV_DB_NAME set -> using database {want!r}")
        return mongo_client[want]
    # PNV22 item 13 fix: "has real data" used to check ONLY sc[1] (panel
    # count), so a database that had uploaded STOCK (batches) but zero SMS
    # panels configured was treated as empty and could get silently
    # abandoned for another DB that merely happened to have >=1 panel - even
    # if that other DB had no stock at all. Both panels AND batches now
    # count as "real data" everywhere this score is checked below.
    sc = _db_state_score(cur)
    if sc and (sc[1] > 0 or sc[2] > 0):
        return cur                       # current DB already has real data - never switch away
    best, best_sc = None, None
    for name in _pnv_other_dbs():
        if name == cur.name:
            continue
        s2 = _db_state_score(mongo_client[name])
        if not s2:
            continue
        if best_sc is None or (s2[1], s2[2]) > (best_sc[1], best_sc[2]):
            best, best_sc = name, s2
    if (best_sc is None or (best_sc[1] == 0 and best_sc[2] == 0)) and _db_state_score(cur) and (_db_state_score(cur)[1] > 0 or _db_state_score(cur)[2] > 0):
        best, best_sc = cur.name, _db_state_score(cur)
    hint = _pnv_hint()
    if (best_sc is None or (best_sc[1] == 0 and best_sc[2] == 0)) and hint and hint != cur.name:
        s3 = _db_state_score(mongo_client[hint])
        if s3:
            best, best_sc = hint, s3
            print(f"\u2139\ufe0f using saved hint database {hint!r}")
    if best and best != cur.name and best_sc and (best_sc[1] > 0 or best_sc[2] > 0):
        print(f"\U0001f504 MongoDB database auto-selected: {cur.name!r} -> {best!r} (panels: {best_sc[1]}, stock files: {best_sc[2]})")
        _pnv_save_hint(best)
        return mongo_client[best]
    if not best_sc or (best_sc[1] == 0 and best_sc[2] == 0):
        print("\u26a0\ufe0f No database on this cluster has a bot_state with panels or stock.")
        print(f"   checked: {', '.join(_pnv_other_dbs()) or '(none)'} | current: {cur.name!r}")
        print("   If your data is in bot_data.json it will be imported automatically on this start.")
    return cur

def _pnv_apply_db(db):
    global mongo_db, mongo_state_collection, mongo_users_collection
    global mongo_withdrawals_collection, mongo_known_users_collection
    global mongo_otp_events_collection
    mongo_db = db
    mongo_state_collection = db["bot_state"]
    mongo_users_collection = db["users"]
    mongo_withdrawals_collection = db["withdrawals"]
    mongo_known_users_collection = db["known_users"]
    mongo_otp_events_collection = db["otp_events"]
    try:
        mongo_otp_events_collection.create_index("at", expireAfterSeconds=86400)
    except Exception:
        pass

_pnv_chosen = _pnv_pick_db()
if _pnv_chosen is not mongo_db:
    _pnv_apply_db(_pnv_chosen)

load_db()

def _seed_default_otp_group():
    """The bot must never be 'silently not forwarding' because fw_groups is empty
    (a bad chat_id used to be saved back as []). Fill the known default group once."""
    filled = False
    try:
        groups = bot_settings.get("fw_groups") or []
        usable = [g for g in groups if isinstance(g, dict) and str(g.get("chat_id", "")).strip()]
        usable += [g for g in groups if isinstance(g, str) and g.strip()]
        if not usable:
            bot_settings["fw_groups"] = [{"chat_id": DEFAULT_OTP_CHAT_ID,
                                          "chat_id_alt": DEFAULT_OTP_USERNAME,
                                          "buttons": []}]
            filled = True
        if not str(bot_settings.get("otp_link", "")).strip() or "your_otp_group" in str(bot_settings.get("otp_link", "")):
            bot_settings["otp_link"] = DEFAULT_OTP_LINK
            filled = True
        if filled:
            save_db()
            print(f"\u2705 OTP forward group set to default: {DEFAULT_OTP_CHAT_ID} ({DEFAULT_OTP_LINK})")
        else:
            _n = len(_normalize_otp_forward_groups())
            print(f"\u2139\ufe0f  OTP forward group already configured: {bot_settings.get('fw_groups')} | usable: {_n}")
            if _n == 0:
                print("\u26a0\ufe0f  Your configured forward group is NOT usable (bad chat id) - OTP cards cannot be delivered.")
                print(f"    Fix: Admin Panel -> System -> OTP Group -> Set OTP Forward Group -> {DEFAULT_OTP_CHAT_ID}")
    except Exception as se:
        print(f"OTP default-group seed skipped: {se}")
    return filled

_seed_default_otp_group()
if _repair_number_batches():
    print("🧹 Repaired duplicate/malformed stock records and kept the first owner of each number.")
    save_db()
if not (bot_settings.get("panels") or []):
    _pnv_save_hint(mongo_db.name)

user_states = {}
temp_data = {}
user_cooldowns = {}
pending_withdrawals = {}

# ==========================================
# Telegram API & Helpers
# ==========================================
tg_session = requests.Session() # 🌟 Keep-Alive Connection (Makes bot 10x faster)

# ==========================================
# Premium ON/OFF for buttons (normal-emoji fallback)
# ==========================================
# When the Premium Emoji switch is OFF, every button that carries an
# icon_custom_emoji_id loses the premium icon and gets a matching normal
# emoji in front of its text instead - so the bot looks complete even when
# the owner has no Premium. When ON, buttons are sent untouched (premium).
_BTN_FALLBACK_KEYWORDS = [
    ("turn off", "\U0001F534"),
    ("turn on", "\U0001F7E2"),
    ("back", "\U0001F519"),
    ("close", "\u274C"),
    ("cancel", "\U0001F6AB"),
    ("end sms mode", "\U0001F534"),
    ("end message mode", "\U0001F534"),
    ("try again", "\U0001F504"),
    ("refresh", "\U0001F504"),
    ("change", "\U0001F504"),
    ("delete", "\U0001F5D1\uFE0F"),
    ("del:", "\U0001F5D1\uFE0F"),
    ("added", "\U0001F381"),
    ("add", "\u2795"),
    ("upload", "\U0001F4E4"),
    ("download", "\U0001F4E5"),
    ("approve", "\u2705"),
    ("reject", "\u274C"),
    ("copy", "\U0001F4CB"),
    ("check joined", "\u2705"),
    ("expired", "\u231B"),
    ("unused", "\U0001F4ED"),
    ("message", "\U0001F4AC"),
    ("otp", "\U0001F510"),
    ("2fa", "\U0001F510"),
    ("generate", "\U0001F510"),
    ("new code", "\U0001F510"),
    ("edit", "\u270F\uFE0F"),
    ("reset", "\u267B\uFE0F"),
    ("history", "\U0001F4DC"),
    ("top", "\U0001F3C6"),
    ("leader", "\U0001F3C6"),
    ("withdraw", "\U0001F4B8"),
    ("balance", "\U0001F4B0"),
    ("refer", "\U0001F381"),
    ("reward", "\U0001F381"),
    ("cooldown", "\u23F3"),
    ("support", "\U0001F4DE"),
    ("contact", "\U0001F4DE"),
    ("broadcast", "\U0001F4E2"),
    ("force join", "\U0001F517"),
    ("profile", "\U0001F464"),
    ("manage", "\u2699\uFE0F"),
    ("system", "\u2699\uFE0F"),
    ("control", "\U0001F579\uFE0F"),
    ("panel", "\u2699\uFE0F"),
    ("sms", "\U0001F4AC"),
    ("chat", "\U0001F4AC"),
    ("ban", "\U0001F6AB"),
    ("user", "\U0001F464"),
    ("admin", "\U0001F464"),
    ("group", "\U0001F465"),
    ("channel", "\U0001F4E3"),
    ("number", "\U0001F4F1"),
    ("num/", "\U0001F4F1"),
    ("country", "\U0001F30D"),
    ("service", "\U0001F4E6"),
    ("subscription", "\u2B50"),
    ("premium", "\u2728"),
    ("emoji", "\u2728"),
    ("flag", "\U0001F6A9"),
    ("menu", "\U0001F3A8"),
    ("design", "\U0001F3A8"),
    ("stock", "\U0001F4E6"),
    ("traffic", "\U0001F4CA"),
    ("status", "\U0001F4CA"),
    ("records", "\U0001F4CA"),
    ("key", "\U0001F511"),
    ("token", "\U0001F511"),
    ("getnum", "\U0001F4E5"),
    ("getmsg", "\U0001F4E8"),
    ("captcha", "\U0001F510"),
    ("nexa", "\U0001F310"),
    ("voltx", "\U0001F310"),
    ("api", "\U0001F310"),
    ("url", "\U0001F517"),
    ("link", "\U0001F517"),
    ("method", "\U0001F4B3"),
    ("simulation", "\U0001F9EA"),
    ("stop all", "\u26D4"),
    ("test", "\U0001F9EA"),
    ("view", "\U0001F440"),
    ("search", "\U0001F50D"),
    ("set ", "\u2699\uFE0F"),
    ("file", "\U0001F4C1"),
]

_BTN_FALLBACK_BY_CALLBACK_PREFIX = [
    ("stop_test_sim_", "\u26D4"),
    ("del_b_", "\U0001F5D1\uFE0F"),
    ("nx_srv_", "\U0001F4E6"),
    ("vx_srv_", "\U0001F4E6"),
    ("g_s_", "\U0001F4E6"),
    ("ow_s_", "\U0001F4E6"),
    ("nx_cnt_", "\U0001F30D"),
    ("vx_cnt_", "\U0001F30D"),
    ("g_c_", "\U0001F30D"),
    ("ow_c_", "\U0001F30D"),
    ("conf_pnl_", "\u2699\uFE0F"),
    ("manage_fw_", "\U0001F6E1\uFE0F"),
    ("um_sms_", "\U0001F4AC"),
]

_MATH_FOLD_STYLE_BASES = [
    0x1D400, 0x1D434, 0x1D468, 0x1D49C, 0x1D4D0, 0x1D504,
    0x1D538, 0x1D56C, 0x1D5A0, 0x1D5D4, 0x1D608, 0x1D63C, 0x1D670,
]
_MATH_FOLD_DIGIT_BASES = [0x1D7CE, 0x1D7D8, 0x1D7E2, 0x1D7EC, 0x1D7F6]


def _ascii_fold(text):
    """Fold fancy unicode (math bold/sans/italic, fullwidth) to plain ASCII."""
    try:
        folded = unicodedata.normalize("NFKD", str(text or ""))
    except Exception:
        folded = str(text or "")
    out = []
    for ch in folded:
        o = ord(ch)
        mapped = None
        for base in _MATH_FOLD_STYLE_BASES:
            if base <= o < base + 26:
                mapped = chr(ord("A") + (o - base))
                break
            if base + 26 <= o < base + 52:
                mapped = chr(ord("a") + (o - base - 26))
                break
        if mapped is None:
            for base in _MATH_FOLD_DIGIT_BASES:
                if base <= o < base + 10:
                    mapped = chr(ord("0") + (o - base))
                    break
        if mapped is None:
            if 0xFF21 <= o <= 0xFF3A:
                mapped = chr(ord("A") + (o - 0xFF21))
            elif 0xFF41 <= o <= 0xFF5A:
                mapped = chr(ord("a") + (o - 0xFF41))
            elif 0xFF10 <= o <= 0xFF19:
                mapped = chr(ord("0") + (o - 0xFF10))
        out.append(mapped if mapped is not None else ch)
    return "".join(out)



def _strip_leading_menu_icons(text):
    """Remove only leading normal emoji/symbols from reply-keyboard menu text.

    When Premium Emoji is OFF Telegram sends texts like "📱 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘𝗥".
    The command handler must still treat that as GET NUMBER, but this helper is
    used only for menu-command matching so normal user input is not changed.
    """
    s = str(text or "").strip()
    if not s or s.startswith("/"):
        return s
    while s:
        first = s[0]
        folded_first = _ascii_fold(first)
        if folded_first and folded_first[0].isalnum():
            break
        if first == "/":
            break
        s = s[1:].lstrip()
    return s.strip()


def _menu_command_key(text):
    """Normalized key for main reply-keyboard commands (emoji/fancy-font safe)."""
    return _ascii_fold(_strip_leading_menu_icons(text)).strip().upper()


def _is_main_menu_cmd_text(text, menu_labels=None):
    key = _menu_command_key(text)
    if key in {"GET NUMBER", "TRAFFIC", "LIVE TRAFFIC", "AVAILABLE SERVICES", "REFER", "MY PROFILE", "MY WALLET",
               "WITHDRAWAL", "WITHDRAW", "SUPPORT", "ADMIN PANEL", "2FA ONLINE", "LEADERBOARD"}:
        return True
    return bool(text and str(text).strip().lower() in {"/2fa", "/start"})


def _btn_text_has_emoji(text):
    """True if the button text already shows a normal emoji/symbol."""
    for ch in str(text or ""):
        o = ord(ch)
        if o < 128:
            continue
        if 0x1D400 <= o <= 0x1D7FF:  # fancy math font, not an emoji
            continue
        if (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF
                or 0x2B00 <= o <= 0x2BFF or 0xFE00 <= o <= 0xFE0F
                or 0x1F1E6 <= o <= 0x1F1FF or 0x2190 <= o <= 0x21FF
                or 0x2300 <= o <= 0x23FF or 0x25A0 <= o <= 0x25FF
                or o in (0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139,
                         0x231A, 0x231B, 0x24C2, 0x3297, 0x3299)):
            return True
        if unicodedata.category(ch) in ("So", "Sk"):
            return True
    return False


def _normal_flag_for_country_label(label):
    """Best normal flag emoji for a country label/ISO/dial code."""
    c = _ascii_fold(str(label or "")).strip().upper()
    if not c:
        return ""
    for code, data in (bot_settings.get("premium_flags") or {}).items():
        iso = _ascii_fold(str(data.get("iso", ""))).strip().upper()
        name = _ascii_fold(str(data.get("name", ""))).strip().upper()
        if c in {str(code).upper(), iso, name}:
            return str(data.get("char") or "") or (get_flag_emoji(iso) if iso else "")
    for code, info in COUNTRY_DB.items():
        iso = _ascii_fold(str(info.get("iso", ""))).strip().upper()
        name = _ascii_fold(str(info.get("name", ""))).strip().upper()
        if c in {str(code).upper(), iso, name}:
            return get_flag_emoji(iso)
    return ""


def _country_label_from_button_callback(callback):
    for prefix in ("g_c_", "ow_c_"):
        if callback.startswith(prefix):
            payload = callback[len(prefix):]
            _service_token, sep, country_token = payload.partition("_")
            if not sep:
                return ""
            if country_token.startswith("x"):
                try:
                    return bytes.fromhex(country_token[1:]).decode("utf-8")
                except Exception:
                    return country_token
            return country_token
    return ""


def _btn_fallback_emoji(btn):
    """Pick a normal emoji for a button from its work (callback/type/text)."""
    text = str(btn.get("text", "") or "")
    folded = _ascii_fold(text).lower()
    callback = str(btn.get("callback_data", "") or "")
    country_label = _country_label_from_button_callback(callback)
    if country_label:
        flag = _normal_flag_for_country_label(country_label)
        if flag:
            return flag
    if "copy_text" in btn:  # OTP code / phone number / link / 2FA copy buttons
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 7:
            return "\U0001F4F1"
        if "t.me" in text or "http" in text:
            return "\U0001F517"
        if len(text.strip()) <= 14:
            return "\U0001F510"
        return "\U0001F4CB"
    for prefix, emoji in _BTN_FALLBACK_BY_CALLBACK_PREFIX:
        if callback.startswith(prefix):
            return emoji
    if callback == "ignore":  # service-name label rows
        return "\U0001F4E6"
    for keyword, emoji in _BTN_FALLBACK_KEYWORDS:
        if keyword in folded:
            return emoji
    if "url" in btn:
        return "\U0001F517"
    return "\U0001F539"


def _strip_markup_emoji_ids(reply_markup):
    """Remove every icon_custom_emoji_id from a keyboard and prefix a plain
    fallback emoji instead (same visual fallback as the Premium Emoji OFF
    switch). Used both by that switch and by the emergency retry in
    send_message/edit_message below (PNV20)."""
    if not reply_markup:
        return reply_markup
    try:
        markup = copy.deepcopy(reply_markup)
    except Exception:
        return reply_markup
    for key in ("inline_keyboard", "keyboard"):
        rows = markup.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, list):
                continue
            for btn in row:
                if not isinstance(btn, dict):
                    continue
                btn.pop("icon_custom_emoji_id", None)
                text = btn.get("text", "")
                if text is None:
                    continue
                text = str(text)
                if not text or _btn_text_has_emoji(text):
                    continue
                btn["text"] = f"{_btn_fallback_emoji(btn)} {text}"
    return markup

def _apply_premium_toggle_to_markup(reply_markup):
    """Apply the Premium Emoji switch to a keyboard.

    ON  -> markup untouched (premium icons show).
    OFF -> premium icons removed, matching normal emoji added to each text.
    """
    if not reply_markup or _premium_on():
        return reply_markup
    return _strip_markup_emoji_ids(reply_markup)


# PNV20: Telegram error substrings that mean "this specific custom-emoji id
# (button icon or <tg-emoji> in the text) is invalid/unusable", NOT a normal
# network/rate-limit error. On these (and ONLY these), we retry once with
# every premium emoji stripped out - so a single bad/typo'd emoji id (ours or
# one pasted in by an admin) degrades to plain text/icons instead of the
# whole message silently never arriving.
_EMOJI_ENTITY_ERROR_HINTS = (
    "custom_emoji", "customemoji", "emoji_invalid", "button_type_invalid",
    "entity", "icon_custom_emoji",
)

def _looks_like_emoji_entity_error(description):
    d = str(description or "").lower()
    return any(h in d for h in _EMOJI_ENTITY_ERROR_HINTS)


def _mask_token(text):
    """PNV26 item 13: never print a bot token in console logs."""
    text = str(text)
    for _t in [TOKEN] + list(globals().get("GROUP_BOT_TOKENS") or []):
        if _t:
            text = text.replace(_t, "***")
            text = text.replace(_t.split(":")[0] + ":", "***:")
    return text

def api_call(method, payload=None, base=None):
    # PNV26 item 13: optional base= lets a caller target a DIFFERENT bot
    # (one of the OTP-group relay bots) instead of this bot's own BASE_URL -
    # every other caller is unaffected (base=None keeps the old behavior).
    url = f"{base or BASE_URL}/{method}"
    try:
        # 🌟 Added timeout to prevent hanging!
        res = tg_session.post(url, json=payload, timeout=15)
        try:
            data = res.json()
        except ValueError:
            return {
                "ok": False,
                "description": f"Telegram returned HTTP {res.status_code} with a non-JSON response",
            }
        if not data.get("ok"):
            print(
                f"❌ Telegram API failed [{method}]: "
                f"{_mask_token(data.get('description', 'Unknown Telegram API error'))}"
            )
        return data
    except Exception as e:
        print(f"❌ Telegram API request failed [{method}]: {_mask_token(e)}")
        return {"ok": False, "description": str(e)}

def send_message(chat_id, text, reply_markup=None, parse_mode="HTML", message_effect_id=None, base=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if message_effect_id:
        payload["message_effect_id"] = str(message_effect_id)
    if reply_markup: payload["reply_markup"] = _apply_premium_toggle_to_markup(reply_markup)
    res = api_call("sendMessage", payload, base=base)
    if not res.get("ok") and _looks_like_emoji_entity_error(res.get("description")):
        # PNV20: one bad custom-emoji id (button icon or <tg-emoji> in the
        # text) was making the ENTIRE message silently fail to send. Retry
        # once, stripped of every premium emoji, so the user still gets a
        # reply instead of total silence.
        plain_text = re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", str(text))
        # Step 1: only the <tg-emoji> in the TEXT is dropped - the keyboard
        # keeps its icons (e.g. the service icon on the OTP copy button).
        # Before, one bad emoji in the text wiped the button icons too, which
        # is why some OTP cards had the service icon and others did not.
        if reply_markup and plain_text != str(text):
            payload["text"] = plain_text
            print(f"⚠️ sendMessage emoji-entity error, retrying without text emoji: {res.get('description')}")
            res = api_call("sendMessage", payload, base=base)
        # Step 2 (only if it still fails): strip every premium emoji.
        if not res.get("ok") and _looks_like_emoji_entity_error(res.get("description")):
            payload["text"] = plain_text
            if reply_markup:
                payload["reply_markup"] = _strip_markup_emoji_ids(reply_markup)
            print(f"⚠️ sendMessage emoji-entity error, retrying plain: {res.get('description')}")
            res = api_call("sendMessage", payload, base=base)
    return res

# PNV25 item 2: OTP inbox card effect now rotates randomly between these 4
# positive Telegram message effects instead of always the same one, for
# visual variety on every OTP delivery. Only verified, currently-free effect
# OTP inbox always uses the 🔥 Fire message effect (no random selection).
OTP_INBOX_FIRE_EFFECT_ID = "5104841245755180586"

def get_otp_inbox_effect_id():
    return OTP_INBOX_FIRE_EFFECT_ID

def send_message_with_effect(chat_id, text, reply_markup=None, parse_mode="HTML", message_effect_id=None):
    """Send with Telegram message effect; retry normally on ANY failure.

    Some Telegram/Bot API versions return different errors for effects
    (EFFECT_ID_INVALID, unsupported parameter, not allowed, etc.).  For critical
    screens like MY PROFILE and OTP inbox, never leave the user with no reply:
    if the effect send fails for any reason, immediately send the same message
    again without message_effect_id.
    """
    effect_id = str(message_effect_id or "").strip()
    if not effect_id:
        return send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    res = send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode, message_effect_id=effect_id)
    if not res.get("ok"):
        return send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    return res

def send_photo(chat_id, photo_url_or_file_id, caption="", reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "photo": photo_url_or_file_id, "caption": caption, "parse_mode": parse_mode}
    if reply_markup: payload["reply_markup"] = _apply_premium_toggle_to_markup(reply_markup)
    return api_call("sendPhoto", payload)

def send_animation(chat_id, animation_url_or_file_id, caption="", reply_markup=None, parse_mode="HTML"):
    """PNV21: GIFs must use sendAnimation (not sendPhoto/sendDocument), or
    Telegram either rejects it or delivers it as a static/non-looping file."""
    payload = {"chat_id": chat_id, "animation": animation_url_or_file_id, "parse_mode": parse_mode}
    if caption: payload["caption"] = caption
    if reply_markup: payload["reply_markup"] = _apply_premium_toggle_to_markup(reply_markup)
    return api_call("sendAnimation", payload)

def send_video(chat_id, video_url_or_file_id, caption="", reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "video": video_url_or_file_id, "parse_mode": parse_mode}
    if caption: payload["caption"] = caption
    if reply_markup: payload["reply_markup"] = _apply_premium_toggle_to_markup(reply_markup)
    return api_call("sendVideo", payload)

def edit_message(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": parse_mode, "disable_web_page_preview": True}
    if reply_markup: payload["reply_markup"] = _apply_premium_toggle_to_markup(reply_markup)
    res = api_call("editMessageText", payload)
    if not res.get("ok") and _looks_like_emoji_entity_error(res.get("description")):
        # PNV20: same emergency fallback as send_message() - a single bad
        # custom-emoji id used to make editMessageText silently do nothing
        # (e.g. clicking Refresh on a screen looked completely dead).
        payload["text"] = re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", str(text))
        if reply_markup:
            payload["reply_markup"] = _strip_markup_emoji_ids(reply_markup)
        print(f"⚠️ editMessageText emoji-entity error, retrying plain: {res.get('description')}")
        res = api_call("editMessageText", payload)
    return res

def delete_message(chat_id, message_id):
    return api_call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

_answered_callback_ids = set()
_answered_callback_order = deque()
_answered_callback_lock = threading.Lock()
_ANSWERED_CALLBACK_CAP = 10000

def answer_callback(callback_id, text="", show_alert=False):
    # A Telegram callback query may be answered EXACTLY ONCE.  The old code
    # answered the same query up to three times (auto-answer thread + branch
    # text + error alert) and also sent the fake "internal" id - every extra
    # call printed: "Bad Request: query is too old and response timeout
    # expired or query ID is invalid".  Answer once per real query; repeats,
    # empty ids and "internal" redraws are ignored.
    if not callback_id or callback_id == "internal":
        return
    with _answered_callback_lock:
        if callback_id in _answered_callback_ids:
            return
        _answered_callback_ids.add(callback_id)
        _answered_callback_order.append(callback_id)
        while len(_answered_callback_order) > _ANSWERED_CALLBACK_CAP:
            _answered_callback_ids.discard(_answered_callback_order.popleft())
    api_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text, "show_alert": show_alert})

def send_document(chat_id, filename, text_content):
    url = f"{BASE_URL}/sendDocument"
    if isinstance(text_content, str):
        text_content = text_content.encode("utf-8")
    files = {"document": (filename, text_content, "text/plain; charset=utf-8")}
    data = {'chat_id': chat_id}
    try: requests.post(url, data=data, files=files, timeout=20)
    except Exception as e:
        print(f"⚠️ send_document failed: {e}")

# 🌟 MongoDB User List for Broadcasts
all_known_users = set()

def sync_users_list():
    global all_known_users
    try:
        known_doc = mongo_known_users_collection.find_one({"_id": "all_users"})
        if known_doc:
            all_known_users = set(str(uid) for uid in known_doc.get("user_ids", []))
        if not all_known_users:
            all_known_users = set(str(uid) for uid in globals().get("local_users_db", {}).keys())
        if all_known_users:
            mongo_known_users_collection.replace_one(
                {"_id": "all_users"},
                {"_id": "all_users", "user_ids": list(all_known_users)},
                upsert=True,
            )
    except: pass

threading.Thread(target=sync_users_list, daemon=True).start()

def _save_users_list():
    try:
        mongo_known_users_collection.replace_one(
            {"_id": "all_users"},
            {"_id": "all_users", "user_ids": list(all_known_users)},
            upsert=True,
        )
    except: pass

def register_user_local(uid):
    uid_str = str(uid)
    if uid_str not in all_known_users:
        all_known_users.add(uid_str)
        _get_local_user(uid)
        # 🌟 Non-blocking background save (Prevents lag)
        threading.Thread(target=_save_users_list, daemon=True).start()


# ==========================================
# 🌟 MongoDB User Database
# ==========================================
local_users_db = {}
local_withdrawals_db = {}

def _load_local_users_db():
    global local_users_db, local_withdrawals_db
    try:
        if mongo_users_collection.count_documents({}) == 0 and os.path.exists("users_db.json"):
            with open("users_db.json", "r", encoding="utf-8") as f:
                legacy_users = json.load(f)
            for uid, user_data in legacy_users.items():
                data = dict(user_data)
                data.pop("_id", None)
                mongo_users_collection.replace_one(
                    {"_id": str(uid)},
                    {"_id": str(uid), **data},
                    upsert=True,
                )
        for user_doc in mongo_users_collection.find({}):
            uid = str(user_doc.get("user_id", user_doc.get("_id")))
            user_doc.pop("_id", None)
            local_users_db[uid] = user_doc
    except Exception as e:
        print(f"⚠️ Failed to load users DB: {e}")
    try:
        if mongo_withdrawals_collection.count_documents({}) == 0 and os.path.exists("withdrawals_db.json"):
            with open("withdrawals_db.json", "r", encoding="utf-8") as f:
                legacy_withdrawals = json.load(f)
            for req_id, withdrawal_data in legacy_withdrawals.items():
                data = dict(withdrawal_data)
                data.pop("_id", None)
                mongo_withdrawals_collection.replace_one(
                    {"_id": str(req_id)},
                    {"_id": str(req_id), **data},
                    upsert=True,
                )
        for withdrawal_doc in mongo_withdrawals_collection.find({}):
            req_id = str(withdrawal_doc.get("_id"))
            withdrawal_doc.pop("_id", None)
            local_withdrawals_db[req_id] = withdrawal_doc
    except Exception as e:
        print(f"⚠️ Failed to load withdrawals DB: {e}")

def _save_local_users_db():
    try:
        for uid, user_data in local_users_db.items():
            data = dict(user_data)
            data.pop("_id", None)
            mongo_users_collection.replace_one(
                {"_id": str(uid)},
                {"_id": str(uid), **data},
                upsert=True,
            )
    except: pass

def _save_local_withdrawals_db():
    try:
        for req_id, withdrawal_data in local_withdrawals_db.items():
            data = dict(withdrawal_data)
            data.pop("_id", None)
            mongo_withdrawals_collection.replace_one(
                {"_id": str(req_id)},
                {"_id": str(req_id), **data},
                upsert=True,
            )
    except: pass

_load_local_users_db()

def _save_one_user(uid):
    # Persist ONLY the changed user document.  (The old _save_local_users_db()
    # rewrote EVERY user document on every balance/OTP change, which flooded
    # MongoDB and slowed the whole bot down as the user count grew.)
    try:
        user_data = local_users_db.get(str(uid))
        if user_data is None:
            return
        with _user_save_lock:
            data = dict(user_data)
            data.pop("_id", None)
            mongo_users_collection.replace_one({"_id": str(uid)}, {"_id": str(uid), **data}, upsert=True)
    except Exception:
        pass

def _get_local_user(user_id):
    uid = str(user_id)
    if uid not in local_users_db:
        local_users_db[uid] = {
            "user_id": int(user_id),
            "balance": 0.0,
            "total_refers": 0,
            "total_otps": 0,
            "today_otps": 0,
            "otp_count_date": "",
            "last_otp_at": 0,
            "banned": False,
            "verified": False,
        }
        threading.Thread(target=_save_one_user, args=(uid,), daemon=True).start()
    return local_users_db[uid]

def _update_local_user(user_id, updates):
    uid = str(user_id)
    if uid not in local_users_db:
        _get_local_user(user_id)
    local_users_db[uid].update(updates)
    threading.Thread(target=_save_one_user, args=(uid,), daemon=True).start()

def get_cc_off(user_id):
    """PNV26 item 4: True if this user previously chose Remove CC for OTP-WORK
    numbers - stored on their normal local user record (same place as balance/
    OTP totals, so it already auto-mirrors to MongoDB in the background, same
    as every other per-user field). Confirmed scope: OTP-WORK numbers only,
    not extended to regular numbers."""
    return bool(_get_local_user(user_id).get("cc_off", False))

def set_cc_off(user_id, off):
    _update_local_user(user_id, {"cc_off": bool(off)})

def _today_date_dhaka():
    return (
        datetime.now(ZoneInfo("Asia/Dhaka")).date().isoformat()
        if ZoneInfo
        else datetime.now().date().isoformat()
    )

def _increment_local_user(user_id, field, amount):
    uid = str(user_id)
    if uid not in local_users_db:
        _get_local_user(user_id)
    user_data = local_users_db[uid]
    if field == "total_otps":
        today = _today_date_dhaka()
        if user_data.get("otp_count_date") != today:
            user_data["otp_count_date"] = today
            user_data["today_otps"] = 0
        user_data["today_otps"] = user_data.get("today_otps", 0) + amount
        if amount > 0:
            user_data["last_otp_at"] = time.time()
            # PNV19 Leaderboard: log this OTP-delivery event for the rolling
            # 24h leaderboard. Mongo's TTL index auto-deletes it after 24h -
            # fire-and-forget on a background thread, never blocks delivery.
            threading.Thread(target=_log_otp_event_for_leaderboard, args=(uid,), daemon=True).start()
    user_data[field] = user_data.get(field, 0) + amount
    threading.Thread(target=_save_one_user, args=(uid,), daemon=True).start()

def _log_otp_event_for_leaderboard(user_id):
    try:
        mongo_otp_events_collection.insert_one({"user_id": str(user_id), "at": datetime.utcnow()})
    except Exception:
        pass

def _dhaka_day_start_utc():
    """12:00 AM Bangladesh time (UTC+6, no DST) of TODAY, as a naive UTC datetime -
    the same clock Mongo's "at" field uses. The leaderboard only counts OTP events
    at/after this moment, so it starts from zero at Dhaka midnight every day even if
    the bot was restarted, asleep or the cleanup thread missed the exact second."""
    dhaka_now = datetime.utcnow() + timedelta(hours=6)
    dhaka_midnight = dhaka_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return dhaka_midnight - timedelta(hours=6)

def _get_leaderboard_full():
    """PNV26 item 1: every user with an OTP today, fully ranked (not just the
    displayed Top 10) - needed for "Total OTPs today", "Total receivers", and
    finding a specific viewer's own rank even when they're outside Top 10.
    PNV22 item 1: the board now resets exactly at 12:00 AM Asia/Dhaka (see
    _leaderboard_daily_reset_loop below) instead of a rolling 24h TTL window,
    so every row currently in the collection already belongs to "today" -
    no extra time filter is needed here."""
    try:
        pipeline = [
            {"$match": {"at": {"$gte": _dhaka_day_start_utc()}}},
            {"$group": {"_id": "$user_id", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]
        return [(row["_id"], row["count"]) for row in mongo_otp_events_collection.aggregate(pipeline)]
    except Exception:
        return []

def _get_leaderboard_top10():
    """Back-compat thin wrapper: first 10 rows of the full ranking."""
    return _get_leaderboard_full()[:10]

_leaderboard_last_reset_date = [None]

def _leaderboard_daily_reset_loop():
    """PNV22 item 1: resets the Leaderboard at exactly 12:00 AM Asia/Dhaka.
    Checked every 30s (cheap, no need for exact-second precision); as soon as
    _today_date_dhaka() changes, every OTP-event row is wiped so the very
    next leaderboard build for the new day starts completely empty, and any
    in-memory last-reset bookkeeping is updated with it."""
    global _leaderboard_last_reset_date
    _leaderboard_last_reset_date[0] = _today_date_dhaka()
    # Startup cleanup: if the bot was off over midnight, yesterday's rows are
    # still stored - drop them now (the ranking query also ignores them).
    try:
        mongo_otp_events_collection.delete_many({"at": {"$lt": _dhaka_day_start_utc()}})
    except Exception as e:
        print(f"⚠️ Leaderboard startup cleanup failed: {e}")
    while True:
        try:
            today = _today_date_dhaka()
            if today != _leaderboard_last_reset_date[0]:
                try:
                    # Only rows from before this Dhaka midnight - an OTP that
                    # arrives in the first seconds of the new day is kept.
                    mongo_otp_events_collection.delete_many({"at": {"$lt": _dhaka_day_start_utc()}})
                    print(f"🏆 Leaderboard reset for new Dhaka day: {today}")
                except Exception as e:
                    print(f"⚠️ Leaderboard daily reset failed: {e}")
                _leaderboard_last_reset_date[0] = today
        except Exception as e:
            print(f"⚠️ Leaderboard daily reset loop error: {e}")
        time.sleep(30)

def _used_numbers_prune_loop():
    """PNV22 item 13: release numbers from the permanent used_numbers_list
    ledger 7 days after they were consumed, so the SAME physical number can
    be re-uploaded as fresh stock later (SIM recycling) instead of the list
    growing forever. Safety: a number is skipped (never pruned) while it is
    still an ACTIVE assignment (local/Nexa/VoltX) or still physically present
    in a batch's stock - i.e. this only ever prunes genuinely-stale history,
    never anything still live."""
    global used_numbers_list
    SEVEN_DAYS = 7 * 24 * 60 * 60
    while True:
        try:
            time.sleep(6 * 60 * 60)  # check every 6h - this is a slow-moving cleanup, not a hot path
            now = time.time()
            with _number_allocation_lock:
                still_active_keys = set()
                for mapping in (local_assigned_numbers, nexa_assigned_numbers, voltx_assigned_numbers):
                    for stored in mapping:
                        k = _number_key(stored)
                        if k:
                            still_active_keys.add(k)
                for batch in number_batches.values():
                    if not isinstance(batch, dict):
                        continue
                    for item in (batch.get("numbers", []) or []):
                        k = _number_key(item.get("num", "") if isinstance(item, dict) else item)
                        if k:
                            still_active_keys.add(k)

                kept, pruned = [], 0
                for number in used_numbers_list:
                    key = _number_key(number)
                    if not key:
                        kept.append(number)
                        continue
                    if key in still_active_keys:
                        kept.append(number)  # never prune anything still live
                        continue
                    stamped_at = used_numbers_timestamps.get(key)
                    if stamped_at is None or (now - stamped_at) < SEVEN_DAYS:
                        kept.append(number)  # too recent (or unknown age -> be safe, keep it)
                        continue
                    pruned += 1
                    used_numbers_timestamps.pop(key, None)

                if pruned:
                    used_numbers_list = kept
                    _invalidate_consumed_cache()
                    save_db()
                    print(f"🧹 Released {pruned} number(s) from the 7-day-old used list.")
        except Exception as e:
            print(f"⚠️ used_numbers_list prune loop error: {e}")

def _local_user_exists(user_id):
    return str(user_id) in local_users_db

def _save_one_withdrawal(req_id):
    # Persist ONLY the changed withdrawal document (same reason as _save_one_user).
    try:
        if req_id not in local_withdrawals_db:
            return
        with _withdrawal_save_lock:
            data = dict(local_withdrawals_db[req_id])
            data.pop("_id", None)
            mongo_withdrawals_collection.replace_one({"_id": str(req_id)}, {"_id": str(req_id), **data}, upsert=True)
    except Exception:
        pass

def _save_local_withdrawal(req_id, data):
    local_withdrawals_db[req_id] = data
    local_withdrawals_db[req_id]["timestamp"] = time.time()
    threading.Thread(target=_save_one_withdrawal, args=(req_id,), daemon=True).start()

def _update_local_withdrawal(req_id, updates):
    if req_id in local_withdrawals_db:
        local_withdrawals_db[req_id].update(updates)
        threading.Thread(target=_save_one_withdrawal, args=(req_id,), daemon=True).start()

def broadcast_copymessage(from_chat_id, msg_id, reply_markup=None):
    success = 0
    failed = 0
    users = list(all_known_users)

    # 🌟 Dedicated Connection Pool for Broadcast (Fixes Port Exhaustion & Network Lag)
    b_session = requests.Session()
    url = f"{BASE_URL}/copyMessage"
    markup = _apply_premium_toggle_to_markup(reply_markup) if reply_markup else None

    for user_id in users:
        payload = {"chat_id": user_id, "from_chat_id": from_chat_id, "message_id": msg_id}
        if markup:
            payload["reply_markup"] = markup
        try:
            res = b_session.post(url, json=payload, timeout=5).json()
            if res.get("ok"):
                success += 1
            else:
                failed += 1
        except:
            failed += 1
        time.sleep(0.035) # Safe speed (28 msgs/sec) to prevent Telegram Ban

    send_message(from_chat_id, render_body_text(f"📢 <b>Broadcast Completed!</b>\n✅ Success: {success}\n❌ Failed: {failed}\n👥 Total Sent: {len(users)}"))

# PNV21 item 4: if the admin's broadcast TEXT contains an imgbb/imgur/etc.
# link, resolve it to the real media file (and its type) so the broadcast
# can be sent as a native photo/animation/video with the link itself never
# shown to users - instead of copyMessage just re-posting the raw link text.
_ANY_URL_PATTERN = re.compile(r"https?://\S+", re.I)
_DIRECT_MEDIA_EXT_PATTERN = re.compile(r"\.(gif|mp4|mov|webm|jpg|jpeg|png|webp)(?:\?\S*)?$", re.I)

def _resolve_direct_media_url(url):
    """Returns (direct_media_url, media_type) or (None, None).
    media_type is one of "animation" (gif), "video", "photo"."""
    url = str(url or "").strip().rstrip(").,!?\"'")
    if not url:
        return None, None
    m = _DIRECT_MEDIA_EXT_PATTERN.search(url)
    if m:
        ext = m.group(1).lower()
        mtype = "animation" if ext == "gif" else ("video" if ext in ("mp4", "mov", "webm") else "photo")
        return url, mtype
    # Not already a direct file link - try resolving a hosting PAGE
    # (ibb.co/imgbb.com, imgur.com, postimg.cc, ...) via its og:image/og:video tag.
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return None, None
        soup = BeautifulSoup(resp.text, "html.parser")
        og_vid = soup.find("meta", attrs={"property": "og:video"}) or soup.find("meta", attrs={"property": "og:video:url"})
        if og_vid and og_vid.get("content"):
            return og_vid["content"], "video"
        og_img = soup.find("meta", attrs={"property": "og:image"})
        if og_img and og_img.get("content"):
            direct = og_img["content"]
            m2 = _DIRECT_MEDIA_EXT_PATTERN.search(direct)
            ext = m2.group(1).lower() if m2 else "jpg"
            mtype = "animation" if ext == "gif" else "photo"
            return direct, mtype
    except Exception as e:
        print(f"⚠️ _resolve_direct_media_url failed for {url}: {e}")
    return None, None

def broadcast_media(from_chat_id, media_url, media_type, caption_text, reply_markup=None):
    """PNV21 item 4: same loop/speed/report as broadcast_copymessage(), but
    sends a native photo/animation/video (built from a resolved image-host
    link) to every user instead of copying the admin's original message -
    so the raw imgbb/imgur link is never shown to users."""
    success = 0
    failed = 0
    users = list(all_known_users)
    b_session = requests.Session()
    method = {"animation": "sendAnimation", "video": "sendVideo", "photo": "sendPhoto"}.get(media_type, "sendPhoto")
    field = {"animation": "animation", "video": "video", "photo": "photo"}.get(media_type, "photo")
    url = f"{BASE_URL}/{method}"
    markup = _apply_premium_toggle_to_markup(reply_markup) if reply_markup else None
    caption = render_body_text(caption_text) if caption_text else None

    for user_id in users:
        payload = {"chat_id": user_id, field: media_url, "parse_mode": "HTML"}
        if caption:
            payload["caption"] = caption
        if markup:
            payload["reply_markup"] = markup
        try:
            res = b_session.post(url, json=payload, timeout=10).json()
            if res.get("ok"):
                success += 1
            else:
                failed += 1
        except Exception:
            failed += 1
        time.sleep(0.035)

    send_message(from_chat_id, render_body_text(f"📢 <b>Broadcast Completed!</b>\n✅ Success: {success}\n❌ Failed: {failed}\n👥 Total Sent: {len(users)}"))

def _start_broadcast_job(chat_id, reply_markup=None):
    """Start saved broadcast message, optionally with one inline button.
    PNV21 item 4: if the captured message was plain text containing a
    resolvable image/GIF/video link, broadcast that media natively (caption =
    text with the link removed) instead of copying the raw text/link."""
    bdata = temp_data.get(chat_id, {}) or {}
    msg_id = bdata.get("broadcast_msg_id")
    if not msg_id:
        send_message(chat_id, render_body_text(f"{PEM['no']} Broadcast message expired. Please start again."), reply_markup=admin_panel_keyboard() if is_admin(chat_id) else None)
        user_states.pop(chat_id, None)
        temp_data.pop(chat_id, None)
        return
    send_message(chat_id, render_body_text(f"{PEM['ok']} Broadcast started..."))
    media_url = bdata.get("broadcast_media_url")
    if media_url:
        media_type = bdata.get("broadcast_media_type") or "photo"
        caption_text = bdata.get("broadcast_clean_text") or ""
        threading.Thread(target=broadcast_media, args=(chat_id, media_url, media_type, caption_text, reply_markup), daemon=True).start()
    else:
        threading.Thread(target=broadcast_copymessage, args=(chat_id, msg_id, reply_markup), daemon=True).start()
    user_states.pop(chat_id, None)
    temp_data.pop(chat_id, None)

def _is_flag_glyph(ch):
    """PNV04: True for a regional-indicator flag pair (e.g. the Bangladesh flag).
    Uploaded premium flags carry a real custom-emoji id, so flags may also be
    upgraded inside body text."""
    ch = str(ch or "")
    if len(ch) != 2:
        return False
    return all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in ch)

def _body_emoji_map():
    """PNV04: emoji character -> custom_emoji_id map used by render_body_text().
    A character that more than one record uses (two services or two flags sharing
    the same glyph) is ambiguous, so it is not guessed: the built-in value is kept
    if there is one, otherwise the character stays plain. This stops one emoji
    showing a different icon in different places."""
    emap = dict(GLOBAL_BODY_EMOJIS)
    seen = {}
    for section in ("premium_flags", "premium_apps", "premium_body_emojis"):
        for rec in (bot_settings.get(section) or {}).values():
            if not isinstance(rec, dict):
                continue
            ch = str(rec.get("char") or "").strip()
            eid = str(rec.get("id") or "").strip()
            if ch and eid:
                seen.setdefault(ch, set()).add(eid)
    for ch, ids in seen.items():
        if len(ids) == 1:
            emap[ch] = next(iter(ids))
        elif ch not in GLOBAL_BODY_EMOJIS:
            emap.pop(ch, None)
    return emap

def render_body_text(text):
    if not text: return str(text)
    # Premium Emoji master switch (Popular Control -> Premium Emoji). When OFF,
    # plain emojis stay plain AND explicitly embedded <tg-emoji> tags are
    # stripped down to their plain emoji character - so every place shows
    # normal emojis without Premium.
    if not bot_settings.get("premium_emoji_on", True):
        return re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", str(text))
    emap = _body_emoji_map()
    parts = re.split(r'(<tg-emoji.*?</tg-emoji>)', str(text))
    for i in range(len(parts)):
        if not parts[i].startswith('<tg-emoji'):
            for normal_emj, prem_id in emap.items():
                if normal_emj in parts[i]:
                    # Single emoji glyphs AND uploaded flag pairs may carry a
                    # custom-emoji entity; keycap/ZWJ sequences stay plain so
                    # Telegram cannot reject the message (ENTITY_TEXT_INVALID).
                    if not (_is_single_emoji_glyph(normal_emj) or _is_flag_glyph(normal_emj)):
                        continue
                    parts[i] = parts[i].replace(normal_emj, f'<tg-emoji emoji-id="{prem_id}">{normal_emj}</tg-emoji>')
    return "".join(parts)

_TG_SIMPLE_TAGS = {
    "bold": ("<b>", "</b>"),
    "italic": ("<i>", "</i>"),
    "underline": ("<u>", "</u>"),
    "strikethrough": ("<s>", "</s>"),
    "spoiler": ("<tg-spoiler>", "</tg-spoiler>"),
    "code": ("<code>", "</code>"),
    "blockquote": ("<blockquote>", "</blockquote>"),
    "expandable_blockquote": ("<blockquote expandable>", "</blockquote>"),
}


def _tg_entity_tags(ent):
    """HTML (open, close) for one Telegram entity, or None when the entity
    is plain text (urls, hashtags, mentions... are auto-linked by Telegram)."""
    from html import escape as _esc
    t = ent.get("type")
    if t in _TG_SIMPLE_TAGS:
        return _TG_SIMPLE_TAGS[t]
    if t == "pre":
        lang = ent.get("language")
        if lang:
            return (f'<pre><code class="language-{_esc(lang, quote=True)}">', "</code></pre>")
        return ("<pre>", "</pre>")
    if t == "text_link" and ent.get("url"):
        return (f'<a href="{_esc(ent["url"], quote=True)}">', "</a>")
    if t == "text_mention" and ent.get("user"):
        return (f'<a href="tg://user?id={ent["user"].get("id")}">', "</a>")
    if t == "custom_emoji" and ent.get("custom_emoji_id"):
        return (f'<tg-emoji emoji-id="{ent["custom_emoji_id"]}">', "</tg-emoji>")
    return None


def telegram_entities_to_html(text, entities):
    """Convert an admin's message (text + Telegram entities) into bot HTML.
    Keeps every Telegram style: bold, italic, underline, strikethrough,
    spoiler, quote, expandable quote, code, pre, links and premium emoji.
    Entity offsets are UTF-16 units, as Telegram sends them."""
    from html import escape as _esc
    text = text or ""
    if not entities:
        # No formatting at all: keep the text as typed (old behaviour).
        return text
    data = text.encode("utf-16-le")
    total = len(data) // 2

    def piece(a, b):
        return _esc(data[a * 2:b * 2].decode("utf-16-le", errors="replace"), quote=False)

    ents = []
    for e in entities:
        tags = _tg_entity_tags(e)
        if not tags:
            continue
        s = max(0, min(int(e.get("offset", 0)), total))
        l = max(0, int(e.get("length", 0)))
        end = min(s + l, total)
        if end <= s:
            continue
        ents.append((s, end, tags))
    if not ents:
        return _esc(text, quote=False)

    bounds = sorted({0, total} | {s for s, _, _ in ents} | {e for _, e, _ in ents})
    starts_order = sorted(range(len(ents)), key=lambda i: (ents[i][0], -ents[i][1]))
    out = []
    stack = []  # indices of open entities, outermost first

    def close_one(i):
        pos_i = stack.index(i)
        above = stack[pos_i + 1:]
        for j in reversed(above):
            out.append(ents[j][2][1])
        out.append(ents[i][2][1])
        del stack[pos_i:]
        for j in above:
            out.append(ents[j][2][0])
            stack.append(j)

    for k, p in enumerate(bounds):
        for i in list(stack):
            if ents[i][1] == p:
                close_one(i)
        for i in starts_order:
            if ents[i][0] == p:
                out.append(ents[i][2][0])
                stack.append(i)
        if k + 1 < len(bounds):
            out.append(piece(p, bounds[k + 1]))
    while stack:
        out.append(ents[stack.pop()][2][1])
    return "".join(out)


def extract_premium_html(msg):
    text = msg.get("text", msg.get("caption", ""))
    entities = msg.get("entities", msg.get("caption_entities", []))
    if not entities: return text
    try:
        b_text = text.encode('utf-16-le')
        c_entities = [e for e in entities if e.get("type") == "custom_emoji"]
        c_entities.sort(key=lambda x: x["offset"], reverse=True)
        for ent in c_entities:
            offset = ent["offset"] * 2
            length = ent["length"] * 2
            eid = ent["custom_emoji_id"]
            emoji_char = b_text[offset:offset+length].decode('utf-16-le')
            html_tag = f'<tg-emoji emoji-id="{eid}">{emoji_char}</tg-emoji>'
            replacement = html_tag.encode('utf-16-le')
            b_text = b_text[:offset] + replacement + b_text[offset+length:]
        return b_text.decode('utf-16-le')
    except Exception as e:
        return text 

def generate_emoji_txt(kind):
    """Export premium flag/app records in the same format accepted by upload."""
    lines = []
    if kind == "flags":
        records = bot_settings.get("premium_flags", {}) or {}
        for code, data in sorted(records.items(), key=lambda item: str(item[0])):
            if not isinstance(data, dict):
                continue
            char = str(data.get("char") or "").strip()
            emoji_id = str(data.get("id") or "").strip()
            iso = str(data.get("iso") or "").strip().upper()
            name = str(data.get("name") or iso or code).strip()
            if not char or not emoji_id:
                continue
            payload = json.dumps(
                {"emoji": char, "id": emoji_id},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            lines.append(f"{name} ({code}) ({iso}) {char} {payload}")
    elif kind == "apps":
        records = bot_settings.get("premium_apps", {}) or {}
        for app_key, data in sorted(records.items(), key=lambda item: str(item[0])):
            if not isinstance(data, dict):
                continue
            char = str(data.get("char") or "").strip()
            emoji_id = str(data.get("id") or "").strip()
            name = str(data.get("name") or app_key).strip()
            if not char or not emoji_id or not name:
                continue
            payload = json.dumps(
                {"emoji": char, "id": emoji_id},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            lines.append(f"{name} {char} {payload}")
    elif kind == "body":
        # PNV04: general body emojis (shown everywhere in bot texts).
        records = bot_settings.get("premium_body_emojis", {}) or {}
        for name_key, data in sorted(records.items(), key=lambda item: str(item[0])):
            if not isinstance(data, dict):
                continue
            char = str(data.get("char") or "").strip()
            emoji_id = str(data.get("id") or "").strip()
            name = str(data.get("name") or name_key).strip()
            if not char or not emoji_id or not name:
                continue
            payload = json.dumps(
                {"emoji": char, "id": emoji_id},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            lines.append(f"{name} {char} {payload}")
    return "\n".join(lines)

def get_flag_info_from_num(num):
    clean = num.replace("+", "").replace(" ", "")
    sorted_codes = sorted(bot_settings.get("premium_flags", {}).keys(), key=len, reverse=True)
    for code in sorted_codes:
        if clean.startswith(code):
            data = bot_settings["premium_flags"][code]
            return data["char"], data.get("iso", "XX"), data.get("id")
    return "🌍", "XX", None

def get_flag_and_code(num):
    """(flag char, ISO) for a number.

    Premium-flag table first; when the country has NO premium-flag record
    fall back to COUNTRY_DB - the exact same lookup Country Management uses
    (_cm_iso_of -> get_country_from_num) to SAVE a country's rate.  Without
    this fallback the OTP payout saw ISO "XX" for every country that had no
    premium flag, so the rate set in Country Management (saved under the real
    ISO, e.g. "CM") was never found and the default reward was paid instead -
    that is why only SOME countries' rates seemed to change."""
    char, iso, _ = get_flag_info_from_num(num)
    if not iso or str(iso).upper() == "XX":
        try:
            _, _iso2, _ = get_country_from_num("+" + re.sub(r"\D", "", str(num or "")))
        except Exception:
            _iso2 = None
        if _iso2 and str(_iso2).upper() != "XX":
            iso = str(_iso2).upper()
            if not char or char == "🌍":
                char = get_flag_emoji(iso)
    return char, iso

def get_flag_info_html(num_or_iso):
    if len(num_or_iso) == 2:
        for code, data in bot_settings.get("premium_flags", {}).items():
            if data.get("iso") == num_or_iso:
                eid = data.get("id")
                char = data.get("char")
                if eid and _premium_on(): return f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>'
                return char
        return "🌍"
        
    char, _, eid = get_flag_info_from_num(num_or_iso)
    if eid and _premium_on():
        return f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>'
    return char

def mask_number(num, user_id=None):
    clean = num.replace("+", "").replace(" ", "")
    # PNV20: premium emoji replaces the old literal "MSI" text in the middle.
    tag = '<tg-emoji emoji-id="6170133172571871701">\U0001FA99</tg-emoji>'
    if len(clean) > 6: return f"{clean[:3]}✦{tag}✦{clean[-3:]}"
    elif len(clean) > 2: return f"{clean[:1]}✦{tag}✦{clean[-1:]}"
    return clean

def _build_withdrawal_card(status_label, status_icon, user_id, full_name, amount, method, payment_field, req_id):
    """PNV26 item 11: ONE shared boxed/table-style template for every
    withdrawal card - the new-request group message, the new-request admin
    DM, the approve/reject edit (both copies), and the admin-panel inline
    fallback view all render through here now, so they can never visually
    drift apart from each other again. payment_field is passed in already
    built (masked <code> for the group, full <code> for admin DMs) since the
    masking rule itself (_withdrawal_payment_display) is unrelated to layout."""
    safe_name = html.escape(str(full_name))
    safe_method = html.escape(str(method))
    return (
        "╔═══════════════════╗\n"
        "║  💸 <b>WITHDRAWAL</b>\n"
        "╚═══════════════════╝\n"
        "\n"
        f"👤 <b>USER</b>     : <a href='tg://user?id={user_id}'>{safe_name}</a>\n"
        f"💳 <b>AMOUNT</b>   : <b>{amount} \u09F3</b>\n"
        f"🏦 <b>METHOD</b>   : {safe_method}\n"
        f"🍏 <b>PAYMENT</b>  : {payment_field}\n"
        "━━━━━━━━━━━━━━━━━━━\n"
        f"🧾 <b>REQ ID</b>   : <code>{html.escape(str(req_id))}</code>\n"
        f"{status_icon} <b>STATUS</b>   : <b>{status_label}</b>"
    )

def _withdrawal_payment_display(number, force_mask=False, user_id=None):
    """PNV20: one shared rule for whether a withdrawal's payment info gets
    masked. Only mask phone-like numeric payment data (Binance usernames,
    emails and other free-form details must stay intact and readable) -
    reused both for the withdrawal group's first message AND its
    approve/reject edit, so the group's number is masked from the very
    start, never just after approval.

    Returns (display_html, code_wrap_ok) - code_wrap_ok is False once the
    masked form embeds a <tg-emoji> tag, since Telegram's <code> blocks
    cannot contain nested entities."""
    numeric_payment_info = re.sub(r"[\s()+\-]", "", str(number))
    if force_mask and numeric_payment_info.isdigit() and len(numeric_payment_info) >= 7:
        return mask_number(number, user_id=user_id), False
    return html.escape(str(number)), True

# ==========================================
# 🌟 ADVANCED SERVICE & LANGUAGE DETECTION
# ==========================================

SERVICE_SMS_KEYWORDS = {
    # 🟢 Social Media & Chat (Added Arabic Keywords)
    "whatsapp": ["whatsapp", "wa", "wap", "w/a", "whatsapp business", "wa.me", "wa code", "wh", "واتساب", "واتساپ", "واٹس ایپ", "व्हाट्सएप", "वाट्सएप", "वॉट्सऐप", "व्हाट्सप्प", "হোয়াটসঅ্যাপ", "হোটসঅ্যাপ", "ватсап", "уотсап", "вотсап", "ватс апп", "వాట్సాప్", "വാട്‌സ്ആപ്പ്", "வாட்ஸ்அப்", "ವಾಟ್ಸಾಪ್", "વોટ્સએપ", "ਵਟਸਐਪ", "ହ୍ଵାଟସ୍ ଆପ୍", "වට්ස්ඇප්", "วอตส์แอปป์", "วอทส์แอพ", "ဝက်စ်အက်ပ်", "វ៉តសាប់", "ວອດແອັບ", "ワッツアップ", "왓츠앱", "whatsapp的", "whatsapp验证码", "וואטסאפ", "γουάτσαπ", "ዋትስአፕ", "ვოთსאფი", "վոթսափ"],
    "facebook": ["facebook", "fb", "meta", "fbook", "fb code", "facebook code", "فيسبوك", "فيس بوك"],
    "instagram": ["instagram", "insta", "ig", "ig code", "instagram code", "انستغرام", "انستقرام"],
    "telegram": ["telegram", "tg", "tele", "telegram code", "tg code", "t.me", "تيليجرام", "تليجرام"],
    "tiktok": ["tiktok", "tik tok", "tikvideo", "tiktok code", "tik code", "تيك توك"],
    "snapchat": ["snapchat", "snap", "snap code", "سناب شات"],
    "twitter": ["twitter", "x.com", "x code", "twitter code", "تويتر"],
    "x": ["x confirmation code", "your x code", "x verification code", "confirmation code for x",
          "verification code for x", "code for x", "x corp", "x platform", "x.com code",
          "formerly twitter", "is your x", "your x account", "verify your x"],
    "discord": ["discord", "discord code", "ديسكورد"],
    "viber": ["viber", "viber code", "فايبر"],
    "line": ["line", "line code", "line verification", "لاين"],
    "wechat": ["wechat", "we chat", "wechat code", "وي تشات"],
    "signal": ["signal", "signal code", "سيجنال"],
    "linkedin": ["linkedin", "linked in", "لينكد إن"],
    "imo": ["imo", "imo code", "imo verification", "ايمو"],
    "kakaotalk": ["kakao", "kakaotalk", "كاكاو"],
    "qq": ["qq", "tencent qq"],
    "vk": ["vk", "vkontakte"],
    "rednote": ["rednote", "xiaohongshu", "xiao hong shu", "little red book", "小红书"],

    # 🔵 Tech & Mail
    "google": ["google", "gmail", "youtube", "g-", "google voice", "جوجل", "غوغل"],
    "microsoft": ["microsoft", "ms", "outlook", "live.com", "hotmail"],
    "apple": ["apple", "icloud", "itunes", "apple id"],
    "yahoo": ["yahoo", "yahoo code", "ymail"],
    "protonmail": ["proton", "protonmail"],
    
    # 💰 Crypto & Trading
    "binance": ["binance", "bnb", "binances"],
    "coinbase": ["coinbase"],
    "okx": ["okx", "okex"],
    "kucoin": ["kucoin"],
    "bybit": ["bybit"],
    "huobi": ["huobi", "htx"],
    "mexc": ["mexc"],
    "trustwallet": ["trust wallet", "trustwallet"],

    # 💳 Finance & Wallets
    "paytm": ["paytm", "paytm code", "paytm otp"],
    "phonepe": ["phonepe", "phone pe", "phonepe code"],
    "gpay": ["gpay", "google pay", "googlepay"],
    "upi": ["upi", "upi code", "upi otp"],
    "paypal": ["paypal", "pay pal"],
    "cashapp": ["cash app", "cashapp"],
    "wise": ["wise", "transferwise"],

    # 🛒 E-commerce & Delivery
    "amazon": ["amazon", "amzn", "amazon code"],
    "ebay": ["ebay"],
    "aliexpress": ["aliexpress", "ali express"],
    "alibaba": ["alibaba"],
    "daraz": ["daraz", "daraz code"],
    "foodpanda": ["foodpanda", "food panda"],
    "uber": ["uber", "uber code", "uber verification", "uber eats"],
    "pathao": ["pathao", "pathao ride"],

    # 🎮 Gaming & Entertainment
    "netflix": ["netflix", "netflix code"],
    "spotify": ["spotify", "spotify code"],
    "steam": ["steam", "steam guard"],
    "epicgames": ["epic games", "epicgames"],
    "roblox": ["roblox", "roblox code"],
    "riotgames": ["riot", "riot games", "valorant", "league of legends"],
    "garena": ["garena", "free fire", "freefire"],
    "playstation": ["playstation", "psn"],

    # 🎲 Betting & Casino
    "1xbet": ["1xbet", "1x bet"],
    "melbet": ["melbet", "melbet code"],
    "linebet": ["linebet"],
    "bet365": ["bet365"],
    "megapari": ["megapari"],

    # ❤️ Dating
    "tinder": ["tinder", "tinder code"],
    "bumble": ["bumble"],
    "badoo": ["badoo"]
}

# Built-in brand fallbacks used when an admin has not uploaded a custom
# Telegram emoji for a service yet. Telegram text messages cannot display an
# arbitrary remote website favicon inline, so this avoids an external image
# request while still identifying the OTP source. Uploaded entries in
# bot_settings["premium_apps"] always take precedence.
SERVICE_BRAND_FALLBACKS = {
    "whatsapp": ("WhatsApp", "💬"),
    "facebook": ("Facebook", "📘"),
    "instagram": ("Instagram", "📸"),
    "telegram": ("Telegram", "✈️"),
    "tiktok": ("TikTok", "🎵"),
    "snapchat": ("Snapchat", "👻"),
    "twitter": ("Twitter/X", "𝕏"),
    "discord": ("Discord", "🎮"),
    "viber": ("Viber", "📞"),
    "line": ("LINE", "🟩"),
    "wechat": ("WeChat", "💬"),
    "signal": ("Signal", "🔐"),
    "linkedin": ("LinkedIn", "💼"),
    "imo": ("Imo", "📞"),
    "kakaotalk": ("KakaoTalk", "💬"),
    "qq": ("QQ", "🐧"),
    "vk": ("VK", "🔵"),
    "rednote": ("RedNote", "📕"),
    "google": ("Google", "🌐"),
    "microsoft": ("Microsoft", "🪟"),
    "apple": ("Apple", "🍎"),
    "yahoo": ("Yahoo", "🟣"),
    "protonmail": ("Proton Mail", "🛡️"),
    "binance": ("Binance", "🟡"),
    "coinbase": ("Coinbase", "🪙"),
    "okx": ("OKX", "🟢"),
    "kucoin": ("KuCoin", "🟢"),
    "bybit": ("Bybit", "🟠"),
    "huobi": ("Huobi", "🔥"),
    "mexc": ("MEXC", "🔷"),
    "trustwallet": ("Trust Wallet", "👛"),
    "paytm": ("Paytm", "💳"),
    "phonepe": ("PhonePe", "📱"),
    "gpay": ("Google Pay", "💳"),
    "upi": ("UPI", "💳"),
    "paypal": ("PayPal", "🅿️"),
    "cashapp": ("Cash App", "💵"),
    "wise": ("Wise", "💚"),
    "amazon": ("Amazon", "📦"),
    "ebay": ("eBay", "🛒"),
    "aliexpress": ("AliExpress", "🛍️"),
    "alibaba": ("Alibaba", "🛒"),
    "daraz": ("Daraz", "🛍️"),
    "foodpanda": ("foodpanda", "🍔"),
    "uber": ("Uber", "🚕"),
    "pathao": ("Pathao", "🛵"),
    "netflix": ("Netflix", "🎬"),
    "spotify": ("Spotify", "🎧"),
    "steam": ("Steam", "🎮"),
    "epicgames": ("Epic Games", "🎮"),
    "roblox": ("Roblox", "🎮"),
    "riotgames": ("Riot Games", "🎮"),
    "garena": ("Garena", "🎮"),
    "playstation": ("PlayStation", "🎮"),
    "1xbet": ("1xBet", "🎲"),
    "melbet": ("Melbet", "🎲"),
    "linebet": ("LineBet", "🎲"),
    "bet365": ("Bet365", "🎲"),
    "megapari": ("Megapari", "🎲"),
    "tinder": ("Tinder", "🔥"),
    "bumble": ("Bumble", "🐝"),
    "badoo": ("Badoo", "💘"),
}

def _kw_hit(kw, low):
    """Word-boundary match for short latin keywords, substring for long/unicode ones."""
    kw = str(kw).lower()
    if not kw:
        return False
    if len(kw) <= 4 and kw.isascii() and kw.replace("-", "").isalnum():
        return re.search("(?<![0-9A-Za-z])" + re.escape(kw) + "(?![0-9A-Za-z])", low) is not None
    return kw in low

def _detect_service_from_msg(msg_text):
    """Best service match from the SMS text - longest keyword wins (no dict-order luck)."""
    low = str(msg_text or "").lower()
    if not low.strip():
        return None
    best = None
    for service_key, keywords in SERVICE_SMS_KEYWORDS.items():
        for kw in keywords:
            if _kw_hit(kw, low) and (best is None or len(str(kw)) > best[0]):
                best = (len(str(kw)), service_key.upper())
    return best[1] if best else None

def detect_service(text):
    return _detect_service_from_msg(text)

def _iso_for_label(service, label):
    """Country ISO for a stock country label. Uses the real numbers first, so the
    flag/emoji always follows the actual country, not a fuzzy name match."""
    lbl = str(label or "").strip().upper()
    svc = str(service or "").strip().upper()
    for b in number_batches.values():
        if (isinstance(b, dict) and b.get("numbers")
                and str(b.get("service", "")).strip().upper() == svc
                and str(b.get("country", "")).strip().upper() == lbl):
            iso = _cm_iso_of(_cm_num_str(b["numbers"][0]))
            if iso and iso != "XX":
                return iso
    for _code, info in COUNTRY_DB.items():
        if str(info.get("name", "")).strip().upper() == lbl:
            return str(info.get("iso", "XX")).upper()
    for _code, d in (bot_settings.get("premium_flags") or {}).items():
        if str(d.get("name", "")).strip().upper() == lbl:
            return str(d.get("iso", "XX")).upper()
    return lbl if len(lbl) == 2 else "XX"

def _flag_entry_for_iso(iso):
    """The premium flag record for an ISO code (exact ISO match only)."""
    if not iso or iso == "XX":
        return None
    for _code, d in (bot_settings.get("premium_flags") or {}).items():
        if str(d.get("iso", "")).upper() == iso:
            return d
    return None

_COUNTRY_SHORT_NAMES = {
    "SYRIAN ARAB REPUBLIC": "Syria",
    "CENTRAL AFRICAN REPUBLIC": "Central Africa",
    "DEMOCRATIC REPUBLIC OF THE CONGO": "DR Congo",
    "DEMOCRATIC REPUBLIC OF CONGO": "DR Congo",
    "CONGO, THE DEMOCRATIC REPUBLIC OF THE": "DR Congo",
    "CONGO (KINSHASA)": "DR Congo",
    "REPUBLIC OF THE CONGO": "Congo",
    "CONGO (BRAZZAVILLE)": "Congo",
    "RUSSIAN FEDERATION": "Russia",
    "VIET NAM": "Vietnam",
    "LAO PEOPLE'S DEMOCRATIC REPUBLIC": "Laos",
    "LAO PDR": "Laos",
    "BRUNEI DARUSSALAM": "Brunei",
    "REPUBLIC OF KOREA": "South Korea",
    "KOREA, REPUBLIC OF": "South Korea",
    "SOUTH KOREA": "South Korea",
    "DEMOCRATIC PEOPLE'S REPUBLIC OF KOREA": "North Korea",
    "KOREA, DEMOCRATIC PEOPLE'S REPUBLIC OF": "North Korea",
    "UNITED REPUBLIC OF TANZANIA": "Tanzania",
    "TANZANIA, UNITED REPUBLIC OF": "Tanzania",
    "ISLAMIC REPUBLIC OF IRAN": "Iran",
    "IRAN, ISLAMIC REPUBLIC OF": "Iran",
    "REPUBLIC OF MOLDOVA": "Moldova",
    "MOLDOVA, REPUBLIC OF": "Moldova",
    "LIBYAN ARAB JAMAHIRIYA": "Libya",
    "STATE OF PALESTINE": "Palestine",
    "PALESTINIAN TERRITORIES": "Palestine",
    "PALESTINIAN TERRITORY": "Palestine",
    "BOSNIA AND HERZEGOVINA": "Bosnia",
    "MYANMAR (BURMA)": "Myanmar",
    "HONG KONG SAR CHINA": "Hong Kong",
    "MACAO SAR CHINA": "Macau",
    "TAIWAN, PROVINCE OF CHINA": "Taiwan",
    "UNITED ARAB EMIRATES": "UAE",
    "CZECH REPUBLIC": "Czech Republic",
    "DOMINICAN REPUBLIC": "Dominican Republic",
}

def _short_country_name(name):
    """Short, well-known country name for buttons/messages
    (e.g. 'Syrian Arab Republic' -> 'Syria', 'Central African Republic' -> 'Central Africa')."""
    n = str(name or "").strip()
    if not n:
        return n
    key = re.sub(r"\s+", " ", n).upper()
    if key in _COUNTRY_SHORT_NAMES:
        return _COUNTRY_SHORT_NAMES[key]
    n2 = re.sub(r"\s*\([^)]*\)", "", n).strip()      # drop "(...)" parts
    n2 = n2.split(",")[0].strip() or n2                # drop ", Republic of" tails
    return n2 or n

def _iso_name(iso):
    d = _flag_entry_for_iso(iso)
    if d and d.get("name"):
        return _short_country_name(d["name"])
    for _code, info in COUNTRY_DB.items():
        if str(info.get("iso", "")).upper() == iso:
            return _short_country_name(info.get("name", iso))
    return iso

def _country_info(service, label):
    """Single source for how a country looks everywhere: ISO from the numbers,
    the country NAME from the ISO (not the stock label), the premium flag if one
    is saved for that ISO, otherwise the normal flag emoji."""
    iso = _iso_for_label(service, label)
    fd = _flag_entry_for_iso(iso) or {}
    has_iso = bool(iso and iso != "XX")
    return {
        "iso": iso,
        "name": _iso_name(iso) if has_iso else str(label or "").strip().title(),
        "flag_char": fd.get("char") or (get_flag_emoji(iso) if has_iso else "🌍"),
        "flag_id": fd.get("id") or None,
    }

def _norm_svc_key(value):
    """Letters+digits only, upper-case: 'Tik Tok' / 'TIK-TOK' / 'tiktok' -> 'TIKTOK'."""
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())

def _premium_app_by_norm(service_text):
    """premium_apps record whose name matches ignoring spaces/symbols/case.
    Last-resort lookup so a service typed 'TIK TOK' at upload still finds the
    logo registered as 'TIKTOK' (and vice-versa) - a mismatch here was why the
    service icon showed for some OTPs and not for others."""
    want = _norm_svc_key(service_text)
    if not want:
        return None
    for app_name, data in (bot_settings.get("premium_apps") or {}).items():
        if isinstance(data, dict) and _norm_svc_key(app_name) == want:
            return app_name, data
    return None

def get_service_icon_id(service_text, default_id="5352694861990501856"):
    """Safe raw custom-emoji-id lookup for a plain service name (for buttons
    that need the bare id instead of an HTML <tg-emoji> tag).

    PNV25 item 5: default changed from 5337302974806922068 (which actually
    renders as the 1xBet logo, not a generic icon) to the already-verified
    ✅ checkmark id used safely elsewhere in this file as a neutral fallback.

    Uses the exact same length-guarded matching rules as
    get_service_info_html() below, on purpose: several places in this file
    used to re-implement this lookup inline with an UNGUARDED
    "app_key in service or service in app_key" check, which let a short
    app key like "X" match ANY service name containing that letter
    anywhere - e.g. "1XBET" - showing the wrong icon. Call this instead of
    writing that loop again."""
    s = str(service_text or "").upper().strip()
    clean_s = re.sub(r'[^\w\s]', '', s).strip()
    apps = bot_settings.get("premium_apps", {})
    _exact = [(n, d) for n, d in apps.items() if str(n).upper().strip() in (s, clean_s)]
    if _exact:
        _eid = _exact[0][1].get("id")
        return _eid or default_id
    for app_name, data in apps.items():
        app_key = str(app_name).upper().strip()
        if (
            app_key == s
            or app_key == clean_s
            or (len(app_key) > 2 and app_key in s)
            or (len(s) > 2 and s in app_key)
        ):
            eid = data.get("id")
            if eid:
                return eid
    _nm = _premium_app_by_norm(service_text)
    if _nm and _nm[1].get("id"):
        return _nm[1]["id"]
    return default_id


def get_service_info_html(service_text, msg_text=""):
    """Service label. The SMS text decides; the given name (panel/service) is fallback only."""
    s = str(service_text or "").upper().strip()
    detected_service = _detect_service_from_msg(msg_text) or s
    apps = bot_settings.get("premium_apps", {})
    clean_s = re.sub(r'[^\w\s]', '', detected_service).strip()
    
    _exact = [(n, d) for n, d in apps.items() if str(n).upper().strip() in (detected_service, clean_s)]
    if _exact:
        _app_name, _data = _exact[0]
        _full = _data.get("name", str(_app_name).title())
        _char = _data.get("char", "📱")
        _eid = _data.get("id")
        if _eid and _premium_on():
            return _full, f'<tg-emoji emoji-id="{_eid}">{_char}</tg-emoji>'
        return _full, _char
    for app_name, data in apps.items():
        app_key = str(app_name).upper().strip()
        if (
            app_key == detected_service
            or app_key == clean_s
            or (len(app_key) > 2 and app_key in detected_service)
            or (len(detected_service) > 2 and detected_service in app_key)
        ):
            full_name = data.get("name", app_name.title())
            char = data.get("char", "📱")
            eid = data.get("id")
            if eid and _premium_on(): return full_name, f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>'
            return full_name, char

    _nm = _premium_app_by_norm(detected_service)
    if _nm:
        _app_name, _data = _nm
        _full = _data.get("name", str(_app_name).title())
        _char = _data.get("char", "📱")
        _eid = _data.get("id")
        if _eid and _premium_on():
            return _full, f'<tg-emoji emoji-id="{_eid}">{_char}</tg-emoji>'
        return _full, _char

    fallback = SERVICE_BRAND_FALLBACKS.get(str(detected_service).lower())
    if fallback:
        return fallback
            
    if len(detected_service) > 20:
        return "Message", "💬"
        
    return detected_service.title(), "📱"

_OTP_HDR_ID_A = "5217824874487101321"
_OTP_HDR_ID_B = "5197630131534836123"
_OTP_SMS_ID = "6206112371308500200"
_OTP_HDR_EYE = chr(0x1F440)
_OTP_SMS_ICON = chr(0x1F4E8)
_OTP_HDR_TITLE = "Nᴇᴡ ᴏᴛᴘ RᴇᴄᴇIᴠᴇᴅ"

def _is_single_emoji_glyph(ch):
    """True only for a single emoji character that Telegram will accept as the
    text of a custom-emoji entity.

    A configured "Group Card Icons" id combined with a fallback that is not a
    real emoji (for example the legacy "»" number marker, or a keycap/ZWJ
    sequence such as "1\u20e3" / "\u26a0\ufe0f") makes sendMessage fail with
    "Bad Request: ENTITY_TEXT_INVALID", and the whole OTP card was lost
    because of it.  Those labels stay plain text instead.
    """
    ch = str(ch or "")
    if len(ch) > 3 or not ch:
        return False
    o = ord(ch[0])
    if o in (0x200d, 0xfe0e, 0xfe0f, 0x20e3) or 0x20d0 <= o <= 0x20ff:
        return False
    try:  # "\u26a1".is_emoji() -> True, "\u00bb" -> False (Python 3.12+, stdlib only)
        if not ch.is_emoji():
            return False
    except AttributeError:  # older interpreters: fall back to the emoji blocks
        if not (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF
                or 0x1F1E6 <= o <= 0x1F1FF):
            return False
    return (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF
            or 0x1F1E6 <= o <= 0x1F1FF)


def _is_valid_premium_emoji_char(ch):
    """Stricter check used ONLY when SAVING a new premium emoji mapping
    (flag/app/body/group-label upload). _is_single_emoji_glyph() above is a
    block-range heuristic good enough for body-text substitution safety, but
    it wrongly accepts a LONE flag-half regional-indicator letter (e.g. just
    "\U0001F1FD") as "valid" because that codepoint falls inside the flag
    block - it's only half of a real flag. Telegram then either strips the
    tg-emoji entity (showing the bare fallback character as plain text, no
    icon) or rejects the whole sendMessage with ENTITY_TEXT_INVALID. This is
    the exact, confirmed root cause of the "X platform icon shows sometimes,
    not others" bug. Catching it HERE, at save time, stops any admin
    (including auto-seeded platforms) from ever storing a broken pairing
    again."""
    ch = str(ch or "").strip()
    if not ch:
        return False
    cps = [ord(c) for c in ch]
    if len(cps) == 1 and 0x1F1E6 <= cps[0] <= 0x1F1FF:
        return False  # lone regional-indicator letter - only half a flag
    if len(cps) == 2 and all(0x1F1E6 <= c <= 0x1F1FF for c in cps):
        return True  # a real two-letter flag pair
    return _is_single_emoji_glyph(ch)


def _label_emoji(key, fallback):
    """Premium <tg-emoji> tag for an OTP-card label (Popular Control -> Group Card Icons)."""
    if not _premium_on():
        return fallback
    configured = bot_settings.get("group_label_emojis") or {}
    # PNV04: admin-saved IDs WIN; built-in defaults are only the fallback, so
    # editing an icon in Popular Control takes effect immediately.
    eid = configured.get(key) or DEFAULT_GROUP_LABEL_EMOJIS.get(key)
    # A custom-emoji tag over a non-emoji glyph is rejected by Telegram with
    # "ENTITY_TEXT_INVALID" (the whole OTP card used to be lost because of it),
    # so the tag is only used for genuine emoji characters.
    if eid and _is_single_emoji_glyph(str(fallback or "")):
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
    return fallback

def _utc_off():
    try:
        return float(bot_settings.get("utc_offset", 0) or 0)
    except (TypeError, ValueError):
        return 0.0

def _group_name(detected):
    d = str(detected or "").strip()
    if d and len(d) <= 20:
        return d.title()
    return "Message"

GROUP_CARD_TOP_EMOJI = ("5116512467194741904", "👾")
GROUP_CARD_BOTTOM_EMOJI = ("5134201302888219205", "🐋")
GROUP_CARD_MASK_EMOJI = ("5800794276065447861", "⚫")
GROUP_CARD_CHANNEL_ICON = "6269303009658802514"  # 📣
GROUP_CARD_OTP_ICON = "5456623351042694411"      # 💭
GROUP_CARD_GETNUM_ICON = "5391186397551932181"   # 📞

def _group_card_emoji(pair):
    """Premium emoji for the card when Premium is on, plain character otherwise."""
    eid, ch = pair
    if _premium_on() and eid:
        return f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>'
    return ch

def _group_masked_number(num):
    """+<first 5 digits><mask emoji><last 4 digits>, e.g. +95969<mask>7895."""
    clean = re.sub(r"\D", "", str(num or ""))
    if len(clean) < 9:
        return "+" + clean
    if _premium_on():
        mask = _group_card_emoji(GROUP_CARD_MASK_EMOJI)
    else:
        mask = "••"
    return f"+{clean[:5]}{mask}{clean[-4:]}"

def _link_slug(text):
    """Text -> deep-link payload part: spaces become _, other symbols dropped."""
    s = re.sub(r"\s+", "_", str(text or "").strip())
    return re.sub(r"[^A-Za-z0-9_\-]", "", s)

def format_otp_group(num, otp, raw_msg, panel_name=None, cli=None):
    """Group card (new design):
         ╭────── 👾 ──────╮
              🇲🇲 MM | 💜 +95969<mask>7895
         ╰────── 🐋 ──────╯
    Bold. Country = flag + ISO code only, then service icon, then masked number.
    The SMS text, OTP and labels are not shown here (the OTP is on the copy button)."""
    display_num = f"+{num}" if not str(num).startswith("+") else str(num)
    detected = _effective_otp_service(num, raw_msg, cli=cli)
    service_name, prem_app_html = get_service_info_html(detected, "")
    _, iso, _ = get_country_from_num(display_num)
    flag_html, _country_name = _country_display(display_num, iso)
    iso_code = str(iso).upper() if iso and iso != "XX" else "--"
    NL = chr(10)
    top = f"╭────── {_group_card_emoji(GROUP_CARD_TOP_EMOJI)} ──────╮"
    bottom = f"╰────── {_group_card_emoji(GROUP_CARD_BOTTOM_EMOJI)} ──────╯"
    line = f"     {flag_html} {html.escape(iso_code)} | {prem_app_html} {_group_masked_number(num)}"
    return f"<b>{top}{NL}{line}{NL}{bottom}</b>", service_name

def _group_card_keyboard(num, otp, service_name):
    """Channel (blue) | OTP copy (green)
       GET NUMBER (red), full width, opens the bot for this service + country."""
    channel_url = str(bot_settings.get("otp_link") or DEFAULT_OTP_LINK).strip()
    display_num = f"+{num}" if not str(num).startswith("+") else str(num)
    _, iso, _ = get_country_from_num(display_num)
    _, country_name = _country_display(display_num, iso)
    otp_txt = str(otp).strip() if otp else "N/A"
    payload = f"getnum_{_link_slug(service_name)}_{_link_slug(country_name)}"
    getnum_url = f"https://t.me/{BOT_USERNAME}?start={payload}"
    return [
        [
            {"text": "Channel", "icon_custom_emoji_id": GROUP_CARD_CHANNEL_ICON,
             "url": channel_url, "style": "primary"},
            {"text": otp_txt, "icon_custom_emoji_id": GROUP_CARD_OTP_ICON,
             "copy_text": {"text": otp_txt}, "style": "success"},
        ],
        [
            {"text": "GET NUMBER", "icon_custom_emoji_id": GROUP_CARD_GETNUM_ICON,
             "url": getnum_url, "style": "danger"},
        ],
    ]


def _otp_uid(num, otp, msg_text=None):
    """Universal cross-loop OTP key - digits only, so +44 77…, 4477… and 44-77… all match.

    PNV23: when no OTP code could be extracted (item - "send even with no
    code"), there is no digit string to key on, so EVERY no-code message
    from the same number used to collapse into ONE identical key - the
    second, third, ... genuinely different no-code message from that number
    would then be silently treated as "already seen" and dropped. Falling
    back to a stable hash of the message text keeps distinct no-code
    messages distinct, while the exact same message replayed by a panel's
    rolling history still correctly matches and gets skipped."""
    digits_otp = re.sub(r"\D", "", str(otp or ""))
    if digits_otp:
        code_part = digits_otp[-12:]
    else:
        code_part = "NC_" + hashlib.md5(str(msg_text or "").strip().encode("utf-8", "ignore")).hexdigest()[:16]
    return "OTP_" + re.sub(r"\D", "", str(num or ""))[-12:] + "_" + code_part

def _otp_gate(num, otp, claim=True, msg_text=None):
    """True = first time we see this number+code (caller may proceed). False = already handled by another loop."""
    uid = _otp_uid(num, otp, msg_text=msg_text)
    if uid in processed_otps:
        return False
    if claim:
        _track_processed_otp(uid)
    return True

def _normalize_otp_forward_groups():
    """Canonicalise every configured OTP forward group (never truncates the list).

    The admin panel accepts a username, t.me link, bare numeric ID or the
    current -100... ID. Older database versions may also store plain strings;
    convert those before any UI or delivery code reads the group record.
    """
    raw_groups = bot_settings.get("fw_groups") or []
    if isinstance(raw_groups, dict):
        raw_groups = [raw_groups]
    elif isinstance(raw_groups, str):
        raw_groups = [raw_groups]
    elif not isinstance(raw_groups, (list, tuple)):
        raw_groups = []

    normalized = []
    seen_chat_ids = set()
    names_to_id = {}
    for raw_group in raw_groups:
        if isinstance(raw_group, dict):
            group = raw_group
        elif isinstance(raw_group, str):
            group = {"chat_id": raw_group, "buttons": []}
        else:
            continue
        raw_chat_id = str(group.get("chat_id", "")).strip()
        if not raw_chat_id:
            continue
        _alt0 = str(group.get("chat_id_alt", "") or "").strip()
        if _alt0.startswith("@") and re.fullmatch(r"-100\d{5,}", raw_chat_id):
            names_to_id.setdefault(_alt0.lower(), raw_chat_id)
        if raw_chat_id.startswith("@") and not re.fullmatch(r"-100\d{5,}", raw_chat_id):
            names_to_id.setdefault(raw_chat_id.lower(), str(group.get("chat_id_alt", "") or "").strip())
        chat_id = parse_chat_id(raw_chat_id)
        # Same group entered twice (link/username/numeric id) -> collapse to one -100 id
        if chat_id.startswith("@"):
            _map = names_to_id.get(chat_id.lower(), "")
            if not _map and chat_id == DEFAULT_OTP_USERNAME:
                _map = DEFAULT_OTP_CHAT_ID
            if re.fullmatch(r"-100\d{5,}", _map or ""):
                chat_id = _map
        if not chat_id or chat_id in seen_chat_ids:
            continue
        # Same group written two ways ("@Popular_Otp_Group" and "-1004432191945")
        # must not produce two OTP cards in the same group.
        alt = str(group.get("chat_id_alt", "") or "").strip()
        if chat_id.startswith("-100") and alt.startswith("@"):
            seen_chat_ids.add(alt)
        elif chat_id.startswith("@") and alt.startswith("-100"):
            seen_chat_ids.add(alt)
        seen_chat_ids.add(chat_id)
        # Copy first: the old code rewrote the stored dict AND cut the list to
        # the first entry, then send_otp_group saved that back to the DB - so a
        # 2nd group silently disappeared from the config on the next OTP.
        fixed = dict(group)
        if chat_id.startswith("@") and re.fullmatch(r"-100\d{5,}", alt or ""):
            # numeric id is the sturdier address, username becomes the fallback
            fixed["chat_id"], fixed["chat_id_alt"] = alt, chat_id
            chat_id = alt
        fixed["chat_id"] = chat_id
        normalized.append(fixed)

    if normalized != (bot_settings.get("fw_groups") or []):
        bot_settings["fw_groups"] = normalized
    return normalized

def plain_otp_group_text(msg):
    """Fallback group card: Telegram HTML/emoji markup removed, text kept as-is.

    Used when Telegram rejects the formatted card (for example
    "Bad Request: ENTITY_TEXT_INVALID" from a custom-emoji setting) so an OTP
    still reaches the forward group instead of being silently dropped.
    """
    t = str(msg or "")
    # The masked-number marker is a bare custom emoji: replacing the whole tag with
    # one "*" keeps the hidden digits hidden in the plain card as well.
    _mid_tag = f'<tg-emoji emoji-id="{GROUP_NUMBER_MID_EMOJI_ID}">{GROUP_NUMBER_MID_EMOJI_CHAR}</tg-emoji>'
    t = t.replace(_mid_tag, "*")
    _mask_tag = f'<tg-emoji emoji-id="{GROUP_CARD_MASK_EMOJI[0]}">{GROUP_CARD_MASK_EMOJI[1]}</tg-emoji>'
    t = t.replace(_mask_tag, "••")
    t = re.sub(r"<tg-emoji[^>]*>|</tg-emoji>", "", t)
    t = re.sub(r"<blockquote[^>]*>|</blockquote>", "", t)
    t = re.sub(r"<br\s*/?>", chr(10), t)
    t = re.sub(r"</?(?:b|i|u|s|strong|em|ins|del|span)\b[^>]*>", "", t)
    t = re.sub(r"<code[^>]*>(.*?)</code>", lambda m: " " + m.group(1) + " ", t, flags=re.S)
    t = re.sub(r"<pre[^>]*>(.*?)</pre>", lambda m: " " + m.group(1) + " ", t, flags=re.S)
    t = re.sub(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', lambda m: f"{m.group(2)} ({m.group(1)})", t, flags=re.S)
    t = re.sub(r"<[^>]{0,200}>", "", t)
    try:
        t = html.unescape(t)
    except Exception:
        pass
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", chr(10) * 2, t)
    t = re.sub(r"[ \t]+(?=\n)", "", t)
    return t.strip()[:4096]


# ==========================================
# PNV26 item 13: multi-bot OTP-group relay (ported from MOV25's
# OTP_BOT_TOKEN_1/_2 / GROUP_BOTS round-robin design).
# The main bot must STOP sending OTP cards to the OTP group directly - 2 (or
# more) separate bot tokens from .env send them instead, in round-robin.
# The main bot only posts to the group as a last-resort backup if every
# relay bot is currently down. NOT ported: MOV25's persistent Mongo-backed
# otp_queue/restart-survival layer - out of scope, see session notes.
# ==========================================
def _load_group_bot_tokens():
    """OTP_BOT_TOKEN_1, OTP_BOT_TOKEN_2, ... (or OTP_BOT_TOKENS_n / bare
    OTP_BOT_TOKEN) in .env/the environment - any key matching this pattern is
    picked up, sorted by trailing number, de-duplicated, and the main bot's
    own TOKEN is excluded even if someone pastes it in by mistake."""
    found = []
    for k, v in os.environ.items():
        m = re.fullmatch(r"OTP_BOT_TOKENS?_?(\d*)", k.strip().upper())
        if m and str(v).strip():
            found.append((int(m.group(1) or 0), str(v).strip()))
    found.sort()
    toks = []
    for _, v in found:
        for t in re.split(r"[,\s]+", v):
            t = t.strip().strip('"').strip("'")
            if t and ":" in t and t != TOKEN and t not in toks:
                toks.append(t)
    return toks

GROUP_BOT_TOKENS = _load_group_bot_tokens()
GROUP_BOTS = [
    {"no": i + 1, "base": f"https://api.telegram.org/bot{t}", "name": f"OTP bot {i + 1}",
     "down_until": 0.0, "warned": 0.0}
    for i, t in enumerate(GROUP_BOT_TOKENS)
]
_gb_rr = [0]
_gb_lock = threading.Lock()
_gb_backup_warned = [0.0]

def _pick_group_sender(pref=None):
    """Preferred group bot (round-robin position), else the next currently-
    working one, else None (= caller must fall back to the main bot)."""
    n = len(GROUP_BOTS)
    if not n:
        return None
    if pref is None:
        with _gb_lock:
            pref = _gb_rr[0]
            _gb_rr[0] += 1
    now = time.time()
    for j in range(n):
        b = GROUP_BOTS[(int(pref) + j) % n]
        if b["down_until"] <= now:
            return b
    return None

def _mark_group_bot_down(b, desc):
    b["down_until"] = time.time() + 120
    if time.time() - b["warned"] > 600:
        b["warned"] = time.time()
        print(f"⚠️ {b['name']} cannot send to the OTP group: {_mask_token(desc)[:150]} - trying another bot")

def _note_main_backup():
    if GROUP_BOTS and time.time() - _gb_backup_warned[0] > 600:
        _gb_backup_warned[0] = time.time()
        print("⚠️ All OTP group relay bots failed - the main bot sent the OTP card as backup")

def check_group_bots():
    """Startup console diagnostic for OTP_BOT_TOKEN_1 / _2 / ... (no effect
    on delivery - just confirms each token is valid up front)."""
    if not GROUP_BOTS:
        print("ℹ️  No OTP_BOT_TOKEN_1 / OTP_BOT_TOKEN_2 set in .env - the main bot will keep "
              "sending the OTP group cards itself.")
        return
    for b in GROUP_BOTS:
        res = api_call("getMe", None, base=b["base"])
        if isinstance(res, dict) and res.get("ok"):
            b["name"] = "@" + str((res.get("result") or {}).get("username", f"bot{b['no']}"))
            print(f"🤖 OTP group relay bot {b['no']}: {b['name']} ✅")
        else:
            b["down_until"] = time.time() + 300
            desc = (res or {}).get("description", "no answer") if isinstance(res, dict) else "no answer"
            print(f"❌ OTP group relay bot {b['no']}: token not accepted ({_mask_token(desc)}) - "
                  f"check OTP_BOT_TOKEN_{b['no']} in .env")

def _try_deliver_group_card(chat_id_candidates, variants, kb, base=None):
    """PNV26 item 13: one full delivery attempt (every address candidate x
    every text-format variant x retries) using ONE specific bot (base=None
    means the main bot). Extracted unchanged from send_otp_group()'s original
    single-bot loop so the exact same retry/variant/fallback behavior applies
    no matter which bot is sending. Returns (delivered, last_description,
    skip_rest) - skip_rest means this address itself looks broken
    (not-found/kicked/deleted), not that the bot is at fault."""
    delivered = False
    last_desc = ""
    skip_rest = False
    for _addr in chat_id_candidates:
        if skip_rest:
            break
        chat_id = _addr
        for _pm, _body in variants:
            for attempt in range(3):
                try:
                    if _pm is None:
                        res = send_message(
                            chat_id, _body,
                            reply_markup={"inline_keyboard": kb} if kb else None,
                            parse_mode=None, base=base,
                        )
                    else:
                        res = send_message(
                            chat_id, _body,
                            reply_markup={"inline_keyboard": kb} if kb else None,
                            base=base,
                        )
                except Exception:
                    res = None
                if isinstance(res, dict) and res.get("ok"):
                    delivered = True
                    break
                _d = str((res or {}).get("description", "")) if isinstance(res, dict) else ""
                last_desc = _d or last_desc
                if re.search(r"chat not found|not a member|kicked|Forbidden|invalid.*username|"
                             r"chat id is invalid|GROUP-chat|MIGRATED|READ_ONLY|deleted", _d, re.I):
                    skip_rest = True
                    break
                if re.search(r"ENTITY|entities|parse|syntax|unsupported|too long|tooooo long|"
                             r"BLOCKQUOTE|quote|tag", _d, re.I):
                    break  # deterministic: try the plainer card instead of hammering
                if not _d:
                    break
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
            if delivered or skip_rest:
                break
        if delivered:
            break
    return delivered, last_desc, skip_rest

def send_otp_group(num, otp, raw_msg, panel_name=None, cli=None):
    """One source of truth for the group card - panels, Nexa, listener AND the test simulation."""
    global recent_traffic
    try:
        text, app_name = format_otp_group(num, otp, raw_msg, panel_name, cli=cli)
        msg = render_body_text(text)
    except Exception:
        # Never lose an OTP only because a custom card/emoji setting is
        # malformed. Use a small safe fallback card instead.
        app_name = "Unknown"
        _otp_line = f"<code>{html.escape(str(otp))}</code>" if otp else "N/A (no code found)"
        msg = render_body_text(
            f"🔐 <b>OTP RECEIVED</b>\n"
            f"📱 <b>NUMBER:</b> <code>{html.escape(str(num))}</code>\n"
            f"🔢 <b>OTP:</b> {_otp_line}\n"
            f"🏷 <b>SERVICE:</b> {html.escape(app_name)}\n\n"
            f"<blockquote>{html.escape(str(raw_msg or '').strip())}</blockquote>"
        )
    current_time = time.time()
    _dn = f"+{num}" if not str(num).startswith("+") else str(num)
    _iso = get_country_from_num(_dn)[1]
    _flag = get_flag_and_code(str(num))[0]
    recent_traffic = [t for t in recent_traffic if current_time - t.get("time", 0) <= 3600]
    recent_traffic.append({"service": app_name, "iso": _iso, "flag": _flag, "number": str(num), "time": current_time})
    sent = 0
    # Formatted card first; if Telegram rejects the markup (custom-emoji entity,
    # unsupported tag) the same text without any formatting is tried as well.
    # bot_settings["group_card_plain"] = True sends the plain card directly.
    _plain = plain_otp_group_text(msg)
    variants, _seen_body = [], set()

    def _add_variant(_pm, _body):
        if _body and _body not in _seen_body:
            _seen_body.add(_body)
            variants.append((_pm, _body))

    if bot_settings.get("group_card_plain"):
        _add_variant("", _plain or msg)
    else:
        _add_variant("", msg)
        _add_variant("", _plain)
    _add_variant(None, _plain)
    # Every configured forward group gets the card (duplicates are merged by the normaliser).
    _card_kb = _group_card_keyboard(num, otp, app_name)
    fw_groups_list = _normalize_otp_forward_groups()
    for fw in fw_groups_list:
        try:
            # Primary address, then the alternate one (@username <-> -100... id):
            # "chat not found" on the username still delivers on the numeric id
            # (and the other way round when a group was migrated or renamed).
            chat_id_candidates = [fw["chat_id"]]
            _alt = str(fw.get("chat_id_alt", "") or "").strip()
            if _alt and _alt != fw["chat_id"]:
                chat_id_candidates.append(_alt)
            kb = _card_kb
            # PNV26 item 13: the main bot no longer sends this card itself -
            # try the OTP-group relay bots in round-robin first (each one a
            # full address/variant/retry attempt via _try_deliver_group_card),
            # skipping any bot already marked down. Only if every relay bot
            # fails (or none are configured) does the main bot send it, as a
            # last-resort backup.
            delivered = False
            _last_desc = ""
            _skip_rest = False
            _tried_bot_nos = set()
            if GROUP_BOTS:
                for _ in range(len(GROUP_BOTS)):
                    _gb = _pick_group_sender()
                    if _gb is None or _gb["no"] in _tried_bot_nos:
                        break
                    _tried_bot_nos.add(_gb["no"])
                    delivered, _last_desc, _skip_rest = _try_deliver_group_card(
                        chat_id_candidates, variants, kb, base=_gb["base"]
                    )
                    if delivered:
                        break
                    _mark_group_bot_down(_gb, _last_desc)
            if not delivered:
                if GROUP_BOTS:
                    _note_main_backup()
                delivered, _last_desc, _skip_rest = _try_deliver_group_card(
                    chat_id_candidates, variants, kb, base=None
                )
            if delivered:
                sent += 1
        except Exception:
            # One malformed group/button must not stop delivery to the
            # remaining OTP forward groups. No failure text is sent or
            # printed to users/admins.
            continue
    if not fw_groups_list:
        # Not an error to the user, but the admin must be able to see WHY the
        # group stayed empty (bad/unset forward chat_id) instead of guessing.
        print(f"{chr(0x26a0)}{chr(0xfe0f)} OTP {num} / {otp}: no usable OTP forward group configured "
              f"(Admin Panel -> System -> OTP Group -> Set OTP Forward Group; use -100... id or @name)")
    elif not sent:
        _fmt_err = bool(_last_desc) and bool(re.search(r"ENTITY|entities|can't parse|syntax|unsupported|tag",
                                                        _last_desc, re.I))
        if _fmt_err:
            _hint = (" | fix = Popular Control -> Group Card Icons: the id must sit on a "
                     "real single emoji (GROUP_NUMBER_MID_EMOJI_ID too) "
                     "or set group_card_plain = True")
        else:
            _hint = " | fix = add the bot to that group as admin with Send Messages rights"
        print(f"{chr(0x274c)} OTP card NOT delivered to {len(fw_groups_list)} group(s) "
              f"[{', '.join(str(f.get('chat_id')) for f in fw_groups_list)}]"
              + (f": {_last_desc[:120]}" if _last_desc else "")
              + _hint
              + (" | a plain-text card was tried as well, so the text is not the problem"
                 if len(variants) > 1 and _fmt_err else ""))
    try:
        save_local_db()
    except Exception:
        pass
    return sent

def _country_display(num_or_iso, iso):
    """(flag_html, Country Name) - premium flags first, then COUNTRY_DB."""
    clean = str(num_or_iso).replace("+", "").replace(" ", "")
    for code, data in bot_settings.get("premium_flags", {}).items():
        if clean.startswith(code):
            name = data.get("name", data.get("iso", "Unknown"))
            eid = data.get("id")
            ch = data.get("char", chr(0x1F30D))
            flag = f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>' if (eid and _premium_on()) else ch
            return flag, name
    if iso and iso != "XX":
        for dc, info in COUNTRY_DB.items():
            if info["iso"] == iso:
                return get_flag_emoji(iso), info["name"]
    return chr(0x1F30D), "Unknown"

def mask_popular(num):
    """First 3 digits + POPULAR + last 4 digits."""
    clean = re.sub(r"\D", "", str(num))
    if len(clean) <= 7:
        return clean
    return f"{clean[:3]}POPULAR{clean[-4:]}"


def get_flag_emoji(iso2):
    """2-letter ISO code থেকে standard flag emoji তৈরি করুন"""
    try:
        return ''.join(chr(0x1F1E6 + ord(c) - ord('A')) for c in str(iso2).upper()[:2])
    except:
        return "🌍"

def _find_dial_code(clean_num):
    """নম্বর থেকে dial code বের করুন। Premium flags আগে, তারপর COUNTRY_DB।"""
    sorted_prem = sorted(bot_settings.get("premium_flags", {}).keys(), key=len, reverse=True)
    for code in sorted_prem:
        if clean_num.startswith(code):
            return code, "premium"
    sorted_db = sorted(COUNTRY_DB.keys(), key=len, reverse=True)
    for code in sorted_db:
        if clean_num.startswith(code):
            return code, "db"
    return "", "none"

def get_country_from_num(num):
    """নম্বর থেকে (flag_html, iso, dial_code) বের করুন"""
    clean = num.replace("+", "").replace(" ", "")
    dial_code, src = _find_dial_code(clean)
    if src == "premium":
        data = bot_settings["premium_flags"][dial_code]
        flag_char = data["char"]
        iso = data.get("iso", "XX")
        eid = data.get("id")
        flag_html = f'<tg-emoji emoji-id="{eid}">{flag_char}</tg-emoji>' if (eid and _premium_on()) else flag_char
        return flag_html, iso, dial_code
    if src == "db":
        info = COUNTRY_DB[dial_code]
        iso = info["iso"]
        flag_char = get_flag_emoji(iso)
        return flag_char, iso, dial_code
    return "🌍", "XX", ""

def mask_smart(num):
    """Country code + xxxxx + last 4 digit স্টাইলে mask করুন। যেমন: 224xxxxx0280"""
    clean = num.replace("+", "").replace(" ", "")
    dial_code, _ = _find_dial_code(clean)
    rest = clean[len(dial_code):]
    if len(rest) > 4:
        middle_len = len(rest) - 4
        last4 = rest[-4:]
        return f"{dial_code}{'x' * middle_len}{last4}"
    return f"{dial_code}{rest}" if dial_code else clean

_MATH_BOLD_CACHE = {}

def math_bold(text):
    """ASCII letters -> MATHEMATICAL BOLD ITALIC (resolved by unicodedata NAME, never by codepoint guess).
    Digits/spaces/emoji are left untouched, so numbers stay selectable and copyable."""
    tbl = _MATH_BOLD_CACHE
    if not tbl:
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL BOLD ITALIC CAPITAL " + c)
            except KeyError:
                tbl[c] = c
        for c in "abcdefghijklmnopqrstuvwxyz":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL BOLD ITALIC SMALL " + c.upper())
            except KeyError:
                tbl[c] = c
        _MATH_BOLD_CACHE.update(tbl)
    return "".join(_MATH_BOLD_CACHE.get(ch, ch) for ch in str(text))

def math_bold_plain(text):
    """ASCII letters -> MATHEMATICAL BOLD (capital + small), resolved by unicodedata NAME - never by a
    codepoint guess. Digits, spaces, flags, emoji pass through untouched so numbers stay selectable.
    Used only for the labels of the admin inbox OTP card (NUMBER / OTP); no <code> used for styling."""
    tbl = _MATH_BOLD_CACHE.get("plain")
    if not tbl:
        tbl = {}
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL BOLD CAPITAL " + c)
            except KeyError:
                tbl[c] = c
        for c in "abcdefghijklmnopqrstuvwxyz":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL BOLD SMALL " + c.upper())
            except KeyError:
                tbl[c] = c
        _MATH_BOLD_CACHE["plain"] = tbl
    return "".join(tbl.get(ch, ch) for ch in str(text))

_MATH_SANS_BOLD_CACHE = {}

def math_sans_bold(text):
    """PNV05: ASCII letters -> MATHEMATICAL SANS-SERIF BOLD (the classic
    bold font look: 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘𝗥). Digits/spaces/emoji pass through."""
    tbl = _MATH_SANS_BOLD_CACHE
    if not tbl:
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL SANS-SERIF BOLD CAPITAL " + c)
            except KeyError:
                tbl[c] = c
        for c in "abcdefghijklmnopqrstuvwxyz":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL SANS-SERIF BOLD SMALL " + c.upper())
            except KeyError:
                tbl[c] = c
        _MATH_SANS_BOLD_CACHE.update(tbl)
    return "".join(tbl.get(ch, ch) for ch in str(text))

_MATH_SANS_BI_CACHE = {}

def math_sans_bold_italic(text):
    """Header font: MATHEMATICAL SANS-SERIF BOLD ITALIC letters (the 𝙁𝙖𝙘𝙚-𝘽𝙤𝙤𝙠 look).
    Resolved by unicodedata NAME. Digits, spaces, punctuation, emoji and flags pass through."""
    tbl = _MATH_SANS_BI_CACHE
    if not tbl:
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL SANS-SERIF BOLD ITALIC CAPITAL " + c)
            except KeyError:
                tbl[c] = c
        for c in "abcdefghijklmnopqrstuvwxyz":
            try:
                tbl[c] = unicodedata.lookup("MATHEMATICAL SANS-SERIF BOLD ITALIC SMALL " + c.upper())
            except KeyError:
                tbl[c] = c
    return "".join(tbl.get(ch, ch) for ch in str(text))

def _service_icon_id(prem_html, default="4987757216040747796"):
    """Service premium-emoji id (from the <tg-emoji> tag) for the OTP copy button icon."""
    m = re.search(r'emoji-id="(\d+)"', str(prem_html or ""))
    return m.group(1) if m else default

def _otp_btn_icon(prem_html, service=None, num=None, default="4987757216040747796"):
    """Icon id for the service on the OTP copy button - never silently blank.

    Order: 1) id inside the service's <tg-emoji> tag, 2) the service's
    registered premium emoji looked up by name, 3) the premium emoji of the
    service this number was UPLOADED under, 4) the generic default."""
    m = re.search(r'emoji-id="(\d+)"', str(prem_html or ""))
    if m:
        return m.group(1)
    for cand in (service, _assigned_service_for_number(num) if num else None):
        if cand:
            eid = get_service_icon_id(cand, default_id=None)
            if eid:
                return eid
    return default


def _country_name_from_num(num):
    clean = str(num).replace("+", "").replace(" ", "")
    dial_code, src = _find_dial_code(clean)
    try:
        if src == "premium":
            return str(bot_settings["premium_flags"][dial_code].get("name") or "").strip()
        if src == "db":
            return str(COUNTRY_DB[dial_code].get("name") or "").strip()
    except Exception:
        pass
    return ""


def format_otp_display(num, app_full_name, lang, masked=True, prem_html=None, otp="", raw_msg=None, reward=0, user_id=None):
    """User-inbox OTP card (new layout).

    Line 1: service premium emoji + service name + middle dot + flag + country name
    Line 2: phone emoji + number (monospace)
    Line 3: money-bag emoji + Added: reward   (only when a reward was credited)
    Line 4: card emoji + Total Balance: current balance
    The OTP itself + service emoji stay on the copy button below the message."""
    flag_html, iso, dial_code = get_country_from_num(num)
    number_str = mask_smart(num) if masked else "+" + num.replace("+", "").replace(" ", "").replace("-", "")
    cname = html.escape(_country_name_from_num(num))
    NL = chr(10)
    svc_name = html.escape(str(app_full_name or "").strip())
    prem_on = _premium_on()
    svc_icon = (str(prem_html).strip() if prem_html else "")

    head = ""
    if svc_icon:
        head += svc_icon + " "
    if svc_name:
        head += f"<b>{svc_name}</b>"
    country_part = f"{flag_html} " + (f"<b>{cname}</b>" if cname else "")
    country_part = country_part.strip()
    if head and country_part:
        line1 = head + " \u00B7 " + country_part
    else:
        line1 = head or country_part

    phone = '<tg-emoji emoji-id="5947265786279104211">\U0001F4DE</tg-emoji>' if prem_on else "\U0001F4DE"
    coin = '<tg-emoji emoji-id="6059737433434496574">\U0001F4B0</tg-emoji>' if prem_on else "\U0001F4B0"
    card = '<tg-emoji emoji-id="6143176592022576839">\U0001F4B3</tg-emoji>' if prem_on else "\U0001F4B3"
    line2 = f"{phone} <code>{number_str}</code>"

    lines = [line1, line2]
    try:
        r = float(reward or 0)
    except (TypeError, ValueError):
        r = 0
    if r > 0:
        lines.append(f"{coin} Added: <b>\u09F3{r:.2f}</b>")

    if user_id is not None:
        try:
            bal = float(_get_local_user(user_id).get("balance", 0) or 0)
            lines.append(f"{card} <b>Total Balance: \u09F3{bal:.2f}</b>")
        except Exception:
            pass
    return NL.join(x for x in lines if x)


def detect_language(text):
    if not text: return "#EN"
    text_str = str(text)

    # 1. Accurate alphabet detection using Unicode Block (100% Accurate for scripts)
    if any('\u0600' <= c <= '\u06ff' for c in text_str): return "#AR" # Arabic / Persian / Urdu
    if any('\u0980' <= c <= '\u09ff' for c in text_str): return "#BN" # Bengali
    if any('\u0900' <= c <= '\u097f' for c in text_str): return "#HI" # Hindi / Marathi / Nepali
    if any('\u0a00' <= c <= '\u0a7f' for c in text_str): return "#PA" # Punjabi (Gurmukhi)
    if any('\u0a80' <= c <= '\u0aff' for c in text_str): return "#GU" # Gujarati
    if any('\u0b00' <= c <= '\u0b7f' for c in text_str): return "#OR" # Odia
    if any('\u0b80' <= c <= '\u0bff' for c in text_str): return "#TA" # Tamil
    if any('\u0c00' <= c <= '\u0c7f' for c in text_str): return "#TE" # Telugu
    if any('\u0c80' <= c <= '\u0cff' for c in text_str): return "#KN" # Kannada
    if any('\u0d00' <= c <= '\u0d7f' for c in text_str): return "#ML" # Malayalam
    if any('\u0d80' <= c <= '\u0dff' for c in text_str): return "#SI" # Sinhala
    if any('\u0e00' <= c <= '\u0e7f' for c in text_str): return "#TH" # Thai
    if any('\u0e80' <= c <= '\u0eff' for c in text_str): return "#LO" # Lao
    if any('\u0f00' <= c <= '\u0fff' for c in text_str): return "#BO" # Tibetan
    if any('\u1000' <= c <= '\u109f' for c in text_str): return "#MY" # Burmese (Myanmar)
    if any('\u1200' <= c <= '\u137f' for c in text_str): return "#AM" # Amharic (Ethiopic)
    if any('\u1780' <= c <= '\u17ff' for c in text_str): return "#KM" # Khmer
    if any('\u10a0' <= c <= '\u10ff' for c in text_str): return "#KA" # Georgian
    if any('\u0530' <= c <= '\u058f' for c in text_str): return "#HY" # Armenian
    if any('\u0590' <= c <= '\u05ff' for c in text_str): return "#HE" # Hebrew
    if any('\u0370' <= c <= '\u03ff' for c in text_str): return "#EL" # Greek
    if any('\u0400' <= c <= '\u04ff' for c in text_str): return "#RU" # Russian / Ukrainian (Cyrillic)
    if any('\u4e00' <= c <= '\u9fff' for c in text_str): return "#ZH" # Chinese
    if any('\u3040' <= c <= '\u309f' or '\u30a0' <= c <= '\u30ff' for c in text_str): return "#JA" # Japanese
    if any('\uac00' <= c <= '\ud7af' for c in text_str): return "#KO" # Korean

    # 2. Language detection using OTP Keywords (Latin script languages)
    text_lower = text_str.lower()
    
    # Asian / Pacific
    if any(w in text_lower for w in ["kode verifikasi", "jangan bagikan", "rahasia"]): return "#ID" # Indonesian
    if any(w in text_lower for w in ["kod pengesahan", "jangan kongsi"]): return "#MS" # Malay
    if any(w in text_lower for w in ["mã của bạn", "không chia sẻ", "mã xác minh"]): return "#VN" # Vietnamese
    if any(w in text_lower for w in ["ang iyong code", "huwag ibahagi"]): return "#TL" # Tagalog / Filipino
    
    # European / Americas
    if any(w in text_lower for w in ["código", "tu código", "verificación", "no compartas"]): return "#ES" # Spanish
    if any(w in text_lower for w in ["seu código", "código de verificação", "não compartilhe"]): return "#PT" # Portuguese
    if any(w in text_lower for w in ["code secret", "ne partagez pas", "votre code"]): return "#FR" # French
    if any(w in text_lower for w in ["dein code", "bestätigungscode", "nicht teilen"]): return "#DE" # German
    if any(w in text_lower for w in ["il tuo codice", "codice di verifica", "non condividere"]): return "#IT" # Italian
    if any(w in text_lower for w in ["twój kod", "nie udostępniaj", "kod weryfikacyjny"]): return "#PL" # Polish
    if any(w in text_lower for w in ["doğrulama kodu", "paylaşmayın", "onay kodu"]): return "#TR" # Turkish
    if any(w in text_lower for w in ["jouw code", "verificatiecode", "niet delen"]): return "#NL" # Dutch
    if any(w in text_lower for w in ["din kod", "verifieringskod", "dela inte"]): return "#SV" # Swedish
    if any(w in text_lower for w in ["bekræftelseskode", "del ikke"]): return "#DA" # Danish
    if any(w in text_lower for w in ["bekreftelseskode", "ikke del"]): return "#NO" # Norwegian
    if any(w in text_lower for w in ["vahvistuskoodi", "älä jaa"]): return "#FI" # Finnish
    if any(w in text_lower for w in ["váš kód", "ověřovací kód", "nesdílejte"]): return "#CS" # Czech
    if any(w in text_lower for w in ["overovací kód", "nezdieľajte"]): return "#SK" # Slovak
    if any(w in text_lower for w in ["ellenőrző kód", "ne oszd meg"]): return "#HU" # Hungarian
    if any(w in text_lower for w in ["codul tău", "codul de verificare", "nu partaja"]): return "#RO" # Romanian
    if any(w in text_lower for w in ["kontrolni kod", "kod za potvrdu", "ne delite"]): return "#HR" # Croatian/Serbian
    if any(w in text_lower for w in ["код за потвърждение", "не споделяйте"]): return "#BG" # Bulgarian
    if any(w in text_lower for w in ["ваш код", "код підтвердження"]): return "#UK" # Ukrainian
    
    # African
    if any(w in text_lower for w in ["msimbo wako", "usishiriki"]): return "#SW" # Swahili
    if any(w in text_lower for w in ["verifikasiekode", "moenie deel nie"]): return "#AF" # Afrikaans
    
    # 3. Default if none of the above matches
    return "#EN"

def parse_chat_id(text):
    text = str(text or "").strip()
    if not text:
        return ""
    if text.startswith("-100") or (text.startswith("-") and text[1:].isdigit()):
        return text
    # Telegram returns supergroup/channel IDs as -100<id>. Admins often
    # paste only the positive numeric portion into the settings panel.
    if text.isdigit() and len(text) >= 7:
        return "-100" + text
    # https://t.me/c/1234567890 -> -1001234567890 (private group "copy link" format)
    m = re.search(r"t\.me/c/(\d{5,})", text)
    if m:
        return "-100" + m.group(1)
    m = re.search(r"t\.me/\+?(\d{5,})(?:[/?#]|$)", text)
    if m:
        return "-100" + m.group(1)
    if "t.me/" in text:
        username = text.split("t.me/", 1)[1].split("?", 1)[0].split("#", 1)[0].strip("/")
        # /+invite/ and /joinchat/ links are NOT chat ids - never turn them into
        # a bogus "@t.me/+XYZ" username, that only produces "chat not found".
        if username.startswith("+") or username.startswith("joinchat"):
            return ""
        if username:
            return "@" + username.lstrip("@")
    if text.startswith("@"):
        return text if len(text) > 1 else ""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", text):
        return "@" + text
    # Unknown shape: an empty result makes the config visibly unusable instead of
    # silently posting to a @garbage address that Telegram rejects.
    return ""

def is_admin(user_id):
    return user_id in bot_settings["admins"] or user_id == OWNER_ID

def is_payment_admin(user_id):
    """PNV22 item 2: independent of is_admin() - a payment admin does not
    have to also be a general bot admin, and a general admin is NOT
    automatically a payment admin. If no payment admins are configured yet,
    only the Owner can process withdrawals (never "any admin")."""
    pay_admins = bot_settings.get("payment_admins") or []
    if pay_admins:
        return user_id in pay_admins
    return user_id == OWNER_ID

def _get_fj_chat_id(entry):
    if isinstance(entry, dict):
        return entry.get("chat_id", "")
    return entry

def _get_fj_info(entry):
    if isinstance(entry, dict):
        return entry
    return {"chat_id": entry, "type": "channel", "title": str(entry), "invite_link": "", "is_private": False}

def auto_detect_chat(chat_id_raw):
    res = api_call("getChat", {"chat_id": chat_id_raw})
    if not res.get("ok"):
        return None
    chat = res["result"]
    chat_type = chat.get("type", "")
    title = chat.get("title", str(chat_id_raw))
    username = chat.get("username", "")
    is_private = not bool(username)
    if chat_type in ["supergroup", "group"]:
        detected_type = "group"
    else:
        detected_type = "channel"
    invite_link = ""
    if is_private:
        link_res = api_call("exportChatInviteLink", {"chat_id": chat_id_raw})
        if link_res.get("ok"):
            invite_link = link_res["result"]
    else:
        invite_link = f"https://t.me/{username}"
    return {
        "chat_id": str(chat.get("id", chat_id_raw)),
        "type": detected_type,
        "title": title,
        "invite_link": invite_link,
        "is_private": is_private
    }

def check_force_join(user_id):
    if not bot_settings["fj_on"] or not bot_settings["fj_channels"]: return True
    if is_admin(user_id): return True
    # Owner spec: force-join is checked ONLY until the user passes once.
    # After the first successful bypass ("Check Joined") it is NEVER checked
    # again - stored in the user document (fj_ok), so it survives restarts.
    # This removes the getChatMember Telegram calls that ran on EVERY click.
    u_data = _get_local_user(user_id)
    if u_data.get("fj_ok"):
        return True
    for entry in bot_settings["fj_channels"]:
        ch = _get_fj_chat_id(entry)
        res = api_call("getChatMember", {"chat_id": ch, "user_id": user_id})
        if not res.get("ok"):
            # API error হলে (bot not admin বা অন্য কারণ) — skip করুন, block করবেন না
            continue
        status = res["result"].get("status", "left")
        if status in ["left", "kicked"]:
            return False
    _update_local_user(user_id, {"fj_ok": True})
    return True

def send_force_join_msg(chat_id):
    kb = []
    for entry in bot_settings["fj_channels"]:
        info = _get_fj_info(entry)
        ch_type = info.get("type", "channel")
        title = info.get("title", "")
        invite_link = info.get("invite_link", "")
        ch_id = info.get("chat_id", "")
        if invite_link:
            url = invite_link
        elif str(ch_id).startswith("@"):
            url = f"https://t.me/{ch_id.replace('@', '')}"
        else:
            url = f"https://t.me/{ch_id}"
        type_label = "Channel" if ch_type == "channel" else "Group"
        btn_text = f"Join {type_label}: {title}" if title else f"Join {type_label}"
        kb.append([{"text": btn_text, "icon_custom_emoji_id": "5789428375261023681", "url": url}])
    kb.append([{"text": "Check Joined", "icon_custom_emoji_id": "5352694861990501856", "callback_data": "check_fj"}])
    send_message(chat_id, render_body_text(f"{PEM['warn']} <b>Please join our channels/groups to use the bot!</b>"), reply_markup={"inline_keyboard": kb})

def is_user_banned(user_id):
    if is_admin(user_id): return False
    if user_id in user_banned_cache and time.time() - user_banned_cache[user_id]['time'] < 60:
        return user_banned_cache[user_id]['banned']
    local_u = _get_local_user(user_id)
    banned = local_u.get("banned", False)
    user_banned_cache[user_id] = {'banned': banned, 'time': time.time()}
    return banned

# ==========================================
# Captcha Auto Login & Parsing Core
# ==========================================
def extract_otp_code(text):
    clean_text = re.sub(r'[\u200B-\u200D\uFEFF]', '', str(text))
    # PNV25 item 1: normalize non-breaking/odd unicode spaces and strip a
    # leading run of stray symbol characters some panels prepend (e.g. "% ",
    # "* ", "- ") before the actual SMS text - harmless no-op on normal text,
    # cheap extra safety against future "code not found" edge cases.
    clean_text = clean_text.replace('\xa0', ' ').replace('\u2007', ' ').replace('\u202f', ' ')
    clean_text = re.sub(r'^[\s%*#>~\-]+', '', clean_text)

    # 0. Reject raw telecom/SS7 protocol junk (e.g. "REG-RESP?v=5;r=749792562;...")
    # that some panels' CDR feeds mix in alongside real SMS. These carry
    # control characters (ESC/ACK/ENQ/etc. - never present in a genuine SMS)
    # and their embedded digit runs (request ids, session ids...) were being
    # misread as "OTP codes" by rule 4 below - verified live against UnixSMS
    # CDR data, where a message starting with \x06\x05\x04\x15 produced a
    # fake "9293276" OTP pulled out of a hex-looking id string. A real OTP
    # SMS is human-readable text, so bail out before any digit extraction.
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', clean_text):
        return None

    # 1. Multi-part OTPs (e.g. 123-456 or 809-761)

    multi_part = re.search(r'(\d{3}[-\s]+\d{3})|(\d{2}[-\s]+\d{2}[-\s]+\d{2})', clean_text)
    if multi_part:
        # Keep hyphen (-) if present, but remove spaces and join together
        return multi_part.group(0).replace(" ", "")

    # 2. Keyword-based extraction
    otp_keywords = ['code', 'is', 'otp', 'pin', 'verification', 'auth', 'رمز', 'your code']
    keywords_pattern = '|'.join(otp_keywords)
    keyword_match = re.search(rf'(?:{keywords_pattern})\s*(?:is|:|-|=)?\s*([a-z0-9]{{4,10}})', clean_text, re.I)
    if keyword_match and keyword_match.group(1).isdigit():
        return keyword_match.group(1)
        
    keyword_match_rev = re.search(rf'([a-z0-9]{{4,10}})\s*(?:is your|is the|code)', clean_text, re.I)
    if keyword_match_rev and keyword_match_rev.group(1).isdigit():
        return keyword_match_rev.group(1)

    # 3. Google OTP
    g_match = re.search(r'G-(\d{6})', clean_text, re.IGNORECASE)
    if g_match: return g_match.group(1)

    # 4. Digit sequences fallback
    digit_matches = re.findall(r'(?<!\d)\d{4,8}(?!\d)', clean_text)
    if digit_matches: return digit_matches[0]

    return None

def _log_otp_extract_miss(source, msg_text):
    """PNV25 item 1: whenever a real-looking message (not just junk/empty)
    reaches delivery with no extractable code, log the exact raw text and
    which ingestion path it came from. This turns "sometimes the bot can't
    detect the OTP" from a guessing game into something we can grep the logs
    for and root-cause on the next occurrence, instead of re-testing the
    regex blind against a screenshot."""
    try:
        txt = str(msg_text or "").strip()
        if len(txt) > 4:
            print(f"⚠️ OTP not detected [{source}]: {txt[:200]!r}")
    except Exception:
        pass

def parse_panel_response(response_text, p_config=None):
    results = []
    p_type = p_config.get("type", "API Panel") if p_config else "API Panel"
    
    n_col_name = p_config.get("num_col_name", "number").lower() if p_config else "number"
    m_col_name = p_config.get("msg_col_name", "message").lower() if p_config else "message"
    n_idx = _safe_column_index(p_config.get("num_col_idx") if p_config else None, 1)
    m_idx = _safe_column_index(p_config.get("msg_col_idx") if p_config else None, 2)

    if p_type == "GSP Panel":
        return _gsp_items(response_text, p_config or {})

    if p_type == "Auto Captcha Panel":
        try:
            soup = BeautifulSoup(response_text, 'html.parser')
            tables = soup.find_all('table')
            
            for table in tables:
                rows = table.find_all('tr')
                if not rows: continue
                
                # 🌟 Option 1 + Smart HTML Detection: Find correct position using column name and user-given serial
                final_n_idx = n_idx
                final_m_idx = m_idx
                
                # Check first row (Header) and match actual column serial
                header_cells = rows[0].find_all(['th', 'td'])
                for i, cell in enumerate(header_cells):
                    c_text = cell.get_text(strip=True).lower()
                    if n_col_name in c_text: final_n_idx = i
                    if m_col_name in c_text: final_m_idx = i

                for row in rows:
                    cols = row.find_all(['td', 'th'])
                    
                    # Will not take data from header rows (where all th exist)
                    if all(c.name == 'th' for c in cols): continue
                    
                    if len(cols) > max(final_n_idx, final_m_idx):
                        # Extract text from HTML table
                        num_text = cols[final_n_idx].get_text(separator=" ", strip=True)
                        msg_text = cols[final_m_idx].get_text(separator=" ", strip=True)
                        
                        clean_num = re.sub(r'\D', '', num_text)
                        
                        # Ensure number is actually 5-18 digits (to avoid random text)
                        if clean_num and 5 <= len(clean_num) <= 18:
                            # PNV23: "send even with no code" - otp may now be "".
                            otp = extract_otp_code(msg_text) or ""
                            if not otp:
                                _log_otp_extract_miss("auto_captcha_html", msg_text)
                            if len(msg_text) > 4:
                                results.append({"number": clean_num, "message": msg_text, "otp": otp})
        except Exception as e:
            print(f"⚠️ Panel HTML parse error: {e}")
    else:
        try:
            data = json.loads(response_text)
            temp_results = []
            
            def process_item(item):
                pot_nums_list = []
                pot_msg = None
                pot_msg_has_code = False
                pot_cli = None
                values = []
                
                if isinstance(item, dict):
                    # 1. First try searching by known JSON Key (e.g.: num, phone, sms)
                    lower_keys = {str(k).lower(): v for k, v in item.items()}
                    for k in ["number", "num", "phone", "msisdn", "sender", "to", "destination"]:
                        if k in lower_keys:
                            clean_val = re.sub(r'\D', '', str(lower_keys[k]))
                            if 5 <= len(clean_val) <= 18:
                                if clean_val not in pot_nums_list: pot_nums_list.append(clean_val)
                    # PNV24 item 3/4: remember whether the named-key message
                    # already has a real, extractable code - once true, the
                    # blind-scan step below must never replace it (see note
                    # there). Before this, a reliable "message"/"sms"/
                    # "content" field that DID contain the real OTP could get
                    # clobbered by some unrelated, merely-longer field in the
                    # same row (an id/token/timestamp that happened to also
                    # match the loose digit-run fallback in extract_otp_code),
                    # which silently turned a perfectly good OTP message into
                    # a "no code found" one.
                    for k in ["message", "msg", "sms", "content", "text", "body"]:
                        if k in lower_keys:
                            val = str(lower_keys[k])
                            if len(val) > 4:
                                pot_msg = val
                                pot_msg_has_code = bool(extract_otp_code(val))
                                break
                    # PNV22 item 7: the panel's own CLI/sender-name field (e.g. Nexor's
                    # "cli") names the service directly - captured here so
                    # format_otp_group() can prefer it over text detection.
                    for k in ["cli", "cli_name", "sender_id", "senderid", "app_name", "app", "service"]:
                        if k in lower_keys and str(lower_keys[k]).strip():
                            pot_cli = str(lower_keys[k]).strip()
                            break
                    values = list(item.values())
                elif isinstance(item, list):
                    values = item

                # 2. If not found by Key, then Smart Blind Scan (check all values)
                pot_msg_no_code = None  # PNV23: best text-like fallback when NO value has a recognizable code
                for v in values:
                    if isinstance(v, (dict, list)) or v is None: continue
                    v_str = str(v).strip()
                    
                    # Number Detection: 7 to 18 digits
                    clean_v = re.sub(r'\D', '', v_str)
                    if 7 <= len(clean_v) <= 18 and not re.search(r'[a-zA-Z]', v_str):
                        # Logic to skip Date/Time/IP
                        if not re.search(r'\d{4}[-/]\d{2}[-/]\d{2}', v_str) and not re.search(r'\d{2}:\d{2}:\d{2}', v_str) and "." not in v_str:
                            if clean_v not in pot_nums_list:
                                pot_nums_list.append(clean_v)
                    
                    # Message Detection: more than 5 characters and not just numbers
                    if len(v_str) > 4 and not v_str.isdigit():
                        if extract_otp_code(v_str):
                            # PNV24 item 3/4: once pot_msg already has a real
                            # code (whether from the trusted named-key lookup
                            # above, or from an earlier value in this very
                            # loop), it must never be replaced just because
                            # some other field is merely longer - that
                            # "longest wins" compare across UNRELATED fields
                            # (ids/tokens/timestamps that loosely matched the
                            # digit-run fallback) was overwriting perfectly
                            # good SMS text with junk and made real OTPs show
                            # up as "no code found".
                            if not pot_msg_has_code and (pot_msg is None or len(v_str) > len(pot_msg)):
                                pot_msg = v_str
                                pot_msg_has_code = True
                        # PNV23: "send even with no code" - remember the longest
                        # text-like value anyway, used only if NOTHING in this
                        # row ever had a recognizable code.
                        elif pot_msg_no_code is None or len(v_str) > len(pot_msg_no_code):
                            pot_msg_no_code = v_str
                if pot_msg is None and pot_msg_no_code is not None:
                    pot_msg = pot_msg_no_code
                                
                # 🌟 3. Multiple Numbers Logic (User Priority > Second Number > First Number)
                pot_num = None
                if pot_nums_list:
                    matched_user_num = None
                    for n in pot_nums_list:
                        # Check if this number exists in user assigned number list
                        if n in nexa_assigned_numbers or any(n in str(key) for key in nexa_assigned_numbers.keys()):
                            matched_user_num = n
                            break
                    
                    if matched_user_num:
                        pot_num = matched_user_num
                    elif len(pot_nums_list) >= 2:
                        pot_num = pot_nums_list[1] # If not with user, directly take the second number
                    else:
                        pot_num = pot_nums_list[0]
                            
                if pot_num and pot_msg:
                    # PNV23: "send even with no code" - otp may now be "".
                    otp = extract_otp_code(pot_msg) or ""
                    if not otp:
                        _log_otp_extract_miss("generic_json_process_item", pot_msg)
                    temp_results.append({"number": pot_num, "message": pot_msg, "otp": otp, "cli": pot_cli or ""})
                elif isinstance(item, dict):
                    # PNV24 item 4: a row that produced neither a usable
                    # number nor a usable message is silently skipped -
                    # that's a real gap ("this panel OTP never reached the
                    # inbox"). Log just enough of the raw row to diagnose it
                    # later without spamming - this does not change behavior.
                    try:
                        print(f"⚠️ process_item: dropped row (no num/msg match) keys={list(item.keys())[:10]}")
                    except Exception:
                        pass
                        
            def traverse_json(node):
                if isinstance(node, list):
                    if len(node) > 0 and not isinstance(node[0], (dict, list)):
                        # It's a flat list representing one record
                        process_item(node)
                    for child in node:
                        if isinstance(child, (dict, list)):
                            traverse_json(child)
                elif isinstance(node, dict):
                    process_item(node)
                    for val in node.values():
                        if isinstance(val, (dict, list)):
                            traverse_json(val)

            traverse_json(data)
            
            # PNV23 hotfix: restored - collapses exact number+otp duplicates that
            # appear TWICE in the SAME single panel response (a handful of panels
            # echo one message under more than one JSON key path). This is
            # independent of the cross-poll processed_otps gate above/below.
            seen = set()
            for r in temp_results:
                uid = f"{r['number']}_{r['otp']}"
                if uid not in seen:
                    seen.add(uid)
                    results.append(r)
        except: pass
        
    return results

# 🌟 Advanced Automated Background Captcha Solver 🌟
def attempt_auto_login(p, idx):
    login_url = _panel_login_endpoint(p.get("login_url", ""))
    if not login_url:
        p["login_status"] = "❌ Login URL is empty"
        return False

    login_lock = _get_panel_login_lock(idx)
    with login_lock:
        last_error = "Unknown login error"

        # A fresh session on the second attempt prevents a half-authenticated
        # cookie jar from being reused after a failed/expired login.
        for login_try in range(2):
            session = requests.Session()
            session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            })

            try:
                res = session.get(login_url, allow_redirects=True, timeout=15)
                if res.status_code >= 400:
                    raise Exception(f"Login page HTTP {res.status_code}")

                soup = BeautifulSoup(res.text, "html.parser")

                # Use the form containing the password field.  Some panels
                # render a search/filter form before the actual login form.
                forms = soup.find_all("form")
                form = None
                for candidate in forms:
                    if candidate.find("input", {"type": "password"}):
                        form = candidate
                        break
                form = form or (forms[0] if forms else None)
                if not form:
                    raise Exception("No login form found")

                inputs = form.find_all("input")

                def _field_blob(field):
                    return " ".join(
                        str(field.get(key) or "")
                        for key in ("name", "id", "placeholder", "aria-label", "class")
                    ).lower()

                def _pick_input(predicate):
                    for field in inputs:
                        if predicate(field, _field_blob(field)):
                            return field
                    return None

                user_input = _pick_input(
                    lambda field, blob: (
                        field.get("type", "text").lower() in ("text", "email")
                        and any(word in blob for word in ("user", "login", "email", "account"))
                    )
                )
                if user_input is None:
                    user_input = _pick_input(
                        lambda field, blob: field.get("type", "text").lower() == "text"
                    )

                pass_input = _pick_input(
                    lambda field, blob: (
                        field.get("type", "").lower() == "password"
                        or any(word in blob for word in ("password", "passwd", "pass"))
                    )
                )
                captcha_input = _pick_input(
                    lambda field, blob: (
                        field.get("type", "").lower() not in ("hidden", "submit", "button")
                        and any(
                            word in blob
                            for word in (
                                "captcha", "captcha-answer", "verification",
                                "verify", "security", "answer", "math",
                            )
                        )
                    )
                )

                user_field = (user_input.get("name") or user_input.get("id")) if user_input else "username"
                pass_field = (pass_input.get("name") or pass_input.get("id")) if pass_input else "password"
                captcha_field = (
                    (captcha_input.get("name") or captcha_input.get("id"))
                    if captcha_input else None
                )

                if not user_input or not pass_input:
                    uf = user_field if user_input else "NOT FOUND"
                    pf = pass_field if pass_input else "NOT FOUND"
                    raise Exception(f"Login fields not found (user={uf}, pass={pf})")

                form_data = {}
                for field in form.find_all("input", type="hidden"):
                    field_name = field.get("name") or field.get("id")
                    if field_name:
                        form_data[field_name] = field.get("value") or ""

                form_data[user_field] = p.get("username", "")
                form_data[pass_field] = p.get("password", "")

                if captcha_input and captcha_field:
                    answer = _solve_math_captcha(res.text)
                    if answer is None:
                        raise Exception("Captcha question not detected")
                    form_data[captcha_field] = answer

                action = form.get("action")
                post_url = urljoin(login_url, action) if action else login_url
                parsed_login = urlparse(login_url)
                session.headers.update({
                    "Referer": login_url,
                    "Origin": f"{parsed_login.scheme}://{parsed_login.netloc}",
                })
                login_req = session.post(
                    post_url,
                    data=form_data,
                    allow_redirects=True,
                    timeout=15,
                )
                if login_req.status_code >= 500:
                    raise Exception(f"Login submit HTTP {login_req.status_code}")

                msg_link = _normalize_panel_url(p.get("msg_link", ""))
                check_url = msg_link or _default_panel_check_url(login_url)
                check_res = session.get(
                    check_url,
                    headers={"Referer": post_url},
                    allow_redirects=True,
                    timeout=15,
                )

                # Do not treat generic words such as "panel" or "number" in
                # the login page as a successful login.  The protected CDR
                # endpoint itself is the source of truth.
                authenticated = (
                    200 <= check_res.status_code < 400
                    and bool(check_res.text.strip())
                    and not _response_is_login_page(login_req)
                    and not _response_is_login_page(check_res)
                )
                if authenticated:
                    _drop_panel_session(idx)
                    with panel_sessions_lock:
                        panel_sessions[idx] = session
                    p["login_status"] = "✅ Active & Fetching"
                    return True

                uf = user_field if user_input else "NOT FOUND"
                pf = pass_field if pass_input else "NOT FOUND"
                cf = captcha_field or "none"
                last_error = f"Login Failed (fields: user={uf}, pass={pf}, captcha={cf})"
            except Exception as e:
                last_error = str(e)[:100] or "Unknown login error"
            finally:
                # A successful session is moved to panel_sessions above.  A
                # failed attempt must not leave its cookies around.
                with panel_sessions_lock:
                    active_session = panel_sessions.get(idx)
                if active_session is not session:
                    try:
                        session.close()
                    except Exception:
                        pass

            if login_try == 0:
                time.sleep(1)

        p["login_status"] = f"❌ {last_error}"
        return False

_panel_poll_busy = set()
_panel_poll_busy_lock = threading.Lock()

# How often (seconds) every panel is polled for new SMS/OTPs.
PANEL_CHECK_INTERVAL = 10

def panel_monitor_thread():
    global processed_otps, recent_traffic, panel_sessions, panel_warmup_done
    first_run = True
    while True:
        try:
            def _process_one_panel(idx, p):
                global recent_traffic
                if p.get("status") == "ON":
                    
                    if p.get("type") == "Auto Captcha Panel":
                        sess = panel_sessions.get(idx)
                        
                        if not sess:
                            now = time.time()
                            if now - p.get("last_login_attempt", 0) < 30: 
                                return 
                            p["last_login_attempt"] = now
                            
                            success = attempt_auto_login(p, idx)
                            save_db() # Save login status text to show in settings
                            if not success:
                                return 
                            sess = panel_sessions.get(idx)
                            
                        try:
                            # 🌟 auto sessions with sAjaxSource and Fallback HTML Parser
                            check_url = _normalize_panel_url(p.get("msg_link", "")) or _default_panel_check_url(p.get("login_url", ""))
                            parsed_data, res_text = fetch_cpt_panel_cdrs(p, sess, check_url)
                            p["login_status"] = "✅ Active & Fetching"
                        except Exception as e:
                            if "Session expired" in str(e):
                                p["login_status"] = "❌ Session Expired (Retrying...)"
                                _drop_panel_session(idx)
                                # Do not wait for the old 30-second login
                                # throttle after the server invalidates a
                                # cookie.  The next monitor cycle will create
                                # a clean session and log in again.
                                p["last_login_attempt"] = 0
                            else:
                                p["login_status"] = f"⚠️ Panel Error: {str(e)[:45]}"
                            save_db()
                            return

                    elif p.get("api_url") or p.get("full_api_url"): 
                        full_url = p.get("full_api_url", "").strip()
                        url = p.get("api_url", "").strip()
                        token = p.get("token", "").strip()
                        if not full_url and not url: return
                        
                        urls_to_try = []
                        if full_url:
                            urls_to_try.append(full_url)
                        else:
                            if "{token}" in url or "{key}" in url:
                                urls_to_try.append(url.replace("{token}", token).replace("{key}", token))
                            elif "token=" in url or "key=" in url:
                                urls_to_try.append(url)
                            else:
                                sep = '&' if '?' in url else '?'
                                urls_to_try.append(f"{url}{sep}token={token}")
                                urls_to_try.append(f"{url}{sep}key={token}&start=0")
                                urls_to_try.append(f"{url}{sep}key={token}")
                            
                        parsed_data = []
                        # 🌟 Browser Bypass (403 Forbidden Fix)
                        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
                        # 🌟 Zenex Network requires the API key via a "mapikey" header, not a URL param
                        zenex_target = full_url or url
                        if "zenexnetwork.com" in zenex_target:
                            zenex_key = token
                            if not zenex_key:
                                try:
                                    zenex_key = parse_qs(urlparse(zenex_target).query).get('key', [''])[0]
                                except Exception:
                                    zenex_key = ""
                            if zenex_key:
                                headers['mapikey'] = zenex_key
                        # 5IPRN CDR API: token goes in the X-API-Token header, not the URL
                        if _panel_uses_token_header(p):
                            if token:
                                headers["X-API-Token"] = token
                            urls_to_try = [full_url or url]
                        for try_url in urls_to_try:
                            try:
                                res = requests.get(try_url, headers=headers, timeout=10)
                                parsed_data = parse_panel_response(res.text, p)
                                if parsed_data:
                                    if not full_url and try_url != url and token:
                                        p["api_url"] = try_url.replace(token, "{token}")
                                        save_db()
                                    break
                            except: continue
                        if not parsed_data: return
                    elif p.get("type") == "GSP Panel":
                        # GSP SMS CDR API (read-only) - token auth, no login/captcha needed
                        if p.get("gsp_block_until", 0) > time.time():
                            return
                        parsed_data = []
                        _gu = str(p.get("gsp_url") or GSP_PANEL_URL).strip()
                        _gk = str(p.get("gsp_key") or GSP_PANEL_KEY).strip()
                        if not _gu.endswith("/"): _gu = _gu + "/"
                        try:
                            _gl = int(p.get("gsp_records", 25) or 25)
                        except (TypeError, ValueError):
                            _gl = 25
                        _gl = max(1, min(200, _gl))
                        try:
                            gres = requests.get(_gu, headers={"Authorization": "Bearer " + _gk, "User-Agent": "Mozilla/5.0"}, params={"records": _gl}, timeout=15)
                            if gres.status_code == 200:
                                parsed_data = _gsp_items(gres.text, p)
                                try:
                                    _gd = json.loads(gres.text)
                                    _gok = isinstance(_gd, dict) and _gd.get("status") == "success"
                                except Exception:
                                    _gok = False
                                if _gok:
                                    p["login_status"] = chr(0x2705) + " Active & Fetching"
                                else:
                                    p["login_status"] = chr(0x26a0) + chr(0xfe0f) + " Bad/empty response (not CDR JSON)"
                            elif gres.status_code in (401, 403):
                                p["login_status"] = chr(0x274c) + " Not Authorized (check API key)"
                                p["gsp_block_until"] = time.time() + 60
                                save_db()
                                return
                            elif gres.status_code == 429:
                                p["login_status"] = chr(0x26a0) + chr(0xfe0f) + " Throttled (backing off 30s)"
                                p["gsp_block_until"] = time.time() + 30
                                save_db()
                                return
                            else:
                                p["login_status"] = chr(0x26a0) + chr(0xfe0f) + f" GSP HTTP {gres.status_code}"
                                save_db()
                                return
                            if not p.get("gsp_warmed"):
                                # First fetch: mark old rows as seen only - sending is handled by
                                # the shared needs_warmup gate (L1883), so nothing is lost here.
                                p["gsp_warmed"] = True
                                save_db()
                                print(f"\u2705 GSP warmup done: {len(parsed_data)} latest CDR rows loaded, only new SMS will be sent from now on.")
                        except Exception as ge:
                            p["login_status"] = chr(0x26a0) + chr(0xfe0f) + f" GSP Error: {str(ge)[:40]}"
                            save_db()
                            return
                        if not parsed_data:
                            return
                        parsed_data = list(reversed(parsed_data))
                    elif p.get("type") == "VoltX Panel":
                        # 🌟 VoltX SMS API Panel Monitoring
                        parsed_data = []
                        base_url = p.get("base_url", "").strip()
                        api_key = p.get("api_key", "").strip()
                        if not base_url or not api_key:
                            return
                        getmsg_url = p.get("getmsg_url", "").strip() or f"{base_url.rstrip('/')}/success-otp"
                        headers_vx = {"Content-Type": "application/json", "mauthapi": api_key}
                        try:
                            otp_res = requests.get(getmsg_url, headers=headers_vx, timeout=15)
                            if otp_res.status_code == 200:
                                otp_data = otp_res.json()
                                otps = otp_data.get("data", {}).get("otps", [])
                                if not isinstance(otps, list):
                                    return
                                if "lastSeenGetnumIds" not in p or not isinstance(p["lastSeenGetnumIds"], list):
                                    p["lastSeenGetnumIds"] = []
                                is_initial = len(p["lastSeenGetnumIds"]) == 0
                                updated = False
                                for item in otps:
                                    unique_key = str(item.get("otp_id", ""))
                                    msg_body = str(item.get("message", "")).strip()
                                    raw_num = str(item.get("number", ""))
                                    if unique_key and msg_body and unique_key not in p["lastSeenGetnumIds"]:
                                        p["lastSeenGetnumIds"].append(unique_key)
                                        updated = True
                                        if not is_initial:
                                            # PNV23: otp normalized to "" (not None) when no code is found -
                                            # this path already had no "has code" filter (good, matches the
                                            # new behavior everywhere else) and already dedupes on VoltX's
                                            # own per-message otp_id, not on (number, otp) content.
                                            _vx_otp = extract_otp_code(msg_body) or ""
                                            if not _vx_otp:
                                                _log_otp_extract_miss("voltx_getnumids", msg_body)
                                            parsed_data.append({"number": raw_num, "otp": _vx_otp, "message": msg_body})
                                if len(p["lastSeenGetnumIds"]) > 1500:  # PNV19: raised from 300
                                    p["lastSeenGetnumIds"] = p["lastSeenGetnumIds"][-1500:]
                                if updated:
                                    save_db()
                                if not parsed_data:
                                    return
                            else:
                                return
                        except Exception as e:
                            return

                    else:
                        return
                    
                    if p.get("type") != "Auto Captcha Panel" and p.get("type") != "VoltX Panel" and p.get("type") != "GSP Panel":
                        limit = p.get("records", 0)
                        if limit > 0: parsed_data = parsed_data[:limit]
                        
                    # Per-panel warmup: naye panel ke purane OTPs skip karo
                    panel_needs_warmup = p.get("needs_warmup", False)
                    for item in parsed_data:
                        num = item["number"]
                        otp = item["otp"]
                        msg_text = item["message"]
                        # PNV23: messages with NO recognizable code now reach here too
                        # (otp == "") - key on a hash of the text instead so two
                        # different no-code messages from the same number don't
                        # collapse into the same "already seen" bucket.
                        unique_id = f"{num}_{otp}" if otp else f"{num}_NC_{hashlib.md5(str(msg_text or '').strip().encode('utf-8', 'ignore')).hexdigest()[:16]}"
                        
                        # PNV23 hotfix: item 6 (previous round) replaced this gate with
                        # "if True:", which meant a panel's rolling-history response kept
                        # re-delivering (and re-crediting!) the SAME old OTP on every 2-4s
                        # poll forever, and silently broke "Mark Backlog As Seen" (which
                        # relies on this exact check to suppress already-seen rows). Restored:
                        # a (number, otp) pair is delivered/credited ONCE, new ones still
                        # send immediately/fast.
                        if unique_id not in processed_otps and _otp_gate(num, otp, msg_text=msg_text):
                            _track_processed_otp(unique_id)
                            # PNV19 Emergency Stop Relay: the OTP is still claimed above
                            # (so it will never replay once the pause is lifted), but all
                            # delivery/reward logic below is skipped while paused.
                            if bot_settings.get("otp_relay_paused"):
                                continue

                            # Warmup: first run ya naye panel ke purane OTPs skip karo
                            if first_run or panel_needs_warmup:
                                continue

                            # PNV26 item 12: OTP Limit - this number's batch
                            # capped how many OTPs ONE number may ever
                            # deliver; once reached, every further OTP is
                            # claimed above (never reprocessed) but not
                            # delivered or rewarded.
                            if _otp_limit_blocked(num):
                                continue
                                 
                            char, iso = get_flag_and_code(num)
                            _track_stock_otp(num)  # PNV04: count on the owning stock batch
                            # PNV26 item 3: use the SAME 4-tier resolver the group card
                            # already uses (cli -> SMS text -> raw cli -> this number's own
                            # UPLOADED platform -> "Unknown") instead of a text-only check
                            # that skipped the "number's own uploaded platform" fallback -
                            # that gap is exactly why a freshly-uploaded platform+logo
                            # showed correctly in the group card but fell back to a
                            # generic/wrong icon in the user's private inbox.
                            _eff_service = _effective_otp_service(num, msg_text, cli=item.get("cli"))
                            app_full_name, prem_app_html = get_service_info_html(_eff_service, msg_text)
                            current_time = time.time()
                            
                            recent_traffic = [t for t in recent_traffic if current_time - t.get("time", 0) <= 3600]
                            recent_traffic.append({
                                "service": app_full_name,
                                "iso": iso,
                                "flag": char,
                                "number": num,
                                "time": current_time
                            })
                            # Save to local file
                            save_local_db()
                                 
                            display_num = f"+{num}" if not str(num).startswith("+") else str(num)
                            lang = detect_language(msg_text)
                            
                            owners = []
                            clean_api_num = str(num).replace("+", "").replace(" ", "").replace("-", "").strip()
                            
                            # 🌟 ALGORITHM FIX: Find owner directly from Active Sessions 
                            # (Because number gets deleted from Local Stock as soon as it is Assigned)
                            for uid, session_data in user_active_sessions.items():
                                for act_num in session_data.get("nums", []):
                                    # Full canonical equality is intentional.
                                    # Suffix matching can route two different
                                    # country numbers to the wrong user.
                                    if _number_matches(act_num, clean_api_num):
                                        owners.append(uid)
                                        break
                                        
                            # Persistent exact-owner backups for local and
                            # provider stock (needed after a restart or when
                            # the panel response arrives before the session UI
                            # has finished updating).
                            if not owners:
                                for owner_map in (
                                    local_assigned_numbers,
                                    nexa_assigned_numbers,
                                    voltx_assigned_numbers,
                                ):
                                    for assigned_num, assigned_owner in owner_map.items():
                                        if _number_matches(assigned_num, clean_api_num):
                                            owners.append(assigned_owner)
                                            break
                                    if owners:
                                        break

                            # PNV19: last resort - this exact number was
                            # claimed by someone within the last 10 minutes
                            # but has since been let go (changed service/
                            # country/number). Still deliver + reward them.
                            if not owners:
                                recalled = _recall_expired_owner(clean_api_num)
                                if recalled:
                                    owners.append(recalled)

                            owners = list(set(owners))
                            
                            first_owner = owners[0] if owners else None
                            masked = mask_number(display_num, user_id=first_owner)
                            
                            send_otp_group(num, otp, msg_text, p.get("name", "Panel"), cli=item.get("cli"))
                            _record_otp_limit_hit(num)  # PNV26 item 12
                            
                            # PNV26 item 3: _eff_service already resolved above (same value
                            # used for the inbox icon/name) - reused here so the reward/
                            # Service-Limit lookup always agrees with what was shown.
                            for owner_id in owners:
                                inbox_kb = [[{"text": f"{otp}", "icon_custom_emoji_id": _otp_btn_icon(prem_app_html, _eff_service, num), "copy_text": {"text": otp}, "style": "success"}]] if otp else []
                                if _is_service_limited(iso, _eff_service):
                                    reward = 0
                                else:
                                    reward = get_otp_reward_for_country(iso, otp_work=_is_otp_work_number(num), service=_eff_service)
                                if reward > 0:
                                    update_balance(owner_id, reward)
                                inbox_msg = render_body_text(format_otp_display(display_num, app_full_name, lang, masked=False, prem_html=prem_app_html, otp=otp, raw_msg=msg_text, reward=reward, user_id=owner_id))
                                
                                _otp_card_res = send_message_with_effect(owner_id, inbox_msg, reply_markup={"inline_keyboard": inbox_kb}, message_effect_id=get_otp_inbox_effect_id())
                                _schedule_otp_auto_delete(owner_id, _otp_card_res)  # PNV22 item 4
                                _increment_local_user(owner_id, "total_otps", 1)
                                _track_otp_event(owner_id, num)
                            try:
                                clean_num = str(num).replace("+", "").replace(" ", "").replace("-", "").strip()
                                _track_otp_received(clean_num)
                            except: pass

            # PNV24 item 5: this used to submit every panel to a 16-worker
            # ThreadPoolExecutor and then harvest the futures ONE AT A TIME,
            # each with up to a 25s wait ("_pm_f.result(timeout=25)") before
            # the loop could even reach time.sleep(2) and start the next
            # cycle. A single slow/unresponsive panel near the front of the
            # list could stall the ENTIRE cycle - and therefore every other
            # panel's cadence - by up to 25 seconds, repeatedly. A truly
            # hung request could also permanently tie up one of the 16 pool
            # slots forever (ThreadPoolExecutor cannot kill a stuck worker),
            # slowly starving coverage for other panels over time.
            #
            # Fixed to match the reference bot's model: each panel's check
            # runs in its own independent, un-joined daemon thread. A
            # "busy" guard (_panel_poll_busy) just skips RE-launching a
            # panel that's still mid-check from last cycle - it never makes
            # this loop wait on anything. The outer time.sleep(2) cadence is
            # now completely decoupled from how slow any individual panel is.
            for _pidx, _pp in enumerate(bot_settings.get("panels", [])):
                with _panel_poll_busy_lock:
                    if _pidx in _panel_poll_busy:
                        continue
                    _panel_poll_busy.add(_pidx)

                def _pm_wrap(_i=_pidx, _p=_pp):
                    try:
                        _process_one_panel(_i, _p)
                    except Exception as _pm_e:
                        print(f"⚠️ Panel monitor error (panel {_i}): {str(_pm_e)[:80]}")
                    finally:
                        with _panel_poll_busy_lock:
                            _panel_poll_busy.discard(_i)

                threading.Thread(target=_pm_wrap, daemon=True).start()
        except Exception as e:
            print(f"⚠️ Panel monitor error: {str(e)[:80]}")
        if first_run:
            first_run = False
            panel_warmup_done = True
            print("🧹 Panel warmup done — old OTPs skipped, now processing new ones only.")
        # Per-panel warmup complete — flag hatao
        for p in bot_settings.get("panels", []):
            if p.get("needs_warmup"):
                p["needs_warmup"] = False
                save_db()
                print(f"🧹 Panel '{p.get('name')}' warmup done — old OTPs skipped.")
        # Panels are checked every PANEL_CHECK_INTERVAL seconds (admin request: 10s).
        time.sleep(PANEL_CHECK_INTERVAL)

# ==========================================
# User Management
# ==========================================
# 🌟 Local User Cache
user_cache = {}

def get_user(user_id):
    if user_id in user_cache: return user_cache[user_id]
    data = _get_local_user(user_id)
    user_cache[user_id] = data
    return data

def update_balance(user_id, amount, allow_hold=True):
    """Credit/debit a user's wallet.

    PNV19 Hold Balance: while bot_settings['hold_balance_on'] is True, any
    POSITIVE credit that is allowed to be held (allow_hold=True - the default,
    used by automatic OTP/referral reward credits) goes into pending_balance
    instead of the main balance. Deductions, and credits explicitly marked
    allow_hold=False (admin's manual Check Balance add/remove, withdrawal
    rejection refunds), always hit the main balance directly, regardless of
    the Hold switch."""
    amt = float(amount)
    if allow_hold and amt > 0 and bot_settings.get("hold_balance_on"):
        _increment_local_user(user_id, "pending_balance", amt)
    else:
        _increment_local_user(user_id, "balance", amt)

def _release_all_pending_balances():
    """PNV19: called when Hold Balance is switched OFF - moves every user's
    pending_balance into their main balance in one pass."""
    released = 0
    for uid, d in local_users_db.items():
        if not isinstance(d, dict):
            continue
        pending = float(d.get("pending_balance", 0) or 0)
        if pending > 0:
            d["balance"] = float(d.get("balance", 0) or 0) + pending
            d["pending_balance"] = 0.0
            released += 1
    if released:
        threading.Thread(target=_save_local_users_db, daemon=True).start()
    return released

def _resolve_rate_entry(entry, service, default_rate):
    """Shared per-country(+service) rate resolver used by BOTH the regular
    Country OTP Reward table and the OTP-WORK Rate table (PNV25 item 4): an
    entry can be a flat number (old shape, applies to every service) or a
    nested {service: rate} dict with an optional "DEFAULT" key for any
    service that doesn't have its own explicit rate."""
    if isinstance(entry, dict):
        svc_u = str(service).strip().upper() if service else ""
        for k, v in entry.items():
            if str(k).strip().upper() == svc_u:
                return float(v)
        # Tolerant match: "TIK TOK" / "Tik-Tok" / "TIKTOK" are the same service.
        svc_n = re.sub(r"[^A-Z0-9]", "", svc_u)
        if svc_n:
            for k, v in entry.items():
                if re.sub(r"[^A-Z0-9]", "", str(k).upper()) == svc_n:
                    return float(v)
        if "DEFAULT" in entry:
            return float(entry["DEFAULT"])
        return float(default_rate)
    if entry is not None:
        return float(entry)
    return float(default_rate)

def get_otp_reward_for_country(iso, otp_work=False, service=None):
    """Return country-specific OTP reward if set, otherwise return default reward.

    PNV18: OTP-WORK numbers use their own separate per-country rate table
    (otp_work_country_rewards) instead of the regular country_otp_rewards
    table - set otp_work=True for OTP-WORK deliveries.

    PNV22 item 10: that table's per-country entry can now ALSO be a nested
    {service: rate} dict for a per-country-PER-SERVICE rate, while staying
    backward compatible with the old flat "iso -> number" shape (an old flat
    rate still applies to every service of that country, unmigrated).

    PNV25 item 4: the REGULAR (non-OTP-WORK) country_otp_rewards table now
    supports the exact same per-service nested shape. Before this, a
    per-service rate set anywhere only ever applied to numbers explicitly
    flagged OTP-WORK = YES at upload - a normal/regular number getting that
    same service's OTP silently fell back to the flat global default
    (otp_reward, 0.1 by default) no matter what the admin configured for
    that service, which is exactly the "always shows 0.1 added" bug."""
    iso_u = str(iso).strip().upper() if iso else ""
    if otp_work:
        owr = bot_settings.get("otp_work_country_rewards", {})
        entry = owr.get(iso_u) if iso_u else None
        return _resolve_rate_entry(entry, service, bot_settings.get("otp_work_reward", 0.0))
    cor = bot_settings.get("country_otp_rewards", {})
    entry = cor.get(iso_u) if iso_u else None
    return _resolve_rate_entry(entry, service, bot_settings.get("otp_reward", 0.0))

def _is_service_limited(iso, service):
    """PNV22 item 11: True when an admin has put (country, service) on the
    Service Limit list - the OTP is still delivered normally, but no reward
    balance is credited for it."""
    try:
        limits = bot_settings.get("service_limits", {})
        iso_u = str(iso).strip().upper() if iso else ""
        svc_u = str(service).strip().upper() if service else ""
        if not iso_u or not svc_u:
            return False
        blocked = limits.get(iso_u, [])
        return svc_u in {str(s).strip().upper() for s in blocked}
    except Exception:
        return False

def add_referral(inviter_id, new_user_id):
    u_data = _get_local_user(new_user_id)
    if not u_data.get("ref_paid"):
        _update_local_user(new_user_id, {"referred_by": inviter_id, "ref_paid": True})
        reward = bot_settings.get("refer_reward", 0.2)
        update_balance(inviter_id, reward)
        _add_referral_earning(inviter_id, reward)
        _increment_local_user(inviter_id, "total_refers", 1)
        
        ref_msg = (
            f"{PEM['gift']} <b>New Referral !</b>\n"
            f"------------------\n"
            f"\U0001f525 <b>You Received {reward} BDT</b>\n"
            f"------------------\n"
            f"{PEM['user']} <b>From User ID:</b> <code>{new_user_id}</code>"
        )
        send_message(inviter_id, render_body_text(ref_msg))

# ==========================================
# UI Keyboards & Menu Builders
# ==========================================
def _pack_callback_value(value):
    """Encode labels so underscores/spaces cannot corrupt callback parsing."""
    return "x" + str(value).encode("utf-8").hex()

def _unpack_callback_value(value):
    if not value:
        return ""
    if value.startswith("x"):
        try:
            return bytes.fromhex(value[1:]).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            pass
    # Backward compatibility with buttons created by older versions.
    return value

def _number_callback(service, country):
    return f"c_n_{_pack_callback_value(service)}_{_pack_callback_value(country)}"

def _otp_work_number_callback(service, country):
    return f"ow_c_{_pack_callback_value(service)}_{_pack_callback_value(country)}"

def _display_phone_number(num, remove_cc=False):
    clean = str(num or "").replace("+", "").replace(" ", "").replace("-", "").strip()
    if remove_cc:
        dial_code, _ = _find_dial_code(clean)
        if dial_code and clean.startswith(dial_code) and len(clean) > len(dial_code):
            clean = clean[len(dial_code):]
        return clean
    return f"+{clean}" if clean and not clean.startswith("+") else str(num or "")

def _build_otp_work_waiting_keyboard(fetched_nums, service, country, remove_cc=False):
    """Number keyboard with the Remove CC state (same keyboard on every number screen)."""
    return _number_screen_rows(fetched_nums, _number_callback(service, country), "get_number",
                               remove_cc=remove_cc)


def get_cancel_kb():
    return {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cancel_state", "style": "danger"}]]}

def main_menu(user_id):
    # Reference layout: GET NUMBER full width (green); TRAFFIC | MY PROFILE;
    # SUPPORT | WITHDRAW; LEADERBOARD full width (blue); ADMIN PANEL full width (admins).
    def _btn(label, icon, style):
        return {"text": math_sans_bold_italic(label), "icon_custom_emoji_id": icon, "style": style}

    # Layout (as in reference screenshot):
    # GET NUMBER (green, full) / MY WALLET (blue) | LIVE TRAFFIC (red) /
    # SUPPORT (red) | AVAILABLE SERVICES (red) / LEADERBOARD (blue, full)
    kb = [[_btn("GET NUMBER", "5947265786279104211", "success")]]
    # MY WALLET uses the money-bag premium emoji (PEM['money'] id)
    kb.append([_btn("MY WALLET", "6186175669991379791", "primary"),
               _btn("LIVE TRAFFIC", "6154657967317717391", "danger")])
    kb.append([_btn("SUPPORT", "5438511323631609540", "danger"),
               _btn("AVAILABLE SERVICES", "6114021507908767611", "danger")])
    if bot_settings.get("leaderboard_on"):
        kb.append([_btn("LEADERBOARD", "6194737030165959506", "primary")])
    if is_admin(user_id):
        kb.append([_btn("ADMIN PANEL", "5420155432272438703", "danger")])
    return {"keyboard": kb, "resize_keyboard": True}

def _get_total_withdrawn(user_id):
    """Total of all APPROVED withdrawals for this user (works for old
    withdrawals too, because it also reads the saved withdrawals DB)."""
    uid = str(user_id)
    stored = 0.0
    try:
        stored = float(get_user(user_id).get("total_withdrawn", 0.0) or 0.0)
    except Exception:
        stored = 0.0
    from_db = 0.0
    try:
        for _w in list(local_withdrawals_db.values()):
            if (isinstance(_w, dict)
                    and str(_w.get("user_id")) == uid
                    and str(_w.get("status", "")).lower() == "approved"):
                from_db += float(_w.get("amount", 0) or 0)
    except Exception:
        pass
    return max(stored, from_db)

def _add_referral_earning(inviter_id, reward):
    """Track how much a user earned from referrals. Call this BEFORE
    total_refers is incremented, so old users' earlier referrals are
    back-filled once (earlier referrals x current refer reward)."""
    try:
        u = _get_local_user(inviter_id)
        if "referral_earnings" not in u:
            old_refers = int(u.get("total_refers", 0) or 0)
            u["referral_earnings"] = round(old_refers * float(reward), 4)
        _increment_local_user(inviter_id, "referral_earnings", float(reward))
    except Exception:
        pass

def build_profile_ui(user_id):
    """My Wallet view (fixed design). Buttons stacked one per row: Refer, WITHDRAW,
    then Close. No More button and no Cancel button."""
    u_data = get_user(user_id)
    balance = float(u_data.get("balance", 0.0) or 0.0)
    pending_balance = float(u_data.get("pending_balance", 0.0) or 0.0)
    total_otps = int(u_data.get("total_otps", 0) or 0)
    today_otps = (
        int(u_data.get("today_otps", 0) or 0)
        if u_data.get("otp_count_date") == _today_date_dhaka()
        else 0
    )
    total_refers = int(u_data.get("total_refers", 0) or 0)
    if "referral_earnings" in u_data:
        referral_earnings = float(u_data.get("referral_earnings", 0.0) or 0.0)
    else:
        referral_earnings = total_refers * float(bot_settings.get("refer_reward", 0.0) or 0.0)
    total_withdrawn = _get_total_withdrawn(user_id)

    first_name = str(u_data.get("first_name", "") or "").strip()
    last_name = str(u_data.get("last_name", "") or "").strip()
    full_name = html.escape(" ".join(p for p in (first_name, last_name) if p).strip() or "User")
    username_raw = str(u_data.get("username", "") or "").strip().lstrip("@")
    username = f"@{html.escape(username_raw)}" if username_raw else "N/A"

    L = math_sans_bold_italic
    line = "━━━━━━━━━━━━━━━━━━━━"
    profile_text = (
        f"{PEM['money']} {L('MY WALLET')}\n\n"
        f"{line}\n"
        f"{PEM['user']} {L('Name:')} <b>{full_name}</b>\n"
        f"{PEM['link']} {L('Username:')} <b>{username}</b>\n"
        f"{PEM['num']} {L('User ID:')} <b><code>{user_id}</code></b>\n"
        f"{line}\n"
        f'<tg-emoji emoji-id="5456623351042694411">💭</tg-emoji> {L("OTP Today:")} <b>{today_otps}</b>\n'
        f'<tg-emoji emoji-id="6082382300610303513">📱</tg-emoji> {L("Total OTP:")} <b>{total_otps}</b>\n'
        f"{line}\n"
        f'<tg-emoji emoji-id="6158844873236551570">💰</tg-emoji> {L("Balance:")} <b>{balance:.2f} BDT</b>\n'
        f'<tg-emoji emoji-id="6170191846120103560">⏳</tg-emoji> {L("Pending Balance:")} <b>{pending_balance:.2f} BDT</b>\n'
        f'<tg-emoji emoji-id="5983232366401822453">💸</tg-emoji> {L("Total Withdraw:")} <b>{total_withdrawn:.2f} BDT</b>\n'
        f"{line}\n"
        f"{PEM['gift']} {L('Total Referrals:')} <b>{total_refers}</b>\n"
        f'<tg-emoji emoji-id="6156518044639171899">💸</tg-emoji> {L("Referral Earnings:")} <b>{referral_earnings:.2f} BDT</b>\n'
        f"{line}"
    )
    keyboard = {
        "inline_keyboard": [
            [
                {
                    "text": "Refer",
                    "icon_custom_emoji_id": "5213313518148789812",
                    "callback_data": "profile_refer",
                    "style": "success",
                },
            ],
            [
                {
                    "text": "WITHDRAW",
                    "icon_custom_emoji_id": "5264895611517300926",
                    "callback_data": "profile_withdraw",
                    "style": "danger",
                },
            ],
            [
                {
                    "text": "Close",
                    "icon_custom_emoji_id": "5420130255174145507",
                    "callback_data": "close_msg",
                    "style": "danger",
                },
            ],
        ]
    }
    return render_body_text(profile_text), keyboard

def _schedule_otp_auto_delete(owner_id, send_result):
    """Auto Del OTP was removed permanently (no More button). Intentionally a no-op."""
    return None

def build_referral_ui(user_id):
    """Build the referral link and referral count screen."""
    u_data = get_user(user_id)
    ref_link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
    total_refers = int(u_data.get("total_refers", 0) or 0)
    c_msg = bot_settings["custom_messages"].get("refer", {})
    raw_text = (
        c_msg.get("text", f"{PEM['gift']} REFER & EARN")
        .replace("{ref_link}", ref_link)
        .replace("{total_ref}", str(total_refers))
        .replace("{ref_reward}", str(bot_settings["refer_reward"]))
    )
    keyboard = [[{
        "text": "COPY REFER LINK",
        "icon_custom_emoji_id": "5192739271886282680",
        "copy_text": {"text": ref_link},
    }]]
    for button in c_msg.get("buttons", []):
        button_copy = button.copy()
        button_copy.pop("style", None)
        keyboard.append([button_copy])
    keyboard.append([
        {
            "text": "Cancel",
            "icon_custom_emoji_id": "5267490665117275176",
            "callback_data": "cancel_state",
            "style": "danger",
        },
        {
            "text": "Close",
            "icon_custom_emoji_id": "5420130255174145507",
            "callback_data": "close_msg",
            "style": "danger",
        },
    ])
    return render_body_text(raw_text), {"inline_keyboard": keyboard}

def build_withdrawal_ui(user_id):
    """Withdrawal screen. Fixed design: text and buttons are not admin-editable.
    Every emoji here is a Premium Emoji (auto-wrapped by render_body_text)."""
    close_btn = {
        "text": "Close",
        "icon_custom_emoji_id": "5420130255174145507",
        "callback_data": "close_msg",
        "style": "danger",
    }
    if not bot_settings["withdraw_on"]:
        return (
            render_body_text(f"{PEM['no']} Withdrawals are currently disabled."),
            {"inline_keyboard": [[close_btn]]},
        )

    u_data = get_user(user_id)
    balance = float(u_data.get("balance", 0.0) or 0.0)
    total_otps = int(u_data.get("total_otps", 0) or 0)
    total_refers = int(u_data.get("total_refers", 0) or 0)
    min_w = float(bot_settings.get("min_withdraw", 0.0) or 0.0)

    line = "━━━━━━━━━━━━━━━━━━━━"
    raw_text = (
        f"{line}\n"
        f"{PEM['cash']} 《 WITHDRAWAL 》\n"
        f"{line}\n\n"
        f"📱 Total OTP: {total_otps}\n"
        f"🫂 Total Referrals: {total_refers}\n\n"
        f"💰 Available Balance: {balance:.2f}৳\n"
        f"🔐 Minimum Withdraw: {min_w:.2f}৳\n\n"
        f"{line}\n"
        f"💳 SELECT WITHDRAWAL METHOD\n"
        f"{line}"
    )
    text = render_body_text(raw_text)

    keyboard = []
    for method in bot_settings["w_methods"]:
        method_name = method.strip()
        if not _wm_on(method_name):
            continue
        keyboard.append([{
            "text": method_name,
            "icon_custom_emoji_id": _wm_icon(method_name),
            "callback_data": f"sel_wm_{method_name}",
        }])

    keyboard.append([close_btn])
    return text, {"inline_keyboard": keyboard}

def withdrawal_admin_keyboard(req_id):
    """Return admin actions for a pending withdrawal request."""
    req_data = pending_withdrawals.get(req_id, {})
    user_sms_on = bool(req_data.get("chat_enabled", False))
    return {
        "inline_keyboard": [
            [
                {
                    "text": "APPROVE",
                    "icon_custom_emoji_id": "5352694861990501856",
                    "callback_data": f"wapp_{req_id}",
                },
                {
                    "text": "REJECT",
                    "icon_custom_emoji_id": "5420130255174145507",
                    "callback_data": f"wrej_{req_id}",
                    "style": "danger",
                },
            ],
            [
                {
                    "text": "\U0001f4ac MESSAGE USER",
                    "callback_data": f"wmsg_{req_id}",
                }
            ],
            [
                {
                    "text": f"\U0001f4ac USER SMS: {'ON' if user_sms_on else 'OFF'}",
                    "callback_data": f"wchat_{req_id}" if user_sms_on else "danger",
                }
            ],
        ]
    }

def get_enabled_withdrawal_chat(user_id):
    """Find the newest pending withdrawal chat enabled for this user."""
    for req_id, req_data in reversed(list(pending_withdrawals.items())):
        if str(req_data.get("user_id")) != str(user_id):
            continue
        if req_data.get("chat_enabled") and req_data.get("chat_admin_id"):
            return req_id, req_data
    return None, None

def relay_user_message_to_admin(msg):
    """Relay any copyable user message to the selected admin privately."""
    user_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    req_id, req_data = get_enabled_withdrawal_chat(user_id)
    if not req_id or not message_id:
        return False

    admin_id = req_data.get("chat_admin_id")
    notice = send_message(
        admin_id,
        render_body_text(
            f"💬 <b>New message from User ID:</b> <code>{user_id}</code>\n"
            f"<i>Withdrawal request: {req_id}</i>"
        ),
    )
    if not notice.get("ok"):
        return False

    delivered = api_call(
        "copyMessage",
        {
            "chat_id": admin_id,
            "from_chat_id": user_id,
            "message_id": message_id,
        },
    )
    if not delivered.get("ok"):
        send_message(
            admin_id,
            render_body_text(
                f"{PEM['no']} Could not copy this message from User ID "
                f"<code>{user_id}</code>."
            ),
        )
    return True

# ==========================================
# "Chat With User" — persistent two-way admin<->user chat
# (User Management). Admin -> user text is delivered completely plain
# (no headline, plain copyMessage). User -> admin replies are relayed
# completely bare (no ID tag / no notice header) — by design, per spec.
# Only one admin may hold an active chat with a given user at a time.
# ==========================================
active_user_chats = {}   # str(user_id) -> {"admin_id": int}

def get_active_user_chat(user_id):
    entry = active_user_chats.get(str(user_id))
    if entry and entry.get("admin_id"):
        return entry
    return None

def end_user_chat(user_id):
    """Fully stop a Chat-With-User session for this user, both directions."""
    active_user_chats.pop(str(user_id), None)

def relay_user_chat_message_to_admin(msg):
    """Relay a normal user's message to the admin currently chatting with
    them. Completely bare — no notice, no ID tag, just the raw message."""
    user_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    entry = get_active_user_chat(user_id)
    if not entry or not message_id:
        return False
    admin_id = entry.get("admin_id")
    api_call(
        "copyMessage",
        {
            "chat_id": admin_id,
            "from_chat_id": user_id,
            "message_id": message_id,
        },
    )
    return True

def get_available_services():
    # PNV04: platform names are canonical (UPPERCASE) and case-duplicates are
    # merged, so local stock + Nexa + VoltX show as ONE list, one entry each.
    local_srvs = {str(b.get("service", "UNKNOWN")).strip().upper() for b in number_batches.values() if isinstance(b, dict) and b.get("numbers") and not b.get("otp_work")}
    nexa_srvs = {str(s).strip().upper() for s in bot_settings.get("nexa_services", {}).keys()}
    voltx_srvs = {str(s).strip().upper() for s in bot_settings.get("voltx_services", {}).keys()}
    return sorted(local_srvs.union(nexa_srvs).union(voltx_srvs), key=str.casefold)

def get_otp_work_services():
    return sorted({
        str(b.get("service", "UNKNOWN")).strip().upper()
        for b in number_batches.values()
        if isinstance(b, dict) and b.get("otp_work") and b.get("numbers")
    }, key=str.casefold)

def get_isos_with_stock():
    """PNV25 item 6: ISO codes that currently have >=1 number in stock,
    derived from the numbers' OWN digits (via get_flag_and_code), not the
    free-typed batch "country" label - a number's digits are the only
    reliable source of truth for which real country it belongs to. Used so
    admin pickers (Service Limit, etc.) only list countries that actually
    have numbers right now, instead of every country in the world."""
    isos = set()
    for b in (number_batches or {}).values():
        if not isinstance(b, dict):
            continue
        for item in b.get("numbers", []) or []:
            n = item.get("num") if isinstance(item, dict) else item
            if not n:
                continue
            try:
                _, iso = get_flag_and_code(n)
                if iso and iso != "XX":
                    isos.add(iso)
            except Exception:
                pass
    return isos

def get_services_for_iso(iso):
    """PNV25 items 4/6: distinct SERVICE labels currently uploaded for
    numbers that actually resolve to this ISO (by the number's own digits),
    for a tap-to-pick list instead of free-text entry - free text was the
    real cause of Service Limit silently not matching (e.g. "tik tok" typed
    vs the bot's internal "TIKTOK" key)."""
    iso_u = str(iso).strip().upper()
    out = set()
    for b in (number_batches or {}).values():
        if not isinstance(b, dict):
            continue
        svc = str(b.get("service", "")).strip().upper()
        if not svc:
            continue
        for item in b.get("numbers", []) or []:
            n = item.get("num") if isinstance(item, dict) else item
            if not n:
                continue
            try:
                _, n_iso = get_flag_and_code(n)
                if n_iso == iso_u:
                    out.add(svc)
                    break
            except Exception:
                pass
    return sorted(out, key=str.casefold)

def get_otp_work_countries(service):
    return sorted({
        str(b.get("country", "UNKNOWN")).strip().upper()
        for b in number_batches.values()
        if isinstance(b, dict)
        and b.get("otp_work")
        and b.get("numbers")
        and str(b.get("service", "")).strip().upper() == str(service).strip().upper()
    }, key=str.casefold)

def get_otp_work_service_selection_ui():
    txt = render_body_text(f"🔐 <b>{OTP_WORK_SERVICE_LABEL}</b>\n\n🌍 Select a platform:")
    apps_db = bot_settings.get("premium_apps", {})
    kb = []
    row = []
    for service in get_otp_work_services():
        emoji_id = get_service_icon_id(service, default_id="5352694861990501856")
        row.append({"text": f"{service}", "icon_custom_emoji_id": emoji_id, "callback_data": f"ow_s_{_pack_callback_value(service)}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    if not kb:
        kb.append([{"text": "No OTP WORK stock", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "ignore"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "change_service", "style": "danger"}])
    kb.append([{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}])
    return txt, {"inline_keyboard": kb}

def get_service_selection_ui():
    c_msg = bot_settings["custom_messages"].get("get_number", {})
    # Fixed bold prompt with premium emojis (admin custom text no longer overrides it).
    txt = render_body_text(
        '<tg-emoji emoji-id="6158892349805040268">📍</tg-emoji> '
        '<b>Which platform would you like the number for</b> '
        '<tg-emoji emoji-id="6203722870548338074">📱</tg-emoji>')
    apps_db = bot_settings.get("premium_apps", {})
    kb = []

    _row = []
    _BTN_COLORS = ["success", "primary", "danger"]  # green, blue, red - one per button
    _ci = 0

    for service in get_available_services():
        emoji_id = get_service_icon_id(service, default_id=None)
        # PNV05: platforms 2 per row (3 platforms -> 2 + 1, 4 -> 2 + 2, ...)
        _char = (apps_db.get(str(service).upper().strip()) or {}).get("char") or "📱"
        _btn = {"text": f"{service}", "callback_data": f"g_s_{_pack_callback_value(service)}"}
        if emoji_id:
            _btn["icon_custom_emoji_id"] = emoji_id
        else:
            _btn["text"] = f"{_char} {service}"
        _btn["style"] = _BTN_COLORS[_ci % 3]
        _ci += 1
        _row.append(_btn)
        if len(_row) == 2:
            kb.append(_row)
            _row = []
    if _row:
        kb.append(_row)

    for button in c_msg.get("buttons", []):
        button_copy = button.copy()
        button_copy.pop("style", None)
        kb.append([button_copy])
    kb.append([{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}])
    return txt, {"inline_keyboard": kb}

def _batch_rate_for_country(service, country, otp_work=False):
    """PNV22 item 9: this (service, country)'s per-batch OTP rate(s) (set
    during upload, item 8), for display next to the country name in the
    selection list. None if no local batch for this pair set a custom rate
    (Nexa/VoltX countries never have one - only local .txt uploads do)."""
    # Show the rate users will REALLY be paid for this service + country
    # (same lookup the OTP delivery uses), e.g. "OTP 1৳".
    try:
        iso = _iso_for_label(service, country)
        if not iso or iso == "XX":
            return None
        rate = get_otp_reward_for_country(iso, otp_work=otp_work, service=service)
        rate_txt = f"{float(rate):.2f}".rstrip("0").rstrip(".") or "0"
        return f"OTP {rate_txt}৳"
    except Exception:
        return None

def get_country_selection_ui(service, otp_work=False):
    # PNV04: countries merge case-insensitively across local + Nexa + VoltX.
    if otp_work:
        all_countries = get_otp_work_countries(service)
    else:
        local_countries = {
            str(b.get("country", "UNKNOWN")).strip().upper() for b in number_batches.values()
            if str(b.get("service", "")).strip().upper() == str(service).strip().upper() and b.get("numbers") and not b.get("otp_work")
        }
        _ok_nx, _nx_map = _ci_get(bot_settings.get("nexa_services", {}), service)
        nexa_countries = {str(c).strip().upper() for c in (_nx_map or {}).keys()}
        _ok_vx, _vx_map = _ci_get(bot_settings.get("voltx_services", {}), service)
        voltx_countries = {str(c).strip().upper() for c in (_vx_map or {}).keys()}
        all_countries = sorted(local_countries.union(nexa_countries).union(voltx_countries), key=str.casefold)

    c_msg = bot_settings["custom_messages"].get("select_country", {})
    raw_txt = c_msg.get("text", "🌍 Select a country for {service}:").replace("{service}", service)
    # Leading icon of this prompt is a fixed premium emoji chosen by the admin.
    _sc_icon = '<tg-emoji emoji-id="5318986077455795572">📌</tg-emoji>'
    raw_txt = re.sub(r"^\s*(?:📌|🌍|<tg-emoji[^>]*>.*?</tg-emoji>)\s*", "", raw_txt, count=1)
    txt = render_body_text(_sc_icon + " " + raw_txt)
    flags_db = bot_settings.get("premium_flags", {})
    kb = []

    _infos = {c: _country_info(service, c) for c in all_countries}
    _name_count = {}
    for _c in all_countries:
        _key = _infos[_c]["name"].upper()
        _name_count[_key] = _name_count.get(_key, 0) + 1
    for country in all_countries:
        info = _infos[country]
        cb_prefix = "ow_c" if otp_work else "g_c"
        # PNV22 item 9: append this batch's own OTP rate next to the country name.
        rate_label = _batch_rate_for_country(service, country, otp_work=otp_work)
        label_txt = info["name"]
        if _name_count[info["name"].upper()] > 1:
            label_txt = f"{info['name']} ({country})"
        if rate_label:
            label_txt = f"{label_txt} · {rate_label}"
        btn = {"text": label_txt,
               "callback_data": f"{cb_prefix}_{_pack_callback_value(service)}_{_pack_callback_value(country)}"}
        if info["flag_id"]:
            btn["icon_custom_emoji_id"] = info["flag_id"]
        else:
            btn["text"] = f"{info['flag_char']} {label_txt}"
        btn["style"] = ["success", "primary", "danger"][len(kb) % 3]
        kb.append([btn])

    for button in c_msg.get("buttons", []):
        button_copy = button.copy()
        button_copy.pop("style", None)
        kb.append([button_copy])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "otp_work_menu" if otp_work else "change_service", "style": "danger"}])
    return txt, {"inline_keyboard": kb}

def waiting_sms_navigation_buttons(change_number_cb=None, remove_cc=False):
    """Bottom buttons of the number screens (reference design):
      Row 1: Remove CC | Change Number   (Add CC replaces Remove CC while CC is removed)
      Row 2: Change Country | OTP Group
    """
    if remove_cc:
        cc_btn = {"text": "Add CC", "icon_custom_emoji_id": "5420323438508155202",
                  "callback_data": "toggle_cc", "style": "success"}
    else:
        cc_btn = {"text": "Remove CC", "icon_custom_emoji_id": "5947352291215413811",
                  "callback_data": "toggle_cc", "style": "primary"}
    row1 = [cc_btn]
    if change_number_cb:
        row1.append({"text": "Change Number", "icon_custom_emoji_id": "6282685788450721937",
                     "callback_data": change_number_cb, "style": "danger"})
    return [
        row1,
        [
            {"text": "Change Country", "icon_custom_emoji_id": "6114021507908767611",
             "callback_data": "change_country", "style": "danger"},
            {"text": "OTP Group", "icon_custom_emoji_id": "5190447043545438788",
             "url": bot_settings["otp_link"], "style": "primary"},
        ],
    ]


def _number_screen_rows(fetched_nums, change_number_cb, custom_key, remove_cc=False):
    """Button block under the 'Wait Here' header.
    Number rows (flag + number + copy) -> Remove CC | Change Number -> Change Country | OTP Group
    -> admin custom buttons. No Close/Cancel button under the numbers."""
    kb = []
    flags_db = bot_settings.get("premium_flags", {})
    for num in fetched_nums:
        _, iso = get_flag_and_code(str(num))
        display_num = _display_phone_number(num, remove_cc=remove_cc)
        fd = _flag_entry_for_iso(str(iso or "").upper()) or {}
        btn = {"text": display_num, "copy_text": {"text": display_num}}
        if fd.get("id"):
            btn["icon_custom_emoji_id"] = fd["id"]
        else:
            ok = bool(iso and iso != "XX")
            btn["text"] = f"{get_flag_emoji(iso) if ok else '🌍'} {display_num}"
        kb.append([btn])
    kb.extend(waiting_sms_navigation_buttons(change_number_cb=change_number_cb, remove_cc=remove_cc))
    for c_b in bot_settings["custom_messages"].get(custom_key, {}).get("buttons", []):
        b_copy = c_b.copy()
        b_copy.pop("style", None)
        kb.append([b_copy])
    return kb

def _link_norm(value):
    return re.sub(r"[^A-Z0-9]+", " ", _ascii_fold(str(value or "")).upper()).strip()

def _country_matches_link(country_label, token):
    c_norm = _link_norm(country_label)
    t_norm = _link_norm(token)
    if not c_norm or not t_norm:
        return False
    if c_norm == t_norm or c_norm.replace(" ", "") == t_norm.replace(" ", ""):
        return True
    for _, info in COUNTRY_DB.items():
        iso = _link_norm(info.get("iso", ""))
        name = _link_norm(info.get("name", ""))
        if c_norm in {iso, name} or c_norm.replace(" ", "") == name.replace(" ", ""):
            if t_norm in {iso, name} or t_norm.replace(" ", "") == name.replace(" ", ""):
                return True
    return False

def _find_deeplink_getnum_target(payload):
    raw = str(payload or "").strip()
    if raw.lower().startswith("getnum_"):
        raw = raw[7:]
    raw = raw.replace("_", " ").replace("-", " ")
    token_norm = _link_norm(raw)
    if not token_norm:
        return None
    candidates = []
    for batch in number_batches.values():
        if not isinstance(batch, dict) or not batch.get("numbers"):
            continue
        service = str(batch.get("service", "UNKNOWN")).strip().upper()
        country = str(batch.get("country", "UNKNOWN")).strip().upper()
        is_otp_work = bool(batch.get("otp_work"))
        candidates.append((service, country, len(batch.get("numbers") or []), is_otp_work))
    # Prefer normal stock for deep links, but fall back to OTP WORK stock if
    # that country exists only under OTP WORK. The menu still keeps OTP WORK
    # hidden from normal platforms.
    def _dl_sort_key(item):
        service, country, count, is_otp_work = item
        return (1 if is_otp_work else 0, -count, service, country)
    # Platform + country mode, e.g. getnum_whatsapp_nepal
    for service, country, _count, is_otp_work in sorted(candidates, key=_dl_sort_key):
        s_norm = _link_norm(service)
        c_norm = _link_norm(country)
        combo_norm = _link_norm(f"{service} {country}")
        if token_norm == combo_norm or token_norm.replace(" ", "") == combo_norm.replace(" ", ""):
            return service, country, is_otp_work
        if token_norm.startswith(s_norm + " "):
            rest = token_norm[len(s_norm):].strip()
            if _country_matches_link(country, rest) or rest == c_norm:
                return service, country, is_otp_work
    # Country-only mode, e.g. getnum_nepal or getnum_zambia
    country_matches = [item for item in candidates if _country_matches_link(item[1], raw)]
    if country_matches:
        service, country, _count, is_otp_work = sorted(country_matches, key=_dl_sort_key)[0]
        return service, country, is_otp_work
    return None

def handle_start_getnum_deeplink(chat_id, payload):
    target = _find_deeplink_getnum_target(payload)
    if not target:
        send_message(chat_id, render_body_text(f"{PEM['no']} No matching country stock found for <code>{html.escape(str(payload))}</code>."), reply_markup=main_menu(chat_id))
        return True
    service, country, is_otp_work = target
    wait = send_message(chat_id, render_body_text("⌛ <i>Processing... Getting Number...</i>"))
    wait_msg_id = wait.get("result", {}).get("message_id") if isinstance(wait, dict) else None
    if not wait_msg_id:
        send_message(chat_id, render_body_text(f"{PEM['no']} Could not start number request."), reply_markup=main_menu(chat_id))
        return True
    handle_callback({
        "message": {"chat": {"id": chat_id, "type": "private"}, "message_id": wait_msg_id},
        "data": _otp_work_number_callback(service, country) if is_otp_work else _number_callback(service, country),
        "id": "internal",
    })
    return True

def get_admin_text():
    users_count = len(all_known_users) # 🌟 Zero Cost User Count!
    total_files = len(number_batches)
    available_nums = sum(len(b["numbers"]) for b in number_batches.values())

    txt = f"""
{PEM['admin']} <b>ADMIN CONTROL PANEL</b> {PEM['admin']}
━━━━━━━━━━━━━━━━━━

{PEM['graph']} <b>DATABASE OVERVIEW</b>
— — — — — — — — — —
{PEM['user']} Users      » {users_count}
{PEM['file']} Files      » {total_files}
{PEM['num']} Numbers    » {total_uploaded_stats}
{PEM['ok']} Assigned   » {total_assigned_stats}
{PEM['rocket']} Available  » {available_nums}

{PEM['graph']} <b>STOCK LEVEL</b>
— — — — — — — — — —
[██████░░░░░░░░░] {available_nums} free
"""
    return render_body_text(txt)

# ==========================================
# COUNTRY MANAGEMENT (admin): service -> country -> flag / service emoji /
# rate / numbers per user. Everything is stored in bot_settings.
# ==========================================
def _cm_num_str(n):
    # Stock items are stored as {"num": "+880..."} (older code looked for
    # "number", which made EVERY country resolve to ISO "XX" and merge into
    # one entry - the cause of "all countries get the same numbers-per-user").
    if isinstance(n, dict):
        n = n.get("num") or n.get("number") or ""
    return str(n or "").strip()

def _cm_iso_of(num):
    digits = re.sub(r"\D", "", str(num or ""))
    if not digits:
        return "XX"
    try:
        _, iso, _ = get_country_from_num("+" + digits)
    except Exception:
        iso = None
    return str(iso).upper() if iso and iso != "XX" else "XX"

def _cm_grouped():
    """{SERVICE: {ISO: {"count", "label", "sample"}}} from the saved stock."""
    out = {}
    for b in number_batches.values():
        if not isinstance(b, dict):
            continue
        nums = b.get("numbers") or []
        if not nums:
            continue
        svc = str(b.get("service", "UNKNOWN")).strip().upper() or "UNKNOWN"
        first = _cm_num_str(nums[0])
        iso = _cm_iso_of(first)
        slot = out.setdefault(svc, {}).setdefault(
            iso, {"count": 0, "label": str(b.get("country", "")).strip().upper(), "sample": first})
        slot["count"] += len(nums)
    return out

def _cm_flag_char(iso):
    for _code, data in (bot_settings.get("premium_flags") or {}).items():
        if str(data.get("iso", "")).upper() == iso:
            return data.get("char") or get_flag_emoji(iso)
    return get_flag_emoji(iso) if iso and iso != "XX" else "🌍"

def _cm_flag_html(iso, sample):
    try:
        flag_html, name = _country_display(f"+{re.sub(r'\D', '', str(sample))}", iso)
    except Exception:
        flag_html, name = _cm_flag_char(iso), iso
    return flag_html, name

def _num_for(service, country):
    """How many numbers one request gives for this service + country (default: num_req)."""
    svc = str(service or "").strip().upper()
    lbl = str(country or "").strip().upper()
    iso = None
    for b in number_batches.values():
        if (isinstance(b, dict) and b.get("numbers")
                and str(b.get("service", "")).strip().upper() == svc
                and str(b.get("country", "")).strip().upper() == lbl):
            iso = _cm_iso_of(_cm_num_str(b["numbers"][0]))
            break
    per = ((bot_settings.get("num_per_user") or {}).get(svc) or {}).get(iso) if (iso and iso != "XX") else None
    if per:
        try:
            return max(1, int(per))
        except (TypeError, ValueError):
            pass
    return bot_settings.get("num_req", 1)

def _cm_first_emoji(msg):
    """(custom_emoji_id or None, character) from an admin's message."""
    text = msg.get("text") or msg.get("caption") or ""
    ents = msg.get("entities") or msg.get("caption_entities") or []
    data = text.encode("utf-16-le")
    for e in ents:
        if e.get("type") == "custom_emoji" and e.get("custom_emoji_id"):
            off, ln = int(e["offset"]) * 2, int(e["length"]) * 2
            return e["custom_emoji_id"], data[off:off + ln].decode("utf-16-le", errors="replace")
    return None, text.strip()

def cm_main_view():
    grouped = _cm_grouped()
    text = "🌍 <b>COUNTRY MANAGEMENT</b>\n\nSelect a service to manage its countries:"
    if not grouped:
        text += "\n\n<i>No stock uploaded yet.</i>"
    kb = []
    for svc in sorted(grouped):
        _, svc_html = get_service_info_html(svc, "")
        kb.append([{"text": f"{svc} ({sum(v['count'] for v in grouped[svc].values())})",
                    "icon_custom_emoji_id": (bot_settings.get("premium_apps", {}).get(svc, {}) or {}).get("id") or DEFAULT_COUNTRY_ICON_ID,
                    "callback_data": f"cm_s_{_pack_callback_value(svc)}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176",
                "callback_data": "cm_home", "style": "danger"}])
    return render_body_text(text), {"inline_keyboard": kb}

def cm_service_view(svc):
    grouped = _cm_grouped().get(svc, {})
    _, svc_html = get_service_info_html(svc, "")
    text = f"{svc_html} <b>{html.escape(svc)}</b>\n\nSelect a country:"
    kb = []
    tok = _pack_callback_value(svc)
    for iso in sorted(grouped, key=lambda i: grouped[i]["label"]):
        info = grouped[iso]
        rate = get_otp_reward_for_country(iso, otp_work=False, service=svc)
        _, name = _cm_flag_html(iso, info["sample"])
        kb.append([{"text": f"{_cm_flag_char(iso)} {name} · {info['count']} nums · {rate}",
                    "callback_data": f"cm_c_{tok}_{iso}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176",
                "callback_data": "cm_main", "style": "danger"}])
    return render_body_text(text), {"inline_keyboard": kb}

# Premium emoji shown in front of "Rate:" on the Country Settings screen.
CM_RATE_EMOJI_ID = "6089140105233044310"

def cm_country_view(svc, iso):
    grouped = _cm_grouped().get(svc, {})
    info = grouped.get(iso, {"count": 0, "sample": ""})
    flag_html, name = _cm_flag_html(iso, info.get("sample", ""))
    _, svc_html = get_service_info_html(svc, "")
    rate = get_otp_reward_for_country(iso, otp_work=False, service=svc)
    per = ((bot_settings.get("num_per_user") or {}).get(svc) or {}).get(iso) or bot_settings.get("num_req", 1)
    text = (
        f"<b>COUNTRY SETTINGS</b>\n"
        f"{flag_html} <b>{html.escape(name)}</b>  {svc_html} <b>{html.escape(svc)}</b>\n"
        f"━━━━━━━━━━━━━━\n"
        f"📦 Stock: <b>{info.get('count', 0)}</b>\n"
        f'<tg-emoji emoji-id="{CM_RATE_EMOJI_ID}">💰</tg-emoji> Rate: <b>{rate}</b>\n'
        f"🔢 Numbers per user: <b>{per}</b>"
    )
    tok = _pack_callback_value(svc)
    kb = [
        [{"text": "Change Flag Emoji", "callback_data": f"cm_flag_{tok}_{iso}", "style": "primary"}],
        [{"text": "Change Service Emoji", "callback_data": f"cm_sem_{tok}", "style": "primary"}],
        [{"text": "Change Rate", "callback_data": f"cm_rate_{tok}_{iso}", "style": "success"}],
        [{"text": "Numbers Per User", "callback_data": f"cm_num_{tok}_{iso}", "style": "success"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176",
          "callback_data": f"cm_s_{tok}", "style": "danger"}],
    ]
    return render_body_text(text), {"inline_keyboard": kb}

def _cm_cancel_kb(back):
    return {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176",
                                  "callback_data": back, "style": "danger"}]]}

def cm_handle_callback(call, chat_id, msg_id, data):
    answer_callback(call["id"])
    if data == "cm_main":
        t, k = cm_main_view()
        edit_message(chat_id, msg_id, t, reply_markup=k)
    elif data == "cm_home":
        edit_message(chat_id, msg_id, get_admin_text(), reply_markup=admin_panel_keyboard())
    elif data.startswith("cm_s_"):
        t, k = cm_service_view(_unpack_callback_value(data[len("cm_s_"):]))
        edit_message(chat_id, msg_id, t, reply_markup=k)
    elif data.startswith("cm_c_"):
        tok, iso = data[len("cm_c_"):].rsplit("_", 1)
        t, k = cm_country_view(_unpack_callback_value(tok), iso)
        edit_message(chat_id, msg_id, t, reply_markup=k)
    elif data.startswith(("cm_flag_", "cm_sem_", "cm_rate_", "cm_num_")):
        kind, rest = data[3:].split("_", 1)  # flag / sem / rate / num
        if kind == "sem":
            tok, iso = rest, None
        else:
            tok, iso = rest.rsplit("_", 1)
        svc = _unpack_callback_value(tok)
        back = f"cm_c_{tok}_{iso}" if iso else f"cm_s_{tok}"
        user_states[chat_id] = {"flag": "cm_wait_flag", "sem": "cm_wait_sem",
                                "rate": "cm_wait_rate", "num": "cm_wait_num"}[kind]
        temp_data[chat_id] = {"msg_id": msg_id, "service": svc, "iso": iso, "back": back}
        _who = html.escape(_iso_name(iso)) if iso else html.escape(svc)
        prompts = {
            "flag": f"🏳 Send the <b>premium flag emoji</b> for <b>{_who}</b> ({iso}). One emoji.",
            "sem": f"🎨 Send the <b>premium emoji</b> for service <b>{html.escape(svc)}</b> (one emoji).",
            "rate": f"💰 Send the <b>rate</b> for <b>{_who}</b> on <b>{html.escape(svc)}</b> (a number, e.g. 0.5).",
            "num": f"🔢 Send how many <b>numbers per user</b> for <b>{_who}</b> on <b>{html.escape(svc)}</b> (1 to 50).",
        }
        edit_message(chat_id, msg_id, render_body_text(prompts[kind]), reply_markup=_cm_cancel_kb(back))

def cm_handle_input(chat_id, msg, state):
    td = temp_data.get(chat_id, {})
    svc, iso, back = td.get("service"), td.get("iso"), td.get("back", "cm_main")
    tmsg = td.get("msg_id")
    text = (msg.get("text") or msg.get("caption") or "").strip()
    try:
        delete_message(chat_id, msg["message_id"])
    except Exception:
        pass
    err = None
    if state == "cm_wait_flag":
        eid, ch = _cm_first_emoji(msg)
        flags = bot_settings.setdefault("premium_flags", {})
        dial = next((c for c, i in COUNTRY_DB.items() if i.get("iso") == iso), None)
        key = next((k for k, v in flags.items() if str(v.get("iso", "")).upper() == iso), None) or dial
        if not key or not ch:
            err = "❌ Send one emoji for a country that is in the country list."
        else:
            old_name = flags.get(key, {}).get("name") or COUNTRY_DB.get(dial, {}).get("name") or iso
            for _k in [k for k, v in flags.items() if str(v.get("iso", "")).upper() == iso and k != key]:
                del flags[_k]
            flags[key] = {"char": ch, "iso": iso, "name": old_name, "id": eid or ""}
    elif state == "cm_wait_sem":
        eid, ch = _cm_first_emoji(msg)
        if not ch:
            err = "❌ Send one emoji."
        else:
            apps = bot_settings.setdefault("premium_apps", {})
            old = apps.get(svc, {})
            apps[svc] = {"char": ch, "id": eid or "", "name": old.get("name", svc.title())}
    elif state == "cm_wait_rate":
        try:
            rate = float(text.replace(",", "."))
            if rate < 0:
                raise ValueError
            cor = bot_settings.setdefault("country_otp_rewards", {})
            entry = cor.get(iso)
            if entry is None:
                entry = {}
            elif not isinstance(entry, dict):
                entry = {"DEFAULT": entry}
            entry[svc] = rate
            cor[iso] = entry
        except ValueError:
            err = "❌ Send a valid number, e.g. 0.5"
    elif state == "cm_wait_num":
        try:
            n = int(text)
            if not 1 <= n <= 50:
                raise ValueError
            bot_settings.setdefault("num_per_user", {}).setdefault(svc, {})[iso] = n
        except ValueError:
            err = "❌ Send a whole number from 1 to 50."
    if err:
        if tmsg:
            edit_message(chat_id, tmsg, render_body_text(err), reply_markup=_cm_cancel_kb(back))
        return
    save_db()
    user_states.pop(chat_id, None)
    temp_data.pop(chat_id, None)
    if tmsg:
        if iso:
            t, k = cm_country_view(svc, iso)
        else:
            t, k = cm_service_view(svc)
        edit_message(chat_id, tmsg, t, reply_markup=k)


def admin_panel_keyboard():
    # PNV26 item 9: Pending Withdrawals moved to a direct root-level row -
    # it used to live inside Admin Panel -> STOCK -> Pending Withdrawals,
    # which is not where it belongs (it's a payment/admin action, not stock).
    pending_count = len(pending_withdrawals)
    return {"inline_keyboard": [
        [{"text": "LEADER BOARD SYSTEM", "icon_custom_emoji_id": "5353032893096567467", "callback_data": "lb_main"}],
        [{"text": "Country Management", "icon_custom_emoji_id": "5447410659077661506", "callback_data": "cm_main"}],
        [{"text": "STOCK", "icon_custom_emoji_id": "5352721946054268944", "callback_data": "stock_main"}],
        [{"text": f"💸 Pending Withdrawals ({pending_count})", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "stock_pending_withdrawals"}],

        [{"text": "Broadcast", "icon_custom_emoji_id": "5789428375261023681", "callback_data": "broadcast_msg"},
         {"text": "System", "icon_custom_emoji_id": "5420155432272438703", "callback_data": "system_settings"},
         {"text": "Extra", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "extra_panel"}],
        [{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]
    ]}

def extra_panel_keyboard():
    paused = bool(bot_settings.get("otp_relay_paused"))
    relay_row = {
        "text": f"Emergency Stop Relay: {'ON \U0001F6D1' if paused else 'OFF \u2705'}",
        "icon_custom_emoji_id": "5336997731481193790",
        "callback_data": "toggle_otp_relay_pause",
    }
    if paused:
        relay_row["style"] = "danger"
    return {"inline_keyboard": [
        [{"text": "Service Limit", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "svclim_list"}],
        [{"text": "Leaderboard", "icon_custom_emoji_id": "5848139255347416709", "callback_data": "extra_leaderboard"}],
        [relay_row],
        [{"text": "Maintenance Mode", "icon_custom_emoji_id": "5336997731481193790", "callback_data": "maintenance_panel"}],
        [{"text": "Mark Backlog As Seen", "icon_custom_emoji_id": "5420155432272438703", "callback_data": "mark_backlog_seen_confirm"}],
        [{"text": "Check Emoji IDs", "icon_custom_emoji_id": "5352877703043258544", "callback_data": "check_emoji_ids"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]
    ]}

# PNV20: every custom emoji ID recently wired in, with a short label, so the
# "Check Emoji IDs" admin tool below can ask Telegram directly (via
# getCustomEmojiStickers) which ones are actually real/usable - instead of
# guessing from how a screen renders.
_RECENTLY_ADDED_EMOJI_IDS = [
    ("Leaderboard menu icon", "5848139255347416709"),
    ("Leaderboard refresh icon", "5350710934992069206"),
    ("Leaderboard title icon", "6206319341487527808"),
    ("Leaderboard date icon", "5843838485550602426"),
    ("Leaderboard total OTP icon", "6082382300610303513"),
    ("Leaderboard OTP count icon", "6082614525197030681"),
    ("Leaderboard receivers icon", "6087067835052334984"),
    ("Leaderboard Top 1 crown icon", "5251371708689962992"),
    ("Leaderboard Top 1-9 and Top 10 digit icons", "6339076089117154978"),
    ("Leaderboard Top 2 icon", "6206222099132978580"),
    ("Leaderboard Top 3 icon", "6206311275538946838"),
    ("Leaderboard Top 4 icon", "5843635058719594925"),
    ("Leaderboard Top 5 icon", "5841625993277610147"),
    ("Leaderboard Top 6 icon", "5841531619961215768"),
    ("Leaderboard Top 7 icon", "5843691365740846525"),
    ("Leaderboard Top 8 icon", "5841491556506279292"),
    ("Leaderboard Top 9 icon", "5843653342395374421"),
    ("Leaderboard Top 10 digit 1", "5843633817474045286"),
    ("Leaderboard Top 10 digit 0", "5843957546339015296"),
    ("Leaderboard You received icon", "5256143829672672750"),
    ("Leaderboard Updated icon", "6176732462836621060"),
    ("Leaderboard Close button icon", "4956337889593000947"),
    ("Rank badge 1", "5461033346152804686"),
    ("Rank badge 2", "5469622950032321924"),
    ("Rank badge 3", "5460917699863393660"),
    ("Rank badge 4", "5188675391010645868"),
    ("Rank badge 5", "5190762616267485914"),
    ("Rank badge 6", "5469750759669118937"),
    ("Rank badge 7", "5469710391271501767"),
    ("Rank badge 8", "5469662901818108143"),
    ("Rank badge 9", "5474619534595862352"),
    ("Rank badge 10 (digit '1')", "5461033346152804686"),
    ("Rank badge 10 (digit '0')", "5458531398853865378"),
    ("Pending Balance / mask separator", "6170133172571871701"),
    ("Hold Balance icon", "6172454499316144101"),
    ("Inbox OTP copy icon", "4987757216040747796"),
    ("Added-reward icon", "6170011680831969294"),
    ("Broadcast 'Get Number' button icon", "5188668557717684397"),
]

def build_emoji_id_check_ui():
    """PNV20/21: calls Telegram's own getCustomEmojiStickers to verify, for
    real, which of our custom emoji ids are valid/usable - instead of
    guessing from how a screen renders (which can look identical for
    'invalid id' vs 'you have no Telegram Premium to view it').

    PNV21: also shows each id's real associated emoji and whether Telegram
    would accept it as a <tg-emoji> tag's fallback text - an id can be 100%
    "valid" and still make a WHOLE message fail to send if the placeholder
    character wrapped around it isn't a genuine emoji (this is exactly what
    was silently killing the Leaderboard's premium rendering)."""
    ids = [eid for _, eid in _RECENTLY_ADDED_EMOJI_IDS]
    try:
        res = api_call("getCustomEmojiStickers", {"custom_emoji_ids": ids})
    except Exception as e:
        res = {"ok": False, "description": str(e)}
    lines = ["\u2796" * 10, "\u3008 \U0001F50D <b>CHECK EMOJI IDS</b> \u3009", "\u2796" * 10, ""]
    if not res.get("ok"):
        lines.append(f"<i>Telegram API call failed: {html.escape(str(res.get('description', 'unknown error')))}</i>")
    else:
        sticker_emoji = {str(s.get("custom_emoji_id")): str(s.get("emoji") or "") for s in (res.get("result") or [])}
        found_ids = set(sticker_emoji.keys())
        for label, eid in _RECENTLY_ADDED_EMOJI_IDS:
            ok = eid in found_ids
            mark = "\u2705 VALID" if ok else "\u274C NOT FOUND"
            lines.append(f"{mark} — {html.escape(label)}")
            lines.append(f"   <code>{eid}</code>")
            if ok:
                real_emoji = sticker_emoji.get(eid, "")
                safe_for_text_tag = bool(real_emoji) and _is_single_emoji_glyph(real_emoji)
                lines.append(f"   fallback emoji: {html.escape(real_emoji) or '(none)'} "
                             f"{'✅ safe in text' if safe_for_text_tag else '⚠️ button-icon only'}")
        lines.append("")
        lines.append(f"<i>{len(found_ids)}/{len(ids)} recognized by Telegram right now.</i>")
    text = render_body_text("\n".join(lines))
    keyboard = {"inline_keyboard": [[
        {"text": "Refresh", "callback_data": "check_emoji_ids"},
        {"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "extra_panel", "style": "danger"},
    ]]}
    return text, keyboard

# PNV21: Maintenance Mode. While ON, every non-admin who messages/clicks the
# bot anywhere in private chat only gets this GIF + message instead of the
# normal flow (admins always pass through untouched, so they can test/turn
# it back off). The GIF link the admin gave was an ibb.co PAGE link, not a
# direct file - Telegram's sendAnimation needs the real file URL, so it is
# resolved once here (i.ibb.co direct link) rather than the page URL.
MAINTENANCE_GIF_URL = "https://i.ibb.co/8gYTyHd0/082946e679b10d07b56eca9ba37adb34.gif"

def _send_maintenance_notice(chat_id):
    text = render_body_text("<b>Bot update is running</b>")
    res = send_animation(chat_id, MAINTENANCE_GIF_URL, caption=text)
    if not res.get("ok"):
        # Never leave the user with total silence if the GIF fails to send.
        send_message(chat_id, text)

def build_maintenance_ui():
    """Admin Panel -> Extra -> Maintenance Mode on/off switch."""
    on = bool(bot_settings.get("maintenance_mode"))
    text = render_body_text(
        "\u2796" * 10 + "\n"
        "\u3008 \U0001F6E0 <b>MAINTENANCE MODE</b> \u3009\n"
        + "\u2796" * 10 + "\n\n"
        f"Current status: <b>{'ON \U0001F6D1' if on else 'OFF \u2705'}</b>\n\n"
        "<i>While ON, every normal user who starts or uses the bot anywhere "
        "(menu, buttons, commands) only sees a \u201cBot update is running\u201d "
        "message with the update GIF - nothing else responds. "
        "Admins are never affected and can keep using every panel as usual.</i>"
    )
    row = {
        "text": f"Maintenance: {'ON \U0001F6D1' if on else 'OFF \u2705'}",
        "icon_custom_emoji_id": "5336997731481193790",
        "callback_data": "maintenance_toggle",
    }
    if on:
        row["style"] = "danger"
    keyboard = {"inline_keyboard": [
        [row],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "extra_panel", "style": "danger"}],
    ]}
    return text, keyboard

def build_admin_leaderboard_preview_ui():
    """PNV19: admin's Extra-panel preview of the same 24h Top-10 leaderboard
    users see, plus the ON/OFF switch that controls whether users get the
    menu button at all."""
    text, _ = build_leaderboard_ui()
    on = bool(bot_settings.get("leaderboard_on"))
    toggle_row = {
        "text": f"User Leaderboard Button: {'ON \u2705' if on else 'OFF \u274c'}",
        "icon_custom_emoji_id": "5848139255347416709",
        "callback_data": "extra_leaderboard_toggle",
    }
    if on:
        toggle_row["style"] = "danger"
    keyboard = {"inline_keyboard": [
        [toggle_row],
        [
            {"text": "Refresh", "icon_custom_emoji_id": "5350710934992069206", "callback_data": "extra_leaderboard"},
            {"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "extra_panel", "style": "danger"},
        ],
    ]}
    return text, keyboard

def system_settings_keyboard():
    return {"inline_keyboard": [
        [{"text": "Nexa Control", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "nexa_control"}],
        [{"text": "Force Join System", "icon_custom_emoji_id": "5420517437885943844", "callback_data": "manage_fj"},
         {"text": "Admin Management", "icon_custom_emoji_id": "5420145051336485498", "callback_data": "manage_admins", "style": "danger"}],
        [{"text": "OTP Group", "icon_custom_emoji_id": "5190447043545438788", "callback_data": "manage_otp_groups", "style": "danger"},
         {"text": "User Management", "icon_custom_emoji_id": "5193063022226086560", "callback_data": "user_management"}], 
        [{"text": "Panel MANAGEMENT", "icon_custom_emoji_id": "5336879280578138635", "callback_data": "manage_panels", "style": "danger"},
         {"text": "Subscription", "icon_custom_emoji_id": "5190899075968441286", "callback_data": "dummy_alert"}],
        [{"text": "Raju  Control", "icon_custom_emoji_id": "5193100774988617665", "callback_data": "abhi_control"},
         {"text": "Premium Emoji", "icon_custom_emoji_id": "5352552689983067014", "callback_data": "manage_emojis"}],
        [{"text": "Menu Design", "icon_custom_emoji_id": "5190751148704833975", "callback_data": "menu_design_list"},
         {"text": "Test", "icon_custom_emoji_id": "5190781475468915802", "callback_data": "test_message_flow"}], 
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]
    ]}

def get_user_management_text():
    # 🌟 Fast & Free User Management Stats!
    total = len(all_known_users)

    # PNV22 item 14: sum every user's balance + pending_balance across the
    # whole local_users_db, for a quick platform-wide liability total.
    total_balance = 0.0
    total_pending = 0.0
    for _uid, _d in local_users_db.items():
        if not isinstance(_d, dict):
            continue
        total_balance += float(_d.get("balance", 0) or 0)
        total_pending += float(_d.get("pending_balance", 0) or 0)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt = f"""➖➖➖➖➖➖➖➖
《 👋 USER VIEW 》
➖➖➖➖➖➖➖➖
📊 LIVE STATISTICS:
➖➖➖➖➖➖➖➖
🫂 TOTAL USERS: {total}
✅ VERIFIED USERS: (Hidden to save DB Cost)
🚫 BANNED USERS: (Hidden to save DB Cost)
➖➖➖➖➖➖➖➖
💰 TOTAL BALANCE (ALL USERS): {total_balance:.2f} ৳
⏳ TOTAL PENDING BALANCE: {total_pending:.2f} ৳
➖➖➖➖➖➖➖➖
⌛ UPDATED: {now_str}"""
    return render_body_text(txt)

def user_management_keyboard():
    return {"inline_keyboard": [
        [{"text": "Manage Balance", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "um_manage_balance"},
         {"text": "Ban/Unban User", "icon_custom_emoji_id": "5334807341109908955", "callback_data": "um_ban_unban", "style": "danger"}],
        [{"text": "User Profile", "icon_custom_emoji_id": "5352861489541714456", "callback_data": "um_user_profile"}],
        [{"text": "LAST 10 OTP RECEIVED", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "um_last_otp"}],
        [{"text": "TOP 10 BALANCE", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "um_top_bal"}],
        [{"text": "💬 Chat With User", "callback_data": "um_chat_list"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}]
    ]}

def manage_balance_keyboard():
    """PNV19: Manage Balance is now a small submenu - Check Balance (the old
    ask-for-UID flow) + Hold Balance (ON/OFF, diverts OTP/referral earnings to
    pending_balance while on)."""
    hold_on = bool(bot_settings.get("hold_balance_on"))
    row = {
        "text": f"Hold Balance: {'ON \u2705' if hold_on else 'OFF \u274c'}",
        "icon_custom_emoji_id": "6172454499316144101",
        "callback_data": "um_toggle_hold",
    }
    if hold_on:
        row["style"] = "danger"
    return {"inline_keyboard": [
        [{"text": "Check Balance", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "um_check_balance"}],
        [row],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "user_management"}]
    ]}

def _user_identity_from_data(user_id, user_data):
    """Return a safe display name and username for an admin user list."""
    first_name = str(user_data.get("first_name", "") or "").strip()
    last_name = str(user_data.get("last_name", "") or "").strip()
    display_name = " ".join(part for part in (first_name, last_name) if part).strip()
    username = str(user_data.get("username", "") or "").strip()
    if not display_name or not username:
        try:
            chat_result = api_call("getChat", {"chat_id": user_id})
            chat_data = chat_result.get("result", {}) if chat_result.get("ok") else {}
            if not display_name:
                display_name = " ".join(
                    part for part in (
                        chat_data.get("first_name", ""),
                        chat_data.get("last_name", ""),
                    ) if part
                ).strip()
            if not username:
                username = str(chat_data.get("username", "") or "").strip()
            discovered = {
                key: chat_data[key]
                for key in ("first_name", "last_name", "username")
                if chat_data.get(key) is not None
            }
            if discovered:
                _update_local_user(user_id, discovered)
        except Exception:
            pass
    if username and not username.startswith("@"):
        username = "@" + username
    return display_name or "Unknown User", username or "—"

def build_last_otp_users_ui():
    """Last 10 OTP received: user + last 3 number digits + exact receive time."""
    NL = chr(10)
    events = list(reversed(recent_otp_events))[:10]
    out = ["\u2796" * 10, "\u3008 \U0001f510 <b>LAST 10 OTP RECEIVED</b> \u3009", "\u2796" * 10]
    if not events:
        out.append("")
        out.append("<i>No OTP has been received yet.</i>")
    for index, ev in enumerate(events, 1):
        uid = ev.get("user_id")
        u_data = _get_local_user(uid) if uid is not None else {}
        # PNV22 item 12: username ONLY, not a clickable name/link - "—" when
        # the user has no username set (matches the leaderboard's
        # unclickable-username rule).
        _display_name, username = _user_identity_from_data(uid, u_data)
        label = f"{index}\ufe0f\u20e3" if index < 10 else "\U0001f522"
        out.append("")
        out.append(f"{label} \U0001f464 <b>{html.escape(str(username))}</b>")
        out.append(f"   \U0001f4f1 \u2022\u2022\u2022{html.escape(str(ev.get('n3', '')))}")
        out.append(f"   \U0001f550 {html.escape(_fmt_otp_time(ev.get('ts', 0)))}")
    keyboard = [[{
        "text": "\U0001f504 Refresh",
        "icon_custom_emoji_id": "5420155432272438703",
        "callback_data": "um_refresh_last_otp",
    }, {
        "text": "Back",
        "icon_custom_emoji_id": "5267490665117275176",
        "callback_data": "user_management",
    }]]
    return render_body_text(NL.join(out)), {"inline_keyboard": keyboard}

def build_chat_user_list_ui():
    """Chat With User entry point: top 10 OTP receivers only, tap to chat.
    No manual ID entry — by design."""
    NL = chr(10)
    sorted_users = sorted(
        local_users_db.items(),
        key=lambda x: x[1].get("total_otps", 0) if isinstance(x[1], dict) else 0,
        reverse=True,
    )[:10]
    out = ["\u2796" * 10, "\u3008 \U0001f4ac <b>CHAT WITH USER</b> \u3009", "\u2796" * 10]
    out.append("")
    out.append("<i>Tap a user below to open a live two-way chat with them.</i>")
    kb = []
    rank_emojis = ["1\ufe0f\u20e3", "2\ufe0f\u20e3", "3\ufe0f\u20e3", "4\ufe0f\u20e3", "5\ufe0f\u20e3",
                   "6\ufe0f\u20e3", "7\ufe0f\u20e3", "8\ufe0f\u20e3", "9\ufe0f\u20e3", "\U0001f51f"]
    if not sorted_users or all((d.get("total_otps", 0) if isinstance(d, dict) else 0) == 0 for _uid, d in sorted_users):
        out.append("")
        out.append("<i>No OTP receivers yet.</i>")
    else:
        for index, (uid, d) in enumerate(sorted_users):
            if not isinstance(d, dict) or d.get("total_otps", 0) <= 0:
                continue
            display_name, _username = _user_identity_from_data(uid, d)
            busy_tag = " \U0001f4ac" if get_active_user_chat(uid) else ""
            label = f"{rank_emojis[index]} {display_name} ({d.get('total_otps', 0)} OTP){busy_tag}"
            kb.append([{
                "text": f"\U0001f4ac {label}"[:64],
                "callback_data": f"um_chat_open_{uid}",
            }])
    kb.append([{
        "text": "\U0001f504 Refresh",
        "icon_custom_emoji_id": "5420155432272438703",
        "callback_data": "um_chat_list_refresh",
    }, {
        "text": "Back",
        "icon_custom_emoji_id": "5267490665117275176",
        "callback_data": "user_management",
    }])
    return render_body_text(NL.join(out)), {"inline_keyboard": kb}

# PNV19 item 7: rank-badge emoji IDs (①-⑩), consumed by the Leaderboard
# (item 1) Top-10 rendering below. Not a standalone feature on their own.
# PNV21: the ids above turned out to be LETTER badges (R/S/U/V/W/X...), not
# number badges - that's why rank badges rendered as letters instead of 1-9
# once the <tg-emoji> tag-validity fix (below) made them render at all.
# Replaced with the admin-confirmed real digit-badge ids. Rank 10 has no
# single "10" custom emoji, so it is built from TWO digit badges: the same
# "1" id as rank 1, plus a dedicated "0" id - _rank_badge_html() below knows
# how to render a tuple id as two <tg-emoji> tags back to back.
LEADERBOARD_RANK_EMOJI_IDS = {
    1: "6339076089117154978",
    2: "6206222099132978580",
    3: "6206311275538946838",
    4: "5843635058719594925",
    5: "5841625993277610147",
    6: "5841531619961215768",
    7: "5843691365740846525",
    8: "5841491556506279292",
    9: "5843653342395374421",
    10: ("5843633817474045286", "5843957546339015296"),  # "1" + "0"
}
_RANK_FALLBACK_CHARS = {1: "\U00002460", 2: "\U00002461", 3: "\U00002462", 4: "\U00002463", 5: "\U00002464",
                        6: "\U00002465", 7: "\U00002466", 8: "\U00002467", 9: "\U00002468", 10: "\U00002469"}

# PNV21: THE actual bug behind "leaderboard numbers never show as premium".
# A <tg-emoji> tag's inner text must be a genuine emoji Telegram recognizes
# (see _is_single_emoji_glyph's comment above - this exact failure mode once
# ate the whole OTP card). Circled-digit characters (①②③...) are NOT real
# emoji, so Telegram rejected the WHOLE message every time, and our own
# send_message/edit_message safety-net then retried with ALL premium emoji
# stripped (rank badges AND the otherwise-perfectly-valid Refresh icon) -
# which is exactly the symptom reported. Fix: ask Telegram itself, once per
# id, what its real associated "emoji" is (getCustomEmojiStickers) and use
# THAT as the tag's fallback text - guaranteed valid, no more guessing.
_resolved_emoji_fallback_cache = {}
_resolved_emoji_fallback_lock = threading.Lock()

def _resolve_emoji_fallback_chars(ids):
    """Returns {id: real_emoji_or_None}, resolving+caching any ids not yet known."""
    ids = [str(i) for i in ids if i]
    missing = [i for i in ids if i not in _resolved_emoji_fallback_cache]
    if missing:
        resolved = {}
        try:
            res = api_call("getCustomEmojiStickers", {"custom_emoji_ids": missing})
            if res.get("ok"):
                for sticker in res.get("result") or []:
                    sid = str(sticker.get("custom_emoji_id") or "")
                    emoji = str(sticker.get("emoji") or "")
                    if sid and emoji:
                        resolved[sid] = emoji
        except Exception:
            pass
        with _resolved_emoji_fallback_lock:
            for i in missing:
                _resolved_emoji_fallback_cache[i] = resolved.get(i)
    return {i: _resolved_emoji_fallback_cache.get(i) for i in ids}

def _rank_badge_html(rank, resolved=None):
    """PNV21: a rank's id can be ONE custom emoji (ranks 1-9) or a TUPLE of
    two (rank 10 = "1" badge + "0" badge, since there is no single "10"
    custom emoji) - renders each piece as its own <tg-emoji> tag back to
    back. If ANY piece can't be confirmed-safe, the whole badge degrades to
    plain text together (never a half-premium, half-plain badge)."""
    eid = LEADERBOARD_RANK_EMOJI_IDS.get(rank)
    fallback = _RANK_FALLBACK_CHARS.get(rank, str(rank))
    resolved = resolved or {}
    ids = list(eid) if isinstance(eid, (tuple, list)) else ([eid] if eid else [])
    pieces = []
    for one_id in ids:
        real_emoji = resolved.get(one_id)
        # Only use a Telegram-confirmed real emoji as the tag's inner text -
        # never our own invented placeholder, since an invalid one silently
        # breaks the WHOLE message's premium rendering (see note above).
        if real_emoji and _is_single_emoji_glyph(real_emoji):
            pieces.append(f'<tg-emoji emoji-id="{one_id}">{real_emoji}</tg-emoji>')
        else:
            pieces.append(None)
    if ids and all(pieces):
        return "".join(pieces)
    return fallback

# Leaderboard icons. Premium id where one is known; otherwise the plain emoji.
LB_ICONS = {
    "crown": ("5251371708689962992", "👑"),
    "header": ("6206319341487527808", "🏆"),
    "date": ("5843838485550602426", "📅"),
    "otp": ("6082382300610303513", "✉️"),
    "otp_count": ("6082614525197030681", "✉️"),
    "people": ("6087067835052334984", "👥"),
    "user": ("5256143829672672750", "👤"),
    "update": ("6176732462836621060", "🔄"),
    "clock": (None, "⏰"),
}

def _lb_icon(key):
    eid, ch = LB_ICONS[key]
    if eid and _premium_on():
        return f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>'
    return ch

def _lb_approx(n):
    """Show the exact total OTP count with thousands separators."""
    n = int(n or 0)
    return f"{n:,}"

def _lb_name(uid, u_data):
    """Name only (no #id, no username suffix). Clickable to the user's profile."""
    first = str((u_data or {}).get("first_name", "") or "").strip()
    last = str((u_data or {}).get("last_name", "") or "").strip()
    name = " ".join(p for p in (first, last) if p).strip()
    if not name:
        uname = str((u_data or {}).get("username", "") or "").strip()
        name = uname if uname else "User"
    return name

def build_leaderboard_ui(chat_id=None):
    """Today's Top OTP Receivers (Dhaka day). Premium icons where configured,
    exact total OTPs, total known users as Receivers, clickable names,
    and a single Refresh button (no Cancel/Close under the board)."""
    NL = chr(10)
    full_board = _get_leaderboard_full()
    top10 = full_board[:10]
    total_otps_today = sum(c for _u, c in full_board)
    total_users = len(full_board)  # receivers = users who got at least one OTP today (Dhaka day)
    today_str = _today_date_dhaka()
    now_str = (
        datetime.now(ZoneInfo("Asia/Dhaka")).strftime("%I:%M %p")
        if ZoneInfo else datetime.now().strftime("%I:%M %p")
    )
    line = "━" * 18
    out = [
        f"{_lb_icon('header')} <b>Today's Top OTP Receivers</b>",
        line,
        f"{_lb_icon('date')} <b>Date:</b> {today_str}",
        f"{_lb_icon('otp')} <b>Total OTPs today:</b> {_lb_approx(total_otps_today)}",
        f"{_lb_icon('people')} <b>Receivers:</b> {total_users}",
        line,
    ]
    if not top10:
        out.append("<i>No OTP activity today yet.</i>")
    rank_ids = []
    for rank in range(1, min(len(top10), 10) + 1):
        configured = LEADERBOARD_RANK_EMOJI_IDS.get(rank)
        rank_ids.extend(list(configured) if isinstance(configured, (tuple, list)) else ([configured] if configured else []))
    rank_resolved = _resolve_emoji_fallback_chars(rank_ids)
    for index, (uid, count) in enumerate(top10, 1):
        u_data = _get_local_user(uid) if uid else {}
        name = html.escape(_lb_name(uid, u_data))
        badge = _rank_badge_html(index, rank_resolved)
        crown = f" {_lb_icon('crown')}" if index == 1 else ""
        out.append(f"{badge}{crown} {name}")
        out.append(f"└ {_lb_icon('otp_count')} {count} OTPs")
    out.append(line)

    if chat_id is not None:
        viewer_rank = 0
        viewer_count = 0
        for i, (uid, count) in enumerate(full_board, 1):
            if str(uid) == str(chat_id):
                viewer_rank = i
                viewer_count = count
                break
        if viewer_rank:
            out.append(f"{_lb_icon('user')} <i>You received {viewer_count} OTPs today (Rank {viewer_rank}).</i>")
        else:
            out.append(f"{_lb_icon('user')} <i>You have not received any OTP today.</i>")

    out.append(f"{_lb_icon('update')} <i>Updated {now_str} — refreshes every 60s.</i>")

    text = render_body_text(NL.join(out))
    keyboard = {"inline_keyboard": [
        [{"text": "Refresh", "icon_custom_emoji_id": "5350710934992069206", "callback_data": "leaderboard_refresh"}],
        [{"text": "CLOSE", "icon_custom_emoji_id": "4956337889593000947", "callback_data": "close_msg", "style": "danger"}],
    ]}
    return text, keyboard

def build_top_balance_ui():
    """Top 10 users by wallet balance, ranked 1 to 10."""
    NL = chr(10)
    try:
        ranked = sorted(
            local_users_db.items(),
            key=lambda kv: float((kv[1] or {}).get("balance", 0) or 0),
            reverse=True,
        )[:10]
    except Exception:
        ranked = []
    # PNV19: hardcoded <tg-emoji> tag here instead of a bare Unicode char -
    # this screen was silently showing the 1xBet logo because this bot's
    # Premium Emoji "body emoji" map has the plain money-bag char globally
    # remapped to 1xBet's icon; embedding the tag explicitly bypasses that
    # global (mismapped) substitution for just this screen.
    money_emoji = '<tg-emoji emoji-id="6170011680831969294">\U0001F4B0</tg-emoji>'
    out = ["\u2796" * 10, f"\u3008 {money_emoji} <b>TOP 10 BALANCE</b> \u3009", "\u2796" * 10]
    if not ranked:
        out.append("")
        out.append("<i>No users found.</i>")
    for index, (uid, u_data) in enumerate(ranked, 1):
        try:
            bal = float((u_data or {}).get("balance", 0) or 0)
        except (TypeError, ValueError):
            bal = 0.0
        display_name, _username = _user_identity_from_data(uid, u_data or {})
        label = f"{index}\ufe0f\u20e3" if index < 10 else "\U0001F522"
        out.append("")
        out.append(f"{label} \U0001F464 <b>{html.escape(str(display_name))}</b>")
        out.append(f"   {money_emoji} <b>{bal:.2f} \u09F3</b>  |  \U0001F194 <code>{uid}</code>")
    keyboard = [[{
        "text": "Refresh",
        "icon_custom_emoji_id": "5420155432272438703",
        "callback_data": "um_refresh_top_bal",
    }, {
        "text": "Back",
        "icon_custom_emoji_id": "5267490665117275176",
        "callback_data": "user_management",
    }]]
    return render_body_text(NL.join(out)), {"inline_keyboard": keyboard}

def menu_design_list_keyboard():
    return {"inline_keyboard": [
        [{"text": "Edit /start Menu", "icon_custom_emoji_id": "5395444784611480792", "callback_data": "md_edit_start"}],
        [{"text": "Edit GET NUMBER", "icon_custom_emoji_id": "6217644551771790254", "callback_data": "md_edit_get_number"}],
        [{"text": "Edit Select Country", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "md_edit_select_country"}],
        [{"text": "Edit TRAFFIC", "icon_custom_emoji_id": "5353032893096567467", "callback_data": "md_edit_traffic"},
         {"text": "Edit Refer", "icon_custom_emoji_id": "5420396762189831222", "callback_data": "md_edit_refer"}],
        [{"text": "Edit SUPPORT", "icon_custom_emoji_id": "5420145051336485498", "callback_data": "md_edit_support", "style": "danger"}],
        [{"text": "Reset Defaults", "icon_custom_emoji_id": "5192812028632274956", "callback_data": "md_reset_defaults"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}]
    ]}

def menu_edit_options_keyboard(menu_key):
    return {"inline_keyboard": [
        [{"text": "Edit Body (Text)", "icon_custom_emoji_id": "5395444784611480792", "callback_data": f"md_text_{menu_key}"}],
        [{"text": "Edit Inline Buttons", "icon_custom_emoji_id": "5420155432272438703", "callback_data": f"md_btns_{menu_key}"}],
        [{"text": "Back to Menus", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "menu_design_list", "style": "danger"}]
    ]}

def menu_buttons_list_keyboard(menu_key):
    kb = []
    btns = bot_settings["custom_messages"].get(menu_key, {}).get("buttons", [])
    for idx, btn in enumerate(btns):
        kb.append([{"text": f"Del: {btn['text']}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"md_delbtn_{menu_key}_{idx}", "style": "danger"}])
    kb.append([{"text": "Add Inline Button", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"md_addbtn_{menu_key}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"md_edit_{menu_key}"}])
    return {"inline_keyboard": kb}

def emoji_settings_keyboard():
    # PNV04: "Add by ID" (no Premium account needed) + BODY emoji export.
    return {"inline_keyboard": [
        [{"text": "Upload Flags (TXT)", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "up_flags_txt"},
         {"text": "Download Flags", "icon_custom_emoji_id": "5257969839313526622", "callback_data": "dl_flags_txt"}],
        [{"text": "Upload Services (TXT)", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "up_apps_txt"},
         {"text": "Download Services", "icon_custom_emoji_id": "5257969839313526622", "callback_data": "dl_apps_txt"}],
        [{"text": "Add Single Emoji", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_single_emoji"},
         {"text": "Add by ID", "icon_custom_emoji_id": "5352862640592949843", "callback_data": "add_emoji_by_id"}],
        [{"text": "Download Body Emojis", "icon_custom_emoji_id": "5257969839313526622", "callback_data": "dl_body_txt"},
         {"text": "Delete All Flags", "icon_custom_emoji_id": "5422557736330106570", "callback_data": "del_all_flags", "style": "danger"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings", "style": "danger"}]
    ]}

def fj_settings_keyboard():
    status_text = 'ON' if bot_settings['fj_on'] else 'OFF'
    status_icon = "5352694861990501856" if bot_settings['fj_on'] else "5318840353510408444"
    kb = [[{"text": f"STATUS: {status_text}", "icon_custom_emoji_id": status_icon, "callback_data": "toggle_fj"}]]
    for idx, entry in enumerate(bot_settings["fj_channels"]):
        info = _get_fj_info(entry)
        ch_type = info.get("type", "channel")
        title = info.get("title", str(info.get("chat_id", "")))
        is_priv = info.get("is_private", False)
        type_tag = "Channel" if ch_type == "channel" else "Group"
        priv_tag = "Private" if is_priv else "Public"
        btn_label = f"{title} [{type_tag} | {priv_tag}]"
        kb.append([{"text": btn_label, "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"del_fj_{idx}", "style": "danger"}])
    kb.append([{"text": "Add Channel / Group", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_fj"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}])
    return {"inline_keyboard": kb}

def admin_settings_keyboard():
    kb = []
    for idx, adm in enumerate(bot_settings["admins"]):
        text_btn = f"Owner: {adm}" if adm == OWNER_ID else f"Delete: {adm}"
        icon_id = "5353032893096567467" if adm == OWNER_ID else "5420130255174145507"
        cb_data = "ignore" if adm == OWNER_ID else f"del_adm_{idx}"
        kb.append([{"text": text_btn, "icon_custom_emoji_id": icon_id, "callback_data": cb_data, "style": "danger"}])
    kb.append([{"text": "Add Admin", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_adm"}])
    kb.append([{"text": "Payment Admins", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "manage_payment_admins"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}])
    return {"inline_keyboard": kb}

def payment_admin_settings_keyboard():
    """PNV22 item 2: Payment Admins are a SEPARATE list from regular admins -
    only these users (or the Owner, if this list is empty) get withdrawal
    request DMs and can press Approve/Reject, on top of whatever regular
    admin access they may or may not separately have."""
    kb = []
    pay_admins = bot_settings.get("payment_admins") or []
    for idx, adm in enumerate(pay_admins):
        kb.append([{"text": f"Delete: {adm}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"del_pay_adm_{idx}", "style": "danger"}])
    kb.append([{"text": "Add Payment Admin", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_pay_adm"}])
    note = "ℹ️ Empty - withdrawals fall back to the Owner only." if not pay_admins else f"✅ {len(pay_admins)} payment admin(s) configured."
    kb.append([{"text": note, "callback_data": "ignore"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_admins", "style": "danger"}])
    return {"inline_keyboard": kb}

def otp_groups_list_keyboard():
    _normalize_otp_forward_groups()
    kb = [[{"text": "Edit OTP Button Link", "icon_custom_emoji_id": "5420517437885943844", "callback_data": "edit_otp_link"}]]
    for idx, fg in enumerate(bot_settings["fw_groups"]):
        kb.append([{"text": f"Group: {fg['chat_id']}", "icon_custom_emoji_id": "5193063022226086560", "callback_data": f"manage_fw_{idx}"}])
    kb.append([{"text": "Set OTP Forward Group", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_fw"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings", "style": "danger"}])
    return {"inline_keyboard": kb}

def stock_menu_keyboard():
    # PNV26 item 9: Pending Withdrawals moved OUT of this submenu - it's now
    # a direct row on the root Admin Panel (see admin_panel_keyboard()).
    return {"inline_keyboard": [
        [{"text": "Upload Number", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "upload_num"},
         {"text": "Delete files", "icon_custom_emoji_id": "5422557736330106570", "callback_data": "delete_files", "style": "danger"}],
        [{"text": "Used (OTP)", "icon_custom_emoji_id": "5352694861990501856", "callback_data": "show_used"},
         {"text": "Unused (No OTP)", "icon_custom_emoji_id": "5352597830089347330", "callback_data": "show_unused"}],
        [{"text": "Status", "icon_custom_emoji_id": "5352877703043258544", "callback_data": "stock_status"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]
    ]}

def stock_pending_withdrawals_keyboard():
    """PNV22 item 15: one row per pending withdrawal request, tap to view/act."""
    kb = []
    for req_id, req_data in reversed(list(pending_withdrawals.items())):
        uid = req_data.get("user_id", "?")
        amount = req_data.get("amount", 0)
        method = req_data.get("method", "?")
        kb.append([{
            "text": f"{req_id} • {amount}৳ • {method} • {uid}",
            "callback_data": f"stock_wd_view_{req_id}",
        }])
    if not pending_withdrawals:
        kb.append([{"text": "No pending withdrawals", "callback_data": "ignore"}])
    # PNV26 item 9: Back now returns to the root Admin Panel (this screen is
    # no longer reached through Stock).
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}])
    return {"inline_keyboard": kb}

def _label_iso_from_stock(label):
    """ISO of a stock country label, taken from the real numbers' country code
    (any service). Label spelling (styled fonts, 'Xd1' suffixes, 'Ind') is
    irrelevant this way."""
    lbl = str(label or "").strip().upper()
    for b in number_batches.values():
        if (isinstance(b, dict) and b.get("numbers")
                and str(b.get("country", "")).strip().upper() == lbl):
            iso = _cm_iso_of(_cm_num_str(b["numbers"][0]))
            if iso and iso != "XX":
                return iso
    return "XX"

def _label_flag_name(label):
    """(emoji char, ISO, display name, premium id) for a stock country label."""
    import unicodedata as _ud
    raw = str(label or "UNKNOWN")
    # Styled letters (e.g. mathematical bold-italic) -> plain ASCII, so names match.
    c = _ud.normalize("NFKC", raw).strip().upper()
    iso = _label_iso_from_stock(raw)
    if iso != "XX":
        char, name, eid = _iso_flag_name(iso)
        return char, iso, name, eid
    for code, data in (bot_settings.get("premium_flags") or {}).items():
        if str(data.get("name", "")).upper() == c:
            return data.get("char", chr(0x1F30D)), str(data.get("iso", "XX")).upper(), _short_country_name(data.get("name", c.title())), data.get("id")
    for dc, info in COUNTRY_DB.items():
        if info["name"].upper() == c:
            return get_flag_emoji(info["iso"]), info["iso"], info["name"], None
    return chr(0x1F30D), "XX", _short_country_name(c.title()), None

_WAITING_HDR_LEAD_ID = "5850526539904453814"
_WAITING_HDR_TRAIL_ID = "6046412391887935443"

def _waiting_for_otp_header(service, country):
    """Number-screen header (reference design):
      📘 𝙁𝙖𝙘𝙚-𝘽𝙤𝙤𝙠 : 𝙂𝙀𝙍𝙈𝘼𝙉𝙔 𝘿𝙀 🇩🇪
      ⏳𝙒𝙖𝙞𝙩 𝙃𝙚𝙧𝙚….𝙊𝙏𝙋 𝘾𝙤𝙢𝙞𝙣𝙜 𝙎𝙤𝙤𝙣🔔
    Service and country name in English, bold-italic font."""
    app_full_name, prem_app_html = get_service_info_html(service)
    flag_char, _iso, country_name, prem_flag_id = _label_flag_name(country)
    _ci = _country_info(service, country)
    flag_char = _ci["flag_char"]
    prem_flag_id = _ci["flag_id"]
    country_name = _ci["name"]
    _iso = _ci["iso"]
    if _iso == "XX" and str(country).strip().isdigit():
        flag_char, _iso, prem_flag_id = get_flag_info_from_num(str(country))
        country_name = f"+{country}"
    flag_html = (
        f'<tg-emoji emoji-id="{prem_flag_id}">{flag_char}</tg-emoji>'
        if prem_flag_id and _premium_on() else flag_char
    )
    iso_part = f" {_iso.upper()}" if _iso and _iso != "XX" else ""
    line1 = (f"{prem_app_html} {math_sans_bold_italic(app_full_name)} : "
             f"{math_sans_bold_italic(str(country_name).upper() + iso_part)} {flag_html}")
    _wait_icon = '<tg-emoji emoji-id="5888463406209437075">⏳</tg-emoji>' if _premium_on() else "⏳"
    _dots_icon = '<tg-emoji emoji-id="5116468787377341336">✨</tg-emoji>' if _premium_on() else "✨"
    line2 = f"{_wait_icon}{math_sans_bold_italic('Wait Here')}{_dots_icon}{math_sans_bold_italic('OTP Coming Soon')}🔔"
    return render_body_text(f"{line1}\n{line2}")

def build_stock_status():
    """Live stock panel: uploaded / used / available per country + OTP received.

    One number = one user forever: claimed numbers leave the stock and are
    never reused, so each stock file keeps permanent uploaded/used counters
    for this screen.  No recycle information is shown.
    """
    NL = chr(10)
    per = {}
    total_uploaded = 0
    total_used = 0
    total_avail = 0
    for bb in number_batches.values():
        if not isinstance(bb, dict):
            continue
        c = (bb.get("country") or "UNKNOWN").upper()
        st = per.setdefault(c, {"uploaded": 0, "used": 0, "avail": 0})
        nums = bb.get("numbers", []) or []
        try:
            used_c = int(bb.get("used", 0) or 0)
        except (TypeError, ValueError):
            used_c = 0
        try:
            uploaded_c = int(bb.get("uploaded", 0) or 0)
        except (TypeError, ValueError):
            uploaded_c = 0
        if not uploaded_c:
            uploaded_c = len(nums) + used_c
        st["uploaded"] += uploaded_c
        st["used"] += used_c
        st["avail"] += len(nums)
    # PNV04: OTP counts come from each batch's own ledger (unique numbers).
    total_otps = 0
    otp_per_label = {}
    for bb in number_batches.values():
        if not isinstance(bb, dict):
            continue
        _bc = (bb.get("country") or "UNKNOWN").upper()
        _bo = len(bb.get("otp_nums", []) or [])
        otp_per_label[_bc] = otp_per_label.get(_bc, 0) + _bo
        total_otps += _bo
    for st in per.values():
        total_uploaded += st["uploaded"]
        total_used += st["used"]
        total_avail += st["avail"]
    RULE = chr(0x2501) * 20
    out = [RULE, f"\U0001f4ca <b>{BOT_USERNAME or 'BOT'}</b> \u2014 NUMBER STOCK",
           f"\U0001f4e6 <b>Stock:</b> {total_uploaded}   \u2705 <b>Used:</b> {total_used}   \U0001f511 <b>OTPs:</b> {total_otps}",
           f"\U0001f7e9 <b>Available:</b> {total_avail}   \U0001f4c1 <b>Files:</b> {len(number_batches)}",
           "\U0001f30d <b>PER COUNTRY</b>", (chr(0x2014) + " ") * 11]
    for label, st in sorted(per.items(), key=lambda x: x[1]["uploaded"], reverse=True):
        char, iso, name, eid = _label_flag_name(label)
        flag_html = f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>' if (eid and _premium_on()) else char
        otps = otp_per_label.get(label, 0)
        out.append(f"{flag_html} <b>{name} ({iso})</b>")
        out.append(f"   \U0001f4e6 {st['uploaded']} stock \u2022 \u2705 {st['used']} used \u2022 \U0001f7e9 {st['avail']} avail")
        out.append(f"   \U0001f511 {otps} OTPs")
        out.append("")
    if not per:
        out.append("<i>No local stock uploaded yet.</i>")
        out.append("")
    out.append(RULE)
    out.append(f"\U0001f511 <b>TOTAL OTP RECEIVED (CURRENT STOCK):</b> {total_otps}")
    kb = {"inline_keyboard": [[{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703", "callback_data": "stock_status"}, {"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_stock", "style": "danger"}]]}
    return render_body_text(NL.join(out)), kb

def nexa_control_keyboard():
    return {"inline_keyboard": [
        [{"text": "Add Nexa Key", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_nexa_key"},
         {"text": "View/Del Keys", "icon_custom_emoji_id": "5422557736330106570", "callback_data": "view_nexa_keys", "style": "danger"}],
        [{"text": "Manage Nexa Services", "icon_custom_emoji_id": "5192739271886282680", "callback_data": "manage_nexa_srv"}],
        [{"text": "Search Country", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "nexa_search_country"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}]
    ]}

def specific_fw_group_keyboard(idx):
    group = bot_settings["fw_groups"][idx]
    kb = []
    for b_idx, btn in enumerate(group.get("buttons", [])):
        kb.append([{"text": f"Del: {btn['text']}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"del_fwbtn_{idx}_{b_idx}", "style": "danger"}])
    
    kb.append([{"text": "Add Inline Button", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"add_fwbtn_{idx}"}])
    kb.append([{"text": "Delete Entire Group", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"del_fw_{idx}", "style": "danger"}])
    kb.append([{"text": "Back to Groups", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_otp_groups"}])
    return {"inline_keyboard": kb}

def build_database_ui():
    """PNV26 item 8: real MongoDB space used (dbStats), shown as both MB and
    % against a hardcoded 500MB total cap, plus a Download-full-backup
    button. Supersedes the earlier "full_backup JSON size" idea - the admin
    explicitly wants the live database footprint, not the size of one
    in-memory snapshot."""
    NL = chr(10)
    out = ["\u2501" * 17, "\U0001F5C3 <b>DATABASE</b>", "\u2501" * 17]
    try:
        stats = mongo_db.command("dbStats")
        used_bytes = stats.get("dataSize", 0) or 0
        used_mb = used_bytes / (1024 * 1024)
        pct = (used_mb / DB_TOTAL_CAP_MB) * 100 if DB_TOTAL_CAP_MB else 0
        filled = int(min(10, max(0, round(pct / 10))))
        bar = "\u25B0" * filled + "\u25B1" * (10 - filled)
        out.append(f"\U0001F4BE <b>{used_mb:.1f} MB / {DB_TOTAL_CAP_MB} MB used ({pct:.1f}%)</b>")
        out.append(bar)
        if pct >= 90:
            out.append("")
            out.append("\u26A0\uFE0F <i>Database space is almost full.</i>")
    except Exception as e:
        out.append(f"<i>Could not read live database stats: {html.escape(str(e))}</i>")
    out.append("\u2501" * 17)
    kb = [
        [{"text": "\u2B07\ufe0f Download Full Backup (.json)", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "db_download_backup"}],
        [{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703", "callback_data": "abhi_database"}],
        [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "abhi_control", "style": "danger"}],
    ]
    return render_body_text(NL.join(out)), {"inline_keyboard": kb}

def abhi_control_keyboard():
    w_status = "ON" if bot_settings["withdraw_on"] else "OFF"
    sup_status = "ON" if bot_settings.get("support_link") else "OFF"
    grp_status = "ON" if bot_settings.get("w_group") else "OFF"
    return {"inline_keyboard": [
        [{"text": f"WITHDRAW: {w_status}", "icon_custom_emoji_id": "5348469219761626211", "callback_data": "abhi_toggle_w"}],
        [{"text": f"MIN WITHDRAW: {bot_settings['min_withdraw']}", "icon_custom_emoji_id": "5352877703043258544", "callback_data": "abhi_min_w"},
         {"text": f"OTP REWARD: {bot_settings['otp_reward']}", "icon_custom_emoji_id": "6170133172571871701", "callback_data": "abhi_otp_r"}],
        [{"text": f"REFER REWARD: {bot_settings['refer_reward']}", "icon_custom_emoji_id": "5420396762189831222", "callback_data": "abhi_ref_r"},
         {"text": f"COOLDOWN: {bot_settings['cooldown']}s", "icon_custom_emoji_id": "5337172996211648018", "callback_data": "abhi_cool"}],
        [{"text": f"NUM/REQ: {bot_settings['num_req']}", "icon_custom_emoji_id": "6217644551771790254", "callback_data": "abhi_num_req"},
         {"text": f"NUM/SHARE: {bot_settings['num_share']}", "icon_custom_emoji_id": "5352862640592949843", "callback_data": "abhi_num_share"}],
        [{"text": f"SUPPORT LINK: {sup_status}", "icon_custom_emoji_id": "5420145051336485498", "callback_data": "abhi_sup_link"},
         {"text": "W. METHODS", "icon_custom_emoji_id": "5190899075968441286", "callback_data": "manage_w_methods"}],
        [{"text": f"BOT BIO: {'SET' if bot_settings.get('bot_bio') else 'EMPTY'}", "icon_custom_emoji_id": "5420145051336485498", "callback_data": "abhi_bot_bio"}],
        [{"text": f"W. GROUP: {grp_status}", "icon_custom_emoji_id": "5420517437885943844", "callback_data": "abhi_w_group"},
         {"text": "BACK", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings", "style": "danger"}],
        [{"text": "🌍 Country OTP Reward", "icon_custom_emoji_id": "5352877703043258544", "callback_data": "cor_list"}],
        [{"text": f"✨ Premium Emoji: {'ON ✅' if bot_settings.get('premium_emoji_on') else 'OFF ❌'}", "icon_custom_emoji_id": "5352552689983067014", "callback_data": "abhi_toggle_prem_emoji", "style": "danger"}],
        # PNV26 item 8: real MongoDB space used (dbStats) vs. a hardcoded 500MB cap.
        [{"text": "\U0001F5C3 Database", "icon_custom_emoji_id": "5352721946054268944", "callback_data": "abhi_database"}],
    ]}

WM_DEFAULT_ICON = "5190899075968441286"

def _wm_cfg(method):
    """Per-method admin settings: {"on": bool, "id": premium emoji id or ""}."""
    store = bot_settings.setdefault("wm_cfg", {})
    for m in ALLOWED_WITHDRAWAL_METHODS:
        if m.casefold() == str(method).strip().casefold():
            return store.setdefault(m, {"on": True, "id": ""})
    return {"on": False, "id": ""}

def _wm_on(method):
    return bool(_wm_cfg(method).get("on", True))

def _wm_icon(method):
    return _wm_cfg(method).get("id") or WM_DEFAULT_ICON

def w_methods_keyboard():
    # The three methods stay fixed (no add/delete), but the admin can turn each
    # one ON/OFF for users and change its premium emoji.
    kb = []
    for i, method in enumerate(ALLOWED_WITHDRAWAL_METHODS):
        on = _wm_on(method)
        kb.append([
            {"text": f"{'✅' if on else '❌'} {method}: {'ON' if on else 'OFF'}",
             "icon_custom_emoji_id": _wm_icon(method),
             "callback_data": f"wmt_{i}"},
            {"text": "Change Emoji", "icon_custom_emoji_id": "5352552689983067014",
             "callback_data": f"wme_{i}"},
        ])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "abhi_control", "style": "danger"}])
    return {"inline_keyboard": kb}

_WM_TEXT = ("💳 <b>WITHDRAWAL METHODS</b>\n\n"
            "Tap a method to turn it ON/OFF for users.\n"
            "Tap <b>Change Emoji</b> to set its premium emoji.")

def country_otp_rewards_keyboard():
    """Show existing country-specific OTP rewards with delete buttons.

    PNV25 item 4: an entry can now be a flat number OR a nested
    {service: rate} dict (same upgrade as OTP Work Rate), so this uses the
    shared _owr_summary_label() formatter for both tables."""
    cor = bot_settings.get("country_otp_rewards", {})
    kb = []
    for iso, entry in sorted(cor.items()):
        country_name = _owr_country_name(iso)
        flag = get_flag_emoji(iso)
        kb.append([
            {"text": f"{flag} {country_name}: {_owr_summary_label(entry)}", "callback_data": f"cor_country_{iso}"},
            {"text": "🗑 Delete", "callback_data": f"cor_del_{iso}", "style": "danger"}
        ])
    kb.append([{"text": "➕ Add Country Reward", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "cor_add_p0"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "abhi_control", "style": "danger"}])
    return {"inline_keyboard": kb}

def cor_add_keyboard(page=0):
    """Paginated list of countries to pick for setting OTP reward."""
    all_entries = sorted(COUNTRY_DB.items(), key=lambda x: x[1]["name"])
    page_size = 15
    total_pages = (len(all_entries) + page_size - 1) // page_size
    start = page * page_size
    chunk = all_entries[start:start + page_size]
    kb = []
    for _, info in chunk:
        iso = info["iso"]
        name = info["name"]
        flag = get_flag_emoji(iso)
        existing = bot_settings.get("country_otp_rewards", {}).get(iso, "")
        label = f"{flag} {name}" + (f" ({_owr_summary_label(existing)})" if existing != "" else "")
        kb.append([{"text": label, "callback_data": f"cor_pick_{iso}"}])
    nav = []
    if page > 0:
        nav.append({"text": "◀ Prev", "callback_data": f"cor_add_p{page-1}"})
    if page < total_pages - 1:
        nav.append({"text": "Next ▶", "callback_data": f"cor_add_p{page+1}"})
    if nav:
        kb.append(nav)
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cor_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def cor_country_keyboard(iso):
    """PNV25 item 4: per-service rate manager for ONE country in the
    REGULAR Country OTP Reward table - mirrors owr_country_keyboard() so
    normal (non-OTP-WORK) numbers can finally have a real per-service rate
    instead of always falling back to the flat global default."""
    cor = bot_settings.get("country_otp_rewards", {})
    entry = cor.get(iso.upper())
    kb = []
    if isinstance(entry, dict):
        for svc, rate in sorted(entry.items()):
            kb.append([
                {"text": f"{svc}: {rate} ৳", "callback_data": "ignore"},
                {"text": "🗑", "callback_data": f"cor_srv_del_{iso}_{_pack_callback_value(svc)}", "style": "danger"},
            ])
    elif entry is not None:
        kb.append([{"text": f"(legacy) ALL SERVICES: {entry} ৳", "callback_data": "ignore"}])
    kb.append([{"text": "➕ Add/Edit Service Rate", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"cor_srv_pick_{iso}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cor_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def cor_service_pick_keyboard(iso):
    """PNV25 item 4: pick which service this country's custom reward applies
    to - every service actually uploaded for this country's stock, plus
    DEFAULT (applies to any other service of this country)."""
    kb = []
    row = []
    for svc in get_services_for_iso(iso):
        row.append({"text": svc, "callback_data": f"cor_srv_{iso}_{_pack_callback_value(svc)}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([{"text": "⭐ DEFAULT (any other service)", "callback_data": f"cor_srv_{iso}_{_pack_callback_value('DEFAULT')}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"cor_country_{iso}", "style": "danger"}])
    return {"inline_keyboard": kb}

def _owr_country_name(iso):
    for _, info in COUNTRY_DB.items():
        if info.get("iso", "").upper() == str(iso).upper():
            return _short_country_name(info.get("name", iso))
    return iso

def _owr_summary_label(entry):
    """Short one-line summary of a country's otp_work_country_rewards entry,
    for the owr_list row (PNV22 item 10: entry may be a legacy flat number
    OR the new nested {service: rate} dict)."""
    if isinstance(entry, dict):
        if not entry:
            return "no rates set"
        return ", ".join(f"{k}: {v}৳" for k, v in sorted(entry.items()))
    return f"{entry} ৳ (all services)"

def otp_work_country_rewards_keyboard():
    """OTP WORK's own per-country(+service) reward table - separate from the
    regular country_otp_rewards table above (PNV18 item 7: do not share the
    table). PNV22 item 10: each country row now opens a per-service manager."""
    owr = bot_settings.get("otp_work_country_rewards", {})
    kb = []
    for iso, entry in sorted(owr.items()):
        country_name = _owr_country_name(iso)
        flag = get_flag_emoji(iso)
        kb.append([
            {"text": f"{flag} {country_name}: {_owr_summary_label(entry)}", "callback_data": f"owr_country_{iso}"},
            {"text": "🗑 Delete", "callback_data": f"owr_del_{iso}", "style": "danger"}
        ])
    kb.append([{"text": "➕ Add Country Rate", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "owr_add_p0"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "extra_panel", "style": "danger"}])
    return {"inline_keyboard": kb}

def owr_add_keyboard(page=0):
    """Paginated list of countries to pick for setting an OTP-WORK reward."""
    all_entries = sorted(COUNTRY_DB.items(), key=lambda x: x[1]["name"])
    page_size = 15
    total_pages = (len(all_entries) + page_size - 1) // page_size
    start = page * page_size
    chunk = all_entries[start:start + page_size]
    kb = []
    for _, info in chunk:
        iso = info["iso"]
        name = info["name"]
        flag = get_flag_emoji(iso)
        existing = bot_settings.get("otp_work_country_rewards", {}).get(iso, "")
        label = f"{flag} {name}" + (f" ({_owr_summary_label(existing)})" if existing != "" else "")
        kb.append([{"text": label, "callback_data": f"owr_pick_{iso}"}])
    nav = []
    if page > 0:
        nav.append({"text": "◀ Prev", "callback_data": f"owr_add_p{page-1}"})
    if page < total_pages - 1:
        nav.append({"text": "Next ▶", "callback_data": f"owr_add_p{page+1}"})
    if nav:
        kb.append(nav)
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "owr_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def owr_country_keyboard(iso):
    """PNV22 item 10: per-service rate manager for ONE country - lists every
    service that already has a custom rate for this country, plus a way to
    add/edit more services or set one default rate for every service."""
    owr = bot_settings.get("otp_work_country_rewards", {})
    entry = owr.get(iso.upper())
    kb = []
    if isinstance(entry, dict):
        for svc, rate in sorted(entry.items()):
            kb.append([
                {"text": f"{svc}: {rate} ৳", "callback_data": "ignore"},
                {"text": "🗑", "callback_data": f"owr_srv_del_{iso}_{_pack_callback_value(svc)}", "style": "danger"},
            ])
    elif entry is not None:
        kb.append([{"text": f"(legacy) ALL SERVICES: {entry} ৳", "callback_data": "ignore"}])
    kb.append([{"text": "➕ Add/Edit Service Rate", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"owr_srv_pick_{iso}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "owr_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def owr_service_pick_keyboard(iso):
    """PNV22 item 10: pick which service this country's custom rate applies
    to - every service seen in an OTP-WORK batch, plus DEFAULT (applies to
    any service of this country with no more specific rate of its own)."""
    kb = []
    row = []
    services = get_otp_work_services() or []
    for svc in services:
        row.append({"text": svc, "callback_data": f"owr_srv_{iso}_{_pack_callback_value(svc)}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([{"text": "⭐ DEFAULT (any other service)", "callback_data": f"owr_srv_{iso}_{_pack_callback_value('DEFAULT')}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"owr_country_{iso}", "style": "danger"}])
    return {"inline_keyboard": kb}

def service_limit_list_keyboard():
    """PNV22 item 11: countries that currently have ≥1 service on the
    Service Limit list (OTP delivered, reward skipped for that service)."""
    limits = bot_settings.get("service_limits", {})
    kb = []
    for iso, services in sorted(limits.items()):
        if not services:
            continue
        country_name = _owr_country_name(iso)
        flag = get_flag_emoji(iso)
        summary = ", ".join(sorted(services))
        kb.append([
            {"text": f"{flag} {country_name}: {summary}", "callback_data": f"svclim_country_{iso}"},
            {"text": "🗑 Delete", "callback_data": f"svclim_del_country_{iso}", "style": "danger"},
        ])
    kb.append([{"text": "➕ Add Country", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "svclim_add_p0"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "extra_panel", "style": "danger"}])
    return {"inline_keyboard": kb}

def service_limit_add_keyboard(page=0):
    """PNV25 item 6: only countries that currently HAVE numbers in stock are
    listed here (derived from the numbers themselves, see
    get_isos_with_stock()) - previously this showed every country in the
    world, most with no stock at all, making the right one hard to find."""
    stock_isos = get_isos_with_stock()
    all_entries = sorted(
        (info for info in COUNTRY_DB.values() if info["iso"] in stock_isos),
        key=lambda x: x["name"]
    )
    # de-dup (COUNTRY_DB is keyed by dial code, so one ISO can repeat)
    seen_iso = set()
    dedup_entries = []
    for info in all_entries:
        if info["iso"] not in seen_iso:
            seen_iso.add(info["iso"])
            dedup_entries.append(info)
    all_entries = dedup_entries
    page_size = 15
    total_pages = max(1, (len(all_entries) + page_size - 1) // page_size)
    start = page * page_size
    chunk = all_entries[start:start + page_size]
    kb = []
    if not chunk:
        kb.append([{"text": "No numbers in stock right now", "callback_data": "ignore"}])
    for info in chunk:
        iso = info["iso"]
        name = info["name"]
        flag = get_flag_emoji(iso)
        kb.append([{"text": f"{flag} {name}", "callback_data": f"svclim_pick_{iso}"}])
    nav = []
    if page > 0:
        nav.append({"text": "◀ Prev", "callback_data": f"svclim_add_p{page-1}"})
    if page < total_pages - 1:
        nav.append({"text": "Next ▶", "callback_data": f"svclim_add_p{page+1}"})
    if nav:
        kb.append(nav)
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "svclim_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def service_limit_country_keyboard(iso):
    """Services currently limited for ONE country, plus a way to add more."""
    limits = bot_settings.get("service_limits", {})
    services = limits.get(iso.upper(), [])
    kb = []
    for svc in sorted(services):
        kb.append([
            {"text": f"🚫 {svc}", "callback_data": "ignore"},
            {"text": "🗑", "callback_data": f"svclim_del_{iso}_{_pack_callback_value(svc)}", "style": "danger"},
        ])
    kb.append([{"text": "➕ Add Service", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"svclim_addsvc_{iso}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "svclim_list", "style": "danger"}])
    return {"inline_keyboard": kb}

def service_limit_service_pick_keyboard(iso):
    """PNV25 item 6: tap-to-pick list of services actually uploaded for this
    country's stock - replaces free-text entry, which was the real cause of
    Service Limit silently not matching (exact-string mismatch, e.g. typing
    "tik tok" instead of "TIKTOK"). A manual-entry fallback stays available
    for a brand not yet seen in stock."""
    limits = bot_settings.get("service_limits", {})
    already = set(limits.get(iso.upper(), []))
    kb = []
    row = []
    for svc in get_services_for_iso(iso):
        if svc in already:
            continue
        row.append({"text": svc, "callback_data": f"svclim_srv_{iso}_{_pack_callback_value(svc)}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([{"text": "✏️ Type Manually", "callback_data": f"svclim_typesvc_{iso}"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"svclim_country_{iso}", "style": "danger"}])
    return {"inline_keyboard": kb}

def _is_api_sms_panel(panel):
    """Return True for normal/custom SMS API providers.

    Older state files sometimes stored a custom provider type such as
    ``Fox SMS Panel`` instead of ``API Panel``.  Those providers still use
    the generic JSON SMS parser, so they must remain visible in the API/SMS
    management screen.
    """
    return str(panel.get("type", "API Panel")).strip() not in {
        "Auto Captcha Panel",
        "VoltX Panel",
        "GSP Panel",
    }


def typed_panels_list_keyboard(p_type):
    kb = []
    for idx, p in enumerate(bot_settings["panels"]):
        if p_type == "API Panel":
            if not _is_api_sms_panel(p):
                continue
        elif p.get("type", "API Panel") != p_type:
            continue
        panel_name = p.get("name") or f"SMS Panel {idx + 1}"
        panel_status = p.get("status", "OFF")
        action_text = f"Turn OFF {panel_name}" if panel_status == 'ON' else f"Turn ON {panel_name}"
        action_icon = "5318840353510408444" if panel_status == 'ON' else "5192812028632274956"
        icon_id = "5420155432272438703" 
        kb.append([
            {"text": action_text, "icon_custom_emoji_id": action_icon, "callback_data": f"tog_pnl_{idx}", "style": "danger"},
            {"text": panel_name, "icon_custom_emoji_id": icon_id, "callback_data": f"conf_pnl_{idx}"}
        ])
    if p_type == "API Panel": add_cb = "add_sms_panel"
    elif p_type == "VoltX Panel": add_cb = "add_voltx_panel"
    elif p_type == "GSP Panel": add_cb = "ignore"
    else: add_cb = "add_cpt_panel"
    if p_type == "API Panel": del_cb = "list_del_api"
    elif p_type == "VoltX Panel": del_cb = "list_del_voltx"
    elif p_type == "GSP Panel": del_cb = "list_del_gsp"
    else: del_cb = "list_del_cpt"
    if p_type != "GSP Panel":
        add_label = "➕ Add SMS/API Panel" if p_type == "API Panel" else "Add New Provider"
        kb.append([{"text": add_label, "icon_custom_emoji_id": "5420323438508155202", "callback_data": add_cb}])
    kb.append([{"text": "Delete Provider", "icon_custom_emoji_id": "5336944168944047463", "callback_data": del_cb, "style": "danger"}])
    kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_panels"}])
    return {"inline_keyboard": kb}

def panel_config_keyboard(idx):
    p = bot_settings["panels"][idx]
    
    kb = []
    action_text = "Turn OFF" if p['status'] == 'ON' else "Turn ON"
    action_icon = "5318840353510408444" if p['status'] == 'ON' else "5192812028632274956"
    kb.append([{"text": action_text, "icon_custom_emoji_id": action_icon, "callback_data": f"tog_pnl_{idx}", "style": "danger"}])
    
    if p["type"] == "VoltX Panel":
        kb.append([{"text": "🌐 Set Base URL", "icon_custom_emoji_id": "5336972142066047577", "callback_data": f"set_p_vbase_{idx}"}])
        kb.append([{"text": "🔑 Set API Key", "icon_custom_emoji_id": "5353022963132174959", "callback_data": f"set_p_vkey_{idx}"}])
        kb.append([{"text": "📥 Set GetNum URL", "icon_custom_emoji_id": "6217644551771790254", "callback_data": f"set_p_vgetnum_{idx}"}])
        kb.append([{"text": "📨 Set GetMsg URL", "icon_custom_emoji_id": "5395444784611480792", "callback_data": f"set_p_vgetmsg_{idx}"}])
        kb.append([{"text": "📊 Set Traffic URL", "icon_custom_emoji_id": "5352877703043258544", "callback_data": f"set_p_vtraf_{idx}"}])
        kb.append([{"text": "🔧 Manage VoltX Services", "icon_custom_emoji_id": "5192739271886282680", "callback_data": f"manage_vx_srv_{idx}"}])
    elif p["type"] not in ("Auto Captcha Panel", "GSP Panel"):
        rec_count_text = "All (Unlimited)" if p.get('records', 0) == 0 else str(p.get('records'))
        kb.append([{"text": "Set API URL", "icon_custom_emoji_id": "5420517437885943844", "callback_data": f"set_p_api_{idx}"}])
        kb.append([{"text": "Set Token", "icon_custom_emoji_id": "5353022963132174959", "callback_data": f"set_p_tok_{idx}"}])
        kb.append([{"text": "🌐 Full API (URL+Token)", "icon_custom_emoji_id": "5420517437885943844", "callback_data": f"set_p_fapi_{idx}"}])
        kb.append([{"text": f"Set Records Count: {rec_count_text}", "icon_custom_emoji_id": "5192739271886282680", "callback_data": f"set_p_rec_{idx}"}])
        
    if p["type"] == "GSP Panel":
        _gk_show = str(p.get("gsp_key", ""))
        _gk_show = (_gk_show[:4] + "****" + _gk_show[-4:]) if len(_gk_show) > 8 else "None"
        kb.append([{"text": f"🔗 {p.get('gsp_url', GSP_PANEL_URL)}", "callback_data": "ignore"}])
        kb.append([{"text": f"🔑 Key: {_gk_show} | 📊 Records: {p.get('gsp_records', 25)} (1-200)", "callback_data": "ignore"}])
    kb.append([{"text": "Test Connection", "icon_custom_emoji_id": "5352694861990501856", "callback_data": f"test_p_conn_{idx}"}])
    
    if p.get("type") == "Auto Captcha Panel": back_data = "manage_cpt_panels"
    elif p.get("type") == "GSP Panel": back_data = "manage_gsp_panels"
    elif p.get("type") == "VoltX Panel": back_data = "manage_voltx_panels"
    else: back_data = "manage_api_panels"
    kb.append([{"text": "Back to Providers", "icon_custom_emoji_id": "5267490665117275176", "callback_data": back_data, "style": "danger"}])
    return {"inline_keyboard": kb}

def _iso_flag_name(iso):
    """(emoji char, Country Name, premium id) for a 2-letter ISO code."""
    iso = str(iso or "XX").upper()
    for code, data in (bot_settings.get("premium_flags") or {}).items():
        if str(data.get("iso", "")).upper() == iso:
            return data.get("char", chr(0x1F30D)), _short_country_name(data.get("name", iso)), data.get("id")
    for dc, info in COUNTRY_DB.items():
        if info["iso"] == iso:
            return get_flag_emoji(iso), _short_country_name(info["name"]), None
    return chr(0x1F30D), iso, None

def _dhaka_hm():
    """Current Asia/Dhaka time as HH:MM AM/PM (for the 'Update' line)."""
    now = datetime.now(ZoneInfo("Asia/Dhaka")) if ZoneInfo else datetime.now()
    return now.strftime("%I:%M %p")

def build_traffic_ui():
    """Last 10 Minute Live Traffic: service-first, per-country OTP count with
    battery badges. Buttons: Refresh (full width), then Close."""
    global recent_traffic
    NL = chr(10)
    current_time = time.time()
    recent_traffic = [t for t in recent_traffic if current_time - t.get("time", 0) <= 3600]
    window = [t for t in recent_traffic if current_time - t.get("time", 0) <= 600]

    # service -> iso -> count
    stats = {}
    for t in window:
        srv = t.get("service") or "Unknown"
        iso = str(t.get("iso") or "XX").upper()
        stats.setdefault(srv, {})
        stats[srv][iso] = stats[srv].get(iso, 0) + 1

    line = "\u2501" * 17
    out = [f"{PEM['rocket']} <b>Last 10 Minute Live Traffic</b>", line]
    if not stats:
        out.append("<i>No OTP received in the last 10 minutes.</i>")
    else:
        srv_list = sorted(stats.items(), key=lambda x: sum(x[1].values()), reverse=True)
        for srv, countries in srv_list:
            app_full_name, prem_app_html = get_service_info_html(srv)
            out.append(f"{prem_app_html} <b>{app_full_name}</b>")
            out.append("\u2500" * 19)
            c_list = sorted(countries.items(), key=lambda x: x[1], reverse=True)[:7]
            for iso, count in c_list:
                char, name, eid = _iso_flag_name(iso)
                flag_html = f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>' if (eid and _premium_on()) else char
                if count < 20:
                    status_emoji = '<tg-emoji emoji-id="5370688996844249600">\U0001F50B</tg-emoji>'
                elif count < 30:
                    status_emoji = '<tg-emoji emoji-id="5370571641157853512">\U0001FAAB</tg-emoji>'
                else:
                    status_emoji = '<tg-emoji emoji-id="6035288349281884486">\U0001F51D</tg-emoji>'
                out.append(f"{flag_html} <b>{name}</b> \u2192 <b>{count}</b> OTP {status_emoji}")
            out.append("")
        if out and out[-1] == "":
            out.pop()
    out.append(line)
    out.append(f"{PEM['world']} Update {_dhaka_hm()}")

    kb = [[{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703",
            "callback_data": "refresh_traffic", "style": "primary"}]]
    for b in (bot_settings.get("custom_messages", {}).get("traffic", {}) or {}).get("buttons", []):
        if isinstance(b, dict) and b.get("text"):
            b_copy = b.copy()
            b_copy.pop("style", None)
            kb.append([b_copy])
    kb.append([{"text": "Close", "icon_custom_emoji_id": "5420130255174145507",
                "callback_data": "close_msg", "style": "danger"}])
    return render_body_text(NL.join(out)), {"inline_keyboard": kb}

def _stock_country_display(label):
    """(flag html, display name, ISO) for a stock country label."""
    if len(label) == 2 and label.isalpha() and label in {i.get("iso") for i in COUNTRY_DB.values()}:
        char, name, eid = _iso_flag_name(label)
        iso = label
    else:
        char, iso, name, eid = _label_flag_name(label)
    flag_html = f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>' if (eid and _premium_on()) else char
    return flag_html, name, iso

def build_stock_avail_ui():
    """Available Services: per service, the countries that have stock and how many
    numbers are left. Single Close button underneath."""
    NL = chr(10)
    services = {}  # service -> {country label -> count}
    for bb in number_batches.values():
        if not isinstance(bb, dict):
            continue
        nums = bb.get("numbers", []) or []
        if not nums:
            continue
        iso = _cm_iso_of(_cm_num_str(nums[0]))
        label = iso if iso != "XX" else (bb.get("country") or "UNKNOWN").upper()
        srv = str(bb.get("service") or "Unknown").strip() or "Unknown"
        services.setdefault(srv, {})
        services[srv][label] = services[srv].get(label, 0) + len(nums)

    line = "\u2501" * 17
    out = [f"{PEM['file']} <b>AVAILABLES NUMBER STOCKS</b>", line]
    if not services:
        out.append("<i>No numbers in stock right now.</i>")
    else:
        srv_list = sorted(services.items(), key=lambda x: sum(x[1].values()), reverse=True)
        for srv, countries in srv_list:
            app_full_name, prem_app_html = get_service_info_html(srv)
            out.append(f"{prem_app_html} <b>{app_full_name}</b> - {len(countries)} Countries")
            out.append("\u2500" * 19)
            for label, count in sorted(countries.items(), key=lambda x: x[1], reverse=True):
                flag_html, name, _iso = _stock_country_display(label)
                out.append(f"\u2514 {flag_html} {name} \u2192 <b>{count}</b> available")
            out.append("")
        if out and out[-1] == "":
            out.pop()
    out.append(line)
    out.append(f"{PEM['world']} Update {_dhaka_hm()}")

    kb = [[{"text": "Close", "icon_custom_emoji_id": "5420130255174145507",
            "callback_data": "close_msg", "style": "danger"}]]
    return render_body_text(NL.join(out)), {"inline_keyboard": kb}

def finalize_number_upload(chat_id, is_otp_work=False, prompt_msg_id=None):
    """Finish admin .txt stock upload after platform/country/OTP-WORK choice."""
    global total_uploaded_stats
    try:
        if prompt_msg_id:
            edit_message(chat_id, prompt_msg_id, render_body_text("⌛ <i>Processing upload...</i>"))
    except Exception:
        pass

    if chat_id not in temp_data:
        send_message(chat_id, render_body_text(f"{PEM['no']} Upload session expired."), reply_markup=main_menu(chat_id))
        user_states.pop(chat_id, None)
        return

    country = temp_data[chat_id].get("country")
    service = temp_data[chat_id].get("service")
    raw_numbers = temp_data[chat_id].get("numbers", [])

    clean_nums = []
    existing_keys = {
        _number_key(item.get("num", ""))
        for batch in number_batches.values()
        for item in (batch.get("numbers", []) if isinstance(batch, dict) else [])
        if isinstance(item, dict) and _number_key(item.get("num", ""))
    }
    # RAJU: numbers that were already USED/ASSIGNED may be re-uploaded as fresh
    # stock. Only numbers still physically sitting in stock count as duplicates.
    seen_in_upload = set()
    skipped_duplicates = 0
    for num in raw_numbers:
        clean = _clean_number(num)
        key = _number_key(clean)
        if not key or key in existing_keys or key in seen_in_upload:
            skipped_duplicates += 1
            continue
        seen_in_upload.add(key)
        clean_nums.append(clean)

    if not clean_nums:
        send_message(
            chat_id,
            render_body_text(
                f"{PEM['no']} No new numbers were added. "
                f"{skipped_duplicates} duplicate/invalid number(s) were skipped."
            ),
            reply_markup=main_menu(chat_id),
        )
        user_states.pop(chat_id, None)
        temp_data.pop(chat_id, None)
        return

    batch_id = str(uuid.uuid4())[:8]
    with _number_allocation_lock:
        new_keys = {_number_key(number) for number in clean_nums}
        used_numbers_list[:] = [
            number for number in used_numbers_list
            if _number_key(number) not in new_keys
        ]
        for mapping in (local_assigned_numbers, nexa_assigned_numbers, voltx_assigned_numbers):
            for stored in list(mapping):
                if _number_key(stored) in new_keys:
                    del mapping[stored]
        # RAJU: a re-uploaded number must be a brand-new stock number everywhere.
        # Clear the fast consumed-cache, the used-timestamps and any
        # "recently expired" owner records so nothing removes it later.
        _invalidate_consumed_cache()
        for _k in new_keys:
            used_numbers_timestamps.pop(_k, None)
            try:
                _recently_expired_numbers.pop(_k, None)
            except Exception:
                pass
        number_batches[batch_id] = {
            "filename": temp_data[chat_id]["filename"],
            "service": service,
            "country": country,
            "otp_work": bool(is_otp_work),
            "otp_rate": temp_data[chat_id].get("otp_rate"),  # PNV22 item 8: per-batch rate override (None = use default)
            "otp_limit": temp_data[chat_id].get("otp_limit"),  # PNV26 item 12: max OTPs ONE number may ever deliver (None = unlimited)
            "otp_count_by_num": {},  # PNV26 item 12: number_key -> OTPs delivered so far, enforced against otp_limit
            "numbers": [{"num": n, "shares": 0, "used_by": []} for n in clean_nums],
            "uploaded": len(clean_nums),
            "used": 0,
            "used_keys": [],
            "otp_nums": [],
            "otp_received": 0,
        }
        total_uploaded_stats = sum(
            len(batch.get("numbers", []))
            for batch in number_batches.values()
            if isinstance(batch, dict)
        )
    save_db()
    _reset_batch_otp_counters(country)
    _rebuild_batch_index()

    duplicate_note = f"\n⚠️ Skipped duplicates/invalid: <b>{skipped_duplicates}</b>" if skipped_duplicates else ""
    otp_note = ""

    bcast_kb = {"inline_keyboard": [
        [{"text": "📢 Broadcast to ALL Members", "icon_custom_emoji_id": "5420517437885943844", "callback_data": f"upl_bcast_all_{batch_id}"}],
        [{"text": "👤 Admins Only", "icon_custom_emoji_id": "5352694861990501856", "callback_data": f"upl_bcast_admin_{batch_id}"}],
    ]}
    send_message(
        chat_id,
        render_body_text(
            f"{PEM['ok']} Numbers added to local stock!{duplicate_note}{otp_note}\n\n"
            f"📣 Who should be notified about this new stock?"
        ),
        reply_markup=bcast_kb,
    )

    user_states.pop(chat_id, None)
    temp_data.pop(chat_id, None)

def _get_dial_code_for_country(country_name):
    """Reverse lookup: country display name -> its COUNTRY_DB dial code."""
    c = str(country_name or "").strip().upper()
    for code, info in COUNTRY_DB.items():
        if str(info.get("name", "")).strip().upper() == c:
            return code
    return ""

def _common_number_prefix(nums, dial_code=""):
    """Longest leading-digit prefix shared by every number in a stock batch,
    for the broadcast table's PREFIX row. Falls back to just the country's
    dial code when the batch doesn't share anything longer (mixed ranges)."""
    digits_list = [re.sub(r"\D", "", str(n or "")) for n in (nums or []) if n]
    digits_list = [d for d in digits_list if d]
    fallback = str(dial_code or "").strip()
    if not digits_list:
        return fallback
    shortest = min(len(d) for d in digits_list)
    prefix = ""
    for i in range(shortest):
        ch = digits_list[0][i]
        if all(d[i] == ch for d in digits_list):
            prefix += ch
        else:
            break
    return prefix if len(prefix) > len(fallback) else fallback

def _fmt_stock_price(rate):
    """0.005 -> '0.005', 0.1 -> '0.1', 1.0 -> '1' (no trailing zeros)."""
    try:
        txt = f"{float(rate):.4f}".rstrip("0").rstrip(".")
        return txt or "0"
    except Exception:
        return "0"

# Premium emoji ids for the new-stock announcement (header / stats lines).
_STOCK_MSG_NEW_ID = "6271473763439612077"     # 🆕
_STOCK_MSG_UP_ID = "5118734498590098251"      # ⬆
_STOCK_MSG_TOTAL_ID = "5203993413346680064"   # 📊  (TOTALL line)
_STOCK_MSG_PRICE_ID = "5345889288741461772"   # 💰  (OTP Price line)

# Premium emoji ids for the screenshot-style "NEW STOCK ADDED" card.
# Leave "" to show the plain emoji instead. Replace each id when given.
_NS_BELL_ID = "5258342814273513092"       # 🔔 before NEW STOCK ADDED
_NS_COUNTRY_ID = "5431786620321817005"    # 🌐 before COUNTRY
_NS_SERVICE_ID = "6082483945306331195"    # 🤖 before SERVICE
_NS_QTY_ID = "5386688235353166072"        # 📈 before QUANTITY

def _build_upload_broadcast_message(batch):
    """New-stock announcement sent to users after an admin upload.

    Layout (whole message bold, premium emojis):
        🆕 New Stock Added ⬆

        🇿🇦 South Africa | 📱 Uber
        📊 TOTALL  :  1000 Numbers
        💰 OTP Price : 0.005$

        [ Get Number ]   <- green button, hands out a number of THIS
                            service + country when tapped
    """
    service = batch.get("service")
    country = batch.get("country")
    is_otp_work = bool(batch.get("otp_work"))
    nums = [item.get("num") for item in batch.get("numbers", []) if isinstance(item, dict)]
    total_numbers = len(nums)

    app_full_name, prem_app_html = get_service_info_html(service)
    prem_flag_html = get_flag_info_html(nums[0]) if nums else f"{PEM['world']} "
    _fl_char, _fl_iso, _fl_name, _fl_eid = _label_flag_name(country)
    country_name = _short_country_name(_fl_name or country)

    # OTP price: per-batch override first, else the configured rate for
    # this country + service (same lookup the OTP delivery uses).
    rate = batch.get("otp_rate")
    if rate is None:
        try:
            rate = get_otp_reward_for_country(_fl_iso, otp_work=is_otp_work, service=service)
        except Exception:
            rate = 0
    price_txt = _fmt_stock_price(rate)

    # Screenshot design: bell + NEW STOCK ADDED, then COUNTRY / SERVICE / QUANTITY rows.
    # Each icon is a premium emoji id (editable in _NS_* constants above); plain
    # emoji shows when Premium is off.
    def _ns_icon(eid, ch):
        return f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>' if (eid and _premium_on()) else ch
    broadcast_txt = render_body_text(
        f'{_ns_icon(_NS_BELL_ID, "🔔")} <b>NEW STOCK ADDED</b>\n\n'
        f'{_ns_icon(_NS_COUNTRY_ID, "🌐")} <b>COUNTRY</b>  |  {prem_flag_html} <b>{html.escape(str(country_name).upper())}</b>\n'
        f'{_ns_icon(_NS_SERVICE_ID, "🤖")} <b>SERVICE</b>  |  {prem_app_html} <b>{html.escape(str(app_full_name or service).upper())}</b>\n'
        f'{_ns_icon(_NS_QTY_ID, "📈")} <b>QUANTITY</b>  |  <b>{total_numbers}</b>'
    )

    # NUMBER BOT button (blue) -> opens the bot, like the channel card.
    _bot_url = f"https://t.me/{BOT_USERNAME}" if BOT_USERNAME else ""
    _claim_btn = {"text": "NUMBER BOT", "style": "primary"}
    if _bot_url:
        _claim_btn["url"] = _bot_url
    else:
        _claim_btn["callback_data"] = _otp_work_number_callback(service, country) if is_otp_work else _number_callback(service, country)
    # Button icon = the uploaded country's own flag (premium flag if saved, else normal flag).
    try:
        _ci_btn = _country_info(service, country)
    except Exception:
        _ci_btn = {}
    if _ci_btn.get("flag_id") and _premium_on():
        _claim_btn["icon_custom_emoji_id"] = _ci_btn["flag_id"]
    elif _ci_btn.get("flag_char"):
        _claim_btn["text"] = f"{_ci_btn['flag_char']} NUMBER BOT"
    claim_kb = {"inline_keyboard": [[_claim_btn]]}
    return broadcast_txt, claim_kb

def _broadcast_new_stock_to_admins(txt, kb_markup=None):
    b_session = requests.Session()
    url = f"{BASE_URL}/sendMessage"
    admin_ids = [str(a) for a in (bot_settings.get("admins") or []) if a]
    for u_id in admin_ids:
        try:
            payload = {"chat_id": u_id, "text": txt, "parse_mode": "HTML", "disable_web_page_preview": True}
            if kb_markup:
                payload["reply_markup"] = kb_markup
            b_session.post(url, json=payload, timeout=5)
        except:
            pass
        time.sleep(0.035)

def _broadcast_new_stock_to_all(txt, kb_markup=None, notify_chat_id=None):
    success = 0
    failed = 0
    users = list(all_known_users)
    b_session = requests.Session()
    url = f"{BASE_URL}/sendMessage"
    for u_id in users:
        try:
            payload = {"chat_id": u_id, "text": txt, "parse_mode": "HTML", "disable_web_page_preview": True}
            if kb_markup:
                payload["reply_markup"] = kb_markup
            res = b_session.post(url, json=payload, timeout=5).json()
            if res.get("ok"):
                success += 1
            else:
                failed += 1
        except Exception:
            failed += 1
        time.sleep(0.035)
    if notify_chat_id:
        try:
            send_message(
                notify_chat_id,
                render_body_text(
                    f"📢 <b>New Stock Broadcast Completed!</b>\n✅ Success: {success}\n❌ Failed: {failed}\n👥 Total Sent: {len(users)}"
                ),
            )
        except Exception:
            pass

# ==========================================
# Message Handler
# ==========================================
def _handle_message_impl(msg):
    global total_uploaded_stats
    chat_id = msg["chat"]["id"]
    chat_type = msg["chat"].get("type", "private")
    
    if chat_type != "private":
        return
        
    text = msg.get("text", "")
    register_user_local(chat_id) # 🌟 Save User locally for Free Broadcasts!
    telegram_user = msg.get("from", {}) or {}
    identity_updates = {
        key: telegram_user[key]
        for key in ("first_name", "last_name", "username")
        if telegram_user.get(key) is not None
    }
    if identity_updates:
        current_user = _get_local_user(chat_id)
        if any(current_user.get(key) != value for key, value in identity_updates.items()):
            _update_local_user(chat_id, identity_updates)

    if is_user_banned(chat_id):
        send_message(chat_id, render_body_text("🚫 <b>You are banned from using this bot!</b>\nIf you think this is a mistake, please contact support."))
        return

    # PNV21: Maintenance Mode (Admin Panel -> Extra -> Maintenance Mode).
    # While ON, every non-admin gets ONLY the update GIF notice, for
    # anything they send (/start, menu buttons, plain text, everything) -
    # admins always pass through untouched so they can test/turn it off.
    if bot_settings.get("maintenance_mode") and not is_admin(chat_id):
        _send_maintenance_notice(chat_id)
        return

    # --- REFERRAL FIX: Save inviter BEFORE Force Join ---
    if text.startswith("/start"):
        parts = text.split()
        if len(parts) > 1 and parts[1].isdigit():
            inviter = int(parts[1])
            if inviter != chat_id:
                u_data = _get_local_user(chat_id)
                if not u_data.get("referred_by"):
                    _update_local_user(chat_id, {"referred_by": inviter, "ref_paid": False})
                        
    if not check_force_join(chat_id):
        send_force_join_msg(chat_id)
        return

    # PNV04: menu accepts BOTH the bold keyboard labels and the old plain
    # text, so users on an old keyboard keep working. "Search Number" and
    # "2FA ONLINE" are gone from the menu; /2fa is a command now.
    # PNV05: the BIG-LETTER bold forms (new keyboard) are accepted too.
    _MENU_LABELS = [
        "GET NUMBER", "TRAFFIC", "Refer",
        "My Profile", "My Wallet", "WITHDRAWAL",
        "SUPPORT", "Admin Panel", "2FA ONLINE",
        "/2fa", "LEADERBOARD",
    ]
    MAIN_MENU_CMDS = []
    for _lbl in _MENU_LABELS:
        MAIN_MENU_CMDS.append(_lbl)
        MAIN_MENU_CMDS.append(_lbl.upper())
        MAIN_MENU_CMDS.append(math_bold_plain(_lbl))
        MAIN_MENU_CMDS.append(math_bold_plain(_lbl.upper()))
        MAIN_MENU_CMDS.append(math_sans_bold(_lbl.upper()))
    
    # When an admin turns USER SMS on for this user's pending withdrawal,
    # relay non-command messages of any Telegram type to that admin privately.
    # Menu commands and active bot input states keep their normal behavior.
    if (
        chat_id not in user_states
        and not text.startswith("/start")
        and not _is_main_menu_cmd_text(text, MAIN_MENU_CMDS)
        and (relay_user_message_to_admin(msg) or relay_user_chat_message_to_admin(msg))
    ):
        return

    menu_key = _menu_command_key(text)
    is_main_cmd = False
    if _is_main_menu_cmd_text(text, MAIN_MENU_CMDS) or text.startswith("/start"):
        if chat_id in user_states: del user_states[chat_id]
        if chat_id in temp_data: del temp_data[chat_id]
        is_main_cmd = True
    
    if chat_id in user_states and not is_main_cmd:
        state = user_states[chat_id]

        if state == "wait_for_utc_offset" and text:
            mid = temp_data.get(chat_id, {}).get("msg_id")
            try:
                off = float(text.strip())
                if -12 <= off <= 14:
                    bot_settings["utc_offset"] = int(off) if off == int(off) else off
                    save_db()
                    if mid: edit_message(chat_id, mid, render_body_text("✅ Timezone set to UTC" + str(bot_settings["utc_offset"]) + "."), reply_markup=abhi_control_keyboard())
                    user_states.pop(chat_id, None); temp_data.pop(chat_id, None)
                    return
                if mid: edit_message(chat_id, mid, render_body_text("❌ Use a number between -12 and 14."), reply_markup=get_cancel_kb())
                return
            except (TypeError, ValueError):
                if mid: edit_message(chat_id, mid, render_body_text("❌ Invalid number! Example: <code>6</code>"), reply_markup=get_cancel_kb())
                return

        elif state == "wait_for_group_labels" and text:
            mid = temp_data.get(chat_id, {}).get("msg_id")
            keys = ("title", "time", "number", "country", "service", "otp")
            got = dict(bot_settings.get("group_label_emojis") or {})
            bad = []
            for part in text.replace(chr(10), " ").split():
                part = part.strip(",;")
                if not part: continue
                bits = part.split("=")
                if len(bits) == 2 and bits[0].strip().lower() in keys and (bits[1].strip().isdigit() or bits[0].strip().lower() == "title"):
                    got[bits[0].strip().lower()] = bits[1].strip()
                else:
                    bad.append(part)
            if bad:
                if mid: edit_message(chat_id, mid, render_body_text("❌ Not understood: " + html.escape(", ".join(bad[:3])) + chr(10) + "Use <code>time=5336983442125001376</code> style (one per line)."), reply_markup=get_cancel_kb())
                return
            bot_settings["group_label_emojis"] = got
            save_db()
            if mid: edit_message(chat_id, mid, render_body_text("✅ Group card icons saved (" + str(len(got)) + " set)."), reply_markup=abhi_control_keyboard())
            user_states.pop(chat_id, None); temp_data.pop(chat_id, None)
            return
        
        if state == "wait_for_effect_id":
            effect_id = (
                msg.get("message_effect_id")
                or msg.get("effect_id")
                or msg.get("message_effect")
                or ""
            )
            if effect_id:
                send_message(chat_id, render_body_text(f"🎉 <b>Message Effect ID:</b> <code>{html.escape(str(effect_id))}</code>"), reply_markup=main_menu(chat_id))
                user_states.pop(chat_id, None)
                temp_data.pop(chat_id, None)
            else:
                send_message(chat_id, render_body_text("❌ No message effect ID found. Send a <b>text message</b> with Telegram animated effect, not a sticker."), reply_markup=get_cancel_kb())
            return

        # 🌟 Auto Captcha Panel Setup Flow 
        if state == "wait_for_cpanel_url" and text:
            temp_data[chat_id]["p_data"]["login_url"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_user"
            send_message(chat_id, render_body_text("2️⃣ <b>Username</b>\n➡️ Enter Panel Username:"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_user" and text:
            temp_data[chat_id]["p_data"]["username"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_pass"
            send_message(chat_id, render_body_text("3️⃣ <b>Password</b>\n➡️ Enter Panel Password:"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_pass" and text:
            temp_data[chat_id]["p_data"]["password"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_msg_link"
            send_message(chat_id, render_body_text("4️⃣ <b>Message Link</b>\n➡️ Enter the link where SMS/OTP data (JSON) comes from:"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_msg_link" and text:
            temp_data[chat_id]["p_data"]["msg_link"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_num_col_name"
            send_message(chat_id, render_body_text("5️⃣ <b>Number Column Name</b>\n➡️ What is the Number column name in Data? (e.g.: number, phone):"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_num_col_name" and text:
            temp_data[chat_id]["p_data"]["num_col_name"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_num_col_idx"
            send_message(chat_id, render_body_text("6️⃣ <b>Number Column Serial</b>\n➡️ What is the Number Column Serial Number? (e.g.: 3, 5):"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_num_col_idx" and text:
            if text.isdigit():
                temp_data[chat_id]["p_data"]["num_col_idx"] = int(text)
                user_states[chat_id] = "wait_for_cpanel_msg_col_name"
                send_message(chat_id, render_body_text("7️⃣ <b>Message Column Name</b>\n➡️ What is the Message/OTP column name? (e.g.: message, sms):"), reply_markup=get_cancel_kb())
            else:
                 send_message(chat_id, render_body_text("❌ Please enter a valid number serial!"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_msg_col_name" and text:
            temp_data[chat_id]["p_data"]["msg_col_name"] = text.strip()
            user_states[chat_id] = "wait_for_cpanel_msg_col_idx"
            send_message(chat_id, render_body_text("8️⃣ <b>Message Column Serial</b>\n➡️ What is the Message Column Serial Number? (e.g.: 5, 7):"), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_cpanel_msg_col_idx" and text:
            if text.isdigit():
                temp_data[chat_id]["p_data"]["msg_col_idx"] = int(text)
                temp_data[chat_id]["p_data"]["login_status"] = "⏳ Pending Auto-Login..."
                
                # Save the panel configuration
                temp_data[chat_id]["p_data"]["needs_warmup"] = True
                bot_settings["panels"].append(temp_data[chat_id]["p_data"])
                save_db()
                
                send_message(chat_id, render_body_text(f"{PEM['ok']} <b>Auto Captcha Panel Added Successfully!</b>\nBot will now automatically solve captcha and login in background."), reply_markup=main_menu(chat_id))
                
                msg_id = temp_data[chat_id]["msg_id"]
                handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "manage_cpt_panels", "id": "internal"})
                
                del user_states[chat_id]
                del temp_data[chat_id]
            else:
                 send_message(chat_id, render_body_text("❌ Please enter a valid number serial!"), reply_markup=get_cancel_kb())
            return

        # --- User Management Flows ---
        elif state == "wait_for_um_bal_uid" and text:
            target_uid_str = text.strip()
            if not target_uid_str.isdigit():
                send_message(chat_id, render_body_text("❌ Invalid ID! Please send a numeric User ID."), reply_markup=get_cancel_kb())
                return
            target_uid = int(target_uid_str)
            user_data = _get_local_user(target_uid)
            current_bal = user_data.get('balance', 0.0)
            temp_data[chat_id]["target_uid"] = target_uid
            user_states[chat_id] = "wait_for_um_bal_amt"
            send_message(chat_id, render_body_text(f"✅ User found!\n💰 Current Balance: {current_bal} ৳\n\n📝 Send the amount to ADD (e.g. 50) or REMOVE (e.g. -50):"), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_um_bal_amt" and text:
            try:
                amt = float(text.strip())
                target_uid = temp_data[chat_id]["target_uid"]
                old_bal = _get_local_user(target_uid).get('balance', 0.0)
                update_balance(target_uid, amt, allow_hold=False)  # PNV19: admin manual action always hits main balance
                new_bal = _get_local_user(target_uid).get('balance', 0.0)
                send_message(chat_id, render_body_text(f"{PEM['ok']} Balance updated!\n{PEM['user']} User: <code>{target_uid}</code>\n💰 Old: {old_bal} ৳ → New: {new_bal} ৳"), reply_markup=main_menu(chat_id))
                
                if amt >= 0:
                    notif_text = f"{PEM['gift']} <b>Balance Added!</b>\n➖➖➖➖➖➖➖\n💰 <b>Amount:</b> +{amt} ৳\n💰 <b>New Balance:</b> {new_bal} ৳\n➖➖➖➖➖➖➖\n👨‍⚖️ <b>By Admin</b>"
                else:
                    notif_text = f"{PEM['warn']} <b>Balance Removed!</b>\n➖➖➖➖➖➖➖\n💰 <b>Amount:</b> {amt} ৳\n💰 <b>New Balance:</b> {new_bal} ৳\n➖➖➖➖➖➖➖\n👨‍⚖️ <b>By Admin</b>"
                send_message(target_uid, render_body_text(notif_text))
                del user_states[chat_id]
                del temp_data[chat_id]
            except ValueError:
                send_message(chat_id, render_body_text("❌ Invalid amount! Please send a number."), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_um_ban_uid" and text:
            target_uid_str = text.strip()
            if not target_uid_str.isdigit():
                send_message(chat_id, render_body_text("❌ Invalid ID!"), reply_markup=get_cancel_kb())
                return
            target_uid = int(target_uid_str)
            user_data = _get_local_user(target_uid)
            current_status = user_data.get("banned", False)
            new_status = not current_status
            _update_local_user(target_uid, {"banned": new_status})
            
            user_banned_cache[target_uid] = {'banned': new_status, 'time': time.time()}
            
            status_text = "BANNED 🚫" if new_status else "UNBANNED ✅"
            send_message(chat_id, render_body_text(f"✅ User {target_uid} has been {status_text}!"), reply_markup=main_menu(chat_id))
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_um_prof_uid" and text:
            target_uid_str = text.strip()
            if not target_uid_str.isdigit():
                send_message(chat_id, render_body_text("❌ Invalid ID!"), reply_markup=get_cancel_kb())
                return
            target_uid = int(target_uid_str)
            data = _get_local_user(target_uid)
            is_verified = True if data.get('total_otps', 0) > 0 else data.get('verified', False)
            prof_text = f"""➖➖➖➖➖➖➖➖
👤 <b>USER PROFILE</b>
➖➖➖➖➖➖➖➖
🆔 ID: <code>{target_uid}</code>
💰 Balance: {data.get('balance', 0.0)} ৳
🤝 Total Refers: {data.get('total_refers', 0)}
🔐 Total OTPs: {data.get('total_otps', 0)}
✅ Verified: {is_verified}
🚫 Banned: {data.get('banned', False)}
➖➖➖➖➖➖➖➖"""
            kb = {"inline_keyboard": [[{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "user_management"}]]}
            send_message(chat_id, render_body_text(prof_text), reply_markup=kb)
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state in ("cm_wait_flag", "cm_wait_sem", "cm_wait_rate", "cm_wait_num"):
            cm_handle_input(chat_id, msg, state)
            return

        elif state == "wm_wait_emoji":
            td = temp_data.get(chat_id, {})
            eid, ch = _cm_first_emoji(msg)
            try:
                delete_message(chat_id, msg["message_id"])
            except Exception:
                pass
            if not eid:
                if td.get("msg_id"):
                    edit_message(chat_id, td["msg_id"],
                                 render_body_text("❌ Send ONE <b>premium</b> emoji (a custom emoji)."),
                                 reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176",
                                                                     "callback_data": "wmc_cancel", "style": "danger"}]]})
                return
            _wm_cfg(td.get("method", ""))["id"] = str(eid)
            save_db()
            user_states.pop(chat_id, None)
            temp_data.pop(chat_id, None)
            if td.get("msg_id"):
                edit_message(chat_id, td["msg_id"], render_body_text(_WM_TEXT), reply_markup=w_methods_keyboard())
            return

        # --- Menu Design Flow ---
        elif state == "wait_for_menu_text" and text:
            try:
                menu_key = temp_data[chat_id]["menu_key"]
                formatted_html_text = telegram_entities_to_html(
                    msg.get("text", msg.get("caption", "")),
                    msg.get("entities", msg.get("caption_entities", [])),
                )
                
                bot_settings["custom_messages"][menu_key]["text"] = formatted_html_text
                save_db()
                
                delete_message(chat_id, msg["message_id"])
                
                preview_text = render_body_text(formatted_html_text)
                success_text = f"{PEM['ok']} <b>Message Body Updated successfully!</b>\n\n🎨 <b>Editing: {menu_key.upper()}</b>\n\nPreview of current Text:\n{preview_text}"
                edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(success_text), reply_markup=menu_edit_options_keyboard(menu_key))
            except Exception as e:
                send_message(chat_id, f"❌ Error saving text: {e}")
            finally:
                if chat_id in user_states: del user_states[chat_id]
                if chat_id in temp_data: del temp_data[chat_id]
            return
            
        elif state == "wait_for_menu_btn" and text:
            try:
                menu_key = temp_data[chat_id]["menu_key"]
                if "-" in text:
                    parts = text.split("-", 1)
                    btn_text = parts[0].strip()
                    btn_url = parts[1].strip()
                    
                    emoji_id = None
                    emoji_char = ""
                    for ent in msg.get("entities", []):
                        if ent.get("type") == "custom_emoji":
                            emoji_id = ent.get("custom_emoji_id")
                            offset = ent.get("offset", 0)
                            length = ent.get("length", 0)
                            b_text = text.encode('utf-16-le')
                            emoji_char = b_text[offset*2:(offset+length)*2].decode('utf-16-le')
                            break
                            
                    if emoji_char:
                        btn_text = btn_text.replace(emoji_char, "").strip()
                        
                    btn_data = {"text": btn_text, "url": btn_url}
                    if emoji_id:
                        btn_data["icon_custom_emoji_id"] = emoji_id
                        
                    bot_settings["custom_messages"][menu_key]["buttons"].append(btn_data)
                    save_db()
                    delete_message(chat_id, msg["message_id"])
                    edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(f"{PEM['gear']} <b>Edit Inline Buttons: {menu_key.upper()}</b>"), reply_markup=menu_buttons_list_keyboard(menu_key))
                else:
                    send_message(chat_id, render_body_text(f"{PEM['no']} Invalid format. Use <code>Button Text - https://link.com</code>"))
            except Exception as e:
                 pass
            finally:
                if chat_id in user_states: del user_states[chat_id]
                if chat_id in temp_data: del temp_data[chat_id]
            return

        elif state == "wait_for_sim_input" and text:
            # Expected format: 🇧🇩 BD Facebook 880 #EN 123-456 @5 |custom text {otp}
            raw = text.strip()

            # The custom SMS text (if any) comes after the FIRST "|" and may
            # contain spaces/punctuation freely, so it is split off before any
            # whitespace tokenizing happens.
            custom_text = None
            if "|" in raw:
                raw, _sep, custom_part = raw.partition("|")
                raw = raw.strip()
                custom_part = custom_part.strip()
                if custom_part:
                    custom_text = custom_part

            parts = raw.split()
            if len(parts) < 4:
                send_message(chat_id, render_body_text(
                    "❌ <b>Invalid format!</b>\n\n"
                    "Use: <code>🇧🇩 BD Facebook 880 #EN 123-456 @5 |custom text {otp}</code>\n\n"
                    "• <b>Flag emoji</b> (🇧🇩)\n"
                    "• <b>ISO code</b> (BD)\n"
                    "• <b>Platform name</b> (Facebook)\n"
                    "• <b>Dial code</b> (880)\n"
                    "• <b>Language tag</b> (#EN) <i>optional</i>\n"
                    "• <b>OTP pattern</b> (12345 / 123-45 / 123-456) <i>optional</i>\n"
                    "• <b>Rate</b> (@5 = 5 OTPs/hour) <i>optional</i>\n"
                    "• <b>Custom SMS text</b> (|Your code is {otp}) <i>optional</i>"
                ), reply_markup=get_cancel_kb())
                return

            flag = parts[0]
            iso  = parts[1].upper()
            lang = "#EN"
            dial_code = ""
            platform_parts = []
            otp_template_str = None
            dial_code_found = False
            rate_per_hour = None

            for part in parts[2:]:
                if part.startswith("#"):
                    lang = part.upper()
                elif part.startswith("@") and part[1:].isdigit():
                    rate_per_hour = max(1, int(part[1:]))
                elif part.isdigit() and not dial_code_found:
                    dial_code = part
                    dial_code_found = True
                elif dial_code_found and _is_otp_template(part):
                    otp_template_str = part
                else:
                    platform_parts.append(part)

            if not dial_code:
                send_message(chat_id, render_body_text(
                    "❌ <b>Dial code not found!</b>\n\nPlease include the numeric dial code, e.g. <code>880</code>"
                ), reply_markup=get_cancel_kb())
                return

            platform = " ".join(platform_parts) if platform_parts else "Unknown"
            otp_template_parts = _parse_otp_template(otp_template_str) if otp_template_str else None

            # No @rate given -> keep the old fixed behaviour (2,880/day = 120/hour)
            # so existing admin habits/expectations don't silently change.
            if rate_per_hour is None:
                rate_per_hour = 120

            sim_id = str(uuid.uuid4())[:8]
            stop_event = threading.Event()

            active_test_simulations[sim_id] = {
                "flag": flag,
                "iso": iso,
                "platform": platform,
                "dial_code": dial_code,
                "lang": lang,
                "otp_template_parts": otp_template_parts,
                "otp_template_str": otp_template_str,
                "rate_per_hour": rate_per_hour,
                "custom_text": custom_text,
                "stop_event": stop_event,
                "running": False,
                "total_sent": 0,
                "start_time": time.time(),
            }

            t = threading.Thread(target=run_test_simulation, args=(sim_id,), daemon=True)
            t.start()

            orig_msg_id = temp_data.get(chat_id, {}).get("msg_id")
            # Keep the admin confirmation compact.  The actual simulation
            # messages use the same LIVE OTP card as real incoming OTPs.
            custom_note = (
                f"\n📝 Custom SMS text: <code>{html.escape(custom_text)}</code>"
                if custom_text else
                "\n📝 SMS text: auto-generated (no custom text set)"
            )
            success_txt = (
                f"{PEM['ok']} <b>Test simulation started.</b>\n\n"
                f"Fake OTPs for <b>{html.escape(platform)}</b> will be sent to "
                f"the configured OTP groups using the normal LIVE OTP format.\n"
                f"⏱ Rate: <b>{rate_per_hour}/hour</b> (~{rate_per_hour * 24}/24h)"
                f"{custom_note}"
            )
            kb = {"inline_keyboard": [
                [{"text": "📊 View All Simulations", "icon_custom_emoji_id": "5190781475468915802", "callback_data": "test_message_flow"}]
            ]}
            if orig_msg_id:
                try:
                    edit_message(chat_id, orig_msg_id, render_body_text(success_txt), reply_markup=kb)
                except:
                    send_message(chat_id, render_body_text(success_txt), reply_markup=kb)
            else:
                send_message(chat_id, render_body_text(success_txt), reply_markup=kb)

            del user_states[chat_id]
            if chat_id in temp_data: del temp_data[chat_id]
            return

        elif state == "wait_for_emoji_extract":
            entities = msg.get("entities", [])
            custom_emoji_id = None
            emoji_text = ""
            for ent in entities:
                if ent.get("type") == "custom_emoji":
                    custom_emoji_id = ent.get("custom_emoji_id")
                    offset = ent.get("offset", 0)
                    length = ent.get("length", 0)
                    b_text = msg.get("text", "").encode('utf-16-le')
                    emoji_text = b_text[offset*2:(offset+length)*2].decode('utf-16-le')
                    break
            
            if custom_emoji_id:
                temp_data[chat_id] = {"id": custom_emoji_id, "char": emoji_text}
                user_states[chat_id] = "wait_for_emoji_details"
                send_message(chat_id, render_body_text(f"{PEM['ok']} Emoji ID found: <code>{custom_emoji_id}</code>\n\n📌 Now type and enter the name to save it.\n\n<b>Format:</b>\n`FLAG | 880 | BD | Bangladesh`\nor\n`APP | WhatsApp`\nor\n`BODY | MyName` (shows everywhere in texts)"), reply_markup=get_cancel_kb())
            else:
                send_message(chat_id, render_body_text(f"{PEM['no']} No Premium Emoji found! Please send a Custom Emoji."), reply_markup=get_cancel_kb())
            return
            
        elif state == "wait_for_emoji_details" and text:
            parts = [p.strip() for p in text.split("|")]
            mode = parts[0].upper()
            eid = temp_data[chat_id]["id"]
            char = temp_data[chat_id]["char"]

            if not _is_valid_premium_emoji_char(char):
                send_message(
                    chat_id,
                    render_body_text(
                        f"{PEM['no']} This is not a usable emoji for a Premium icon "
                        f"(got: <code>{html.escape(char)}</code>).\n\n"
                        "A lone flag-half letter or a broken symbol will make Telegram "
                        "either hide the icon or reject the whole message later - so it "
                        "can't be saved. Please send/type a real single emoji (e.g. 📘, 💬, 🎵) "
                        "paired with the custom emoji ID."
                    ),
                    reply_markup=get_cancel_kb(),
                )
                return

            if mode == "FLAG" and len(parts) == 4:
                code, iso, name = parts[1], parts[2], parts[3]
                bot_settings["premium_flags"][code] = {"char": char, "iso": iso.upper(), "name": name, "id": eid}
                save_db()
                send_message(chat_id, render_body_text(f"{PEM['ok']} Flag Emoji saved!\nCode: {code} | Name: {name}"), reply_markup=emoji_settings_keyboard())
            elif mode == "APP" and len(parts) == 2:
                name = parts[1]
                bot_settings["premium_apps"][name.upper()] = {"char": char, "id": eid, "name": name.title()}
                save_db()
                send_message(chat_id, render_body_text(f"{PEM['ok']} App Emoji saved!\nName: {name}"), reply_markup=emoji_settings_keyboard())
            elif mode == "BODY" and len(parts) == 2:
                # PNV04: general category - this emoji is upgraded EVERYWHERE
                # it appears in bot texts (menus, panels, traffic, etc.).
                name = parts[1]
                bot_settings.setdefault("premium_body_emojis", {})[name.upper()] = {"char": char, "id": eid, "name": name}
                save_db()
                send_message(chat_id, render_body_text(f"{PEM['ok']} Body Emoji saved!\nName: {name}\n\n✨ It now shows everywhere this emoji is used in bot texts."), reply_markup=emoji_settings_keyboard())
            else:
                send_message(chat_id, render_body_text(f"{PEM['no']} Wrong format!\n\nCorrect format:\n`FLAG | 880 | BD | Bangladesh`\n`APP | WhatsApp`\n`BODY | MyName`"))
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_emoji_by_id" and text:
            # PNV04: add an emoji WITHOUT a Premium account - type emoji + ID.
            id_parts = [p.strip() for p in text.split("|")]
            e_char = id_parts[0] if id_parts else ""
            e_id = id_parts[1] if len(id_parts) >= 2 else ""
            if e_char and e_id and len(e_id) >= 5:
                temp_data[chat_id] = {"id": e_id, "char": e_char}
                user_states[chat_id] = "wait_for_emoji_details"
                send_message(chat_id, render_body_text(f"{PEM['ok']} Emoji: {e_char}\nID: <code>{e_id}</code>\n\n📌 Now type and enter the name to save it.\n\n<b>Format:</b>\n`FLAG | 880 | BD | Bangladesh`\nor\n`APP | WhatsApp`\nor\n`BODY | MyName` (shows everywhere in texts)"), reply_markup=get_cancel_kb())
            else:
                send_message(chat_id, render_body_text(f"{PEM['no']} Wrong format!\n\nSend it like this:\n`🙂 | 1234567890123456789`\n(emoji first, then the ID, separated by |)"), reply_markup=get_cancel_kb())
            return

        elif state in ["wait_for_flag_txt", "wait_for_app_txt"] and "document" in msg:
            doc = msg["document"]
            if not doc["file_name"].endswith(".txt"):
                send_message(chat_id, render_body_text(f"{PEM['no']} Please upload a .txt file only."))
                return
            file_id = doc["file_id"]
            file_info = requests.get(f"{BASE_URL}/getFile?file_id={file_id}").json()
            file_path = file_info["result"]["file_path"]
            content = requests.get(f"{FILE_URL}{file_path}").text
            
            mode = "flags" if state == "wait_for_flag_txt" else "apps"
            count = 0
            skipped_invalid = 0
            
            if mode == "flags":
                for line in content.splitlines():
                    json_match = re.search(r'(\{.*\})', line)
                    if json_match:
                        try:
                            data = json.loads(json_match.group(1))
                            char = data.get("emoji")
                            eid = data.get("id")
                            
                            prefix_str = line[:json_match.start()].strip()
                            code_match = re.search(r'\((\d+)\)', prefix_str)
                            iso_match = re.search(r'\(([A-Za-z]+)\)', prefix_str)
                            
                            if code_match and iso_match and char and eid:
                                if not _is_valid_premium_emoji_char(char):
                                    skipped_invalid += 1
                                    continue
                                code = code_match.group(1)
                                iso = iso_match.group(1).upper()
                                name = prefix_str.replace(f"({code})", "").replace(f"({iso_match.group(1)})", "").replace(char, "").strip()
                                bot_settings["premium_flags"][code] = {"char": char, "iso": iso, "name": name, "id": eid}
                                count += 1
                        except: pass
            else:
                for line in content.splitlines():
                    json_match = re.search(r'(\{.*\})', line)
                    if json_match:
                        try:
                            data = json.loads(json_match.group(1))
                            char = data.get("emoji")
                            eid = data.get("id")
                            
                            name_part = line[:json_match.start()].strip()
                            name = name_part.replace(char, '').strip() if char else name_part
                            
                            if char and eid and name:
                                if not _is_valid_premium_emoji_char(char):
                                    skipped_invalid += 1
                                    continue
                                bot_settings["premium_apps"][name.upper()] = {"char": char, "id": eid, "name": name}
                                count += 1
                        except: pass
            
            save_db()
            skip_note = f"\n⚠️ Skipped {skipped_invalid} invalid/unusable emoji(s)." if skipped_invalid else ""
            send_message(chat_id, render_body_text(f"{PEM['ok']} Successfully loaded {count} Emojis!{skip_note}"), reply_markup=emoji_settings_keyboard())
            del user_states[chat_id]
            return

        elif state == "wait_for_broadcast":
            # PNV21 item 4: plain-text broadcast containing an imgbb/imgur/etc.
            # link -> resolve it to real media so it can be sent natively
            # (GIF/photo/video) without ever showing the raw link to users.
            media_url, media_type, clean_text = None, None, None
            has_native_media = any(k in msg for k in ("photo", "video", "animation", "document"))
            if not has_native_media and msg.get("text"):
                url_match = _ANY_URL_PATTERN.search(msg["text"])
                if url_match:
                    found_url = url_match.group(0)
                    resolved_url, resolved_type = _resolve_direct_media_url(found_url)
                    if resolved_url:
                        media_url, media_type = resolved_url, resolved_type
                        clean_text = (msg["text"][:url_match.start()] + msg["text"][url_match.end():]).strip()
            temp_data[chat_id] = {
                "broadcast_msg_id": msg["message_id"],
                "broadcast_media_url": media_url,
                "broadcast_media_type": media_type,
                "broadcast_clean_text": clean_text,
            }
            user_states[chat_id] = "wait_for_broadcast_button_choice"
            kb = {"inline_keyboard": [
                [
                    {"text": "No Button", "icon_custom_emoji_id": "5352694861990501856", "callback_data": "bcast_no_btn"},
                    {"text": "Add Button", "icon_custom_emoji_id": "5420517437885943844", "callback_data": "bcast_add_btn"},
                ],
                [{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cancel_state", "style": "danger"}],
            ]}
            note = (
                f"\n\n🎞 <i>Media link detected - will be sent as a native {media_type or 'file'}, "
                "the link itself will NOT be shown to users.</i>" if media_url else ""
            )
            send_message(chat_id, render_body_text(f"📢 <b>Broadcast Ready</b>\n\nDo you want to add an inline button under this broadcast?{note}"), reply_markup=kb)
            return

        elif state == "wait_for_broadcast_button_choice":
            send_message(chat_id, render_body_text("📢 Please use the buttons: <b>No Button</b> or <b>Add Button</b>."), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_txt" and "document" in msg:
            doc = msg["document"]
            if not doc["file_name"].endswith(".txt"):
                send_message(chat_id, render_body_text(f"{PEM['no']} Please upload a .txt file only."))
                return
            file_id = doc["file_id"]
            file_info = requests.get(f"{BASE_URL}/getFile?file_id={file_id}").json()
            file_path = file_info["result"]["file_path"]
            file_content = requests.get(f"{FILE_URL}{file_path}").text
            
            temp_data[chat_id] = {"numbers": file_content.splitlines(), "filename": doc["file_name"]}
            user_states[chat_id] = "wait_for_service"
            send_message(chat_id, render_body_text(f"{PEM['ok']} File received.\n\n📌 Enter the service name (e.g., WHATSAPP):"), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_service" and text:
            temp_data[chat_id]["service"] = _canonical_label(text)
            user_states[chat_id] = "wait_for_country"
            send_message(chat_id, render_body_text(f"{PEM['ok']} Service set.\n\n🌍 Enter the country name (e.g., YEMEN):"), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_country" and text:
            temp_data[chat_id]["country"] = _canonical_label(text)
            temp_data[chat_id]["otp_work"] = False
            temp_data[chat_id]["otp_rate"] = None
            temp_data[chat_id]["otp_limit"] = None
            finalize_number_upload(chat_id, is_otp_work=False)
            return

        elif state == "wait_for_add_nexa_key" and text:
            bot_settings["nexa_keys"].append(text.strip())
            save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(f"✅ Nexa API Key Added! Total Keys: {len(bot_settings.get('nexa_keys', []))}"), reply_markup=nexa_control_keyboard())
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_add_sc" and text:
            code = text.strip().replace("+", "")
            if "search_countries" not in bot_settings: bot_settings["search_countries"] = []
            bot_settings["search_countries"].append(code)
            save_db()
            delete_message(chat_id, msg["message_id"])
            kb = []
            for idx, c in enumerate(bot_settings.get("search_countries", [])):
                kb.append([{"text": f"❌ Delete {c}", "callback_data": f"del_sc_{idx}", "style": "danger"}])
            kb.append([{"text": "➕ Add Country Code", "callback_data": "add_search_country"}])
            kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_control"}])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("🌍 <b>Allowed Search Countries:</b>\nOnly these country codes will be allowed in Search Number."), reply_markup={"inline_keyboard": kb})
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_nx_srv_name" and text:
            srv = _canonical_label(text)  # PNV04: canonical platform name (merges case-duplicates)
            if "nexa_services" not in bot_settings: bot_settings["nexa_services"] = {}
            if srv not in bot_settings["nexa_services"]: bot_settings["nexa_services"][srv] = {}
            save_db()
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": temp_data[chat_id]["msg_id"]}, "data": "manage_nexa_srv", "id": "internal"})
            del user_states[chat_id]
            return

        elif state == "wait_nx_cnt_name" and text:
            cnt = _canonical_label(text)  # PNV04: canonical country name
            srv = temp_data[chat_id]["srv"]
            if cnt not in bot_settings["nexa_services"][srv]: bot_settings["nexa_services"][srv][cnt] = []
            save_db()
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": temp_data[chat_id]["msg_id"]}, "data": f"nx_srv_{srv}", "id": "internal"})
            del user_states[chat_id]
            return

        elif state == "wait_nx_addr" and text:
            srv, cnt = temp_data[chat_id]["srv"], temp_data[chat_id]["cnt"]
            new_range = text.strip().replace("+", "")
            
            if new_range not in bot_settings["nexa_services"][srv][cnt]:
                bot_settings["nexa_services"][srv][cnt].append(new_range)
                
                if "search_countries" not in bot_settings:
                    bot_settings["search_countries"] = []
                if new_range not in bot_settings["search_countries"]:
                    bot_settings["search_countries"].append(new_range)
                    
                save_db()
                
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": temp_data[chat_id]["msg_id"]}, "data": f"nx_cnt_{srv}_{cnt}", "id": "internal"})
            del user_states[chat_id]
            return

        elif state == "wait_for_add_wm" and text:
            # Backward compatibility for an old in-progress admin state:
            # custom withdrawal methods are no longer accepted.
            bot_settings["w_methods"] = list(ALLOWED_WITHDRAWAL_METHODS)
            save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(
                chat_id,
                temp_data[chat_id]["msg_id"],
                render_body_text(
                    "💳 <b>WITHDRAWAL METHODS</b>\n\n"
                    "Only bKash, Nagad and Binance are available."
                ),
                reply_markup=w_methods_keyboard(),
            )
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_add_fj" and text:
            raw_input = text.strip()
            # Handle private invite links (https://t.me/+xxx or https://t.me/joinchat/xxx)
            if "t.me/+" in raw_input or "t.me/joinchat/" in raw_input:
                # For private invite links, we need the numeric chat_id
                # Admin must also provide numeric ID for private chats
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("⚠️ <b>Private invite link detected!</b>\n\nPrivate channel/group ke liye numeric ID bhejein (e.g. <code>-1001234567890</code>)\n\nID kaise pata karein:\n1. Channel/Group mein koi message forward karein\n2. @userinfobot ko forward karein\n3. Woh aapko ID de dega"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_fj", "style": "danger"}]]})
                return
            parsed_id = parse_chat_id(raw_input)
            detected = auto_detect_chat(parsed_id)
            if detected:
                bot_settings["fj_channels"].append(detected)
                save_db()
                delete_message(chat_id, msg["message_id"])
                type_label = "Channel" if detected["type"] == "channel" else "Group"
                priv_label = "Private" if detected["is_private"] else "Public"
                edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(f"✅ <b>Successfully Added!</b>\n\n{type_label} | {priv_label}\n📌 Title: <b>{detected['title']}</b>\n🆔 ID: <code>{detected['chat_id']}</code>\n🔗 Link: {detected.get('invite_link', 'N/A')}"), reply_markup=fj_settings_keyboard())
            else:
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("❌ <b>Error!</b> Bot is not admin in this channel/group ya invalid ID hai.\n\nMake sure:\n1. Bot ko channel/group mein add karein\n2. Bot ko admin banaayein\n3. Phir dobara try karein"), reply_markup={"inline_keyboard": [[{"text": "🔄 Try Again", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_fj"}, {"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_fj", "style": "danger"}]]})
            del user_states[chat_id]
            del temp_data[chat_id]
            return
            
        elif state == "wait_for_add_adm" and text:
            if text.isdigit():
                bot_settings["admins"].append(int(text))
                save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("👥 <b>ADMIN MANAGEMENT</b>\nManage your bot admins below:"), reply_markup=admin_settings_keyboard())
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_add_pay_adm" and text:
            if text.isdigit():
                bot_settings.setdefault("payment_admins", []).append(int(text))
                save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("💳 <b>PAYMENT ADMINS</b>\n\nOnly these users (or the Owner, if none set) receive withdrawal requests in DM and can Approve/Reject."), reply_markup=payment_admin_settings_keyboard())
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_add_fw_id" and text:
            fw_chat_id = parse_chat_id(text)
            # There is one OTP destination by design. Setting a new group
            # replaces the previous destination instead of creating a second
            # forwarding path.
            bot_settings["fw_groups"] = [{"chat_id": fw_chat_id, "buttons": []}]
            save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(
                chat_id,
                temp_data[chat_id]["msg_id"],
                render_body_text(
                    "🛡 <b>OTP GROUP MANAGEMENT</b>\n\n"
                    f"✅ Forward group set: <code>{html.escape(fw_chat_id)}</code>"
                ),
                reply_markup=otp_groups_list_keyboard(),
            )
            del user_states[chat_id]
            del temp_data[chat_id]
            return
            
        elif state == "wait_for_add_fw_btn" and text:
            fw_idx = temp_data[chat_id]["fw_idx"]
            if "-" in text:
                parts = text.split("-", 1)
                btn_text = parts[0].strip()
                btn_url = parts[1].strip()
                
                emoji_id = None
                emoji_char = ""
                for ent in msg.get("entities", []):
                    if ent.get("type") == "custom_emoji":
                        emoji_id = ent.get("custom_emoji_id")
                        offset = ent.get("offset", 0)
                        length = ent.get("length", 0)
                        b_text = text.encode('utf-16-le')
                        emoji_char = b_text[offset*2:(offset+length)*2].decode('utf-16-le')
                        break
                
                if emoji_char:
                    btn_text = btn_text.replace(emoji_char, "").strip()
                    
                btn_data = {"text": btn_text, "url": btn_url}
                if emoji_id:
                    btn_data["icon_custom_emoji_id"] = emoji_id
                    
                bot_settings["fw_groups"][fw_idx]["buttons"].append(btn_data)
                save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(f"🛡 <b>Manage Group:</b> {bot_settings['fw_groups'][fw_idx]['chat_id']}"), reply_markup=specific_fw_group_keyboard(fw_idx))
            del user_states[chat_id]
            del temp_data[chat_id]
            return
            
        elif state == "wait_for_otp_link" and text:
            bot_settings["otp_link"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text("🛡 <b>OTP GROUP MANAGEMENT</b>\nManage settings below:"), reply_markup=otp_groups_list_keyboard())
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_panel_name" and text:
            p_name = text.strip()
            t_key = temp_data[chat_id].get("add_type", "api")
            msg_id = temp_data[chat_id]["msg_id"]
            delete_message(chat_id, msg["message_id"])

            if not p_name:
                send_message(
                    chat_id,
                    render_body_text("❌ Panel name cannot be empty. Send a name such as <b>Fox SMS</b>."),
                    reply_markup=get_cancel_kb(),
                )
                return
            
            if t_key == "logc":
                user_states[chat_id] = "wait_for_cpanel_url"
                temp_data[chat_id] = {"msg_id": msg_id, "p_data": {
                    "name": p_name, "type": "Auto Captcha Panel", "status": "ON", "records": 0, "login_status": "⏳ Pending First Login"
                }}
                edit_message(chat_id, msg_id, render_body_text("1️⃣ <b>Login URL</b>\n➡️ Enter Panel Login Link:"), reply_markup=get_cancel_kb())
                return
            elif t_key == "voltx":
                bot_settings["panels"].append({
                    "name": p_name, "type": "VoltX Panel", "status": "OFF",
                    "base_url": "", "api_key": "", "getnum_url": "", "getmsg_url": "", "traffic_url": "",
                    "lastSeenGetnumIds": []
                })
                save_db()
                handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "manage_voltx_panels", "id": "internal"})
                if chat_id in user_states: del user_states[chat_id]
                if chat_id in temp_data: del temp_data[chat_id]
                return
            else:
                # Generic SMS/API provider.  This also powers Fox SMS panels:
                # the admin can use a tokenized URL, a full URL, or both.
                bot_settings["panels"].append({
                    "name": p_name,
                    "type": "API Panel",
                    "provider_type": "Fox SMS" if t_key == "sms" else "Custom SMS API",
                    "status": "OFF",
                    "api_url": "",
                    "full_api_url": "",
                    "token": "",
                    "records": 0,
                    "needs_warmup": True,
                })
                save_db()
                handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "manage_api_panels", "id": "internal"})
                if chat_id in user_states: del user_states[chat_id]
                if chat_id in temp_data: del temp_data[chat_id]
                return

        elif state == "wait_for_p_api" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["api_url"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Token:</b> <code>{p.get('token', 'None')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_p_tok" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["token"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Token:</b> <code>{p.get('token', 'None')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_p_fapi" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["full_api_url"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Full API URL:</b> <code>{p.get('full_api_url', 'None')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_p_rec" and text:
            if text.isdigit():
                idx = temp_data[chat_id]["p_idx"]
                bot_settings["panels"][idx]["records"] = int(text)
                save_db()
                delete_message(chat_id, msg["message_id"])
                p = bot_settings["panels"][idx]
                
                ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Token:</b> <code>{p.get('token', 'None')}</code>"
                edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            else:
                send_message(chat_id, render_body_text("❌ Please enter a valid number! Try again."), reply_markup=get_cancel_kb())
            del user_states[chat_id]
            del temp_data[chat_id]
            return


        # ==========================================
        # 🌟 VoltX Panel Edit State Handlers
        # ==========================================
        elif state == "wait_for_voltx_base_url" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["base_url"] = text.strip().rstrip("/")
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            api_key_m = (p.get("api_key","")[:4]+"****"+p.get("api_key","")[-4:]) if len(p.get("api_key",""))>8 else p.get("api_key","None")
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status']=='ON' else '🔴 Stopped'}\n<b>Base URL:</b> <code>{p.get('base_url','None')}</code>\n<b>API Key:</b> <code>{api_key_m}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_for_voltx_api_key" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["api_key"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            api_key_m = (p.get("api_key","")[:4]+"****"+p.get("api_key","")[-4:]) if len(p.get("api_key",""))>8 else p.get("api_key","None")
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status']=='ON' else '🔴 Stopped'}\n<b>Base URL:</b> <code>{p.get('base_url','None')}</code>\n<b>API Key:</b> <code>{api_key_m}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_for_voltx_getnum_url" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["getnum_url"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>GetNum URL:</b> <code>{p.get('getnum_url','Auto')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_for_voltx_getmsg_url" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["getmsg_url"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>GetMsg URL:</b> <code>{p.get('getmsg_url','Auto')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_for_voltx_traffic_url" and text:
            idx = temp_data[chat_id]["p_idx"]
            bot_settings["panels"][idx]["traffic_url"] = text.strip()
            save_db()
            delete_message(chat_id, msg["message_id"])
            p = bot_settings["panels"][idx]
            ui_text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Traffic URL:</b> <code>{p.get('traffic_url','Auto')}</code>"
            edit_message(chat_id, temp_data[chat_id]["msg_id"], render_body_text(ui_text), reply_markup=panel_config_keyboard(idx))
            del user_states[chat_id]; del temp_data[chat_id]
            return

        # 🌟 VoltX Services State Handlers
        elif state == "wait_vx_srv_name" and text:
            srv = _canonical_label(text)  # PNV04: canonical platform name (merges case-duplicates)
            msg_id = temp_data[chat_id]["msg_id"]
            if "voltx_services" not in bot_settings: bot_settings["voltx_services"] = {}
            if srv not in bot_settings["voltx_services"]: bot_settings["voltx_services"][srv] = {}
            save_db()
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "manage_vx_srv", "id": "internal"})
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_vx_cnt_name" and text:
            srv = temp_data[chat_id]["srv"]
            msg_id = temp_data[chat_id]["msg_id"]
            cnt = _canonical_label(text)  # PNV04: canonical country name
            if cnt not in bot_settings["voltx_services"][srv]:
                bot_settings["voltx_services"][srv][cnt] = []
            save_db()
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": f"vx_srv_{srv}", "id": "internal"})
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "wait_vx_addr" and text:
            srv = temp_data[chat_id]["srv"]
            cnt = temp_data[chat_id]["cnt"]
            msg_id = temp_data[chat_id]["msg_id"]
            new_range = text.strip()
            if new_range not in bot_settings["voltx_services"][srv][cnt]:
                bot_settings["voltx_services"][srv][cnt].append(new_range)
            save_db()
            delete_message(chat_id, msg["message_id"])
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": f"vx_cnt_{srv}_{cnt}", "id": "internal"})
            del user_states[chat_id]; del temp_data[chat_id]
            return

        elif state == "set_abhi":
            msg_id = temp_data[chat_id]["msg_id"]
            key = temp_data[chat_id]["key"]
            try:
                if key in ["min_withdraw", "otp_reward", "refer_reward"]: bot_settings[key] = float(text)
                elif key in ["cooldown", "num_req", "num_share"]: bot_settings[key] = int(text)
                elif key == "bot_bio":
                    bot_settings[key] = "" if text.strip() in ("-", "clear", "none") else text.strip()[:120]
                else: bot_settings[key] = text
                save_db()
                if key == "bot_bio":
                    update_bot_bio()
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>"), reply_markup=abhi_control_keyboard())
            except:
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>\n\n❌ Invalid value!"), reply_markup=abhi_control_keyboard())
            del user_states[chat_id]
            del temp_data[chat_id]
            return

        elif state == "wait_for_cor_value" and text:
            msg_id = temp_data[chat_id]["msg_id"]
            iso = temp_data[chat_id]["cor_iso"]
            # PNV25 item 4: a service is attached to this prompt now, so the
            # reward is stored per-country-PER-SERVICE (nested dict), not
            # flat - same upgrade as OTP Work Rate.
            svc = temp_data[chat_id].get("cor_service")
            try:
                val = float(text.strip())
                if val < 0: raise ValueError
                if "country_otp_rewards" not in bot_settings:
                    bot_settings["country_otp_rewards"] = {}
                cor = bot_settings["country_otp_rewards"]
                if svc:
                    existing_entry = cor.get(iso.upper())
                    if not isinstance(existing_entry, dict):
                        existing_entry = {}  # migrate/replace a legacy flat value
                    existing_entry[svc] = val
                    cor[iso.upper()] = existing_entry
                else:
                    # Backward-compatible path (should not normally be hit anymore).
                    cor[iso.upper()] = val
                save_db()
                delete_message(chat_id, msg["message_id"])
                country_name = _owr_country_name(iso)
                answer_callback("", "")
                svc_label = f" — {svc}" if svc else ""
                edit_message(chat_id, msg_id,
                    render_body_text(f"✅ <b>Country OTP Reward Set!</b>\n🌍 Country: <b>{country_name}{svc_label}</b>\n💰 Reward: <b>{val} ৳</b>"),
                    reply_markup=cor_country_keyboard(iso))
            except:
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, msg_id, render_body_text("❌ Invalid amount! Enter a positive number (e.g. 0.5):"),
                    reply_markup={"inline_keyboard": [[{"text": "Cancel", "callback_data": "cor_list", "style": "danger"}]]})
            if chat_id in user_states: del user_states[chat_id]
            if chat_id in temp_data: del temp_data[chat_id]
            return

        elif state == "wait_for_owr_value" and text:
            msg_id = temp_data[chat_id]["msg_id"]
            iso = temp_data[chat_id]["owr_iso"]
            # PNV22 item 10: a service is attached to this prompt now, so the
            # rate is stored per-country-PER-SERVICE (nested dict), not flat.
            svc = temp_data[chat_id].get("owr_service")
            try:
                val = float(text.strip())
                if val < 0: raise ValueError
                if "otp_work_country_rewards" not in bot_settings:
                    bot_settings["otp_work_country_rewards"] = {}
                owr = bot_settings["otp_work_country_rewards"]
                if svc:
                    existing_entry = owr.get(iso.upper())
                    if not isinstance(existing_entry, dict):
                        existing_entry = {}  # migrate/replace a legacy flat value
                    existing_entry[svc] = val
                    owr[iso.upper()] = existing_entry
                else:
                    # Backward-compatible path (should not normally be hit anymore).
                    owr[iso.upper()] = val
                save_db()
                delete_message(chat_id, msg["message_id"])
                country_name = _owr_country_name(iso)
                answer_callback("", "")
                svc_label = f" — {svc}" if svc else ""
                edit_message(chat_id, msg_id,
                    render_body_text(f"✅ <b>OTP Work Rate Set!</b>\n🌍 Country: <b>{country_name}{svc_label}</b>\n💰 Rate: <b>{val} ৳</b>"),
                    reply_markup=owr_country_keyboard(iso))
            except:
                delete_message(chat_id, msg["message_id"])
                edit_message(chat_id, msg_id, render_body_text("❌ Invalid amount! Enter a positive number (e.g. 0.5):"),
                    reply_markup={"inline_keyboard": [[{"text": "Cancel", "callback_data": "owr_list", "style": "danger"}]]})
            if chat_id in user_states: del user_states[chat_id]
            if chat_id in temp_data: del temp_data[chat_id]
            return

        elif state == "wait_for_svclim_service" and text:
            msg_id = temp_data[chat_id]["msg_id"]
            iso = temp_data[chat_id]["svclim_iso"]
            svc = _canonical_label(text).strip().upper()
            if svc:
                limits = bot_settings.setdefault("service_limits", {})
                services = limits.setdefault(iso.upper(), [])
                if svc not in services:
                    services.append(svc)
                save_db()
            delete_message(chat_id, msg["message_id"])
            answer_callback("", "")
            edit_message(chat_id, msg_id, render_body_text(
                f"✅ <b>Service Limited!</b>\n🌍 Country: <b>{_owr_country_name(iso)}</b>\n🚫 Service: <b>{svc}</b>\n\nIts OTPs will still be delivered, just with no reward balance credited."
            ), reply_markup=service_limit_country_keyboard(iso))
            if chat_id in user_states: del user_states[chat_id]
            if chat_id in temp_data: del temp_data[chat_id]
            return

        elif state == "wait_for_withdraw_amount" and text:
            msg_id_to_edit = temp_data[chat_id].get("msg_id")
            try:
                amount = float(text.strip())
                bal = temp_data[chat_id]["balance"]
                min_w = bot_settings['min_withdraw']
                
                if amount < min_w:
                    if msg_id_to_edit: edit_message(chat_id, msg_id_to_edit, render_body_text(f"❌ Minimum withdrawal is {min_w} ৳!\n💰 Balance: {bal} ৳\n\n📝 Enter again:"), reply_markup=get_cancel_kb())
                    return
                if amount > bal:
                    if msg_id_to_edit: edit_message(chat_id, msg_id_to_edit, render_body_text(f"❌ You don't have enough balance!\n💰 Balance: {bal} ৳\n\n📝 Enter again:"), reply_markup=get_cancel_kb())
                    return
                    
                temp_data[chat_id]["amount"] = amount
                user_states[chat_id] = "wait_for_withdraw_number"
                if msg_id_to_edit:
                    _method = temp_data[chat_id]["method"]
                    edit_message(
                        chat_id,
                        msg_id_to_edit,
                        render_body_text(
                            f"📝 Enter your {_method} payment information "
                            "(number, account, username or any required details):"
                        ),
                        reply_markup=get_cancel_kb(),
                    )
            except ValueError:
                if msg_id_to_edit: edit_message(chat_id, msg_id_to_edit, render_body_text("❌ Invalid amount! Please enter a valid number."), reply_markup=get_cancel_kb())
            return

        elif state == "wait_for_direct_user_message":
            target_user_id = temp_data.get(chat_id, {}).get("target_user_id")
            message_id = msg.get("message_id")
            if not target_user_id or not message_id:
                return
            sent = api_call(
                "copyMessage",
                {
                    "chat_id": target_user_id,
                    "from_chat_id": chat_id,
                    "message_id": message_id,
                },
            )
            if sent.get("ok"):
                send_message(
                    chat_id,
                    render_body_text(
                        f"{PEM['ok']} Message sent to User ID "
                        f"<code>{target_user_id}</code>.\n"
                        "<i>You can send another message or press End SMS Mode.</i>"
                    ),
                )
            else:
                send_message(
                    chat_id,
                    render_body_text(
                        f"{PEM['no']} Could not send the message to User ID "
                        f"<code>{target_user_id}</code>."
                    ),
                )
            return

        elif state == "wait_for_user_chat_message":
            target_user_id = temp_data.get(chat_id, {}).get("chat_target_user_id")
            message_id = msg.get("message_id")
            if not target_user_id or not message_id:
                return
            # Chat may have been ended from the other side / another admin
            # claimed it in the meantime — double check ownership before
            # sending anything further.
            entry = get_active_user_chat(target_user_id)
            if not entry or str(entry.get("admin_id")) != str(chat_id):
                user_states.pop(chat_id, None)
                temp_data.pop(chat_id, None)
                send_message(chat_id, render_body_text("⚠️ This chat session is no longer active."))
                return
            # Completely plain delivery — no headline, exactly like the
            # existing one-way Direct SMS mode.
            api_call(
                "copyMessage",
                {
                    "chat_id": target_user_id,
                    "from_chat_id": chat_id,
                    "message_id": message_id,
                },
            )
            return

        elif state == "wait_for_withdraw_message":
            request_data = temp_data.get(chat_id, {})
            req_id = request_data.get("req_id")
            target_user_id = request_data.get("target_user_id")

            if not req_id or req_id not in pending_withdrawals:
                send_message(chat_id, render_body_text("⚠️ This withdrawal request is no longer pending."))
                user_states.pop(chat_id, None)
                temp_data.pop(chat_id, None)
                return

            message_id = msg.get("message_id")
            if not message_id:
                return

            # copyMessage keeps the original Telegram message type and
            # supports text, photo, video, voice, audio, document, sticker,
            # animation, contact, location, poll, and other copyable content.
            # The source is the admin's private chat; the only destination is
            # the withdrawal user.
            sent = api_call(
                "copyMessage",
                {
                    "chat_id": target_user_id,
                    "from_chat_id": chat_id,
                    "message_id": message_id,
                },
            )
            if sent.get("ok"):
                send_message(
                    chat_id,
                    render_body_text(
                        f"{PEM['ok']} Delivered only to User ID "
                        f"<code>{target_user_id}</code>.\n"
                        "<i>Send another message or press End Message Mode.</i>"
                    ),
                )
            else:
                send_message(
                    chat_id,
                    render_body_text(
                        f"{PEM['no']} Could not deliver this message to User ID "
                        f"<code>{target_user_id}</code>.\n"
                        "<i>This Telegram message type may not be copyable. Try again or end the mode.</i>"
                    ),
                )
            return

        elif state == "wait_for_2fa_key":
            msg_id_to_edit = temp_data[chat_id].get("msg_id")
            if not msg_id_to_edit:
                send_message(chat_id, render_body_text("❌ Error: Message not found. Try again."))
                del user_states[chat_id]
                return

            try:
                secret = text.strip().replace(" ", "")
                totp = pyotp.TOTP(secret)
                code = totp.now()
                remaining_time = 30 - (int(time.time()) % 30)
                
                success_txt = (
                    f"━━━━━━━━━━━━━━━\n"
                    f"《 🔐 <b>2FA CODE</b> 》\n"
                    f"━━━━━━━━━━━━━━━\n"
                    f"🔐 <b>CODE:</b> <code>{code}</code>\n"
                    f"━━━━━━━━━━━━━━━\n"
                    f"🕓 <b>EXPIRES IN:</b> {remaining_time}s\n"
                    f"━━━━━━━━━━━━━━━"
                )
                kb = [[{"text": f"Click to copy {code}", "icon_custom_emoji_id": "5353022963132174959", "copy_text": {"text": code}}],
                      [{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703", "callback_data": f"ref_2fa_{secret}"},
                       {"text": "New Code", "icon_custom_emoji_id": "5352552689983067014", "callback_data": "gen_2fa", "style": "danger"}],
                      [{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]
                edit_message(chat_id, msg_id_to_edit, render_body_text(success_txt), reply_markup={"inline_keyboard": kb})
            except:
                error_txt = "━━━━━━━━━━━━━━━\n《 ❌ <b>INVALID KEY</b> 》\n━━━━━━━━━━━━━━━\n⚠️ Invalid 2FA secret key! Please check and try again.\n━━━━━━━━━━━━━━━"
                cancel_kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cancel_2fa", "style": "danger"}]]}
                if msg_id_to_edit: edit_message(chat_id, msg_id_to_edit, render_body_text(error_txt), reply_markup=cancel_kb)
            return

        elif state == "wait_for_withdraw_number":
            msg_id_to_edit = temp_data[chat_id].get("msg_id")
            
            method = temp_data[chat_id]["method"]
            amount = temp_data[chat_id]["amount"]
            # Payment information is intentionally free-form. bKash/Nagad
            # may use a number, while Binance or another finance method may
            # use a username, email, wallet label, or other text.
            number = text.strip()
            req_id = f"W_{str(uuid.uuid4())[:6].upper()}"
            
            first_name = msg.get("from", {}).get("first_name", "User")
            last_name = msg.get("from", {}).get("last_name", "")
            full_name = f"{first_name} {last_name}".strip()
            
            update_balance(chat_id, -amount, allow_hold=False)  # PNV19: deductions always hit main balance
            pending_withdrawals[req_id] = {
                "user_id": chat_id,
                "amount": amount,
                "method": method,
                "number": number,
                "full_name": full_name,
                "chat_enabled": False,
                "chat_admin_id": None,
            }
            
            # Save withdrawal to local DB
            _save_local_withdrawal(req_id, {"user_id": str(chat_id), "amount": amount, "method": method, "status": "pending"})
                
            safe_number = html.escape(number)
            safe_method = html.escape(str(method))
            # PNV20: the withdrawal GROUP must never show the full payment
            # number/account (only the admins' private DM should) - masked
            # from this very first message, not just after approval.
            group_payment_display, group_wrap_ok = _withdrawal_payment_display(number, force_mask=True)
            group_payment_field = f"<code>{group_payment_display}</code>" if group_wrap_ok else group_payment_display
            # PNV26 item 11: boxed/table-style card, shared with the
            # approve/reject edit and the admin-panel inline view so every
            # withdrawal screen looks the same.
            admin_msg = _build_withdrawal_card(
                "PENDING", "⏳", chat_id, full_name, amount, method, f"<code>{safe_number}</code>", req_id,
            )
            group_msg = _build_withdrawal_card(
                "PENDING", "⏳", chat_id, full_name, amount, method, group_payment_field, req_id,
            )
            rendered_admin_msg = render_body_text(admin_msg)
            rendered_group_msg = render_body_text(group_msg)
            pending_withdrawals[req_id]["admin_message_text"] = rendered_admin_msg
            wd_kb = withdrawal_admin_keyboard(req_id)
            # Track all sent message IDs for later editing on approve/reject.
            # "kind" tells the approve/reject handler which text (full vs
            # masked) belongs on each message when it rewrites them.
            sent_messages = []  # list of {"chat_id": ..., "message_id": ..., "kind": "group"/"admin"}
            # Send to withdrawal group (masked payment info only)
            configured_w_group = str(bot_settings.get("w_group") or "").strip()
            if configured_w_group:
                try:
                    # Repair old settings saved as a bare numeric ID and keep
                    # the canonical value for future withdrawal requests.
                    w_group_id = parse_chat_id(configured_w_group)
                    if w_group_id != configured_w_group:
                        bot_settings["w_group"] = w_group_id
                        save_db()
                    res = send_message(w_group_id, rendered_group_msg, reply_markup=wd_kb)
                    if res.get("ok") and res.get("result"):
                        sent_messages.append({"chat_id": w_group_id, "message_id": res["result"]["message_id"], "kind": "group"})
                    else:
                        # Do not send this internal diagnostic to the
                        # submitter.  It used to appear in both admin and
                        # user chats when the submitter was also an admin.
                        description = (
                            res.get("description", "Telegram API rejected the message")
                            if isinstance(res, dict)
                            else "Invalid Telegram response"
                        )
                        print(
                            f"⚠️ Withdrawal group delivery failed "
                            f"[{w_group_id}]: {description}"
                        )
                except Exception as exc:
                    print(f"⚠️ Withdrawal group delivery error [{configured_w_group}]: {exc}")
            # PNV22 item 2: DM only Payment Admins (fallback to Owner alone if
            # none configured) - NOT every general admin anymore. Full,
            # unmasked payment info, same as before.
            payment_admin_ids = bot_settings.get("payment_admins") or [OWNER_ID]
            for adm_id in payment_admin_ids:
                if adm_id != chat_id:
                    try:
                        res = send_message(adm_id, rendered_admin_msg, reply_markup=wd_kb)
                        if res.get("ok") and res.get("result"):
                            sent_messages.append({"chat_id": adm_id, "message_id": res["result"]["message_id"], "kind": "admin"})
                    except: pass
            pending_withdrawals[req_id]["sent_messages"] = sent_messages
            
            kb = {"inline_keyboard": [[{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]}
            success_text = (
                f"{PEM['ok']} Your withdrawal request has been submitted!\n\n"
                f"🧾 <b>Req ID:</b> {req_id}\n"
                f"💰 <b>Amount:</b> {amount} ৳\n"
                f"🏦 <b>Method:</b> {safe_method}\n"
                f"📱 <b>Payment Info:</b> <code>{safe_number}</code>"
            )
            
            if msg_id_to_edit:
                edit_message(chat_id, msg_id_to_edit, render_body_text(success_text), reply_markup=kb)
            else:
                send_message(chat_id, render_body_text(success_text), reply_markup=kb)
                
            del user_states[chat_id]
            del temp_data[chat_id]
            return

    # --- Regular Commands ---
    if text.startswith("/getid"):
        user_states[chat_id] = "wait_for_effect_id"
        send_message(chat_id, render_body_text("🎉 <b>Send me one text message with Telegram animated effect.</b>\n\nI will reply with its effect ID if Telegram gives it to the bot."), reply_markup=get_cancel_kb())
        return

    if text.startswith("/start"):
        get_user(chat_id)
        _start_parts = text.split(maxsplit=1)
        if len(_start_parts) > 1 and _start_parts[1].lower().startswith("getnum_"):
            handle_start_getnum_deeplink(chat_id, _start_parts[1])
            return
        
        # --- PROCESS PENDING REFERRAL ---
        u_data = _get_local_user(chat_id)
        if u_data.get("referred_by") and not u_data.get("ref_paid"):
            inviter = u_data["referred_by"]
            _update_local_user(chat_id, {"ref_paid": True})
            reward = bot_settings.get("refer_reward", 0.2)
            update_balance(inviter, reward)
            _add_referral_earning(inviter, reward)
            _increment_local_user(inviter, "total_refers", 1)
            ref_msg = (
                f"{PEM['gift']} <b>New Referral !</b>\n"
                f"------------------\n"
                f"🔥 <b>You Received {reward} BDT</b>\n"
                f"------------------\n"
                f"{PEM['user']} <b>From User ID:</b> <code>{chat_id}</code>"
            )
            send_message(inviter, render_body_text(ref_msg))

        c_msg = bot_settings["custom_messages"].get("start", {})
        _fn = html.escape(str((msg.get("from") or {}).get("first_name") or "User"))
        txt = render_body_text(c_msg.get("text", f"{PEM['hi']} Welcome!").replace("{first_name}", _fn))
        # Start menu: inline buttons removed - only the welcome text + main menu keyboard.
        send_message(chat_id, txt, reply_markup=main_menu(chat_id))
            
    elif menu_key in ("TRAFFIC", "LIVE TRAFFIC"):
        txt, markup = build_traffic_ui()
        send_message(chat_id, txt, reply_markup=markup)

    elif menu_key == "AVAILABLE SERVICES":
        txt, markup = build_stock_avail_ui()
        send_message(chat_id, txt, reply_markup=markup)

    elif menu_key == "LEADERBOARD":
        if not bot_settings.get("leaderboard_on") and not is_admin(chat_id):
            send_message(chat_id, render_body_text("❌ Leaderboard is currently off."), reply_markup=main_menu(chat_id))
        else:
            lb_text, lb_markup = build_leaderboard_ui(chat_id)
            send_message(chat_id, lb_text, reply_markup=lb_markup)
        
    elif menu_key == "REFER":
        u_data = get_user(chat_id)
        ref_link = f"https://t.me/{BOT_USERNAME}?start={chat_id}"
        c_msg = bot_settings["custom_messages"].get("refer", {})
        
        raw_txt = c_msg.get("text", f"{PEM['gift']} Refer").replace("{ref_link}", ref_link).replace("{total_ref}", str(u_data.get('total_refers', 0))).replace("{ref_reward}", str(bot_settings['refer_reward']))
        txt = render_body_text(raw_txt)
        
        kb = [[{"text": "COPY LINK", "icon_custom_emoji_id": "5192739271886282680", "copy_text": {"text": ref_link}}]]
        for b in c_msg.get("buttons", []): 
            b_copy = b.copy()
            b_copy.pop("style", None)
            kb.append([b_copy])
        kb.append([{"text": "CLOSE", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}])
        
        send_message(chat_id, txt, reply_markup={"inline_keyboard": kb})

    elif menu_key == "WITHDRAW":
        withdrawal_text, withdrawal_markup = build_withdrawal_ui(chat_id)
        send_message(chat_id, withdrawal_text, reply_markup=withdrawal_markup)

    elif (menu_key in ("MY PROFILE", "MY WALLET", "WITHDRAWAL")
          or "PROFILE" in menu_key or "WALLET" in menu_key or "WITHDRAW" in menu_key):
        profile_text, profile_markup = build_profile_ui(chat_id)
        if menu_key == "MY WALLET":
            # MY WALLET should open without the Love message effect.
            send_message(chat_id, profile_text, reply_markup=profile_markup)
        else:
            res = send_message_with_effect(chat_id, profile_text, reply_markup=profile_markup, message_effect_id=PROFILE_MESSAGE_EFFECT_ID)
            if not res.get("ok"):
                # Final plain fallback so MY PROFILE always responds even if the
                # effect ID or Telegram markup is rejected unexpectedly.
                send_message(chat_id, profile_text, reply_markup=profile_markup)

    elif menu_key == "ADMIN PANEL" and is_admin(chat_id):
        send_message(chat_id, get_admin_text(), reply_markup=admin_panel_keyboard())

    elif menu_key == "GET NUMBER":
        if not get_available_services() and not get_otp_work_services():
            send_message(chat_id, render_body_text(f"{PEM['no']} No numbers or services available!"))
        else:
            txt, markup = get_service_selection_ui()
            send_message(chat_id, txt, reply_markup=markup)

    # PNV04: "Search Number" menu entry removed (feature retired).
    # PNV04: 2FA ONLINE now opens with the /2fa command (same screens as before).
    elif text in ("/2fa", "/2FA", "/2Fa") or menu_key == "2FA ONLINE":
        txt = "━━━━━━━━━━━━━━━\n《 🔐 <b>2FA ONLINE</b> 》\n━━━━━━━━━━━━━━━\n<i>Generate your 2FA security code instantly using your secret key.</i>\n━━━━━━━━━━━━━━━"
        kb = [[{"text": "Generate 2fa code", "icon_custom_emoji_id": "5353022963132174959", "callback_data": "gen_2fa"}],
              [{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]
        send_message(chat_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})

    elif menu_key == "SUPPORT":
        c_msg = bot_settings["custom_messages"].get("support", {})
        _saved = str(c_msg.get("text") or "").strip()
        # The admin's own edited text wins; the untouched old default (or an
        # empty text) is replaced by the new styled support message.
        if (not _saved) or _saved.endswith("Contact us for any help:"):
            txt = render_body_text(SUPPORT_DEFAULT_TEXT)
        else:
            txt = render_body_text(_saved)
        kb = []
        sup_link = bot_settings.get("support_link", "")
        if sup_link:
            kb.append([{"text": "Contact Admin", "icon_custom_emoji_id": "6267097569722111582", "url": sup_link}])
        for b in c_msg.get("buttons", []):
            b_copy = b.copy()
            b_copy.pop("style", None)
            kb.append([b_copy])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "close_msg", "style": "danger"}])
        send_message(chat_id, txt, reply_markup={"inline_keyboard": kb})

def expire_previous_number(chat_id):
    if chat_id in user_active_sessions:
        prev_data = user_active_sessions[chat_id]
        # PNV26 item 0: prev_data["msg_id"] no longer read here - this
        # function only cleans up routing state now; every caller already
        # redraws that same message itself right after calling this (see the
        # note further down).
        nums = prev_data["nums"]
        
        # Remove only the active routing entry.  The consumed ledger is kept,
        # so an expired number can never be allocated to another user.
        with _number_allocation_lock:
            for num in nums:
                # PNV19: keep a 10-minute "recall" record BEFORE wiping the
                # active routing entry, so a late OTP for this exact number
                # still reaches this user's inbox + reward instead of being
                # silently lost (the bug where changing numbers right before
                # an OTP lands meant it showed in the OTP group but nowhere
                # else).
                _remember_recall_owner(num, chat_id)
                _remove_number_from_map(num, local_assigned_numbers, chat_id)
                _remove_number_from_map(num, nexa_assigned_numbers, chat_id)
                _remove_number_from_map(num, voltx_assigned_numbers, chat_id)
        save_db()  # already async: only marks state dirty, see save_local_db()

        # PNV26 item 0: every current caller of expire_previous_number()
        # (Change Number / Change Service / Change Country) immediately
        # re-edits this EXACT same prev_msg_id with its own new content right
        # after calling this function - so the old blocking edit_message()
        # call that briefly showed "Number Expired" here was 100% wasted
        # network round-trip time on every single click: the user never even
        # saw it, it was overwritten a few milliseconds later. Removing it
        # cuts one full Telegram API round-trip off the critical path of
        # every change-number/service/country action.
        # NOTE: if a future caller expires a number WITHOUT immediately
        # redrawing prev_msg_id itself, that message will be left showing its
        # last "Waiting for OTP" content with no indication it expired - make
        # sure any new caller follows the same immediate-redraw pattern.
        del user_active_sessions[chat_id]

# Serialize messages and callbacks from the same chat.  Telegram can deliver
# a button callback while the preceding text update is still being processed.
def handle_message(msg):
    chat_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    if chat_id is not None and message_id is not None:
        message_key = (chat_id, message_id)
        with _message_seen_lock:
            if message_key in _message_seen:
                return
            _message_seen.add(message_key)
            _message_seen_order.append(message_key)
            while len(_message_seen_order) > _CALLBACK_SEEN_CAP:
                _message_seen.discard(_message_seen_order.popleft())
    lock = _chat_operation_lock(chat_id) if chat_id is not None else threading.RLock()
    with lock:
        try:
            return _handle_message_impl(msg)
        except Exception as exc:
            print(f"⚠️ Message handler error for chat {chat_id}: {type(exc).__name__}: {exc}")

# ==========================================
# Callback Query Handler
# ==========================================
def _handle_callback_impl(call):
    global total_assigned_stats, nexa_needs_warmup
    chat_id = call["message"]["chat"]["id"]
    chat_type = call["message"]["chat"].get("type", "private")
    data = call.get("data", "")

    # Each callback query is answered exactly ONCE: branches that need to show
    # text/alert answer it themselves; handle_callback() adds a final empty
    # answer for branches that do not.  (The old auto-answer thread answered
    # every query first, which made every later alert fail with
    # "query is too old ... or query ID is invalid".)

    if chat_type != "private" and not (
        data.startswith("wapp_")
        or data.startswith("wrej_")
        or data.startswith("wmsg_")
        or data.startswith("wchat_")
    ):
        answer_callback(call.get("id", ""))
        return

    msg_id = call["message"]["message_id"]

    if chat_type == "private":
        if is_user_banned(chat_id):
            answer_callback(call["id"], "🚫 You are banned from using this bot!", show_alert=True)
            return

        # PNV21: Maintenance Mode - non-admins get only the update notice for
        # ANY button press too (not just /start), admins pass through as-is.
        if bot_settings.get("maintenance_mode") and not is_admin(chat_id) and call.get("id") != "internal":
            answer_callback(call["id"], "\U0001F6E0 Bot update is running. Please try again later.", show_alert=True)
            return

        # Internal redraws are generated by the bot after a successful admin
        # action.  They must not be blocked by the user's force-join setting,
        # otherwise a newly added panel is saved but its list never appears.
        if not check_force_join(chat_id) and data != "check_fj" and call.get("id") != "internal":
            send_force_join_msg(chat_id)
            return

    if data == "check_fj":
        if check_force_join(chat_id):
            delete_message(chat_id, msg_id)
            send_message(chat_id, render_body_text(f"{PEM['ok']} Thanks for joining! You can now use the bot."), reply_markup=main_menu(chat_id))
            
            # --- PROCESS PENDING REFERRAL ---
            u_data = _get_local_user(chat_id)
            if u_data.get("referred_by") and not u_data.get("ref_paid"):
                inviter = u_data["referred_by"]
                _update_local_user(chat_id, {"ref_paid": True})
                reward = bot_settings.get("refer_reward", 0.2)
                update_balance(inviter, reward)
                _add_referral_earning(inviter, reward)
                _increment_local_user(inviter, "total_refers", 1)
                ref_msg = (
                    f"{PEM['gift']} <b>New Referral !</b>\n"
                    f"------------------\n"
                    f"🔥 <b>You Received {reward} BDT</b>\n"
                    f"------------------\n"
                    f"{PEM['user']} <b>From User ID:</b> <code>{chat_id}</code>"
                )
                send_message(inviter, render_body_text(ref_msg))
        else:
            answer_callback(call["id"], "❌ You haven't joined all channels yet!", show_alert=True)
        return

    if data == "close_msg":
        delete_message(chat_id, msg_id)
        
    elif data == "cancel_state":
        if chat_id in user_states: del user_states[chat_id]
        if chat_id in temp_data: del temp_data[chat_id]
        delete_message(chat_id, msg_id)

    elif data == "cancel_withdraw_message":
        user_states.pop(chat_id, None)
        temp_data.pop(chat_id, None)
        delete_message(chat_id, msg_id)
        answer_callback(call["id"], "Message mode cancelled.")

    elif data == "cancel_direct_user_message":
        user_states.pop(chat_id, None)
        temp_data.pop(chat_id, None)
        delete_message(chat_id, msg_id)
        answer_callback(call["id"], "SMS mode cancelled.")

    elif data.startswith("upl_bcast_all_") or data.startswith("upl_bcast_admin_"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        is_all = data.startswith("upl_bcast_all_")
        batch_id = data[len("upl_bcast_all_"):] if is_all else data[len("upl_bcast_admin_"):]
        batch = number_batches.get(batch_id)
        if not isinstance(batch, dict):
            answer_callback(call["id"], "❌ This upload batch no longer exists.", show_alert=True)
            try:
                edit_message(chat_id, msg_id, render_body_text(f"{PEM['no']} This upload batch no longer exists."))
            except Exception:
                pass
            return
        bcast_txt, claim_kb = _build_upload_broadcast_message(batch)
        if is_all:
            try:
                edit_message(chat_id, msg_id, render_body_text("📢 <i>Broadcasting new stock to ALL members...</i>"))
            except Exception:
                pass
            threading.Thread(target=_broadcast_new_stock_to_all, args=(bcast_txt, claim_kb, chat_id), daemon=True).start()
            answer_callback(call["id"], "📢 Broadcasting to all members...")
        else:
            try:
                edit_message(chat_id, msg_id, render_body_text(f"{PEM['ok']} Admins notified about the new stock."))
            except Exception:
                pass
            threading.Thread(target=_broadcast_new_stock_to_admins, args=(bcast_txt, claim_kb), daemon=True).start()
            answer_callback(call["id"], "✅ Admins notified.")

    elif data == "bcast_no_btn":
        if user_states.get(chat_id) != "wait_for_broadcast_button_choice":
            answer_callback(call["id"], "❌ Broadcast session expired.", show_alert=True)
            return
        _start_broadcast_job(chat_id, reply_markup=None)
        answer_callback(call["id"], "📢 Broadcast started.")

    elif data == "bcast_add_btn":
        # PNV21 item 3: no more manual "Button Name - https://link.com" entry.
        # The button is always this one, auto-built: bold "Get Number" with
        # its own icon, wired to the same service-selection screen as the
        # main-menu GET NUMBER button - clicking it shows all platforms.
        if user_states.get(chat_id) != "wait_for_broadcast_button_choice":
            answer_callback(call["id"], "❌ Broadcast session expired.", show_alert=True)
            return
        reply_markup = {"inline_keyboard": [[
            {"text": math_sans_bold("Get Number"), "icon_custom_emoji_id": "5188668557717684397", "callback_data": "bcast_get_number"},
        ]]}
        _start_broadcast_job(chat_id, reply_markup=reply_markup)
        answer_callback(call["id"], "📢 Broadcast started.")

    elif data == "bcast_get_number":
        if not get_available_services() and not get_otp_work_services():
            answer_callback(call["id"], "❌ No numbers or services available!", show_alert=True)
            return
        txt, markup = get_service_selection_ui()
        send_message(chat_id, txt, reply_markup=markup)
        answer_callback(call["id"])

    elif data == "cancel_2fa":
        if chat_id in user_states: del user_states[chat_id]
        if chat_id in temp_data: del temp_data[chat_id]
        txt = "━━━━━━━━━━━━━━━\n《 🔐 <b>2FA ONLINE</b> 》\n━━━━━━━━━━━━━━━\n<i>Generate your 2FA security code instantly using your secret key.</i>\n━━━━━━━━━━━━━━━"
        kb = [[{"text": "Generate 2fa code", "icon_custom_emoji_id": "5353022963132174959", "callback_data": "gen_2fa"}],
              [{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"])

    elif data == "gen_2fa":
        user_states[chat_id] = "wait_for_2fa_key"
        temp_data[chat_id] = {"msg_id": msg_id}
        txt = "━━━━━━━━━━━━━━━\n《 🔑 <b>ENTER 2FA KEY</b> 》\n━━━━━━━━━━━━━━━\n📝 <b>SEND YOUR 2FA SECRET KEY</b>\n━━━━━━━━━━━━━━━"
        kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cancel_2fa", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup=kb)
        answer_callback(call["id"])

    elif data.startswith("ref_2fa_"):
        secret = data.replace("ref_2fa_", "")
        try:
            totp = pyotp.TOTP(secret)
            code = totp.now()
            remaining_time = 30 - (int(time.time()) % 30)
            
            success_txt = (
                f"━━━━━━━━━━━━━━━\n"
                f"《 🔐 <b>2FA CODE</b> 》\n"
                f"━━━━━━━━━━━━━━━\n"
                f"🔐 <b>CODE:</b> <code>{code}</code>\n"
                f"━━━━━━━━━━━━━━━\n"
                f"🕓 <b>EXPIRES IN:</b> {remaining_time}s\n"
                f"━━━━━━━━━━━━━━━"
            )
            kb = [[{"text": f"Click to copy {code}", "icon_custom_emoji_id": "5353022963132174959", "copy_text": {"text": code}}],
                  [{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703", "callback_data": f"ref_2fa_{secret}"},
                   {"text": "New Code", "icon_custom_emoji_id": "5352552689983067014", "callback_data": "gen_2fa", "style": "danger"}],
                  [{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]
            
            edit_message(chat_id, msg_id, render_body_text(success_txt), reply_markup={"inline_keyboard": kb})
        except:
            answer_callback(call["id"], "❌ Error refreshing code!", show_alert=True)

    elif data == "cancel_abhi_edit":
        if chat_id in user_states: del user_states[chat_id]
        if chat_id in temp_data: del temp_data[chat_id]
        edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>"), reply_markup=abhi_control_keyboard())
        
    elif data == "dummy_alert":
        answer_callback(call["id"], "This feature will be added later!", show_alert=True)
        
    elif data == "refresh_traffic" or data == "traffic_view":
        txt, markup = build_traffic_ui()
        edit_message(chat_id, msg_id, txt, reply_markup=markup)
        if data == "refresh_traffic":
            answer_callback(call["id"], "\u2705 Traffic Refreshed!", show_alert=False)

    elif data == "traffic_stock":
        txt, markup = build_stock_avail_ui()
        edit_message(chat_id, msg_id, txt, reply_markup=markup)

    # --- User Management Flows Integration ---
    elif data == "user_management":
        edit_message(chat_id, msg_id, get_user_management_text(), reply_markup=user_management_keyboard())

    elif data in ("um_last_otp", "um_refresh_last_otp"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        last_otp_text, last_otp_markup = build_last_otp_users_ui()
        edit_message(chat_id, msg_id, last_otp_text, reply_markup=last_otp_markup)
        if data == "um_refresh_last_otp":
            answer_callback(call["id"], "\U0001F504 Last OTP list refreshed!")

    elif data in ("um_top_bal", "um_refresh_top_bal"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        top_bal_text, top_bal_markup = build_top_balance_ui()
        edit_message(chat_id, msg_id, top_bal_text, reply_markup=top_bal_markup)
        if data == "um_refresh_top_bal":
            answer_callback(call["id"], "\U0001F504 Top balance list refreshed!")

    elif data == "leaderboard_refresh":
        lb_text, lb_markup = build_leaderboard_ui(chat_id)
        edit_message(chat_id, msg_id, lb_text, reply_markup=lb_markup)
        answer_callback(call["id"], "\U0001F504 Leaderboard refreshed!")

    elif data in ("um_chat_list", "um_chat_list_refresh"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        chat_list_text, chat_list_markup = build_chat_user_list_ui()
        edit_message(chat_id, msg_id, chat_list_text, reply_markup=chat_list_markup)
        if data == "um_chat_list_refresh":
            answer_callback(call["id"], "\U0001F504 List refreshed!")

    elif data.startswith("um_chat_open_"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        try:
            target_user_id = int(data[len("um_chat_open_"):])
        except ValueError:
            answer_callback(call["id"], "❌ Invalid user ID!", show_alert=True)
            return
        existing = get_active_user_chat(target_user_id)
        if existing and str(existing.get("admin_id")) != str(chat_id):
            answer_callback(call["id"], "🚫 Another admin is already chatting with this user.", show_alert=True)
            return
        # If this admin already had a different chat open, close it first so
        # that user's replies stop relaying here once a new chat starts.
        prev_target = temp_data.get(chat_id, {}).get("chat_target_user_id") if user_states.get(chat_id) == "wait_for_user_chat_message" else None
        if prev_target and str(prev_target) != str(target_user_id):
            end_user_chat(prev_target)
        target_data = _get_local_user(target_user_id)
        display_name, username = _user_identity_from_data(target_user_id, target_data)
        prompt = send_message(
            chat_id,
            render_body_text(
                f"💬 <b>Live Chat Started</b>\n\n"
                f"👤 <b>{html.escape(display_name)}</b> "
                f"({html.escape(username)})\n"
                f"🆔 User ID: <code>{target_user_id}</code>\n\n"
                "Anything you send here is delivered to the user completely "
                "plain (no headline). Their replies will show up here bare "
                "(no ID tag). Press End Chat to stop both directions instantly."
            ),
            reply_markup={
                "inline_keyboard": [[{
                    "text": "END CHAT",
                    "icon_custom_emoji_id": "5267490665117275176",
                    "callback_data": f"um_chat_end_{target_user_id}",
                    "style": "danger",
                }]]
            },
        )
        if prompt.get("ok"):
            active_user_chats[str(target_user_id)] = {"admin_id": chat_id}
            user_states[chat_id] = "wait_for_user_chat_message"
            temp_data[chat_id] = {
                "chat_target_user_id": target_user_id,
                "prompt_msg_id": prompt.get("result", {}).get("message_id"),
            }
            try:
                _chat_start_label = math_sans_bold("YOU'RE NOW CHATTING WITH AN ADMIN")
                send_message(
                    target_user_id,
                    render_body_text(
                        f'<tg-emoji emoji-id="5454031514373213502">💬</tg-emoji> '
                        f"<b>{_chat_start_label}</b>"
                    ),
                )
            except Exception:
                pass
            answer_callback(call["id"], "✅ Chat opened — check your private chat.")
        else:
            answer_callback(call["id"], "❌ Start the bot in private chat first.", show_alert=True)

    elif data.startswith("um_chat_end_"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        try:
            target_user_id = int(data[len("um_chat_end_"):])
        except ValueError:
            target_user_id = None
        if target_user_id is not None:
            end_user_chat(target_user_id)
            try:
                send_message(
                    target_user_id,
                    render_body_text(
                        f'<tg-emoji emoji-id="5453988307002213357">🛑</tg-emoji> '
                        f"<b>{math_sans_bold('ADMIN HAS ENDED THE CHAT')}</b>"
                    ),
                )
            except Exception:
                pass
        if user_states.get(chat_id) == "wait_for_user_chat_message":
            user_states.pop(chat_id, None)
            temp_data.pop(chat_id, None)
        try:
            edit_message(chat_id, msg_id, render_body_text("🛑 <b>Chat ended.</b> Both directions are now stopped."), reply_markup={"inline_keyboard": []})
        except Exception:
            pass
        answer_callback(call["id"], "🛑 Chat ended.")

    elif data.startswith("um_sms_"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "🚫 Admins only!", show_alert=True)
            return
        try:
            target_user_id = int(data[len("um_sms_"):])
        except ValueError:
            answer_callback(call["id"], "❌ Invalid user ID!", show_alert=True)
            return
        target_data = _get_local_user(target_user_id)
        display_name, username = _user_identity_from_data(target_user_id, target_data)
        prompt = send_message(
            chat_id,
            render_body_text(
                f"💬 <b>Direct SMS Mode</b>\n\n"
                f"👤 <b>{html.escape(display_name)}</b> "
                f"({html.escape(username)})\n"
                f"🆔 User ID: <code>{target_user_id}</code>\n\n"
                "Send text, photo, video, voice, audio, document, sticker "
                "or another copyable Telegram message. Only this user will receive it."
            ),
            reply_markup={
                "inline_keyboard": [[{
                    "text": "END SMS MODE",
                    "icon_custom_emoji_id": "5267490665117275176",
                    "callback_data": "cancel_direct_user_message",
                    "style": "danger",
                }]]
            },
        )
        if prompt.get("ok"):
            user_states[chat_id] = "wait_for_direct_user_message"
            temp_data[chat_id] = {
                "target_user_id": target_user_id,
                "prompt_msg_id": prompt.get("result", {}).get("message_id"),
            }
            answer_callback(call["id"], "✅ Check your private chat to send the SMS.")
        else:
            answer_callback(
                call["id"],
                "❌ Start the bot in private chat first.",
                show_alert=True,
            )

    elif data == "um_manage_balance":
        if chat_id in user_states: del user_states[chat_id]
        edit_message(chat_id, msg_id, render_body_text("💰 <b>MANAGE BALANCE</b>"), reply_markup=manage_balance_keyboard())

    elif data == "um_check_balance":
        user_states[chat_id] = "wait_for_um_bal_uid"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the User ID to Manage Balance:"), reply_markup=get_cancel_kb())

    elif data == "um_toggle_hold":
        new_state = not bool(bot_settings.get("hold_balance_on"))
        bot_settings["hold_balance_on"] = new_state
        if not new_state:
            # Hold just turned OFF - release every user's pending balance now.
            released = _release_all_pending_balances()
            save_db()
            answer_callback(call["id"], f"✅ Hold Balance OFF. Released pending balance for {released} user(s).", show_alert=True)
        else:
            save_db()
            answer_callback(call["id"], "✅ Hold Balance ON. New OTP/referral earnings will be held as pending.", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text("💰 <b>MANAGE BALANCE</b>"), reply_markup=manage_balance_keyboard())

    elif data == "um_ban_unban":
        user_states[chat_id] = "wait_for_um_ban_uid"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the User ID to Ban or Unban:"), reply_markup=get_cancel_kb())

    elif data == "um_user_profile":
        user_states[chat_id] = "wait_for_um_prof_uid"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the User ID to View Profile:"), reply_markup=get_cancel_kb())

    # --- Menu Design Integration ---
    elif data == "menu_design_list":
        edit_message(chat_id, msg_id, render_body_text(f"🎨 <b>Menu Design Editor</b>\n\nSelect a menu block to edit its Body Text and Inline Buttons. You can use Premium Emojis too!"), reply_markup=menu_design_list_keyboard())

    elif data == "md_reset_defaults":
        bot_settings["custom_messages"] = DEFAULT_CUSTOM_MESSAGES.copy()
        save_db()
        answer_callback(call["id"], "✅ Resetted to Premium Defaults!", show_alert=True)

    elif data.startswith("md_edit_"):
        answer_callback(call["id"])
        if chat_id in user_states: del user_states[chat_id]
        if chat_id in temp_data: del temp_data[chat_id]
        key = data.replace("md_edit_", "")
        cm_text = render_body_text(bot_settings["custom_messages"].get(key, {}).get("text", "..."))
        try:
            edit_message(chat_id, msg_id, render_body_text(f"🎨 <b>Editing: {key.upper()}</b>\n\nPreview of current Text:\n{cm_text}"), reply_markup=menu_edit_options_keyboard(key))
        except: pass

    elif data.startswith("md_text_"):
        key = data.replace("md_text_", "")
        user_states[chat_id] = "wait_for_menu_text"
        temp_data[chat_id] = {"msg_id": msg_id, "menu_key": key}
        edit_message(chat_id, msg_id, render_body_text(f"?? <b>Edit Body: {key.upper()}</b>\n\nSend the new text. You can use any Premium Emoji and any Telegram formatting here (Bold, Italic, Underline, Strikethrough, Spoiler, Quote, Code, Links), the same way you format a normal Telegram message."), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"md_edit_{key}", "style": "danger"}]]})

    elif data.startswith("md_btns_"):
        answer_callback(call["id"]) 
        if chat_id in user_states: del user_states[chat_id] 
        if chat_id in temp_data: del temp_data[chat_id]
        key = data.replace("md_btns_", "")
        try:
            edit_message(chat_id, msg_id, render_body_text(f"⚙️ <b>Edit Inline Buttons: {key.upper()}</b>"), reply_markup=menu_buttons_list_keyboard(key))
        except: pass

    elif data.startswith("md_addbtn_"):
        key = data.replace("md_addbtn_", "")
        user_states[chat_id] = "wait_for_menu_btn"
        temp_data[chat_id] = {"msg_id": msg_id, "menu_key": key}
        edit_message(chat_id, msg_id, render_body_text(f"➕ <b>Add Button: {key.upper()}</b>\n\nSend custom button in this format:\n<code>Button Text - https://link.com</code>\n\n<i>(Only normal Emojis supported here!)</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"md_btns_{key}", "style": "danger"}]]})

    elif data.startswith("md_delbtn_"):
        parts = data.split("_")
        key = parts[2]
        b_idx = int(parts[3])
        if b_idx < len(bot_settings["custom_messages"][key]["buttons"]):
            del bot_settings["custom_messages"][key]["buttons"][b_idx]
            save_db()
            answer_callback(call["id"], "✅ Button Deleted!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text(f"⚙️ <b>Edit Inline Buttons: {key.upper()}</b>"), reply_markup=menu_buttons_list_keyboard(key))

    elif data == "profile_refresh":
        profile_text, profile_markup = build_profile_ui(chat_id)
        edit_message(chat_id, msg_id, profile_text, reply_markup=profile_markup)

    elif data == "profile_refer":
        referral_text, referral_markup = build_referral_ui(chat_id)
        edit_message(chat_id, msg_id, referral_text, reply_markup=referral_markup)

    elif data == "profile_withdraw":
        withdrawal_text, withdrawal_markup = build_withdrawal_ui(chat_id)
        edit_message(chat_id, msg_id, withdrawal_text, reply_markup=withdrawal_markup)

    elif data.startswith("sel_wm_"):
        method = data.replace("sel_wm_", "")
        if method.casefold() not in {item.casefold() for item in ALLOWED_WITHDRAWAL_METHODS}:
            answer_callback(call["id"], "❌ This withdrawal method is not available.", show_alert=True)
            return
        if not _wm_on(method):
            answer_callback(call["id"], "❌ This withdrawal method is currently turned off.", show_alert=True)
            return
        bal = get_user(chat_id).get('balance', 0.0)
        min_w = bot_settings['min_withdraw']
        
        if bal < min_w:
            answer_callback(call["id"], f"❌ Insufficient balance! Minimum {min_w} ৳ required.", show_alert=True)
            return
            
        temp_data[chat_id] = {"method": method, "balance": bal, "msg_id": msg_id}
        user_states[chat_id] = "wait_for_withdraw_amount"
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['ok']} Method: {method}\n💰 Available Balance: {bal} ৳\n\n📝 Enter the amount you want to withdraw (Min: {min_w} ৳):"), reply_markup=get_cancel_kb())
        answer_callback(call["id"])

    elif data == "test_message_flow":
        sims = active_test_simulations
        total_running = sum(1 for s in sims.values() if s.get("running"))
        kb = []
        for sim_id, sim in list(sims.items()):
            status = "🟢" if sim.get("running") else "🔴"
            sent = sim.get("total_sent", 0)
            rate = sim.get("rate_per_hour", 120)
            day_total = rate * 24
            label = f"{status} {sim['flag']} {sim['iso']} {sim['platform']} ({sent}/{day_total} @{rate}/hr)"
            kb.append([{"text": label[:60], "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"stop_test_sim_{sim_id}", "style": "danger"}])
        kb.append([{"text": "➕ Add New Simulation", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_test_sim"}])
        if sims:
            kb.append([{"text": "⛔ Stop All Simulations", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "stop_all_test_sims", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings"}])
        txt = (
            f"🧪 <b>Test Simulation Panel</b>\n\n"
            f"<b>Active:</b> {total_running}　<b>Total:</b> {len(sims)}\n\n"
            f"<i>Each simulation sends a configurable number of fake OTPs per hour (default 120/hr = 2,880/24h)\n"
            f"randomly spread within every hour, to all Forward Groups.\n"
            f"Tap a simulation row to stop it.</i>"
        )
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})

    elif data == "add_test_sim":
        user_states[chat_id] = "wait_for_sim_input"
        temp_data[chat_id] = {"msg_id": msg_id}
        txt = (
            "🧪 <b>Add Test Simulation</b>\n\n"
            "Send one line in this format:\n"
            "<code>🇧🇩 BD Facebook 880 #EN 123-456 @5 |Your code is {otp}</code>\n\n"
            "• <b>Flag emoji</b> — country flag (🇧🇩)\n"
            "• <b>ISO code</b> — 2-letter code (BD)\n"
            "• <b>Platform name</b> — app/service (Facebook)\n"
            "• <b>Dial code</b> — numeric (880)\n"
            "• <b>Language tag</b> — #EN, #AR … <i>(optional)</i>\n"
            "• <b>OTP pattern</b> — sets digit count &amp; style <i>(optional)</i>\n\n"
            "  <code>12345</code>   → 5-digit OTP, no separator\n"
            "  <code>123-45</code>  → 5-digit OTP with dash (3+2)\n"
            "  <code>123-456</code> → 6-digit OTP with dash (3+3)\n"
            "  <i>(omit for default 6-digit)</i>\n\n"
            "• <b>Rate</b> — <code>@5</code> = 5 fake OTPs every hour (120/day if omitted) <i>(optional)</i>\n\n"
            "• <b>Custom SMS text</b> — put <code>|</code> then your own message, use "
            "<code>{otp}</code> where the generated code should appear <i>(optional)</i>\n"
            "  <code>|Your WhatsApp code is {otp}, valid 5 min.</code>\n"
            "  <i>(omit to keep the auto-generated \"PLATFORM OTP is your verification code\" text)</i>\n\n"
            "<i>Messages for each hour are randomly spread across that hour's 60 minutes.</i>"
        )
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": [
            [{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "test_message_flow", "style": "danger"}]
        ]})

    elif data.startswith("stop_test_sim_"):
        sim_id = data[len("stop_test_sim_"):]
        if sim_id in active_test_simulations:
            active_test_simulations[sim_id]["stop_event"].set()
            active_test_simulations[sim_id]["running"] = False
            del active_test_simulations[sim_id]
            answer_callback(call["id"], "✅ Simulation stopped!", show_alert=True)
        else:
            answer_callback(call["id"], "⚠️ Simulation not found (may have already finished).", show_alert=True)
        handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "test_message_flow", "id": "internal"})

    elif data == "stop_all_test_sims":
        for sim in active_test_simulations.values():
            sim["stop_event"].set()
            sim["running"] = False
        active_test_simulations.clear()
        answer_callback(call["id"], "✅ All simulations stopped!", show_alert=True)
        handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "test_message_flow", "id": "internal"})

    elif data == "manage_emojis":
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['star']} <b>Premium Emoji Management</b>\n\nUpload your TXT files or manually add them below:"), reply_markup=emoji_settings_keyboard())

    elif data == "up_flags_txt":
        user_states[chat_id] = "wait_for_flag_txt"
        edit_message(chat_id, msg_id, render_body_text("📂 Please upload the <b>Flag Emojis</b> <code>.txt</code> file."), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_emojis", "style": "danger"}]]})

    elif data == "up_apps_txt":
        user_states[chat_id] = "wait_for_app_txt"
        edit_message(chat_id, msg_id, render_body_text("📂 Please upload the <b>Service Apps</b> <code>.txt</code> file."), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_emojis", "style": "danger"}]]})

    elif data == "add_single_emoji":
        user_states[chat_id] = "wait_for_emoji_extract"
        edit_message(chat_id, msg_id, render_body_text("📝 Send any Premium Emoji (e.g.: 🇧🇩 or 🚫):"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_emojis", "style": "danger"}]]})

    elif data == "add_emoji_by_id":
        # PNV04: add a premium emoji WITHOUT sending a Premium message -
        # just type the emoji and its custom emoji ID.
        user_states[chat_id] = "wait_for_emoji_by_id"
        edit_message(chat_id, msg_id, render_body_text(
            "🔢 <b>ADD EMOJI BY ID</b>\n\n"
            "Send the emoji and its ID in this format:\n"
            "<code>🙂 | 1234567890123456789</code>\n\n"
            "<i>(emoji first, then the ID, separated by |)</i>\n\n"
            "✅ No Premium account needed - just type it."
        ), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_emojis", "style": "danger"}]]})

    elif data == "dl_body_txt":
        content = generate_emoji_txt("body")
        if content:
            send_document(chat_id, "Body_Emojis.txt", content)
            answer_callback(call["id"], "✅ Downloaded!")
        else:
            answer_callback(call["id"], "❌ No Body Emojis found!", show_alert=True)

    elif data == "dl_flags_txt":
        content = generate_emoji_txt("flags")
        if content:
            send_document(chat_id, "Flag_Emojis.txt", content)
            answer_callback(call["id"], "✅ Downloaded!")
        else:
            answer_callback(call["id"], "❌ No Flag Emojis found!", show_alert=True)

    elif data == "dl_apps_txt":
        content = generate_emoji_txt("apps")
        if content:
            send_document(chat_id, "Service_Apps.txt", content)
            answer_callback(call["id"], "✅ Downloaded!")
        else:
            answer_callback(call["id"], "❌ No App Emojis found!", show_alert=True)

    elif data == "del_all_flags":
        bot_settings["premium_flags"] = {}
        save_db()
        answer_callback(call["id"], "✅ All Premium Flags Deleted Successfully!", show_alert=True)

    elif data == "broadcast_msg":
        user_states[chat_id] = "wait_for_broadcast"
        temp_data.pop(chat_id, None)
        edit_message(chat_id, msg_id, render_body_text("📢 <b>Broadcast Mode</b>\n\nSend the message you want to broadcast (text, photo, video, file, etc). An imgbb/imgur image or GIF link in your text will be auto-sent as native media, with the link hidden.\n\nAfter that I will ask if you want to add a button."), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]]})

    elif data == "upload_num":
        user_states[chat_id] = "wait_for_txt"
        edit_message(chat_id, msg_id, render_body_text("📂 Please upload the numbers in a <b>.txt</b> file."), reply_markup={"inline_keyboard": [[{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]]})

    elif data == "delete_files":
        kb = []
        for b_id, b_data in number_batches.items():
            kb.append([{"text": f"{b_data['filename']} ({len(b_data['numbers'])})", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"del_b_{b_id}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin"}])
        txt = "🗑 Select a file to delete:" if len(kb) > 1 else f"{PEM['no']} No files found."
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})

    elif data.startswith("del_b_"):
        b_id = data.split("del_b_")[1]
        if b_id in number_batches:
            del number_batches[b_id]
            save_db()
            _rebuild_batch_index()  # PNV04: keep OTP attribution correct
            answer_callback(call["id"], "✅ File deleted!", show_alert=True)
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "delete_files", "id": "internal"})

    elif data == "show_used":
        all_nums = set()
        for b in number_batches.values():
            for n in b["numbers"]:
                all_nums.add(n["num"].replace("+", "").strip())
        for n in used_numbers_list:
            all_nums.add(n.replace("+", "").strip())
        otp_used = [n for n in all_nums if n in otp_received_numbers]
        kb = {"inline_keyboard": [[{"text": "Download TXT", "icon_custom_emoji_id": "5257969839313526622", "callback_data": "dl_used"}], [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_stock", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['ok']} <b>Used Numbers (OTP Received):</b> {len(otp_used)}"), reply_markup=kb)

    elif data == "show_unused":
        all_nums = set()
        for b in number_batches.values():
            for n in b["numbers"]:
                all_nums.add(n["num"].replace("+", "").strip())
        for n in used_numbers_list:
            all_nums.add(n.replace("+", "").strip())
        otp_unused = [n for n in all_nums if n not in otp_received_numbers]
        kb = {"inline_keyboard": [[{"text": "Download TXT", "icon_custom_emoji_id": "5257969839313526622", "callback_data": "dl_unused"}], [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_stock", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['rocket']} <b>Unused Numbers (No OTP):</b> {len(otp_unused)}"), reply_markup=kb)

    elif data == "stock_main":
        edit_message(chat_id, msg_id, render_body_text("📦 <b>NUMBER STOCK</b>"), reply_markup=stock_menu_keyboard())

    elif data == "back_to_stock":
        edit_message(chat_id, msg_id, render_body_text("📦 <b>NUMBER STOCK</b>"), reply_markup=stock_menu_keyboard())

    elif data == "stock_status":
        txt, kb2 = build_stock_status()
        edit_message(chat_id, msg_id, txt, reply_markup=kb2)

    elif data == "stock_pending_withdrawals":
        # PNV22 item 15: placed in the Stock screen per the admin's explicit request.
        edit_message(chat_id, msg_id, render_body_text(
            f"💸 <b>PENDING WITHDRAWALS</b>\n\n🧾 Total pending: <b>{len(pending_withdrawals)}</b>\nTap a request to view/act on it:"
        ), reply_markup=stock_pending_withdrawals_keyboard())

    elif data.startswith("stock_wd_view_"):
        req_id = data.replace("stock_wd_view_", "")
        req_data = pending_withdrawals.get(req_id)
        if not req_data:
            answer_callback(call["id"], "⚠️ This request is no longer pending (already handled).", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text(
                f"💸 <b>PENDING WITHDRAWALS</b>\n\n🧾 Total pending: <b>{len(pending_withdrawals)}</b>"
            ), reply_markup=stock_pending_withdrawals_keyboard())
            return
        # PNV26 item 11: same shared boxed/table template as the new-request
        # and approve/reject cards - this fallback only fires for very old
        # pending_withdrawals rows saved before "admin_message_text" existed.
        full_text = req_data.get("admin_message_text") or render_body_text(
            _build_withdrawal_card(
                "PENDING", "⏳",
                req_data.get("user_id"),
                req_data.get("full_name", req_data.get("user_id")),
                req_data.get("amount"),
                req_data.get("method", ""),
                f"<code>{html.escape(str(req_data.get('number', '')))}</code>",
                req_id,
            )
        )
        # Reuses the SAME approve/reject buttons (and the same is_payment_admin
        # gate already enforced in the wapp_/wrej_ handlers) as the DM flow.
        edit_message(chat_id, msg_id, full_text, reply_markup=withdrawal_admin_keyboard(req_id))

    elif data == "dl_used":
        all_nums = set()
        for b in number_batches.values():
            for n in b["numbers"]:
                all_nums.add(n["num"].replace("+", "").strip())
        for n in used_numbers_list:
            all_nums.add(n.replace("+", "").strip())
        otp_used = [n for n in all_nums if n in otp_received_numbers]
        if not otp_used:
            answer_callback(call["id"], "No OTP received numbers found!", show_alert=True)
            return
        content = "\n".join(otp_used).encode('utf-8')
        send_document(chat_id, "used_otp_numbers.txt", content)
        answer_callback(call["id"])

    elif data == "dl_unused":
        all_nums = set()
        for b in number_batches.values():
            for n in b["numbers"]:
                all_nums.add(n["num"].replace("+", "").strip())
        for n in used_numbers_list:
            all_nums.add(n.replace("+", "").strip())
        otp_unused = [n for n in all_nums if n not in otp_received_numbers]
        if not otp_unused:
            answer_callback(call["id"], "All numbers have received OTP!", show_alert=True)
            return
        content = "\n".join(otp_unused).encode('utf-8')
        send_document(chat_id, "unused_no_otp_numbers.txt", content)
        answer_callback(call["id"])

    elif data == "lb_main":
        txt = f"━━━━━━━━━━━━━━━\n《 {PEM['admin']} <b>LEADER BOARD MENU</b> 》\n━━━━━━━━━━━━━━━\n<i>Select a category to view the top performers or history.</i>\n━━━━━━━━━━━━━━━"
        kb = [
            [{"text": "Top Referrers", "icon_custom_emoji_id": "5420145051336485498", "callback_data": "lb_top_refs"}],
            [{"text": "Top OTP Receivers", "icon_custom_emoji_id": "5353001161878182134", "callback_data": "lb_top_otps"}],
            [{"text": "Withdrawal History", "icon_custom_emoji_id": "5348469219761626211", "callback_data": "lb_w_history"}],
            [{"text": "Back to Admin", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "back_to_admin", "style": "danger"}]
        ]
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})

    elif data.startswith("lb_"):
        sub = data.replace("lb_", "")
        edit_message(chat_id, msg_id, render_body_text("⌛ <i>Fetching Data...</i>"))
        
        num_map = {"1": "1️⃣", "2": "2️⃣", "3": "3️⃣", "4": "4️⃣", "5": "5️⃣", "6": "6️⃣", "7": "7️⃣", "8": "8️⃣", "9": "9️⃣", "0": "0️⃣"}
        def get_p_num(n): return "".join([num_map.get(c, c) for c in str(n)])
        
        try:
            if sub == "top_refs":
                title, field, limit_n, icon = "TOP 5 REFERRERS", "total_refers", 5, PEM.get('user', '👥')
                res_txt = ""
                count = 1
                if not res_txt:
                    sorted_users = sorted(local_users_db.items(), key=lambda x: x[1].get(field, 0), reverse=True)[:limit_n]
                    for uid, d in sorted_users:
                        if d.get(field, 0) > 0:
                            p = "└" if count == limit_n else "├"
                            res_txt += f"{p} {get_p_num(count)} <a href='tg://user?id={uid}'>{uid}</a> ➔ <b>{d.get(field,0)}</b>\n"
                            count += 1
                if not res_txt: res_txt = "└ <i>No data found.</i>\n"

            elif sub == "top_otps":
                title, field, limit_n, icon = "TOP 5 OTP RECEIVERS", "total_otps", 5, PEM.get('msg', '📩')
                res_txt = ""
                count = 1
                if not res_txt:
                    sorted_users = sorted(local_users_db.items(), key=lambda x: x[1].get(field, 0), reverse=True)[:limit_n]
                    for uid, d in sorted_users:
                        if d.get(field, 0) > 0:
                            p = "└" if count == limit_n else "├"
                            res_txt += f"{p} {get_p_num(count)} <a href='tg://user?id={uid}'>{uid}</a> ➔ <b>{d.get(field,0)}</b>\n"
                            count += 1
                if not res_txt: res_txt = "└ <i>No data found.</i>\n"

            elif sub == "w_history":
                title, limit_n, icon = "LAST 10 WITHDRAWALS", 10, PEM.get('money', '💸')
                res_txt = ""
                count = 1
                if not res_txt:
                    sorted_ws = sorted(local_withdrawals_db.items(), key=lambda x: x[1].get("timestamp", 0), reverse=True)[:limit_n]
                    for wid, d in sorted_ws:
                        s = str(d.get('status','Pending')).lower()
                        stat_icon = PEM.get('ok','✅') if s in ["approved","success"] else PEM.get('no','❌') if s=="rejected" else "⏳"
                        uid = d.get('user_id','User')
                        p = "└" if count == limit_n else "├"
                        res_txt += f"{p} {get_p_num(count)} <a href='tg://user?id={uid}'>{uid}</a> ➔ <b>{d.get('amount',0)}৳</b> {stat_icon}\n"
                        count += 1
                if not res_txt: res_txt = "└ <i>No history found.</i>\n"

            final_msg = f"━━━━━━━━━━━━━━━\n{icon} <b>{title}</b>\n━━━━━━━━━━━━━━━\n{res_txt}━━━━━━━━━━━━━━━"
            kb = [[{"text": "Refresh", "icon_custom_emoji_id": "5420155432272438703", "callback_data": data}, {"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "lb_main", "style": "danger"}]]
            edit_message(chat_id, msg_id, render_body_text(final_msg), reply_markup={"inline_keyboard": kb})

        except Exception as e:
            edit_message(chat_id, msg_id, render_body_text(f"❌ Error: {e}"), reply_markup={"inline_keyboard": [[{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "lb_main", "style": "danger"}]]})

    elif data == "back_to_admin":
        if chat_id in user_states: del user_states[chat_id]
        edit_message(chat_id, msg_id, get_admin_text(), reply_markup=admin_panel_keyboard())
        
    elif data == "system_settings":
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['gear']} <b>System Settings</b>\nManage advanced bot configurations below:"), reply_markup=system_settings_keyboard())


    # ==========================================
    # 🌟 VoltX Services Management Callbacks
    # ==========================================
    elif data == "manage_vx_srv":
        if "voltx_services" not in bot_settings: bot_settings["voltx_services"] = {}
        vx_srvs = bot_settings["voltx_services"]
        kb = []
        for srv_name in vx_srvs:
            cnt_count = len(vx_srvs[srv_name])
            kb.append([{"text": f"📦 {srv_name} ({cnt_count} countries)", "icon_custom_emoji_id": "5192739271886282680", "callback_data": f"vx_srv_{srv_name}"}])
        kb.append([{"text": "➕ Add Service", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "vx_add_srv"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_panels", "style": "danger"}])
        edit_message(chat_id, msg_id, render_body_text(f"📦 <b>VoltX Services Manager</b>\nManage your VoltX API-based services below:"), reply_markup={"inline_keyboard": kb})

    elif data == "vx_add_srv":
        user_states[chat_id] = "wait_vx_srv_name"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the <b>Service Name</b>:\n<i>Example: WhatsApp</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_vx_srv", "style": "danger"}]]})

    elif data.startswith("vx_srv_"):
        srv = data[7:]
        if srv not in bot_settings.get("voltx_services", {}):
            answer_callback(call["id"], "❌ Service not found!", show_alert=True)
            return
        vx_cnt = bot_settings["voltx_services"].get(srv, {})
        kb = []
        for cnt_name, ranges in vx_cnt.items():
            kb.append([{"text": f"🏳️ {cnt_name} ({len(ranges)} ranges)", "icon_custom_emoji_id": DEFAULT_COUNTRY_ICON_ID, "callback_data": f"vx_cnt_{srv}_{cnt_name}"}])
        kb.append([{"text": "➕ Add Country", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"vx_add_cnt_{srv}"}])
        kb.append([{"text": "🗑 Delete Service", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"vx_del_srv_{srv}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_vx_srv"}])
        edit_message(chat_id, msg_id, render_body_text(f"🌍 <b>{srv} Countries</b>\nManage countries for this VoltX service:"), reply_markup={"inline_keyboard": kb})

    elif data.startswith("vx_add_cnt_"):
        srv = data[11:]
        user_states[chat_id] = "wait_vx_cnt_name"
        temp_data[chat_id] = {"msg_id": msg_id, "srv": srv}
        edit_message(chat_id, msg_id, render_body_text(f"📝 Send the <b>Country Name</b> for <b>{srv}</b>:\n<i>Example: India</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"vx_srv_{srv}", "style": "danger"}]]})

    elif data.startswith("vx_cnt_"):
        rest = data[7:]
        parts = rest.split("_", 1)
        if len(parts) < 2:
            return
        srv, cnt = parts[0], parts[1]
        ranges = bot_settings.get("voltx_services", {}).get(srv, {}).get(cnt, [])
        ranges_text = "\n".join([f"• <code>{r}</code>" for r in ranges]) if ranges else "<i>No ranges yet</i>"
        kb = []
        for r in ranges:
            kb.append([{"text": f"❌ {r}", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"vx_dr_{srv}_{cnt}_{r}", "style": "danger"}])
        kb.append([{"text": "➕ Add Range/Prefix", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"vx_add_rng_{srv}_{cnt}"}])
        kb.append([{"text": "🗑 Delete Country", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"vx_del_cnt_{srv}_{cnt}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"vx_srv_{srv}"}])
        edit_message(chat_id, msg_id, render_body_text(f"📱 <b>{srv} → {cnt}</b>\n\n{ranges_text}"), reply_markup={"inline_keyboard": kb})

    elif data.startswith("vx_add_rng_"):
        rest = data[11:]
        parts = rest.split("_", 1)
        if len(parts) < 2:
            return
        srv, cnt = parts[0], parts[1]
        user_states[chat_id] = "wait_vx_addr"
        temp_data[chat_id] = {"msg_id": msg_id, "srv": srv, "cnt": cnt}
        edit_message(chat_id, msg_id, render_body_text(f"📝 Send the <b>Number Prefix/Range</b> for <b>{cnt}</b>:\n<i>Example: 88017, 91981XXX</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"vx_cnt_{srv}_{cnt}", "style": "danger"}]]})

    elif data.startswith("vx_dr_"):
        rest = data[6:]
        parts = rest.split("_", 2)
        if len(parts) < 3:
            return
        srv, cnt, rng = parts[0], parts[1], parts[2]
        if srv in bot_settings.get("voltx_services", {}) and cnt in bot_settings["voltx_services"][srv]:
            if rng in bot_settings["voltx_services"][srv][cnt]:
                bot_settings["voltx_services"][srv][cnt].remove(rng)
                save_db()
        answer_callback(call["id"], f"✅ Range {rng} deleted!", show_alert=True)
        handle_callback({"message": call["message"], "data": f"vx_cnt_{srv}_{cnt}", "id": "internal"})

    elif data.startswith("vx_del_srv_"):
        srv = data[11:]
        if srv in bot_settings.get("voltx_services", {}):
            del bot_settings["voltx_services"][srv]
            save_db()
        answer_callback(call["id"], f"✅ Service {srv} deleted!", show_alert=True)
        handle_callback({"message": call["message"], "data": "manage_vx_srv", "id": "internal"})

    elif data.startswith("vx_del_cnt_"):
        rest = data[11:]
        parts = rest.split("_", 1)
        if len(parts) < 2:
            return
        srv, cnt = parts[0], parts[1]
        if srv in bot_settings.get("voltx_services", {}) and cnt in bot_settings["voltx_services"][srv]:
            del bot_settings["voltx_services"][srv][cnt]
            save_db()
        answer_callback(call["id"], f"✅ Country {cnt} deleted!", show_alert=True)
        handle_callback({"message": call["message"], "data": f"vx_srv_{srv}", "id": "internal"})

    elif data.startswith("manage_vx_srv_"):
        # Panel-specific VoltX services (from panel_config_keyboard button)
        idx = int(data.split("_")[3])
        # This is a redraw generated from the original callback.  Reusing the
        # original callback id makes the duplicate-event guard discard the
        # redraw, so the VoltX service screen appears to do nothing.
        handle_callback({"message": call["message"], "data": "manage_vx_srv", "id": "internal"})

    elif data == "nexa_control":
        edit_message(chat_id, msg_id, render_body_text(f"🌐 <b>Nexa Control Panel</b>\n\nTotal API Keys: {len(bot_settings.get('nexa_keys', []))}\nManage your Nexa API Keys below:"), reply_markup=nexa_control_keyboard())

    elif data == "add_nexa_key":
        user_states[chat_id] = "wait_for_add_nexa_key"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the new Nexa API Key (e.g. nxa_...):"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_control", "style": "danger"}]]})

    elif data == "view_nexa_keys":
        kb = []
        for idx, key in enumerate(bot_settings.get("nexa_keys", [])):
            safe_name = key[:10] + "..." if len(key)>10 else key
            kb.append([{"text": f"Delete {safe_name}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"del_nxa_{idx}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_control"}])
        edit_message(chat_id, msg_id, render_body_text("🗑 <b>Select Nexa Key to Delete:</b>"), reply_markup={"inline_keyboard": kb})

    elif data.startswith("del_nxa_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings.get("nexa_keys", [])):
            del bot_settings["nexa_keys"][idx]
            save_db()
            answer_callback(call["id"], "✅ Nexa Key Deleted!", show_alert=True)
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "view_nexa_keys", "id": "internal"})

    elif data == "nexa_search_country":
        kb = []
        for idx, c in enumerate(bot_settings.get("search_countries", [])):
            kb.append([{"text": f"Delete {c}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"del_sc_{idx}", "style": "danger"}])
        kb.append([{"text": "Add Country Code", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "add_search_country"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_control"}])
        edit_message(chat_id, msg_id, render_body_text("🌍 <b>Allowed Search Countries:</b>\nOnly these country codes will be allowed in Search Number."), reply_markup={"inline_keyboard": kb})

    elif data == "add_search_country":
        user_states[chat_id] = "wait_for_add_sc"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the Country Code (e.g. 880 or 92):"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_search_country", "style": "danger"}]]})

    elif data.startswith("del_sc_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings.get("search_countries", [])):
            del bot_settings["search_countries"][idx]
            save_db()
            answer_callback(call["id"], "✅ Country Deleted!", show_alert=True)
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "nexa_search_country", "id": "internal"})

    elif data == "manage_nexa_srv":
        kb = []
        srvs = bot_settings.get("nexa_services", {})
        for srv in srvs:
            emoji_id = get_service_icon_id(srv, default_id="5257969839313526622")
            kb.append([{"text": f"{srv}", "icon_custom_emoji_id": emoji_id, "callback_data": f"nx_srv_{srv}"}])
        kb.append([{"text": "Add New Service", "icon_custom_emoji_id": "5420323438508155202", "callback_data": "nx_add_srv"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "nexa_control", "style": "danger"}])
        edit_message(chat_id, msg_id, render_body_text("📦 <b>Nexa Services Manager</b>\nManage your API-based dynamic services below:"), reply_markup={"inline_keyboard": kb})

    elif data == "nx_add_srv":
        user_states[chat_id] = "wait_nx_srv_name"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Enter Service Name (e.g. TELEGRAM):"), reply_markup=get_cancel_kb())

    elif data.startswith("nx_srv_"):
        srv = data.replace("nx_srv_", "")
        kb = []
        countries = bot_settings["nexa_services"].get(srv, {})
        flags_db = bot_settings.get("premium_flags", {})
        for c in countries:
            emoji_id = DEFAULT_COUNTRY_ICON_ID
            for flag_code, flag_data in flags_db.items():
                iso = flag_data.get("iso", "").upper()
                name = flag_data.get("name", "").upper()
                if c.upper() == iso or c.upper() == name or c.upper() in name or name in c.upper():
                    if "id" in flag_data:
                        emoji_id = flag_data["id"]
                        break
            kb.append([{"text": f"{c} ({len(countries[c])} Ranges)", "icon_custom_emoji_id": emoji_id, "callback_data": f"nx_cnt_{srv}_{c}"}])
        kb.append([{"text": "Add Country", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"nx_add_cnt_{srv}"}])
        kb.append([{"text": "Delete Service", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"nx_del_srv_{srv}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_nexa_srv"}])
        edit_message(chat_id, msg_id, render_body_text(f"📂 <b>Service: {srv}</b>\nManage countries for this service:"), reply_markup={"inline_keyboard": kb})

    elif data.startswith("nx_add_cnt_"):
        srv = data.replace("nx_add_cnt_", "")
        user_states[chat_id] = "wait_nx_cnt_name"
        temp_data[chat_id] = {"msg_id": msg_id, "srv": srv}
        edit_message(chat_id, msg_id, render_body_text(f"🌍 Enter Country Name for <b>{srv}</b> (e.g. BD, INDIA):"), reply_markup=get_cancel_kb())

    elif data.startswith("nx_cnt_"):
        parts = data.split("_")
        srv, cnt = parts[2], parts[3]
        ranges = bot_settings["nexa_services"][srv].get(cnt, [])
        
        kb = []
        row = []
        for r in ranges:
            row.append({"text": f"Delete {r}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"nx_dr_{srv}_{cnt}_{r}", "style": "danger"})
            if len(row) == 2:
                kb.append(row)
                row = []
        if row: kb.append(row)
        
        kb.append([{"text": "Add Range", "icon_custom_emoji_id": "5420323438508155202", "callback_data": f"nx_addr_{srv}_{cnt}"}])
        kb.append([{"text": "Delete Entire Country", "icon_custom_emoji_id": "5422557736330106570", "callback_data": f"nx_del_cnt_{srv}_{cnt}", "style": "danger"}])
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"nx_srv_{srv}"}])
        
        txt = f"📍 <b>Service: {srv} | Country: {cnt}</b>\n\n<b>Total Ranges:</b> {len(ranges)}\n<i>Click on a range below to delete it, or add a new one.</i>"
        edit_message(chat_id, msg_id, render_body_text(txt), reply_markup={"inline_keyboard": kb})

    elif data.startswith("nx_addr_"):
        parts = data.split("_")
        srv, cnt = parts[2], parts[3]
        user_states[chat_id] = "wait_nx_addr"
        temp_data[chat_id] = {"msg_id": msg_id, "srv": srv, "cnt": cnt}
        edit_message(chat_id, msg_id, render_body_text(f"📝 Send the new Range for <b>{cnt}</b> (e.g. 88017):"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"nx_cnt_{srv}_{cnt}", "style": "danger"}]]})

    elif data.startswith("nx_dr_"):
        parts = data.split("_")
        srv, cnt, rng = parts[2], parts[3], parts[4]
        if rng in bot_settings["nexa_services"].get(srv, {}).get(cnt, []):
            bot_settings["nexa_services"][srv][cnt].remove(rng)
            save_db()
            answer_callback(call["id"], f"✅ Range {rng} deleted!", show_alert=True)
        handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": f"nx_cnt_{srv}_{cnt}", "id": "internal"})

    elif data.startswith("nx_del_srv_"):
        srv = data.replace("nx_del_srv_", "")
        if srv in bot_settings["nexa_services"]: del bot_settings["nexa_services"][srv]
        save_db()
        handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": "manage_nexa_srv", "id": "internal"})

    elif data.startswith("nx_del_cnt_"):
        parts = data.split("_")
        srv, cnt = parts[3], parts[4]
        if cnt in bot_settings["nexa_services"].get(srv, {}): del bot_settings["nexa_services"][srv][cnt]
        save_db()
        handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": f"nx_srv_{srv}", "id": "internal"})

    elif data == "manage_fj":
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['link']} <b>FORCE JOIN SYSTEM</b>\nManage channels/groups below:"), reply_markup=fj_settings_keyboard())

    elif data == "toggle_fj":
        bot_settings["fj_on"] = not bot_settings["fj_on"]
        save_db()
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['link']} <b>FORCE JOIN SYSTEM</b>\nManage channels/groups below:"), reply_markup=fj_settings_keyboard())

    elif data == "add_fj":
        user_states[chat_id] = "wait_for_add_fj"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 <b>Channel ya Group Add Karein</b>\n\n✅ Bot pehle se channel/group mein admin hona chahiye!\n\nBhejein koi bhi ek:\n• Username: <code>@channelname</code>\n• Public Link: <code>https://t.me/channelname</code>\n• Numeric ID: <code>-1001234567890</code>\n\n🔄 Bot auto-detect karega Channel/Group aur Private/Public!"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_fj", "style": "danger"}]]})

    elif data.startswith("del_fj_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["fj_channels"]):
            removed = bot_settings["fj_channels"][idx]
            info = _get_fj_info(removed)
            del bot_settings["fj_channels"][idx]
            save_db()
            answer_callback(call["id"], f"✅ {info.get('title', 'Item')} deleted!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text(f"{PEM['link']} <b>FORCE JOIN SYSTEM</b>\nManage channels/groups below:"), reply_markup=fj_settings_keyboard())

    elif data == "manage_admins":
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['user']} <b>ADMIN MANAGEMENT</b>\nManage your bot admins below:"), reply_markup=admin_settings_keyboard())

    elif data == "add_adm":
        user_states[chat_id] = "wait_for_add_adm"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the User ID of the new Admin:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_admins", "style": "danger"}]]})

    elif data.startswith("del_adm_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["admins"]):
            del bot_settings["admins"][idx]
            save_db()
            answer_callback(call["id"], "✅ Admin deleted!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text(f"{PEM['user']} <b>ADMIN MANAGEMENT</b>\nManage your bot admins below:"), reply_markup=admin_settings_keyboard())

    elif data == "manage_payment_admins":
        edit_message(chat_id, msg_id, render_body_text("💳 <b>PAYMENT ADMINS</b>\n\nOnly these users (or the Owner, if none set) receive withdrawal requests in DM and can Approve/Reject."), reply_markup=payment_admin_settings_keyboard())

    elif data == "add_pay_adm":
        user_states[chat_id] = "wait_for_add_pay_adm"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the User ID of the new Payment Admin:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_payment_admins", "style": "danger"}]]})

    elif data.startswith("del_pay_adm_"):
        idx = int(data.split("_")[3])
        pay_admins = bot_settings.get("payment_admins") or []
        if 0 <= idx < len(pay_admins):
            del pay_admins[idx]
            bot_settings["payment_admins"] = pay_admins
            save_db()
            answer_callback(call["id"], "✅ Payment Admin deleted!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text("💳 <b>PAYMENT ADMINS</b>\n\nOnly these users (or the Owner, if none set) receive withdrawal requests in DM and can Approve/Reject."), reply_markup=payment_admin_settings_keyboard())

    elif data == "manage_otp_groups":
        edit_message(chat_id, msg_id, render_body_text("🛡 <b>OTP GROUP MANAGEMENT</b>\nManage settings below:"), reply_markup=otp_groups_list_keyboard())

    elif data == "add_fw":
        user_states[chat_id] = "wait_for_add_fw_id"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the Group ID/Username to forward messages to:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_otp_groups", "style": "danger"}]]})

    elif data.startswith("manage_fw_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["fw_groups"]):
            grp_id = bot_settings["fw_groups"][idx]["chat_id"]
            edit_message(chat_id, msg_id, render_body_text(f"🛡 <b>Manage Group:</b> {grp_id}"), reply_markup=specific_fw_group_keyboard(idx))

    elif data.startswith("add_fwbtn_"):
        idx = int(data.split("_")[2])
        user_states[chat_id] = "wait_for_add_fw_btn"
        temp_data[chat_id] = {"msg_id": msg_id, "fw_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📝 Send Custom Inline Button format:\n<code>Button Text - https://link.com</code>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"manage_fw_{idx}", "style": "danger"}]]})

    elif data.startswith("del_fwbtn_"):
        parts = data.split("_")
        idx, b_idx = int(parts[2]), int(parts[3])
        if 0 <= idx < len(bot_settings["fw_groups"]):
            if 0 <= b_idx < len(bot_settings["fw_groups"][idx]["buttons"]):
                del bot_settings["fw_groups"][idx]["buttons"][b_idx]
                save_db()
                answer_callback(call["id"], "✅ Button deleted!", show_alert=True)
                edit_message(chat_id, msg_id, render_body_text(f"🛡 <b>Manage Group:</b> {bot_settings['fw_groups'][idx]['chat_id']}"), reply_markup=specific_fw_group_keyboard(idx))

    elif data.startswith("del_fw_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["fw_groups"]):
            del bot_settings["fw_groups"][idx]
            save_db()
            answer_callback(call["id"], "✅ Group deleted!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text("🛡 <b>OTP GROUP MANAGEMENT</b>\nManage settings below:"), reply_markup=otp_groups_list_keyboard())

    elif data == "edit_otp_link":
        user_states[chat_id] = "wait_for_otp_link"
        temp_data[chat_id] = {"msg_id": msg_id}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the new OTP Group Link:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "manage_otp_groups", "style": "danger"}]]})

    elif data == "manage_panels":
        api_count = len([p for p in bot_settings["panels"] if _is_api_sms_panel(p)])
        cpt_count = len([p for p in bot_settings["panels"] if p.get("type", "API Panel") == "Auto Captcha Panel"])
        voltx_count = len([p for p in bot_settings["panels"] if p.get("type") == "VoltX Panel"])
        gsp_count = len([p for p in bot_settings["panels"] if p.get("type") == "GSP Panel"])
        text = f"{PEM['gear']} <b>Panel Management</b>\n\nSelect which type of panel system you want to manage:"
        kb = {"inline_keyboard": [
            [{"text": f"Manage SMS/API Panels ({api_count})", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "manage_api_panels"}],
            [{"text": f"Manage VoltX Panels ({voltx_count})", "icon_custom_emoji_id": "5420155432272438703", "callback_data": "manage_voltx_panels"}],
            [{"text": f"Manage Auto Captcha Panels ({cpt_count})", "icon_custom_emoji_id": "5353022963132174959", "callback_data": "manage_cpt_panels"}],
            [{"text": f"Manage GSP Panels ({gsp_count})", "icon_custom_emoji_id": "5336972142066047577", "callback_data": "manage_gsp_panels"}],
            [{"text": "Back to System", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "system_settings", "style": "danger"}]
        ]}
        edit_message(chat_id, msg_id, render_body_text(text), reply_markup=kb)

    elif data in ["manage_api_panels", "manage_cpt_panels", "manage_voltx_panels", "manage_gsp_panels"]:
        if data == "manage_api_panels": p_type = "API Panel"
        elif data == "manage_voltx_panels": p_type = "VoltX Panel"
        elif data == "manage_gsp_panels": p_type = "GSP Panel"
        else: p_type = "Auto Captcha Panel"
        if p_type == "API Panel":
            p_list = [p for p in bot_settings["panels"] if _is_api_sms_panel(p)]
        else:
            p_list = [p for p in bot_settings["panels"] if p.get("type", "API Panel") == p_type]
        if p_type == "API Panel": icon = f"{PEM['world']} API"
        elif p_type == "VoltX Panel": icon = "🌐 VoltX"
        elif p_type == "GSP Panel": icon = "📥 GSP"
        else: icon = f"{PEM['lock']} Auto Captcha"
        
        panel_heading = "SMS/API Panels" if p_type == "API Panel" else f"{p_type}s"
        text = f"{icon} <b>{panel_heading} Management</b>\n\n👀 <b>Active Monitors:</b> {len(p_list)}\n\n🟢 <b>Available Providers:</b>\n"
        for p in p_list:
            status = "Monitoring" if p.get('status', 'OFF') == 'ON' else "Stopped"
            login_state = p.get('login_status', '')
            stored_type = p.get('type', 'API Panel')
            if stored_type == 'Auto Captcha Panel':
                conf = f" {login_state}" if login_state else f"{PEM['ok']} Configured"
            elif stored_type == 'VoltX Panel':
                conf = f"{PEM['ok']} Configured" if p.get('base_url') else f"{PEM['no']} Not Configured"
            elif stored_type == 'GSP Panel':
                conf = (f"{PEM['ok']} Configured" if p.get('gsp_key') else f"{PEM['no']} Not Configured") + (f" {p.get('login_status', '')}" if p.get('login_status') else "")
            else:
                conf = f"{PEM['ok']} Configured" if p.get('api_url') else f"{PEM['no']} Not Configured"
            panel_name = p.get("name") or "Unnamed SMS Panel"
            text += f"• {panel_name}: {PEM['ok'] if p.get('status', 'OFF')=='ON' else PEM['no']} {status} | {conf}\n"
        edit_message(chat_id, msg_id, render_body_text(text), reply_markup=typed_panels_list_keyboard(p_type))

    elif data in ["add_api_panel", "add_sms_panel", "add_cpt_panel", "add_voltx_panel"]:
        user_states[chat_id] = "wait_for_panel_name"
        if data in ("add_api_panel", "add_sms_panel"): p_type = "sms"
        elif data == "add_voltx_panel": p_type = "voltx"
        else: p_type = "logc"
        temp_data[chat_id] = {"msg_id": msg_id, "add_type": p_type}
        back_cb = "manage_api_panels" if p_type == "sms" else ("manage_voltx_panels" if p_type == "voltx" else "manage_cpt_panels")
        prompt = (
            "📝 Send the SMS panel name:\n"
            "<i>Example: Fox SMS</i>\n\n"
            "After it is added, open it and set the API URL/token."
        ) if p_type == "sms" else "📝 Please send the name of the New Provider:"
        edit_message(chat_id, msg_id, render_body_text(prompt), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": back_cb, "style": "danger"}]]})
        answer_callback(call["id"])

    elif data.startswith("add_ptype_"):
        pass

    elif data in ["list_del_api", "list_del_cpt", "list_del_voltx", "list_del_gsp"]:
        if data == "list_del_api": p_type = "API Panel"
        elif data == "list_del_voltx": p_type = "VoltX Panel"
        elif data == "list_del_gsp": p_type = "GSP Panel"
        else: p_type = "Auto Captcha Panel"
        kb = []
        for idx, p in enumerate(bot_settings["panels"]):
            matches_type = _is_api_sms_panel(p) if p_type == "API Panel" else p.get("type", "API Panel") == p_type
            if matches_type:
                panel_name = p.get("name") or f"SMS Panel {idx + 1}"
                kb.append([{"text": f"Delete {panel_name}", "icon_custom_emoji_id": "5420130255174145507", "callback_data": f"do_del_pnl_{idx}", "style": "danger"}])
        if p_type == "API Panel": back_to = "manage_api_panels"
        elif p_type == "VoltX Panel": back_to = "manage_voltx_panels"
        elif p_type == "GSP Panel": back_to = "manage_gsp_panels"
        else: back_to = "manage_cpt_panels"
        kb.append([{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": back_to}])
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['trash']} <b>Select a Provider to Delete:</b>"), reply_markup={"inline_keyboard": kb})

    elif data.startswith("do_del_pnl_"):
        idx = int(data.split("_")[3])
        if 0 <= idx < len(bot_settings["panels"]):
            p_type = bot_settings["panels"][idx].get("type", "API Panel")
            _drop_panel_session(idx)
            del bot_settings["panels"][idx]
            save_db()
            answer_callback(call["id"], "✅ Provider Deleted!", show_alert=True)
            if p_type == "Auto Captcha Panel": back_mgr = "manage_cpt_panels"
            elif p_type == "GSP Panel": back_mgr = "manage_gsp_panels"
            elif p_type == "VoltX Panel": back_mgr = "manage_voltx_panels"
            else: back_mgr = "manage_api_panels"
            handle_callback({"message": {"chat": {"id": chat_id}, "message_id": msg_id}, "data": back_mgr, "id": "internal"})

    elif data.startswith("tog_pnl_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["panels"]):
            p = bot_settings["panels"][idx]
            
            new_status = "ON" if p["status"] == "OFF" else "OFF"
            p["status"] = new_status
            if new_status == "ON":
                p["needs_warmup"] = True
                p["last_login_attempt"] = 0
            else:
                _drop_panel_session(idx)
            save_db()
            
            if p["type"] == "Auto Captcha Panel":
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>Login Status:</b> {p.get('login_status', 'Unknown')}\n<b>Login URL:</b> <code>{p.get('login_url', 'None')}</code>\n<b>User:</b> <code>{p.get('username', 'None')}</code>"
            elif p["type"] == "VoltX Panel":
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>Base URL:</b> <code>{p.get('base_url', 'None')}</code>\n<b>API Key:</b> <code>{p.get('api_key', 'None')}</code>"
            else:
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Token:</b> <code>{p.get('token', 'None')}</code>"
            edit_message(chat_id, msg_id, render_body_text(text), reply_markup=panel_config_keyboard(idx))

    elif data.startswith("conf_pnl_"):
        idx = int(data.split("_")[2])
        if 0 <= idx < len(bot_settings["panels"]):
            p = bot_settings["panels"][idx]
            if p["type"] == "Auto Captcha Panel":
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>Login Status:</b> {p.get('login_status', 'Unknown')}\n<b>Login URL:</b> <code>{p.get('login_url', 'None')}</code>\n<b>User:</b> <code>{p.get('username', 'None')}</code>\n<b>Num Col:</b> {p.get('num_col_name')} (Idx: {p.get('num_col_idx')})\n<b>Msg Col:</b> {p.get('msg_col_name')} (Idx: {p.get('msg_col_idx')})"
            elif p["type"] == "VoltX Panel":
                api_key_masked = (p.get('api_key', '')[:4] + "****" + p.get('api_key', '')[-4:]) if len(p.get('api_key', '')) > 8 else p.get('api_key', 'None')
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>Base URL:</b> <code>{p.get('base_url', 'None')}</code>\n<b>API Key:</b> <code>{api_key_masked}</code>\n<b>GetNum URL:</b> <code>{p.get('getnum_url', 'Auto')}</code>\n<b>GetMsg URL:</b> <code>{p.get('getmsg_url', 'Auto')}</code>\n<b>Traffic URL:</b> <code>{p.get('traffic_url', 'Auto')}</code>"
            else:
                text = f"⚙️ <b>Configure {p['name']}</b>\n\n<b>Type:</b> {p['type']}\n<b>Status:</b> {'🟢 Monitoring' if p['status'] == 'ON' else '🔴 Stopped'}\n<b>API URL:</b> <code>{p.get('api_url', 'None')}</code>\n<b>Token:</b> <code>{p.get('token', 'None')}</code>\n<b>Full API URL:</b> <code>{p.get('full_api_url', 'None')}</code>"
            edit_message(chat_id, msg_id, render_body_text(text), reply_markup=panel_config_keyboard(idx))

    elif data.startswith("set_p_api_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_p_api"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the API URL for this provider:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_tok_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_p_tok"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the Token for this provider:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_fapi_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_p_fapi"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the FULL API URL (Example: http://api.com/get?key=YOUR_TOKEN&start=0):"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_rec_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_p_rec"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📝 Send the number of records to fetch (e.g. 10).\nType <code>0</code> for Unlimited:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})


    # ==========================================
    # 🌟 VoltX Panel Edit Callbacks
    # ==========================================
    elif data.startswith("set_p_vbase_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_voltx_base_url"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("🌐 <b>VoltX Base URL</b>\n\nSend the Base API URL:\n<i>Example: https://api.2oo9.cloud/XXX/tnevs/@public/api</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_vkey_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_voltx_api_key"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("🔑 <b>VoltX API Key</b>\n\nSend your API Key / Token:"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_vgetnum_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_voltx_getnum_url"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📥 <b>VoltX GetNum URL</b>\n\nSend GetNum URL (or leave blank to use auto):\n<i>Default: {base_url}/getnum</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_vgetmsg_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_voltx_getmsg_url"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📨 <b>VoltX GetMsg URL</b>\n\nSend GetMsg URL (or leave blank to use auto):\n<i>Default: {base_url}/success-otp</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("set_p_vtraf_"):
        idx = int(data.split("_")[3])
        user_states[chat_id] = "wait_for_voltx_traffic_url"
        temp_data[chat_id] = {"msg_id": msg_id, "p_idx": idx}
        edit_message(chat_id, msg_id, render_body_text("📊 <b>VoltX Traffic URL</b>\n\nSend Traffic URL (or leave blank to use auto):\n<i>Default: {base_url}/console</i>"), reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"conf_pnl_{idx}", "style": "danger"}]]})

    elif data.startswith("test_p_conn_"):
        idx = int(data.split("_")[3])
        p = bot_settings["panels"][idx]
        wait_msg = send_message(chat_id, render_body_text("⏳ Testing connection. Please wait..."))
        wait_msg_id = wait_msg.get("result", {}).get("message_id") if wait_msg else None
        answer_callback(call["id"])
        
        try:
            parsed = []
            raw_text = ""
            
            if p["type"] == "GSP Panel":
                _gu = str(p.get("gsp_url") or GSP_PANEL_URL).strip()
                _gk = str(p.get("gsp_key") or GSP_PANEL_KEY).strip()
                if not _gu.endswith("/"): _gu = _gu + "/"
                try:
                    gres = requests.get(_gu, headers={"Authorization": "Bearer " + _gk}, params={"records": 5}, timeout=15)
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    if gres.status_code == 200:
                        try:
                            gd = gres.json()
                        except Exception:
                            gd = {}
                        gdata = gd.get("data") if isinstance(gd, dict) else None
                        if isinstance(gdata, list) and gdata:
                            gs = gdata[0]
                            gtot = gd.get("total", len(gdata))
                            txt = f"✅ <b>GSP Connection OK!</b>\n\n📨 Total messages: <b>{gtot}</b> (showing last {len(gdata)})\n\n<b>Latest Row:</b>\n⏰ <code>{gs.get('dt','?')}</code>\n📱 Number: <code>{gs.get('num') or 'empty'}</code>\n✉️ SMS: <code>{html.escape(str(gs.get('message',''))[:200])}</code>\n🔐 OTP: <code>{extract_otp_code(str(gs.get('message','')))}</code>"
                            send_message(chat_id, render_body_text(txt))
                        else:
                            send_message(chat_id, render_body_text(f"✅ <b>GSP Connected!</b> Key is valid, no SMS received on this account yet."))
                    else:
                        send_message(chat_id, render_body_text(f"❌ <b>GSP Failed!</b>\nHTTP {gres.status_code}\n<code>{html.escape(str(gres.text)[:300])}</code>"))
                except Exception as e:
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    send_message(chat_id, render_body_text(f"❌ <b>GSP Error:</b> {html.escape(str(e))}"))
                return

            if p["type"] == "VoltX Panel":
                base_url = p.get("base_url", "").strip()
                api_key = p.get("api_key", "").strip()
                if not base_url or not api_key:
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    send_message(chat_id, render_body_text("❌ Please set Base URL and API Key first!"))
                    return
                getmsg_url = p.get("getmsg_url", "").strip() or f"{base_url.rstrip('/')}/success-otp"
                headers_vx = {"Content-Type": "application/json", "mauthapi": api_key}
                try:
                    res_vx = requests.get(getmsg_url, headers=headers_vx, timeout=15)
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    if res_vx.status_code == 200:
                        d = res_vx.json()
                        otps = d.get("data", {}).get("otps", [])
                        if isinstance(otps, list) and otps:
                            sample = otps[0]
                            txt = f"✅ <b>VoltX Connection OK!</b>\n\n🔢 OTPs in queue: <b>{len(otps)}</b>\n\n<b>Sample Entry:</b>\n📱 Number: <code>{sample.get('number','?')}</code>\n📝 Message: <code>{html.escape(str(sample.get('message',''))[:200])}</code>\n🔐 OTP: <code>{extract_otp_code(str(sample.get('message','')))}</code>"
                            send_message(chat_id, render_body_text(txt))
                        else:
                            send_message(chat_id, render_body_text(f"✅ <b>VoltX Connected!</b> No OTPs in queue yet.\n\n<code>{html.escape(str(res_vx.text)[:300])}</code>"))
                    else:
                        send_message(chat_id, render_body_text(f"❌ <b>VoltX Connection Failed!</b>\nHTTP {res_vx.status_code}\n<code>{html.escape(str(res_vx.text)[:300])}</code>"))
                except Exception as e:
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    send_message(chat_id, render_body_text(f"❌ <b>VoltX Error:</b> {html.escape(str(e))}"))
                return

            if p["type"] == "Auto Captcha Panel":
                sess = panel_sessions.get(idx)
                login_url = _panel_login_endpoint(p.get("login_url", ""))
                msg_link = p.get("msg_link", "").strip()
                if not msg_link.startswith("http") and msg_link != "": msg_link = "http://" + msg_link
                check_url = msg_link if msg_link else _default_panel_check_url(login_url)

                # Try up to 2 times: once with existing session, once after fresh login
                for attempt in range(2):
                    if not sess:
                        success = attempt_auto_login(p, idx)
                        save_db()
                        if not success:
                            if wait_msg_id: delete_message(chat_id, wait_msg_id)
                            send_message(chat_id, render_body_text(f"❌ <b>Auto Login Failed!</b>\nReason: {html.escape(str(p.get('login_status', 'Unknown')))}"))
                            return
                        sess = panel_sessions.get(idx)
                    try:
                        # 🌟 test connection supports sAjaxSource & HTML table parser
                        parsed, raw_text = fetch_cpt_panel_cdrs(p, sess, check_url)
                        break  # success — exit retry loop
                    except Exception as sess_err:
                        if "Session expired" in str(sess_err) and attempt == 0:
                            # Session expired — clear and re-login on next attempt
                            _drop_panel_session(idx)
                            sess = None
                            continue
                        raise  # re-raise on second attempt or other errors

            else:
                full_url = p.get("full_api_url", "").strip()
                url = p.get("api_url", "").strip()
                token = p.get("token", "").strip()
                if not full_url and not url:
                    if wait_msg_id: delete_message(chat_id, wait_msg_id)
                    send_message(chat_id, render_body_text("❌ Please Set API URL or Full API URL first!"))
                    return
                
                urls_to_try = []
                if full_url:
                    urls_to_try.append(full_url)
                else:
                    if "{token}" in url or "{key}" in url:
                        urls_to_try.append(url.replace("{token}", token).replace("{key}", token))
                    elif "token=" in url or "key=" in url:
                        urls_to_try.append(url)
                    else:
                        sep = '&' if '?' in url else '?'
                        urls_to_try.append(f"{url}{sep}token={token}")
                        urls_to_try.append(f"{url}{sep}key={token}&start=0")
                        urls_to_try.append(f"{url}{sep}key={token}")
                    
                parsed = []
                raw_text = ""
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
                # 🌟 Zenex Network requires the API key via a "mapikey" header, not a URL param
                zenex_target = full_url or url
                if "zenexnetwork.com" in zenex_target:
                    zenex_key = token
                    if not zenex_key:
                        try:
                            zenex_key = parse_qs(urlparse(zenex_target).query).get('key', [''])[0]
                        except Exception:
                            zenex_key = ""
                    if zenex_key:
                        headers['mapikey'] = zenex_key
                # 5IPRN CDR API: token goes in the X-API-Token header, not the URL
                if _panel_uses_token_header(p):
                    if token:
                        headers["X-API-Token"] = token
                    urls_to_try = [full_url or url]
                for try_url in urls_to_try:
                    try:
                        res = requests.get(try_url, headers=headers, timeout=10)
                        raw_text = res.text
                        parsed = parse_panel_response(raw_text, p)
                        if parsed:
                            if not full_url and try_url != url and token:
                                p["api_url"] = try_url.replace(token, "{token}")
                                save_db()
                            break
                    except: pass
                 
            if wait_msg_id: delete_message(chat_id, wait_msg_id)
                 
            if parsed:
                txt = f"✅ <b>Connection Successful!</b>\n\n🎯 <b>Parsed Data Sample (Max 3):</b>\n\n"
                
                for i, sample in enumerate(parsed[:3]):
                    num = sample['number']
                    msg = sample['message']
                    otp = sample['otp']
                    
                    detected_app = detect_service(msg)
                    app_name = detected_app if detected_app else p.get("name", "Unknown")
                    app_full_name, prem_app_html = get_service_info_html(app_name, msg)
                    
                    txt += f"<b>{i+1}.</b> {prem_app_html} <b>{app_full_name}</b>\n"
                    txt += f"📱 Number: <code>{num}</code>\n"
                    txt += f"📝 Full Msg: <code>{html.escape(msg)}</code>\n"
                    txt += f"🔐 OTP: <code>{otp}</code>\n"
                    txt += "➖" * 12 + "\n"
                    
                send_message(chat_id, render_body_text(txt))
            else:
                if p["type"] == "Auto Captcha Panel":
                    try:
                        soup = BeautifulSoup(raw_text, 'html.parser')
                        tables = soup.find_all('table')
                        if tables:
                            full_table_data = "🔍 FULL TABLE DATA (A-Z)\n" + "="*50 + "\n\n"
                            for t_idx, table in enumerate(tables):
                                full_table_data += f"--- Table {t_idx+1} ---\n"
                                rows = table.find_all('tr')
                                for r_idx, row in enumerate(rows):
                                    cols = row.find_all(['th', 'td'])
                                    col_texts = [f"[{c_idx+1}] {c.get_text(separator=' ', strip=True)}" for c_idx, c in enumerate(cols)]
                                    full_table_data += f"Row {r_idx+1}: {' | '.join(col_texts)}\n"
                                full_table_data += "\n" + "="*50 + "\n"
                            
                            send_document(chat_id, f"Full_Panel_Data_{idx}.txt", full_table_data.encode('utf-8'))
                            fail_txt = f"⚠️ <b>Connected, but couldn't parse OTP data!</b>\n\n<i>I have sent the complete (A-Z) data of that link in a Text File. Open the file and check the correct Column Number (e.g.: [1], [3]) then update in panel.</i>"
                            send_message(chat_id, render_body_text(fail_txt))
                        else:
                            send_message(chat_id, render_body_text(f"⚠️ <b>Connected, but no HTML Table found!</b>\nMake sure the message link is correct."))
                    except Exception as e:
                        send_message(chat_id, render_body_text(f"❌ <b>Error parsing HTML:</b> {html.escape(str(e))}"))
                else:
                    safe_html = html.escape(str(raw_text)[:300])
                    send_message(chat_id, render_body_text(f"⚠️ <b>Connected, but couldn't find/parse OTP data.</b>\n\n<i>Make sure your API config is correct.</i>\n\nRaw HTML/Data (excerpt):\n<code>{safe_html}...</code>"))
        except Exception as e:
            if wait_msg_id: delete_message(chat_id, wait_msg_id)
            send_message(chat_id, render_body_text(f"❌ <b>Connection Failed!</b>\nError: {html.escape(str(e))}"))

    elif data == "abhi_control":
        if chat_id in user_states: del user_states[chat_id]
        edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>"), reply_markup=abhi_control_keyboard())

    elif data == "abhi_database":
        db_text, db_markup = build_database_ui()
        edit_message(chat_id, msg_id, db_text, reply_markup=db_markup)

    elif data == "db_download_backup":
        # PNV26 item 8: the full in-memory state as ONE .json file, built from
        # the exact same snapshot function the background saver uses - always
        # matches what's actually persisted to MongoDB.
        answer_callback(call["id"], "⏳ Preparing backup...")
        try:
            snapshot = _build_full_state_snapshot()
            backup_json = json.dumps(snapshot, ensure_ascii=False, indent=2, default=str)
            stamp = (
                datetime.now(ZoneInfo("Asia/Dhaka")).strftime("%Y%m%d_%H%M%S")
                if ZoneInfo else datetime.now().strftime("%Y%m%d_%H%M%S")
            )
            send_document(chat_id, f"full_backup_{stamp}.json", backup_json)
        except Exception as e:
            send_message(chat_id, render_body_text(f"❌ <b>Backup failed:</b> {html.escape(str(e))}"))

    elif data == "edit_group_labels":
        user_states.pop(chat_id, None); temp_data.pop(chat_id, None)
        cur = bot_settings.get("group_label_emojis") or {}
        keys = ("title", "time", "number", "country", "service", "otp")
        NL = chr(10)
        rows = NL.join([k + ": <code>" + str(cur.get(k, "not set")) + "</code>" for k in keys])
        txt = render_body_text("🎨 <b>GROUP CARD ICONS</b>" + NL*2 + "Send one line per icon: <code>key=emojiID</code>" + NL + "Keys: <code>title, time, number, country, service, otp</code> (title = plain text)" + NL + NL + "<b>Current:</b>" + NL + rows)
        edit_message(chat_id, msg_id, txt, reply_markup=get_cancel_kb())
        user_states[chat_id] = "wait_for_group_labels"
        temp_data[chat_id] = {"msg_id": msg_id}

    elif data == "edit_utc_offset":
        user_states.pop(chat_id, None); temp_data.pop(chat_id, None)
        NL = chr(10)
        txt = render_body_text("🕰 <b>TIMEZONE OFFSET</b>" + NL*2 + "Current: UTC" + str(bot_settings.get("utc_offset", 0)) + NL + "Send the offset in hours (e.g. <code>6</code> for Dhaka, <code>0</code> for UTC).")
        edit_message(chat_id, msg_id, txt, reply_markup=get_cancel_kb())
        user_states[chat_id] = "wait_for_utc_offset"
        temp_data[chat_id] = {"msg_id": msg_id}

    elif data == "abhi_toggle_w":
        bot_settings["withdraw_on"] = not bot_settings["withdraw_on"]
        save_db()
        edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>"), reply_markup=abhi_control_keyboard())

    elif data == "abhi_toggle_prem_emoji":
        bot_settings["premium_emoji_on"] = not bot_settings.get("premium_emoji_on", False)
        save_db()
        status = "✅ ON" if bot_settings["premium_emoji_on"] else "❌ OFF"
        answer_callback(call["id"], f"✨ Premium Emoji {status}", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text("🕹 <b>POPULAR CONTROL PANEL</b>"), reply_markup=abhi_control_keyboard())

    elif data == "manage_w_methods":
        edit_message(chat_id, msg_id, render_body_text(_WM_TEXT), reply_markup=w_methods_keyboard())

    elif data.startswith("wmt_"):
        try:
            method = ALLOWED_WITHDRAWAL_METHODS[int(data[4:])]
        except (ValueError, IndexError):
            return
        cfg = _wm_cfg(method)
        cfg["on"] = not cfg.get("on", True)
        save_db()
        answer_callback(call["id"], f"{method} {'ON ✅' if cfg['on'] else 'OFF ❌'}")
        edit_message(chat_id, msg_id, render_body_text(_WM_TEXT), reply_markup=w_methods_keyboard())

    elif data.startswith("wme_"):
        try:
            method = ALLOWED_WITHDRAWAL_METHODS[int(data[4:])]
        except (ValueError, IndexError):
            return
        user_states[chat_id] = "wm_wait_emoji"
        temp_data[chat_id] = {"msg_id": msg_id, "method": method}
        edit_message(chat_id, msg_id,
                     render_body_text(f"🎨 Send the <b>premium emoji</b> for <b>{method}</b> (one emoji)."),
                     reply_markup={"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176",
                                                         "callback_data": "wmc_cancel", "style": "danger"}]]})

    elif data == "wmc_cancel":
        user_states.pop(chat_id, None)
        temp_data.pop(chat_id, None)
        edit_message(chat_id, msg_id, render_body_text(_WM_TEXT), reply_markup=w_methods_keyboard())

    elif data == "add_wm":
        bot_settings["w_methods"] = list(ALLOWED_WITHDRAWAL_METHODS)
        save_db()
        answer_callback(call["id"], "Only bKash, Nagad and Binance are available.", show_alert=True)
        edit_message(
            chat_id,
            msg_id,
            render_body_text(
                "💳 <b>WITHDRAWAL METHODS</b>\n\n"
                "Only bKash, Nagad and Binance are available."
            ),
            reply_markup=w_methods_keyboard(),
        )

    elif data.startswith("del_wm_"):
        bot_settings["w_methods"] = list(ALLOWED_WITHDRAWAL_METHODS)
        save_db()
        answer_callback(call["id"], "These three withdrawal methods are fixed.", show_alert=True)
        edit_message(
            chat_id,
            msg_id,
            render_body_text(
                "💳 <b>WITHDRAWAL METHODS</b>\n\n"
                "Only bKash, Nagad and Binance are available."
            ),
            reply_markup=w_methods_keyboard(),
        )

    elif data == "main_developer":
        dev_msg = render_body_text(
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👨‍💻 <b>MAIN DEVELOPER</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🆔 <b>Name:</b> Ariyan Ahamed Ari\n"
            "👤 <b>Username:</b> @Ariyan_Ahamed_Ari\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "📣 <b>Channel:</b> @Ariyan_Earning_Shop\n"
            "🌐 <b>Facebook:</b> <a href='https://www.facebook.com/valobashi.puttul'>Click Here</a>\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "✨ <i>This bot is developed & maintained by Ariyan Ahamed Ari</i>\n"
            "━━━━━━━━━━━━━━━━━━━━"
        )
        kb = {"inline_keyboard": [
            [{"text": "👤 Profile", "url": "https://t.me/Ariyan_Ahamed_Ari"},
             {"text": "📣 Channel", "url": "https://t.me/Ariyan_Earning_Shop"}],
            [{"text": "🌐 Facebook", "url": "https://www.facebook.com/valobashi.puttul"}],
            [{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "abhi_control", "style": "danger"}]
        ]}
        edit_message(chat_id, msg_id, dev_msg, reply_markup=kb)

    elif data == "cor_list":
        if chat_id in user_states: del user_states[chat_id]
        cor = bot_settings.get("country_otp_rewards", {})
        title = f"🌍 <b>COUNTRY OTP REWARDS</b>\n\n📌 Default Reward: <b>{bot_settings.get('otp_reward', 0.1)} ৳</b>\n"
        if cor:
            title += f"✅ Custom Rewards Set: <b>{len(cor)}</b> countries"
        else:
            title += "ℹ️ No custom rewards set yet.\nAdd a country to override the default reward."
        edit_message(chat_id, msg_id, render_body_text(title), reply_markup=country_otp_rewards_keyboard())

    elif data.startswith("cor_add_p"):
        page = int(data.replace("cor_add_p", "") or "0")
        edit_message(chat_id, msg_id, render_body_text("🌍 <b>SELECT COUNTRY</b>\n\nPick a country to set a custom OTP reward:"), reply_markup=cor_add_keyboard(page))

    elif data.startswith("cor_pick_"):
        # PNV25 item 4: picking a country now opens its per-service manager
        # instead of going straight to a single flat-rate prompt (mirrors
        # the OTP Work Rate flow, so normal numbers can have per-service
        # rates too, not just OTP-WORK ones).
        iso = data.replace("cor_pick_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n"
            "Set a reward per SERVICE for this country, or one DEFAULT reward that applies to every service without its own rate."
        ), reply_markup=cor_country_keyboard(iso))

    elif data.startswith("cor_country_"):
        iso = data.replace("cor_country_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n"
            "Set a reward per SERVICE for this country, or one DEFAULT reward that applies to every service without its own rate."
        ), reply_markup=cor_country_keyboard(iso))

    elif data.startswith("cor_srv_pick_"):
        iso = data.replace("cor_srv_pick_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n📌 Pick which service this reward applies to:"
        ), reply_markup=cor_service_pick_keyboard(iso))

    elif data.startswith("cor_srv_del_"):
        rest = data.replace("cor_srv_del_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        cor = bot_settings.get("country_otp_rewards", {})
        entry = cor.get(iso.upper())
        if isinstance(entry, dict) and svc in entry:
            del entry[svc]
            if not entry:
                del cor[iso.upper()]
            bot_settings["country_otp_rewards"] = cor
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>"
        ), reply_markup=cor_country_keyboard(iso))

    elif data.startswith("cor_srv_"):
        # NOTE: must be checked AFTER cor_srv_pick_/cor_srv_del_ above since
        # those share this prefix.
        rest = data.replace("cor_srv_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        cor = bot_settings.get("country_otp_rewards", {})
        entry = cor.get(iso.upper())
        existing_rate = None
        if isinstance(entry, dict):
            existing_rate = entry.get(svc)
        existing_txt = f"\n💰 Current Reward: <b>{existing_rate} ৳</b>" if existing_rate is not None else f"\n💰 Default Reward: <b>{bot_settings.get('otp_reward', 0.1)} ৳</b>"
        user_states[chat_id] = "wait_for_cor_value"
        temp_data[chat_id] = {"msg_id": msg_id, "cor_iso": iso, "cor_service": svc}
        cancel_kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"cor_country_{iso}", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b> — <b>{svc}</b>{existing_txt}\n\n📝 Send the new OTP reward amount (e.g. <code>0.5</code>):"
        ), reply_markup=cancel_kb)

    elif data.startswith("cor_del_"):
        iso = data.replace("cor_del_", "").upper()
        cor = bot_settings.get("country_otp_rewards", {})
        if iso in cor:
            del cor[iso]
            bot_settings["country_otp_rewards"] = cor
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>COUNTRY OTP REWARDS</b>\n\n📌 Default Reward: <b>{bot_settings.get('otp_reward', 0.1)} ৳</b>"
        ), reply_markup=country_otp_rewards_keyboard())

    elif data == "extra_panel":
        if chat_id in user_states: del user_states[chat_id]
        edit_message(chat_id, msg_id, render_body_text(
            f"{PEM['admin']} <b>EXTRA</b>\n\nAdditional admin tools."
        ), reply_markup=extra_panel_keyboard())

    elif data == "toggle_otp_relay_pause":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        bot_settings["otp_relay_paused"] = not bool(bot_settings.get("otp_relay_paused"))
        save_db()
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['gear']} <b>EXTRA PANEL</b>"), reply_markup=extra_panel_keyboard())
        if bot_settings["otp_relay_paused"]:
            answer_callback(call["id"], "\U0001F6D1 Relay PAUSED. OTPs are still marked as seen (no replay later) but delivery/reward is skipped.", show_alert=True)
        else:
            answer_callback(call["id"], "\u2705 Relay resumed. Delivery/reward is back to normal.", show_alert=True)

    elif data == "mark_backlog_seen_confirm":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        confirm_kb = {"inline_keyboard": [[
            {"text": "\u2705 Yes, Mark All As Seen", "callback_data": "mark_backlog_seen_execute", "style": "danger"},
            {"text": "Cancel", "callback_data": "extra_panel"},
        ]]}
        edit_message(chat_id, msg_id, render_body_text(
            "\u26A0\uFE0F <b>Mark Backlog As Seen?</b>\n\n"
            "This re-arms every panel's warmup flag, so the NEXT otp fetch on "
            "each panel treats its current backlog as already-seen history "
            "(skipped once, like a normal panel reconnect) instead of "
            "delivering it all at once. Use this after a long pause/outage to "
            "avoid a flood of old OTPs.\n\nThis does not affect future OTPs."
        ), reply_markup=confirm_kb)

    elif data == "mark_backlog_seen_execute":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        # PNV19: reuses the existing, already-proven needs_warmup mechanism
        # (same one used when a panel is toggled back ON) instead of adding
        # new skip-logic - the safest way to implement this per instruction.
        panels = bot_settings.get("panels", [])
        for p in panels:
            if isinstance(p, dict):
                p["needs_warmup"] = True
        nexa_needs_warmup = True
        save_db()
        edit_message(chat_id, msg_id, render_body_text(f"{PEM['gear']} <b>EXTRA PANEL</b>"), reply_markup=extra_panel_keyboard())
        answer_callback(call["id"], f"\u2705 Backlog marked as seen on {len(panels)} panel(s) + Nexa.", show_alert=True)

    elif data == "check_emoji_ids":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        chk_text, chk_markup = build_emoji_id_check_ui()
        edit_message(chat_id, msg_id, chk_text, reply_markup=chk_markup)

    elif data == "maintenance_panel":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        m_text, m_markup = build_maintenance_ui()
        edit_message(chat_id, msg_id, m_text, reply_markup=m_markup)

    elif data == "maintenance_toggle":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        bot_settings["maintenance_mode"] = not bool(bot_settings.get("maintenance_mode"))
        save_db()
        m_text, m_markup = build_maintenance_ui()
        edit_message(chat_id, msg_id, m_text, reply_markup=m_markup)
        answer_callback(call["id"], "\u2705 Maintenance Mode is now " + ("ON" if bot_settings["maintenance_mode"] else "OFF"))

    elif data == "extra_leaderboard":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        lb_text, lb_markup = build_admin_leaderboard_preview_ui()
        edit_message(chat_id, msg_id, lb_text, reply_markup=lb_markup)

    elif data == "extra_leaderboard_toggle":
        if not is_admin(chat_id):
            answer_callback(call["id"], "\U0001F6AB Admins only!", show_alert=True)
            return
        bot_settings["leaderboard_on"] = not bool(bot_settings.get("leaderboard_on"))
        save_db()
        lb_text, lb_markup = build_admin_leaderboard_preview_ui()
        edit_message(chat_id, msg_id, lb_text, reply_markup=lb_markup)
        answer_callback(call["id"], "\u2705 Leaderboard button is now " + ("ON" if bot_settings["leaderboard_on"] else "OFF"))

    elif data == "owr_list":
        if chat_id in user_states: del user_states[chat_id]
        owr = bot_settings.get("otp_work_country_rewards", {})
        title = f"🌍 <b>OTP WORK RATE</b>\n\n📌 Default Rate: <b>{bot_settings.get('otp_work_reward', 0.1)} ৳</b>\n"
        if owr:
            title += f"✅ Custom Rates Set: <b>{len(owr)}</b> countries"
        else:
            title += "ℹ️ No custom rates set yet.\nThis table applies ONLY to OTP-WORK numbers (separate from the regular Country OTP Reward table)."
        edit_message(chat_id, msg_id, render_body_text(title), reply_markup=otp_work_country_rewards_keyboard())

    elif data.startswith("owr_add_p"):
        page = int(data.replace("owr_add_p", "") or "0")
        edit_message(chat_id, msg_id, render_body_text("🌍 <b>SELECT COUNTRY</b>\n\nPick a country to set a custom OTP-WORK rate:"), reply_markup=owr_add_keyboard(page))

    elif data.startswith("owr_pick_"):
        # PNV22 item 10: picking a country now opens its per-service manager
        # instead of going straight to a single flat-rate prompt.
        iso = data.replace("owr_pick_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n"
            "Set a rate per SERVICE for this country, or one DEFAULT rate that applies to every service without its own rate."
        ), reply_markup=owr_country_keyboard(iso))

    elif data.startswith("owr_country_"):
        iso = data.replace("owr_country_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n"
            "Set a rate per SERVICE for this country, or one DEFAULT rate that applies to every service without its own rate."
        ), reply_markup=owr_country_keyboard(iso))

    elif data.startswith("owr_srv_pick_"):
        iso = data.replace("owr_srv_pick_", "")
        country_name = _owr_country_name(iso)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {country_name}</b>\n\n📌 Pick which service this rate applies to:"
        ), reply_markup=owr_service_pick_keyboard(iso))

    elif data.startswith("owr_srv_del_"):
        rest = data.replace("owr_srv_del_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        owr = bot_settings.get("otp_work_country_rewards", {})
        entry = owr.get(iso.upper())
        if isinstance(entry, dict) and svc in entry:
            del entry[svc]
            if not entry:
                del owr[iso.upper()]
            bot_settings["otp_work_country_rewards"] = owr
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>"
        ), reply_markup=owr_country_keyboard(iso))

    elif data.startswith("owr_srv_"):
        # NOTE: must be checked AFTER owr_srv_pick_/owr_srv_del_ above since
        # those share this prefix.
        rest = data.replace("owr_srv_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        owr = bot_settings.get("otp_work_country_rewards", {})
        entry = owr.get(iso.upper())
        existing_rate = None
        if isinstance(entry, dict):
            existing_rate = entry.get(svc)
        existing_txt = f"\n💰 Current Rate: <b>{existing_rate} ৳</b>" if existing_rate is not None else f"\n💰 Default Rate: <b>{bot_settings.get('otp_work_reward', 0.1)} ৳</b>"
        user_states[chat_id] = "wait_for_owr_value"
        temp_data[chat_id] = {"msg_id": msg_id, "owr_iso": iso, "owr_service": svc}
        cancel_kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"owr_country_{iso}", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b> — <b>{svc}</b>{existing_txt}\n\n📝 Send the new OTP-WORK rate amount (e.g. <code>0.5</code>):"
        ), reply_markup=cancel_kb)

    elif data.startswith("owr_del_"):
        iso = data.replace("owr_del_", "").upper()
        owr = bot_settings.get("otp_work_country_rewards", {})
        if iso in owr:
            del owr[iso]
            bot_settings["otp_work_country_rewards"] = owr
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>OTP WORK RATE</b>\n\n📌 Default Rate: <b>{bot_settings.get('otp_work_reward', 0.1)} ৳</b>"
        ), reply_markup=otp_work_country_rewards_keyboard())

    elif data == "svclim_list":
        if chat_id in user_states: del user_states[chat_id]
        edit_message(chat_id, msg_id, render_body_text(
            "🚫 <b>SERVICE LIMIT</b>\n\n"
            "Pick a country + service to deliver its OTPs WITHOUT crediting any balance."
        ), reply_markup=service_limit_list_keyboard())

    elif data.startswith("svclim_add_p"):
        page = int(data.replace("svclim_add_p", "") or "0")
        edit_message(chat_id, msg_id, render_body_text("🌍 <b>SELECT COUNTRY</b>\n\nPick a country to limit a service in:"), reply_markup=service_limit_add_keyboard(page))

    elif data.startswith("svclim_pick_"):
        iso = data.replace("svclim_pick_", "")
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n🚫 Services with NO reward for this country:"
        ), reply_markup=service_limit_country_keyboard(iso))

    elif data.startswith("svclim_country_"):
        iso = data.replace("svclim_country_", "")
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n🚫 Services with NO reward for this country:"
        ), reply_markup=service_limit_country_keyboard(iso))

    elif data.startswith("svclim_addsvc_"):
        # PNV25 item 6: show a tap-to-pick list of this country's actual
        # uploaded services first - free text was the real cause of Service
        # Limit silently not matching the bot's internal service key.
        iso = data.replace("svclim_addsvc_", "")
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n🚫 Pick the service to block (OTPs still delivered, just no reward):"
        ), reply_markup=service_limit_service_pick_keyboard(iso))

    elif data.startswith("svclim_typesvc_"):
        iso = data.replace("svclim_typesvc_", "")
        user_states[chat_id] = "wait_for_svclim_service"
        temp_data[chat_id] = {"msg_id": msg_id, "svclim_iso": iso}
        cancel_kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": f"svclim_country_{iso}", "style": "danger"}]]}
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n📝 Send the SERVICE name to limit (e.g. <code>WHATSAPP</code>) - OTPs for it will still be delivered, just without a reward:"
        ), reply_markup=cancel_kb)

    elif data.startswith("svclim_srv_"):
        rest = data.replace("svclim_srv_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        limits = bot_settings.setdefault("service_limits", {})
        services = limits.setdefault(iso.upper(), [])
        if svc not in services:
            services.append(svc)
            save_db()
        answer_callback(call["id"], f"✅ {svc} blocked for this country!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n🚫 Services with NO reward for this country:"
        ), reply_markup=service_limit_country_keyboard(iso))

    elif data.startswith("svclim_del_country_"):
        iso = data.replace("svclim_del_country_", "").upper()
        limits = bot_settings.get("service_limits", {})
        if iso in limits:
            del limits[iso]
            bot_settings["service_limits"] = limits
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text("🚫 <b>SERVICE LIMIT</b>"), reply_markup=service_limit_list_keyboard())

    elif data.startswith("svclim_del_"):
        rest = data.replace("svclim_del_", "")
        iso, _, packed_svc = rest.partition("_")
        svc = _unpack_callback_value(packed_svc)
        limits = bot_settings.get("service_limits", {})
        services = limits.get(iso.upper(), [])
        if svc in services:
            services.remove(svc)
            if services:
                limits[iso.upper()] = services
            else:
                limits.pop(iso.upper(), None)
            bot_settings["service_limits"] = limits
            save_db()
            answer_callback(call["id"], "✅ Removed!", show_alert=True)
        edit_message(chat_id, msg_id, render_body_text(
            f"🌍 <b>{get_flag_emoji(iso)} {_owr_country_name(iso)}</b>\n\n🚫 Services with NO reward for this country:"
        ), reply_markup=service_limit_country_keyboard(iso))

    elif data.startswith("abhi_"):
        key = data.replace("abhi_", "")
        key_map = {"min_w": "min_withdraw", "otp_r": "otp_reward", "ref_r": "refer_reward", "cool": "cooldown", "num_req": "num_req", "num_share": "num_share", "sup_link": "support_link", "w_group": "w_group", "bot_bio": "bot_bio"}
        if key in key_map:
            temp_data[chat_id] = {"msg_id": msg_id, "key": key_map[key]}
            user_states[chat_id] = "set_abhi"
            cancel_kb = {"inline_keyboard": [[{"text": "Cancel", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "cancel_abhi_edit", "style": "danger"}]]}
            _hint = "\n\nSend <code>-</code> to clear it (bio stays empty)." if key == "bot_bio" else ""
            edit_message(chat_id, msg_id, render_body_text(f"📝 Please send the new value for <code>{key_map[key]}</code>:{_hint}"), reply_markup=cancel_kb)
            answer_callback(call["id"])

    elif data == "change_service":
        # The current number should no longer remain active after changing the
        # service, so expire it before reusing the same Telegram message.
        active_session = user_active_sessions.get(chat_id, {})
        was_otp_work = bool(active_session.get("otp_work"))
        expire_previous_number(chat_id)
        if was_otp_work:
            txt, markup = get_otp_work_service_selection_ui()
            edit_message(chat_id, msg_id, txt, reply_markup=markup)
        elif not get_available_services():
            edit_message(chat_id, msg_id, render_body_text(f"{PEM['no']} No numbers or services available!"))
        else:
            txt, markup = get_service_selection_ui()
            edit_message(chat_id, msg_id, txt, reply_markup=markup)

    elif data == "change_country":
        active_session = user_active_sessions.get(chat_id, {})
        service = active_session.get("service")
        otp_work_mode = bool(active_session.get("otp_work"))
        if not service:
            answer_callback(call["id"], "❌ The current service could not be identified.", show_alert=True)
            return
        expire_previous_number(chat_id)
        txt, markup = get_country_selection_ui(service, otp_work=otp_work_mode)
        edit_message(chat_id, msg_id, txt, reply_markup=markup)

    elif data == "otp_work_menu":
        txt, markup = get_otp_work_service_selection_ui()
        edit_message(chat_id, msg_id, txt, reply_markup=markup)

    elif data.startswith("cm_"):
        if not is_admin(chat_id):
            answer_callback(call["id"], "Admin only.", show_alert=True)
            return
        cm_handle_callback(call, chat_id, msg_id, data)

    elif data == "toggle_cc":
        active_session = user_active_sessions.get(chat_id, {})
        nums = active_session.get("nums", [])
        if not nums:
            answer_callback(call["id"], "❌ No number to update.", show_alert=True)
            return
        service = active_session.get("service", "")
        country = active_session.get("country", "")
        new_remove_cc = not active_session.get("remove_cc", get_cc_off(chat_id))
        active_session["remove_cc"] = new_remove_cc
        set_cc_off(chat_id, new_remove_cc)
        # Keep the same Change Number callback the message already has.
        change_cb = None
        for _row in ((call.get("message") or {}).get("reply_markup") or {}).get("inline_keyboard", []):
            for _b in _row:
                if _b.get("text") == "Change Number":
                    change_cb = _b.get("callback_data")
        if not change_cb:
            change_cb = _number_callback(service, country)
        custom_key = "search_number" if str(change_cb).startswith("c_n_s_") else "get_number"
        kb = _number_screen_rows(nums, change_cb, custom_key, remove_cc=new_remove_cc)
        edit_message(chat_id, msg_id, _waiting_for_otp_header(service, country), reply_markup={"inline_keyboard": kb})
        answer_callback(call["id"], "✅ Country code removed." if new_remove_cc else "✅ Country code restored.")

    elif data.startswith("g_s_"):
        service = _unpack_callback_value(data[len("g_s_"):])
        txt, markup = get_country_selection_ui(service)
        edit_message(chat_id, msg_id, txt, reply_markup=markup)

    elif data.startswith("ow_s_"):
        service = _unpack_callback_value(data[len("ow_s_"):])
        txt, markup = get_country_selection_ui(service, otp_work=True)
        edit_message(chat_id, msg_id, txt, reply_markup=markup)

    elif data.startswith("g_c_") or data.startswith("c_n_") or data.startswith("ow_c_"):
        otp_work_mode = data.startswith("ow_c_")
        # PNV22 item 3: a user who ALREADY has an active number and is
        # swapping it (clicked Change Number/Service/Country) skips the
        # cooldown entirely for an instant swap. A brand-new first-time
        # request still goes through the normal anti-spam/anti-stock-drain
        # cooldown below, unchanged.
        is_change_flow = chat_id in user_active_sessions
        # 1. Global cooldown check (for all number methods)
        # (No answer here: the cooldown / error alerts below must be THE one
        # answer for this query so they actually show up.  The success path is
        # answered by handle_callback() when this handler returns.)
        now = time.time()
        if not is_change_flow and now - user_cooldowns.get(chat_id, 0) < bot_settings["cooldown"]:
            answer_callback(call["id"], f"⌛ Please wait {int(bot_settings['cooldown'] - (now - user_cooldowns.get(chat_id, 0)))}s.", show_alert=True)
            return
        
        # Cooldown update
        user_cooldowns[chat_id] = now
        
        # Expire previous number
        expire_previous_number(chat_id)

        # If coming from search number
        if data.startswith("c_n_s_"):
            search_payload = data[len("c_n_s_"):]
            query, separator, service_token = search_payload.partition("_")
            service_from_cb = _unpack_callback_value(service_token) if separator else None
            
            allowed_countries = bot_settings.get("search_countries", [])
            if allowed_countries and not any(query.startswith(c) for c in allowed_countries):
                answer_callback(call["id"], "❌ This country code is not allowed for search!", show_alert=True)
                return
                
            edit_message(chat_id, msg_id, render_body_text("⌛ <i>Processing... Finding Number...</i>"))
            wait_msg_id = msg_id
            
            fetched_nums = []
            # Local numbers are one-time claims.  The claim helper removes
            # them from stock while holding the global allocation lock.
            fetched_nums = _claim_local_numbers(
                chat_id,
                bot_settings.get("num_req", 1),
                service=service_from_cb,
                prefix=query,
                otp_work_only=False,
            )
            if not fetched_nums:
                nexa_found = False
                nexa_keys = bot_settings.get("nexa_keys", [])
                search_range = query + ("X" * (11 - len(query))) if len(query) < 11 else query
                
                def _fetch_one_nexa(api_key):
                    try:
                        headers = {"X-API-Key": api_key}
                        res = requests.post(f"{NEXA_BASE_URL}/api/v1/numbers/get", json={"range": search_range, "format": "normal"}, headers=headers, timeout=5)
                        d = res.json()
                        if d.get("success") and d.get("number"):
                            return api_key, str(d["number"]).replace("+", ""), d.get("number_id")
                    except: pass
                    return None

                num_needed = bot_settings.get("num_req", 1)
                keys_to_try = (nexa_keys * num_needed)[:num_needed * max(1, len(nexa_keys))]
                with ThreadPoolExecutor(max_workers=min(num_needed, 5)) as ex:
                    futures = [ex.submit(_fetch_one_nexa, k) for k in keys_to_try]
                    for fut in futures:
                        result_n = fut.result()
                        if result_n and len(fetched_nums) < num_needed:
                            api_key_used, num_str, number_id = result_n
                            claimed_num = _claim_external_number(
                                num_str, chat_id, nexa_assigned_numbers
                            )
                            if claimed_num and claimed_num not in fetched_nums:
                                fetched_nums.append(claimed_num)
                                nexa_found = True
                                if number_id:
                                    threading.Thread(
                                        target=poll_otp_with_status,
                                        args=(number_id, claimed_num, chat_id, api_key_used),
                                        daemon=True,
                                    ).start()
                        
                if not nexa_found:
                    answer_callback(call["id"], "❌ Number out of stock!", show_alert=True)
                    delete_message(chat_id, wait_msg_id)
                    return
                save_db()
            else:
                save_db()
                
            kb = _number_screen_rows(fetched_nums, f"c_n_s_{query}", "search_number", remove_cc=get_cc_off(chat_id))
            
            edit_message(chat_id, wait_msg_id, _waiting_for_otp_header(service_from_cb, query), reply_markup={"inline_keyboard": kb})
            user_active_sessions[chat_id] = {
                "msg_id": wait_msg_id,
                "nums": fetched_nums,
                "service": service_from_cb,
                "country": None,
            }
            return

        # If coming from upload or service.  Values are encoded in the
        # callback so service/country names containing "_" cannot be mixed.
        if data.startswith("ow_c_"):
            payload = data[len("ow_c_"):]
        else:
            payload = data[len("g_c_"):] if data.startswith("g_c_") else data[len("c_n_"):]
        service_token, separator, country_token = payload.partition("_")
        if not separator:
            answer_callback(call["id"], "❌ Invalid number request.", show_alert=True)
            return
        service = _unpack_callback_value(service_token)
        country = _unpack_callback_value(country_token)

        # Check local stock first.  Every returned local number is removed
        # immediately, so there is no recycle path and no second owner.
        fetched_nums = _claim_local_numbers(
            chat_id,
            _num_for(service, country),
            service=service,
            country=country,
            otp_work_only=True if otp_work_mode else False,
        )

        if not fetched_nums and otp_work_mode:
            answer_callback(call["id"], "❌ OTP WORK number out of stock!", show_alert=True)
            edit_message(chat_id, msg_id, render_body_text("❌ <b>OTP WORK number out of stock!</b>\nTry again later."), reply_markup={"inline_keyboard": [[{"text": "Back", "icon_custom_emoji_id": "5267490665117275176", "callback_data": "otp_work_menu", "style": "danger"}]]})
            return

        # IF NO LOCAL STOCK, Check Nexa Services
        if not fetched_nums:
            # PNV04: platform lookups are case-insensitive (Facebook = FACEBOOK).
            _nx_ok, _nx_countries = _ci_get(bot_settings.get("nexa_services", {}), service)
            nexa_srv_data = _ci_get(_nx_countries or {}, country)[1] if _nx_ok else None
            if nexa_srv_data and len(nexa_srv_data) > 0:
                random_range = random.choice(nexa_srv_data)
                # Redirect to Nexa Search Flow (Reset cooldown to prevent block)
                user_cooldowns[chat_id] = 0
                handle_callback({"message": call["message"], "data": f"c_n_s_{random_range}_{_pack_callback_value(service)}", "id": "internal"})
                return

            # 🌟 Check VoltX Services as fallback
            _vx_ok, _vx_countries = _ci_get(bot_settings.get("voltx_services", {}), service)
            voltx_srv_data = _ci_get(_vx_countries or {}, country)[1] if _vx_ok else None
            if voltx_srv_data and len(voltx_srv_data) > 0:
                # Find an ON VoltX Panel
                vx_panel = next((p for p in bot_settings["panels"] if p.get("type") == "VoltX Panel" and p.get("status") == "ON" and p.get("base_url") and p.get("api_key")), None)
                if not vx_panel:
                    answer_callback(call["id"], "❌ No active VoltX Panel found! Please configure & turn ON a VoltX Panel from Admin Panel.", show_alert=True)
                    if data.startswith("c_n_"): delete_message(chat_id, msg_id)
                    return
                if vx_panel:
                    edit_message(chat_id, msg_id, render_body_text("⌛ <i>Processing... Getting Numbers...</i>"))
                    base_url = vx_panel.get("base_url", "").rstrip("/")
                    vx_api_key = vx_panel.get("api_key", "")
                    getnum_url = vx_panel.get("getnum_url", "").strip() or f"{base_url}/getnum"
                    headers_vx = {"Content-Type": "application/json", "mauthapi": vx_api_key}
                    vx_fetched = []
                    num_to_fetch = bot_settings.get("num_req", 1)
                    last_err = ""

                    def _fetch_one_voltx(_):
                        try:
                            random_prefix = random.choice(voltx_srv_data)
                            rid = str(random_prefix).replace("X", "").replace("*", "").strip()
                            res_vx = requests.post(getnum_url, json={"rid": rid}, headers=headers_vx, timeout=5)
                            if res_vx.status_code == 200:
                                vx_data = res_vx.json()
                                if vx_data.get("meta", {}).get("code") == 200 and vx_data.get("data"):
                                    num_data = vx_data["data"]
                                    raw_num = num_data.get("full_number") or num_data.get("no_plus_number") or ""
                                    if raw_num:
                                        return str(raw_num).replace("+", "").strip(), ""
                                    return None, vx_data.get("meta", {}).get("message", "No number available")
                                return None, vx_data.get("meta", {}).get("message", "No number available")
                            return None, f"VoltX API Error (HTTP {res_vx.status_code})"
                        except Exception as e:
                            return None, str(e)[:60]

                    with ThreadPoolExecutor(max_workers=min(num_to_fetch, 5)) as ex:
                        vx_futures = [ex.submit(_fetch_one_voltx, i) for i in range(num_to_fetch)]
                        for fut in vx_futures:
                            num_str, err = fut.result()
                            if num_str and not any(_number_matches(num_str, existing) for existing in vx_fetched):
                                claimed_num = _claim_external_number(
                                    num_str, chat_id, voltx_assigned_numbers
                                )
                                if claimed_num and not any(
                                    _number_matches(claimed_num, existing)
                                    for existing in vx_fetched
                                ):
                                    vx_fetched.append(claimed_num)
                            elif err:
                                last_err = err

                    if vx_fetched:
                        save_db()
                        app_full_name, _ = get_service_info_html(service)
                        emoji_id_srv = get_service_icon_id(service)
                        flags_db = bot_settings.get("premium_flags", {})
                        kb = _number_screen_rows(vx_fetched, _number_callback(service, country), "get_number", remove_cc=get_cc_off(chat_id))
                        edit_message(chat_id, msg_id, _waiting_for_otp_header(service, country), reply_markup={"inline_keyboard": kb})
                        user_active_sessions[chat_id] = {
                            "msg_id": msg_id,
                            "nums": vx_fetched,
                            "service": service,
                            "country": country,
                        }
                        return  # Fix: VoltX number shown successfully, stop here so message isn't deleted
                    else:
                        err_text = f"❌ {last_err}" if last_err else "❌ Number out of stock!"
                        answer_callback(call["id"], err_text, show_alert=True)
                        if data.startswith("c_n_"): delete_message(chat_id, msg_id)
                        else: edit_message(chat_id, msg_id, render_body_text("❌ <b>Number out of stock!</b>\nTry again later."), reply_markup={"inline_keyboard": [[{"text": "Close", "icon_custom_emoji_id": "5420130255174145507", "callback_data": "close_msg", "style": "danger"}]]})
            if data.startswith("c_n_"): delete_message(chat_id, msg_id)
            return

        if not fetched_nums:
            answer_callback(call["id"], "❌ You have already taken all numbers or stock is empty!", show_alert=True)
            if data.startswith("c_n_"): delete_message(chat_id, msg_id)
            return

        if otp_work_mode:
            # PNV26 item 4: start from this user's saved Remove-CC preference
            # instead of always "with country code" - OTP-WORK only, as confirmed.
            _saved_remove_cc = get_cc_off(chat_id)
            kb = _build_otp_work_waiting_keyboard(fetched_nums, service, country, remove_cc=_saved_remove_cc)
            text_numbers = _waiting_for_otp_header(service, country)
            try:
                edit_message(chat_id, msg_id, text_numbers, reply_markup={"inline_keyboard": kb})
                user_active_sessions[chat_id] = {
                    "msg_id": msg_id,
                    "nums": fetched_nums,
                    "service": service,
                    "country": country,
                    "otp_work": True,
                    "remove_cc": _saved_remove_cc,
                }
            except:
                msg_res = send_message(chat_id, text_numbers, reply_markup={"inline_keyboard": kb})
                if msg_res and "result" in msg_res:
                    user_active_sessions[chat_id] = {
                        "msg_id": msg_res["result"]["message_id"],
                        "nums": fetched_nums,
                        "service": service,
                        "country": country,
                        "otp_work": True,
                        "remove_cc": _saved_remove_cc,
                    }
            return

        app_full_name, _ = get_service_info_html(service)
        emoji_id = get_service_icon_id(service)
        kb = _number_screen_rows(fetched_nums, _number_callback(service, country), "get_number", remove_cc=get_cc_off(chat_id))
        
        text_numbers = _waiting_for_otp_header(service, country)
        # Always edit message (no new message even on Change Number)
        try:
            edit_message(chat_id, msg_id, text_numbers, reply_markup={"inline_keyboard": kb})
            user_active_sessions[chat_id] = {
                "msg_id": msg_id,
                "nums": fetched_nums,
                "service": service,
                "country": country,
            }
        except:
            # If message edit not possible (e.g. very old message), then send new message
            msg_res = send_message(chat_id, text_numbers, reply_markup={"inline_keyboard": kb})
            if msg_res and "result" in msg_res:
                user_active_sessions[chat_id] = {
                    "msg_id": msg_res["result"]["message_id"],
                    "nums": fetched_nums,
                    "service": service,
                    "country": country,
                }

    elif data.startswith("wchat_"):
        admin_user_id = call.get("from", {}).get("id")
        if not is_admin(admin_user_id):
            answer_callback(call["id"], "🚫 Only Bot Admins can change USER SMS!", show_alert=True)
            return

        req_id = data[len("wchat_"):]
        req_data = pending_withdrawals.get(req_id)
        if not req_data:
            answer_callback(call["id"], "❌ Request already processed!", show_alert=True)
            return

        was_enabled = bool(req_data.get("chat_enabled", False))
        old_admin_id = req_data.get("chat_admin_id")
        now_enabled = not was_enabled
        req_data["chat_enabled"] = now_enabled
        req_data["chat_admin_id"] = admin_user_id if now_enabled else None

        # Turning the channel off also ends the selected admin's outbound
        # message mode for this request.
        if (
            not now_enabled
            and old_admin_id
            and user_states.get(old_admin_id) == "wait_for_withdraw_message"
            and temp_data.get(old_admin_id, {}).get("req_id") == req_id
        ):
            user_states.pop(old_admin_id, None)
            temp_data.pop(old_admin_id, None)

        updated_kb = withdrawal_admin_keyboard(req_id)
        admin_message_text = req_data.get("admin_message_text", "")
        for sent_message in req_data.get("sent_messages", []):
            try:
                edit_message(
                    sent_message["chat_id"],
                    sent_message["message_id"],
                    admin_message_text,
                    reply_markup=updated_kb,
                )
            except Exception:
                pass
        try:
            edit_message(chat_id, msg_id, admin_message_text, reply_markup=updated_kb)
        except Exception:
            pass

        if now_enabled:
            send_message(
                req_data["user_id"],
                render_body_text(
                    f"💬 <b>Admin chat is now ON.</b>\n"
                    "You may send text, voice, photo or other messages here."
                ),
            )
            answer_callback(call["id"], "✅ USER SMS is ON.")
        else:
            send_message(
                req_data["user_id"],
                render_body_text("🔕 <b>Admin chat is now OFF.</b>"),
            )
            answer_callback(call["id"], "🔕 USER SMS is OFF.")

    elif data.startswith("wmsg_"):
        admin_user_id = call.get("from", {}).get("id")
        if not is_admin(admin_user_id):
            answer_callback(call["id"], "🚫 Only Bot Admins can message users!", show_alert=True)
            return

        req_id = data[len("wmsg_"):]
        req_data = pending_withdrawals.get(req_id)
        if not req_data:
            answer_callback(call["id"], "❌ Request already processed!", show_alert=True)
            return

        target_user_id = req_data.get("user_id")
        prompt = send_message(
            admin_user_id,
            render_body_text(
                f"💬 <b>Private Message Mode</b>\n\n"
                f"Send the message for User ID <code>{target_user_id}</code>.\n"
                "<i>Text, photo, video, voice, audio, document, sticker and other "
                "copyable Telegram messages are supported.</i>\n"
                "<i>Only that user will receive them; nothing will be posted in "
                "the withdrawal group.</i>"
            ),
            reply_markup={
                "inline_keyboard": [[
                    {
                        "text": "END MESSAGE MODE",
                        "icon_custom_emoji_id": "5267490665117275176",
                        "callback_data": "cancel_withdraw_message",
                        "style": "danger",
                    }
                ]]
            },
        )
        if prompt.get("ok"):
            user_states[admin_user_id] = "wait_for_withdraw_message"
            temp_data[admin_user_id] = {
                "req_id": req_id,
                "target_user_id": target_user_id,
                "prompt_msg_id": prompt.get("result", {}).get("message_id"),
            }
            answer_callback(call["id"], "✅ Check your private chat to write the message.")
        else:
            answer_callback(
                call["id"],
                "❌ I could not open your private chat. Start the bot in private first.",
                show_alert=True,
            )

    elif data.startswith("wapp_") or data.startswith("wrej_"):
        # PNV22 item 2: only Payment Admins (or the Owner, if none configured)
        # may Approve/Reject - being a regular bot admin is no longer enough.
        user_id_clicked = call["from"]["id"]
        if not is_payment_admin(user_id_clicked):
            answer_callback(call["id"], "🚫 Only Payment Admins can process withdrawals!", show_alert=True)
            return
            
        action = "APPROVE" if data.startswith("wapp_") else "REJECT"
        req_id = data.replace("wapp_", "").replace("wrej_", "")
        
        if req_id in pending_withdrawals:
            req_data = pending_withdrawals[req_id]
            u_id, amt = req_data["user_id"], req_data["amount"]
            num = req_data["number"]
            full_name = req_data.get("full_name", u_id)

            status_text = "APPROVED" if action == "APPROVE" else "REJECTED"
            # PNV20: group copy stays masked (and was ALREADY masked from the
            # very first message, not just now) - admin DM copies always keep
            # the full, unmasked payment info.
            group_payment_display, group_wrap_ok = _withdrawal_payment_display(num, force_mask=True, user_id=u_id)

            # PNV26 item 11: same shared boxed/table template as the
            # new-request cards - only the status line and payment field
            # (masked vs. full) differ between the group and admin copies.
            _status_icon = "✅" if action == "APPROVE" else "❌"

            def _build_status_text(payment_display, payment_wrapped):
                payment_field = f"<code>{payment_display}</code>" if payment_wrapped else payment_display
                return _build_withdrawal_card(
                    status_text, _status_icon, u_id, full_name, amt, req_data["method"], payment_field, req_id,
                )

            rendered_admin_text = render_body_text(_build_status_text(html.escape(str(num)), True))
            # Masked text may embed a <tg-emoji> tag, which Telegram does not
            # allow nested inside <code> - so it is NOT code-wrapped.
            rendered_group_text = render_body_text(_build_status_text(group_payment_display, group_wrap_ok))

            # Edit ALL sent messages (w_group + admin DMs) — remove APPROVE/REJECT buttons,
            # each with the text matching what that chat is allowed to see.
            clicked_from_message_matched = False
            for sm in req_data.get("sent_messages", []):
                text_for_this = rendered_group_text if sm.get("kind") == "group" else rendered_admin_text
                try: edit_message(sm["chat_id"], sm["message_id"], text_for_this)
                except: pass
                if sm.get("chat_id") == chat_id and sm.get("message_id") == msg_id:
                    clicked_from_message_matched = True
            # Also edit the current message where admin clicked, if it wasn't
            # already covered above (older pending_withdrawals without "kind").
            if not clicked_from_message_matched:
                is_group_chat = str(chat_id) == str(bot_settings.get("w_group") or "")
                try: edit_message(chat_id, msg_id, rendered_group_text if is_group_chat else rendered_admin_text)
                except: pass
            
            if action == "REJECT":
                update_balance(u_id, amt, allow_hold=False)  # PNV19: refund always hits main balance
                send_message(u_id, render_body_text(f"❌ Your {amt} BDT withdrawal request was rejected. Balance refunded."))
            else:
                send_message(u_id, render_body_text(f"{PEM['ok']} Your {amt} BDT withdrawal request has been paid successfully!"))
                try:
                    _increment_local_user(u_id, "total_withdrawn", float(amt))
                except Exception:
                    pass
            
            _update_local_withdrawal(req_id, {"status": "approved" if action == "APPROVE" else "rejected"})
                
            del pending_withdrawals[req_id]
        else:
            answer_callback(call["id"], "❌ Request already processed!", show_alert=True)

# A callback query is a one-time event.  The seen set protects against the
# same Telegram callback being delivered twice, while the per-chat RLock
# prevents two different fast clicks from allocating the same number.
def handle_callback(call):
    callback_id = call.get("id", "")
    if callback_id and callback_id != "internal":
        with _callback_seen_lock:
            if callback_id in _callback_seen:
                try:
                    answer_callback(callback_id)
                except Exception:
                    pass
                return
            _callback_seen.add(callback_id)
            _callback_seen_order.append(callback_id)
            while len(_callback_seen_order) > _CALLBACK_SEEN_CAP:
                _callback_seen.discard(_callback_seen_order.popleft())

    chat_id = call.get("message", {}).get("chat", {}).get("id")
    lock = _chat_operation_lock(chat_id) if chat_id is not None else threading.RLock()
    with lock:
        try:
            result = _handle_callback_impl(call)
            # Guarantee the single allowed answer: an empty answer when the
            # branch had none, so the button spinner always stops.
            # (answer_callback() silently ignores queries already answered.)
            # PNV26 item 0: fired in the background - this trailing call is
            # almost always a no-op (the branch already answered), and the
            # per-chat lock this whole block holds should not sit waiting on
            # one more Telegram round-trip once the real work is done, or a
            # user's own rapid next click queues up behind it for nothing.
            if callback_id and callback_id != "internal":
                threading.Thread(target=answer_callback, args=(callback_id,), daemon=True).start()
            return result
        except Exception as exc:
            print(f"⚠️ Callback handler error for chat {chat_id}: {type(exc).__name__}: {exc}")
            if callback_id and callback_id != "internal":
                try:
                    answer_callback(callback_id, "❌ Something went wrong. Please try again.", show_alert=True)
                except Exception:
                    pass

# ==========================================
# Polling Loop
# ==========================================
def poll_otp_with_status(number_id, num_str, owner_id, api_key):
    headers = {"X-API-Key": api_key}
    for _ in range(150): # 150 * 4 seconds = 10 Minutes Polling
        try:
            res = requests.get(f"{NEXA_BASE_URL}/api/v1/numbers/{number_id}/sms", headers=headers, timeout=10)
            data = res.json()
            if data.get("success") and data.get("otp"):
                otp = str(data["otp"])
                msg_text = data.get("message", f"Your code is {otp}")
                
                # 🌟 Fix to find OTP with dash or large OTP from full message
                extracted_otp = extract_otp_code(msg_text)
                if extracted_otp and len(extracted_otp) > len(otp):
                    otp = extracted_otp
                    
                unique_id = f"POLL_{number_id}_{otp}"
                # PNV23 hotfix: restored (see panel_monitor_thread for why) - this
                # loop does `break` right after a successful send, so it mostly
                # self-limits, but the gate is still needed so "Mark Backlog As
                # Seen" and a re-entrant poll for the same number/otp stay correct.
                if unique_id not in processed_otps and _otp_gate(num_str, otp):
                    _track_processed_otp(unique_id)

                    # PNV19 Emergency Stop Relay: claimed above (no replay later),
                    # but skip delivery/reward while the relay is paused.
                    if bot_settings.get("otp_relay_paused"):
                        continue

                    # PNV26 item 12: OTP Limit (no-op for externally-sourced
                    # Nexa numbers that were never uploaded as a local batch -
                    # kept here for consistency/safety if that ever changes).
                    if _otp_limit_blocked(num_str):
                        continue

                    char, iso = get_flag_and_code(num_str)
                    _track_stock_otp(num_str)  # PNV04: count on the owning stock batch
                    # PNV26 item 3: same 4-tier resolver as the group card (see
                    # panel_monitor_thread's comment for why the old text-only
                    # check missed a number's own uploaded platform/logo).
                    _eff_service = _effective_otp_service(num_str, msg_text)
                    app_name = _eff_service
                    app_full_name, prem_app_html = get_service_info_html(_eff_service, msg_text)
                    
                    global recent_traffic
                    current_time = time.time()
                    recent_traffic = [t for t in recent_traffic if current_time - t.get("time", 0) <= 3600]
                    recent_traffic.append({"service": app_full_name, "iso": iso, "flag": char, "number": num_str, "time": current_time})
                    save_local_db()
                    
                    display_num = f"+{num_str}" if not str(num_str).startswith("+") else str(num_str)
                    masked = mask_number(display_num, user_id=owner_id)
                    lang = detect_language(msg_text)
                    
                    send_otp_group(num_str, otp, msg_text, cli=app_name)
                    _record_otp_limit_hit(num_str)  # PNV26 item 12
                    
                    inbox_kb = [[{"text": f"{otp}", "icon_custom_emoji_id": _otp_btn_icon(prem_app_html, _eff_service, num_str), "copy_text": {"text": otp}, "style": "success"}]]
                    if _is_service_limited(iso, _eff_service):
                        reward = 0
                    else:
                        reward = get_otp_reward_for_country(iso, otp_work=_is_otp_work_number(num_str), service=_eff_service)
                    if reward > 0:
                        update_balance(owner_id, reward)
                    inbox_msg = render_body_text(format_otp_display(display_num, app_full_name, lang, masked=False, prem_html=prem_app_html, otp=otp, reward=reward, user_id=owner_id))
                    
                    _otp_card_res = send_message_with_effect(owner_id, inbox_msg, reply_markup={"inline_keyboard": inbox_kb}, message_effect_id=get_otp_inbox_effect_id())
                    _schedule_otp_auto_delete(owner_id, _otp_card_res)  # PNV22 item 4
                    
                    _increment_local_user(owner_id, "total_otps", 1)
                    _track_otp_event(owner_id, num_str)
                    try:
                        clean_poll_num = str(num_str).replace("+", "").replace(" ", "").replace("-", "").strip()
                        _track_otp_received(clean_poll_num)
                    except: pass
                break
        except: pass
        time.sleep(4)

def global_sms_listener():
    global processed_otps, recent_traffic, nexa_assigned_numbers, nexa_warmup_done, nexa_needs_warmup
    first_run = True
    while True:
        try:
            nexa_keys = bot_settings.get("nexa_keys", [])
            def _process_one_nexa_key(api_key):
                global recent_traffic
                try:
                    headers = {"X-API-Key": api_key}
                    try:
                        res = requests.get(f"{NEXA_BASE_URL}/api/v1/sms/latest", headers=headers, timeout=10)
                        data = res.json()
                    except:
                        res = requests.get(f"{NEXA_BASE_URL}/api/v1/console/logs?limit=20", headers=headers, timeout=10)
                        data = res.json()
                    if data.get("success") and "data" in data:
                        for item in data["data"]:
                            num = str(item.get("number", "")).replace("+", "")
                            msg_text = str(item.get("sms", ""))
                            
                            # PNV26 item 3: keep the panel's own "app_name" field as a cli-style
                            # hint for the 4-tier resolver below (same one the group card uses).
                            app_name = item.get("app_name", "Unknown")
                            # PNV23: "send even with no code" - no more "CODE" placeholder,
                            # a real empty string now means "no code found" everywhere else
                            # (reward skip, raw-message display) stays consistent.
                            otp = extract_otp_code(msg_text) or ""
                            if not otp:
                                _log_otp_extract_miss("global_sms_listener_nexa", msg_text)
                            _nc_fallback = "NC_" + hashlib.md5(str(msg_text or "").strip().encode("utf-8", "ignore")).hexdigest()[:16]
                            unique_id = f"NEXA_{num}_{item.get('id') or otp or _nc_fallback}"
                            
                            # PNV23 hotfix: restored (see panel_monitor_thread for why).
                            # Note this uid already prefers the panel's own per-entry
                            # "id" over the otp when available, so a genuinely NEW SMS
                            # that happens to repeat an old code still gets its own id
                            # and still delivers - only the EXACT same log entry
                            # (same id) coming back on a later poll gets skipped.
                            if num and unique_id not in processed_otps and _otp_gate(num, otp, msg_text=msg_text):
                                _track_processed_otp(unique_id)

                                # PNV19 Emergency Stop Relay: claimed above (no replay
                                # later), but skip delivery/reward while paused.
                                if bot_settings.get("otp_relay_paused"):
                                    continue

                                # Warmup: first run me skip karo (or admin re-armed it via
                                # "Mark Backlog As Seen")
                                if first_run or nexa_needs_warmup:
                                    continue

                                # PNV26 item 12: OTP Limit.
                                if _otp_limit_blocked(num):
                                    continue
                                
                                char, iso = get_flag_and_code(num)
                                # PNV26 item 3: same 4-tier resolver as the group card (cli ->
                                # SMS text -> raw cli -> this number's own uploaded platform ->
                                # "Unknown") instead of a text-only check.
                                _eff_service = _effective_otp_service(num, msg_text, cli=app_name)
                                app_full_name, prem_app_html = get_service_info_html(_eff_service, msg_text)
                                current_time = time.time()
                                
                                recent_traffic = [t for t in recent_traffic if current_time - t.get("time", 0) <= 3600]
                                recent_traffic.append({"service": app_full_name, "iso": iso, "flag": char, "number": num, "time": current_time})
                                save_local_db()
                                
                                display_num = f"+{num}" if not str(num).startswith("+") else str(num)
                                lang = detect_language(msg_text)
                                
                                owner_id = None
                                clean_api_num = str(num).replace("+", "").replace(" ", "").replace("-", "").strip()
                                
                                # 1. Find owner from Active Sessions
                                for uid, session_data in user_active_sessions.items():
                                    for act_num in session_data.get("nums", []):
                                        if _number_matches(act_num, clean_api_num):
                                            owner_id = uid
                                            break
                                    if owner_id: break
                                    
                                # 2. Persistent exact-owner backup
                                if not owner_id:
                                    for owner_map in (
                                        local_assigned_numbers,
                                        nexa_assigned_numbers,
                                        voltx_assigned_numbers,
                                    ):
                                        # O(1) hit first (map keys are
                                        # digit-normalized); legacy-format
                                        # keys fall back to the scan below.
                                        if clean_api_num in owner_map:
                                            owner_id = owner_map[clean_api_num]
                                            break
                                        for assigned_num, assigned_owner in owner_map.items():
                                            if _number_matches(assigned_num, clean_api_num):
                                                owner_id = assigned_owner
                                                break
                                        if owner_id:
                                            break

                                # PNV19: 3rd-tier fallback - number was claimed
                                # within the last 10 minutes but has since been
                                # let go (changed service/country/number).
                                if not owner_id:
                                    owner_id = _recall_expired_owner(clean_api_num)

                                masked = mask_number(display_num, user_id=owner_id)
                                
                                send_otp_group(num, otp, msg_text, cli=item.get("app_name"))
                                _record_otp_limit_hit(num)  # PNV26 item 12
                                        
                                if owner_id:
                                    inbox_kb = [[{"text": f"{otp}", "icon_custom_emoji_id": _otp_btn_icon(prem_app_html, _eff_service, num), "copy_text": {"text": otp}, "style": "success"}]] if otp else []
                                    if _is_service_limited(iso, _eff_service):
                                        reward = 0
                                    else:
                                        reward = get_otp_reward_for_country(iso, otp_work=_is_otp_work_number(num), service=_eff_service)
                                    if reward > 0:
                                        update_balance(owner_id, reward)
                                    inbox_msg = render_body_text(format_otp_display(display_num, app_full_name, lang, masked=False, prem_html=prem_app_html, otp=otp, raw_msg=msg_text, reward=reward, user_id=owner_id))
                                    
                                    _otp_card_res = send_message_with_effect(owner_id, inbox_msg, reply_markup={"inline_keyboard": inbox_kb}, message_effect_id=get_otp_inbox_effect_id())
                                    _schedule_otp_auto_delete(owner_id, _otp_card_res)  # PNV22 item 4
                                    
                    _increment_local_user(owner_id, "total_otps", 1)
                    _track_otp_event(owner_id, num)
                except: return

            if nexa_keys:
                with ThreadPoolExecutor(max_workers=min(16, len(nexa_keys))) as _nx_ex:
                    _nx_futs = [_nx_ex.submit(_process_one_nexa_key, k) for k in nexa_keys]
                    for _nx_f in _nx_futs:
                        try:
                            _nx_f.result(timeout=20)
                        except Exception:
                            pass
        except: pass
        if first_run:
            first_run = False
            nexa_warmup_done = True
            print("🧹 Nexa warmup done — old OTPs skipped, now processing new ones only.")
        if nexa_needs_warmup:
            nexa_needs_warmup = False
            print("🧹 Nexa backlog marked as seen (admin action) — old OTPs skipped this pass.")
        # PNV18: nexa keys now poll in parallel; cycle gap shortened to match panel monitor.
        time.sleep(2)

def flush_old_updates():
    """Skip all pending Telegram updates so old messages are not reprocessed on restart."""
    try:
        res = api_call("getUpdates?offset=-1&timeout=0")
        if res and "result" in res and res["result"]:
            last_id = res["result"][-1]["update_id"]
            api_call(f"getUpdates?offset={last_id + 1}&timeout=0")
            print(f"🧹 Flushed old Telegram updates (last_id={last_id})")
        else:
            print("🧹 No pending Telegram updates to flush.")
    except Exception as e:
        print(f"⚠️ Could not flush old updates: {e}")

# ==========================================
# Test Simulation Engine
# ==========================================

def _sim_generate_fake_number(dial_code):
    """Return a plausible fake number: dial_code + 8-9 random digits."""
    sub_len = random.randint(8, 9)
    sub = "".join([str(random.randint(0, 9)) for _ in range(sub_len)])
    if sub[0] == "0":
        sub = str(random.randint(1, 9)) + sub[1:]
    return str(dial_code) + sub

def _is_otp_template(s):
    """Return True if s looks like an OTP pattern (digits + optional separators like -)."""
    if len(s) < 4:
        return False
    if not s[0].isdigit() or not s[-1].isdigit():
        return False
    return all(c.isdigit() or c in '-. ' for c in s)

def _parse_otp_template(template):
    """Decompose an OTP template string into parts."""
    parts = []
    run = 0
    for ch in template:
        if ch.isdigit():
            run += 1
        else:
            if run:
                parts.append(('digits', run))
                run = 0
            parts.append(('sep', ch))
    if run:
        parts.append(('digits', run))
    return parts

def _sim_generate_fake_otp(otp_template_parts=None):
    """Return a random OTP matching the template, or plain 6-digit."""
    if not otp_template_parts:
        return str(random.randint(100000, 999999))
    result = ""
    for ptype, pval in otp_template_parts:
        if ptype == 'digits':
            digits = ""
            for i in range(pval):
                digits += str(random.randint(1 if i == 0 and not result else 0, 9))
            result += digits
        else:
            result += pval
    return result

def _sim_build_minute_schedule(total_messages=2880, total_minutes=1440):
    """Randomly assign total_messages to total_minutes slots."""
    schedule = [0] * total_minutes
    for _ in range(total_messages):
        schedule[random.randint(0, total_minutes - 1)] += 1
    return schedule

def _sim_build_hourly_schedule(rate_per_hour, hours=24):
    """Build a 24h-by-minute schedule where each HOUR independently gets
    `rate_per_hour` messages randomly scattered across that hour's 60
    minutes (instead of pooling the whole day together).  This keeps the
    configured rate honest hour-to-hour while still looking organic/random
    inside each hour, e.g. @5 always lands ~5 messages in every single hour
    rather than possibly 0 in one hour and 10 in another."""
    schedule = []
    for _ in range(hours):
        schedule.extend(_sim_build_minute_schedule(max(0, int(rate_per_hour)), 60))
    return schedule

def run_test_simulation(sim_id):
    """
    Background thread: sends `rate_per_hour` fake OTP messages per hour
    (randomly spread across that hour's 60 minutes), 24 hours a day, to all
    configured fw_groups. Stops immediately when the stop_event is set.
    """
    global active_test_simulations, recent_traffic

    sim = active_test_simulations.get(sim_id)
    if not sim:
        return

    flag               = sim["flag"]
    iso                = sim["iso"]
    platform           = sim["platform"]
    dial_code          = sim["dial_code"]
    lang               = sim["lang"]
    otp_template_parts = sim.get("otp_template_parts")
    custom_text        = sim.get("custom_text")
    rate_per_hour      = sim.get("rate_per_hour", 120)
    stop_ev            = sim["stop_event"]

    sim["running"] = True
    schedule = _sim_build_hourly_schedule(rate_per_hour, 24)
    # Send one sample immediately so the admin can verify the configured
    # forward group instead of waiting for the first random minute slot.
    if schedule and schedule[0] == 0:
        for later_idx in range(1, len(schedule)):
            if schedule[later_idx] > 0:
                schedule[later_idx] -= 1
                break
        schedule[0] = 1
    app_full_name, prem_app_html = get_service_info_html(platform)

    for minute_idx, msg_count in enumerate(schedule):
        if stop_ev.is_set():
            break
        for _ in range(msg_count):
            if stop_ev.is_set():
                break
            try:
                fake_num = _sim_generate_fake_number(dial_code)
                fake_otp = _sim_generate_fake_otp(otp_template_parts)
                # Do not claim the OTP in the live duplicate gate before
                # delivery: a failed send would otherwise be permanently
                # suppressed.  Simulation messages are generated numbers,
                # so every scheduled fake OTP should go through the same
                # forwarding/card path as a real OTP.
                if custom_text:
                    # Admin-provided template; {otp} is substituted literally
                    # (not str.format) so stray braces in the text can't crash it.
                    raw_msg = custom_text.replace("{otp}", fake_otp)
                else:
                    raw_msg = f"{platform} {fake_otp} is your verification code"
                sent_groups = send_otp_group(fake_num, fake_otp, raw_msg, platform)
                if sent_groups:
                    sim["total_sent"] = sim.get("total_sent", 0) + 1

            except Exception as exc:
                print(f"⚠️ Test simulation delivery failed: {exc}")

        if not stop_ev.is_set():
            stop_ev.wait(timeout=60)

    sim["running"] = False


def update_bot_bio():
    """Sync the bot's bio (short description) + About text with the admin's
    setting. Default is EMPTY: nothing is written on start. The admin can set
    or clear it from Popular Control -> BOT BIO."""
    try:
        bio = str(bot_settings.get("bot_bio") or "").strip()
        api_call("setMyShortDescription", {"short_description": bio[:120], "language_code": "en"})
        api_call("setMyDescription", {"description": bio[:512], "language_code": "en"})
        print("📝 Bot bio synced." if bio else "📝 Bot bio is empty (not set by admin).")
    except Exception as be:
        print(f"⚠️ Bot bio update failed: {be}")

def main():
    global BOT_USERNAME
    res = api_call("getMe")
    if res.get("ok"): BOT_USERNAME = res["result"]["username"]
    print(f"🤖 Bot is starting... @{BOT_USERNAME}")
    check_group_bots()  # PNV26 item 13: console-only OTP-group relay bot diagnostic
    update_bot_bio()
    if not _seed_5iprn_panel():
        print("ℹ️  5IPRN Panel already registered in database.")
    if not _seed_x_platform_emoji():
        print("ℹ️  'X' platform icon already registered in database.")
    _audit_premium_emoji_chars()
    # OTP WORK system removed: every saved stock batch is a normal batch now,
    # so its numbers show under their service and country like Facebook etc.
    for _batch in number_batches.values():
        if isinstance(_batch, dict):
            _batch["otp_work"] = False
    # Country Management used to save per-country settings under a bogus "XX"
    # ISO (every country collapsed into it). Drop that stale data so each real
    # country starts clean and can be set individually.
    try:
        for _svc, _m in list((bot_settings.get("num_per_user") or {}).items()):
            if isinstance(_m, dict):
                _m.pop("XX", None)
        _cor = bot_settings.get("country_otp_rewards") or {}
        if isinstance(_cor.get("XX"), dict):
            _cor.pop("XX", None)
    except Exception:
        pass
    save_db()
    
    # 🧹 Flush old updates BEFORE starting background threads
    flush_old_updates()
    
    threading.Thread(target=panel_monitor_thread, daemon=True).start()
    threading.Thread(target=global_sms_listener, daemon=True).start()
    threading.Thread(target=notify_admins_bot_started, daemon=True).start()
    threading.Thread(target=_leaderboard_daily_reset_loop, daemon=True).start()  # PNV22 item 1
    threading.Thread(target=_used_numbers_prune_loop, daemon=True).start()  # PNV22 item 13
    print("📡 Background APIs & Global SMS Listener Started!")
    
    # A very large pool caused concurrent duplicate callbacks and needless
    # request bursts.  Per-chat locks keep actions ordered; this pool handles
    # many users without creating hundreds of threads at startup.
    executor = ThreadPoolExecutor(max_workers=64)
    
    offset = None
    while True:
        try:
            updates = api_call(f"getUpdates?timeout=50&offset={offset}")
            if updates and "result" in updates:
                for update in updates["result"]:
                    offset = update["update_id"] + 1
                    if "message" in update: 
                        executor.submit(handle_message, update["message"])
                    elif "callback_query" in update: 
                        executor.submit(handle_callback, update["callback_query"])
        except Exception as e:
            time.sleep(2)

# ==========================================
# Keep-Alive Web Server (UptimeRobot ping)
# ==========================================
class KeepAliveHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")
    def log_message(self, format, *args):
        pass  # লগ স্প্যাম বন্ধ

def run_keep_alive():
    server = HTTPServer(("0.0.0.0", 8000), KeepAliveHandler)
    server.serve_forever()

if __name__ == "__main__":
    threading.Thread(target=run_keep_alive, daemon=True).start()
    print("🌐 Keep-Alive server started on port 8000")
    main()    
