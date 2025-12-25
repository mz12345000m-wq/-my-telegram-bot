import logging
import yt_dlp
import os
import json
import asyncio
import uuid
import time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters, CommandHandler, CallbackQueryHandler

# إعداد التسجيل
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TOKEN = '7762740146:AAGcBFRKsqfQ9Ch0EXrx5uu6ehFpJduNMB0'
OWNER_ID = 5510275435
DB_FILE = '/home/ubuntu/bot_master_db.json'
DOWNLOAD_DIR = '/home/ubuntu/downloads'

if not os.path.exists(DOWNLOAD_DIR): os.makedirs(DOWNLOAD_DIR)

# إدارة قاعدة البيانات
def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f: return json.load(f)
        except: pass
    return {
        "users": {}, # {id: {name, username, banned, credits, last_reset, is_unlimited}}
        "settings": {
            "is_active": True,
            "welcome_msg": "🚀 بوت تحميل فيديوهات تيك توك وسناب شات\n\nأرسل لي رابط فيديو أو رابط حساب وسأقوم بتحميل الفيديو وإرساله لك مباشرة!\n📱 TikTok | 👻 Snapchat",
            "links": [] # [{name, url}]
        },
        "logs": [],
        "stats": {"total_downloads": 0, "total_users": 0}
    }

def save_db(data):
    with open(DB_FILE, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=4)

db = load_db()

# وظيفة التحقق من الرصيد
def check_user_credits(uid):
    if int(uid) == OWNER_ID: return True, 0
    user = db["users"].get(uid)
    if not user: return True, 0
    if user.get("is_unlimited"): return True, 0
    
    now = time.time()
    last_reset = user.get("last_reset", 0)
    if now - last_reset > 10 * 3600:
        user["credits"] = 10
        user["last_reset"] = now
        save_db(db)
        return True, 10
    
    if user["credits"] <= 0:
        wait_time = int((last_reset + 10 * 3600) - now)
        return False, f"{wait_time // 3600} ساعة و {(wait_time % 3600) // 60} دقيقة"
    
    return True, user["credits"]

