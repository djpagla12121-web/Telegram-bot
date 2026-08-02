#!/usr/bin/env python3
import requests
import ssl
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
ssl._create_default_https_context = ssl._create_unverified_context
import time
import threading
import re
import json
import os
import uuid
import sys
from datetime import datetime
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

# ============================================================
# COLORFUL BUTTON SYSTEM (Style patch)
# ============================================================
_old_inline_dict = InlineKeyboardButton.to_dict
def _new_inline_dict(self):
    d = _old_inline_dict(self)
    if hasattr(self, 'style'):
        d['style'] = self.style
    if hasattr(self, 'custom_copy_text') and self.custom_copy_text:
        d['copy_text'] = {'text': str(self.custom_copy_text)}
        if 'callback_data' in d:
            del d['callback_data']
    return d
InlineKeyboardButton.to_dict = _new_inline_dict

_old_kb_dict = KeyboardButton.to_dict
def _new_kb_dict(self):
    d = _old_kb_dict(self)
    if hasattr(self, 'style'):
        d['style'] = self.style
    return d
KeyboardButton.to_dict = _new_kb_dict

def ibtn(text, callback_data=None, url=None, style=None, copy_text_str=None):
    kwargs = {'text': text}
    if copy_text_str:
        kwargs['callback_data'] = "fake_copy_btn"
    else:
        if callback_data: kwargs['callback_data'] = callback_data
        if url: kwargs['url'] = url
    b = InlineKeyboardButton(**kwargs)
    if style: b.style = style
    if copy_text_str: b.custom_copy_text = copy_text_str
    return b

def rbtn(text, style=None):
    b = KeyboardButton(text=text)
    if style: b.style = style
    return b
# ============================================================

# ==================== CONFIG ====================
TELEGRAM_TOKEN = "8708484164:AAEZrzgTHuS0YqCDBHIDqt_j3mBy1j_1GuQ"
ADMIN_ID = 7787612625

API_BASE_URL = "https://api.2oo9.cloud/MXS47FLFX0U/tnevs/@public/api"
API_KEY = "MX1RN9ZKIHY"

HEADERS = {
    "mauthapi": API_KEY,
    "Content-Type": "application/json"
}

# ==================== DATABASE ====================
USER_DB = "users.json"
ACTIVE_NUMBERS_DB = "active_numbers.json"

def init_databases():
    files = {
        USER_DB: [],
        ACTIVE_NUMBERS_DB: {}
    }
    for file, default in files.items():
        if not os.path.exists(file):
            with open(file, "w") as f:
                json.dump(default, f)

init_databases()

def get_all_users():
    with open(USER_DB, "r") as f:
        return json.load(f)

def add_user(user_id):
    with open(USER_DB, "r") as f:
        users = json.load(f)
    if user_id not in users:
        users.append(user_id)
        with open(USER_DB, "w") as f:
            json.dump(users, f)

def get_active_numbers():
    with open(ACTIVE_NUMBERS_DB, "r") as f:
        return json.load(f)

def save_active_numbers(numbers):
    with open(ACTIVE_NUMBERS_DB, "w") as f:
        json.dump(numbers, f)

