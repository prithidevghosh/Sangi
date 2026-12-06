"""YouTube tools accept a search phrase or a playback command; Android supplies receipts."""
import unicodedata

from .youtube_routines import ROUTINE_ACTIONS


ACTIONS = ("play", "search", "choose", "pause", "resume", "next", "previous", "status")
YOUTUBE_DECLARATION = {
    "name": "youtube",
    "description": "Search YouTube, play the first visible video for the requested song or topic, "
                   "or control the currently visible YouTube player. Preserve names in the user's language. "
                   "For a request to play a song, artist or genre (including laga do), use play directly. "
                   "Use search only when asked for choices or results. "
                   "Use choose with its one-based number for a row from the most recent search. "
                   "For a personal YouTube phrase use play_routine. When asked to teach a phrase, use teach_routine "
                   "for today's upload from the visible video's channel; set shared only if the user shared a channel. "
                   "Use forget_routine only on explicit request. After offer_latest, wait for a fresh affirmative reply "
                   "before accept_latest. Keep personal phrases exactly as taught, including their script. "
                   "Ask which song or topic if missing. Report only the returned observation.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": [*ACTIONS, *ROUTINE_ACTIONS]},
        "phrase": {"type": "STRING", "description": "User’s personal phrase, for teach/play/forget/accept_latest."},
        "shared": {"type": "BOOLEAN", "description": "True only to teach from a channel link explicitly shared into Sangi."},
        "number": {"type": "INTEGER", "description": "One-based result number, only for choose."},
        "query": {"type": "STRING", "description": "Song, artist, video name or topic for search/play."},
        "reply_language": {"type": "STRING", "description": "ISO code for the language the user spoke. A song's language does not determine the reply language."},
        "needs_details": {"type": "BOOLEAN", "description": "True if the user wants a title, options, explanation or other information in addition to controlling playback."},
    }, "required": ["action", "reply_language"]},
}

PLAYBACK_RECEIPTS = {
    "playing": {"en": "It's playing.", "hi": "चल रहा है।", "bn": "চলছে।"},
    "paused": {"en": "Paused.", "hi": "रोक दिया है।", "bn": "থামিয়ে দিয়েছি।"},
}


OUTCOMES = {
    "play": {"playing", "video_opened", "search_results", "ad_before_video"},
    "search": {"search_results"}, "choose": {"playing", "video_opened", "ad_before_video"},
    "pause": {"paused"}, "resume": {"playing"},
    "next": {"playing", "video_opened"}, "previous": {"playing", "video_opened"},
    "status": {"playing", "paused", "video_opened"},
}
MESSAGES = {
    "playing": "YouTube shows this video playing.",
    "paused": "YouTube shows this video paused.",
    "video_opened": "The video is open. I couldn't verify that playback started.",
    "ad_before_video": "YouTube opened the selected video and is showing an ad. I couldn’t verify playback of the video yet.",
    "search_results": "YouTube is showing results for the search.",
}
PROBLEMS = {
    "accessibility": "Please enable Sangi's Android accessibility service to use YouTube.",
    "unavailable": "I couldn’t open the YouTube app on this phone.",
    "control_unavailable": "I couldn’t verify that control in the YouTube player.",
    "unverified": "I couldn’t verify the requested action in YouTube.",
    "ad_playing": "YouTube is showing an ad. I couldn’t verify the requested player control.",
    "player_error": "YouTube showed a playback error for this video.",
}


def clean_text(value, limit):
    return (isinstance(value, str) and 0 < len(value.strip()) <= limit
            and not any(unicodedata.category(ch) in {"Cc", "Cs"} for ch in value))


async def youtube(args, command):
    action = args.get("action")
    if not isinstance(action, str) or action not in OUTCOMES:
        return {"ok": False, "message": "Which video or playback action would you like?"}
    request = {"action": action}
    if action == "choose":
        number = args.get("number")
        if type(number) is not int or not 1 <= number <= 4:
            return {"ok": False, "message": "Which of the listed videos would you like?"}
        request["number"] = number
    if action in {"play", "search"}:
        if not clean_text(args.get("query"), 200):
            return {"ok": False, "message": "What would you like to find on YouTube?"}
        request["query"] = args["query"].strip()
    result = await command("youtube", request)
    state = result.get("state")
    if result.get("ok") is not True or not isinstance(state, str) or state not in OUTCOMES[action]:
        code = result.get("reason")
        message = PROBLEMS.get(code, PROBLEMS["unverified"]) if isinstance(code, str) else PROBLEMS["unverified"]
        return {"ok": False, "state": "youtube_unverified", "message": message}
    if state == "search_results":
        titles = result.get("titles")
        if isinstance(titles, list) and 0 < len(titles) <= 4 and all(clean_text(t, 300) for t in titles):
            return {"ok": True, "state": state, "titles": titles, "message": MESSAGES[state]}
    elif clean_text(result.get("title"), 300):
        return {"ok": True, "state": state, "title": result["title"], "message": MESSAGES[state]}
    return {"ok": False, "state": "youtube_unverified", "message": PROBLEMS["unverified"]}
