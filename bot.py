"""Bot Discord do kategoryzacji filmów przez reakcje emoji.

Film (link lub plik) wrzucony na kanał wejściowy dostaje od bota reakcje-tagi.
Gdy ktoś kliknie jedną z nich, bot reposta film na kanale przypisanym do tagu
(pliki są pobierane i wgrywane ponownie) i opcjonalnie usuwa oryginał.
"""

import json
import logging
import os
import re
from pathlib import Path

import discord
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("videosorter")

CONFIG_PATH = Path(os.getenv("CONFIG_PATH", "config.json"))

VIDEO_EXTENSIONS = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
VIDEO_HOSTS = (
    "youtube.com", "youtu.be", "vimeo.com", "twitch.tv", "tiktok.com",
    "streamable.com", "dailymotion.com", "twitter.com", "x.com",
    "instagram.com", "facebook.com", "fb.watch", "reddit.com", "v.redd.it",
)
URL_RE = re.compile(r"https?://([^/\s]+)\S*", re.IGNORECASE)
MAX_CONTENT = 1800  # Discord pozwala na 2000 znaków, zostawiamy zapas na nagłówek


def load_config() -> dict:
    # Zmienna CONFIG_JSON (zawartość config.json) ma pierwszeństwo przed plikiem -
    # wygodne na hostingach, gdzie nie ma jak dodać pliku poza repozytorium.
    raw = os.getenv("CONFIG_JSON")
    if raw:
        cfg = json.loads(raw)
    else:
        with CONFIG_PATH.open(encoding="utf-8") as f:
            cfg = json.load(f)
    cfg.setdefault("delete_original", True)
    cfg["inbox_channel_ids"] = {int(c) for c in cfg["inbox_channel_ids"]}
    cfg["tags"] = {
        emoji: {"name": t["name"], "channel_id": int(t["channel_id"])}
        for emoji, t in cfg["tags"].items()
    }
    return cfg


def is_video_attachment(att: discord.Attachment) -> bool:
    if att.content_type and att.content_type.startswith("video/"):
        return True
    return att.filename.lower().endswith(VIDEO_EXTENSIONS)


def has_video_link(text: str) -> bool:
    for match in URL_RE.finditer(text or ""):
        host = match.group(1).lower().split(":")[0]
        if any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS):
            return True
    return False


def is_video_message(message: discord.Message) -> bool:
    if any(is_video_attachment(a) for a in message.attachments):
        return True
    if any(e.type in ("video", "gifv") for e in message.embeds):
        return True
    return has_video_link(message.content)


class VideoSorter(discord.Client):
    def __init__(self, config: dict):
        intents = discord.Intents.default()
        intents.message_content = True  # trzeba włączyć też w Developer Portal
        super().__init__(intents=intents)
        self.config = config
        self._in_progress: set[int] = set()

    async def on_ready(self):
        log.info("Zalogowano jako %s", self.user)

    async def on_message(self, message: discord.Message):
        if message.author.id == self.user.id:
            return
        if message.channel.id not in self.config["inbox_channel_ids"]:
            return
        if not is_video_message(message):
            return
        await self._add_tag_reactions(message)

    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        # Embed linku pojawia się zwykle chwilę po wysłaniu wiadomości,
        # więc przy edycji sprawdzamy ponownie, czy to film.
        if payload.channel_id not in self.config["inbox_channel_ids"]:
            return
        message = payload.message
        if message.author.id == self.user.id or not is_video_message(message):
            return
        if any(r.me for r in message.reactions):
            return
        await self._add_tag_reactions(message)

    async def _add_tag_reactions(self, message: discord.Message):
        for emoji in self.config["tags"]:
            try:
                await message.add_reaction(emoji)
            except discord.HTTPException as exc:
                log.warning("Nie udało się dodać reakcji %s: %s", emoji, exc)

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if payload.user_id == self.user.id:
            return
        if payload.channel_id not in self.config["inbox_channel_ids"]:
            return
        tag = self.config["tags"].get(str(payload.emoji))
        if tag is None or payload.message_id in self._in_progress:
            return

        self._in_progress.add(payload.message_id)
        try:
            await self._move_video(payload, tag)
        except Exception:
            log.exception("Błąd podczas przenoszenia wiadomości %s", payload.message_id)
        finally:
            self._in_progress.discard(payload.message_id)

    async def _move_video(self, payload: discord.RawReactionActionEvent, tag: dict):
        source = self.get_channel(payload.channel_id) or await self.fetch_channel(payload.channel_id)
        message = await source.fetch_message(payload.message_id)
        if not is_video_message(message):
            return

        target = self.get_channel(tag["channel_id"]) or await self.fetch_channel(tag["channel_id"])
        me = target.guild.me
        needed = target.permissions_for(me)
        if not (needed.send_messages and needed.attach_files):
            log.error("Brak uprawnień do wysyłania na #%s", target.name)
            return

        # Zbieramy załączniki; te, które nie mieszczą się w limicie, zostają w oryginale.
        limit = target.guild.filesize_limit
        files, skipped, total = [], [], 0
        for att in message.attachments:
            if total + att.size <= limit and len(files) < 10:
                files.append(await att.to_file())
                total += att.size
            else:
                skipped.append(att.url)

        header = f"{payload.emoji} **{tag['name']}** · wrzucił(a) {message.author.mention}"
        body = (message.content or "")[:MAX_CONTENT]
        text = f"{header}\n{body}".strip()
        if skipped:
            text += "\n" + "\n".join(skipped)

        await target.send(
            text,
            files=files,
            allowed_mentions=discord.AllowedMentions.none(),
        )

        # Oryginał kasujemy tylko wtedy, gdy nic z niego nie zostało odsyłaczem do starego pliku.
        if self.config["delete_original"] and not skipped:
            try:
                await message.delete()
            except discord.Forbidden:
                log.warning("Brak uprawnienia Manage Messages - oryginał zostaje.")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ["DISCORD_TOKEN"]
    VideoSorter(load_config()).run(token, log_handler=None)


if __name__ == "__main__":
    main()
