# Telegram Auto Reaction Bot

A lightweight, production-ready Telegram Auto Reaction Bot built with **Python 3.11+**, **Aiogram 3**, **MongoDB Atlas (Motor)**, and **aiohttp** for Render Web Service deployment.

## Features

- **Automatic Channel Reactions**: Detects new text and media posts in public and private Telegram channels and reacts using `setMessageReaction`.
- **Per-Channel Configuration**: Independent emoji lists, reaction mode (`random` or `fixed`), reactions per post, reaction probability (`0–100%`), and enable/disable toggles.
- **Emoji & Permission Validation**: Validates emojis against Telegram's supported reaction list and each channel's `available_reactions` and `max_reaction_count`.
- **Duplicate Prevention**: Atomic MongoDB unique index on `(channel_id, message_id)` in `processed_posts` prevents duplicate reactions across restarts or retried updates.
- **Inline Keyboard UI**: Interactive menus for channel management and reaction configuration alongside full slash-command support.
- **Render-Ready**: Runs Aiogram 3 polling alongside a lightweight `aiohttp` health-check server bound to `$PORT`.

## Project Structure

```text
auto_reaction_bot/
├── main.py
├── config.py
├── database/
│   ├── __init__.py
│   └── mongo.py
├── handlers/
│   ├── __init__.py
│   ├── start.py
│   ├── channels.py
│   ├── reactions.py
│   └── settings.py
├── keyboards/
│   ├── __init__.py
│   ├── inline.py
│   └── callbacks.py
├── middlewares/
│   ├── __init__.py
│   └── auth.py
├── services/
│   ├── __init__.py
│   ├── reaction_engine.py
│   └── channel_manager.py
├── utils/
│   ├── __init__.py
│   └── helpers.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Commands

### Channel Management
- `/addchannel` — Register a channel (`@username`, `t.me` link, `-100...` ID, or forwarded post)
- `/removechannel` — Remove a registered channel
- `/channels` — List all your registered channels
- `/channelinfo` — Display channel configuration
- `/enable` — Enable automatic reactions
- `/disable` — Disable automatic reactions

### Reaction Management
- `/setreaction` — Set reaction emojis (e.g. `/setreaction 👍 ❤️ 🔥`)
- `/addreaction` — Add emoji(s) to the existing list
- `/removereaction` — Remove emoji(s) from the list
- `/listreactions` — Display configured emojis
- `/random` — Enable random reaction selection
- `/fixed` — Enable fixed reaction selection
- `/resetreactions` — Reset reaction configuration to defaults

## Local Installation

1. **Clone or extract the project** and enter the directory:
   ```bash
   cd auto_reaction_bot
   ```

2. **Create a Python 3.11+ virtual environment** and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   ```bash
   cp .env.example .env
   ```
   Fill in `.env`:
   - `BOT_TOKEN`: Token from [@BotFather](https://t.me/BotFather)
   - `MONGO_URL`: MongoDB Atlas connection string (`mongodb+srv://...`)
   - `DB_NAME`: Database name (default: `auto_reaction_bot`)
   - `OWNER_ID`: Optional Telegram user ID for global bot owner access
   - `PORT`: HTTP health-check port (default: `10000`)

4. **Run the bot**:
   ```bash
   python main.py
   ```

## MongoDB Atlas Setup

1. Create a free M0 cluster on [MongoDB Atlas](https://www.mongodb.com/atlas).
2. Create a database user with read/write access.
3. In **Network Access**, allow `0.0.0.0/0` (required for Render dynamic IPs).
4. Copy the SRV connection string into `MONGO_URL`.
5. Indexes on `users`, `channels`, and `processed_posts` are created automatically on startup.

## Render Deployment Guide

1. Push the `auto_reaction_bot` directory to a GitHub/GitLab repository.
2. In [Render](https://render.com/), click **New + → Web Service** and connect your repository.
3. Configure the service:
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python main.py`
   - **Instance Type**: `Free`
   - **Health Check Path**: `/health`
4. Add environment variables under **Environment**:
   - `BOT_TOKEN`
   - `MONGO_URL`
   - `DB_NAME` (`auto_reaction_bot`)
   - `OWNER_ID` (optional)
   - `PYTHON_VERSION` (`3.11.9` recommended)
   *(Render automatically injects `PORT`.)*
5. Deploy! Once live, `GET /health` returns `{"status": "ok", "service": "auto_reaction_bot"}`.

## Usage in Telegram Channels

1. Add your bot as an **Administrator** to your public or private Telegram channel.
2. Open a private chat with the bot and send `/start`.
3. Click **Add Channel** (or run `/addchannel`) and send the channel `@username`, `t.me` link, ID, or forward a post from the channel.
4. Configure emojis, mode (`Random` / `Fixed`), probability, and reactions per post from the inline menu.
