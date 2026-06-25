"""
MaxSMMPanel Bot — v5 Final
==========================
@author Qasim Ali
"""

import logging, json, os, datetime, aiohttp, asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler,
    ContextTypes, filters,
)
from dotenv import load_dotenv
load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
BOT_TOKEN      = os.getenv("BOT_TOKEN", "")
ADMIN_USER_ID  = int(os.getenv("ADMIN_USER_ID", "0"))
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0"))
BOT_API_URL    = os.getenv("BOT_API_URL", "https://maxsmmpanel.com/bot-api/index.php")
BOT_API_SECRET = os.getenv("BOT_API_SECRET", "maxsmm_bot_secret_2024")
ADM_API_SECRET = os.getenv("ADM_API_SECRET", "maxsmm_admin_2024")
PANEL_URL      = "https://maxsmmpanel.com"

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(name)s | %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ── States ────────────────────────────────────────────────────────────────────
(WAIT_USERNAME, WAIT_PASSWORD, MAIN_MENU,
 TICKET_SUBJECT, TICKET_MESSAGE, ORDER_ID_INPUT, AWAITING_REPLY,
 TICKET_REFILL_ORDERID, TICKET_PAYMENT_PROOF, TICKET_CUSTOM_SUBJECT,
 TICKET_USER_REPLY, WAITING_SVC_ID) = range(12)

# ── Platform map ──────────────────────────────────────────────────────────────
PLATFORMS = [
    ("tiktok",    "🎵", "TikTok"),
    ("instagram", "📸", "Instagram"),
    ("facebook",  "📘", "Facebook"),
    ("youtube",   "🎬", "YouTube"),
    ("google",    "🔍", "Google"),
    ("snapchat",  "👻", "Snapchat"),
    ("capcut",    "✂️", "CapCut"),
    ("canva",     "🎨", "Canva"),
    ("chatgpt",   "🤖", "ChatGPT"),
    ("linkedin",  "💼", "LinkedIn"),
    ("telegram",  "✈️", "Telegram"),
]

# ── API Helper ────────────────────────────────────────────────────────────────
async def api(action: str, data: dict = {}, admin: bool = False) -> dict:
    secret  = ADM_API_SECRET if admin else BOT_API_SECRET
    payload = {"action": action, "secret": secret, **data}
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(BOT_API_URL, data=payload,
                              timeout=aiohttp.ClientTimeout(total=15)) as r:
                return await r.json(content_type=None)
    except Exception as e:
        logger.error(f"API [{action}]: {e}")
        return {"error": str(e)}

# ── Formatters ────────────────────────────────────────────────────────────────
def fmt_money(amount) -> str:
    try:    return f"${float(amount):,.2f}"
    except: return f"${amount}"

def st_emoji(s: str) -> str:
    return {
        "pending":"⏳","inprogress":"🔄","completed":"✅","partial":"⚠️",
        "cancelled":"❌","processing":"⚙️","answered":"💬","closed":"🔴",
        "Pending":"⏳","Complete":"✅","Rejected":"❌",
    }.get(str(s), "❓")

def st_label(s: str) -> str:
    return {"pending":"Pending","inprogress":"In Progress","completed":"Completed",
            "partial":"Partial","cancelled":"Cancelled"}.get(str(s), s.capitalize() if s else "Unknown")

def short_url(u, n=32):
    return u[:n]+"..." if len(u) > n else u

# ── Keyboards ─────────────────────────────────────────────────────────────────
def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 Balance & Profile", callback_data="profile"),
         InlineKeyboardButton("📦 My Orders",         callback_data="orders")],
        [InlineKeyboardButton("💳 Payments",          callback_data="payments"),
         InlineKeyboardButton("🛠️ Services",          callback_data="services")],
        [InlineKeyboardButton("🎫 Open Ticket",       callback_data="open_ticket"),
         InlineKeyboardButton("📋 My Tickets",        callback_data="my_tickets")],
        [InlineKeyboardButton("🔍 Track Order",       callback_data="track_order"),
         InlineKeyboardButton("🚪 Logout",            callback_data="logout")],
        [InlineKeyboardButton("🌐 Open Panel",        url=PANEL_URL)],
    ])

def cancel_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]])

def back_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Main Menu", callback_data="menu")]])

def back_services_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 Back to Services", callback_data="services")],
        [InlineKeyboardButton("🏠 Main Menu",        callback_data="menu")],
    ])

def count_kb(prefix):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Last 10",  callback_data=f"{prefix}_10"),
         InlineKeyboardButton("Last 25",  callback_data=f"{prefix}_25")],
        [InlineKeyboardButton("Last 50",  callback_data=f"{prefix}_50"),
         InlineKeyboardButton("Last 100", callback_data=f"{prefix}_100")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="menu")],
    ])

def skip_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏭️ Skip (no screenshot)", callback_data="skip_proof")],
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel")],
    ])

def special_request_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💸 Discount Request",      callback_data="tspec_discount")],
        [InlineKeyboardButton("🔑 API Access",             callback_data="tspec_api")],
        [InlineKeyboardButton("🆕 New Service Request",   callback_data="tspec_newservice")],
        [InlineKeyboardButton("📝 Other Special Request", callback_data="tspec_other")],
        [InlineKeyboardButton("❌ Cancel",                callback_data="cancel")],
    ])

def order_issue_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Refill Request",        callback_data="tord_refill")],
        [InlineKeyboardButton("💰 Refund Request",         callback_data="tord_refund")],
        [InlineKeyboardButton("⚡ Speed Issue",            callback_data="tord_speed")],
        [InlineKeyboardButton("❌ Cancellation Request",  callback_data="tord_cancel")],
        [InlineKeyboardButton("📝 Other Order Issue",     callback_data="tord_other")],
        [InlineKeyboardButton("❌ Cancel",                callback_data="cancel")],
    ])

