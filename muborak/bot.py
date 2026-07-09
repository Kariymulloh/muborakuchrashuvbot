import os
import re
import threading
import telebot
from telebot import types
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from flask import Flask, request, abort
import database as db
from config import BOT_TOKEN, SUPER_ADMIN_ID, GROUP_LINK

# ── Flask & Bot setup ───────────────────────────────────────────────────────────
app = Flask(__name__)
bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

# Initialize database tables on cold start
try:
    db.init_db(SUPER_ADMIN_ID)
except Exception as e:
    print(f"DB init error: {e}")

# In-memory admin states (per instance; acceptable for serverless)
admin_states = {}

# ── Keyboards ────────────────────────────────────────────────────────────────────

def get_admin_menu_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(
        InlineKeyboardButton("📊 Excel yuklab olish", callback_data="admin_excel"),
        InlineKeyboardButton("📢 Kanallarni boshqarish", callback_data="admin_channels"),
        InlineKeyboardButton("👥 Adminlarni boshqarish", callback_data="admin_admins"),
        InlineKeyboardButton("✉️ Xabar yuborish", callback_data="admin_broadcast"),
    )
    return markup


def get_channels_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    for chan in db.get_channels():
        label = chan['title'] or chan['chat_id']
        markup.add(InlineKeyboardButton(f"🔗 {label}", url=chan['invite_link']))
    markup.add(
        InlineKeyboardButton("➕ Yangi kanal qo'shish", callback_data="admin_add_channel"),
        InlineKeyboardButton("❌ Kanalni o'chirish", callback_data="admin_delete_channel_list"),
        InlineKeyboardButton("🔙 Orqaga", callback_data="admin_menu"),
    )
    return markup


def get_delete_channels_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    for chan in db.get_channels():
        label = chan['title'] or chan['chat_id']
        markup.add(InlineKeyboardButton(f"❌ {label}", callback_data=f"delete_chan:{chan['chat_id']}"))
    markup.add(InlineKeyboardButton("🔙 Orqaga", callback_data="admin_channels"))
    return markup


def get_admins_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    for adm in db.get_admins():
        role = "Asosiy Admin" if int(adm['telegram_id']) == SUPER_ADMIN_ID else "Admin"
        markup.add(InlineKeyboardButton(f"👤 {adm['telegram_id']} ({role})", callback_data="noop"))
    markup.add(
        InlineKeyboardButton("➕ Yangi admin qo'shish", callback_data="admin_add_admin"),
        InlineKeyboardButton("❌ Adminni o'chirish", callback_data="admin_delete_admin_list"),
        InlineKeyboardButton("🔙 Orqaga", callback_data="admin_menu"),
    )
    return markup


def get_delete_admins_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    for adm in db.get_admins():
        if int(adm['telegram_id']) == SUPER_ADMIN_ID:
            continue
        markup.add(InlineKeyboardButton(f"❌ {adm['telegram_id']}", callback_data=f"delete_adm:{adm['telegram_id']}"))
    markup.add(InlineKeyboardButton("🔙 Orqaga", callback_data="admin_admins"))
    return markup


def get_cancel_keyboard(back="admin_menu"):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("❌ Bekor qilish", callback_data=back))
    return markup

# ── Excel helper ─────────────────────────────────────────────────────────────────

def generate_excel_file():
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill

    users = db.get_registered_users()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ro'yxatdan o'tganlar"

    headers = ["Telegram ID", "Username", "Ism Familya", "Telefon Raqami", "Sana"]
    ws.append(headers)

    hdr_font  = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    hdr_fill  = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    hdr_align = Alignment(horizontal="center", vertical="center")
    for col_num, _ in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font  = hdr_font
        cell.fill  = hdr_fill
        cell.alignment = hdr_align

    for u in users:
        uname = f"@{u['username']}" if u['username'] else "Mavjud emas"
        ws.append([u['telegram_id'], uname, u['full_name'] or "", u['phone_number'] or "", u['created_at']])

    for col in ws.columns:
        letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[letter].width = max((len(str(c.value or '')) for c in col), default=10) + 4

    path = "/tmp/users_list.xlsx"
    wb.save(path)
    return path

# ── Broadcast ─────────────────────────────────────────────────────────────────────

