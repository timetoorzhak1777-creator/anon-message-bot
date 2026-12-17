# Anonymous Telegram Message Bot

## Features
- `/start` creates a personal message link.
- Open another user's link and send a text message to them.
- Recipient sees the message but not the sender's profile.
- Two administrators can use `/admin` to inspect the latest 20 messages, including sender ID, username when available, recipient ID, message text, and UTC timestamp.
- SQLite stores messages.

## Privacy
This is anonymous to the recipient, not to the bot administrators. The bot tells users that administrators can see sender details and message contents.

## Deploy on Render
1. Upload this project to a Git repository you control.
2. In Render, create a **Background Worker** from that repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `python bot.py`
5. Add environment variables:
   - `BOT_TOKEN`: your token from BotFather (keep it secret)
   - `ADMIN_IDS`: `8747004622,5977916173`
   - `DB_PATH`: `/var/data/messages.db`
6. Attach a persistent disk mounted at `/var/data`, otherwise SQLite data can be lost when the service is replaced/redeployed.
7. Deploy, then open the bot in Telegram and press Start.

## Important
- Never commit `.env` or your bot token to Git.
- If the token was exposed, revoke it using BotFather and replace it in Render.
- Users must open the bot at least once before it can DM them.
