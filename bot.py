# This bot is designed to be deployed on a platform like Render using webhooks.
# It uses the python-telegram-bot library and Flask for the webhook server.
# Ensure you have the required libraries installed:
# pip install python-telegram-bot flask

import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    CallbackQueryHandler
)
from flask import Flask, request, jsonify

# --- Environment Variables (Replace with your actual values) ---
# It's highly recommended to use environment variables for sensitive data.
BOT_TOKEN = "7845699149:AAEEKpzHFt5gd6LbApfXSsE8de64f8IaGx0"
ADMIN_USER_ID = int("7574558427")  # Admin's Telegram User ID
CARD_REVIEW_CHANNEL_ID = "-1003036699455"
APPROVED_CARDS_CHANNEL_ID = "-1002944346537"
ADMIN_BROADCAST_CHANNEL_ID = "-1003018121134"

# In-memory dictionary to store user state.
# NOTE: This will be reset every time the server restarts.
user_states = {}

app = Flask(__name__)
application = Application.builder().token(BOT_TOKEN).build()

# --- Keyboard Buttons ---
main_menu_keyboard = [
    [
        InlineKeyboardButton("💳 Card Sell", callback_data="card_sell"),
        InlineKeyboardButton("💰 Wallet Setup", callback_data="wallet_setup")
    ],
    [
        InlineKeyboardButton("📜 Rules", callback_data="rules"),
        InlineKeyboardButton("👨‍💻 Contact Admin", callback_data="contact_admin")
    ]
]

# --- Bot Command and Message Handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends a message with the main menu buttons."""
    await update.message.reply_text(
        "Hello! I am a bot for buying and selling cards. Please choose an option from the menu below:",
        reply_markup=InlineKeyboardMarkup(main_menu_keyboard)
    )

async def handle_button_press(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles button presses from the main menu."""
    query = update.callback_query
    await query.answer()

    if query.data == "card_sell":
        user_states[query.from_user.id] = "waiting_for_card"
        await query.edit_message_text(
            "Please send me your card details (e.g., text, photo, document). Make sure to include all necessary info. Send 'Cancel' at any time to return to the main menu."
        )
    elif query.data == "wallet_setup":
        await query.edit_message_text(
            "Please send your wallet address. This is where your funds will be sent after a successful sale."
        )
    elif query.data == "rules":
        await query.edit_message_text(
            "Here are the rules for selling cards:\n1. All cards must be valid.\n2. We are not responsible for invalid cards.\n3. The amount will be transferred to the wallet address you provide.\n\nThank you!"
        )
    elif query.data == "contact_admin":
        await query.edit_message_text(
            "If you need to contact an admin, please send your message, and it will be forwarded."
        )

async def handle_user_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles various user inputs based on their current state."""
    user_id = update.effective_user.id
    user_state = user_states.get(user_id)

    if user_state == "waiting_for_card":
        user_full_name = update.effective_user.full_name
        user_username = f"@{update.effective_user.username}" if update.effective_user.username else "N/A"

        # Prepare the message text
        caption_text = (
            f"**New Card Submission**\n\n"
            f"**Submitted by:** {user_full_name} ({user_username})\n"
            f"**User ID:** `{user_id}`\n\n"
            f"**Card Details:**"
        )
        
        # Determine the type of media and forward it
        if update.message.text:
            text = update.message.text.strip()
            if text.lower() == "cancel":
                await update.message.reply_text("Card submission cancelled.", reply_markup=InlineKeyboardMarkup(main_menu_keyboard))
                user_states.pop(user_id, None)
                return

            full_text = f"{caption_text}\n{text}"
            await context.bot.send_message(
                chat_id=CARD_REVIEW_CHANNEL_ID,
                text=full_text,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(
                    [[
                        InlineKeyboardButton("✅ Confirm", callback_data=f"confirm_{user_id}"),
                        InlineKeyboardButton("❌ Reject", callback_data=f"reject_{user_id}")
                    ]]
                )
            )
        elif update.message.photo:
            photo = update.message.photo[-1]
            await context.bot.send_photo(
                chat_id=CARD_REVIEW_CHANNEL_ID,
                photo=photo.file_id,
                caption=caption_text,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(
                    [[
                        InlineKeyboardButton("✅ Confirm", callback_data=f"confirm_{user_id}"),
                        InlineKeyboardButton("❌ Reject", callback_data=f"reject_{user_id}")
                    ]]
                )
            )
        else:
            await update.message.reply_text("I can only process text, photos, or documents for card submissions. Please try again or type 'Cancel'.")

        await update.message.reply_text("Thank you! Your card has been submitted for review.")
        user_states.pop(user_id, None)

    else:
        await update.message.reply_text(
            "I'm sorry, I don't understand that command. Please use the menu buttons.",
            reply_markup=InlineKeyboardMarkup(main_menu_keyboard)
        )

async def handle_admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the Confirm/Reject button presses from the Card Review Channel."""
    query = update.callback_query
    await query.answer()

    # Only the admin can use these buttons
    if query.from_user.id != ADMIN_USER_ID:
        await query.answer("You are not authorized to perform this action.")
        return

    action, user_id = query.data.split('_')
    user_id = int(user_id)
    
    # Get the original message text/caption and replace buttons
    original_message = query.message.text or query.message.caption
    
    if action == "confirm":
        # Forward the message to the approved channel
        await context.bot.forward_message(
            chat_id=APPROVED_CARDS_CHANNEL_ID,
            from_chat_id=query.message.chat_id,
            message_id=query.message.message_id
        )
        # Notify the user
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="✅ Your card has been successfully approved! Thank you for selling with us."
            )
            await query.edit_message_text(f"{original_message}\n\n**Status: ✅ APPROVED**")
        except Exception:
            await query.edit_message_text(f"{original_message}\n\n**Status: ✅ APPROVED**\n\n(Could not notify user)")

    elif action == "reject":
        # Notify the user
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="❌ Your card has been rejected. Please ensure all details are correct and the card is valid."
            )
            await query.edit_message_text(f"{original_message}\n\n**Status: ❌ REJECTED**")
        except Exception:
            await query.edit_message_text(f"{original_message}\n\n**Status: ❌ REJECTED**\n\n(Could not notify user)")

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Broadcasts a message to a channel."""
    # Check if the user is the admin
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("You are not authorized to use this command.")
        return
    
    message_text = " ".join(context.args)
    if not message_text:
        await update.message.reply_text("Please provide a message to broadcast. E.g., /broadcast Hello everyone!")
        return

    await context.bot.send_message(
        chat_id=ADMIN_BROADCAST_CHANNEL_ID,
        text=message_text,
    )
    await update.message.reply_text("Broadcast message sent successfully.")


# --- Application Setup ---
application.add_handler(CommandHandler("start", start))
application.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_user_input))
application.add_handler(CallbackQueryHandler(handle_button_press, pattern="^card_sell|wallet_setup|rules|contact_admin$"))
application.add_handler(CallbackQueryHandler(handle_admin_action, pattern="^confirm_|^reject_"))
application.add_handler(CommandHandler("broadcast", broadcast))

# --- Flask Webhook Configuration ---
@app.route("/", methods=["POST"])
def webhook_handler():
    """Handles the incoming webhook requests from Telegram."""
    if request.method == "POST":
        update_data = request.json
        if update_data:
            update = Update.de_json(update_data, application.bot)
            application.process_update(update)
            return jsonify({"status": "ok"})
    return jsonify({"status": "bad request"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))