def run_broadcast(admin_id, message_id):
    def _broadcast():
        users = db.get_all_users()
        ok = fail = 0
        try:
            prog = bot.send_message(admin_id, "Xabar tarqatish boshlandi... 🚀")
        except Exception:
            prog = None

        for idx, uid in enumerate(users):
            try:
                bot.copy_message(uid, admin_id, message_id)
                ok += 1
            except Exception:
                fail += 1
            if prog and (idx + 1) % 50 == 0:
                try:
                    bot.edit_message_text(
                        f"Yuborilmoqda... {idx+1}/{len(users)}\n✅ {ok}  ❌ {fail}",
                        admin_id, prog.message_id
                    )
                except Exception:
                    pass

        result = f"✅ Tarqatish yakunlandi!\n\nMuvaffaqiyatli: {ok}\nMuvaffaqiyatsiz: {fail}"
        try:
            bot.edit_message_text(result, admin_id, prog.message_id) if prog else bot.send_message(admin_id, result)
        except Exception:
            bot.send_message(admin_id, result)

    threading.Thread(target=_broadcast, daemon=True).start()

# ── Subscription check ─────────────────────────────────────────────────────────────

def get_unsubscribed(user_id):
    unsubbed = []
    for chan in db.get_channels():
        try:
            m = bot.get_chat_member(chan['chat_id'], user_id)
            if m.status not in ('member', 'administrator', 'creator'):
                unsubbed.append(chan)
        except Exception:
            unsubbed.append(chan)
    return unsubbed


def show_subscription_prompt(chat_id, user_id):
    unsubbed = get_unsubscribed(user_id)
    if not unsubbed:
        return False
    markup = InlineKeyboardMarkup(row_width=1)
    for i, chan in enumerate(unsubbed, 1):
        label = chan['title'] or f"{i}-kanal"
        markup.add(InlineKeyboardButton(f"📢 A'zo bo'lish: {label}", url=chan['invite_link']))
    markup.add(InlineKeyboardButton("✅ Obunani tekshirish", callback_data="check_subscription"))
    bot.send_message(
        chat_id,
        "📌 Botdan foydalanish uchun quyidagi kanallarga a'zo bo'ling, so'ng <b>Obunani tekshirish</b> tugmasini bosing:",
        reply_markup=markup,
        parse_mode="HTML"
    )
    return True


def proceed_after_subscription(user_id, chat_id):
    user = db.get_user(user_id)
    if not user:
        return

    if user['step'] == 'registered':
        bot.send_message(
            chat_id,
            f"Siz allaqachon ro'yxatdan o'tgansiz! 🎉\n\n🔗 Yopiq guruh havolasi:\n{GROUP_LINK}",
            reply_markup=types.ReplyKeyboardRemove()
        )
    elif user['step'] in ('start',):
        db.update_user_step(user_id, 'awaiting_name')
        bot.send_message(
            chat_id,
            "✅ Obuna tasdiqlandi!\n\nIltimos, ism va familiyangizni kiriting:\n<i>Masalan: Eshmatov Toshmat</i>",
            reply_markup=types.ReplyKeyboardRemove(),
            parse_mode="HTML"
        )
    elif user['step'] == 'awaiting_name':
        bot.send_message(chat_id, "✏️ Iltimos, ism va familiyangizni kiriting:")
    elif user['step'] == 'awaiting_phone':
        _ask_phone(chat_id)


def _ask_phone(chat_id):
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    markup.add(KeyboardButton("📱 Telefon raqamni ulashish", request_contact=True))
    bot.send_message(
        chat_id,
        "📱 Telefon raqamingizni yuboring.\nPastdagi tugmani bosing yoki qo'lda kiriting (+998xxxxxxxxx):",
        reply_markup=markup
    )

# ── Bot handlers ───────────────────────────────────────────────────────────────────

@bot.message_handler(commands=['start'])
def cmd_start(msg):
    uid  = msg.from_user.id
    uname = msg.from_user.username
    chat  = msg.chat.id
    admin_states.pop(uid, None)
    db.add_user(uid, uname)

    channels = db.get_channels()
    if channels and show_subscription_prompt(chat, uid):
        return
    proceed_after_subscription(uid, chat)


@bot.message_handler(commands=['admin'])
def cmd_admin(msg):
    uid = msg.from_user.id
    if not db.is_admin(uid):
        bot.send_message(msg.chat.id, "❌ Siz admin emassiz!")
        return
    admin_states.pop(uid, None)
    bot.send_message(msg.chat.id, "🔧 Admin panelga xush kelibsiz!", reply_markup=get_admin_menu_keyboard())


