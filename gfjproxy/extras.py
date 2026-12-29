"""Lorebook e plugins simples, ativados por codigos no Custom Prompt do JanitorAI."""

import json
import random
import re
from pathlib import Path

from .models import JaiMessage

LOREBOOK_FILE = Path(__file__).with_name("lorebook.json")
SCAN_MESSAGES = 4  # quantas mensagens recentes o lorebook le
MAX_ENTRIES = 6
EVENT_CHANCE = 0.15

TAG = re.compile(r"<(lorebook|eventos|cena|relacao|npcs|naofale|nocliches|noomniscience|realisticdialogue)>", re.IGNORECASE)

PLUGINS = {
    "cena": "End your reply with one short line: [Local | Time | Who is present | Current goal]. Stay consistent with the previous one.",
    "relacao": "Track how each character feels about {{user}}. Change it slowly and only through what happens in the story; show it in behavior, not numbers.",
    "npcs": "Side characters have their own goals and may act or speak on their own when it fits the scene.",
    "naofale": "Never write dialogue, actions, thoughts or decisions for {{user}}.",
    "nocliches": "Avoid cliches, stock phrases and repeated imagery or sentence patterns from earlier replies. Prefer specific, fresh details.",
    "noomniscience": "Each character knows only what they have seen, heard or been told. They cannot read thoughts or know hidden or off-scene information.",
    "realisticdialogue": "Write natural spoken dialogue that fits each character: contractions, interruptions, pauses and subtext, without speeches that explain every feeling.",
}
EVENT = "In this reply, introduce one unexpected event that fits the setting and tone and gives {{user}} something to react to."


def _lore(messages: list[JaiMessage]) -> list[str]:
    try:
        entries = json.loads(LOREBOOK_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"lorebook.json com problema: {e}")
        return []

    chat = [m for m in messages if m.role != "system"][-SCAN_MESSAGES:]
    text = "\n".join(m.content for m in chat).lower()

    found = []
    try:
        # formato SillyTavern: {"entries": {...}}; formato simples: [ ... ]
        if isinstance(entries, dict):
            entries = entries["entries"]
            if isinstance(entries, dict):
                entries = entries.values()
        for entry in entries:
            if entry.get("disable") or entry.get("enabled") is False:
                continue
            keys = entry.get("chaves") or entry.get("key") or entry.get("keys") or []
            body = entry.get("texto") or entry.get("content")
            if body and (
                entry.get("constant")
                or any(
                    re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", text)
                    for k in keys
                    if k
                )
            ):
                found.append((bool(entry.get("constant")), str(body)))
    except (KeyError, TypeError, AttributeError) as e:
        print(f"lorebook.json com formato errado: {e!r}")
    found.sort(key=lambda item: not item[0])  # entradas constantes primeiro
    return [body for _, body in found[:MAX_ENTRIES]]


def apply_extras(messages: list[JaiMessage], scan: bool = True) -> list[str]:
    """Le os codigos, remove-os do prompt e injeta o conteudo. Retorna os ativos."""
    active: list[str] = []
    for message in messages:
        if message.role == "assistant":
            continue
        active += [t.lower() for t in TAG.findall(message.content)]
        message.content = TAG.sub("", message.content)

    if not active or not scan:
        return []

    notes = [PLUGINS[name] for name in PLUGINS if name in active]
    if "eventos" in active and random.random() < EVENT_CHANCE:
        notes.append(EVENT)
    if "lorebook" in active and (lore := _lore(messages)):
        notes.append("World information (treat as true):\n" + "\n".join(lore))

    if notes:
        index = len(messages)
        if messages and messages[-1].role == "assistant":  # mantem o prefill no fim
            index -= 1
        content = "<system>\n" + "\n\n".join(notes) + "\n</system>"
        messages.insert(index, JaiMessage(role="user", content=content))

    return sorted(set(active))