def ticket_admin_kb(tid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Resolve", callback_data=f"resolve_{tid}"),
         InlineKeyboardButton("💬 Reply",   callback_data=f"reply_{tid}")],
    ])

def ticket_view_kb(tid, status):
    rows = []
    if status != "closed":
        rows.append([InlineKeyboardButton("💬 Reply to Ticket", callback_data=f"tkt_reply_{tid}")])
    rows.append([InlineKeyboardButton("🔙 My Tickets", callback_data="my_tickets")])
    rows.append([InlineKeyboardButton("🏠 Main Menu",  callback_data="menu")])
    return InlineKeyboardMarkup(rows)

def platform_kb():
    rows = []
    for i in range(0, len(PLATFORMS), 2):
        row = []
        for key, emoji, label in PLATFORMS[i:i+2]:
            row.append(InlineKeyboardButton(f"{emoji} {label}", callback_data=f"svc_plt_{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton("⭐ My Favourites",        callback_data="fav_svc")])
    rows.append([InlineKeyboardButton("🗂 All Categories",        callback_data="svc_all_cats")])
    rows.append([InlineKeyboardButton("🔎 Search by Service ID",  callback_data="svc_by_id")])
    rows.append([InlineKeyboardButton("🌐 Open Panel",            url=PANEL_URL)])
    rows.append([InlineKeyboardButton("🏠 Main Menu",             callback_data="menu")])
    return InlineKeyboardMarkup(rows)

def svc_page_kb(cat_id, page, pages, kw=""):
    nav = []
    kw_part = f"_{kw}" if kw else ""
    if page > 1:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"svcpg_{cat_id}_{page-1}{kw_part}"))
    if page < pages:
        nav.append(InlineKeyboardButton("▶️ Next", callback_data=f"svcpg_{cat_id}_{page+1}{kw_part}"))
    rows = []
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton("🔎 Search by Service ID", callback_data="svc_by_id")])
    rows.append([InlineKeyboardButton("🌐 Order on Panel",       url=PANEL_URL)])
    rows.append([InlineKeyboardButton("🔙 Back to Services",     callback_data="services")])
    rows.append([InlineKeyboardButton("🏠 Main Menu",            callback_data="menu")])
    return InlineKeyboardMarkup(rows)

# ── Notify helpers ────────────────────────────────────────────────────────────
async def notify_admins(context, text, reply_markup=None):
    for cid in set([ADMIN_USER_ID, ADMIN_GROUP_ID]):
        try:
            await context.bot.send_message(chat_id=cid, text=text,
                                           parse_mode="HTML", reply_markup=reply_markup)
        except Exception as e:
            logger.warning(f"Admin notify {cid}: {e}")

async def log_chat(telegram_id, user_info, role, text):
    try:
        async with aiohttp.ClientSession() as s:
            await s.post(BOT_API_URL, data={
                "action":"save_chat","secret":BOT_API_SECRET,
                "telegram_id":telegram_id,"user_info":json.dumps(user_info),
                "role":role,"text":text})
    except: pass

# ── Background job: check for new admin panel replies ─────────────────────────
# ── Services helper ───────────────────────────────────────────────────────────
async def _show_services(query, cat_id: int, page: int, kw: str = ""):
    r = await api("get_services", {"category_id": cat_id, "page": page, "limit": 15})
    if r.get("success") and r.get("services"):
        svcs     = r["services"]
        total    = r.get("total", len(svcs))
        pages    = max(r.get("pages", 1), 1)
        cat_name = svcs[0].get("category_name") or "Services"
        lines    = [f"🛠️ <b>{cat_name}</b> — Page {page}/{pages} ({total} total)\n"]
        for sv in svcs:
            lines.append(
                f"<code>#{sv['service_id']}</code> {str(sv.get('service_name',''))[:42]}\n"
                f"  Min: {sv.get('service_min','?')} | Max: {sv.get('service_max','?')} | "
                f"{fmt_money(sv.get('service_rate',0))}/1k"
            )
        text = "\n\n".join(lines) + "\n\n<i>Send Service ID to get full details, or order via panel.</i>"
    else:
        text  = "🛠️ No services found for this category."
        pages = 1
    await query.edit_message_text(
        text[:4000], parse_mode="HTML",
        reply_markup=svc_page_kb(cat_id, page, pages, kw))

# ══════════════════════════════════════════════════════════════════════════════
# LOGIN
# ══════════════════════════════════════════════════════════════════════════════
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if context.user_data.get("panel_user"):
        pu = context.user_data["panel_user"]
        await update.message.reply_text(
            f"👋 Welcome back, <b>{pu['username']}</b>!\n\nWhat do you need help with?",
            parse_mode="HTML", reply_markup=main_kb())
        return MAIN_MENU
    await update.message.reply_text(
        "👋 <b>Welcome to MaxSMMPanel Support!</b>\n\nPlease enter your panel <b>username</b>:",
        parse_mode="HTML", reply_markup=cancel_kb())
    asyncio.create_task(log_chat(user.id, {"name": user.first_name}, "user", "/start"))
    return WAIT_USERNAME

async def got_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.strip()
    if not username:
        await update.message.reply_text("⚠️ Please enter your username:", reply_markup=cancel_kb())
        return WAIT_USERNAME
    context.user_data["login_username"] = username
    await update.message.reply_text(
        f"🔐 Username: <b>{username}</b>\n\nNow enter your <b>password</b>:",
        parse_mode="HTML", reply_markup=cancel_kb())
    return WAIT_PASSWORD

