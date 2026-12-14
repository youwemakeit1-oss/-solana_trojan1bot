import json
import logging
import os
from datetime import timedelta
from pathlib import Path

from telegram import Update
from telegram.error import TelegramError, RetryAfter, Forbidden
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set.")

# Railway: set STATE_FILE to a path inside your mounted volume for persistence,
# e.g. /data/state.json. Default keeps it local (ephemeral on Railway).
STATE_FILE = Path(os.environ.get("STATE_FILE", "state.json"))

FIRST_DELAY = timedelta(minutes=2)
INTERVAL = timedelta(minutes=20)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("solana_trojan_bot")

# ---------------------------------------------------------------------------
# Educational content (plain text, 400–600 chars, Ads-compliant)
# ---------------------------------------------------------------------------
POSTS = [
    (
        "📘 Market Structure Basics\n\n"
        "Markets move in cycles: accumulation, markup, distribution, markdown. "
        "Understanding where price sits within a cycle helps traders avoid chasing "
        "tops or panic-selling bottoms. Study higher-timeframe structure (daily, "
        "4H) before dropping to lower timeframes. A clean structure read is the "
        "foundation of every sound trading plan.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📗 Risk Management First\n\n"
        "Position sizing matters more than entry precision. A common professional "
        "rule is risking 1–2% of account equity per trade. This keeps drawdowns "
        "survivable during losing streaks. Define your stop-loss before entering "
        "a trade, not after. Consistency in risk is what allows compounding over "
        "time.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📙 Liquidity & Slippage\n\n"
        "Liquidity determines how easily an asset trades without moving price. Thin "
        "order books cause slippage — the gap between expected and executed price. "
        "On Solana, checking pool depth on DEX aggregators before large swaps can "
        "save meaningful cost. Always understand liquidity conditions before "
        "executing.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📕 Understanding Volatility\n\n"
        "Volatility measures price fluctuation. High volatility offers opportunity "
        "but demands wider stops and smaller size. Low volatility can precede large "
        "expansions. Instead of fearing volatility, size positions to match it. "
        "Volatility is a condition to adapt to, not a signal on its own.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📘 Technical Analysis: Support & Resistance\n\n"
        "Support and resistance are price zones where buyers or sellers have "
        "historically stepped in. They are not exact lines — treat them as areas. "
        "Combine levels with volume and structure for higher-probability context. "
        "No single indicator is reliable in isolation; confluence improves "
        "decision-making.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📗 The Solana Ecosystem\n\n"
        "Solana is a high-throughput blockchain known for fast finality and low "
        "transaction fees. Its ecosystem spans DeFi, NFTs, payments, and "
        "infrastructure. Learning the fundamentals of a network — consensus, "
        "throughput, and developer activity — helps evaluate long-term relevance "
        "beyond short-term price action.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📙 Blockchain Education: Wallets\n\n"
        "A wallet stores private keys that control on-chain assets. Never share a "
        "seed phrase. Hardware wallets keep keys offline and are recommended for "
        "meaningful holdings. Understand the difference between custodial and "
        "non-custodial setups before choosing where to store assets.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📕 Trading Psychology\n\n"
        "Fear and greed drive most poor decisions. A written trading plan with "
        "predefined entries, exits, and risk limits reduces emotional interference. "
        "Journaling trades builds awareness of recurring mistakes. Discipline is a "
        "skill developed through repetition, not a personality trait.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📘 Responsible Trading\n\n"
        "Never trade with funds you cannot afford to lose. Avoid leverage you do "
        "not fully understand. Take breaks after losses. Diversify risk across "
        "positions rather than concentrating in one. Sustainable trading is built "
        "on capital preservation, not on chasing rapid returns.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
    (
        "📗 On-Chain Data Basics\n\n"
        "On-chain metrics such as active addresses, transaction volume, and "
        "developer activity offer context about network usage. They are lagging "
        "indicators, not predictions. Combine on-chain data with market structure "
        "and your own risk framework — no single metric tells the full story.\n\n"
        "Educational content only. Not financial advice. Trading involves risk."
    ),
]

WELCOME_TEXT = (
    "👋 Welcome to Solana Trojan Bot\n\n"
    "This bot shares educational content about the Solana ecosystem, trading "
    "knowledge, market structure, risk management, and blockchain fundamentals.\n\n"
    "You will receive:\n"
    "• A first educational post about 2 minutes after starting.\n"
    "• A new educational post every 20 minutes.\n\n"
    "Commands:\n"
    "/help — How the bot works\n"
    "/pause — Pause scheduled posts\n"
    "/resume — Resume scheduled posts\n"
    "/stop — Stop all scheduled posts\n\n"
    "All content is educational and not financial advice. Trading involves risk."
)

HELP_TEXT = (
    "ℹ️ Solana Trojan Bot — Help\n\n"
    "This bot delivers educational content about the Solana ecosystem and trading "
    "fundamentals. It does not provide financial advice, price predictions, or "
    "guaranteed outcomes.\n\n"
    "Commands:\n"
    "/start — Activate educational posts\n"
    "/help — Show this message\n"
    "/pause — Temporarily stop scheduled posts\n"
    "/resume — Resume scheduled posts\n"
    "/stop — Stop all scheduled posts\n\n"
    "You are in full control of your message preferences."
)

# ---------------------------------------------------------------------------
# State persistence
# ---------------------------------------------------------------------------
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Failed to read state file: %s", e)
    return {}


def save_state(state: dict) -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError as e:
        logger.error("Failed to write state file: %s", e)


# ---------------------------------------------------------------------------
# Job callback (PTB JobQueue passes `context` automatically)
# ---------------------------------------------------------------------------
async def _send_post(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = context.job.chat_id
    if chat_id is None:
        return

    state = load_state()
    user = state.get(str(chat_id), {})
    if not user.get("active") or user.get("paused") or user.get("stopped"):
        return

    idx = int(user.get("next_post_idx", 0)) % len(POSTS)
    text = POSTS[idx]
    user["next_post_idx"] = (idx + 1) % len(POSTS)
    state[str(chat_id)] = user
    save_state(state)

    try:
        await context.bot.send_message(chat_id=chat_id, text=text)
        logger.info("Sent post #%d to %s", idx, chat_id)
    except Forbidden:
        logger.info("User %s blocked the bot; deactivating.", chat_id)
        user["active"] = False
        user["stopped"] = True
        state[str(chat_id)] = user
        save_state(state)
    except RetryAfter as e:
        logger.warning("Rate limited for %s, retry after %ss", chat_id, e.retry_after)
    except TelegramError as e:
        logger.error("Telegram error sending to %s: %s", chat_id, e)
    except Exception:
        logger.exception("Unexpected error in post job for %s", chat_id)


# ---------------------------------------------------------------------------
# Job management helpers
# ---------------------------------------------------------------------------
def _first_name(chat_id: int) -> str:
    return f"post_first_{chat_id}"


def _recur_name(chat_id: int) -> str:
    return f"post_recurring_{chat_id}"


def ensure_user_jobs(app: Application, chat_id: int) -> None:
    jq = app.job_queue
    if jq is None:
        logger.warning("JobQueue is not available; cannot schedule jobs.")
        return

    if not jq.get_jobs_by_name(_first_name(chat_id)):
        jq.run_once(
            _send_post,
            when=FIRST_DELAY,
            name=_first_name(chat_id),
            chat_id=chat_id,
        )

    if not jq.get_jobs_by_name(_recur_name(chat_id)):
        jq.run_repeating(
            _send_post,
            interval=INTERVAL,
            first=FIRST_DELAY + INTERVAL,
            name=_recur_name(chat_id),
            chat_id=chat_id,
        )


def remove_user_jobs(app: Application, chat_id: int) -> None:
    jq = app.job_queue
    if jq is None:
        return
    for name in (_first_name(chat_id), _recur_name(chat_id)):
        for job in jq.get_jobs_by_name(name):
            job.schedule_removal()


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    chat_id = chat.id

    state = load_state()
    user = state.get(str(chat_id), {})
    user.update({"active": True, "paused": False, "stopped": False})
    if "next_post_idx" not in user:
        user["next_post_idx"] = 0
    state[str(chat_id)] = user
    save_state(state)

    ensure_user_jobs(context.application, chat_id)

    try:
        await update.effective_message.reply_text(WELCOME_TEXT)
    except TelegramError as e:
        logger.error("Failed to send welcome to %s: %s", chat_id, e)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        await update.effective_message.reply_text(HELP_TEXT)
    except TelegramError as e:
        logger.error("help failed: %s", e)


async def pause(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    chat_id = chat.id

    state = load_state()
    user = state.get(str(chat_id), {})
    if not user.get("active"):
        try:
            await update.effective_message.reply_text(
                "You are not subscribed. Use /start first."
            )
        except TelegramError:
            pass
        return

    user["paused"] = True
    state[str(chat_id)] = user
    save_state(state)

    try:
        await update.effective_message.reply_text(
            "⏸ Scheduled posts paused. Use /resume to continue."
        )
    except TelegramError as e:
        logger.error("pause reply failed: %s", e)


async def resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    chat_id = chat.id

    state = load_state()
    user = state.get(str(chat_id), {})
    if not user:
        try:
            await update.effective_message.reply_text(
                "You have not started the bot yet. Use /start first."
            )
        except TelegramError:
            pass
        return

    user.update({"active": True, "paused": False, "stopped": False})
    state[str(chat_id)] = user
    save_state(state)

    ensure_user_jobs(context.application, chat_id)

    try:
        await update.effective_message.reply_text(
            "▶️ Scheduled posts resumed. The next post will arrive shortly."
        )
    except TelegramError as e:
        logger.error("resume reply failed: %s", e)


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    chat_id = chat.id

    state = load_state()
    user = state.get(str(chat_id), {})
    user.update({"active": False, "paused": False, "stopped": True})
    state[str(chat_id)] = user
    save_state(state)

    remove_user_jobs(context.application, chat_id)

    try:
        await update.effective_message.reply_text(
            "⏹ Scheduled posts stopped. Use /start to re-activate."
        )
    except TelegramError as e:
        logger.error("stop reply failed: %s", e)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------
async def post_init(app: Application) -> None:
    """Restore schedules for users who were active before restart."""
    state = load_state()
    restored = 0
    for chat_id_str, user in state.items():
        if not user.get("active") or user.get("stopped") or user.get("paused"):
            continue
        try:
            chat_id = int(chat_id_str)
        except ValueError:
            continue
        ensure_user_jobs(app, chat_id)
        restored += 1
    if restored:
        logger.info("Restored schedules for %d active user(s).", restored)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Update error: %s", context.error, exc_info=context.error)


def main() -> None:
    app = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("pause", pause))
    app.add_handler(CommandHandler("resume", resume))
    app.add_handler(CommandHandler("stop", stop))
    app.add_error_handler(on_error)

    logger.info("Starting Solana Trojan Bot with long polling...")
    app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
