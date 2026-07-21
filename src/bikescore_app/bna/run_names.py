"""Auto-generated unique run name support (adjective-adjective-animal combos)."""

from __future__ import annotations

import random
import sqlite3

ADJECTIVES: list[str] = [
    "amber", "bold", "breezy", "bright", "calm", "clever", "climbing",
    "coasting", "crisp", "daring", "eager", "early", "easy", "fair",
    "fierce", "gentle", "gliding", "golden", "grand", "happy", "keen",
    "lively", "lucky", "lunar", "mellow", "mighty", "nimble", "noble",
    "pedaling", "placid", "quiet", "radiant", "rapid", "rolling", "rosy",
    "scenic", "serene", "sharp", "silver", "sleek", "smooth", "solar",
    "steady", "strong", "sunny", "swift", "tender", "tidy", "tranquil",
    "vibrant", "vivid", "warm", "wild", "winding", "wise", "zesty",
    "zippy", "zenith", "azure", "coral", "dusky", "earthy",
]

ANIMALS: list[str] = [
    "antelope", "badger", "bear", "beaver", "bison", "bobcat", "crane",
    "deer", "eagle", "falcon", "finch", "fox", "gecko", "gopher",
    "grouse", "hare", "hawk", "heron", "ibis", "jackal", "jaguar",
    "jay", "kestrel", "kingfisher", "lemur", "loon", "lynx", "marmot",
    "merlin", "mink", "moose", "mule", "newt", "osprey", "otter",
    "owl", "panda", "pelican", "pigeon", "puma", "quail", "rabbit",
    "raven", "robin", "salamander", "seal", "skunk", "sparrow", "stork",
    "swan", "swift", "tanager", "teal", "tern", "thrush", "vole",
    "weasel", "wren", "yak", "zebra", "chipmunk", "coyote", "dingo",
    "egret", "ferret", "fulmar", "gannet", "grebe", "groundhog", "guillemot",
    "hamster", "lapwing", "martin", "nuthatch", "ocelot", "puffin", "redstart",
    "sandpiper", "snipe", "stonechat", "treecreeper", "warbler",
]


def generate_run_name(city_slug: str, conn: sqlite3.Connection) -> str:
    """Generate a unique run name in the form ``adj1-adj2-animal``.

    Tries up to 100 random combinations; if all collide, appends ``-2``,
    ``-3``, … to the last candidate until unique.
    """
    last_candidate = ""
    for _ in range(100):
        adj1 = random.choice(ADJECTIVES)
        adj2 = random.choice(ADJECTIVES)
        while adj2 == adj1:
            adj2 = random.choice(ADJECTIVES)
        animal = random.choice(ANIMALS)
        candidate = f"{adj1}-{adj2}-{animal}"
        last_candidate = candidate
        row = conn.execute(
            "SELECT 1 FROM run_manifests WHERE city_slug = ? AND name = ?",
            (city_slug, candidate),
        ).fetchone()
        if row is None:
            return candidate

    # Fallback: append numeric suffix
    suffix = 2
    while True:
        candidate = f"{last_candidate}-{suffix}"
        row = conn.execute(
            "SELECT 1 FROM run_manifests WHERE city_slug = ? AND name = ?",
            (city_slug, candidate),
        ).fetchone()
        if row is None:
            return candidate
        suffix += 1
