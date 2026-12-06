"""Personal YouTube phrases refer to stable channel IDs and dated public uploads."""
import asyncio
from datetime import datetime, timezone
from html.parser import HTMLParser
import re
import unicodedata
from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import httpx

CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
INDIA = ZoneInfo("Asia/Kolkata")
ROUTINE_ACTIONS = ("teach_routine", "play_routine", "accept_latest", "forget_routine")


def phrase_key(value):
    if not isinstance(value, str) or len(value) > 120:
        return ""
    normalized = unicodedata.normalize("NFKC", value)
    if any(unicodedata.category(c) in {"Cc", "Cs"} for c in normalized):
        return ""
    return " ".join(normalized.casefold().split())


class ChannelPage(HTMLParser):
    channel_id = ""

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "link" and attributes.get("rel") == "canonical":
            link = attributes.get("href") or ""
            match = re.fullmatch(r"https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})", link)
            if match:
                self.channel_id = match[1]


def valid_handle(source):
    return (isinstance(source, str) and source.startswith("@") and 1 < len(source) <= 100
            and all(c in "_.-·" or unicodedata.category(c)[0] in "LMN" for c in source[1:]))


async def channel_id(source, client):
    if CHANNEL.fullmatch(source):
        return source
    if not valid_handle(source):
        raise ValueError("Unrecognized channel")
    page = ChannelPage()
    async with client.stream("GET", "https://www.youtube.com/" + quote(source, safe="@")) as response:
        response.raise_for_status()
        count = 0
        async for chunk in response.aiter_text():
            count += len(chunk)
            page.feed(chunk)
            if page.channel_id:
                return page.channel_id
            if count > 4_000_000:
                break
    raise ValueError("Public channel ID unavailable")


async def uploads(channel, client):
    if not CHANNEL.fullmatch(channel):
        raise ValueError("Invalid channel")
    res = await client.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": channel})
    res.raise_for_status()
    feed = ET.fromstring(res.content)
    author_url = feed.findtext(f"{ATOM}author/{ATOM}uri", "")
    if urlsplit(author_url).path != "/channel/" + channel or feed.tag != ATOM + "feed":
        raise ValueError("Wrong channel feed")
    name = feed.findtext(ATOM + "title", "").strip()
    entries = []
    for row in feed.findall(ATOM + "entry"):
        video_id = row.findtext(YT + "videoId", "")
        title = row.findtext(ATOM + "title", "").strip()
        if (row.findtext(YT + "channelId") != channel or not VIDEO.fullmatch(video_id)
                or not title or len(title) > 300):
            continue
        try:
            stamp = datetime.fromisoformat(row.findtext(ATOM + "published", "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if stamp.tzinfo is not None and stamp <= datetime.now(timezone.utc):
            entries.append((stamp, video_id, title))
    return name, sorted(entries, reverse=True)


class Routines:
    def __init__(self, store, device):
        self.store, self.device = store, device
        self.saved = {}
        self.offer = None

    async def load(self):
        self.saved = await asyncio.to_thread(self.store.youtube_routines, self.device)

    async def run(self, args, command, client, turn):
        action = args["action"]
        key = phrase_key(args.get("phrase"))
        if not key:
            return {"ok": False, "message": "What short phrase would you like to use?"}
        try:
            if action == "teach_routine":
                source = await command("youtube", {"action": "routine_source", "shared": args.get("shared") is True})
                ref = source.get("source")
                if source.get("ok") is not True or not isinstance(ref, str):
                    return {"ok": False, "message": "Open the video's YouTube watch page, or share its channel link to Teach Sangi a channel, then tell me the phrase."}
                channel = await channel_id(ref, client)
                name, _ = await uploads(channel, client)
                if not name:
                    raise ValueError("Channel name unavailable")
                routine = {"phrase": args["phrase"].strip(), "channel": channel, "name": name}
                if not await asyncio.to_thread(self.store.add_youtube_routine, self.device, key, routine):
                    return {"ok": False, "message": "That phrase is already saved. To change its channel, ask me to forget the phrase first."}
                self.saved[key] = routine
                return {"ok": True, "state": "routine_saved", "message": f"Saved “{routine['phrase']}” for today's upload from {name}."}
            routine = self.saved.get(key)
            if not routine:
                return {"ok": False, "message": "I couldn’t find that saved YouTube phrase."}
            if action == "forget_routine":
                await asyncio.to_thread(self.store.remove_youtube_routine, self.device, key)
                self.saved.pop(key, None)
                self.offer = None
                return {"ok": True, "state": "routine_removed", "message": "I forgot that YouTube phrase."}
            if action == "accept_latest":
                offered, self.offer = self.offer, None
                if not offered or offered[0] != key or offered[2] >= turn:
                    return {"ok": False, "message": "Ask me to check the saved channel for an episode first."}
                episode = offered[1]
            else:
                self.offer = None
                _, episodes = await uploads(routine["channel"], client)
                if not episodes:
                    return {"ok": False, "message": "There are no verifiable public uploads from this channel."}
                episode = episodes[0]
                date = episode[0].astimezone(INDIA).date()
                if date != datetime.now(INDIA).date():
                    self.offer = (key, episode, turn)
                    return {"ok": True, "state": "offer_latest", "title": episode[2],
                            "message": f"I found no upload from today on {routine['name']}. The latest is from {date}. Ask whether to play it and wait."}
            result = await command("youtube", {"action": "open_upload", "videoId": episode[1], "title": episode[2]})
            if (result.get("ok") is True and result.get("title") == episode[2]
                    and result.get("state") in {"playing", "video_opened"}
                    and valid_handle(result.get("source"))
                    and await channel_id(result["source"], client) == routine["channel"]):
                return {"ok": True, "state": result["state"], "title": episode[2],
                        "message": "Playback verified." if result["state"] == "playing" else "The video opened; playback was not verified."}
            return {"ok": False, "message": "I couldn’t verify that this channel’s episode was playing."}
        except (httpx.HTTPError, ValueError, ET.ParseError):
            return {"ok": False, "message": "I couldn’t verify the channel or its public uploads on YouTube."}
