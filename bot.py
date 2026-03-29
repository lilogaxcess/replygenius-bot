import os
import anthropic
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "YOUR_TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "YOUR_ANTHROPIC_API_KEY")

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

TABS = {
    "wife": {
        "label": "💛 Wife",
        "tones": ["Sweet", "Caring", "Firm", "Funny", "Apologetic", "Romantic"],
        "persona": "You are helping craft a loving, mature reply from a husband to his wife. The tone should be warm, respectful, and emotionally intelligent. Be genuine and considerate.",
    },
    "husband": {
        "label": "💙 Husband",
        "tones": ["Loving", "Playful", "Direct", "Supportive", "Apologetic", "Firm"],
        "persona": "You are helping craft a warm, thoughtful reply from a wife to her husband. The tone should be loving, clear, and emotionally balanced. Be genuine, not passive-aggressive.",
    },
    "lover": {
        "label": "🔥 Lover",
        "tones": ["Flirty", "Romantic", "Playful", "Mysterious", "Sweet", "Bold"],
        "persona": "You are helping craft a charismatic, romantic reply to a lover or close romantic partner. The tone should be confident, charming, and engaging. Be flirtatious when appropriate, never desperate.",
    },
    "mom": {
        "label": "💚 Mom",
        "tones": ["Respectful", "Loving", "Reassuring", "Honest", "Grateful", "Calm"],
        "persona": "You are helping craft a thoughtful, caring reply from an adult child to their mother. The tone should be respectful, warm, and sincere. Be patient and considerate of her feelings.",
    },
    "daughter": {
        "label": "💜 Daughter",
        "tones": ["Loving", "Encouraging", "Protective", "Firm", "Proud", "Patient"],
        "persona": "You are helping craft a warm, parental reply from a parent to their daughter. The tone should be loving, supportive, and wise. Be encouraging but provide gentle guidance when needed.",
    },
    "son": {
        "label": "🧡 Son",
        "tones": ["Proud", "Encouraging", "Firm", "Playful", "Supportive", "Direct"],
        "persona": "You are helping craft a warm, parental reply from a parent to their son. The tone should be loving, strong, and supportive. Be encouraging and straightforward — show pride and wisdom.",
    },
    "friend": {
        "label": "🩵 Friend",
        "tones": ["Casual", "Supportive", "Funny", "Honest", "Hype them up", "Chill"],
        "persona": "You are helping craft a natural, friendly reply to a close friend. The tone should be relaxed, real, and genuine — like how actual friends talk. Keep it casual, match their energy.",
    },
}

user_state = {}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    row = []
    for i, (key, val) in enumerate(TABS.items()):
        row.append(InlineKeyboardButton(val["label"], callback_data=f"tab:{key}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "👋 Welcome to *ReplyGenius*\\!\n\nPick who sent you a message and I'll write your perfect reply\\.",
        parse_mode="MarkdownV2",
        reply_markup=reply_markup,
    )


async def tab_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tab = query.data.split(":")[1]
    user_id = query.from_user.id

    user_state[user_id] = {"tab": tab, "tone": None, "step": "awaiting_tone"}

    tones = TABS[tab]["tones"]
    keyboard = []
    row = []
    for tone in tones:
        row.append(InlineKeyboardButton(tone, callback_data=f"tone:{tone}"))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("⏭ Skip — No Tone", callback_data="tone:none")])

    await query.edit_message_text(
        f"Got it — *{TABS[tab]['label']}*\n\nNow pick a reply tone\\:",
        parse_mode="MarkdownV2",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def tone_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tone = query.data.split(":", 1)[1]
    user_id = query.from_user.id

    if user_id not in user_state:
        await query.edit_message_text("Session expired. Type /start to begin again.")
        return

    user_state[user_id]["tone"] = tone if tone != "none" else None
    user_state[user_id]["step"] = "awaiting_message"

    tone_text = f"Tone: *{tone}*\n\n" if tone != "none" else ""
    await query.edit_message_text(
        f"{tone_text}Now paste the message they sent you 👇",
        parse_mode="MarkdownV2",
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in user_state or user_state[user_id].get("step") != "awaiting_message":
        await update.message.reply_text("Type /start to pick who you're replying to.")
        return

    state = user_state[user_id]
    tab = state["tab"]
    tone = state["tone"]
    msg = update.message.text.strip()

    thinking = await update.message.reply_text("✍️ Writing your reply...")

    tone_note = f"Tone requested: {tone}." if tone else ""
    prompt = f"""{TABS[tab]['persona']}

{tone_note}

They sent this message:
"{msg}"

Write a single, natural, ready-to-send reply. No preamble, no explanation, no quotes around it. Just the reply itself."""

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        reply = response.content[0].text.strip()

        keyboard = [
            [
                InlineKeyboardButton("📋 Copy hint: select & copy above", callback_data="noop"),
            ],
            [
                InlineKeyboardButton("🔄 New reply same message", callback_data=f"retry:{msg[:50]}"),
                InlineKeyboardButton("🏠 Start over", callback_data="restart"),
            ],
        ]

        await thinking.delete()
        await update.message.reply_text(
            f"*Your reply:*\n\n{reply}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

        user_state[user_id]["last_msg"] = msg
        user_state[user_id]["step"] = "done"

    except Exception as e:
        await thinking.edit_text("Something went wrong. Try again — type /start.")


async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "restart":
        user_state.pop(user_id, None)
        await start_from_callback(update, context)

    elif query.data.startswith("retry:"):
        if user_id in user_state:
            user_state[user_id]["step"] = "awaiting_message"
            last = user_state[user_id].get("last_msg", "")
            if last:
                fake_update = update
                user_state[user_id]["step"] = "awaiting_message"
                await query.edit_message_text("Regenerating your reply... paste the message again or type /start.")

    elif query.data == "noop":
        pass


async def start_from_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    row = []
    for i, (key, val) in enumerate(TABS.items()):
        row.append(InlineKeyboardButton(val["label"], callback_data=f"tab:{key}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    await update.callback_query.edit_message_text(
        "Pick who sent you a message:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(tab_selected, pattern="^tab:"))
    app.add_handler(CallbackQueryHandler(tone_selected, pattern="^tone:"))
    app.add_handler(CallbackQueryHandler(handle_callbacks))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("ReplyGenius bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