def add_active_number(phone, chat_id, service, range_code):
    data = get_active_numbers()
    data[str(phone)] = {
        "chat_id": chat_id,
        "service": service,
        "range": range_code,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    save_active_numbers(data)

def remove_active_number(phone):
    data = get_active_numbers()
    if str(phone) in data:
        del data[str(phone)]
        save_active_numbers(data)

def extract_otp_from_text(text):
    clean_text = re.sub(r'[-\s]', '', text)
    patterns = [
        r'\b(\d{8})\b', r'\b(\d{7})\b', r'\b(\d{6})\b',
        r'\b(\d{5})\b', r'\b(\d{4})\b', r'\b(\d{3})\b',
        r'code[:\s]*(\d+)', r'OTP[:\s]*(\d+)', r'(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, clean_text, re.IGNORECASE)
        if match and len(match.group(1)) >= 3:
            return match.group(1)
    return "N/A"

def get_service_name_from_msg(msg):
    msg_lower = msg.lower()
    if 'facebook' in msg_lower: return "Facebook"
    elif 'whatsapp' in msg_lower: return "WhatsApp"
    elif 'instagram' in msg_lower: return "Instagram"
    return "Unknown"

def mask_number(phone):
    phone_str = str(phone)
    if len(phone_str) >= 10:
        return phone_str[:7] + "XXX" + phone_str[-2:]
    return phone_str

# ==================== API FUNCTIONS ====================
def voltx_get_live_services():
    url = f"{API_BASE_URL}/liveaccess"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15, verify=False)
        if res.status_code == 200:
            data = res.json()
            if data.get("meta", {}).get("code") == 200:
                services = data.get("data", {}).get("services", [])
                if services:
                    # শুধুমাত্র ফেসবুক ফিল্টার
                    facebook_only = [s for s in services if s.get("sid", "").lower() == "facebook"]
                    if facebook_only:
                        return facebook_only
    except Exception as e:
        print(f"Error loading live services: {e}")
    # কোন ব্যাকআপ রেঞ্জ নেই - খালি লিস্ট রিটার্ন
    return []

def voltx_get_ranges_for_service(service_name):
    services = voltx_get_live_services()
    for s in services:
        if s.get("sid", "").lower() == service_name.lower():
            ranges = s.get("ranges", [])
            if ranges: return ranges
    return []  # খালি লিস্ট রিটার্ন

def voltx_fetch_number(range_code):
    rid = range_code.replace("XXX", "").replace("X", "").strip()
    if not rid: 
        return None
    url = f"{API_BASE_URL}/getnum"
    payload = {"rid": rid}
    try:
        res = requests.post(url, json=payload, headers=HEADERS, timeout=30, verify=False)
        if res.status_code == 200:
            data = res.json()
            if data.get("meta", {}).get("code") == 200:
                number_data = data.get("data", {})
                full_number = number_data.get("full_number") or number_data.get("no_plus_number")
                if full_number:
                    return str(full_number).replace("+", "").strip()
    except Exception as e:
        print(f"Error fetching number: {e}")
    return None

def voltx_fetch_single_number(range_code):
    number = voltx_fetch_number(range_code)
    return [number] if number else []

def voltx_check_otp():
    url = f"{API_BASE_URL}/success-otp"
    results = []
    try:
        res = requests.get(url, headers=HEADERS, timeout=15, verify=False)
        if res.status_code == 200:
            data = res.json()
            if data.get("meta", {}).get("code") == 200:
                otps = data.get("data", {}).get("otps", [])
                active = get_active_numbers()
                for phone in active:
                    for otp_item in otps:
                        otp_number = otp_item.get("number", "").replace("+", "").strip()
                        if phone == otp_number:
                            message = otp_item.get("message", "")
                            if message:
                                otp_code = extract_otp_from_text(message)
                                service_name = get_service_name_from_msg(message)
                                if service_name == "Unknown":
                                    service_name = active[phone].get("service", "Unknown")
                                if otp_code != "N/A":
                                    results.append({
                                        "phone": phone, "message": message,
                                        "otp": otp_code, "service": service_name,
                                    })
                                    break
    except Exception as e:
        print(f"Error checking OTP: {e}")
    return results

# ==================== KEYBOARDS ====================
def get_main_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(rbtn("🎲 GET NUMBER", "primary"))
    markup.row(rbtn("🔙 Back Main Menu", "danger"))
    return markup

def get_service_keyboard():
    markup = InlineKeyboardMarkup(row_width=2)
    services = voltx_get_live_services()
    if services:
        for s in services:
            sid = s.get("sid", "Facebook")
            markup.add(ibtn(f"📘 {sid}", callback_data=f"service_{sid.lower()}", style="primary"))
    markup.row(ibtn("🔄 Refresh Services", callback_data="refresh_services", style="success"))
    markup.row(ibtn("🔙 Back Main Menu", callback_data="back_main_menu", style="danger"))
    return markup

COUNTRY_MAP = {
    "93": ("🇦🇫", "Afghanistan"), "355": ("🇦🇱", "Albania"), "213": ("🇩🇿", "Algeria"), 
    "880": ("🇧🇩", "Bangladesh"), "1": ("🇺🇸", "United States/Canada"), "44": ("🇬🇧", "United Kingdom"),
    "33": ("🇫🇷", "France"), "49": ("🇩🇪", "Germany"), "39": ("🇮🇹", "Italy"), "34": ("🇪🇸", "Spain"),
    "7": ("🇷🇺", "Russia/Kazakhstan"), "86": ("🇨🇳", "China"), "81": ("🇯🇵", "Japan"), "82": ("🇰🇷", "South Korea"),
    "91": ("🇮🇳", "India"), "61": ("🇦🇺", "Australia"), "55": ("🇧🇷", "Brazil"), "52": ("🇲🇽", "Mexico"),
    "351": ("🇵🇹", "Portugal"), "31": ("🇳🇱", "Netherlands"), "32": ("🇧🇪", "Belgium"), "41": ("🇨🇭", "Switzerland"),
    "46": ("🇸🇪", "Sweden"), "47": ("🇳🇴", "Norway"), "45": ("🇩🇰", "Denmark"), "358": ("🇫🇮", "Finland"),
    "30": ("🇬🇷", "Greece"), "90": ("🇹🇷", "Turkey"), "966": ("🇸🇦", "Saudi Arabia"), "971": ("🇦🇪", "United Arab Emirates"),
    "20": ("🇪🇬", "Egypt"), "27": ("🇿🇦", "South Africa"), "234": ("🇳🇬", "Nigeria"), "254": ("🇰🇪", "Kenya"),
    "60": ("🇲🇾", "Malaysia"), "62": ("🇮🇩", "Indonesia"), "63": ("🇵🇭", "Philippines"), "65": ("🇸🇬", "Singapore")
}

def get_country_info(range_code):
    digits = re.sub(r'[^0-9]', '', range_code)
    for length in (4, 3, 2, 1):
        prefix = digits[:length]
        if prefix in COUNTRY_MAP: return COUNTRY_MAP[prefix]
    return ("📱", "")

def get_range_keyboard(ranges, service):
    markup = InlineKeyboardMarkup(row_width=2)
    for r in ranges[:10]:
        flag, country = get_country_info(r)
        label = f"{flag} {r} {country}" if country else f"📱 {r}"
        markup.add(ibtn(label, callback_data=f"get_number_{service}_{r}", style="primary"))
    markup.row(ibtn("🔄 Refresh", callback_data=f"refresh_ranges_{service}", style="success"))
    markup.row(ibtn("🔙 Back to Services", callback_data="back_to_services", style="danger"))
    return markup

# ==================== NOTIFICATIONS ====================
def send_otp_notification(chat_id, phone, service, otp, message):
    dm_msg = f"✅ OTP RECEIVED!\n━━━━━━━━━━━━━━━━━━━━\n📱 Number: `{phone}`\n🎯 Service: {service}\n━━━━━━━━━━━━━━━━━━━━\n🔐 OTP Code: `{otp}`\n━━━━━━━━━━━━━━━━━━━━"
    
    otp_markup = InlineKeyboardMarkup(row_width=1)
    otp_markup.row(ibtn(f"📋 {otp} (OTP Copy)", copy_text_str=str(otp), style="success"))
    try:
        bot.send_message(chat_id, dm_msg, parse_mode="Markdown", reply_markup=otp_markup)
    except Exception as e: 
        print(f"Send error: {e}")

def send_number_received_notification(chat_id, numbers, service_name, range_code=None):
    for number in numbers:
        country_line = range_line = ""
        if range_code:
            flag, country_name = get_country_info(range_code)
            country_line = f"\n🌍 Country : {flag} {country_name}" if country_name else f"\n🌍 Country : {flag}"
            range_line = f"\n🌀 Range : `{range_code}`"

        markup = InlineKeyboardMarkup(row_width=1)
        markup.row(ibtn(f"📋 {number} (Tap to Copy)", copy_text_str=number, style="primary"))
        markup.row(ibtn("🔄 Change Number", callback_data=f"change_number_{service_name}", style="success"))
        markup.row(ibtn("🌍 Change Country", callback_data=f"back_to_ranges", style="primary"))

        msg = f"🎯 NEW NUMBER RECEIVED!\n━━━━━━━━━━━━━━━━━━━━\n📱 Number: `{number}`\n🎯 Service: {service_name}{country_line}{range_line}\n━━━━━━━━━━━━━━━━━━━━\n💡 OTP will appear here automatically!\n\n👆 নাম্বার বাটনে চাপ দিলে কপি হবে!"
        bot.send_message(chat_id, msg, parse_mode="Markdown", reply_markup=markup)

# ==================== BOT ENGINE & STATE ====================
bot = telebot.TeleBot(TELEGRAM_TOKEN)
user_service = {}
user_last_range = {}

@bot.message_handler(commands=['start'])
def start_cmd(message):
    add_user(message.chat.id)
    bot.send_message(
        message.chat.id,
        f"✨ Welcome {message.from_user.first_name}! ✨\n\n"
        f"🤖 <b>Facebook OTP System</b>\n\n"
        f"📌 <b>কিভাবে ব্যবহার করবেন:</b>\n"
        f"1️⃣ '🎲 GET NUMBER' বাটনে চাপ দিন।\n"
        f"2️⃣ সেবা সিলেক্ট করুন (শুধু Facebook)।\n"
        f"3️⃣ রেঞ্জ সিলেক্ট করুন।\n"
        f"4️⃣ OTP আসার জন্য অপেক্ষা করুন।",
        parse_mode="HTML",
        reply_markup=get_main_keyboard()
    )

# ==================== CALLBACK CODES ====================
@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    data = call.data

    if data == "back_main_menu":
        bot.answer_callback_query(call.id)
        try: bot.delete_message(chat_id, msg_id)
        except: pass
        bot.send_message(chat_id, "🏠 Main Menu", reply_markup=get_main_keyboard())
        return
    
    if data == "back_to_services":
        bot.edit_message_text("🔍 Select Service:", chat_id, msg_id, reply_markup=get_service_keyboard())
        bot.answer_callback_query(call.id)
        return
    
    if data == "back_to_ranges":
        service_name = user_service.get(chat_id, "facebook")
        ranges = voltx_get_ranges_for_service(service_name)
        bot.answer_callback_query(call.id)
        try: bot.delete_message(chat_id, msg_id)
        except: pass
        if ranges:
            bot.send_message(chat_id, f"🔥 Live Ranges for {service_name.capitalize()}:", reply_markup=get_range_keyboard(ranges, service_name))
        else:
            bot.send_message(chat_id, "❌ No live ranges available!", reply_markup=get_service_keyboard())
        return
    
    if data == "refresh_services":
        bot.edit_message_text("🔍 Select Service:", chat_id, msg_id, reply_markup=get_service_keyboard())
        bot.answer_callback_query(call.id)
        return
    
    if data.startswith("refresh_ranges_"):
        service_name = data.replace("refresh_ranges_", "")
        ranges = voltx_get_ranges_for_service(service_name)
        if ranges:
            bot.edit_message_text(f"🔥 Live Ranges for {service_name.capitalize()} (Refreshed):", chat_id, msg_id, reply_markup=get_range_keyboard(ranges, service_name))
        else:
            bot.edit_message_text("❌ No live ranges available!", chat_id, msg_id, reply_markup=get_service_keyboard())
        bot.answer_callback_query(call.id)
        return
    
    if data.startswith("service_"):
        service_name = data.replace("service_", "")
        user_service[chat_id] = service_name
        ranges = voltx_get_ranges_for_service(service_name)
        if ranges:
            bot.edit_message_text(f"🔥 Live Ranges for {service_name.capitalize()}:", chat_id, msg_id, reply_markup=get_range_keyboard(ranges, service_name))
        else:
            bot.edit_message_text(f"❌ No live ranges available!", chat_id, msg_id, reply_markup=get_service_keyboard())
        bot.answer_callback_query(call.id)
        return
    
    if data.startswith("get_number_"):
        parts = data.split("_")
        service_name = parts[2]
        range_code = parts[3]
        user_last_range[chat_id] = range_code
        user_service[chat_id] = service_name
        
        bot.edit_message_text(f"⏳ Requesting number from `{range_code}`...\n\nPlease wait...", chat_id, msg_id, parse_mode="Markdown")
        numbers_found = voltx_fetch_single_number(range_code)
        if numbers_found:
            for number in numbers_found:
                add_active_number(number, chat_id, service_name.capitalize(), range_code)
            bot.delete_message(chat_id, msg_id)
            send_number_received_notification(chat_id, numbers_found, service_name.capitalize(), range_code)
        else:
            bot.edit_message_text(f"❌ No numbers available from `{range_code}`!\n\nPlease try another range.", chat_id, msg_id, parse_mode="Markdown", reply_markup=get_range_keyboard(voltx_get_ranges_for_service(service_name), service_name))
        bot.answer_callback_query(call.id)
        return
    
    if data.startswith("change_number_"):
        service_name = data.replace("change_number_", "")
        range_code = user_last_range.get(chat_id)
        if not range_code:
            bot.answer_callback_query(call.id, "Select range first!", show_alert=True)
            return
        bot.delete_message(chat_id, msg_id)
        loading_msg = bot.send_message(chat_id, f"⏳ Requesting new number from `{range_code}`...\n\nPlease wait...", parse_mode="Markdown")
        numbers_found = voltx_fetch_single_number(range_code)
        bot.delete_message(chat_id, loading_msg.message_id)
        if numbers_found:
            for number in numbers_found:
                add_active_number(number, chat_id, service_name, range_code)
            send_number_received_notification(chat_id, numbers_found, service_name, range_code)
        else:
            bot.send_message(chat_id, f"❌ No numbers available from `{range_code}`!\n\nPlease try another range.", parse_mode="Markdown", reply_markup=get_service_keyboard())
        bot.answer_callback_query(call.id)
        return

# ==================== CONTROLLER & TEXT CODES ====================
@bot.message_handler(func=lambda m: True)
def handle_text_messages(message):
    chat_id = message.chat.id
    text = message.text.strip()

    if text == "🔙 Back Main Menu":
        bot.send_message(chat_id, "🏠 Main Menu", reply_markup=get_main_keyboard())
        return

    if text == "🎲 GET NUMBER":
        bot.send_message(chat_id, "🔍 Select Service:", reply_markup=get_service_keyboard())
        return

    bot.send_message(chat_id, "ℹ️ Please use the buttons to get started!", reply_markup=get_main_keyboard())

# ==================== OTP MONITOR LOOP ====================
sent_otps = set()

def otp_monitor():
    global sent_otps
    print("🔄 OTP Monitor Loop Active")
    while True:
        try:
            otps = voltx_check_otp()
            for otp_data in otps:
                phone = otp_data["phone"]
                unique_key = f"{phone}_{otp_data['otp']}"
                if unique_key not in sent_otps:
                    sent_otps.add(unique_key)
                    active = get_active_numbers()
                    if str(phone) in active:
                        chat_id = active[str(phone)]["chat_id"]
                        send_otp_notification(chat_id, phone, otp_data["service"], otp_data["otp"], otp_data["message"])
                        remove_active_number(phone)
            if len(sent_otps) > 2000:
                sent_otps.clear()
        except Exception as e:
            print(f"Monitor Error: {e}")
        time.sleep(5)

# ==================== MAIN CORE ====================
if __name__ == "__main__":
    print("=" * 60)
    print("🤖 FACEBOOK OTP SYSTEM - ONLY NUMBER & OTP")
    print("=" * 60)
    
    threading.Thread(target=otp_monitor, daemon=True).start()
    
    print("✅ System Started Successfully!")
    bot.infinity_polling(timeout=60)