async def get_admin_keyboard():
    status = "✅ البوت: مفعل" if db["settings"]["is_active"] else "❌ البوت: معطل"
    keyboard = [
        [InlineKeyboardButton(status, callback_data="m_toggle")],
        [InlineKeyboardButton("📝 رسالة الترحيب", callback_data="m_welcome"),
         InlineKeyboardButton("🔗 إدارة الروابط", callback_data="m_links_mgr")],
        [InlineKeyboardButton("📢 إعلان جماعي", callback_data="m_broadcast"),
         InlineKeyboardButton("👥 المستخدمين", callback_data="m_users_list")],
        [InlineKeyboardButton("🚫 الحظر", callback_data="m_ban_mgr"),
         InlineKeyboardButton("📜 السجل", callback_data="m_view_logs")],
        [InlineKeyboardButton("📊 الإحصائيات", callback_data="m_stats_view"),
         InlineKeyboardButton("💎 اشتراك لامحدود", callback_data="m_unlimited_mgr")]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = str(user.id)
    
    if uid not in db["users"]:
        db["users"][uid] = {"name": user.first_name, "username": user.username or "N/A", "banned": False, "credits": 10, "last_reset": time.time(), "is_unlimited": False}
        db["stats"]["total_users"] = len(db["users"])
        save_db(db)
    
    if user.id == OWNER_ID:
        await update.message.reply_text(f"👑 **لوحة تحكم المالك**", reply_markup=await get_admin_keyboard(), parse_mode='Markdown')
    
    if db["users"][uid]["banned"]:
        await update.message.reply_text("🚫 أنت محظور.")
        return

    if not db["settings"]["is_active"] and user.id != OWNER_ID:
        await update.message.reply_text("⚠️ البوت في صيانة حالياً.")
        return

    kb = [[InlineKeyboardButton(l["name"], url=l["url"])] for l in db["settings"]["links"]]
    await update.message.reply_text(db["settings"]["welcome_msg"], reply_markup=InlineKeyboardMarkup(kb) if kb else None, parse_mode='Markdown')

async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != OWNER_ID: return
    await query.answer()
    data = query.data

    if data == "m_toggle":
        db["settings"]["is_active"] = not db["settings"]["is_active"]
        save_db(db)
        await query.edit_message_reply_markup(reply_markup=await get_admin_keyboard())
    
    elif data == "m_welcome":
        context.user_data["m_state"] = "WAIT_WELCOME"
        await query.message.reply_text("📝 أرسل رسالة الترحيب الجديدة:")

    elif data == "m_links_mgr":
        kb = [[InlineKeyboardButton(f"❌ حذف: {l['name']}", callback_data=f"m_del_link|{i}")] for i, l in enumerate(db["settings"]["links"])]
        kb.append([InlineKeyboardButton("➕ إضافة رابط جديد", callback_data="m_add_link")])
        kb.append([InlineKeyboardButton("🔙 عودة", callback_data="m_back")])
        await query.edit_message_text("🔗 **إدارة الروابط:**", reply_markup=InlineKeyboardMarkup(kb), parse_mode='Markdown')

    elif data == "m_add_link":
        context.user_data["m_state"] = "WAIT_LINK_NAME"
        await query.message.reply_text("📝 أرسل اسم الرابط (مثلاً: قناة الاشتراك):")

    elif data.startswith("m_del_link|"):
        idx = int(data.split("|")[1])
        db["settings"]["links"].pop(idx)
        save_db(db)
        await query.edit_message_text("✅ تم حذف الرابط.")

    elif data == "m_users_list":
        text = f"👥 **إجمالي المستخدمين:** {len(db['users'])}\n\n"
        for i, (id, u) in enumerate(db["users"].items()):
            if i > 40: break
            text += f"• {u['name']} (`{id}`) - {'💎' if u.get('is_unlimited') else '🆓'}\n"
        await query.message.reply_text(text, parse_mode='Markdown')

    elif data == "m_view_logs":
        logs = "\n".join(db["logs"][-15:]) or "لا توجد سجلات."
        await query.message.reply_text(f"📜 **آخر السجلات:**\n\n{logs}", parse_mode='Markdown')

    elif data == "m_stats_view":
        text = f"📊 **الإحصائيات:**\n\n👥 المستخدمين: {len(db['users'])}\n📥 التحميلات: {db['stats']['total_downloads']}\n⚙️ الحالة: {'مفعل' if db['settings']['is_active'] else 'معطل'}"
        await query.message.reply_text(text, parse_mode='Markdown')

    elif data == "m_broadcast":
        context.user_data["m_state"] = "WAIT_BROADCAST"
        await query.message.reply_text("📢 أرسل الإعلان (نص أو صورة):")

    elif data == "m_ban_mgr":
        context.user_data["m_state"] = "WAIT_BAN"
        await query.message.reply_text("🚫 أرسل معرف (ID) المستخدم للحظر/إلغاء الحظر:")

    elif data == "m_unlimited_mgr":
        context.user_data["m_state"] = "WAIT_UNLIMITED"
        await query.message.reply_text("💎 أرسل معرف (ID) المستخدم لمنحه اشتراك لامحدود:")

    elif data == "m_back":
        await query.edit_message_text("👑 **لوحة تحكم المالك**", reply_markup=await get_admin_keyboard(), parse_mode='Markdown')

async def handle_all_inputs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = str(user.id)
    state = context.user_data.get("m_state")

    if user.id == OWNER_ID and state:
        if state == "WAIT_WELCOME":
            db["settings"]["welcome_msg"] = update.message.text
            save_db(db)
            await update.message.reply_text("✅ تم التحديث.")
        elif state == "WAIT_LINK_NAME":
            context.user_data["new_link_name"] = update.message.text
            context.user_data["m_state"] = "WAIT_LINK_URL"
            await update.message.reply_text("🔗 الآن أرسل الرابط (URL):")
            return
        elif state == "WAIT_LINK_URL":
            db["settings"]["links"].append({"name": context.user_data["new_link_name"], "url": update.message.text})
            save_db(db)
            await update.message.reply_text("✅ تم إضافة الرابط.")
        elif state == "WAIT_BROADCAST":
            for tid in db["users"]:
                try:
                    if update.message.photo: await context.bot.send_photo(chat_id=tid, photo=update.message.photo[-1].file_id, caption=update.message.caption)
                    else: await context.bot.send_message(chat_id=tid, text=update.message.text)
                except: pass
            await update.message.reply_text("✅ تم الإرسال.")
        elif state == "WAIT_BAN":
            tid = update.message.text
            if tid in db["users"]:
                db["users"][tid]["banned"] = not db["users"][tid]["banned"]
                save_db(db)
                await update.message.reply_text(f"✅ تم تغيير حالة الحظر لـ `{tid}`")
            else: await update.message.reply_text("❌ غير موجود.")
        elif state == "WAIT_UNLIMITED":
            tid = update.message.text
            if tid in db["users"]:
                db["users"][tid]["is_unlimited"] = True
                save_db(db)
                await update.message.reply_text(f"✅ تم منح اشتراك لامحدود لـ `{tid}`")
            else: await update.message.reply_text("❌ غير موجود.")
        
        context.user_data.clear()
        return

    # معالجة الروابط للمستخدمين
    url = update.message.text
    if url and ("tiktok.com" in url or "snapchat.com" in url):
        can_use, res = check_user_credits(uid)
        if not can_use:
            await update.message.reply_text(f"⚠️ تجاوزت الرصيد. انتظر {res}.")
            return
        
        db["logs"].append(f"{uid}: {url[:20]}")
        db["stats"]["total_downloads"] += 1
        save_db(db)
        
        # أزرار المنصات
        if "snapchat.com" in url:
            kb = [[InlineKeyboardButton("📽 الاستوريات", callback_data=f"s_st|{url}")],
                  [InlineKeyboardButton("ℹ️ معلومات", callback_data=f"s_in|{url}"), InlineKeyboardButton("🔒 النوع", callback_data=f"s_ty|{url}")]]
            await update.message.reply_text("👻 **سناب شات:**", reply_markup=InlineKeyboardMarkup(kb), parse_mode='Markdown')
        elif "tiktok.com" in url:
            kb = [[InlineKeyboardButton("📥 تحميل", callback_data=f"t_dl|{url}")],
                  [InlineKeyboardButton("ℹ️ معلومات", callback_data=f"t_in|{url}"), InlineKeyboardButton("🌍 الموقع", callback_data=f"t_lo|{url}")]]
            await update.message.reply_text("📱 **تيك توك:**", reply_markup=InlineKeyboardMarkup(kb), parse_mode='Markdown')

async def platform_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = str(query.from_user.id)
    data = query.data
    await query.answer()

    if data.startswith(("s_", "t_")):
        if int(uid) != OWNER_ID and not db["users"][uid].get("is_unlimited"):
            db["users"][uid]["credits"] -= 1
            save_db(db)
        
        action, url = data.split("|")
        status = await query.message.reply_text("⏳ جاري العمل...")
        try:
            with yt_dlp.YoutubeDL({'quiet': True, 'extract_flat': True}) as ydl:
                info = ydl.extract_info(url, download=False)
                if action == "s_st":
                    entries = info.get('entries', [info])
                    for e in entries[:20]:
                        if e.get('url'): await query.message.reply_text(f"🔗 {e['url']}")
                elif action == "t_dl":
                    await status.edit_text("📥 تحميل...")
                    with yt_dlp.YoutubeDL({'format': 'best', 'outtmpl': f'{DOWNLOAD_DIR}/%(id)s.%(ext)s', 'quiet': True}) as ydl_dl:
                        di = ydl_dl.extract_info(url, download=True)
                        vp = ydl_dl.prepare_filename(di)
                        await query.message.reply_video(video=open(vp, 'rb'), caption=f"👤 {di.get('uploader')}")
                        os.remove(vp)
                else:
                    await query.message.reply_text(f"✅ تم جلب البيانات لـ {info.get('uploader', 'N/A')}")
            await status.delete()
        except Exception as e: await status.edit_text(f"❌ خطأ: {str(e)[:50]}")

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CallbackQueryHandler(admin_callback_handler, pattern="^m_"))
    app.add_handler(CallbackQueryHandler(platform_callback_handler, pattern="^[st]_"))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_all_inputs))
    app.add_handler(MessageHandler(filters.ALL & (~filters.COMMAND), handle_all_inputs))
    print("Bot Master is running...")
    app.run_polling()