async def got_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user     = update.effective_user
    username = context.user_data.get("login_username", "")
    password = update.message.text.strip()
    try: await update.message.delete()
    except: pass

    msg    = await update.message.reply_text("🔍 Verifying your account...")
    result = await api("verify_user", {"username": username, "password": password})

    if result.get("verified"):
        pu = result["user"]
        context.user_data["panel_user"] = pu
        context.user_data.pop("login_username", None)
        asyncio.create_task(notify_admins(context,
            f"🔐 <b>User Login</b>\n"
            f"👤 @{user.username or user.first_name} (ID: <code>{user.id}</code>)\n"
            f"🏷️ Panel: <b>{pu['username']}</b>\n"
            f"💰 Balance: <b>{fmt_money(pu.get('balance',0))}</b>\n"
            f"🕒 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}"))
        asyncio.create_task(log_chat(user.id, {"name": user.first_name, "panel": pu['username']}, "bot", "✅ Login"))
        await msg.edit_text(
            f"✅ <b>Login Successful!</b>\n\n"
            f"👤 <b>{pu.get('name') or pu['username']}</b>\n"
            f"💰 Balance: <b>{fmt_money(pu.get('balance',0))}</b>\n\nChoose what you need 👇",
            parse_mode="HTML", reply_markup=main_kb())
        return MAIN_MENU
    else:
        await msg.edit_text(
            f"❌ <b>{result.get('error','Verification failed')}</b>\n\nPlease enter your username again:",
            parse_mode="HTML", reply_markup=cancel_kb())
        context.user_data.pop("login_username", None)
        return WAIT_USERNAME

async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for k in ["login_username","t_subject","replying_to","t_order_id",
              "t_proof_file_id","ticket_subjects","t_subject_base","t_reply_tid"]:
        context.user_data.pop(k, None)
    pu = context.user_data.get("panel_user")
    if pu:
        await update.message.reply_text("❌ Cancelled. Back to menu 👇", reply_markup=main_kb())
        return MAIN_MENU
    context.user_data.clear()
    await update.message.reply_text("❌ Cancelled. Send /start to begin.")
    return ConversationHandler.END