@bot.callback_query_handler(func=lambda c: True)
def on_callback(call):
    uid  = call.from_user.id
    chat = call.message.chat.id
    mid  = call.message.message_id

    # ── Subscription check ──
    if call.data == "check_subscription":
        unsubbed = get_unsubscribed(uid)
        if unsubbed:
            bot.answer_callback_query(call.id, "❌ Siz hali barcha kanallarga a'zo bo'lmadingiz!", show_alert=True)
            return
        bot.answer_callback_query(call.id, "✅ Obunangiz tasdiqlandi!")
        try:
            bot.delete_message(chat, mid)
        except Exception:
            pass
        proceed_after_subscription(uid, chat)
        return

    # ── Admin-only callbacks ──
    if not db.is_admin(uid):
        bot.answer_callback_query(call.id, "❌ Ruxsat yo'q!", show_alert=True)
        return

    if call.data == "noop":
        bot.answer_callback_query(call.id)

    elif call.data == "admin_menu":
        admin_states.pop(uid, None)
        bot.edit_message_text("🔧 Asosiy menyu:", chat, mid, reply_markup=get_admin_menu_keyboard())

    elif call.data == "admin_excel":
        bot.answer_callback_query(call.id, "⏳ Tayyorlanmoqda...")
        try:
            path = generate_excel_file()
            with open(path, 'rb') as f:
                bot.send_document(chat, f, caption="📊 Barcha a'zolar ro'yxati")
        except Exception as e:
            bot.send_message(chat, f"Xatolik: {e}")

    elif call.data == "admin_channels":
        admin_states.pop(uid, None)
        bot.edit_message_text("📢 Kanallar ro'yxati:", chat, mid, reply_markup=get_channels_keyboard())

    elif call.data == "admin_add_channel":
        admin_states[uid] = 'awaiting_channel_info'
        bot.edit_message_text(
            "➕ Yangi kanal ma'lumotlarini quyidagi formatda yuboring:\n\n"
            "<code>@username | https://t.me/invite_link</code>\n"
            "yoki\n"
            "<code>-100123456789 | https://t.me/invite_link</code>",
            chat, mid, parse_mode="HTML", reply_markup=get_cancel_keyboard("admin_channels")
        )

    elif call.data == "admin_delete_channel_list":
        bot.edit_message_text("❌ O'chirmoqchi bo'lgan kanallingizni tanlang:", chat, mid,
                              reply_markup=get_delete_channels_keyboard())

    elif call.data.startswith("delete_chan:"):
        cid = call.data.split(":", 1)[1]
        db.delete_channel(cid)
        bot.answer_callback_query(call.id, "✅ Kanal o'chirildi")
        bot.edit_message_text("❌ O'chirmoqchi bo'lgan kanalingizni tanlang:", chat, mid,
                              reply_markup=get_delete_channels_keyboard())

    elif call.data == "admin_admins":
        admin_states.pop(uid, None)
        bot.edit_message_text("👥 Adminlar ro'yxati:", chat, mid, reply_markup=get_admins_keyboard())

    elif call.data == "admin_add_admin":
        admin_states[uid] = 'awaiting_admin_id'
        bot.edit_message_text("➕ Yangi admin Telegram ID raqamini yuboring:", chat, mid,
                              reply_markup=get_cancel_keyboard("admin_admins"))

    elif call.data == "admin_delete_admin_list":
        bot.edit_message_text("❌ O'chirmoqchi bo'lgan adminni tanlang:", chat, mid,
                              reply_markup=get_delete_admins_keyboard())

    elif call.data.startswith("delete_adm:"):
        aid = int(call.data.split(":", 1)[1])
        db.delete_admin(aid)
        bot.answer_callback_query(call.id, "✅ Admin o'chirildi")
        bot.edit_message_text("❌ O'chirmoqchi bo'lgan adminni tanlang:", chat, mid,
                              reply_markup=get_delete_admins_keyboard())

    elif call.data == "admin_broadcast":
        admin_states[uid] = 'awaiting_broadcast_msg'
        bot.edit_message_text(
            "✉️ Barcha foydalanuvchilarga yuboriladigan xabarni yuboring\n"
            "(Matn, rasm, video yoki boshqa kontent):",
            chat, mid, reply_markup=get_cancel_keyboard()
        )


@bot.message_handler(content_types=['contact'])
def on_contact(msg):
    uid = msg.from_user.id
    user = db.get_user(uid)
    if user and user['step'] == 'awaiting_phone':
        phone = msg.contact.phone_number
        db.update_user_phone(uid, phone)
        db.update_user_step(uid, 'registered')
        bot.send_message(
            msg.chat.id,
            f"🎉 Muvaffaqiyatli ro'yxatdan o'tdingiz!\n\n🔗 Yopiq guruhga qo'shilish uchun:\n{GROUP_LINK}",
            reply_markup=types.ReplyKeyboardRemove()
        )
    else:
        show_subscription_prompt(msg.chat.id, uid) or proceed_after_subscription(uid, msg.chat.id)