# ══════════════════════════════════════════════════════════════════════════════
# MAIN MENU CALLBACKS
# ══════════════════════════════════════════════════════════════════════════════
async def menu_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user = update.effective_user
    pu   = context.user_data.get("panel_user", {})
    uid  = pu.get("id", 0)

    asyncio.create_task(log_chat(user.id,
        {"name": user.first_name, "panel": pu.get("username","?")}, "user", f"[{data}]"))

    # ── Cancel / Menu ─────────────────────────────────────────────────────────
    if data in ("cancel", "menu"):
        for k in ["t_subject","replying_to","t_order_id","t_proof_file_id",
                  "ticket_subjects","t_subject_base","t_reply_tid"]:
            context.user_data.pop(k, None)
        await query.edit_message_text(
            f"👤 <b>{pu.get('name') or pu.get('username','User')}</b> — choose an option:",
            parse_mode="HTML", reply_markup=main_kb())
        return MAIN_MENU

    # ── Profile ───────────────────────────────────────────────────────────────
    elif data == "profile":
        await query.edit_message_text("⏳ Loading profile...")
        r = await api("get_profile", {"user_id": uid})
        if r.get("success"):
            u = r["user"]
            text = (
                f"👤 <b>My Profile</b>\n\n"
                f"🏷️ Username: <b>{u['username']}</b>\n"
                f"📛 Name: {u.get('name') or 'N/A'}\n"
                f"📧 Email: {u['email']}\n"
                f"💰 Balance: <b>{fmt_money(u['balance'])}</b>\n"
                f"💸 Total Spent: <b>{fmt_money(u.get('spent',0))}</b>\n"
                f"📦 Orders: <b>{u['order_count']}</b>\n"
                f"🎫 Tickets: <b>{u['ticket_count']}</b>\n"
                f"✅ Payments: <b>{u['payment_count']}</b>\n"
                f"📅 Joined: {str(u.get('joined',''))[:10]}\n"
                f"🕒 Last Login: {str(u.get('last_login',''))[:16]}"
            )
        else:
            text = f"❌ {r.get('error','Could not load profile')}"
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=back_kb())

    # ── Orders ────────────────────────────────────────────────────────────────
    elif data == "orders":
        await query.edit_message_text(
            "📦 <b>My Orders</b>\n\nHow many recent orders do you want to see?",
            parse_mode="HTML", reply_markup=count_kb("ord"))

    elif data.startswith("ord_"):
        limit = int(data.split("_", 1)[1])
        await query.edit_message_text("⏳ Loading your orders...")
        r = await api("get_orders", {"user_id": uid, "limit": limit})
        if r.get("success") and r.get("orders"):
            lines = [f"📦 <b>My Orders</b> (Showing {len(r['orders'])} of {r['total']})\n"]
            for o in r["orders"]:
                st  = o.get("order_status","")
                svc = (o.get("snap_service_name") or o.get("service_name") or "Service")[:35]
                lines.append(
                    f"{st_emoji(st)} <b>#{o['order_id']}</b> — {svc}\n"
                    f"   🔗 {short_url(o.get('order_url',''))}\n"
                    f"   Qty: {int(o.get('order_quantity',0)):,} | "
                    f"Remains: {int(o.get('order_remains',0)):,} | "
                    f"{fmt_money(o.get('order_charge',0))}\n"
                    f"   Status: <b>{st_label(st)}</b>")
            text = "\n\n".join(lines)
        else:
            text = "📦 <b>My Orders</b>\n\nNo orders found yet."
        await query.edit_message_text(text[:4000], parse_mode="HTML", reply_markup=back_kb())

    # ── Payments ──────────────────────────────────────────────────────────────
    elif data == "payments":
        await query.edit_message_text(
            "💳 <b>My Payments</b>\n\nHow many recent payments do you want to see?",
            parse_mode="HTML", reply_markup=count_kb("pay"))

    elif data.startswith("pay_"):
        limit = int(data.split("_", 1)[1])
        await query.edit_message_text("⏳ Loading payments...")
        r = await api("get_payments", {"user_id": uid, "limit": limit})
        if r.get("success") and r.get("payments"):
            lines = [f"💳 <b>My Payments</b> (Last {len(r['payments'])})\n"]
            for p in r["payments"]:
                sl  = p.get("status_label","?")
                ico = "✅" if sl=="Complete" else ("❌" if sl=="Rejected" else "⏳")
                lines.append(
                    f"{ico} <b>{fmt_money(p['payment_amount'])}</b> via "
                    f"{p.get('method_display') or p.get('method_name') or 'Payment'}\n"
                    f"   Status: <b>{sl}</b> | After: {fmt_money(p.get('client_balance',0))}\n"
                    f"   📅 {str(p.get('payment_create_date',''))[:16]}")
            text = "\n\n".join(lines)
        else:
            text = "💳 <b>My Payments</b>\n\nNo payment history found."
        await query.edit_message_text(text[:4000], parse_mode="HTML", reply_markup=back_kb())

    # ── Services: Platform selection ──────────────────────────────────────────
    elif data == "services":
        await query.edit_message_text(
            "🛠️ <b>Services</b>\n\nChoose a platform or browse all categories:",
            parse_mode="HTML", reply_markup=platform_kb())

    elif data == "svc_all_cats":
        await query.edit_message_text("⏳ Loading all categories...")
        r = await api("get_categories", {})
        cats = r.get("categories") or []
        if cats:
            rows = [[InlineKeyboardButton(
                f"📁 {cat['category_name']} ({cat['service_count']})",
                callback_data=f"svc_cat_{cat['category_id']}")] for cat in cats]
            rows.append([InlineKeyboardButton("🔙 Back to Services", callback_data="services")])
            rows.append([InlineKeyboardButton("🏠 Main Menu",        callback_data="menu")])
            await query.edit_message_text(
                "🗂 <b>All Categories</b>\n\nChoose a category:",
                parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        else:
            await query.edit_message_text("❌ No categories found.", reply_markup=back_kb())

    elif data.startswith("svc_plt_"):
        keyword = data.split("svc_plt_", 1)[1]
        emoji   = next((e for k,e,_ in PLATFORMS if k==keyword), "📁")
        label   = next((l for k,_,l in PLATFORMS if k==keyword), keyword.title())
        await query.edit_message_text(f"⏳ Loading {emoji} {label}...")

        r    = await api("get_categories", {"keyword": keyword})
        cats = r.get("categories") or []

        # Fallback: show all categories if no match
        no_match = False
        if not cats:
            r2   = await api("get_categories", {})
            cats = r2.get("categories") or []
            no_match = True

        if cats:
            if len(cats) == 1 and not no_match:
                await _show_services(query, cats[0]['category_id'], 1)
            else:
                rows = [[InlineKeyboardButton(
                    f"📁 {cat['category_name']} ({cat['service_count']})",
                    callback_data=f"svc_cat_{cat['category_id']}")] for cat in cats]
                rows.append([InlineKeyboardButton("🔙 Back to Services", callback_data="services")])
                rows.append([InlineKeyboardButton("🏠 Main Menu",        callback_data="menu")])
                header = f"🛠️ <b>{emoji} {label}</b>\n\nChoose a category:"
                if no_match:
                    header += f"\n<i>(No {label} categories found — showing all)</i>"
                await query.edit_message_text(
                    header, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        else:
            await query.edit_message_text("❌ No categories found.", reply_markup=back_services_kb())

    elif data.startswith("svc_cat_"):
        cat_id = int(data.split("svc_cat_", 1)[1])
        await query.edit_message_text("⏳ Loading services...")
        await _show_services(query, cat_id, 1)

    elif data.startswith("svcpg_"):
        parts  = data.split("_")
        cat_id = int(parts[1])
        page   = int(parts[2])
        kw     = parts[3] if len(parts) > 3 else ""
        await _show_services(query, cat_id, page, kw)

    # ── Favourites ────────────────────────────────────────────────────────────
    elif data == "fav_svc":
        await query.edit_message_text("⏳ Loading your favourites...")
        r    = await api("get_favourite_services", {"user_id": uid})
        svcs = r.get("services") or []
        if svcs:
            lines = ["⭐ <b>My Favourite Services</b>\n"]
            for sv in svcs[:25]:
                lines.append(
                    f"<code>#{sv['service_id']}</code> {str(sv.get('service_name',''))[:42]}\n"
                    f"  📁 {sv.get('category_name','?')} | "
                    f"Min: {sv.get('service_min','?')} | Max: {sv.get('service_max','?')} | "
                    f"{fmt_money(sv.get('service_rate',0))}/1k")
            text = "\n\n".join(lines) + "\n\n<i>To order, open the panel.</i>"
        else:
            text = "⭐ <b>My Favourites</b>\n\nNo favourites yet.\n<i>Add from the panel.</i>"
        await query.edit_message_text(text[:4000], parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🌐 Open Panel", url=PANEL_URL)],
                [InlineKeyboardButton("🔙 Back to Services", callback_data="services")],
                [InlineKeyboardButton("🏠 Main Menu", callback_data="menu")],
            ]))

    # ── Search by Service ID ──────────────────────────────────────────────────
    elif data == "svc_by_id":
        await query.edit_message_text(
            "🔎 <b>Search Service by ID</b>\n\n"
            "Enter the Service ID number (e.g. <code>1234</code> or <code>#1234</code>):",
            parse_mode="HTML", reply_markup=cancel_kb())
        return WAITING_SVC_ID

    # ── My Tickets ────────────────────────────────────────────────────────────
    elif data == "my_tickets":
        await query.edit_message_text("⏳ Loading tickets...")
        r       = await api("get_tickets", {"user_id": uid})
        tickets = r.get("tickets") or []
        if r.get("success") and tickets:
            rows  = []
            lines = ["🎫 <b>My Tickets</b>\n"]
            for t in tickets:
                st     = t.get("ticket_status","pending")
                unread = "🔔 " if t.get("client_new") == "2" else ""
                subj   = (t.get("subject") or "No subject")[:28]
                date   = str(t.get("ticket_create_date",""))[:10]
                lines.append(f"{unread}{st_emoji(st)} <b>#{t['ticket_id']}</b> — {subj}\n"
                             f"   Status: <b>{st.capitalize()}</b> | 📅 {date}")
                rows.append([InlineKeyboardButton(
                    f"👁 View #{t['ticket_id']} — {subj[:22]}",
                    callback_data=f"tkt_view_{t['ticket_id']}")])
            rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="menu")])
            await query.edit_message_text(
                "\n\n".join(lines), parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(rows))
        else:
            await query.edit_message_text(
                "🎫 <b>My Tickets</b>\n\nNo tickets found.",
                parse_mode="HTML", reply_markup=back_kb())

    elif data.startswith("tkt_view_"):
        tid = data.split("tkt_view_", 1)[1]
        await query.edit_message_text("⏳ Loading ticket conversation...")
        r = await api("get_ticket_replies", {"ticket_id": tid, "user_id": uid})
        if r.get("success"):
            ticket  = r.get("ticket", {})
            replies = r.get("replies") or []
            subj    = ticket.get("subject","?")
            status  = ticket.get("status","pending")
            lines   = [
                f"🎫 <b>Ticket #{tid}</b>\n"
                f"📌 {subj}\n"
                f"Status: {st_emoji(status)} <b>{status.capitalize()}</b>\n"
                f"📅 {str(ticket.get('time',''))[:16]}\n"
                f"{'─'*28}"
            ]
            if replies:
                for rep in replies:
                    who  = "🛟 <b>Support</b>" if rep.get("support")=="2" else "👤 <b>You</b>"
                    time_= str(rep.get("time",""))[:16]
                    msg_ = rep.get("message","")
                    img  = " 📷" if rep.get("image_path") else ""
                    lines.append(f"{who} ({time_}):\n{msg_}{img}")
            else:
                lines.append("<i>No messages yet. Our team will reply shortly.</i>")
            await query.edit_message_text(
                "\n\n".join(lines)[:4000], parse_mode="HTML",
                reply_markup=ticket_view_kb(tid, status))
        else:
            await query.edit_message_text(
                f"❌ {r.get('error','Could not load ticket')}", reply_markup=back_kb())

    elif data.startswith("tkt_reply_"):
        tid = data.split("tkt_reply_", 1)[1]
        context.user_data["t_reply_tid"] = tid
        await query.edit_message_text(
            f"💬 <b>Reply to Ticket #{tid}</b>\n\nType your message:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return TICKET_USER_REPLY

    # ── Open Ticket ───────────────────────────────────────────────────────────
    elif data == "open_ticket":
        await query.edit_message_text("⏳ Loading ticket categories...")
        r    = await api("get_ticket_subjects", {})
        subs = r.get("subjects") or []
        context.user_data["ticket_subjects"] = {str(s["subject_id"]): s["subject"] for s in subs}

        rows = [[InlineKeyboardButton(s["subject"], callback_data=f"tsub_{s['subject_id']}")] for s in subs[:15]]
        rows.append([InlineKeyboardButton("📝 Other",     callback_data="tsub_other")])
        rows.append([InlineKeyboardButton("❌ Cancel",    callback_data="cancel")])
        await query.edit_message_text(
            "🎫 <b>New Support Ticket</b>\n\nWhat is your issue about?",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))

    elif data.startswith("tsub_"):
        key = data.split("_", 1)[1]
        if key == "other":
            await query.edit_message_text(
                "📝 <b>Custom Subject</b>\n\nType a short subject:",
                parse_mode="HTML", reply_markup=cancel_kb())
            return TICKET_CUSTOM_SUBJECT

        subject = context.user_data.get("ticket_subjects", {}).get(key, "Support Request")
        low     = subject.lower()
        context.user_data["t_subject_base"] = subject

        if any(kw in low for kw in ["order","refill","refund","cancel","speed","drip"]):
            await query.edit_message_text(
                f"📌 Subject: <b>{subject}</b>\n\nWhat is the order issue?",
                parse_mode="HTML", reply_markup=order_issue_kb())

        elif any(kw in low for kw in ["payment","deposit","pay"]):
            context.user_data["t_subject"] = subject
            await query.edit_message_text(
                f"📌 Subject: <b>{subject}</b>\n\n"
                "📸 Send a <b>screenshot</b> as proof (or tap Skip):",
                parse_mode="HTML", reply_markup=skip_kb())
            return TICKET_PAYMENT_PROOF

        elif any(kw in low for kw in ["special","discount","api","pricing"]):
            context.user_data["t_subject"] = subject
            await query.edit_message_text(
                f"📌 Subject: <b>{subject}</b>\n\nWhat kind of special request?",
                parse_mode="HTML", reply_markup=special_request_kb())

        else:
            context.user_data["t_subject"] = subject
            await query.edit_message_text(
                f"📌 Subject: <b>{subject}</b>\n\nDescribe your issue in detail:",
                parse_mode="HTML", reply_markup=cancel_kb())
            return TICKET_MESSAGE

    elif data.startswith("tord_"):
        kind   = data.split("_", 1)[1]
        labels = {
            "refill": "Order Issue: Refill Request",
            "refund": "Order Issue: Refund Request",
            "speed":  "Order Issue: Speed Problem",
            "cancel": "Order Issue: Cancellation Request",
            "other":  "Order Issue: Other",
        }
        context.user_data["t_subject"] = labels.get(kind, context.user_data.pop("t_subject_base", "Order Issue"))
        await query.edit_message_text(
            f"📌 Subject: <b>{context.user_data['t_subject']}</b>\n\n"
            "🔍 Enter your <b>Order ID</b>:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return TICKET_REFILL_ORDERID

    elif data.startswith("tspec_"):
        labels = {
            "discount":"Special Request: Discount","api":"Special Request: API Access",
            "newservice":"Special Request: New Service Addition","other":"Special Request: Other",
        }
        context.user_data["t_subject"] = labels.get(data.split("_",1)[1], "Special Request")
        await query.edit_message_text(
            f"📌 Subject: <b>{context.user_data['t_subject']}</b>\n\n"
            "Describe what you need in detail:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return TICKET_MESSAGE

    # ── Track Order ───────────────────────────────────────────────────────────
    elif data == "track_order":
        await query.edit_message_text(
            "🔍 <b>Track Order</b>\n\nEnter your <b>Order ID</b>:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return ORDER_ID_INPUT

    # ── Logout ────────────────────────────────────────────────────────────────
    elif data == "logout":
        uname = pu.get("username","")
        context.user_data.clear()
        await query.edit_message_text(
            f"👋 <b>{uname}</b> logged out.\n\nSend /start to login again.",
            parse_mode="HTML")
        return ConversationHandler.END

    return MAIN_MENU

# ══════════════════════════════════════════════════════════════════════════════
# ORDER TRACKING
# ══════════════════════════════════════════════════════════════════════════════
async def order_id_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pu       = context.user_data.get("panel_user", {})
    order_id = update.message.text.strip()
    if not order_id.isdigit():
        await update.message.reply_text(
            "⚠️ Enter a valid <b>numeric Order ID</b>:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return ORDER_ID_INPUT

    msg = await update.message.reply_text("🔍 Checking order status...")
    r   = await api("get_order_status", {"order_id": order_id, "user_id": pu.get("id",0)})
    if r.get("success"):
        o  = r["order"]
        st = o.get("order_status","")
        await msg.edit_text(
            f"📦 <b>Order #{o['order_id']}</b>\n\n"
            f"🛠️ Service: {o.get('snap_service_name') or o.get('service_name','Service')}\n"
            f"🔗 Link: {o.get('order_url','N/A')}\n"
            f"{st_emoji(st)} Status: <b>{st_label(st)}</b>\n"
            f"📊 Quantity: {int(o.get('order_quantity',0)):,}\n"
            f"▶️ Start Count: {int(o.get('order_start',0)):,}\n"
            f"📉 Remains: {int(o.get('order_remains',0)):,}\n"
            f"💰 Charge: <b>{fmt_money(o.get('order_charge',0))}</b>\n"
            f"📅 Date: {str(o.get('order_create',''))[:16]}",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        await msg.edit_text("❌ <b>Order not found.</b>\n\nCheck the Order ID and try again.",
                            parse_mode="HTML", reply_markup=back_kb())
    return MAIN_MENU

# ══════════════════════════════════════════════════════════════════════════════
# SERVICE DETAIL SEARCH
# ══════════════════════════════════════════════════════════════════════════════
async def service_id_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sid_raw = update.message.text.strip().lstrip("#").strip()
    if not sid_raw.isdigit():
        await update.message.reply_text(
            "⚠️ Enter a valid Service ID (numbers only):", reply_markup=cancel_kb())
        return WAITING_SVC_ID

    msg = await update.message.reply_text("⏳ Loading service details...")
    r   = await api("get_service_detail", {"service_id": sid_raw})

    if r.get("success") and r.get("service"):
        sv  = r["service"]
        avg = ""
        if sv.get("avg_days"):    avg += f"{sv['avg_days']}d "
        if sv.get("avg_hours"):   avg += f"{sv['avg_hours']}h "
        if sv.get("avg_minutes"): avg += f"{sv['avg_minutes']}m"
        if not avg and sv.get("avg_time"): avg = sv["avg_time"]

        text = (
            f"🛠️ <b>Service #{sv['service_id']}</b>\n\n"
            f"📛 <b>{sv['service_name']}</b>\n"
            f"📁 Category: {sv.get('category_name','?')}\n"
            f"💰 Price: <b>{fmt_money(sv.get('service_rate',0))}/1k</b>\n"
            f"📊 Min: <b>{sv.get('service_min','?')}</b> | Max: <b>{sv.get('service_max','?')}</b>\n"
            + (f"⏱️ Avg Delivery: {avg.strip()}\n" if avg else "")
            + (f"\n📝 <i>{sv['service_description'][:300]}</i>\n" if sv.get("service_description") else "")
            + f"\n<i>To place an order, visit the panel and use this Service ID.</i>"
        )
        await msg.edit_text(text, parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🌐 Order on Panel",      url=PANEL_URL)],
                [InlineKeyboardButton("🔎 Search Another ID",   callback_data="svc_by_id")],
                [InlineKeyboardButton("🔙 Back to Services",    callback_data="services")],
                [InlineKeyboardButton("🏠 Main Menu",           callback_data="menu")],
            ]))
    else:
        await msg.edit_text(
            f"❌ Service <code>#{sid_raw}</code> not found.\n\nTry a different ID:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔎 Try Again",        callback_data="svc_by_id")],
                [InlineKeyboardButton("🔙 Back to Services", callback_data="services")],
                [InlineKeyboardButton("🏠 Main Menu",        callback_data="menu")],
            ]))
    return MAIN_MENU

# ══════════════════════════════════════════════════════════════════════════════
# TICKET FLOW
# ══════════════════════════════════════════════════════════════════════════════
async def ticket_custom_subject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subject = update.message.text.strip()
    if not subject:
        await update.message.reply_text("⚠️ Please enter a subject:", reply_markup=cancel_kb())
        return TICKET_CUSTOM_SUBJECT
    context.user_data["t_subject"] = subject
    await update.message.reply_text(
        f"📌 Subject: <b>{subject}</b>\n\nDescribe your issue in detail:",
        parse_mode="HTML", reply_markup=cancel_kb())
    return TICKET_MESSAGE

async def ticket_refill_orderid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pu       = context.user_data.get("panel_user", {})
    order_id = update.message.text.strip()
    if not order_id.isdigit():
        await update.message.reply_text(
            "⚠️ Enter a valid <b>numeric Order ID</b>:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return TICKET_REFILL_ORDERID

    msg = await update.message.reply_text("🔍 Verifying order...")
    r   = await api("get_order_status", {"order_id": order_id, "user_id": pu.get("id",0)})
    if not r.get("success"):
        await msg.edit_text(
            "⚠️ Order not found in your account.\n\nPlease check and re-enter:",
            reply_markup=cancel_kb())
        return TICKET_REFILL_ORDERID

    o  = r["order"]
    st = o.get("order_status","")
    await msg.edit_text(
        f"✅ <b>Order #{order_id} Found!</b>\n\n"
        f"🛠️ {o.get('snap_service_name') or o.get('service_name','Service')}\n"
        f"📊 Qty: {int(o.get('order_quantity',0)):,} | Remains: {int(o.get('order_remains',0)):,}\n"
        f"Status: {st_emoji(st)} <b>{st_label(st)}</b>\n\n"
        f"Now describe the issue for this order:",
        parse_mode="HTML", reply_markup=cancel_kb())
    context.user_data["t_order_id"] = order_id
    return TICKET_MESSAGE

async def ticket_payment_proof(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and update.message.photo:
        context.user_data["t_proof_file_id"] = update.message.photo[-1].file_id
        await update.message.reply_text(
            "✅ Screenshot received.\n\nNow describe the payment issue:",
            parse_mode="HTML", reply_markup=cancel_kb())
        return TICKET_MESSAGE
    await update.message.reply_text(
        "⚠️ Please send an image, or tap Skip:", reply_markup=skip_kb())
    return TICKET_PAYMENT_PROOF

async def ticket_payment_proof_skip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "Describe the payment issue in detail:", reply_markup=cancel_kb())
    return TICKET_MESSAGE

async def ticket_message_h(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user     = update.effective_user
    pu       = context.user_data.get("panel_user", {})
    uid      = pu.get("id", 0)
    subject  = context.user_data.pop("t_subject", "Support Request")
    order_id = context.user_data.pop("t_order_id", None)
    file_id  = context.user_data.pop("t_proof_file_id", None)
    message  = update.message.text.strip()

    msg = await update.message.reply_text("⏳ Submitting your ticket...")
    r   = await api("create_ticket", {"user_id": uid, "subject": subject, "image_url": file_id or ""})

    if not r.get("success"):
        await msg.edit_text(
            f"❌ Could not create ticket: {r.get('error','Unknown')}\n\nPlease try again.",
            reply_markup=main_kb())
        return MAIN_MENU

    tid = str(r["ticket_id"])

    # Map ticket → telegram user for admin-panel reply notifications
    asyncio.create_task(api("map_ticket_user", {"ticket_id": tid, "telegram_id": str(user.id)}))

    # Save first message as reply in DB
    full_msg = message + (f"\n\n🔢 Order ID: #{order_id}" if order_id else "")
    asyncio.create_task(api("save_ticket_reply", {
        "ticket_id": tid, "client_id": str(uid),
        "message": full_msg, "image_path": file_id or "", "is_admin": "0"
    }))

    await msg.edit_text(
        f"✅ <b>Ticket #{tid} Created!</b>\n\n"
        f"📌 Subject: {subject}\n"
        f"🕒 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"📊 Status: <b>Pending</b>\n\n"
        f"Our team will respond shortly! 🙏",
        parse_mode="HTML", reply_markup=main_kb())

    admin_text = (
        f"🎫 <b>New Ticket #{tid}</b>\n\n"
        f"👤 @{user.username or user.first_name} (ID: <code>{user.id}</code>)\n"
        f"🏷️ Panel: <b>{pu.get('username','?')}</b>\n"
        f"📌 Subject: {subject}\n"
        + (f"🔢 Order ID: #{order_id}\n" if order_id else "")
        + f"💬 {message}\n"
        f"🕒 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )

    if file_id:
        for cid in set([ADMIN_USER_ID, ADMIN_GROUP_ID]):
            try:
                await context.bot.send_photo(chat_id=cid, photo=file_id,
                    caption=admin_text, parse_mode="HTML", reply_markup=ticket_admin_kb(tid))
            except Exception as e:
                logger.warning(f"Admin photo notify {cid}: {e}")
    else:
        asyncio.create_task(notify_admins(context, admin_text, reply_markup=ticket_admin_kb(tid)))

    context.bot_data.setdefault("tickets", {})[tid] = {
        "user_id": user.id, "panel_username": pu.get("username","?"), "subject": subject
    }
    return MAIN_MENU

async def ticket_user_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user    = update.effective_user
    pu      = context.user_data.get("panel_user", {})
    uid     = pu.get("id", 0)
    tid     = context.user_data.pop("t_reply_tid", None)
    message = update.message.text.strip()

    if not tid or not message:
        await update.message.reply_text("❌ Reply failed.", reply_markup=main_kb())
        return MAIN_MENU

    msg = await update.message.reply_text("⏳ Sending reply...")
    r   = await api("save_ticket_reply", {
        "ticket_id": tid, "client_id": str(uid),
        "message": message, "is_admin": "0"
    })

    if r.get("success"):
        await msg.edit_text(
            f"✅ <b>Reply sent for Ticket #{tid}!</b>\n\nOur team will respond shortly.",
            parse_mode="HTML", reply_markup=main_kb())
        asyncio.create_task(notify_admins(context,
            f"💬 <b>User Reply — Ticket #{tid}</b>\n\n"
            f"👤 @{user.username or user.first_name} | Panel: <b>{pu.get('username','?')}</b>\n\n"
            f"{message}",
            reply_markup=ticket_admin_kb(tid)))
    else:
        await msg.edit_text(
            f"❌ Could not send: {r.get('error','Unknown')}", reply_markup=main_kb())
    return MAIN_MENU

# ══════════════════════════════════════════════════════════════════════════════
# ADMIN CALLBACKS
# ══════════════════════════════════════════════════════════════════════════════
async def admin_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data  = query.data

    if data.startswith("resolve_"):
        tid    = data.split("_", 1)[1]
        ticket = context.bot_data.get("tickets", {}).get(tid)
        try:
            await query.edit_message_text(
                (query.message.text or "") + "\n\n✅ <b>Marked as Resolved.</b>",
                parse_mode="HTML")
        except: pass
        asyncio.create_task(api("update_ticket_status", {"ticket_id": tid, "status": "closed"}, admin=True))
        asyncio.create_task(api("save_ticket_reply", {
            "ticket_id": tid, "client_id": "0",
            "message": "✅ Your ticket has been resolved. Thank you for contacting us!",
            "is_admin": "1"
        }, admin=True))
        if ticket:
            try:
                await context.bot.send_message(
                    chat_id=ticket["user_id"],
                    text=(f"✅ <b>Ticket #{tid} Resolved!</b>\n\n"
                          f"📌 {ticket.get('subject','')}\n\n"
                          f"Thank you for contacting MaxSMMPanel support! 🙏"),
                    parse_mode="HTML", reply_markup=main_kb())
            except Exception as e:
                logger.warning(f"Notify user: {e}")

    elif data.startswith("reply_"):
        tid = data.split("_", 1)[1]
        context.user_data["replying_to"] = tid
        await query.message.reply_text(
            f"💬 Type your reply for Ticket <b>#{tid}</b>:\n(Send /cancel to abort)",
            parse_mode="HTML")
        return AWAITING_REPLY

async def admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tid        = context.user_data.pop("replying_to", None)
    reply_text = update.message.text.strip()
    if not tid: return ConversationHandler.END

    ticket = context.bot_data.get("tickets", {}).get(tid)
    if not ticket:
        await update.message.reply_text("❌ Ticket not found in memory.")
        return ConversationHandler.END

    # Save reply to DB
    asyncio.create_task(api("save_ticket_reply", {
        "ticket_id": tid, "client_id": "0",
        "message": reply_text, "is_admin": "1"
    }, admin=True))
    asyncio.create_task(api("update_ticket_status",
        {"ticket_id": tid, "status": "answered"}, admin=True))

    try:
        await context.bot.send_message(
            chat_id=ticket["user_id"],
            text=(f"💬 <b>Support Reply — Ticket #{tid}</b>\n\n"
                  f"📌 {ticket.get('subject','')}\n\n"
                  f"{reply_text}"),
            parse_mode="HTML", reply_markup=main_kb())
        await update.message.reply_text(f"✅ Reply sent for Ticket #{tid}!")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed: {e}")
    return ConversationHandler.END

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("panel_user"):
        await update.message.reply_text("Use the menu below 👇", reply_markup=main_kb())
        return MAIN_MENU
    await update.message.reply_text("Send /start to login. 👇")

# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            WAIT_USERNAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_username),
                CallbackQueryHandler(lambda u,c: None, pattern="^cancel$"),
            ],
            WAIT_PASSWORD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_password),
                CallbackQueryHandler(lambda u,c: None, pattern="^cancel$"),
            ],
            MAIN_MENU: [
                CallbackQueryHandler(menu_cb),
            ],
            TICKET_CUSTOM_SUBJECT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ticket_custom_subject),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
            ],
            TICKET_REFILL_ORDERID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ticket_refill_orderid),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
            ],
            TICKET_PAYMENT_PROOF: [
                MessageHandler(filters.PHOTO, ticket_payment_proof),
                CallbackQueryHandler(ticket_payment_proof_skip, pattern="^skip_proof$"),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, ticket_payment_proof),
            ],
            TICKET_MESSAGE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ticket_message_h),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
            ],
            ORDER_ID_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, order_id_input),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
            ],
            TICKET_USER_REPLY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ticket_user_reply),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu)$"),
            ],
            WAITING_SVC_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, service_id_input),
                CallbackQueryHandler(menu_cb, pattern="^(cancel|menu|services)$"),
            ],
            AWAITING_REPLY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_reply),
                CommandHandler("cancel", cancel_cmd),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_cmd)],
        per_user=True, per_chat=True,
    )

    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(admin_cb, pattern="^(resolve_|reply_)"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown))

    logger.info("🤖 MaxSMMPanel Bot v5 running...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