@bot.message_handler(content_types=['text', 'audio', 'document', 'photo', 'sticker',
                                     'video', 'video_note', 'voice', 'location'])
def on_message(msg):
    uid   = msg.from_user.id
    uname = msg.from_user.username
    chat  = msg.chat.id

    # ── Admin state handling ──
    if db.is_admin(uid) and admin_states.get(uid):
        state = admin_states[uid]

        if state == 'awaiting_broadcast_msg':
            admin_states.pop(uid, None)
            run_broadcast(uid, msg.message_id)
            return

        if msg.content_type == 'text':
            text = msg.text.strip()

            if state == 'awaiting_channel_info':
                parts = [p.strip() for p in text.split('|')]
                if len(parts) >= 2:
                    cid, link = parts[0], parts[1]
                    title = cid
                    try:
                        title = bot.get_chat(cid).title or cid
                    except Exception:
                        pass
                    db.add_channel(cid, link, title)
                    admin_states.pop(uid, None)
                    note = ""
                    try:
                        bot.get_chat(cid)
                    except Exception:
                        note = "\n\n⚠️ Bot ushbu kanalda admin emas! Obunani tekshirish ishlamaydi."
                    bot.send_message(chat, f"✅ Kanal qo'shildi: {title}{note}",
                                     reply_markup=get_channels_keyboard())
                else:
                    bot.send_message(chat,
                        "❌ Format noto'g'ri. Iltimos quyidagicha yuboring:\n"
                        "<code>@username | https://t.me/invite_link</code>",
                        parse_mode="HTML", reply_markup=get_cancel_keyboard("admin_channels"))
                return

            if state == 'awaiting_admin_id':
                try:
                    new_id = int(text)
                    db.add_admin(new_id)
                    admin_states.pop(uid, None)
                    bot.send_message(chat, f"✅ Yangi admin qo'shildi! ID: {new_id}",
                                     reply_markup=get_admins_keyboard())
                except ValueError:
                    bot.send_message(chat, "❌ ID faqat raqam bo'lishi kerak. Qaytadan yuboring:",
                                     reply_markup=get_cancel_keyboard("admin_admins"))
                return

    # ── Regular user flow ──
    db.add_user(uid, uname)
    channels = db.get_channels()
    if channels and show_subscription_prompt(chat, uid):
        return

    user = db.get_user(uid)
    if not user:
        return

    if user['step'] == 'awaiting_name':
        if msg.content_type == 'text':
            db.update_user_name(uid, msg.text.strip())
            db.update_user_step(uid, 'awaiting_phone')
            _ask_phone(chat)
        else:
            bot.send_message(chat, "✏️ Iltimos, ism familiyangizni matn shaklida kiriting:")

    elif user['step'] == 'awaiting_phone':
        if msg.content_type == 'text':
            phone = msg.text.strip()
            if len(re.sub(r'\D', '', phone)) >= 7:
                db.update_user_phone(uid, phone)
                db.update_user_step(uid, 'registered')
                bot.send_message(
                    chat,
                    f"🎉 Muvaffaqiyatli ro'yxatdan o'tdingiz!\n\n🔗 Yopiq guruhga qo'shilish uchun:\n{GROUP_LINK}",
                    reply_markup=types.ReplyKeyboardRemove()
                )
            else:
                _ask_phone(chat)
        else:
            _ask_phone(chat)

    elif user['step'] == 'registered':
        bot.send_message(chat,
            f"Siz allaqachon ro'yxatdan o'tgansiz! 🎉\n\n🔗 Yopiq guruh havolasi:\n{GROUP_LINK}")
    else:
        proceed_after_subscription(uid, chat)


# ── Flask routes ─────────────────────────────────────────────────────────────────

@app.route(f"/{BOT_TOKEN}", methods=["POST"])
def webhook():
    if request.headers.get("content-type") == "application/json":
        update = telebot.types.Update.de_json(request.get_data(as_text=True))
        bot.process_new_updates([update])
        return "ok", 200
    abort(403)


@app.route("/set_webhook")
def set_webhook():
    webhook_url = request.host_url.rstrip("/") + f"/{BOT_TOKEN}"
    bot.remove_webhook()
    result = bot.set_webhook(url=webhook_url)
    return f"Webhook {'sozlandi' if result else 'sozlanmadi'}: {webhook_url}"


@app.route("/")
def index():
    return "Bot ishlayapti! ✅"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
