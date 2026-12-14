#!/usr/bin/env python3
"""Generate indexable Field Trip Kit venue pages + sitemap/robots.

Run from repo root:
  python3 scripts/generate_bdo_seo.py
  python3 scripts/generate_bdo_seo.py --sitemap-only

Outputs:
  static/field-pack/<venue-id>/index.html  (×N)
  static/sitemap.xml
  static/robots.txt
  static/field-pack/seo-venues.json        (machine list of URLs)

Sitemap <lastmod> is the newest git commit date (fallback: file mtime) of each
URL's source file — venue JSON for place pages, the HTML/JS/CSS that backs
hubs and cards. Redirect-only aliases are omitted. Public /printables/ pages
are included. `--sitemap-only` rewrites static/sitemap.xml without
regenerating pages. A rewrite drops <image:image> tags; re-run
scripts/image_seo.py and scripts/sitemap_lastmod_from_git.py afterwards.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from busyparent_agent.site import PUBLIC_SITE  # noqa: E402
from seo_page_copy import PAGE_COPY  # noqa: E402
from field_trip_blocks_v1 import with_field_trip_block  # noqa: E402
from busyparent_agent.url_aliases import (  # noqa: E402
    CARD_SLUG_ALIASES,
    PRINT_PATH,
    PRINT_TARGET,
    redirect_location,
)
from field_pack_card_kind import (  # noqa: E402
    HUB_SECTIONS,
    HUB_UNLISTED_SECTION_IDS,
    attraction_venue_attribution,
    card_kind,
    card_may_feature,
    card_shows_venue_attribution,
    group_cards_by_hub_section,
    hub_section_id,
)
from field_pack_kit_tier import (  # noqa: E402
    freshness_html,
    freshness_span_html,
    print_status_line,
    status_chip_html,
)
from animal_park_links import (  # noqa: E402
    animal_park_rail_html,
    animals_for_park,
    park_animals_html,
)
import card_sources  # noqa: E402  (citable-card pilot, 2026-10-26)
import hub_seo_ld  # noqa: E402  (hub JSON-LD, 2026-10-28)
from study_cards import (  # noqa: E402
    STUDY_QUIZ_H2,
    default_study_deck_for,
    study_deck_for as study_deck_for_level,
    study_talk_html,
    study_try_next_html,
    write_study_artifacts,
)
from scav_test_2026_11 import (  # noqa: E402
    BLOCK_SLUGS,
    COMPARISON_SLUGS,
    TEST_SLUGS,
    scav_top_block,
    scav_top_css_tag,
    scav_top_script_tag,
    sticky_single_print_html,
    MISSION_UI_TEST_VER,
)

FIELD = REPO / "static" / "field-pack"
VENUE_DATA_DIR = FIELD / "data" / "venues"
CHALLENGES_JSON = FIELD / "data" / "challenges.json"
WONDERS_JSON = FIELD / "data" / "wonders.json"
BONUS_HUNTS_JSON = FIELD / "data" / "bonus-hunts.json"
MISSION_ENGINE = FIELD / "js" / "mission" / "mission-engine.js"
STATIC = REPO / "static"
CATALOG_JS = FIELD / "js" / "catalog.js"
PLACES_JS = FIELD / "js" / "places-data.js"
SITE = PUBLIC_SITE
SITE_HOST = PUBLIC_SITE.split("://", 1)[-1]
BRAND_NAME = "KidZooKit"
CONTACT_MAIL = "ask@kidzookit.com"
# 2026-11-17: public contact moved to ask@kidzookit.com. The 10 scav test/comparison pages still
# byte-identical to the freeze keep the old address (it still receives mail) until they are next changed.
LEGACY_CONTACT_MAIL = "kidzookit@agentmail.to"


def apply_contact_guard(slug: str, html: str) -> str:
    from scav_test_2026_11 import COMPARISON_SLUGS, TEST_SLUGS, UNFROZEN_CHANGED_SLUGS

    if slug in (TEST_SLUGS | COMPARISON_SLUGS) - UNFROZEN_CHANGED_SLUGS:
        return html.replace(CONTACT_MAIL, LEGACY_CONTACT_MAIL)
    return html
TODAY = date.today().isoformat()

RESERVED = {
    "app.html",
    "css",
    "img",
    "index.html",
    "js",
    "photos",
    "places",
    "seo-venues.json",
    "zoos",
    "aquariums",
    "museums",
    "national-parks",
    "parks",
    "media",
    "cards",
}

# Type hub landings: path segment → filter + copy
# Shell tagline everywhere (places, hubs, cards, VFT). Static; do not animate.
HEADER_TAGLINE = "Watch it. Print it. Go find it."
CARD_HEADER_TAGLINE = HEADER_TAGLINE
VFT_HEADER_TAGLINE = HEADER_TAGLINE
OG_SHARE_IMAGE = f"{SITE}/field-pack/photos/sample-mission-dallas-zoo.jpg"
PARK_OG_IMAGE = f"{SITE}/field-pack/photos/np-hero-yellowstone.jpg"
# Brand / product home. Map explorer stays at /field-pack/ — do not point logo/title there.
HOME_HREF = "/start/"

# Dual-mode framing — at home stands alone; print is an optional visit companion.
# Classic sheet: 6 Find these + 3 Bonus (do not truncate the last bonus).
HUNT_TEASER_MAX = 9
# Place-page chrome is sparse: images + two short actions. Swap these strings
# only; templates read the constants. Do not reintroduce tutorial essays.
NAV_PLACES_SUB = "Map &amp; places"
NAV_CARDS_SUB = "Talk, photos &amp; Q&amp;A"
NAV_VFT_SUB = "Explore at home"
NAV_ABOUT_SUB = f"{BRAND_NAME} &amp; contact"
# Phase B More menu — same four doors as Start. Print is a side door, not here.
NAV_START_LABEL = "Start"
NAV_CARDS_LABEL = "Cards"
NAV_WATCH_LABEL = "Watch Live"
NAV_PLACES_LABEL = "Places"
NAV_ABOUT_LABEL = "About"
NAV_PRINTABLES_LABEL = "Printables"
NAV_PRINTABLES_HREF = "/printables/"
NAV_ABOUT_HREF = "/about/"

# Place-page primary actions (short). Card pages use CARD_* / CTA_PRINT / PLACE_VFT_CTA.
CTA_AT_HOME = "At home"
CTA_PRINT = "Print"
CTA_EXPLORE_HOME = "Explore at home"
CTA_PRINT_VISIT = CTA_PRINT
CTA_PRINT_VISIT_SHORT = CTA_PRINT
CTA_PRINT_CARD = "Print this card"
CTA_SETUP_HUNT = "Set up your hunt"
PRINT_SPEC = "US Letter or A4 · black & white is fine"
# Option A fork cards (replace At home / Print pair on place pages)
FORK_GOING_TITLE = "Going soon"
FORK_GOING_SUB = "Build and print your hunt"
FORK_GOING_CAPTION = ""  # fork: title + one sub; caption dropped
FORK_HOME_TITLE = "Not yet"
FORK_HOME_SUB = "Virtual zoo at home"
FORK_HOME_CAPTION = "Watch live · habitats and cams"
FORK_ALL_PLACES_LABEL = "All places"
CUSTOMIZE_SUMMARY_DEFAULT = "Customize — currently ages 5–8, half day, Classic"
HUNT_STYLE_CLASSIC_CAP = "find the animals"
HUNT_STYLE_BONUS_CAP = "find the animals, plus small extra challenges"
HUNT_STYLE_CHALLENGE_CAP = "harder observation tasks for older kids"
HUNT_STYLE_CHALLENGE_LABEL = "Challenge"
CARDS_PLAY_H1 = "Animal cards"
CARDS_PLAY_CTA = "Print from Watch"
CARDS_PLAY_BROWSE = "Browse all cards"
CARDS_PLAY_PRINT_HREF = PRINT_TARGET  # final URL, not the 301 alias
CARDS_HUB_TITLE = "Animal cards · KidZooKit"
CARDS_HUB_DESC = "Animal cards with talk prompts, photos, and Q&A."
CARDS_LANDING_CSS_VER = "105"
CARDS_EXPLORER_JS_VER = "9"
CTA_READY = "Open"
CTA_FIND = "Find"
# Map explorer (/field-pack/) — short title, no sales/FAQ essay. Do not redirect to /start/.
EXPLORER_H1 = "Find a Place to Explore with Kids"
EXPLORER_TITLE = "Find a Zoo, Aquarium, Museum or Park for Kids | KidZooKit"
EXPLORER_DESC = (
    "Find a zoo, aquarium, museum, or park to explore with kids. Animal cards, "
    "talk prompts, and printable hunts for each place. No signup."
)

HOME_SESSION_H2 = "Talk and cards for this place"
HOME_SESSION_LEAD = ""  # fork/cards already explain; no meta lead
HOME_SESSION_VFT = "Open Virtual Field Trip"
PLACE_VFT_CTA = "Virtual Field Trip"
CTA_WATCH_LIVE = "Watch Live"
# Card-page chrome — short labels. Do not reintroduce tutorial essays.
CARD_TALK_H2 = "Talk"
CTA_CARDS_HUB = "Cards"
CTA_CARD_PLACE = "Place"
HOME_EMPTY = "No cards for this place yet."
START_HERE_H2 = "Start here"
START_HERE_LEAD = ""
CTA_TALK_HOME = "Talk at home"
CTA_ADD_HUNT = "Add to hunt"
CTA_ZOO_CARDS = "This zoo's cards"
CTA_AQUARIUM_CARDS = "This aquarium's cards"
CTA_MUSEUM_CARDS = "This museum's cards"
CTA_PARK_CARDS = "This park's cards"
CTA_PLACE_CARDS = "This place's cards"
HOME_CARD_MORE = "Open card"
SHORTLIST_H2 = "More"
SHORTLIST_H2_REST = "More"
SHORTLIST_LEAD = ""
HUNT_H2 = "Hunt"
HUNT_BLOCK_P = ""
HUNT_EXAMPLES_SUMMARY = "Finds"
MISSION_DRAWER_H2 = CTA_SETUP_HUNT
MISSION_PRINT_BTN = CTA_PRINT
MISSION_FILTERS_HINT = ""
MISSION_HUNT_HINT = ""
PRINT_FALLBACK = ""
TYPE_HUB_LEAD = HOME_SESSION_LEAD

# Catalog outing template — same wording as FIELD_PACK_MISSIONS_* in catalog.js.
# Public cards use this 6-question set unless CARD_TALK_OVERRIDE has that card id.
# Do not invent new Q&A on this shared set. Per-card overrides are allowed.
OUTING_TALK_ANIMAL = (
    {
        "id": "food",
        "num": "1",
        "title": "Food detective",
        "question": "What do they eat?",
        "choices": ["Plants / leaves", "Meat", "Both", "Insects", "Fish", "Bamboo / special"],
        "multi": True,
        "key_field": "food",
        "open_note": "",
    },
    {
        "id": "home",
        "num": "2",
        "title": "Home map",
        "question": "Where is home?",
        "choices": ["Forest", "Water / wet", "Desert / dry", "Cold / snow", "Grassland", "Zoo / tank house"],
        "multi": True,
        "key_field": "home",
        "open_note": "",
    },
    {
        "id": "superpower",
        "num": "3",
        "title": "Superpower",
        "question": "What is their superpower?",
        "choices": ["Climb", "Swim", "Hide", "Run fast", "Stomp / strong", "Fly"],
        "multi": True,
        "key_field": "superpower",
        "open_note": "",
    },
    {
        "id": "grow",
        "num": "4",
        "title": "Grow up",
        "question": "Baby or grown-up?",
        "choices": ["Baby / young", "Grown-up", "Not sure yet"],
        "multi": False,
        "key_field": "",
        "open_note": "Your eyes decide — baby or grown-up from what you saw!",
    },
    {
        "id": "cam",
        "num": "5",
        "title": "Live check",
        "question": "Did we see one live?",
        "choices": ["Yes — at the place", "Yes — on a screen/cam", "Not today", "Want to try later"],
        "multi": True,
        "key_field": "",
        "open_note": "Your adventure — whatever is true for you!",
    },
    {
        "id": "teach",
        "num": "6",
        "title": "Teach time",
        "question": "I want to teach about…",
        "choices": ["Their food", "Their home", "Their body", "Baby / family", "A fun fact", "My photo"],
        "multi": True,
        "key_field": "",
        "open_note": "You pick what to teach a grown-up!",
    },
)

# Observation talk packs for cards that are not on a study deck yet.
# Study decks live in scripts/study_cards.py. Freshwater fish,
# polar bear, sea otter, American alligator, American bison,
# elk, puffin, clownfish, crab, cuttlefish, and eel
# ship Junior Ranger + Park Ranger + Zoologist.
# Jellyfish ships Junior Ranger + Park Ranger + Zoologist.
# Kelp forest ships Junior Ranger + Park Ranger + Zoologist.
# Manta ray ships Junior Ranger + Park Ranger + Zoologist.
# Octopus ships Junior Ranger + Park Ranger + Zoologist.
# Sea turtle ships Junior Ranger + Park Ranger + Zoologist.
# Seahorse ships Junior Ranger + Park Ranger + Zoologist.
# Starfish ships Junior Ranger + Park Ranger.
# Whale shark ships Junior Ranger + Park Ranger + Zoologist.
CARD_TALK_OVERRIDE: dict[str, tuple[dict, ...]] = {}

# Optional More talk on a card. Unused while lion ships the Easy study deck.
CARD_TALK_QA_OVERRIDE: dict[str, dict[str, str]] = {}

OUTING_TALK_EXHIBIT = (
    {
        "id": "try",
        "num": "1",
        "title": "I tried",
        "question": "What did I do here?",
        "choices": ["Climb", "Build / make", "Splash / water", "Pretend play", "Art / create", "Quiet look"],
        "multi": True,
        "key_field": "try",
        "open_note": "",
    },
    {
        "id": "body",
        "num": "2",
        "title": "My body",
        "question": "How did I move?",
        "choices": ["Ran / jumped", "Climbed high", "Used hands a lot", "Sat and focused", "Splashed", "Slow and careful"],
        "multi": True,
        "key_field": "body",
        "open_note": "",
    },
    {
        "id": "senses",
        "num": "3",
        "title": "Senses",
        "question": "What did I notice?",
        "choices": ["Colors", "Sounds", "Textures / touch", "Water", "Something funny", "Something new"],
        "multi": True,
        "key_field": "senses",
        "open_note": "",
    },
    {
        "id": "feel",
        "num": "4",
        "title": "Feelings",
        "question": "How did it feel?",
        "choices": ["Exciting", "Calm", "Tricky", "Proud", "Silly", "Not sure yet"],
        "multi": True,
        "key_field": "",
        "open_note": "All feelings are OK — this is your story!",
    },
    {
        "id": "again",
        "num": "5",
        "title": "Again?",
        "question": "Would I do this again?",
        "choices": ["Yes — favorite!", "Yes — once more", "Maybe later", "No thanks"],
        "multi": False,
        "key_field": "",
        "open_note": "Your choice!",
    },
    {
        "id": "teach",
        "num": "6",
        "title": "Teach time",
        "question": "I want to teach about…",
        "choices": ["How to play here", "What I built", "A funny moment", "A tip for next time", "My favorite part", "A photo"],
        "multi": True,
        "key_field": "",
        "open_note": "You pick what to teach a grown-up!",
    },
)

SEO_CSS_VER = "37"
CARD_SEO_CSS_VER = "38"
LANDING_CSS_VER = "105"
LANDING_MAP_JS_VER = "89"
LANDING_HOOK_JS_VER = "39"
STYLES_CSS_VER = "45"
CATALOG_JS_VER = "41"
SHELL_CSS_VER = 13
SHELL_JS_VER = "8"
# /shell/qr-welcome.js (QR-scan next-step strip + printable_download). Hubs that
# printed QR codes land on must keep loading it when they are regenerated.
QR_WELCOME_JS_VER = "4"
QR_WELCOME_TYPE_LANDINGS = ("zoos",)


def qr_welcome_tag(defer: bool = False) -> str:
    d = " defer" if defer else ""
    return f'<script src="/shell/qr-welcome.js?v={QR_WELCOME_JS_VER}"{d}></script>'
PRINT_KIT_JS_VER = "25"
STUDY_CARD_JS_VER = "24"
STUDY_CARD_CSS_VER = "21"
STUDY_CARDS_DATA_JS_VER = "12"
VIEWPORT = "width=device-width, initial-scale=1, viewport-fit=cover"
MISSION_CSS_VER = "23"
FP_ANALYTICS_JS_VER = "2"
MISSION_UI_JS_VER = "23"
# K4 (2026-11-20): one print dialog per quick double tap. Round 2 (2026-11-20, Heymant: "The freeze is
# gone"): the 10 formerly frozen scavenger-hunt pages get the tag too, so the skip list is empty.
PRINT_GUARD_TAG = '<script src="/field-pack/js/print-guard-v1.js?v=1"></script>\n  '
PRINT_GUARD_SKIP: frozenset[str] = frozenset()

# Landing catalog seeds (T5) — review in POLISH-TASKS completion notes
FEATURED_CARD_IDS = (
    "african-lion",
    "shark",
    "sci-dinosaur",
    "reticulated-giraffe",
    "octopus",
    "sci-rocket",
    "giant-panda",
    "jellyfish",
    "cm-makery",
    "african-elephant",
    "clownfish",
    "sea-turtle",
)
FEATURED_BY_GROUP = {
    "wildlife": (
        "african-lion",
        "reticulated-giraffe",
        "giant-panda",
        "african-elephant",
        "western-lowland-gorilla",
        "sumatran-tiger",
        "nile-hippo",
        "african-penguin",
        "caribbean-flamingo",
        "asian-small-clawed-otter",
        "cheetah",
        "chimpanzee",
    ),
    "sealife": (
        "shark",
        "octopus",
        "jellyfish",
        "clownfish",
        "sea-turtle",
        "stingray",
        "seahorse",
        "eel",
        "crab",
        "starfish",
        "freshwater-fish",
    ),
    "attractions": (
        "sci-rocket",
        "sci-dinosaur",
        "cm-makery",
        "sci-hands-on",
        "sci-mammal-hall",
        "sci-planet",
        "sci-rainforest",
        "cm-art-lab",
        "cm-imaginarium",
        "sci-astronaut",
        "cm-woven",
        "sci-aquarium-zone",
    ),
}
POPULAR_VENUE_IDS = (
    "dallas-zoo",
    "san-diego-zoo",
    "bronx-zoo",
    "national-zoo",
    "georgia-aquarium",
    "monterey-bay-aquarium",
    "amnh",
    "childrens-museum-perot",
    "yellowstone",
    "grand-canyon",
    "yosemite",
    "zion",
)

TYPE_LANDINGS = [
    {
        "path": "zoos",
        "kind": "zoo",
        "nav": "Zoos",
        "title": "Zoos for Kids — Cards & Printable Hunts · KidZooKit",
        "h1": "Zoos",
        "blurb": TYPE_HUB_LEAD,
        # SERP only. Visible type-lead stays empty (sparse hub chrome).
        "description": (
            "Zoo pages for kids: animal cards, talk prompts, and a printable hunt "
            "for each place, at home or on a visit — KidZooKit."
        ),
        "map_type": "zoo",
        "pitch": "",
    },
    {
        "path": "aquariums",
        "kind": "aquarium",
        "nav": "Aquariums",
        "title": "Aquariums · KidZooKit",
        "h1": "Aquariums",
        "blurb": TYPE_HUB_LEAD,
        "map_type": "aquarium",
        "pitch": "",
    },
    {
        "path": "museums",
        "kind": "museum",
        "nav": "Museums",
        "title": "Museums for Kids: Talk Prompts & Printable Hunts | KidZooKit",
        "h1": "Museums",
        "blurb": TYPE_HUB_LEAD,
        "description": (
            "Museums for kids: dinosaur halls, rockets, hands-on science and children's museums like AMNH, Perot and Air and Space. Talk prompts and printable hunts."
        ),
        "map_type": "museum",
        "pitch": "",
    },
    {
        "path": "national-parks",
        "kind": "park",
        "nav": "Parks",
        "title": "Parks · KidZooKit",
        "h1": "Parks",
        "blurb": TYPE_HUB_LEAD,
        "map_type": "park",
        "pitch": "",
    },
]

for _t in TYPE_LANDINGS:
    _c = PAGE_COPY.get(f"/field-pack/{_t['path']}/")
    if _c:
        _t["title"] = _c["title"]
        _t["h1"] = _c["h1"]
        _t["description"] = _c["description"]
        _t["blurb"] = _c["intro"]  # rendered as the visible type-lead under the H1


def venue_type_kind(v: dict) -> str:
    """Map venue/place type → zoo | aquarium | museum | park | other."""
    raw = str(v.get("type") or v.get("placeType") or "").lower().strip()
    t = raw.replace("-", "_").replace(" ", "_")
    # Short catalog codes first
    if t in ("aq",) or "aquarium" in t:
        return "aquarium"
    if t in ("national_park", "park") or "national_park" in t:
        return "park"
    if t in ("safari_zoo",) or "safari" in t:
        return "zoo"
    if t in ("zoo", "zoo_aq") or t.endswith("_zoo") or t.startswith("zoo"):
        return "zoo"
    if t in (
        "sci",
        "nh",
        "cm",
        "sci_aq",
        "science",
        "natural_history",
        "childrens_museum",
        "space",
    ) or any(
        x in t
        for x in (
            "museum",
            "science",
            "natural",
            "history",
            "children",
            "space",
            "air",
        )
    ):
        return "museum"
    return "other"

TYPE_PHRASE = {
    "zoo": ("zoo", "animals", "scavenger hunt"),
    "safari_zoo": ("safari park", "animals", "scavenger hunt"),
    "zoo_aq": ("zoo and aquarium", "animals", "scavenger hunt"),
    "aquarium": ("aquarium", "sea life", "scavenger hunt"),
    "aq": ("aquarium", "sea life", "scavenger hunt"),
    "sci_aq": ("science museum and aquarium", "exhibits", "scavenger hunt"),
    "childrens_museum": ("children's museum", "play zones", "scavenger hunt"),
    "cm": ("children's museum", "play zones", "scavenger hunt"),
    "science": ("science museum", "exhibits", "scavenger hunt"),
    "sci": ("science museum", "exhibits", "scavenger hunt"),
    "natural_history": ("natural history museum", "exhibits", "scavenger hunt"),
    "nh": ("natural history museum", "exhibits", "scavenger hunt"),
    "space": ("space center", "exhibits", "scavenger hunt"),
    "national_park": ("national park", "trails and overlooks", "scavenger hunt"),
    "park": ("national park", "trails and overlooks", "scavenger hunt"),
}


def place_cards_cta(kind: str) -> str:
    """Footer / secondary link — zoo only when the venue kind is a zoo."""
    return {
        "zoo": CTA_ZOO_CARDS,
        "aquarium": CTA_AQUARIUM_CARDS,
        "museum": CTA_MUSEUM_CARDS,
        "park": CTA_PARK_CARDS,
    }.get((kind or "").strip().lower(), CTA_PLACE_CARDS)


def esc(s: str) -> str:
    return (
        str(s or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def nav_more_menu_html(*, current: str = "") -> str:
    """Shared More menu — Start, Cards, Watch Live, Places, About. No Dinner, no print.
    Button is a three-line hamburger (aria-label Open menu); no 1Less mark in shell.
    """

    def item(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if current == key else ""
        return f'<a href="{href}"{cur} role="menuitem">{label}</a>'

    return f"""      <div class="shell-more-wrap">
        <button type="button" class="shell-more" aria-expanded="false" aria-haspopup="true" aria-controls="shell-menu" aria-label="Open menu">
          <span class="shell-more-bars" aria-hidden="true"><span></span><span></span><span></span></span>
        </button>
        <div id="shell-menu" class="shell-menu" hidden role="menu">
          {item(HOME_HREF, NAV_START_LABEL, "start")}
          {item("/field-pack/cards/", NAV_CARDS_LABEL, "cards")}
          {item("/field-pack/virtual-field-trip/", NAV_WATCH_LABEL, "vft")}
          {item("/field-pack/", NAV_PLACES_LABEL, "places")}
          {item(NAV_PRINTABLES_HREF, NAV_PRINTABLES_LABEL, "printables")}
          {item(NAV_ABOUT_HREF, NAV_ABOUT_LABEL, "about")}
        </div>
      </div>"""


_CATALOG_DEPTH: dict[str, dict] | None = None
_VFT_BY_CARD: dict[str, dict] | None = None


def load_catalog_depth() -> dict[str, dict]:
    """FIELD_PACK_CATALOG entries with talk keys + links. No new facts."""
    script = r"""
const fs = require('fs');
const vm = require('vm');
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const cat = ctx.window.FIELD_PACK_CATALOG || {};
const out = {};
for (const [id, it] of Object.entries(cat)) {
  if (!it || !it.name) continue;
  out[id] = {
    id,
    name: it.name,
    emoji: it.emoji || '',
    photo: String(it.photo || ''),
    photoPosition: String(it.photoPosition || it.photoFocus || ''),
    blurb: String(it.blurb || it.one_liner || ''),
    key: it.key && typeof it.key === 'object' ? it.key : {},
    links: it.links && typeof it.links === 'object' ? it.links : {},
    packTemplate: it.packTemplate || (String(id).startsWith('cm-') || String(id).startsWith('sci-') ? 'exhibits' : 'animals'),
  };
}
process.stdout.write(JSON.stringify(out));
"""
    raw = subprocess.check_output(["node", "-e", script, str(CATALOG_JS)], text=True)
    return json.loads(raw)


def catalog_depth() -> dict[str, dict]:
    global _CATALOG_DEPTH
    if _CATALOG_DEPTH is None:
        try:
            _CATALOG_DEPTH = load_catalog_depth()
        except Exception:
            _CATALOG_DEPTH = {}
    return _CATALOG_DEPTH


def habitat_films(entry: dict | None) -> list[dict]:
    """Same shapes as virtual-venue.js habitatFilms: videos[] first, else singular video."""
    entry = entry or {}
    videos = entry.get("videos")
    if isinstance(videos, list):
        listed = [v for v in videos if isinstance(v, dict) and str(v.get("url") or "").strip()]
        if listed:
            return listed
    video = entry.get("video")
    if isinstance(video, dict) and str(video.get("url") or "").strip():
        return [video]
    return []


def vft_cam_fields(entry: dict | None) -> tuple[str, str, str]:
    cam = entry.get("cam") if isinstance(entry, dict) else None
    if not isinstance(cam, dict):
        cam = {}
    return (
        str(cam.get("url") or "").strip(),
        str(cam.get("embed") or "").strip(),
        str(cam.get("camLabel") or "").strip(),
    )


def vft_record_from_entry(entry: dict, tab: str, *, library_only: bool = False) -> dict | None:
    cid = str(entry.get("cardId") or entry.get("id") or "").strip()
    if not cid:
        return None
    films = habitat_films(entry)
    film = films[0] if films else {}
    cam_url, cam_embed, cam_label = vft_cam_fields(entry)
    hid = str(entry.get("id") or cid)
    return {
        "tab": tab,
        "habitat_id": hid,
        "label": entry.get("label") or "",
        "cam_url": cam_url,
        "cam_embed": cam_embed,
        "cam_label": cam_label,
        "film_url": str(film.get("url") or "").strip(),
        "film_title": str(film.get("title") or "").strip(),
        "vft_href": f"/field-pack/virtual-field-trip/?tab={esc(tab)}#habitat={esc(hid)}",
        "library_only": library_only,
    }


def _fill_missing_vft_fields(dst: dict, src: dict) -> None:
    """Copy playable/attribution fields the default habitat left blank. Do not overwrite."""
    for key in ("film_url", "film_title", "cam_url", "cam_embed", "cam_label"):
        if not str(dst.get(key) or "").strip() and str(src.get(key) or "").strip():
            dst[key] = src[key]


def load_vft_by_card() -> dict[str, dict]:
    """Index Virtual Field Trip habitats + zoo/aquarium film libraries by cardId.

    Default venue JSON wins. Film libraries add picker/bench animals (koala, etc.)
    and fill missing film/cam fields. Cams/films only if already sourced.
    """
    out: dict[str, dict] = {}
    vdir = FIELD / "data" / "virtual-venues"
    files = (
        "virtual-zoo.json",
        "virtual-aquarium.json",
        "virtual-nhm.json",
        "virtual-science.json",
        "virtual-parks.json",
    )
    for name in files:
        path = vdir / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        tab = str(data.get("tab") or data.get("kind") or "").strip()
        for h in data.get("habitats") or []:
            rec = vft_record_from_entry(h, tab, library_only=False)
            if not rec:
                continue
            cid = str(h.get("cardId") or h.get("id") or "").strip()
            if not cid or cid in out:
                continue
            out[cid] = rec
    lib_files = (
        ("zoo-film-library.json", "zoo"),
        ("aquarium-film-library.json", "aquarium"),
    )
    for name, tab in lib_files:
        path = vdir / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for card in data.get("cards") or []:
            rec = vft_record_from_entry(card, tab, library_only=True)
            if not rec:
                continue
            cid = str(card.get("cardId") or "").strip()
            if not cid:
                continue
            if cid in out:
                _fill_missing_vft_fields(out[cid], rec)
            else:
                out[cid] = rec
    return out


def vft_by_card() -> dict[str, dict]:
    global _VFT_BY_CARD
    if _VFT_BY_CARD is None:
        _VFT_BY_CARD = load_vft_by_card()
    return _VFT_BY_CARD


def enrich_item(it: dict) -> dict:
    """Merge catalog DEPTH + VFT onto a shortlist/card item. Never invent facts."""
    cid = str(it.get("id") or "").strip()
    depth = catalog_depth().get(cid) or {}
    out = dict(it)
    if depth.get("key") and not out.get("key"):
        out["key"] = depth["key"]
    if depth.get("links") and not out.get("links"):
        out["links"] = depth["links"]
    if depth.get("photo") and not out.get("photo"):
        out["photo"] = depth["photo"]
    if depth.get("photoPosition") and not out.get("photoPosition"):
        out["photoPosition"] = depth["photoPosition"]
    if depth.get("blurb") and not _card_blurb(out.get("blurb") or ""):
        if not out.get("blurb"):
            out["blurb"] = depth.get("blurb") or ""
    if depth.get("emoji") and not out.get("emoji"):
        out["emoji"] = depth["emoji"]
    if depth.get("name") and not out.get("name"):
        out["name"] = depth["name"]
    out["packTemplate"] = out.get("packTemplate") or depth.get("packTemplate") or "animals"
    out["vft"] = vft_by_card().get(cid) or {}
    if it.get("qa_card") and not out.get("qa_card"):
        out["qa_card"] = it["qa_card"]
    return out


def is_generic_notice_qa(question: str, answer: str) -> bool:
    """Venue stubs like “What did you notice about X?” are not full Q&A."""
    q = (question or "").strip().lower()
    a = (answer or "").strip().lower()
    if q.startswith("what did you notice about"):
        return True
    if "tell a grown-up one thing you saw" in a:
        return True
    return False


def _key_values(key: dict, field: str) -> set[str]:
    raw = (key or {}).get(field)
    if isinstance(raw, list):
        return {str(x).strip() for x in raw if str(x).strip()}
    val = str(raw or "").strip()
    return {val} if val else set()


def outing_missions_for(item: dict) -> tuple[dict, ...]:
    cid = str(item.get("id") or "").strip()
    override = CARD_TALK_OVERRIDE.get(cid)
    if override:
        return override
    pt = str(item.get("packTemplate") or "")
    key = item.get("key") or {}
    if pt == "exhibits" or any(k in key for k in ("try", "body", "senses")):
        return OUTING_TALK_EXHIBIT
    return OUTING_TALK_ANIMAL


def card_talk_qa_for(item: dict) -> dict[str, str]:
    """Per-card More talk, then any real qa already on the item."""
    cid = str(item.get("id") or "").strip()
    override = CARD_TALK_QA_OVERRIDE.get(cid) or {}
    q, a = str(override.get("question") or "").strip(), str(override.get("answer") or "").strip()
    if q and a:
        return {"question": q, "answer": a}
    qa = item.get("qa_card") or {}
    if not isinstance(qa, dict):
        return {}
    q, a = str(qa.get("question") or "").strip(), str(qa.get("answer") or "").strip()
    if q and a and not is_generic_notice_qa(q, a):
        return {"question": q, "answer": a}
    return {}


def _mission_hints(m: dict, key: dict) -> set[str]:
    field = m.get("key_field") or ""
    raw = _key_values(key, field) if field else set()
    aliases = m.get("key_aliases") or {}
    out = set(raw)
    for src, dest in aliases.items():
        if src in raw and dest:
            out.add(str(dest))
    return out


def real_extra_qa_pairs(item: dict) -> list[tuple[str, str]]:
    """Card override or venue qa_card when it is not a notice stub. VFT stops own no facts."""
    pairs: list[tuple[str, str]] = []
    qa = card_talk_qa_for(item)
    q, a = str(qa.get("question") or "").strip(), str(qa.get("answer") or "").strip()
    if q and a:
        pairs.append((q, a))
    return pairs


def real_extra_qa_html(item: dict, *, heading: str = "More talk") -> str:
    bits = [f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in real_extra_qa_pairs(item)]
    if not bits:
        return ""
    return (
        f'<div class="seo-talk-qa">'
        f"<h3>{heading}</h3>"
        f"<dl>{''.join(bits)}</dl>"
        f"</div>"
    )


def outing_talk_html(item: dict) -> str:
    """On-screen outing talk. A study deck wins over CARD_TALK_OVERRIDE."""
    deck = default_study_deck_for(str(item.get("id") or "").strip())
    if deck:
        return study_talk_html(deck, heading=STUDY_QUIZ_H2)
    key = item.get("key") or {}
    cards: list[str] = []
    for m in outing_missions_for(item):
        hints = _mission_hints(m, key)
        choices = []
        for label in m["choices"]:
            on = label in hints
            choices.append(
                f'<button type="button" class="choice" data-choice="{esc(label)}" '
                f'aria-pressed="{"true" if on else "false"}">'
                f'<span class="dot" aria-hidden="true"></span>'
                f"<span>{esc(label)}</span></button>"
            )
        note = f'<p class="card-talk-note">{esc(m["open_note"])}</p>' if m.get("open_note") else ""
        n_choices = len(m["choices"])
        cards.append(
            f'<section class="mission card-talk-q" data-mission="{esc(m["id"])}">'
            f'<div class="mission-head"><span class="badge">{esc(m["num"])}</span>'
            f'<p class="mission-title">{esc(m["title"])}</p></div>'
            f'<h3 class="mission-q">{esc(m["question"])}</h3>'
            f'<div class="choices" data-multi="{"1" if m.get("multi") else "0"}" '
            f'data-count="{n_choices}">'
            f"{''.join(choices)}</div>{note}</section>"
        )
    extra = real_extra_qa_html(item)
    return (
        f'<section class="card-talk-pack" aria-label="{esc(CARD_TALK_H2)}">'
        f'<h2 class="card-talk-h">{esc(CARD_TALK_H2)}</h2>'
        f'<div class="mission-grid">{"".join(cards)}</div>'
        f"{extra}</section>"
    )


def is_place_site_url(url: str) -> bool:
    """Zoo / aquarium / museum homepage — not a kid encyclopedia page."""
    host = (urlparse(url or "").hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(tok in host for tok in ("zoo", "aquarium", "museum"))



_PHOTO_SOURCE_BY_HOST = {
    "kids.nationalgeographic.com": "National Geographic Kids",
    "www.nationalgeographic.com": "National Geographic",
    "nationalgeographic.com": "National Geographic",
    "www.perotmuseum.org": "Perot Museum",
    "perotmuseum.org": "Perot Museum",
    "spaceplace.nasa.gov": "NASA Space Place",
    "www.exploratorium.edu": "Exploratorium",
    "exploratorium.edu": "Exploratorium",
    "www.sciencebuddies.org": "Science Buddies",
    "sciencebuddies.org": "Science Buddies",
    "www.nasa.gov": "NASA",
    "nasa.gov": "NASA",
    "airandspace.si.edu": "Air and Space Museum",
    "mars.nasa.gov": "NASA Mars",
    "scijinks.gov": "SciJinks",
}


def pictures_link_label(url: str, explicit: str = "") -> str:
    """Outbound photos CTA: name the source, never a bare unlabeled Photos.

    Explicit catalog picturesLabel wins (e.g. Christmas Island honesty).
    Otherwise derive a readable source from the host.
    """
    custom = str(explicit or "").strip()
    if custom and custom.lower() != "photos":
        return custom
    host = (urlparse(url or "").hostname or "").lower()
    source = _PHOTO_SOURCE_BY_HOST.get(host)
    if not source and host.startswith("www."):
        source = _PHOTO_SOURCE_BY_HOST.get(host[4:])
    if not source:
        bare = host[4:] if host.startswith("www.") else host
        if bare:
            source = bare.split(".")[0].replace("-", " ").title()
        else:
            source = "this source"
    return f"More photos at {source}"


def map_webp(img: str, width: int) -> str:
    """Smaller webp twin of a committed /field-pack/media/maps/<slug>.jpg (2026-11-20), else the jpg itself.

    ``<slug>-640-v1.webp`` is the page thumbnail, ``<slug>-1400-v1.webp`` the enlarged view. The jpg stays for
    print (print-maps.js, venue-data print_map) and as the og/fallback file.
    """
    prefix = "/field-pack/media/maps/"
    if not img.startswith(prefix) or not img.endswith(".jpg") or width not in (640, 1400):
        return img
    twin = f"{img[:-4]}-{width}-v1.webp"
    return twin if (FIELD / twin[len("/field-pack/"):]).is_file() else img


_MAP_THUMB_RE = re.compile(r'(<img class="seo-map-thumb" src=")(/field-pack/media/maps/[a-z0-9-]+\.jpg)(")')
_MAP_PREVIEW_RE = re.compile(r'(<img src=")(/field-pack/media/maps/[a-z0-9-]+\.jpg)(" alt="Enlarged visitor map")( width="\d+" height="\d+")?')


def add_map_webp(html: str) -> str:
    """Point a committed venue page's map thumbnail and enlarged view at the webp twins. Idempotent."""
    html = _MAP_THUMB_RE.sub(lambda m: m.group(1) + map_webp(m.group(2), 640) + m.group(3), html)

    def preview(m):
        src = map_webp(m.group(2), 1400)
        attrs = m.group(4) or ""
        if attrs and src != m.group(2):
            attrs = _local_img_size_attrs(src) or attrs
        return m.group(1) + src + m.group(3) + attrs

    return _MAP_PREVIEW_RE.sub(preview, html)


def write_map_webp() -> int:
    """``--map-webp``: patch every committed venue page without regenerating it."""
    n = 0
    for path in sorted((STATIC / "field-pack").glob("*/index.html")):
        html = path.read_text(encoding="utf-8")
        new = add_map_webp(html)
        if new != html:
            path.write_text(new, encoding="utf-8")
            n += 1
    print(f"  map webp twins linked on {n} venue pages")
    return 0


def _local_img_size_attrs(src: str) -> str:
    """' width="W" height="H"' for a local /field-pack/ image (2026-10-29 CLS hint); '' if unknown."""
    try:
        if not str(src).startswith("/field-pack/"):
            return ""
        from PIL import Image  # optional; skip size hints when Pillow is missing

        f = FIELD / str(src).split("?")[0][len("/field-pack/"):]
        with Image.open(f) as im:
            w, h = im.size
        return f' width="{w}" height="{h}"'
    except Exception:
        return ""


def card_pictures_link_html(item: dict, *, btn_class: str = "btn btn-secondary card-page-photos") -> str:
    """Outbound Photos CTA for the card action row (labeled source from #290)."""
    links = item.get("links") or {}
    pics = str(links.get("pictures") or "").strip()
    if not pics:
        return ""
    pics_label = pictures_link_label(
        pics, str(links.get("picturesLabel") or "").strip()
    )
    return (
        f'<a class="{btn_class}" href="{esc(pics)}" target="_blank" '
        f'rel="noopener noreferrer">{esc(pics_label)}</a>'
    )


def catalog_more_links_html(
    item: dict, *, shared: bool = False, allow_cam: bool = True, include_pictures: bool = True
) -> str:
    """Photos / learn-more from catalog.links. Prefer VFT cam over catalog cam.

    Shared animal / sea-life cards drop a hardcoded home-zoo Learn more.
    Kit-aware Learn more is filled in from ?from= / referrer (see card page JS).
    Card pages pass allow_cam=False — never fall back to an outbound zoo cam.
    Card pages also pass include_pictures=False — Photos lives in the action row.
    """
    links = item.get("links") or {}
    vft = item.get("vft") or {}
    bits: list[str] = []
    if allow_cam and not vft.get("cam_url"):
        cam = str(links.get("cam") or "").strip()
        if cam:
            bits.append(
                f'<a class="btn btn-ghost" href="{esc(cam)}" target="_blank" rel="noopener noreferrer">Live cam</a>'
            )
    pics = str(links.get("pictures") or "").strip()
    if include_pictures and pics:
        pics_label = pictures_link_label(
            pics, str(links.get("picturesLabel") or "").strip()
        )
        bits.append(
            f'<a class="btn btn-ghost" href="{esc(pics)}" target="_blank" rel="noopener noreferrer">{esc(pics_label)}</a>'
        )
    more = str(links.get("more") or "").strip()
    if shared and more and is_place_site_url(more):
        more = ""
    if more:
        bits.append(
            f'<a class="btn btn-ghost" href="{esc(more)}" target="_blank" rel="noopener noreferrer">Learn more</a>'
        )
    elif shared:
        bits.append(
            '<a class="btn btn-ghost card-learn-more" href="/field-pack/" hidden target="_blank" rel="noopener noreferrer">All places</a>'
        )
    if not bits:
        return ""
    return f'<div class="action-row detail-links detail-links-quiet no-print">{"".join(bits)}</div>'


def venue_real_qa_for_card(cid: str, vid: str) -> dict:
    """Real qa_card from this card’s home venue JSON, if it is not a notice stub."""
    if not cid or not vid:
        return {}
    mv = load_mission_venue(vid)
    if not mv:
        return {}
    for it in mv.get("items") or []:
        if (it.get("catalog_id") or "").strip() != cid:
            continue
        qa = it.get("qa_card") or {}
        if not isinstance(qa, dict):
            return {}
        q, a = str(qa.get("question") or ""), str(qa.get("answer") or "")
        if q and a and not is_generic_notice_qa(q, a):
            return {"question": q, "answer": a}
        return {}
    return {}


def cousin_source_from_label(label: str) -> str:
    """Named zoo/park already in a VFT/catalog cam or film label. Never invent."""
    t = (label or "").strip()
    if not t:
        return ""
    m = re.search(r"\bat (?:the )?(.+)$", t, flags=re.I)
    if m:
        src = m.group(1).strip(" .")
        if src:
            return src
    if " · " in t:
        src = t.split(" · ", 1)[1].strip(" .")
        if src:
            return src
    return ""


def card_watch_cta_label(vft: dict | None) -> str:
    """Action-row label. “Watch live” only when an in-page cam embed exists.

    A cam_label without cam_embed is not a live door (library films often
    still name a zoo cam). Those stay “Watch film…”. The habitat deep-link
    is unchanged.
    """
    vft = vft or {}
    if str(vft.get("cam_embed") or "").strip():
        cam_src = cousin_source_from_label(vft.get("cam_label") or "")
        if cam_src:
            return f"Watch live at {cam_src}"
        return CTA_WATCH_LIVE
    film_src = cousin_source_from_label(vft.get("film_title") or "")
    if film_src:
        return f"Watch film from {film_src}"
    if str(vft.get("film_url") or "").strip() or str(vft.get("film_title") or "").strip():
        return "Watch film"
    return "Watch film"


def is_youtube_url(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host in {"youtube.com", "youtu.be", "m.youtube.com", "youtube-nocookie.com"}


def vft_has_inpage_media(vft: dict | None) -> bool:
    """True when VFT can play a film or an in-page cam embed — not an outbound zoo URL."""
    vft = vft or {}
    if str(vft.get("film_url") or "").strip():
        return True
    if str(vft.get("cam_embed") or "").strip():
        return True
    return False


def vft_can_watch_live(vft: dict | None) -> bool:
    """Watch Live when the in-page player can open this animal.

    Tour habitats and zoo/aquarium film-library overlays qualify when
    they have a film or cam embed. virtual-venue.js
    ``ensureDeepLinkHabitat`` injects library cards on ``#habitat=``
    deep links (manta-ray, american-bison, and other film-library
    entries).
    """
    return vft_has_inpage_media(vft)


def card_watch_href(vft: dict | None) -> str:
    """Same-tab Watch Live door with this animal pre-selected on canonical VFT."""
    vft = vft or {}
    hid = str(vft.get("habitat_id") or "").strip()
    if not hid:
        return ""
    tab = str(vft.get("tab") or "").strip()
    if tab:
        return f"/field-pack/virtual-field-trip/?tab={esc(tab)}&from=card#habitat={esc(hid)}"
    href = str(vft.get("vft_href") or "").strip()
    return href


def watch_link_html(url: str, label: str, *, kind: str) -> str:
    """Cam/film anchor: first visible line names the real zoo when the label has one."""
    src = cousin_source_from_label(label)
    if src:
        prefix = "Live from" if kind == "cam" else "Film from"
        inner = (
            f'<span class="seo-watch-source">{esc(prefix)} {esc(src)}</span>'
            f'<span class="seo-watch-detail">{esc(label)}</span>'
        )
    else:
        inner = esc(label)
    extra = "" if kind == "vft" else ' target="_blank" rel="noopener noreferrer"'
    return f'<a class="seo-watch-link" href="{esc(url)}"{extra}>{inner}</a>'


def card_watch_row_html(vft: dict, *, cta: str) -> str:
    """Card Watch: same-origin player only. Cousin zoo is plain text, not a href.

    “Live from” only when an in-page cam embed exists. A cam label without
    an embed is not a live door.
    """
    if not vft_can_watch_live(vft):
        return ""
    href = card_watch_href(vft)
    if not href:
        return ""
    embed = str(vft.get("cam_embed") or "").strip()
    cam_src = cousin_source_from_label(vft.get("cam_label") or "") if embed else ""
    film_src = cousin_source_from_label(vft.get("film_title") or "")
    if cam_src:
        attr = f'<span class="seo-watch-source">Live from {esc(cam_src)}</span>'
    elif film_src:
        attr = f'<span class="seo-watch-source">Film from {esc(film_src)}</span>'
    elif str(vft.get("film_url") or "").strip():
        attr = '<span class="seo-watch-source">Film — not a live cam</span>'
    else:
        attr = ""
    return (
        f'<p class="seo-watch-row">'
        f'<a class="btn btn-primary card-watch-live" href="{esc(href)}">{esc(cta)}</a>'
        f"{attr}</p>"
    )


def card_hero_links_html(more_html: str, watch_html: str) -> str:
    """Photos + Watch Live on one wrap row under the hero. Empty bits stay off."""
    more = (more_html or "").strip()
    watch = (watch_html or "").strip()
    if not more and not watch:
        return ""
    return f'<div class="card-hero-links no-print">{more}{watch}</div>'


def card_hero_photo_html(
    *,
    photo: str,
    name: str,
    emoji: str,
    pos_attr: str = "",
    watch_href: str = "",
    enlarge: bool = False,
) -> str:
    """Hero photo. Prefer enlarge/lightbox or bare img — never a silent cam door.

    watch_href is legacy (cam on hero). Card pages pass enlarge=True instead so
    the only Watch Live control stays in the action row.
    """
    if not photo:
        return f'<p class="card-page-emoji" aria-hidden="true">{esc(emoji)}</p>'
    img = (
        f'<img class="card-page-photo" src="{esc(photo)}" alt="{esc(name)}" '
        f'width="640" height="640" decoding="async"{pos_attr} fetchpriority="high" />'
    )
    if enlarge:
        return (
            f'<button type="button" class="card-page-photo-zoom" '
            f'aria-label="View larger photo: {esc(name)}" '
            f'data-photo-src="{esc(photo)}">{img}</button>'
        )
    href = (watch_href or "").strip()
    if not href:
        return img
    return (
        f'<a class="card-page-photo-link" href="{esc(href)}" '
        f'aria-label="{esc(CTA_WATCH_LIVE)}: {esc(name)}">{img}</a>'
    )


def watch_links_html(item: dict, *, film_via_vft: bool = False, watch_live: bool = False) -> str:
    """One live cam or one film when Virtual Field Trip already has a sourced URL.

    Card callers pass film_via_vft=True so the control opens the in-page habitat.
    watch_live=True uses the honest action label: Watch live only with a cam
    embed, otherwise Watch film. Place briefs keep a single outbound control:
    the cam page when one exists, otherwise the film.
    """
    vft = item.get("vft") or {}
    if vft.get("library_only") and not film_via_vft:
        return ""
    if film_via_vft:
        if watch_live:
            return card_watch_row_html(vft, cta=card_watch_cta_label(vft))
        if not vft_has_inpage_media(vft) or not vft.get("vft_href"):
            return ""
        label = card_watch_cta_label(vft)
        return (
            f'<p class="seo-watch-row">'
            f'{watch_link_html(str(vft["vft_href"]), label, kind="vft")}'
            f"</p>"
        )
    # Place-page animal brief: one cam or one film, never both for the same animal.
    # A sourced cam page wins. Film is the control only when there is no cam.
    if vft.get("cam_url"):
        label = vft.get("cam_label") or "Watch live cam"
        return (
            f'<p class="seo-watch-row">'
            f'{watch_link_html(str(vft["cam_url"]), label, kind="cam")}'
            f"</p>"
        )
    if vft.get("film_url"):
        label = vft.get("film_title") or "Watch a short film"
        return (
            f'<p class="seo-watch-row">'
            f'{watch_link_html(str(vft["film_url"]), label, kind="film")}'
            f"</p>"
        )
    return ""


# Wave 1 + Wave 2a + Wave 2b + Wave 3a + Wave 3b + Wave 4 Start here kits share
# animal cards. Next / Print / Learn more follow ?from=<slug> (or the place-page
# referrer). Not a site-wide next-animal system. Shared african-elephant: Next:
# lion only when the parent came from Dallas (San Diego Zoo’s Start here ends on
# elephant; Safari Park’s Start here is elephant → giraffe → tiger).
# Shared giant-panda: San Diego Zoo → koala, National → otter.
_START_HERE_NEXT_SLUGS = (
    "dallas-zoo",
    "san-diego-zoo",
    "houston-zoo",
    "national-zoo",
    "fort-worth-zoo",
    "san-antonio-zoo",
    "austin-zoo",
    "lincoln-park-zoo",
    "bronx-zoo",
    "la-zoo",
    "oregon-zoo",
    "columbus-zoo",
    "denver-zoo",
    "st-louis-zoo",
    "albuquerque-biopark",
    "audubon-zoo",
    "cincinnati-zoo",
    "cleveland-metroparks-zoo",
    "detroit-zoo",
    "hogle-zoo",
    "honolulu-zoo",
    "kansas-city-zoo",
    "memphis-zoo",
    "miami-zoo",
    "milwaukee-zoo",
    "minnesota-zoo",
    "nashville-zoo",
    "north-carolina-zoo",
    "omaha-henry-doorly",
    "philadelphia-zoo",
    "phoenix-zoo",
    "pittsburgh-zoo",
    "point-defiance-zoo",
    "san-diego-safari-park",
    "tampa-zoo",
    "woodland-park-zoo",
    "london-zoo",
    "edinburgh-zoo",
    "dublin-zoo",
    "toronto-zoo",
    "calgary-zoo",
    "melbourne-zoo",
    "taronga-zoo",
    "perth-zoo",
    "adelaide-zoo",
    "auckland-zoo",
    "wellington-zoo",
    "singapore-zoo",
    "paris-zoo",
    "berlin-zoo",
    "artis-zoo",
    "barcelona-zoo",
    "prague-zoo",
    "vienna-zoo",
    "zurich-zoo",
    "copenhagen-zoo",
    "al-ain-zoo",
    "antwerp-zoo",
    "athens-attica-zoo",
    "bangalore-bannerghatta",
    "bangkok-safari-world",
    "beijing-zoo",
    "bogota-zoo",
    "budapest-zoo",
    "cairo-zoo",
    "chapultepec-zoo",
    "delhi-zoo",
    "ecoparque-ba",
    "helsinki-zoo",
    "hong-kong-ocean-park",
    "jakarta-ragunan",
    "johannesburg-zoo",
    "kuala-lumpur-zoo",
    "lima-leyendas",
    "lisbon-zoo",
    "madrid-zoo",
    "manila-zoo",
    "moscow-zoo",
    "mumbai-byculla-zoo",
    "munich-zoo",
    "nairobi-safari-walk",
    "oslo-zoo",
    "rio-zoo",
    "rome-bioparco",
    "santiago-zoo",
    "sao-paulo-zoo",
    "seoul-zoo",
    "singapore-night-safari",
    "stockholm-skansen",
    "taipei-zoo",
    "ueno-zoo",
    "warsaw-zoo",
    "aquarium-of-the-pacific",
    "audubon-aquarium",
    "childrens-aquarium-dallas",
    "dallas-world-aquarium",
    "dubai-aquarium",
    "florida-aquarium",
    "georgia-aquarium",
    "istanbul-aquarium",
    "lotte-aquarium-seoul",
    "milan-aquarium",
    "monterey-bay-aquarium",
    "national-aquarium-baltimore",
    "new-england-aquarium",
    "osaka-aquarium",
    "seattle-aquarium",
    "shanghai-ocean-aquarium",
    "shedd-aquarium",
    "two-oceans-aquarium",
    "vancouver-aquarium",
    "virginia-aquarium",
    "waikiki-aquarium",
)
_START_HERE_NEXT: dict[str, list[dict[str, str]]] | None = None
_START_HERE_KITS: dict[str, list[str]] | None = None
_START_HERE_SITES: dict[str, str] | None = None
_START_HERE_NAMES: dict[str, str] | None = None
# Hold-back list for catalog animals that must not get a public card page.
# Polar bear is published — keep this empty unless a future catalog id is intentionally withheld.
# Short typed URLs → canonical card ids. 301 aliases only — never publish a card page here.
CARD_PATH_ALIASES = dict(CARD_SLUG_ALIASES)
NEVER_PUBLISH_CARD_IDS = frozenset(CARD_PATH_ALIASES)
_PUBLISHED_CARD_IDS: set[str] | None = None


def kit_from_query(slug: str) -> str:
    """?from= slug for Wave 1–3b zoo + Wave 4 aquarium start-here / open-card links."""
    s = (slug or "").strip()
    return f"from={s}" if s in _START_HERE_NEXT_SLUGS else ""


def published_card_ids() -> set[str]:
    """Standalone /field-pack/cards/<id>/ pages that actually exist on disk."""
    global _PUBLISHED_CARD_IDS
    if _PUBLISHED_CARD_IDS is None:
        _PUBLISHED_CARD_IDS = {
            p.parent.name
            for p in (FIELD / "cards").glob("*/index.html")
            if p.is_file() and p.parent.name not in NEVER_PUBLISH_CARD_IDS
        }
    return _PUBLISHED_CARD_IDS


def item_public_href(item_id: str, venue_id: str = "", *, extra_query: str = "") -> str:
    """Parent-facing item URL.

    Published cards keep /field-pack/cards/<id>/. Unpublished catalog animals
    and wonder w-* ids stay on the place page (#at-home).
    """
    iid = (item_id or "").strip()
    vid = (venue_id or "").strip()
    if not iid:
        return f"/field-pack/{esc(vid)}/#at-home" if vid else "/field-pack/"
    if iid in published_card_ids():
        href = f"/field-pack/cards/{esc(iid)}/"
        q = (extra_query or "").lstrip("?&")
        if q:
            # Weekly 2026-11-16: noindex places pass from= in the fragment so crawlers
            # never follow a ?from=<noindex place> card URL. Old ?from= URLs still work.
            if q.startswith("from=") and q[5:] in NOINDEX_PLACE_SLUGS:
                href += "#" + q
            else:
                href += "?" + q
        return href
    if vid:
        return f"/field-pack/{esc(vid)}/#at-home"
    return "/field-pack/cards/"


def start_here_card_href(item_id: str, slug: str = "") -> str:
    """Public card href. Wave 1–4 start-here cards keep ?from={slug}."""
    iid = (item_id or "").strip()
    if iid and iid not in published_card_ids():
        return "#at-home"
    return item_public_href(item_id, slug, extra_query=kit_from_query(slug))


def _load_start_here_index() -> None:
    """Build per-kit Start here nexts, membership, and official URLs once."""
    global _START_HERE_NEXT, _START_HERE_KITS, _START_HERE_SITES, _START_HERE_NAMES
    if _START_HERE_NEXT is not None:
        return
    nexts: dict[str, list[dict[str, str]]] = {}
    kits: dict[str, list[str]] = {}
    sites: dict[str, str] = {}
    names: dict[str, str] = {}
    for slug in _START_HERE_NEXT_SLUGS:
        mv = load_mission_venue(slug) or {}
        official = str(mv.get("official_url") or "").strip()
        if official:
            sites[slug] = official
        pname = str(mv.get("name") or "").strip()
        if pname:
            names[slug] = pname
        items = {it.get("id"): it for it in (mv.get("items") or []) if it.get("id")}
        route_ids = [rid for rid in (mv.get("route_90m") or [])[:3] if rid in items]
        if len(route_ids) < 2:
            continue
        for rid in route_ids:
            cid = str(items[rid].get("catalog_id") or "").strip()
            if cid and slug not in kits.setdefault(cid, []):
                kits[cid].append(slug)
        for i, rid in enumerate(route_ids[:-1]):
            cur = items[rid]
            nxt = items[route_ids[i + 1]]
            cid = str(cur.get("catalog_id") or "").strip()
            nid = str(nxt.get("catalog_id") or "").strip()
            name = str(nxt.get("display_label") or nxt.get("label") or "").strip()
            if not cid or not nid or not name:
                continue
            nexts.setdefault(cid, []).append({"from": slug, "id": nid, "name": name})
    _START_HERE_NEXT = nexts
    _START_HERE_KITS = kits
    _START_HERE_SITES = sites
    _START_HERE_NAMES = names


def start_here_next_by_card() -> dict[str, list[dict[str, str]]]:
    """catalog_id → Start here nexts, one entry per kit (panda has SD + National)."""
    _load_start_here_index()
    return _START_HERE_NEXT or {}


def start_here_kits_for(cid: str) -> list[str]:
    """Kits that list this catalog id on Start here (including the last stop)."""
    _load_start_here_index()
    return list((_START_HERE_KITS or {}).get(cid or "") or [])


def start_here_official_urls() -> dict[str, str]:
    _load_start_here_index()
    return dict(_START_HERE_SITES or {})


def start_here_place_names() -> dict[str, str]:
    """slug → display name for Back to {Place} on card pages."""
    _load_start_here_index()
    return dict(_START_HERE_NAMES or {})


def start_here_next_by_kit() -> dict[str, dict[str, dict[str, str]]]:
    """slug → catalog_id → next stop for that kit's start-here 3."""
    out: dict[str, dict[str, dict[str, str]]] = {}
    for cid, nexts in start_here_next_by_card().items():
        for nxt in nexts:
            slug = nxt["from"]
            out.setdefault(slug, {})[cid] = {"id": nxt["id"], "name": nxt["name"]}
    return out


def card_next_matches(cid: str) -> list[tuple[str, dict[str, str]]]:
    """(from_slug, next) pairs for a start-here card."""
    cid = cid or ""
    return [
        (slug, nxt)
        for slug, kit in start_here_next_by_kit().items()
        if (nxt := kit.get(cid))
    ]


def card_next_html(cid: str) -> str:
    """Cheap Next: {animal} for a start-here chain card. No invented animals.

    One kit only → show Next. Shared across kits → hide each next until ?from=
    (or the place-page referrer) matches, so National panda is otter, not koala.
    """
    nexts = start_here_next_by_card().get(cid or "") or []
    if not nexts:
        return ""
    hide_all = len(start_here_kits_for(cid)) > 1
    parts: list[str] = []
    for nxt in nexts:
        href = item_public_href(nxt["id"], extra_query=f"from={nxt['from']}")
        hidden = " hidden" if hide_all else ""
        data = f' data-next-from="{esc(nxt["from"])}"' if hide_all else ""
        parts.append(
            f'<p class="card-page-next"{hidden}{data}>'
            f'<a href="{href}">Next: {esc(nxt["name"])}</a>'
            f"</p>"
        )
    return "".join(parts)



def vft_tab_for_kind(venue_kind: str = "") -> str:
    """Per-place VFT tab (zoo/aquarium/parks/science) — shared by fork + SEO links."""
    kind = (venue_kind or "").lower()
    if "aquarium" in kind:
        return "aquarium"
    if "museum" in kind or kind in {"sci", "nh", "cm"}:
        return "science"
    if "park" in kind:
        return "parks"
    return "zoo"


def fork_home_sub_for_kind(venue_kind: str = "") -> str:
    """Type-aware Not yet subtitle (virtual zoo / aquarium / parks / museum)."""
    tab = vft_tab_for_kind(venue_kind)
    return {
        "aquarium": "Virtual aquarium at home",
        "science": "Virtual museum at home",
        "parks": "Virtual parks at home",
        "zoo": "Virtual zoo at home",
    }.get(tab, FORK_HOME_SUB)


def _catalog_id_from_pick(p: dict | None) -> str:
    """Mission/start-here pick → catalog card id (hyphenated)."""
    if not p:
        return ""
    cid = str(p.get("catalog_id") or "").strip()
    if cid:
        return cid.replace("_", "-")
    iid = str(p.get("id") or "").strip()
    return iid.replace("_", "-") if iid else ""


def vft_habitat_id_for_catalog(cid: str) -> str:
    """Real VFT habitat id for a catalog card, or empty (never invent a hash)."""
    key = str(cid or "").strip()
    if not key:
        return ""
    vft = vft_by_card().get(key) or {}
    return str(vft.get("habitat_id") or "").strip()


def first_vft_habitat_for_place(
    mission_venue: dict | None = None,
    mission: dict | None = None,
    card_items: list[dict] | None = None,
) -> str:
    """First Start-here/route90 animal with a VFT habitat; else first card-list hit.

    No fake hashes — empty means tab-only Not yet URL.
    """
    if mission_venue is not None and mission is not None:
        for p in _route_90m_picks(mission_venue, mission):
            hid = vft_habitat_id_for_catalog(_catalog_id_from_pick(p))
            if hid:
                return hid
    for it in card_items or []:
        cid = str(it.get("id") or "").strip() or _catalog_id_from_pick(it)
        hid = vft_habitat_id_for_catalog(cid)
        if hid:
            return hid
    return ""


def not_yet_vft_href(
    place_id: str = "",
    venue_kind: str = "",
    *,
    habitat_id: str = "",
    mission_venue: dict | None = None,
    mission: dict | None = None,
    card_items: list[dict] | None = None,
) -> str:
    """Not yet fork: VFT tab + from=place; #habitat= when a real animal habitat exists."""
    tab = vft_tab_for_kind(venue_kind)
    pid = str(place_id or "").strip()
    # State rides in the fragment (2026-10-30): crawlers see the one canonical VFT URL,
    # not one ?tab=&from= URL per place. virtual-venue.js reads tab/from/habitat there.
    base = f"/field-pack/virtual-field-trip/#tab={esc(tab)}"
    if pid:
        base += f"&from={esc(pid)}"
    hid = str(habitat_id or "").strip()
    if not hid:
        hid = first_vft_habitat_for_place(mission_venue, mission, card_items)
    if hid:
        return f"{base}&habitat={esc(hid)}"
    return base


def cam_disclaimer_peers(venue_kind: str) -> str:
    """Wording for third-party cam disclaimer — match place type, never invent."""
    kind = (venue_kind or "").lower()
    if "aquarium" in kind:
        return "other aquariums"
    if "park" in kind:
        return "other parks"
    if "museum" in kind or kind in {"sci", "nh", "cm"}:
        return "other museums"
    return "other zoos"


_ANIMAL_HUBS = frozenset({"wildlife", "sealife"})


def home_card_is_animal(it: dict) -> bool:
    """True for a living-animal talk card: a wildlife/sealife catalog card, or a card-less
    venue find marked find_kind == "animal". Halls, exhibits, fossils and park stops are not."""
    from field_pack_catalog_kind import load_card_kinds

    global _CARD_KINDS_CACHE
    try:
        kinds = _CARD_KINDS_CACHE
    except NameError:
        kinds = _CARD_KINDS_CACHE = load_card_kinds()
    if str(it.get("find_kind") or "") == "animal":
        return True
    cid = str(it.get("id") or "").strip()
    return (kinds.get(cid) or {}).get("hub") in _ANIMAL_HUBS


def home_session_html(
    items: list[dict],
    *,
    venue_kind: str = "",
    venue_id: str = "",
    place_name: str = "",
    own_public_cams: bool = False,
) -> str:
    """First-class at-home block: catalog cards + talk Q&A + existing VFT cams/films."""
    cards: list[str] = []
    has_cam_links = False
    for raw in items[:12]:
        it = enrich_item(raw)
        cid = str(it.get("id") or "").strip()
        if not cid:
            continue
        src = _photo_src(it.get("photo") or "")
        if not src:
            if (FIELD / "photos" / f"{cid}.jpg").is_file():
                src = f"photos/{cid}.jpg?v=img2"
        emoji = it.get("emoji") or ""
        name = it.get("name") or cid
        blurb = _card_blurb(it.get("blurb") or "") or (it.get("blurb") or "")
        extra = real_extra_qa_html(it)
        watch = watch_links_html(it)
        vft = it.get("vft") or {}
        # 2026-11-16 gate B3: only a rendered cam row earns the "same animals live"
        # line (Helsinki showed it with 0 cams). Frozen test pages keep old logic.
        if str(vft.get("cam_url") or "").strip() and (
            'class="seo-watch-link"' in watch or venue_id in FROZEN_PLACE_SLUGS
        ):
            has_cam_links = True
        href = start_here_card_href(cid, venue_id)
        # No public card page — stay on this place-page card, do not invent one.
        if cid not in published_card_ids():
            href = f"#home-{esc(cid)}"
        if src:
            media = _card_thumb_img(src, pos=_photo_position(it))
        else:
            media = f'<span class="seo-start-emoji" aria-hidden="true">{esc(emoji or "✨")}</span>'
        cards.append(
            f"""<article class="seo-home-card" id="home-{esc(cid)}">
        <a class="seo-home-card-media" href="{href}">{media}</a>
        <div class="seo-home-card-body">
          <h3><a href="{href}">{esc(emoji + " " if emoji else "")}{esc(name)}</a></h3>
          {f"<p class='seo-home-blurb'>{esc(blurb)}</p>" if blurb else ""}
          {extra}
          {watch}
          <p class="seo-home-card-more"><a href="{href}">{esc(HOME_CARD_MORE)}</a></p>
        </div>
      </article>"""
        )
    # Primary VFT CTA lives on the Not yet fork; keep #at-home for SEO/cards only.
    grid = f'<div class="seo-home-grid">{"".join(cards)}</div>' if cards else ""
    empty = (
        ""
        if cards
        else f'<p class="seo-home-empty">{esc(HOME_EMPTY)}</p>'
    )
    lead_html = (
        f'<p class="seo-home-lead">{esc(HOME_SESSION_LEAD)}</p>'
        if HOME_SESSION_LEAD
        else ""
    )
    disclaimer = ""
    if has_cam_links and not own_public_cams:
        pname = (place_name or venue_id or "This place").strip() or "This place"
        peers = cam_disclaimer_peers(venue_kind)
        disclaimer = (
            f'<p class="seo-cam-disclaimer no-print">'
            f"{esc(pname)} doesn’t stream public cams, so these are the same animals "
            f"live at {esc(peers)}.</p>"
        )
    n_home = len(cards)
    # Follow-up 2026-11-16: the label counts animals only (catalog wildlife/sealife cards,
    # or card-less finds marked find_kind "animal"), not halls or exhibits. Frozen pages keep
    # the old count until the ~2026-12-10 judge date.
    if venue_id not in FROZEN_PLACE_SLUGS or venue_id in UNFROZEN_CHANGED_SLUGS:
        n_home = sum(1 for raw in items[:12] if str(raw.get("id") or "").strip() and home_card_is_animal(raw))
    plural = "s" if n_home != 1 else ""
    count_label = (
        f"{n_home} animal{plural} with talk cards"
        if n_home
        else "Talk cards for this place"
    )
    return f"""
    <details class="seo-home-session" id="at-home" aria-labelledby="home-session-heading">
      <summary class="seo-home-summary">
        <span class="seo-home-summary-title" id="home-session-heading">{esc(HOME_SESSION_H2)}</span>
        <span class="seo-home-summary-count">{esc(count_label)}</span>
      </summary>
      <div class="seo-home-session-body">
      {lead_html}
      {disclaimer}
      {grid}
      {empty}
      </div>
    </details>"""


def load_venues() -> list[dict]:
    """Extract venues via Node (same source of truth as the app)."""
    script = r"""
const fs = require('fs');
const vm = require('vm');
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
const venues = ctx.window.FIELD_PACK_VENUES;
const places = ctx.window.FP_PLACES;
const catalog = ctx.window.FIELD_PACK_CATALOG;
const byId = Object.fromEntries(places.map(p => [p.id, p]));
const out = Object.keys(venues).map(id => {
  const ven = venues[id];
  const pl = byId[id] || {};
  const idList = [...new Set([...(ven.featuredAnimalIds || []), ...(ven.animalIds || [])])];
  const items = idList.slice(0, 12).map(iid => {
    const it = catalog[iid];
    if (!it) return null;
    return {
      id: iid,
      name: it.name,
      emoji: it.emoji || '',
      blurb: it.blurb || '',
      photo: it.photo || '',
      photoPosition: it.photoPosition || it.photoFocus || '',
      key: it.key && typeof it.key === 'object' ? it.key : {},
      links: it.links && typeof it.links === 'object' ? it.links : {},
      packTemplate: it.packTemplate || '',
    };
  }).filter(Boolean);
  const hunt = (ven.treasureHunt || []).map(h => h.text);
  return {
    id,
    name: ven.name,
    shortName: ven.shortName || ven.name,
    location: ven.location || [pl.city, pl.state || pl.country].filter(Boolean).join(', '),
    city: pl.city || '',
    state: pl.state || '',
    country: pl.country || ven.country || '',
    lat: pl.lat != null ? pl.lat : (ven.lat != null ? ven.lat : null),
    lng: pl.lon != null ? pl.lon : (pl.lng != null ? pl.lng : (ven.lng != null ? ven.lng : null)),
    type: ven.type || pl.type || 'zoo',
    blurb: ven.blurb || pl.blurb || '',
    website: ven.website || '',
    emoji: pl.emoji || '',
    tier: pl.tier || '',
    itemLabel: ven.itemLabel || 'things',
    packTemplate: ven.packTemplate || 'animals',
    quality: ven.quality || 'starter',
    lastVerified: ven.lastVerified || '',
    featured: items,
    hunt,
  };
});
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", script, str(CATALOG_JS), str(PLACES_JS)],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def type_bits(v: dict) -> tuple[str, str, str]:
    t = (v.get("type") or "zoo").lower().replace(" ", "_").replace("-", "_")
    place, things, hunt = TYPE_PHRASE.get(t, ("attraction", "things to find", "scavenger hunt"))
    return place, things, hunt


def pick(seed: str, options: list[str]) -> str:
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    return options[h % len(options)]



def practical_chips_html(practical: dict | None, last_v: str = "", *, compact: bool = False) -> str:
    """Scannable venue facts — duration, energy, tickets, transit. No paragraph soup."""
    p = practical or {}
    chips: list[tuple[str, str]] = []
    if p.get("typical_duration"):
        chips.append(("Time", str(p["typical_duration"])))
    if p.get("energy_note"):
        chips.append(("Setting", str(p["energy_note"])))
    if p.get("ticket_note"):
        chips.append(("Tickets", str(p["ticket_note"])))
    if p.get("transit_note"):
        chips.append(("Get there", str(p["transit_note"])))
    if not chips and not last_v:
        return ""
    lis = "".join(
        f'<li class="seo-fact-chip"><span class="seo-fact-k">{esc(k)}</span>'
        f'<span class="seo-fact-v">{esc(val)}</span></li>'
        for k, val in chips
    )
    # Compact row sits under the photo strip. Pages without a strip keep the
    # original chip markup so their HTML does not move.
    cls = "seo-fact-chips seo-fact-row" if compact else "seo-fact-chips"
    return f"""
        <ul class="{cls}" aria-label="Visit facts">{lis}</ul>"""


def unique_body(
    v: dict,
    exclude_ids: set[str] | None = None,
) -> str:
    """Visual shortlist + hunt checklist. No long SEO prose walls.

    Do not re-list cards already shown in start-here or #at-home. No twin
    “More if you have energy” text list when the photo grid is present.
    """
    featured_all = v.get("featured") or []
    exclude_ids = exclude_ids or set()
    featured = [it for it in featured_all if it.get("id") not in exclude_ids]
    hunt = v.get("hunt") or []

    cards = []
    feat_html_parts = []
    for it in featured[:12]:
        photo = (it.get("photo") or "").strip()
        # Catalog paths are like photos/foo.jpg; base href is /field-pack/
        if photo and not photo.startswith("/") and not photo.startswith("http"):
            src = photo
        elif photo.startswith("/field-pack/"):
            src = photo[len("/field-pack/") :]
        else:
            src = photo
        alt = f"{it.get('name') or 'Animal'} — shortlist photo"
        item_blurb = _card_blurb(it.get("blurb") or "") or "Worth a look if you have time."
        item_id = it.get("id") or ""
        depth = catalog_depth().get(item_id) or {}
        card_inner = ""
        if src:
            card_inner = f"""{_card_thumb_img(src, alt=alt, pos=_photo_position(it, depth))}
          <div class="seo-animal-meta">
            <h3>{esc(it.get('emoji',''))} {esc(it['name'])}</h3>
            <p>{esc(item_blurb)}</p>
          </div>"""
        if card_inner:
            # At-home card session. Hunt drawer stays on the print button.
            href = (
                item_public_href(
                    item_id,
                    v.get("id") or "",
                    extra_query=kit_from_query(str(v.get("id") or "")),
                )
                if item_id
                else f"/field-pack/{esc(v['id'])}/#at-home"
            )
            if item_id and item_id not in published_card_ids():
                href = "#at-home"
            cards.append(
                f"""<a class="seo-animal-card" href="{href}" role="listitem">
          {card_inner}
        </a>"""
            )
        feat_html_parts.append(
            f"<li><strong>{esc(it.get('emoji',''))} {esc(it['name'])}</strong> — {esc(item_blurb)}</li>"
        )

    hunt_lis = "".join(
        f'<li><span class="seo-hunt-box" aria-hidden="true">☐</span><span>{esc(t)}</span></li>'
        for t in hunt[:HUNT_TEASER_MAX]
    ) or '<li><span class="seo-hunt-box" aria-hidden="true">☐</span><span>Find your favorite stop and check it off</span></li>'
    cards_html = (
        f'<div class="seo-animal-grid" role="list">{"".join(cards)}</div>'
        if cards
        else ""
    )

    showing_rest = bool(exclude_ids and featured)
    shortlist_sec = ""
    if featured:
        # Photo grid already has names/blurbs — skip the screen-reader twin list.
        extra_list = (
            ""
            if cards_html
            else (
                f'<ul class="seo-shortlist seo-shortlist-sr">'
                f'{"".join(feat_html_parts) or "<li>Open the interactive outing for the full shortlist.</li>"}'
                f"</ul>"
            )
        )
        shortlist_h2 = SHORTLIST_H2_REST if showing_rest else SHORTLIST_H2
        shortlist_lead = (
            f"<p>{SHORTLIST_LEAD}</p>" if SHORTLIST_LEAD else ""
        )
        shortlist_sec = f"""
    <section class="seo-list-block seo-visual-shortlist" aria-labelledby="shortlist-heading">
      <h2 id="shortlist-heading">{esc(shortlist_h2)}</h2>
      {shortlist_lead}
      {cards_html}
      {extra_list}
    </section>"""
    return f"""{shortlist_sec}
{hunt_teaser_html(hunt_lis)}
"""


def page_copy(path: str) -> dict:
    """Approved SEO copy (title/description/h1/intro) for a URL path, or {}."""
    return PAGE_COPY.get(path) or {}


def seo_intro_html(path: str, css_class: str) -> str:
    """Visible intro paragraph under the H1 for pages with approved copy."""
    intro = page_copy(path).get("intro")
    return f'<p class="{css_class}">{esc(intro)}</p>' if intro else ""


def h1_for(v: dict) -> str:
    """Visible page heading — venue name, or approved SEO H1 when one exists."""
    return page_copy(f"/field-pack/{v['id']}/").get("h1") or v["name"]


# Shared venue title: parent promise in the first ~60 characters, then the brand.
# Differentiates a KidZooKit companion from the venue’s own ticket site.
VENUE_TITLE_TAIL = "At-Home Cards or a Printable Hunt"

# Query-language overrides. Only where the page really offers that thing.
# Dallas / Memphis do not stream their own cams (other zoos’ cams are labeled).
# Field Museum has a printable hunt (SUE + halls), not a live cam.
SEO_TITLE_LABELS = {
    "field-museum": "Field Museum Scavenger Hunt for Kids",
    "dallas-zoo": "Dallas Zoo Field Trip for Kids — Printable Hunt",
    "memphis-zoo": "Memphis Zoo Field Trip for Kids — Printable Hunt",
    "singapore-night-safari": "Singapore Night Safari for Kids — Printable Hunt",
    "air-and-space": "Air and Space & Udvar-Hazy Scavenger Hunt for Kids",
    # 2026-11-16 weekly: GSC query "science museum scavenger hunt san francisco" lands here.
    "cal-academy": "San Francisco Science Museum Scavenger Hunt: Cal Academy",
    # 2026-11-16 unfreeze (A): one page per big query; facts in weekly-2026-11-16/evidence-v1.md.
    "museum-of-science-industry-chi": "Chicago Science Museum Scavenger Hunt: Griffin MSI",
    # 2026-11-30: honest about Baltimore, keeps "DC" (no "Printable": it would run to 61 chars).
    "national-aquarium-baltimore": "National Aquarium Baltimore Scavenger Hunt, Near DC",
    "aquarium-of-the-pacific": "Los Angeles Aquarium Scavenger Hunt: Aquarium of the Pacific",
    "amnh": "AMNH Printable Scavenger Hunt: Museum of Natural History",
    "california-science-center": "LA Science Museum Scavenger Hunt: California Science Center",
    # 2026-11-23 weekly: title/H1 match "<zoo> scavenger hunt".
    "st-louis-zoo": "St. Louis Zoo Scavenger Hunt",
    "lincoln-park-zoo": "Lincoln Park Zoo Scavenger Hunt",
    # 2026-11-30 top-10 pass: "<place> scavenger hunt" with Phoenix; full name in the H1.
    "arizona-science-center": "Phoenix Science Museum Scavenger Hunt: AZ Science Center",
    # 2026-12-14: Boston query page; full venue name stays in the title.
    "museum-of-science-boston": "Boston Science Museum Scavenger Hunt: Museum of Science",
}

SEO_META_DESCRIPTIONS = {
    # 2026-11-30 top-10 pass
    "arizona-science-center": (
        "Science museum scavenger hunt in Phoenix: print an Arizona Science Center hunt "
        "with the Evans Family SkyCycle and the Dorrance DOME — KidZooKit."
    ),
    # 2026-11-16 unfreeze (A)
    "museum-of-science-industry-chi": (
        "Science museum scavenger hunt in Chicago: print a Museum of Science and Industry "
        "hunt with the U-505 Submarine and Science Storms — KidZooKit."
    ),
    "national-aquarium-baltimore": (
        "Aquarium scavenger hunt near Washington DC: the National Aquarium is in Baltimore, "
        "38 miles from DC. Print a hunt with puffins and sharks — KidZooKit."
    ),
    "aquarium-of-the-pacific": (
        "Aquarium scavenger hunt in Los Angeles: print an Aquarium of the Pacific "
        "(Long Beach) hunt with sea otters and Shark Lagoon — KidZooKit."
    ),
    "amnh": (
        "Museum of natural history scavenger hunt: print an AMNH hunt in New York with the "
        "T. rex, the blue whale and the Rose Center — KidZooKit."
    ),
    "california-science-center": (
        "Science museum scavenger hunt in Los Angeles: print a California Science Center "
        "hunt with Space Shuttle Endeavour — KidZooKit."
    ),
    "cal-academy": (
        "Science museum scavenger hunt in San Francisco: print a California Academy of "
        "Sciences hunt with the Osher Rainforest and penguins — KidZooKit."
    ),
    "st-louis-zoo": (
        "St. Louis Zoo scavenger hunt in Forest Park: print a hunt, then look for gorillas in Jungle of the Apes and reticulated giraffes — KidZooKit."
    ),
    "lincoln-park-zoo": (
        "Lincoln Park Zoo scavenger hunt in Chicago: print a hunt for gorillas, African penguins and lions at the Pepper Family Wildlife Center — KidZooKit."
    ),
    "field-museum": (
        "Field Museum scavenger hunt for kids in Chicago: SUE the T. rex, "
        "mammal halls, and a printable sheet — KidZooKit."
    ),
    "dallas-zoo": (
        "Dallas Zoo field trip for kids: Giraffe Ridge, Penguin Cove, and "
        "elephant cards, plus a printable hunt — KidZooKit."
    ),
    "memphis-zoo": (
        "Memphis Zoo field trip for kids: elephants, tigers, and Zambezi River "
        "Hippo Camp, plus a printable hunt — KidZooKit."
    ),
    "san-diego-zoo": (
        "San Diego Zoo scavenger hunt for kids: panda and koala cards, talk prompts, live cams, "
        "and a printable hunt — KidZooKit."
    ),
    "vancouver-aquarium": (
        "Vancouver Aquarium scavenger hunt for kids: otter, jelly, and sloth cards, talk prompts, "
        "and a printable hunt — KidZooKit."
    ),
    "singapore-night-safari": (
        "Singapore Night Safari for kids: talk prompts and a printable hunt "
        "for the evening visit — KidZooKit."
    ),
    "copenhagen-zoo": (
        "Copenhagen Zoo scavenger hunt for kids: panda, giraffe, and hippo cards, talk prompts, "
        "and a printable hunt — KidZooKit."
    ),
    "california-science-center": (
        "California Science Center scavenger hunt for kids in Los Angeles: a science museum hunt "
        "you can print, or explore cards at home — KidZooKit."
    ),
    "air-and-space": (
        "National Air and Space Museum scavenger hunt for kids: the National Mall or Udvar-Hazy "
        "in Chantilly. Print the hunt or explore cards at home — KidZooKit."
    ),
}

# Card pages. sci-planet is a real photo + talk + print card, not a live cam.
CARD_SEO = {
    "sci-planet": {
        "title": "Planet / Space Hall for Kids — Photo & Talk Card · KidZooKit",
        "description": (
            "Planet and space hall card for kids: a photo, talk prompts, and a "
            "printable card for home or a museum visit — KidZooKit."
        ),
    },
}


# 2026-10-28: animal + sea-life card titles/descriptions use the "<Animal> Facts for Kids"
# query shape (reviewer, NatGeo/Britannica pattern). Built only from the card's own name +
# blurb; no new facts, never "Free". Titles aim for <=60 chars; descriptions must be <=155
# (tests/test_card_seo_copy.py fails the build otherwise).
CARD_TITLE_SUFFIX = " | KidZooKit"
CARD_TITLE_PATTERNS = (
    "{n} Facts for Kids: Quiz & Talk Prompts",
    "{n} Facts for Kids: Quiz & Prompts",
    "{n} Facts for Kids & Quiz",
    "{n} Facts for Kids",
)
CARD_DESC_TAILS = (
    "{n} facts for kids, a quiz with 3 levels, and talk prompts. Print it or use it on a visit.",
    "{n} facts for kids, a quiz with 3 levels, and talk prompts.",
    "{n} facts for kids and a quiz with 3 levels.",
    "{n} facts for kids and a quiz.",
)
CARD_TITLE_SOFT_MAX = 60
CARD_DESC_MAX = 155


def title_case_name(name: str) -> str:
    """"Asian small-clawed otter" -> "Asian Small-Clawed Otter" (keeps accents, slashes)."""
    def cap(w: str) -> str:
        return "-".join((p[:1].upper() + p[1:]) if p else p for p in w.split("-"))
    return " ".join(cap(w) for w in name.split(" "))


def animal_card_seo(name: str, blurb: str, *, quiz_levels: int = 3) -> dict[str, str]:
    """Title + meta description for an animal / sea-life card page."""
    tn = title_case_name(name)
    title = ""
    for pat in CARD_TITLE_PATTERNS:
        title = pat.format(n=tn) + CARD_TITLE_SUFFIX
        if len(title) <= CARD_TITLE_SOFT_MAX:
            break
    blurb = (blurb or "").strip()
    if blurb and blurb[-1] not in ".!?":
        blurb += "."
    tails = CARD_DESC_TAILS if quiz_levels >= 3 else tuple(t for t in CARD_DESC_TAILS if "3 levels" not in t)
    desc = ""
    for tail in tails:
        desc = ((blurb + " ") if blurb else "") + tail.format(n=name)
        if len(desc) <= CARD_DESC_MAX:
            break
    if len(desc) > CARD_DESC_MAX:
        desc = tails[0].format(n=name)  # very long blurb: drop it rather than cut mid-word
    return {"title": title, "description": desc}


# 2026-10-30: Search Console queries for place pages are "<place> scavenger hunt"
# (e.g. "bronx zoo scavenger hunt"). Every place page offers a printable hunt, so the
# title leads with "<Place> Scavenger Hunt for Kids" and stays within 60 characters.
SCAVENGER_TITLE_TAIL = "Scavenger Hunt for Kids"
TITLE_MAX = 60
# Search name when the display name is too long (or has an aside) for a 60-char title.
SEO_SHORT_NAMES = {
    "frost-science": "Frost Science Museum",
    "dallas-arboretum": "Dallas Arboretum",
}


def seo_place_name(v: dict) -> str:
    """Place name for search titles: display name unless a short name is set."""
    short = SEO_SHORT_NAMES.get(v.get("id") or "")
    if short:
        return short
    return " ".join(str(v.get("name") or "").split())


# 2026-11-16: thin Starter pages ("No cards for this place yet") with ~0 Search Console
# impressions in 3 months. Served 200 with noindex,follow and left out of the sitemap until
# they are deepened from an official source. Cairo and Mumbai stay indexed (they get impressions).
NOINDEX_PLACE_SLUGS = frozenset({
    "ecoparque-ba", "stockholm-skansen",
    # SEO gate B2 (2026-11-16): fewer than 5 sourced place-specific finds, or closed.
    "cairo-zoo", "nairobi-safari-walk", "bogota-zoo", "beijing-zoo", "lotte-aquarium-seoul",
})
# Honest status line shown under the lead on a place page (gate B2, 2026-11-16).
PLACE_NOTICES = {
    "cairo-zoo": 'Giza Zoo has been closed for redevelopment since July 2023. No official reopening date has been announced as of November 2026, so check before planning a visit.',
}


def apply_place_notice(slug: str, html: str) -> str:
    note = PLACE_NOTICES.get(slug)
    if not note or "seo-place-notice" in html:
        return html
    # Weekly 2026-11-16: the closure line is the first thing on the page, above the hero.
    top = '<article class="seo-article">\n'
    if top in html:
        return html.replace(top, top + f'      <p class="seo-place-notice"><strong>Closed:</strong> {note}</p>\n', 1)
    return re.sub(r'(<p class="lead">.*?</p>\n)', lambda m: m.group(1) + f'        <p class="seo-place-notice"><strong>Closed:</strong> {note}</p>\n', html, count=1)



def apply_place_robots(slug: str, html: str) -> str:
    if slug not in NOINDEX_PLACE_SLUGS:
        return html
    return html.replace('<meta name="robots" content="index,follow" />', '<meta name="robots" content="noindex,follow" />', 1)


# Follow-up 2026-11-16: a place page may only promise live cams in its JSON-LD or meta
# description when it renders at least one "Live from …" cam row. Pages with only films say
# films; pages with neither say cards and photos. Frozen test/comparison pages are untouched.
_LIVE_ROW = '<span class="seo-watch-source">Live'
_FILM_ROW = '<span class="seo-watch-source">Film'


def apply_cam_honesty(slug: str, html: str) -> str:
    # Unfreeze 2026-11-16 (C): pages changed since the freeze lift get the same rule.
    if (slug in FROZEN_PLACE_SLUGS and slug not in UNFROZEN_CHANGED_SLUGS) or _LIVE_ROW in html:
        return html
    films = _FILM_ROW in html
    html = html.replace(
        "talk prompts, photos, and live cams",
        "talk prompts, photos, and films" if films else "talk prompts, and photos",
    )
    html = html.replace(
        '"Phone or laptop (cards, photos, cams)"',
        '"Phone or laptop (cards, photos, films)"' if films else '"Phone or laptop (cards and photos)"',
    )
    return html


LEGACY_LD_TAIL = " for Kids — Explore at Home or Print a Hunt"
LEGACY_LD_SLUGS = (TEST_SLUGS | COMPARISON_SLUGS) - {"air-and-space", "dallas-zoo"}
# The 24 scavenger test/comparison pages: byte-frozen until about 2026-12-10.
FROZEN_PLACE_SLUGS = frozenset(TEST_SLUGS | COMPARISON_SLUGS)
# Freeze lifted 2026-11-15 (Heymant). Pages edited since then use the current rules.
from scav_test_2026_11 import UNFROZEN_CHANGED_SLUGS  # noqa: E402


def seo_hunt_label(v: dict) -> str:
    """Search/social title phrase (not the on-page H1): "<Place> Scavenger Hunt for Kids"."""
    custom = SEO_TITLE_LABELS.get(v.get("id") or "")
    if custom:
        return custom
    name = seo_place_name(v)
    label = f"{name} {SCAVENGER_TITLE_TAIL}"
    if len(label) > TITLE_MAX and name.endswith(" National Park"):
        label = f"{name[: -len(' National Park')]} {SCAVENGER_TITLE_TAIL}"
    if len(label) > TITLE_MAX:
        label = f"{name} Scavenger Hunt"
    return label


# 2026-11-16 (pulled forward from Nov 24; freeze lifted Nov 15): the 12 scavenger-hunt
# TEST pages add "Printable" to the search title only (H1, LD and the 12 comparison
# pages are unchanged). Judge with the rest of the test around 2026-12-10.
SCAV_PRINTABLE_TITLE_SLUGS = TEST_SLUGS - {"national-aquarium-baltimore"}  # 2026-11-30 Baltimore title fits 60 only without it


def printable_title_label(label: str) -> str:
    """"<Place> Scavenger Hunt for Kids" -> "<Place> Printable Scavenger Hunt for Kids" (<=60)."""
    if "Printable" in label:  # query labels that already say it (2026-11-16 unfreeze)
        return label
    out = label.replace(" Scavenger Hunt", " Printable Scavenger Hunt", 1)
    if len(out) > TITLE_MAX and out.endswith(" for Kids"):
        out = out[: -len(" for Kids")]
    return out


def title_for(v: dict) -> str:
    """``<label> · KidZooKit`` when that fits in 60 characters, else the label alone."""
    label = seo_hunt_label(v)
    if (v.get("id") or "") in SCAV_PRINTABLE_TITLE_SLUGS:
        label = printable_title_label(label)
    branded = f"{label} · {BRAND_NAME}"
    return branded if len(branded) <= TITLE_MAX else label


def venue_streams_public_cams(v: dict) -> bool:
    """True only when this place publishes its own cams. Do not infer from peer links."""
    if "own_public_cams" in v:
        return bool(v.get("own_public_cams"))
    mission = load_mission_venue(str(v.get("id") or ""))
    return bool((mission or {}).get("own_public_cams"))


def _clip_serp(text: str, limit: int = 155) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit + 1].rsplit(" ", 1)[0].rstrip(".,;:—- ")


def meta_for(v: dict) -> str:
    custom = SEO_META_DESCRIPTIONS.get(v.get("id") or "")
    if custom:
        return _clip_serp(custom)
    city = v["city"] or v["location"] or ""
    # Keep well under ~155 chars so SERP/OG don't truncate mid-word. Lead with the
    # query wording ("<place> scavenger hunt for kids") so the snippet matches it.
    # "live cams" only when this venue actually streams them.
    name = " ".join(str(v["name"]).split())
    loc = f" in {city}" if city else ""
    extras = "animal cards, talk prompts, photos, and live cams" if venue_streams_public_cams(v) else (
        "animal cards, talk prompts, and photos"
    )
    base = f"{name} scavenger hunt for kids{loc}: print the hunt, then explore {extras} at home — KidZooKit."
    if len(base) > 155:
        base = f"{name} scavenger hunt for kids{loc}: print the hunt or explore cards at home — KidZooKit."
    if len(base) > 155:
        base = f"{seo_place_name(v)} scavenger hunt for kids: print the hunt or explore cards at home — KidZooKit."
    return _clip_serp(base)



def venue_last_checked_iso(mission_venue: dict | None, v: dict | None = None) -> str:
    """A real YYYY-MM-DD already stored on the venue or its items. Never invent."""
    cands: list[str] = []
    srcs = [mission_venue or {}, v or {}]
    for src in srcs:
        for key in ("last_verified", "last_presence_audit", "lastVerified"):
            raw = str(src.get(key) or "").strip()
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                raw = raw[:10]
                if raw[0:4].isdigit():
                    cands.append(raw)
        for it in src.get("items") or []:
            raw = str((it or {}).get("presence_checked") or "").strip()
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                raw = raw[:10]
                if raw[0:4].isdigit():
                    cands.append(raw)
    return max(cands) if cands else ""


def venue_last_checked_label(iso: str) -> str:
    """Parent-facing date, e.g. August 9, 2026."""
    if not iso or len(iso) < 10:
        return ""
    try:
        y, m, d = int(iso[0:4]), int(iso[5:7]), int(iso[8:10])
        import calendar as _cal
        return f"{_cal.month_name[m]} {d}, {y}"
    except (ValueError, IndexError):
        return ""


def venue_article_image_url(mission_venue: dict | None, v: dict | None, vid: str = "") -> str:
    """Absolute URL of a photo already used for this place. Never the Dallas sample."""
    dallas = "sample-mission-dallas-zoo"
    hero = hero_illustration_path(mission_venue, vid)
    if hero and dallas not in hero:
        if hero.startswith("http"):
            return hero.split("?")[0]
        if hero.startswith("/"):
            return f"{SITE}{hero.split('?')[0]}"
        return f"{SITE}/field-pack/{hero.lstrip('/').split('?')[0]}"
    # First picture-strip / featured photo already on the page.
    for src in (mission_venue or {}, v or {}):
        for it in (src.get("items") or src.get("featured") or []):
            photo = str((it or {}).get("photo") or "").strip()
            if not photo:
                cid = str((it or {}).get("catalog_id") or (it or {}).get("id") or "").strip()
                if cid and (FIELD / "photos" / f"{cid}.jpg").is_file():
                    photo = f"/field-pack/photos/{cid}.jpg"
            if not photo or dallas in photo:
                continue
            if photo.startswith("http"):
                return photo.split("?")[0]
            if photo.startswith("/"):
                return f"{SITE}{photo.split('?')[0]}"
            return f"{SITE}/field-pack/{photo.lstrip('/').split('?')[0]}"
    return ""


_PLACE_PHOTO_KINDS = frozenset({"zoo", "aquarium", "museum"})
_PLACE_PHOTO_WIDTHS = (480, 640, 960)


def _has_real_place_hero(mission_venue: dict | None, vid: str) -> bool:
    """National-park (and any other) hero already on the page. Leave those pages alone."""
    hero = hero_illustration_path(mission_venue, vid)
    return bool(hero) and "sample-mission-dallas-zoo" not in hero


def _image_pixel_size(path: Path) -> tuple[int, int]:
    """Width and height from the file header. Pillow is optional."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        if w and h:
            return int(w), int(h)
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                if w and h:
                    return int(w), int(h)
            if marker in (0xD8, 0xD9):
                i += 2
                continue
            if i + 4 > len(data):
                break
            seglen = struct.unpack(">H", data[i + 2 : i + 4])[0]
            i += 2 + seglen
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        j = data.find(b"VP8X")
        if j != -1 and j + 18 <= len(data):
            payload = data[j + 8 : j + 18]
            w = 1 + int.from_bytes(payload[4:7], "little")
            h = 1 + int.from_bytes(payload[7:10], "little")
            if w and h:
                return w, h
        j = data.find(b"VP8 ")
        if j != -1:
            k = data.find(b"\x9d\x01\x2a", j)
            if k != -1 and k + 7 <= len(data):
                w = struct.unpack("<H", data[k + 3 : k + 5])[0] & 0x3FFF
                h = struct.unpack("<H", data[k + 5 : k + 7])[0] & 0x3FFF
                if w and h:
                    return int(w), int(h)
    return (640, 640)


def _listed_animal_photo_file(it: dict) -> Path | None:
    """Repo photo of this catalog animal. Never the shared Dallas sample."""
    cid = str(it.get("catalog_id") or "").strip()
    candidates: list[Path] = []
    if cid:
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            candidates.append(FIELD / "photos" / f"{cid}{ext}")
    raw = str(it.get("photo") or "").split("?", 1)[0].strip()
    if raw and "sample-mission-dallas-zoo" not in raw:
        rel = raw
        if rel.startswith("/field-pack/"):
            rel = rel[len("/field-pack/") :]
        elif rel.startswith("/"):
            rel = ""
        if rel and ".." not in rel and not rel.startswith("http"):
            candidates.append(FIELD / rel)
    for path in candidates:
        if not path.is_file():
            continue
        if "sample-mission-dallas-zoo" in path.name:
            continue
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        if "np-hero-" in path.name or "/media/maps/" in str(path):
            continue
        return path
    return None


def venue_listed_animal_photo(mission_venue: dict | None, vid: str = "") -> dict | None:
    """One photo of an animal on this venue's own items list.

    Zoo, aquarium, and museum pages only. Parks and any page that already has a
    hero stay untouched. Wonder finds and hunt lines without a catalog_id are
    not this venue's animal list. Returns None when nothing qualifies.
    """
    mission = mission_venue or {}
    vid = vid or str(mission.get("slug") or "")
    if venue_type_kind(mission) not in _PLACE_PHOTO_KINDS:
        return None
    if _has_real_place_hero(mission, vid):
        return None
    depth = catalog_depth()
    for it in mission.get("items") or []:
        if not isinstance(it, dict):
            continue
        fid = str(it.get("id") or "")
        if fid.startswith("w_") or str(it.get("zone") or "").lower() == "wonder":
            continue
        cid = str(it.get("catalog_id") or "").strip()
        if not cid:
            continue
        if not _item_presence_ok(it, mission):
            continue
        card = depth.get(cid) or {}
        name = str(card.get("name") or "").strip() or _item_sheet_label(it)
        if not name or re.search(r"\bfree\b", name, re.I):
            continue
        path = _listed_animal_photo_file(it)
        if path is None:
            continue
        try:
            rel = path.relative_to(FIELD).as_posix()
        except ValueError:
            continue
        pack = str(card.get("packTemplate") or "")
        exhibit = pack == "exhibits" or cid.startswith(("sci-", "cm-"))
        if exhibit:
            caption = f"{name} — one of the stops on this hunt"
        else:
            caption = f"{name} — one of the animals on this hunt"
        width, height = _image_pixel_size(path)
        variants: list[str] = []
        for w in _PLACE_PHOTO_WIDTHS:
            webp = path.with_name(f"{path.stem}-{w}-v1.webp")
            if webp.is_file():
                variants.append(f"{webp.relative_to(FIELD).as_posix()} {w}w")
        return {
            "catalog_id": cid,
            "name": name,
            "caption": caption,
            "alt": name,
            "rel": rel,
            "abs_url": f"{SITE}/field-pack/{rel}",
            "width": width,
            "height": height,
            "srcset": ", ".join(variants),
            "pos": _photo_position(card, it),
        }
    return None


def place_photo_figure(photo: dict) -> str:
    """Modest photo under the H1. Eager, fetchpriority=high (mobile LCP), sized, existing WebP variants when present."""
    srcset = ""
    if photo.get("srcset"):
        srcset = (
            f'<source type="image/webp" srcset="{esc(photo["srcset"])}" '
            f'sizes="(max-width: 420px) 220px, 220px" />'
        )
    pos = _photo_position_attr(photo.get("pos") or "")
    picture = (
        f'<picture>{srcset}<img src="{esc(photo["rel"])}" alt="{esc(photo["alt"])}" '
        f'width="{int(photo["width"])}" height="{int(photo["height"])}" '
        f'loading="eager" fetchpriority="high" decoding="async"{pos} /></picture>'
        if srcset
        else (
            f'<img src="{esc(photo["rel"])}" alt="{esc(photo["alt"])}" '
            f'width="{int(photo["width"])}" height="{int(photo["height"])}" '
            f'loading="eager" fetchpriority="high" decoding="async"{pos} />'
        )
    )
    return (
        f'<figure class="seo-place-photo">{picture}'
        f'<figcaption>{esc(photo["caption"])}</figcaption></figure>'
    )


def _bump_seo_css_ver(html: str) -> str:
    return re.sub(
        r'(href="/field-pack/css/seo-venue\.css\?v=)\d+',
        rf"\g<1>{SEO_CSS_VER}",
        html,
        count=1,
    )


def _insert_place_photo_figure(html: str, figure: str) -> str:
    html = re.sub(
        r"\n?\s*<figure class=\"seo-place-photo\">.*?</figure>",
        "",
        html,
        count=1,
        flags=re.S,
    )
    m = re.search(r"<h1\b[^>]*>.*?</h1>", html, re.S)
    if not m:
        return html
    return html[: m.end()] + "\n        " + figure + html[m.end() :]


def _swap_share_image(html: str, abs_url: str) -> str:
    html = re.sub(
        r'(<meta\s+property="og:image"\s+content=")[^"]+(")',
        rf"\g<1>{abs_url}\2",
        html,
        count=1,
    )
    html = re.sub(
        r'(<meta\s+name="twitter:image"\s+content=")[^"]+(")',
        rf"\g<1>{abs_url}\2",
        html,
        count=1,
    )
    return html


# Pages whose tests lock seo-venue.css to SEO_CSS_VER even when they get no photo.
_SEO_CSS_LOCK_PAGES = (
    "index.html",
    "yellowstone/index.html",
    "cairo-zoo/index.html",
    "houston-zoo/index.html",
    "dallas-zoo/index.html",
)


def apply_listed_place_photos() -> int:
    """Insert a listed-animal photo into existing place pages. Add only.

    Does not rebuild the page, so titles, descriptions, H1s, and other visible
    lines stay as they are. Parks and pages that already have a hero are left
    byte-for-byte except the shared CSS cache-bust on the locked pages.
    """
    shown: list[tuple[str, str, str]] = []
    skipped: list[tuple[str, str]] = []
    unchanged_hero = 0
    unchanged_kind = 0
    for path in sorted(VENUE_DATA_DIR.glob("*.json")):
        mission = json.loads(path.read_text(encoding="utf-8"))
        vid = str(mission.get("slug") or path.stem)
        kind = venue_type_kind(mission)
        page = FIELD / vid / "index.html"
        if not page.is_file():
            continue
        if kind not in _PLACE_PHOTO_KINDS:
            unchanged_kind += 1
            continue
        if _has_real_place_hero(mission, vid):
            unchanged_hero += 1
            continue
        photo = venue_listed_animal_photo(mission, vid)
        if not photo:
            skipped.append((vid, kind))
            continue
        html = page.read_text(encoding="utf-8")
        html = _swap_share_image(html, photo["abs_url"])
        html = _insert_place_photo_figure(html, place_photo_figure(photo))
        html = _bump_seo_css_ver(html)
        page.write_text(html, encoding="utf-8")
        shown.append((vid, photo["catalog_id"], photo["name"]))
    for rel in _SEO_CSS_LOCK_PAGES:
        page = FIELD / rel
        if not page.is_file():
            continue
        html = page.read_text(encoding="utf-8")
        bumped = _bump_seo_css_ver(html)
        if bumped != html:
            page.write_text(bumped, encoding="utf-8")
    print(f"place photos shown: {len(shown)}")
    print(f"place photos skipped (no listed animal photo): {len(skipped)}")
    print(f"unchanged hero pages among zoo/aquarium/museum: {unchanged_hero}")
    print(f"unchanged other kinds (parks and the rest): {unchanged_kind}")
    for vid, cid, name in shown[:12]:
        print(f"  photo {vid} -> {cid} ({name})")
    if len(shown) > 12:
        print(f"  … {len(shown) - 12} more")
    print("skipped:")
    for vid, kind in skipped:
        print(f"  skip {kind} {vid}")
    return 0


def last_checked_chip_html(iso: str) -> str:
    """Visible 'Last checked' line. Empty when no real date exists."""
    label = venue_last_checked_label(iso)
    if not label:
        return ""
    return (
        f'<p class="seo-last-checked">Last checked: {esc(label)}</p>'
    )


def venue_json_ld(v: dict, url: str) -> str:
    steps = []
    for i, t in enumerate((v.get("hunt") or [])[:HUNT_TEASER_MAX], 1):
        steps.append(
            {
                "@type": "HowToStep",
                "position": i,
                "text": t,
            }
        )
    if not steps:
        steps = [{"@type": "HowToStep", "position": 1, "text": f"Explore {v['name']} with kids using the shortlist."}]

    hunt_name = seo_hunt_label(v)
    # 2026-11-16: LD name/headline match the title. The 24 scavenger test/comparison pages
    # keep the legacy LD text until the ~2026-12-10 judge date (they stay byte-identical).
    if (v.get("id") or "") in LEGACY_LD_SLUGS:
        hunt_name = f"{v['name']}{LEGACY_LD_TAIL}"
    howto = {
        "@context": "https://schema.org",
        "@type": "HowTo",
        "name": hunt_name,
        "description": meta_for(v),
        "totalTime": "PT2H",
        "tool": [
            {
                "@type": "HowToTool",
                "name": (
                    "Phone or laptop (cards, photos, cams)"
                    if venue_streams_public_cams(v)
                    else "Phone or laptop (cards and photos)"
                ),
            },
            {"@type": "HowToTool", "name": "Optional printed one-page hunt sheet"},
        ],
        "step": steps,
        "url": url,
    }
    mission = load_mission_venue(str(v.get("id") or ""))
    checked = venue_last_checked_iso(mission, v)
    image = venue_article_image_url(mission, v, str(v.get("id") or ""))
    article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": hunt_name,
        "description": meta_for(v),
        "author": {"@type": "Organization", "name": BRAND_NAME},
        "publisher": {
            "@type": "Organization",
            "name": BRAND_NAME,
            "url": f"{SITE}/start/",
            "logo": {"@type": "ImageObject", "url": f"{SITE}/pwa/icon-512.png"},
        },
        "mainEntityOfPage": url,
        "about": {"@type": "Place", "name": v["name"], "address": v.get("location") or ""},
    }
    if image:
        article["image"] = image
    if checked:
        article["dateModified"] = checked
    return json.dumps(howto, ensure_ascii=False) + "\n" + json.dumps(article, ensure_ascii=False)



def load_mission_venue(slug: str) -> dict | None:
    p = VENUE_DATA_DIR / f"{slug}.json"
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


# Authoring-only: stay on disk in data/venues/*.json, never in public #venue-data.
PUBLIC_VENUE_DROP_KEYS = ("research_notes", "presence_sources")
# Shared type kits + generic bonus/alpha pools are identical on every page.
# Engine prefers venue.bonus_hunt / venue.alpha_hunt. Full bonus-hunts.json is
# ~549KB (all venue packs) — leave shared blobs on disk; do not fetch per page.


def public_mission_venue(mission_venue: dict) -> dict:
    """Browser #venue-data: drop authoring notes/sources. Keep hunt packs."""
    out = json.loads(json.dumps(mission_venue))
    for key in PUBLIC_VENUE_DROP_KEYS:
        out.pop(key, None)
    return out


def public_bonus_hunts_embed(
    bonus_all: dict | None, slug: str, mission_venue: dict | None = None
) -> dict:
    """Per-slug overlay only. Shared kits/generic stay on disk for authoring."""
    src = bonus_all if isinstance(bonus_all, dict) else {}
    mission = mission_venue if isinstance(mission_venue, dict) else {}
    one = (src.get("venues") or {}).get(slug)
    if not one and isinstance(mission.get("bonus_hunt"), dict):
        one = mission["bonus_hunt"]
    alpha_all = src.get("alpha") or {}
    alpha_one = (alpha_all.get("venues") or {}).get(slug)
    if not alpha_one and isinstance(mission.get("alpha_hunt"), dict):
        alpha_one = mission["alpha_hunt"]
    out = {
        "version": src.get("version", 1),
        "venues": {slug: one} if one and slug else {},
    }
    # No shared alpha.generic — venue.alpha_hunt or bonus fallback is enough.
    if alpha_one and slug:
        out["alpha"] = {"venues": {slug: alpha_one}}
    return out


def load_bonus_hunts() -> dict:
    if not BONUS_HUNTS_JSON.is_file():
        return {}
    try:
        data = json.loads(BONUS_HUNTS_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def default_mission_via_node(venue: dict) -> dict:
    """Run mission-engine.js in Node for SEO default list (age 4-5, half day)."""
    script = r"""
const fs = require('fs');
const vm = require('vm');
const ctx = { console, globalThis: {} };
vm.createContext(ctx);
const engine = fs.readFileSync(process.argv[1], 'utf8');
vm.runInContext(engine + '\nthis.FPMission = globalThis.FPMission;', ctx);
const venue = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const challenges = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const wonders = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
const FP = ctx.FPMission || ctx.globalThis.FPMission;
const mission = FP.selectMission(venue, challenges, { age: '4-5', time: 'half', name: '', seed: 1 }, wonders);
process.stdout.write(JSON.stringify(mission));
"""
    proc = subprocess.run(
        [
            "node",
            "-e",
            script,
            str(MISSION_ENGINE),
            str(VENUE_DATA_DIR / f"{venue['slug']}.json"),
            str(CHALLENGES_JSON),
            str(WONDERS_JSON),
        ],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def hunt_lines_from_mission(mission: dict) -> list[str]:
    """Classic Find these + Bonus — same default sheet the print drawer shows."""
    lines: list[str] = []
    for it in mission.get("finds") or []:
        label = (
            it.get("display_label") or it.get("label") or it.get("name") or ""
        ).strip()
        blurb = (it.get("one_liner") or "").strip()
        zone = (it.get("zone") or "").strip()
        # Match mission-ui Classic print: always "blurb · zone" (do not skip
        # when the zone words already appear in the blurb, e.g. "animal guide").
        small = blurb
        if zone:
            small = f"{blurb} · {zone}" if blurb else zone
        if label and small:
            lines.append(f"{label} — {small}")
        elif label or small:
            lines.append(label or small)
    for c in mission.get("challenges") or []:
        text = (c.get("text") if isinstance(c, dict) else str(c or "")).strip()
        if text:
            lines.append(text)
    return lines


def content_mode_of(mission_venue: dict, catalog_v: dict | None = None) -> str:
    """SEO body mode. Template / unaudited lists never show a fake species grid."""
    conf = (mission_venue or {}).get("list_confidence") or ""
    if conf == "template":
        return "wonder"
    m = (mission_venue or {}).get("content_mode") or ""
    if m in ("wonder", "hybrid", "curated"):
        # Hybrid without print-safe named items → wonder page body
        if m == "hybrid" and not _print_safe_items(mission_venue):
            return "wonder"
        return m
    by = (mission_venue or {}).get("verified_by") or ""
    if by == "catalog-scaffold" or conf == "template":
        return "wonder"
    if by == "owner" or conf == "audited":
        return "curated"
    # "research" alone is not a collection census
    q = (catalog_v or {}).get("quality") or ""
    return "wonder" if conf == "template" else ("curated" if q == "full" and conf == "partial" else "wonder")


def _do_not_list_keys(mission_venue: dict) -> set[str]:
    keys: set[str] = set()
    for row in (mission_venue or {}).get("do_not_list") or []:
        if isinstance(row, str):
            keys.add(row.lower())
            continue
        if not isinstance(row, dict):
            continue
        for k in ("catalog_id", "name", "id"):
            if row.get(k):
                keys.add(str(row[k]).lower())
    return keys


def _item_presence_ok(it: dict, mission_venue: dict) -> bool:
    """Mirror mission-engine itemPresenceOk for SEO shortlist / start-here."""
    if not it:
        return False
    fid = str(it.get("id") or "")
    if fid.startswith("w_") or str(it.get("zone") or "").lower() == "wonder":
        return True
    p = str(it.get("presence") or "").lower()
    if p == "absent":
        return False
    label = str(it.get("display_label") or it.get("label") or it.get("name") or "").lower()
    cid = str(it.get("catalog_id") or "").lower()
    for row in (mission_venue or {}).get("do_not_list") or []:
        if isinstance(row, str):
            ban_name, ban_cat = row.lower(), ""
        elif isinstance(row, dict):
            ban_name = str(row.get("name") or "").lower()
            ban_cat = str(row.get("catalog_id") or "").lower()
        else:
            continue
        if ban_name and len(ban_name) >= 4 and ban_name in label:
            return False
        if ban_cat and cid == ban_cat:
            if p in ("verified", "high") and ban_name and ban_name not in label:
                pass  # soft label + verified photo reuse
            elif p not in ("verified", "high"):
                return False
            elif not ban_name:
                return False
    if p in ("template", "medium"):
        return False
    if p in ("verified", "high"):
        return True
    conf = (mission_venue or {}).get("list_confidence") or ""
    if conf == "audited":
        return True
    if conf == "template":
        return False
    if conf == "partial":
        return True
    return False


def _print_safe_items(mission_venue: dict) -> list[dict]:
    return [it for it in (mission_venue or {}).get("items") or [] if _item_presence_ok(it, mission_venue)]


def _item_sheet_label(it: dict) -> str:
    return (it.get("display_label") or it.get("label") or it.get("name") or "").strip()


def _featured_from_mission(mission_venue: dict, catalog_v: dict | None = None) -> list[dict]:
    """Build SEO photo shortlist from print-safe mission items only."""
    feat_by_id = {
        f.get("id"): f for f in (catalog_v or {}).get("featured") or [] if f.get("id")
    }
    # Also index global catalog via mission catalog_id when available on catalog_v featured only
    out: list[dict] = []
    for it in _print_safe_items(mission_venue):
        cid = (it.get("catalog_id") or "").strip()
        iid = (it.get("id") or "").replace("_", "-")
        feat = feat_by_id.get(cid) or feat_by_id.get(iid) or {}
        name = _item_sheet_label(it) or feat.get("name") or "Stop"
        out.append(
            enrich_item(
                {
                    "id": cid or iid,
                    "name": name,
                    "emoji": it.get("emoji") or feat.get("emoji") or "",
                    "blurb": it.get("one_liner") or feat.get("blurb") or "",
                    "photo": feat.get("photo") or it.get("photo") or "",
                    "key": feat.get("key") or {},
                    "links": feat.get("links") or {},
                    "packTemplate": feat.get("packTemplate") or "",
                    "qa_card": it.get("qa_card") or {},
                    "find_kind": it.get("find_kind") or "",
                }
            )
        )
    return out


def map_card_html(mission_venue: dict) -> str:
    """Official map card — thumbnail + hover/focus enlarge when image URL known."""
    media = (mission_venue or {}).get("media") or {}
    page = (media.get("visitor_map_page") or mission_venue.get("official_url") or "").strip()
    img = (media.get("visitor_map_url") or "").strip()
    kind = (media.get("visitor_map_kind") or "page").strip()
    attr = (media.get("map_attribution") or "Official visitor map").strip()
    if not page and not img:
        return ""
    href = page or img
    def _safe_map_img(u: str) -> bool:
        u = (u or "").strip()
        if u.startswith("https://") or u.startswith("http://"):
            return True
        # Self-hosted previews (e.g. PDF→PNG) under /field-pack/media/maps/
        if u.startswith("/field-pack/media/maps/") and ".." not in u:
            return True
        return False

    has_img = _safe_map_img(img)
    is_pdf = ".pdf" in href.lower() or href.lower().endswith("/pdf")
    vt = str((mission_venue or {}).get("type") or "").lower()
    if "aquarium" in vt:
        map_kicker = "Aquarium map"
    elif "museum" in vt:
        map_kicker = "Museum map"
    elif "zoo" in vt:
        map_kicker = "Zoo map"
    elif "park" in vt:
        map_kicker = "Park map"
    else:
        map_kicker = "Visitor map"
    # Prefer image mode whenever we have a verified map image (kind may lag)
    if has_img and kind in ("image", "page", ""):
        # Local previews don't need no-referrer; remote maps keep it for fewer hotlink blocks
        refpol = "" if img.startswith("/") else ' referrerpolicy="no-referrer"'
        ext_label = "Open PDF on official site ↗" if is_pdf else "Open on official site ↗"
        # Click pins enlarge in-page; external leave is a small secondary link only
        return f"""
    <div class="seo-map-card seo-map-card-image seo-map-has-preview no-print" data-map-preview>
      <button type="button" class="seo-map-enlarge-hit" aria-expanded="false" aria-controls="seo-map-preview-panel" aria-label="Enlarge visitor map">
        <span class="seo-map-thumb-wrap">
          <img class="seo-map-thumb" src="{esc(map_webp(img, 640))}" alt="Visitor map preview" width="640" height="400" loading="lazy" decoding="async"{refpol} />
          <span class="seo-map-hover-hint" aria-hidden="true">Tap to enlarge</span>
        </span>
      </button>
      <div class="seo-map-card-body">
        <span class="seo-map-kicker">{esc(map_kicker)}</span>
        <strong>Visitor map</strong>
        <small>{esc(attr)} · tap to enlarge</small>
        <a class="seo-map-ext-link" href="{esc(href)}" target="_blank" rel="noopener noreferrer">{esc(ext_label)}</a>
      </div>
      <div class="seo-map-preview" id="seo-map-preview-panel" role="dialog" aria-label="Enlarged visitor map" hidden>
        <button type="button" class="seo-map-preview-close" aria-label="Close enlarged map">×</button>
        <img src="{esc(map_webp(img, 1400))}" alt="Enlarged visitor map"{_local_img_size_attrs(map_webp(img, 1400))} loading="lazy" decoding="async"{refpol} />
        <span class="seo-map-preview-cap">
          {esc(attr)}
          · <a class="seo-map-preview-ext" href="{esc(href)}" target="_blank" rel="noopener noreferrer">{esc(ext_label)}</a>
        </span>
      </div>
    </div>"""
    tab_note = "PDF · opens in a new tab" if is_pdf else "opens in a new tab"
    cta = "Open the print map (PDF)" if is_pdf else "Open the official map page"
    return f"""
    <a class="seo-map-card no-print" href="{esc(href)}" target="_blank" rel="noopener noreferrer">
      <span class="seo-map-icon" aria-hidden="true">🗺️</span>
      <span class="seo-map-card-body">
        <span class="seo-map-kicker">Official map</span>
        <strong>{cta}</strong>
        <small>{esc(attr)} · {tab_note}</small>
      </span>
      <span class="seo-map-go" aria-hidden="true">→</span>
    </a>"""

def is_wonder_find(find: dict) -> bool:
    """True flexible backups (taller than you, three colors) — not real animals/exhibits.

    Animals carry catalog_id and belong in photo shortlist / Q&A, not emoji stubs.
    """
    if not find:
        return False
    if find.get("catalog_id"):
        return False
    fid = str(find.get("id") or "")
    if fid.startswith("w_"):
        return True
    # Wonder-pool items never use catalog_id; zone sometimes tagged Wonder
    zone = str(find.get("zone") or "").lower()
    if zone == "wonder":
        return True
    # Abstract backup: no catalog link and not a venue item id pattern
    return not fid or fid.startswith("w")


def hunt_teaser_html(hunt_lis: str) -> str:
    """Short title + quiet print link. Example finds stay collapsed."""
    if not (hunt_lis or "").strip():
        return ""
    essay = f"<p>{HUNT_BLOCK_P}</p>" if HUNT_BLOCK_P else ""
    return f"""
    <section class="seo-list-block seo-hunt-block" aria-labelledby="hunt-heading">
      <h2 id="hunt-heading">{esc(HUNT_H2)}</h2>
      {essay}
      <p class="seo-hunt-action seo-hunt-action-quiet"><a href="#mission" class="seo-hunt-print-link" data-how="print-hunt">{esc(CTA_SETUP_HUNT)}</a></p>
      <details class="seo-hunt-examples">
        <summary>{esc(HUNT_EXAMPLES_SUMMARY)}</summary>
        <ol class="seo-hunt-list">
          {hunt_lis}
        </ol>
      </details>
    </section>"""


def quiet_hero_lead(v: dict, mission_venue: dict | None = None) -> str:
    """One quiet line from the venue tagline/blurb. Drop dual-mode essays."""
    raw = (
        ((mission_venue or {}).get("tagline") or "").strip()
        or (v.get("blurb") or "").strip()
    )
    if not raw:
        return ""
    low = raw.lower()
    if "print a hunt" in low or "talk prompts" in low:
        return ""
    # "T. rex" is an initial, not the end of the sentence.
    line = re.split(r"(?<!\b[A-Za-z])\.\s+", raw, maxsplit=1)[0].strip()
    if line.endswith("."):
        line = line[:-1]
    return line


def wonder_grid_html(mission: dict) -> str:
    """Emoji tiles for flexible backups only — animals stay out of this block."""
    finds = [f for f in (mission.get("finds") or []) if is_wonder_find(f)][:8]
    if not finds:
        return ""
    tiles = "".join(
        f"""<li class="seo-wonder-tile">
        <span class="seo-wonder-emoji" aria-hidden="true">{esc(f.get("emoji") or "✨")}</span>
        <strong>{esc(f.get("label") or "Wonder")}</strong>
        <small>{esc(_card_blurb(f.get("one_liner") or "") or f.get("one_liner") or "")}</small>
      </li>"""
        for f in finds
    )
    return f"""
    <section class="seo-wonder-block" aria-labelledby="wonder-heading">
      <h2 id="wonder-heading">Also look for</h2>
      <ul class="seo-wonder-grid">{tiles}</ul>
    </section>"""


def page_mission_chrome_html(
    home_href: str = "",
    *,
    home_sub: str | None = None,
    venue_kind: str = "",
    place_id: str = "",
) -> str:
    """Option A: two side-by-side choice cards (Going soon / Not yet → VFT)."""
    href = home_href or not_yet_vft_href(place_id, venue_kind)
    if home_sub is None:
        sub = fork_home_sub_for_kind(venue_kind) if (venue_kind or place_id) else FORK_HOME_SUB
    else:
        sub = home_sub
    return f"""
        <div class="seo-fork-wrap no-print">
        <div class="seo-fork" aria-label="Going soon or not yet">
          <button type="button" class="seo-fork-card seo-fork-going" id="mission-open-btn" data-how="going-soon" aria-haspopup="dialog" aria-controls="mission-drawer">
            <strong class="seo-fork-title">{esc(FORK_GOING_TITLE)}</strong>
            <span class="seo-fork-sub">{esc(FORK_GOING_SUB)}</span>
            {f'<span class="seo-fork-cap">{esc(FORK_GOING_CAPTION)}</span>' if FORK_GOING_CAPTION else ""}
            <span class="print-spec seo-fork-print-spec">{esc(PRINT_SPEC)}</span>
          </button>
          <a class="seo-fork-card seo-fork-home" href="{esc(href)}" data-how="not-going-yet">
            <strong class="seo-fork-title">{esc(FORK_HOME_TITLE)}</strong>
            <span class="seo-fork-sub">{esc(sub)}</span>
            {f'<span class="seo-fork-cap">{esc(FORK_HOME_CAPTION)}</span>' if FORK_HOME_CAPTION else ""}
          </a>
        </div>
        <p class="seo-fork-all-places">
          <a href="/field-pack/">{esc(FORK_ALL_PLACES_LABEL)}</a>
        </p>
        </div>"""


def customize_after_stops_html() -> str:
    """Customize opens the hunt modal (no duplicate Who/Time/Style on the page)."""
    return f"""
    <p class="seo-customize-row no-print">
      <button type="button" class="seo-customize-open" id="seo-customize-open" data-how="open-customize" aria-haspopup="dialog" aria-controls="mission-drawer">
        <span id="seo-customize-summary">{esc(CUSTOMIZE_SUMMARY_DEFAULT)}</span>
      </button>
    </p>"""


def sticky_hunt_bar_html(slug: str | None = None) -> str:
    """Bottom sticky: live animal count + primary print action.

    The 12 test slugs use the same wording as the printable-hunt button and
    open the same drawer. Every other page keeps the count line and Print.
    """
    if slug in BLOCK_SLUGS:
        return sticky_single_print_html()
    return f"""
  <div class="seo-hunt-sticky no-print" id="seo-hunt-sticky" hidden>
    <p class="seo-hunt-sticky-copy" id="seo-hunt-sticky-label"><span id="seo-hunt-count"></span>Suggested stops · Print (1 page)</p>
    <button type="button" class="btn btn-primary seo-sticky-print" id="seo-sticky-print" data-how="print-hunt">{esc(CTA_PRINT)}</button>
    <p class="print-spec seo-sticky-print-spec">{esc(PRINT_SPEC)}</p>
  </div>"""


def offer_sentence_html() -> str:
    """Removed: fork cards already explain Going soon / Not yet."""
    return ""


def _photo_src(photo: str) -> str:
    photo = (photo or "").strip()
    if not photo:
        return ""
    if photo.startswith("/field-pack/"):
        return photo[len("/field-pack/") :]
    return photo


# Catalog photoPosition values are "50% 22%" style object-position hints.
_PHOTO_POS_RE = re.compile(
    r"^(?:"
    r"(?:\d{1,3}(?:\.\d+)?%|0|left|center|right|top|bottom)"
    r"(?:\s+(?:\d{1,3}(?:\.\d+)?%|0|left|center|right|top|bottom))?"
    r")$"
)


def _photo_position(*sources: dict | None) -> str:
    """First valid catalog photoPosition / photoFocus. Empty if none."""
    for src in sources:
        if not src:
            continue
        raw = str(src.get("photoPosition") or src.get("photoFocus") or "").strip()
        if raw and _PHOTO_POS_RE.fullmatch(raw):
            return raw
    return ""


def _photo_position_attr(pos: str) -> str:
    if not pos:
        return ""
    return f' style="object-position: {esc(pos)}"'


def _card_thumb_img(
    src: str,
    *,
    alt: str = "",
    pos: str = "",
    loading: str = "lazy",
) -> str:
    """Square card thumbnail. CSS frames to 1:1; honor catalog crop when present."""
    pos_attr = _photo_position_attr(pos)
    alt_attr = f' alt="{esc(alt)}"' if alt else ' alt=""'
    return (
        f'<img src="{esc(src)}"{alt_attr} width="640" height="640" '
        f'loading="{loading}" decoding="async"{pos_attr} />'
    )


def _strip_photo_file(src: str):
    """Local file for a field-pack photo src, or None when it is not on disk."""
    path = (src or "").split("?", 1)[0].strip()
    if not path or path.startswith("http"):
        return None
    if path.startswith("/field-pack/"):
        path = path[len("/field-pack/") :]
    if path.startswith("/") or ".." in path:
        return None
    f = FIELD / path
    return f if f.is_file() else None


def _strip_candidate(cid: str, photo: str, name: str, pos_src: dict | None = None) -> dict | None:
    """One published card whose photo is already a file this place can show."""
    cid = (cid or "").strip()
    if not cid or cid not in published_card_ids():
        return None
    src = _photo_src(photo)
    if not src and (FIELD / "photos" / f"{cid}.jpg").is_file():
        src = f"photos/{cid}.jpg?v=img2"
    if not src:
        return None
    bare = src.split("?", 1)[0]
    if "np-hero-" in bare or "/media/maps/" in bare or bare.endswith(".pdf"):
        return None
    if _strip_photo_file(src) is None:
        return None
    depth = catalog_depth().get(cid) or {}
    card_name = str(depth.get("name") or name or "").strip()
    if not card_name or card_name == "Stop":
        return None
    return {
        "id": cid,
        "name": card_name,
        "src": src,
        "pos": _photo_position(pos_src or {}, depth),
    }


def picture_strip_sources(
    v: dict,
    mission_venue: dict | None,
    mission: dict | None,
    home_items: list[dict] | None,
) -> list[dict]:
    """Animal cards in the same order the page already links them.

    Start-here, then park-animal thumbs, then the at-home list. That keeps
    the link-mesh 'first cards' prefix stable when the strip is inserted
    above those sections.
    """
    ordered: list[dict] = []
    seen: set[str] = set()

    def add(cand: dict | None) -> None:
        if not cand or cand["id"] in seen:
            return
        seen.add(cand["id"])
        ordered.append(cand)

    feat_by_id = {f.get("id"): f for f in (v.get("featured") or []) if f.get("id")}
    if mission_venue and mission:
        for p in _route_90m_picks(mission_venue, mission):
            cat_id = (p.get("catalog_id") or "").replace("_", "-") or str(p.get("id") or "").replace("_", "-")
            feat = feat_by_id.get(cat_id) or feat_by_id.get(p.get("id") or "") or {}
            add(
                _strip_candidate(
                    (p.get("catalog_id") or "").strip() or cat_id,
                    str(feat.get("photo") or p.get("photo") or ""),
                    str(feat.get("name") or _item_sheet_label(p) or ""),
                    feat or p,
                )
            )
    for animal in animals_for_park(str(v.get("id") or "")):
        add(_strip_candidate(animal["id"], animal.get("photo") or "", animal.get("name") or "", animal))
    for it in home_items or []:
        add(
            _strip_candidate(
                str(it.get("id") or ""),
                str(it.get("photo") or ""),
                str(it.get("name") or ""),
                it,
            )
        )
    return ordered


def picture_strip_html(place_id: str, items: list[dict]) -> str:
    """Horizontal scroll of existing animal photos. Empty when the place has none."""
    tiles: list[str] = []
    for i, it in enumerate(items):
        loading = "eager" if i < 3 else "lazy"
        img = _card_thumb_img(it["src"], alt=it["name"], pos=it.get("pos") or "", loading=loading)
        href = f"/field-pack/cards/{esc(it['id'])}/#from={esc(place_id)}"
        tiles.append(f'<a class="seo-pic-tile" href="{href}">{img}</a>')
    if not tiles:
        return ""
    return '<div class="seo-pic-strip">' + "".join(tiles) + "</div>"


def hero_picture_block(strip_html: str, chips_html: str) -> str:
    """Strip directly under the H1, with the visit-fact row beneath it.

    No strip → empty, so the rest of the hero stays byte-for-byte.
    """
    if not strip_html:
        return ""
    block = "\n        " + strip_html
    if chips_html.strip():
        block += chips_html
    return block


def _route_90m_picks(mission_venue: dict, mission: dict) -> list[dict]:
    """Same pick order as the start-here section (print-safe route_90m, else mission finds)."""
    safe = _print_safe_items(mission_venue)
    items = {it.get("id"): it for it in safe}
    picks: list[dict] = []
    for rid in (mission_venue.get("route_90m") or [])[:3]:
        if rid in items:
            picks.append(items[rid])
    if len(picks) < 3:
        for f in mission.get("finds") or []:
            if len(picks) >= 3:
                break
            if not any(p.get("id") == f.get("id") for p in picks):
                picks.append(f)
    return picks[:3]


def _start_here_catalog_ids(mission_venue: dict, mission: dict) -> set[str]:
    out: set[str] = set()
    for p in _route_90m_picks(mission_venue, mission):
        cid = (p.get("catalog_id") or "").strip()
        if cid:
            out.add(cid)
        elif p.get("id"):
            out.add(str(p["id"]).replace("_", "-"))
    return out


def _card_blurb(text: str) -> str:
    """Use a one-liner only if it reads as a full clue, not a 2–3 word stub."""
    t = (text or "").strip()
    if not t:
        return ""
    # Cryptic stubs create more questions than they answer
    if len(t.split()) < 5 and len(t) < 28:
        return ""
    return t


def route_90m_html(mission_venue: dict, mission: dict, catalog_v: dict | None = None) -> str:
    """Short-visit picks: 2–3 real stops with photos — the “start here” path.

    Exists so a half-day page still answers “we only have an hour.”
    Not a second shortlist: same finds, tighter cut, numbered.
    No separate “First stop” tip — the numbered cards are the plan.
    """
    # catalog featured: id (sci-dinosaur) → photo/blurb
    feat_by_id = {f.get("id"): f for f in (catalog_v or {}).get("featured") or [] if f.get("id")}
    picks = _route_90m_picks(mission_venue, mission)
    if len(picks) < 2:
        return ""

    slug = mission_venue.get("slug") or ""
    n = min(3, len(picks))
    cards = []
    for i, p in enumerate(picks[:3], 1):
        cat_id = (p.get("catalog_id") or "").replace("_", "-") or (p.get("id") or "").replace("_", "-")
        feat = feat_by_id.get(cat_id) or feat_by_id.get(p.get("id") or "") or {}
        # also try matching featured by name-ish catalog ids already hyphenated
        if not feat and p.get("catalog_id"):
            feat = feat_by_id.get(p["catalog_id"]) or {}
        src = _photo_src(feat.get("photo") or p.get("photo") or "")
        if not src:
            for cand in (cat_id, p.get("catalog_id"), p.get("id")):
                cid = str(cand or "").replace("_", "-").strip()
                if cid and (FIELD / "photos" / f"{cid}.jpg").is_file():
                    src = f"photos/{cid}.jpg?v=img2"
                    break
        label = _item_sheet_label(p) or feat.get("name") or "Stop"
        emoji = p.get("emoji") or feat.get("emoji") or ""
        one = _card_blurb(p.get("one_liner") or feat.get("blurb") or "")
        # Prefer catalog id for public card pages; underscore venue ids won't resolve in catalog
        item_id = (p.get("catalog_id") or "").strip() or cat_id
        href = start_here_card_href(item_id, slug)
        if src:
            depth = catalog_depth().get(cat_id) or catalog_depth().get(p.get("catalog_id") or "") or {}
            media = _card_thumb_img(
                src,
                pos=_photo_position(feat, p, depth),
                loading="eager" if i == 1 else "lazy",
            )
        else:
            media = f'<span class="seo-start-emoji" aria-hidden="true">{esc(emoji or "✨")}</span>'
        cards.append(
            f"""<article class="seo-start-card">
        <a class="seo-start-card-main" href="{href}">
          <span class="seo-start-num" aria-hidden="true">{i}</span>
          {media}
          <span class="seo-start-meta">
            <strong>{esc(emoji + " " if emoji else "")}{esc(label)}</strong>
            {f"<small>{esc(one)}</small>" if one else ""}
          </span>
        </a>
        <p class="seo-start-actions">
          <a class="seo-start-talk" href="{href}">{esc(CTA_TALK_HOME)}</a>
          <button type="button" class="seo-start-hunt" data-how="print-hunt">{esc(CTA_ADD_HUNT)}</button>
        </p>
      </article>"""
        )

    lead_html = (
        f'<p class="seo-start-lead">{esc(START_HERE_LEAD)}</p>'
        if START_HERE_LEAD
        else ""
    )
    return f"""
    <section class="seo-start-here no-print" id="start-here" aria-labelledby="route90-heading">
      <h2 id="route90-heading">{esc(START_HERE_H2)}</h2>
      {lead_html}
      <div class="seo-start-grid">{"".join(cards)}</div>
    </section>"""


def mission_drawer_html(mission_venue: dict, mission: dict) -> str:
    """Slide-over drawer: filters + live sheet. Page stays clean; CTA opens this."""
    vid = mission_venue["slug"]
    loc = ", ".join(x for x in [mission_venue.get("city"), mission_venue.get("region")] if x)
    verified_line = print_status_line(mission_venue)
    mission_title = esc(mission.get("title") or f"Your Hunt at {mission_venue['name']}")
    age_label = esc(mission.get("ageLabel") or "Kids · 5–8")
    time_label = esc(mission.get("timeLabel") or "Half day")
    finds_html = "".join(
        f'<li class="mission-find">'
        f'<span class="mission-check" aria-hidden="true">☐</span>'
        f'<span class="mission-emoji">{esc(f.get("emoji") or "📍")}</span>'
        f'<span class="mission-find-body"><strong>{esc(f["label"])}</strong>'
        f'<small>{esc(f.get("one_liner") or "")}'
        f'{(" · " + esc(f["zone"])) if f.get("zone") else ""}</small></span></li>'
        for f in mission.get("finds") or []
    )
    ch_html = "".join(
        f'<li class="mission-challenge">'
        f'<span class="mission-check" aria-hidden="true">☐</span>'
        f"<span>{esc(c.get('text') or '')}</span></li>"
        for c in mission.get("challenges") or []
    )
    # 2026-11-16 gate B3: mission-ui.js renderSheet() fills both lists when the
    # drawer opens, so a server copy only duplicates the on-page Finds list.
    # The 24 frozen scavenger test/comparison pages keep the old markup.
    if vid not in FROZEN_PLACE_SLUGS:
        finds_html = ""
        ch_html = ""
    return f"""
  <span id="mission" class="mission-hash-alias" hidden></span>
  <span id="print" class="mission-hash-alias" hidden></span>
  <div class="mission-overlay no-print" id="mission-overlay" hidden>
    <div
      class="mission-drawer"
      id="mission-drawer"
      role="dialog"
      aria-modal="true"
      aria-labelledby="mission-heading"
      tabindex="-1"
    >
      <header class="mission-drawer-head">
        <div>
          <p class="mission-drawer-kicker"><a class="mission-home" href="{HOME_HREF}">KidZooKit</a> · <span class="mission-place-now">{esc(mission_venue.get("short_name") or mission_venue.get("name") or "This place")}</span> · <a class="mission-change-place" href="/field-pack/?find=1">Different place?</a></p>
          <h2 id="mission-heading">{esc(MISSION_DRAWER_H2)}</h2>
        </div>
        <button type="button" class="mission-drawer-close" id="mission-close" aria-label="Close">×</button>
      </header>
      <div class="mission-drawer-body">
        <aside class="mission-filters" id="mission-controls" aria-label="Personalize">
          <div class="mission-field mission-field-name">
            <label for="mission-name">Kid name <span class="mission-opt">(optional)</span></label>
            <input type="text" id="mission-name" maxlength="24" placeholder="e.g. Arya" autocomplete="off" />
            <p class="mission-privacy">Stays on this page — never sent anywhere.</p>
          </div>
          <div class="mission-field mission-field-who">
            <span class="mission-field-label" id="mission-who-label">Who’s going?</span>
            <div class="mission-seg" id="mission-who-seg" role="group" aria-labelledby="mission-who-label">
              <button type="button" class="mission-seg-btn" data-age="2-3">2–4</button>
              <button type="button" class="mission-seg-btn is-active" data-age="4-5" aria-pressed="true">5–8</button>
              <button type="button" class="mission-seg-btn" data-age="6-8">9–12</button>
              <button type="button" class="mission-seg-btn" data-age="adult">Adults</button>
            </div>
          </div>
          <div class="mission-field mission-field-time">
            <span class="mission-field-label" id="mission-time-label">How long?</span>
            <div class="mission-seg" id="mission-time-seg" role="group" aria-labelledby="mission-time-label">
              <button type="button" class="mission-seg-btn" data-time="90m">90 min</button>
              <button type="button" class="mission-seg-btn is-active" data-time="half" aria-pressed="true">Half day</button>
              <button type="button" class="mission-seg-btn" data-time="full">Full day</button>
            </div>
          </div>
          <div class="mission-field mission-field-hunt">
            <span class="mission-field-label" id="mission-hunt-label">Hunt style</span>
            <div class="mission-seg mission-seg-hunt" id="mission-hunt-seg" role="group" aria-labelledby="mission-hunt-label">
              <button type="button" class="mission-seg-btn is-active" data-hunt="classic" aria-pressed="true">
                Classic
                <small class="mission-seg-cap">{esc(HUNT_STYLE_CLASSIC_CAP)}</small>
              </button>
              <button type="button" class="mission-seg-btn mission-seg-bonus" data-hunt="bonus">
                Bonus
                <small class="mission-seg-cap">{esc(HUNT_STYLE_BONUS_CAP)}</small>
              </button>
              <button type="button" class="mission-seg-btn mission-seg-alpha" data-hunt="alpha">
                {esc(HUNT_STYLE_CHALLENGE_LABEL)}
                <small class="mission-seg-cap">{esc(HUNT_STYLE_CHALLENGE_CAP)}</small>
              </button>
            </div>
          </div>
          <div class="mission-field">
            <label for="mission-interest">What are they into? <span class="mission-opt">(optional)</span></label>
            <select id="mission-interest">
              <option value="">Any</option>
            </select>
          </div>
        </aside>
        <div class="mission-preview">
          <div class="mission-sheet" id="mission-sheet">
            <p class="ms-brand">KidZooKit{f' · {esc(loc)}' if loc else ""}</p>
            <h3 class="ms-title" id="mission-title">{mission_title}</h3>
            <p class="ms-meta" id="mission-meta">{age_label} · {time_label}</p>
            <p class="ms-kit-tier" id="mission-verified">{esc(verified_line)}</p>
            <h4 class="ms-section" id="mission-finds-heading">Find these</h4>
            <ol class="mission-finds" id="mission-finds" aria-label="Finds">{finds_html}</ol>
            <h4 class="ms-section" id="mission-bonus-heading">Bonus</h4>
            <ul class="mission-challenges" id="mission-challenges" aria-label="Challenges">{ch_html}</ul>
            <p class="ms-favorite">My favorite was _______________________</p>
            <p class="ms-footer">
              {freshness_span_html(vid)}
              · more at {SITE_HOST}/field-pack/{esc(vid)}/
            </p>
            <p class="ms-map-hint" id="mission-map-hint"></p>
          </div>
        </div>
      </div>
      <footer class="mission-drawer-foot">
        <button type="button" class="btn btn-ghost" id="mission-shuffle-btn">Give me different stops</button>
        <button type="button" class="btn btn-primary btn-big" id="mission-print-btn">{esc(MISSION_PRINT_BTN)}</button>
      </footer>
    </div>
  </div>
"""


def hero_illustration_path(mission_venue: dict | None, venue_id: str = "") -> str:
    """Relative path under /field-pack/ for park (or any) hero art, or empty."""
    media = (mission_venue or {}).get("media") or {}
    raw = (media.get("hero_illustration") or "").strip()
    if not raw and venue_id:
        candidate = FIELD / "photos" / f"np-hero-{venue_id}.jpg"
        if candidate.is_file():
            raw = f"/field-pack/photos/np-hero-{venue_id}.jpg"
    if not raw:
        return ""
    if raw.startswith("http"):
        return raw
    if raw.startswith("/field-pack/"):
        return raw
    if raw.startswith("/"):
        return raw
    return f"/field-pack/{raw.lstrip('/')}"


def hero_img_src(mission_venue: dict | None, venue_id: str = "", bust: str = "q2") -> str:
    """Browser-relative src (base href=/field-pack/) for hero image."""
    path = hero_illustration_path(mission_venue, venue_id)
    if not path:
        return ""
    # Strip /field-pack/ for base-relative URLs used on SEO pages
    if path.startswith("/field-pack/"):
        rel = path[len("/field-pack/") :]
    elif path.startswith("http"):
        return f"{path}?v={bust}" if "?" not in path else path
    else:
        rel = path.lstrip("/")
    return f"{rel}?v={bust}"


def render_mission_venue_page(v: dict, mission_venue: dict) -> str:
    """Full SEO venue page (photos + shortlist); mission opens in a drawer."""
    vid = v["id"]
    if vid in RESERVED:
        raise SystemExit(f"Venue id collides with reserved path: {vid}")
    url = f"{SITE}/field-pack/{vid}/"
    map_href = "/field-pack/#us-map"
    place, _, _ = type_bits(v)

    def soft_title(s: str) -> str:
        parts = []
        for w in (s or "").replace("_", " ").split():
            if not w:
                continue
            if "'" in w:
                a, b = w.split("'", 1)
                parts.append(
                    (a[:1].upper() + a[1:].lower())
                    + "'"
                    + (b[:1].upper() + b[1:].lower() if b else "")
                )
            else:
                parts.append(w[:1].upper() + w[1:].lower() if len(w) > 1 else w.upper())
        return " ".join(parts)

    loc_chip = " · ".join(
        x for x in [soft_title(place.replace("_", " ")), v.get("location") or ""] if x
    )
    mode = content_mode_of(mission_venue, v)
    last_v = (v.get("lastVerified") or mission_venue.get("last_verified") or "")[:7]

    mission = default_mission_via_node(mission_venue)
    hunt_from_mission = hunt_lines_from_mission(mission)
    if hunt_from_mission:
        v = dict(v)
        v["hunt"] = hunt_from_mission
    drawer = mission_drawer_html(mission_venue, mission)
    map_card = map_card_html(mission_venue)
    route90 = route_90m_html(mission_venue, mission, catalog_v=v)
    _vkind = str(v.get("type") or "")
    _vid = str(v.get("id") or "")
    customize = customize_after_stops_html()
    sticky = sticky_hunt_bar_html(vid)
    # Catalog ids already shown in “start here” — don’t repeat in shortlist grid
    start_exclude = _start_here_catalog_ids(mission_venue, mission)
    practical = mission_venue.get("practical") or {}
    # Prefer print-safe mission items over catalog.js animal pack (stops false elephants)
    v_body = dict(v)
    safe_feat = _featured_from_mission(mission_venue, catalog_v=v)
    if safe_feat:
        v_body["featured"] = safe_feat
    elif (mission_venue or {}).get("list_confidence") == "template":
        v_body["featured"] = []  # never show template catalog pack
    home_items = [enrich_item(it) for it in (v_body.get("featured") or v.get("featured") or [])]
    chrome = page_mission_chrome_html(
        home_href=not_yet_vft_href(
            _vid,
            _vkind,
            mission_venue=mission_venue,
            mission=mission,
            card_items=home_items,
        ),
        home_sub=fork_home_sub_for_kind(_vkind),
        venue_kind=_vkind,
        place_id=_vid,
    )
    home_sec = home_session_html(
        home_items,
        venue_kind=str(v.get("type") or ""),
        venue_id=str(v.get("id") or ""),
        place_name=str(
            (mission_venue or {}).get("name") or v.get("name") or v.get("shortName") or ""
        ),
        own_public_cams=bool((mission_venue or {}).get("own_public_cams")),
    )
    home_ids = {str(it.get("id") or "") for it in home_items if it.get("id")}
    shortlist_exclude = set(start_exclude) | home_ids
    if mode == "wonder":
        hunt = v.get("hunt") or []
        hunt_lis = "".join(
            f'<li><span class="seo-hunt-box" aria-hidden="true">☐</span><span>{esc(t)}</span></li>'
            for t in hunt[:HUNT_TEASER_MAX]
        )
        hunt_sec = hunt_teaser_html(hunt_lis) if hunt_lis else ""
        body = wonder_grid_html(mission) + hunt_sec
    elif mode == "hybrid":
        wonder_sec = wonder_grid_html(mission)
        body = unique_body(v_body, exclude_ids=shortlist_exclude) + wonder_sec
    else:
        body = unique_body(v_body, exclude_ids=shortlist_exclude)
    h1 = h1_for(v)
    title = title_for(v)
    desc = meta_for(v)
    listed_photo = venue_listed_animal_photo(mission_venue, vid)
    place_photo = ("\n        " + place_photo_figure(listed_photo)) if listed_photo else ""
    hero_abs = hero_illustration_path(mission_venue, vid)
    hero_src = hero_img_src(mission_venue, vid, bust="q2")
    if listed_photo:
        og_img = listed_photo["abs_url"]
    elif hero_abs.startswith("http"):
        og_img = hero_abs.split("?")[0]
    elif hero_abs.startswith("/"):
        og_img = f"{SITE}{hero_abs.split('?')[0]}"
    else:
        og_img = OG_SHARE_IMAGE
    hero_banner = ""
    if hero_src:
        hero_banner = (
            f'<div class="seo-park-hero no-print">'
            f'<img src="{esc(hero_src)}" alt="{esc(v.get("name") or vid)} park day" '
            f'width="1280" height="720" loading="eager" decoding="async" />'
            f"</div>"
        )
    json_ld = venue_json_ld(v, url)
    venue_json = json.dumps(public_mission_venue(mission_venue), ensure_ascii=False)
    # Per-slug overlay only — shared kits/generic stay in bonus-hunts.json on disk.
    _slug = str(mission_venue.get("slug") or v.get("id") or "")
    bonus_json = json.dumps(
        public_bonus_hunts_embed(load_bonus_hunts(), _slug, mission_venue),
        ensure_ascii=False,
    )
    lead = quiet_hero_lead(v, mission_venue)
    lead_html = f'<p class="lead">{esc(lead)}</p>' if lead else ""
    offer_html = ""  # fork cards already explain Going soon / Not yet
    strip_html = picture_strip_html(
        vid, picture_strip_sources(v, mission_venue, mission, home_items)
    )
    chips_html = practical_chips_html(practical, last_v, compact=bool(strip_html))
    # Photos under the H1; Time/Tickets/Get there move to the compact row.
    # No animal photos → chips stay where they were.
    under_h1 = hero_picture_block(strip_html, chips_html)
    facts_html = status_chip_html(mission_venue) if strip_html else (
        chips_html + status_chip_html(mission_venue)
    )
    freshness_bottom = freshness_html(vid, "no-print seo-freshness-bottom")
    scav_block = scav_top_block(vid) if vid in BLOCK_SLUGS else ""
    scav_css = scav_top_css_tag(vid) if vid in BLOCK_SLUGS else ""
    scav_js = scav_top_script_tag(vid) if vid in BLOCK_SLUGS else ""
    print_guard = "" if vid in PRINT_GUARD_SKIP else PRINT_GUARD_TAG

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="{VIEWPORT}" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta name="robots" content="index,follow" />
  <link rel="icon" href="/favicon.ico?v=1" sizes="48x48" />
  <link rel="icon" type="image/png" href="/pwa/favicon-96-v1.png" sizes="96x96" />
  <link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="{BRAND_NAME}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  <meta property="og:image" content="{esc(og_img)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:image" content="{esc(og_img)}" />
  <meta name="color-scheme" content="light" />
  <base href="/field-pack/" />
  <link rel="stylesheet" href="/shell/shell.css?v={SHELL_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/styles.css?v={STYLES_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/landing.css?v={LANDING_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/seo-venue.css?v={SEO_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/mission.css?v={MISSION_CSS_VER}" />
  <link rel="stylesheet" href="{NEWSLETTER_CSS_HREF}" />
  {scav_css}
  <script type="application/ld+json">
{json_ld.split(chr(10))[0]}
  </script>
  <script type="application/ld+json">
{json_ld.split(chr(10))[1]}
  </script>
</head>
<body class="landing-body seo-venue-body mission-venue-body" data-content-mode="{esc(mode)}">
  <div class="app landing-app seo-venue">
    <header class="oneless-shell no-print" data-product="bdo">
      <a class="shell-product" href="{HOME_HREF}">
        KidZooKit
        <small>{HEADER_TAGLINE}</small>
      </a>
{nav_more_menu_html()}
    </header>

    <nav class="seo-crumbs no-print" aria-label="Breadcrumb">
      <a href="/field-pack/">All places</a>
      <span aria-hidden="true"> / </span>
      <span>{esc(v['shortName'])}</span>
      <span class="seo-crumb-extra"> · <a href="{esc(map_href)}">Map</a></span>
    </nav>

    <article class="seo-article">
      <header class="seo-hero">
        <p class="promise-pill">{esc(loc_chip)}</p>
        <h1>{esc(v.get('emoji',''))} {esc(h1)}</h1>{scav_block}{place_photo}{under_h1}
        {seo_intro_html(f"/field-pack/{v['id']}/", "lead seo-intro")}
        {offer_html}
        {lead_html}
        {hero_banner}
        {facts_html}
        {chrome}
      </header>

      {route90}
      {customize}
      {park_animals_html(vid)}
      {map_card}
      <div id="seo-play-target" class="seo-play-anchor" tabindex="-1"></div>
      {body}
      {home_sec}

      <p class="seo-official no-print">
        {f'Official site: <a href="{esc(v["website"])}" rel="noopener noreferrer" target="_blank">{esc(v["name"])} website</a>.' if v.get("website") else ""}
        Always check hours and tickets before you go.
      </p>
      {freshness_bottom}
    </article>

    <footer class="site-footer site-footer-slim no-print">
      <p>
        <strong>KidZooKit</strong> <span class="footer-by">by 1Less</span>
        <span class="footer-dot">·</span>
        <a href="/field-pack/">All places</a>
        <span class="footer-dot">·</span>
        <a href="/field-pack/cards/">Cards</a>
        <span class="footer-dot">·</span>
        <a href="{NAV_ABOUT_HREF}">About</a>
        <span class="footer-dot">·</span>
        <!--email_off--><a href="mailto:{CONTACT_MAIL}">Contact</a><!--/email_off-->
      </p>
      <p class="footer-privacy">Kid names stay on your device. We don’t collect accounts or emails for hunts.</p>
    </footer>
  </div>

  {drawer}
  {sticky}
{place_print_newsletter_html()}

  <script type="application/json" id="venue-data">{venue_json}</script>
  <script type="application/json" id="bonus-hunts-data">{bonus_json}</script>
  <script src="/shell/shell.js?v={SHELL_JS_VER}"></script>
  <script defer src="{NEWSLETTER_JS_HREF}"></script>
  <script src="/field-pack/js/fp-analytics.js?v={FP_ANALYTICS_JS_VER}"></script>
  <script src="/field-pack/js/print-maps.js?v=5"></script>
  <script src="/field-pack/js/mission/mission-engine.js?v=14"></script>
  {print_guard}<script src="/field-pack/js/mission/mission-ui.js?v={MISSION_UI_TEST_VER if vid in BLOCK_SLUGS else MISSION_UI_JS_VER}"></script>
  {scav_js}
{winter_pack_script_tag(vid)}
</body>
</html>
"""



def render_venue_page(v: dict) -> str:
    vid = v["id"]
    if vid in RESERVED:
        raise SystemExit(f"Venue id collides with reserved path: {vid}")
    url = f"{SITE}/field-pack/{vid}/"
    map_href = "/field-pack/#us-map"
    place, things, _ = type_bits(v)
    # Apostrophe-safe title case (avoid Children'S)
    def soft_title(s: str) -> str:
        parts = []
        for w in (s or "").replace("_", " ").split():
            if not w:
                continue
            if "'" in w:
                a, b = w.split("'", 1)
                parts.append((a[:1].upper() + a[1:].lower()) + "'" + (b[:1].upper() + b[1:].lower() if b else ""))
            else:
                parts.append(w[:1].upper() + w[1:].lower() if len(w) > 1 else w.upper())
        return " ".join(parts)

    loc_chip = " · ".join(
        x for x in [soft_title(place.replace("_", " ")), v.get("location") or ""] if x
    )
    body = unique_body(v)
    _vkind = str(v.get("type") or "")
    _vid = str(v.get("id") or "")
    home_items = [enrich_item(it) for it in (v.get("featured") or [])]
    home_sec = home_session_html(
        home_items,
        venue_kind=_vkind,
        venue_id=_vid,
        place_name=str(v.get("name") or v.get("shortName") or ""),
        own_public_cams=False,
    )
    _not_yet = not_yet_vft_href(_vid, _vkind, card_items=home_items)
    under_h1 = hero_picture_block(
        picture_strip_html(_vid, picture_strip_sources(v, None, None, home_items)),
        "",
    )
    h1 = h1_for(v)
    title = title_for(v)
    desc = meta_for(v)
    og_img = OG_SHARE_IMAGE
    json_ld = venue_json_ld(v, url)
    scav_block = scav_top_block(vid) if vid in BLOCK_SLUGS else ""
    scav_css = scav_top_css_tag(vid) if vid in BLOCK_SLUGS else ""
    scav_js = scav_top_script_tag(vid) if vid in BLOCK_SLUGS else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="{VIEWPORT}" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta name="robots" content="index,follow" />
  <link rel="icon" href="/favicon.ico?v=1" sizes="48x48" />
  <link rel="icon" type="image/png" href="/pwa/favicon-96-v1.png" sizes="96x96" />
  <link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="{BRAND_NAME}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  <meta property="og:image" content="{esc(og_img)}" />
  <meta name="twitter:card" content="summary" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:image" content="{esc(og_img)}" />
  <meta name="color-scheme" content="light" />
  <base href="/field-pack/" />
  <link rel="stylesheet" href="/shell/shell.css?v={SHELL_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/styles.css?v={STYLES_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/landing.css?v={LANDING_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/seo-venue.css?v={SEO_CSS_VER}" />
  {scav_css}
  <script type="application/ld+json">
{json_ld.split(chr(10))[0]}
  </script>
  <script type="application/ld+json">
{json_ld.split(chr(10))[1]}
  </script>
</head>
<body class="landing-body seo-venue-body">
  <div class="app landing-app seo-venue">
    <header class="oneless-shell no-print" data-product="bdo">
      <a class="shell-product" href="{HOME_HREF}">
        KidZooKit
        <small>{HEADER_TAGLINE}</small>
      </a>
{nav_more_menu_html()}
    </header>

    <nav class="seo-crumbs no-print" aria-label="Breadcrumb">
      <a href="/field-pack/">All places</a>
      <span aria-hidden="true"> / </span>
      <span>{esc(v['shortName'])}</span>
    </nav>

    <article class="seo-article">
      <header class="seo-hero">
        <p class="promise-pill">{esc(loc_chip)}</p>
        <h1>{esc(v.get('emoji',''))} {esc(h1)}</h1>{scav_block}{under_h1}
        {seo_intro_html(f"/field-pack/{v['id']}/", "lead seo-intro")}
        {f'<p class="lead">{esc(quiet_hero_lead(v))}</p>' if quiet_hero_lead(v) else ""}
        {page_mission_chrome_html(home_href=_not_yet, home_sub=fork_home_sub_for_kind(_vkind), venue_kind=_vkind, place_id=_vid)}
      </header>

      {home_sec}
      <div id="seo-play-target" class="seo-play-anchor" tabindex="-1"></div>
      {body}

      <p class="seo-official">
        {f'Official site: <a href="{esc(v["website"])}" rel="noopener noreferrer" target="_blank">{esc(v["name"])} website</a>.' if v.get("website") else ""}
        Always check hours and tickets before you go.
      </p>
    </article>

    <footer class="site-footer site-footer-slim no-print">
      <p>
        <a href="/field-pack/">All places</a> ·
        <strong>KidZooKit</strong> <span class="footer-by">by 1Less</span> ·
        <a href="{NAV_ABOUT_HREF}">About</a>
      </p>
    </footer>
  </div>

  <script src="/shell/shell.js?v={SHELL_JS_VER}"></script>
  <script src="/field-pack/js/fp-analytics.js?v={FP_ANALYTICS_JS_VER}"></script>
  <script>
    (function () {{
      var btn = document.getElementById("seo-print-hunt");
      function printHunt() {{
        if (window.FPMissionUI && window.FPMissionUI.open) {{
          window.FPMissionUI.open();
          return true;
        }}
        return false;
      }}
      if (btn) btn.addEventListener("click", printHunt);
      document.querySelectorAll("[data-how]").forEach(function (el) {{
        el.addEventListener("click", function (e) {{
          var how = el.getAttribute("data-how");
          if (how === "print-hunt" || how === "print") {{
            e.preventDefault();
            printHunt();
            return;
          }}
          if (how === "play") {{
            var t = document.getElementById("seo-play-target")
              || document.getElementById("shortlist-heading");
            if (t) {{
              e.preventDefault();
              t.scrollIntoView({{ behavior: "smooth", block: "start" }});
            }}
          }}
        }});
      }});
    }})();
  </script>
  {scav_js}
{winter_pack_script_tag(vid)}
</body>
</html>
"""


def write_type_landing(meta: dict, venues: list[dict]) -> str:
    """Write /field-pack/<path>/index.html type hub. Returns path URL."""
    kind = meta["kind"]
    path = meta["path"]
    # Follow-up 2026-11-16: noindex places stay live but are not listed on hubs.
    filtered = [v for v in venues if venue_type_kind(v) == kind and v.get("id") not in NOINDEX_PLACE_SLUGS]
    filtered.sort(key=lambda v: ((v.get("city") or "").lower(), (v.get("name") or "").lower()))

    # Directory by continent (same as main landing)
    buckets: dict[str, list[dict]] = {c: [] for c in _CONTINENT_ORDER}
    for v in filtered:
        cont = _venue_continent(v)
        buckets.setdefault(cont, []).append(v)
    parts = [
        _dir_continent_html(title, buckets[title])
        for title in _CONTINENT_ORDER
        if buckets.get(title)
    ]
    for title, vs in buckets.items():
        if title not in _CONTINENT_ORDER and vs:
            parts.append(_dir_continent_html(title, vs))
    dir_html = "\n        ".join(parts) or "<p>Kits are rolling out — check the map soon.</p>"

    # Featured cards (first 6) — park heroes when available
    feat_bits = []
    # Prefer popular / named heroes first for parks hub
    featured_pool = list(filtered)
    prefer_by_kind = {
        "park": [
            "yellowstone",
            "grand-canyon",
            "yosemite",
            "zion",
            "acadia",
            "rocky-mountain",
            "great-smoky-mountains",
            "arches",
            "sequoia",
            "everglades",
            "mount-rainier",
            "joshua-tree",
        ],
        "zoo": [
            "dallas-zoo",
            "san-diego-zoo",
            "bronx-zoo",
            "national-zoo",
            "houston-zoo",
            "fort-worth-zoo",
        ],
        "aquarium": [
            "georgia-aquarium",
            "monterey-bay-aquarium",
            "childrens-aquarium-dallas",
            "shedd-aquarium",
            "aquarium-of-the-pacific",
            "seattle-aquarium",
        ],
        "museum": [
            "amnh",
            "childrens-museum-perot",
            "field-museum",
            "california-science-center",
            "air-and-space",
            "please-touch-museum",
        ],
    }
    if kind in prefer_by_kind:
        prefer = prefer_by_kind[kind]
        by_id = {v["id"]: v for v in filtered}
        ordered = [by_id[s] for s in prefer if s in by_id]
        rest = [v for v in filtered if v["id"] not in prefer]
        featured_pool = ordered + rest
    for v in featured_pool[:6]:
        emoji = esc(v.get("emoji") or "📍")
        name = esc(v.get("name") or v["id"])
        city = esc(v.get("city") or "")
        blurb = esc((v.get("blurb") or "")[:120])
        slug = esc(v["id"])
        mv = load_mission_venue(v["id"]) if kind == "park" else None
        hero = hero_img_src(mv, v["id"], bust="q2") if kind == "park" else ""
        if not hero and kind == "park":
            # base-relative for type pages (base=/field-pack/)
            cand = f"photos/np-hero-{v['id']}.jpg"
            if (FIELD / cand).is_file():
                hero = f"{cand}?v=q2"
        thumb = (
            f'<span class="type-feat-thumb"><img src="{esc(hero)}" alt="" width="640" height="360" loading="lazy" decoding="async" /></span>'
            if hero
            else f'<span class="type-feat-emoji" aria-hidden="true">{emoji}</span>'
        )
        feat_bits.append(
            f'<a class="type-feat-card{" type-feat-has-hero" if hero else ""}" href="/field-pack/{slug}/">'
            f"{thumb}"
            f"<strong>{name}</strong>"
            f"<small>{city}</small>"
            f'<span class="type-feat-blurb">{blurb}</span>'
            f"</a>"
        )
    featured = "\n          ".join(feat_bits) if feat_bits else ""

    url = f"{SITE}/field-pack/{path}/"
    map_href = f"/field-pack/?type={esc(meta['map_type'])}"
    nav_bits = []
    for t in TYPE_LANDINGS:
        cur = ' aria-current="page"' if t["path"] == path else ""
        nav_bits.append(
            f'<a class="place-type-tab{" is-active" if t["path"] == path else ""}" '
            f'href="/field-pack/{t["path"]}/"{cur}>{esc(t["nav"])}</a>'
        )
    type_nav = "\n            ".join(nav_bits)

    item_list = ", ".join(
        f'{{"@type":"ListItem","position":{i+1},"url":"{SITE}/field-pack/{esc(v["id"])}/","name":{json.dumps(v.get("name") or v["id"])}}}'
        for i, v in enumerate(filtered[:40])
    )
    serp_desc = meta.get("description") or meta.get("blurb") or ""
    json_ld = (
        "{"
        f'"@context":"https://schema.org","@type":"CollectionPage","name":{json.dumps(meta["h1"])},'
        f'"url":{json.dumps(url)},"description":{json.dumps(serp_desc)},'
        f'"isPartOf":{{"@type":"WebSite","name":"{BRAND_NAME}","url":"{SITE}/field-pack/"}},'
        f'"mainEntity":{{"@type":"ItemList","numberOfItems":{len(filtered)},"itemListElement":[{item_list}]}}'
        "}"
    )

    og_img = PARK_OG_IMAGE if meta.get("kind") == "park" else OG_SHARE_IMAGE
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="{VIEWPORT}" />
  <title>{esc(meta["title"])}</title>
  <meta name="description" content="{esc(serp_desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta name="robots" content="index,follow" />
  <link rel="icon" href="/favicon.ico?v=1" sizes="48x48" />
  <link rel="icon" type="image/png" href="/pwa/favicon-96-v1.png" sizes="96x96" />
  <link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="{BRAND_NAME}" />
  <meta property="og:title" content="{esc(meta["title"])}" />
  <meta property="og:description" content="{esc(serp_desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  <meta property="og:image" content="{og_img}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(meta["title"])}" />
  <meta name="twitter:description" content="{esc(serp_desc)}" />
  <meta name="twitter:image" content="{og_img}" />
  <base href="/field-pack/" />
  <link rel="stylesheet" href="/shell/shell.css?v={SHELL_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/styles.css?v={STYLES_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/landing.css?v={LANDING_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/seo-venue.css?v={SEO_CSS_VER}" />
  <script type="application/ld+json">
{json_ld}
  </script>
  <style>
    .type-landing {{ max-width: 56rem; margin: 0 auto 2rem; padding: 0 1rem 2rem; }}
    .type-landing h1 {{ margin: 0.5rem 0 0.75rem; font-size: clamp(1.85rem, 5.5vw, 2.75rem); color: #0a4545; letter-spacing: -0.03em; }}
    .type-landing .type-lead {{ color: #3d4f6f; font-size: 1.05rem; line-height: 1.4; max-width: 36rem; font-weight: 650; }}
    .type-feat-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(11.5rem, 1fr)); gap: 0.85rem; margin: 1.25rem 0 1.5rem; }}
    .type-feat-card {{ display: flex; flex-direction: column; gap: 0.25rem; padding: 0.65rem 0.65rem 0.85rem; border-radius: 14px;
      background: rgba(255,255,255,0.92); border: 1.5px solid rgba(15,92,92,0.12); text-decoration: none; color: inherit;
      overflow: hidden; }}
    .type-feat-card:hover {{ border-color: #0f5c5c; }}
    .type-feat-emoji {{ font-size: 1.4rem; padding: 0.2rem 0.25rem 0; }}
    .type-feat-thumb {{ display: block; margin: -0.65rem -0.65rem 0.35rem; border-radius: 12px 12px 0 0; overflow: hidden;
      aspect-ratio: 16/10; background: #e8f2ee; }}
    .type-feat-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .type-feat-card strong {{ font-size: 0.92rem; color: #0a4545; padding: 0 0.25rem; }}
    .type-feat-card small {{ color: #5a6a84; padding: 0 0.25rem; }}
    .type-feat-blurb {{ font-size: 0.8rem; color: #3d4f6f; line-height: 1.3; padding: 0 0.25rem; }}
    .type-cta-row {{ display: flex; flex-wrap: wrap; gap: 0.6rem; margin: 1rem 0 1.5rem; }}
    .type-cta-row a {{ display: inline-flex; align-items: center; padding: 0.55rem 1rem; border-radius: 999px;
      font-weight: 750; text-decoration: none; }}
    .type-cta-primary {{ background: #0f5c5c; color: #fff; }}
    .type-cta-secondary {{ background: #fff; color: #0a4545; border: 1.5px solid rgba(15,92,92,0.2); }}
    .type-count {{ font-weight: 700; color: #0f5c5c; }}
    .type-print-line {{ margin: -0.75rem 0 1.5rem; font-size: 0.92rem; }}
    .type-print-line a {{ color: #0a4545; font-weight: 650; }}
    .place-type-tabs a.place-type-tab {{ text-decoration: none; }}
  </style>
</head>
<body class="seo-venue-body type-hub-body" data-place-type="{esc(meta["map_type"])}">
  <div class="app-shell">
    <header class="oneless-shell no-print" data-product="bdo">
      <a class="shell-product" href="{HOME_HREF}">
        KidZooKit
        <small>{HEADER_TAGLINE}</small>
      </a>
{nav_more_menu_html()}
    </header>

    <nav class="place-type-tabs no-print" aria-label="Place type">
      <div class="place-type-seg" role="navigation">
        <a class="place-type-tab" href="/field-pack/">All</a>
        {type_nav}
      </div>
    </nav>

    <main class="type-landing">
      <p class="seo-crumbs"><a href="{HOME_HREF}">KidZooKit</a> · {esc(meta["nav"])}</p>
      <h1>{esc(meta["h1"])}</h1>
      {f'<p class="type-lead">{esc(meta["blurb"])}</p>' if meta.get("blurb") else ""}
      <p class="type-count">{len(filtered)} places</p>
      <div class="type-cta-row">
        <a class="type-cta-primary" href="/field-pack/virtual-field-trip/">{esc(CTA_AT_HOME)}</a>
        <a class="type-cta-secondary" href="{map_href}">Map</a>
      </div>
      <p class="type-print-line"><a href="/printables/">Print a hunt for your visit</a></p>
      {(('<h2>Start here</h2><div class="type-feat-grid">' + featured + '</div>') if featured else '')}
      <h2 id="dir-heading">{esc(meta["nav"])}</h2>
      {f'<p id="dir-blurb">{esc(meta["pitch"])}</p>' if meta.get("pitch") else ""}
      <div id="seo-venue-directory" class="seo-dir-body">
        {dir_html}
      </div>
    </main>
  </div>
  <script src="/shell/shell.js?v={SHELL_JS_VER}" defer></script>
  {qr_welcome_tag(defer=True) if path in QR_WELCOME_TYPE_LANDINGS else ""}
</body>
</html>
"""
    out_dir = FIELD / path
    out_dir.mkdir(parents=True, exist_ok=True)
    # Give content photos a real alt from the name already beside them.
    sys.path.insert(0, str(REPO / "scripts"))
    from img_alt_fill import card_names, fill as _fill_alts
    html = _fill_alts(html, card_names(str(STATIC)))[0]
    from img_alt_fill import add_card_links
    html = add_card_links(str(path).strip("/").split("/")[-1], html)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    return f"/field-pack/{path}/"


def write_type_landings(venues: list[dict]) -> list[str]:
    urls = []
    for meta in TYPE_LANDINGS:
        u = write_type_landing(meta, venues)
        urls.append(u)
        print(f"  type landing {u} ({sum(1 for v in venues if venue_type_kind(v) == meta['kind'])} places)")
    return urls


_GIT_LASTMOD_CACHE: dict[str, str | None] = {}

# Hub / marketing pages: lastmod is the newest of these files (HTML + the JS/CSS
# that actually changes the page). Venue pages use mission JSON, not regenerated
# chrome HTML — a bulk SEO rewrite must not stamp every zoo with today's date.
_SITEMAP_HUB_SOURCES: dict[str, tuple[Path, ...]] = {
    "/start/": (
        STATIC / "start" / "index.html",
        STATIC / "start" / "start.js",
        STATIC / "start" / "start.css",
    ),
    "/about/": (
        STATIC / "about" / "index.html",
        STATIC / "about" / "about.css",
    ),
    "/privacy/": (STATIC / "privacy" / "index.html",),
    "/field-pack/": (
        FIELD / "index.html",
        FIELD / "js" / "landing-map.js",
        FIELD / "js" / "landing-hook.js",
        FIELD / "css" / "landing.css",
    ),
    "/field-pack/virtual-field-trip/": (
        FIELD / "virtual-field-trip" / "index.html",
        FIELD / "js" / "virtual-venue.js",
    ),
    "/field-pack/cards/": (
        FIELD / "cards" / "index.html",
        FIELD / "js" / "cards-explorer.js",
    ),
}


def sitemap_path_of(url: str) -> str:
    """Absolute site path (`/start/`) from a loc or relative extra URL."""
    raw = urlparse(url).path if "://" in url else url
    if not raw.startswith("/"):
        raw = "/" + raw
    if raw != "/" and not raw.endswith("/") and not Path(raw).suffix:
        raw += "/"
    return raw


def is_redirect_only_url(url: str) -> bool:
    """True for 301 aliases (virtual-zoo, /parks/, /print/, app.html, short slugs)."""
    path = sitemap_path_of(url)
    if redirect_location(path) or redirect_location(path.rstrip("/") or "/"):
        return True
    return False


def git_commit_date(path: Path) -> str | None:
    """Last committer date (`%cs`) for ``path``, or None if git has no history."""
    key = str(path)
    if key in _GIT_LASTMOD_CACHE:
        return _GIT_LASTMOD_CACHE[key]
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%cs", "--", str(path)],
            cwd=REPO,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        out = ""
    value = out or None
    _GIT_LASTMOD_CACHE[key] = value
    return value


def file_mtime_date(path: Path) -> str | None:
    """Local-calendar mtime as YYYY-MM-DD, or None if the file is missing."""
    try:
        if not path.is_file():
            return None
        return date.fromtimestamp(path.stat().st_mtime).isoformat()
    except OSError:
        return None


def lastmod_for_paths(
    paths: list[Path],
    *,
    git_lookup=None,
    today: str | None = None,
) -> str:
    """Newest git date among ``paths``; file mtime if git is silent; else today."""
    lookup = git_commit_date if git_lookup is None else git_lookup
    dates: list[str] = []
    for path in paths:
        stamp = lookup(path) or file_mtime_date(path)
        if stamp:
            dates.append(stamp)
    return max(dates) if dates else (today or TODAY)


def source_paths_for_url(url: str) -> list[Path]:
    """Content files whose freshness should drive ``<lastmod>`` for ``url``."""
    path = sitemap_path_of(url)
    hub = _SITEMAP_HUB_SOURCES.get(path)
    if hub:
        return [p for p in hub if p.is_file()]
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) == 3 and parts[0] == "field-pack" and parts[1] == "cards":
        html = FIELD / "cards" / parts[2] / "index.html"
        return [html] if html.is_file() else []
    if len(parts) == 2 and parts[0] == "field-pack":
        slug = parts[1]
        venue_json = VENUE_DATA_DIR / f"{slug}.json"
        if venue_json.is_file():
            return [venue_json]
        html = FIELD / slug / "index.html"
        return [html] if html.is_file() else []
    fallback = STATIC / path.strip("/") / "index.html"
    return [fallback] if fallback.is_file() else []


def lastmod_for_url(url: str, *, git_lookup=None, today: str | None = None) -> str:
    """``<lastmod>`` for one sitemap loc from its source file(s)."""
    return lastmod_for_paths(
        source_paths_for_url(url),
        git_lookup=git_lookup,
        today=today,
    )


def published_printable_paths() -> list[str]:
    """Public /printables/ pages: the hub plus each activity page on disk."""
    root = STATIC / "printables"
    if not root.is_dir():
        return []
    paths: list[str] = []
    if (root / "index.html").is_file():
        paths.append("/printables/")
    for page in sorted(root.glob("*/index.html")):
        if page.is_file():
            paths.append(f"/printables/{page.parent.name}/")
    return paths



def published_games_paths() -> list[str]:
    """Public /games/ pages: the hub plus each game page on disk."""
    root = STATIC / "games"
    if not root.is_dir():
        return []
    paths: list[str] = []
    if (root / "index.html").is_file():
        paths.append("/games/")
    for page in sorted(root.glob("*/index.html")):
        if page.is_file():
            paths.append(f"/games/{page.parent.name}/")
    return paths


def published_science_bee_paths() -> list[str]:
    """Science Bee hub plus each topic question page on disk (not /play/: noindex)."""
    root = STATIC / "science-bee"
    if not (root / "index.html").is_file():
        return []
    paths = ["/science-bee/"]
    for page in sorted((root / "questions").glob("*/index.html")):
        paths.append(f"/science-bee/questions/{page.parent.name}/")
    return paths


def collect_sitemap_extra_urls() -> list[str]:
    """Canonical extras: type hubs, cards, VFT, Start, About, printables, Science Bee."""
    extras = [f"/field-pack/{meta['path']}/" for meta in TYPE_LANDINGS]
    extras.append("/field-pack/cards/")
    extras.extend(f"/field-pack/cards/{cid}/" for cid in sorted(published_card_ids()))
    extras.extend(["/field-pack/virtual-field-trip/", "/start/", "/about/", "/privacy/"])
    extras.extend(published_printable_paths())
    extras.extend(published_games_paths())
    extras.extend(published_science_bee_paths())
    return [u for u in extras if not is_redirect_only_url(u)]


def write_sitemap(
    venues: list[dict],
    extra_urls: list[str] | None = None,
    *,
    lastmod_fn=None,
) -> None:
    urls = [f"{SITE}/field-pack/"]
    for u in extra_urls or []:
        if u.startswith("http"):
            urls.append(u)
        else:
            urls.append(f"{SITE}{u}")
    urls += [f"{SITE}/field-pack/{v['id']}/" for v in venues if v["id"] not in NOINDEX_PLACE_SLUGS]
    stamp = lastmod_fn or lastmod_for_url
    body = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    seen = set()
    for u in urls:
        if u in seen or is_redirect_only_url(u):
            continue
        seen.add(u)
        pri = "1.0" if u.rstrip("/").endswith("field-pack") else (
            "0.9"
            if any(
                x in u
                for x in (
                    "/zoos",
                    "/aquariums",
                    "/museums",
                    "/national-parks",
                    "/cards",
                    "/virtual-field-trip",
                )
            )
            else "0.8"
        )
        body.append("  <url>")
        body.append(f"    <loc>{esc(u)}</loc>")
        body.append(f"    <lastmod>{stamp(u)}</lastmod>")
        body.append(f"    <changefreq>weekly</changefreq>")
        body.append(f"    <priority>{pri}</priority>")
        body.append("  </url>")
    body.append("</urlset>")
    body.append("")
    xml = "\n".join(body)
    (STATIC / "sitemap.xml").write_text(xml, encoding="utf-8")
    # The /field-pack/sitemap.xml copy was removed 2026-11-20 (that URL now 301s to /sitemap.xml).


def write_robots() -> None:
    text = f"""User-agent: *
Allow: /
Allow: /field-pack/
Allow: /start/
Allow: /llms.txt
Disallow: /dinner
Disallow: /analytics/
Disallow: /api/

# /llms.txt is public for AI assistants. Do not Disallow GPTBot, Claude, or Perplexity.

Sitemap: {SITE}/sitemap.xml
"""
    (STATIC / "robots.txt").write_text(text, encoding="utf-8")
    (REPO / "static" / "robots.txt").write_text(text, encoding="utf-8")


SEO_CSS = """/* SEO venue pages — visual-first, same brand language as outing cards */
.seo-venue-body .seo-crumbs {
  margin: 0 0 12px;
  font-weight: 700;
  font-size: 0.9rem;
  color: #3d4f6f;
}
.seo-venue-body .seo-crumbs a {
  color: #0f5c5c;
  font-weight: 800;
  text-decoration: none;
}
.seo-venue-body .seo-crumbs a:hover { text-decoration: underline; }
.seo-article {
  max-width: 52rem;
  margin: 0 auto 28px;
  padding: 22px 22px 28px;
  border-radius: 24px;
  background: rgba(255,255,255,0.92);
  border: 1.5px solid rgba(15, 92, 92, 0.12);
  box-shadow: 0 12px 36px rgba(21, 34, 56, 0.08);
}
.seo-hero h1 {
  margin: 8px 0 12px;
  font-size: clamp(1.55rem, 4vw, 2.1rem);
  line-height: 1.15;
  color: #0a4545;
  letter-spacing: -0.02em;
}
.seo-brand-note {
  margin: 0 0 14px;
  font-weight: 650;
  color: #3d4f6f;
  font-size: 0.95rem;
}

/* Top photo strip under CTAs */
.seo-hero-photos {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin: 0 0 22px;
}
.seo-hero-photos img {
  width: 100%;
  height: 148px;
  object-fit: cover;
  border-radius: 16px;
  border: 1.5px solid rgba(15, 92, 92, 0.12);
  box-shadow: 0 8px 20px rgba(21, 34, 56, 0.08);
  background: #dfe7f2;
  display: block;
}

/* Animal / exhibit photo cards (match outing visual energy) */
.seo-animal-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 12px 0 8px;
}
.seo-animal-card {
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1.5px solid rgba(15, 92, 92, 0.12);
  border-radius: 16px;
  overflow: hidden;
  box-shadow: 0 4px 14px rgba(21, 34, 56, 0.06);
  min-height: 220px;
  text-decoration: none;
  color: inherit;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
}
.seo-animal-card:hover {
  border-color: #d9652e;
  box-shadow: 0 8px 20px rgba(217, 101, 46, 0.14);
  transform: translateY(-1px);
}
.seo-card-hint {
  margin: 4px 0 0 !important;
  font-size: 0.8rem !important;
  font-weight: 800 !important;
  color: #d9652e !important;
}
.seo-animal-card {
  cursor: pointer;
}
.seo-animal-card img {
  width: 100%;
  height: auto;
  aspect-ratio: 1 / 1;
  object-fit: cover;
  background: linear-gradient(145deg, #e8f0f8, #d4e4d8);
  display: block;
}
.seo-animal-meta {
  padding: 12px 12px 14px;
  display: grid;
  gap: 4px;
}
.seo-animal-meta h3 {
  margin: 0;
  font-size: 1.02rem;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: #0a4545;
  line-height: 1.2;
}
.seo-animal-meta p {
  margin: 0;
  font-size: 0.88rem;
  font-weight: 650;
  color: #3d4f6f;
  line-height: 1.35;
}

/* Keep text list for crawlers / no-image clients, but de-emphasize visually */
.seo-shortlist-sr {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.seo-prose p {
  margin: 0 0 12px;
  line-height: 1.55;
  font-weight: 600;
  color: #2a3d55;
  font-size: 1.02rem;
}
.seo-list-block {
  margin: 22px 0 8px;
  position: relative;
}
.seo-list-block h2 {
  margin: 0 0 8px;
  font-size: 1.2rem;
  color: #0a4545;
}
.seo-list-block > p {
  margin: 0 0 8px;
  font-weight: 650;
  color: #3d4f6f;
}
.seo-shortlist, .seo-hunt-list {
  margin: 0;
  padding-left: 1.2rem;
  font-weight: 650;
  color: #2a3d55;
  line-height: 1.5;
}
.seo-shortlist li, .seo-hunt-list li { margin-bottom: 6px; }
.seo-how { margin-top: 22px; }
.seo-how h2 { margin: 0 0 10px; font-size: 1.2rem; color: #0a4545; }
.seo-official {
  margin: 18px 0 0;
  font-weight: 650;
  color: #3d4f6f;
  font-size: 0.95rem;
}
.seo-official a { color: #0f5c5c; font-weight: 800; }
.seo-cta { flex-wrap: wrap; gap: 10px; }
.seo-directory {
  margin: 28px 0 18px;
  padding: 20px 18px 22px;
  border-radius: 24px;
  background: rgba(255,255,255,0.9);
  border: 1.5px solid rgba(15, 92, 92, 0.12);
}
.seo-directory h2 {
  margin: 0 0 8px;
  font-size: 1.25rem;
  color: #0a4545;
}
.seo-directory > p {
  margin: 0 0 14px;
  font-weight: 650;
  color: #3d4f6f;
}
.seo-dir-grid {
  columns: 2;
  column-gap: 24px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.seo-dir-grid li {
  break-inside: avoid;
  margin: 0 0 8px;
  font-weight: 700;
}
.seo-dir-grid a {
  color: #0a4545;
  text-decoration: none;
  border-bottom: 1px solid rgba(15, 92, 92, 0.25);
}
.seo-dir-grid a:hover { color: #0f5c5c; border-bottom-color: #0f5c5c; }
.seo-dir-grid small {
  display: block;
  font-weight: 600;
  color: #5a6b82;
  font-size: 0.82rem;
  margin-top: 1px;
}
.seo-faq {
  margin: 18px 0 24px;
  padding: 20px 18px 8px;
  border-radius: 24px;
  background: rgba(255,255,255,0.9);
  border: 1.5px solid rgba(15, 92, 92, 0.12);
}
.seo-faq h2 {
  margin: 0 0 12px;
  font-size: 1.25rem;
  color: #0a4545;
}
.seo-faq details {
  margin: 0 0 12px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(232, 246, 240, 0.55);
  border: 1px solid rgba(15, 92, 92, 0.1);
}
.seo-faq summary {
  cursor: pointer;
  font-weight: 800;
  color: #0a4545;
}
.seo-faq details p {
  margin: 8px 0 0;
  font-weight: 600;
  color: #2a3d55;
  line-height: 1.5;
}
@media (max-width: 720px) {
  .seo-animal-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .seo-hero-photos { grid-template-columns: 1fr 1fr; }
  .seo-hero-photos img:nth-child(3) { display: none; }
}
@media (max-width: 640px) {
  .seo-dir-grid { columns: 1; }
  .seo-article { padding: 16px; }
  .seo-animal-grid { grid-template-columns: 1fr; }
  .seo-hero-photos { grid-template-columns: 1fr 1fr; }
  .seo-hero-photos img { height: 160px; }
}
"""


# Light continent buckets (<10) — venue names stay visible under each heading
_CONTINENT_ORDER = (
    "North America",
    "South America",
    "Europe",
    "Africa & Middle East",
    "Asia",
    "Oceania",
)

# Country / territory label (from location string) → continent
_COUNTRY_CONTINENT = {
    "united states": "North America",
    "usa": "North America",
    "us": "North America",
    "canada": "North America",
    "mexico": "North America",
    "brazil": "South America",
    "argentina": "South America",
    "chile": "South America",
    "peru": "South America",
    "colombia": "South America",
    "united kingdom": "Europe",
    "uk": "Europe",
    "france": "Europe",
    "germany": "Europe",
    "spain": "Europe",
    "italy": "Europe",
    "netherlands": "Europe",
    "belgium": "Europe",
    "ireland": "Europe",
    "austria": "Europe",
    "switzerland": "Europe",
    "portugal": "Europe",
    "sweden": "Europe",
    "norway": "Europe",
    "finland": "Europe",
    "denmark": "Europe",
    "poland": "Europe",
    "hungary": "Europe",
    "czechia": "Europe",
    "czech republic": "Europe",
    "greece": "Europe",
    "russia": "Europe",
    "türkiye": "Europe",
    "turkey": "Europe",
    "uae": "Africa & Middle East",
    "united arab emirates": "Africa & Middle East",
    "south africa": "Africa & Middle East",
    "kenya": "Africa & Middle East",
    "egypt": "Africa & Middle East",
    "india": "Asia",
    "japan": "Asia",
    "china": "Asia",
    "south korea": "Asia",
    "korea": "Asia",
    "singapore": "Asia",
    "taiwan": "Asia",
    "thailand": "Asia",
    "indonesia": "Asia",
    "philippines": "Asia",
    "malaysia": "Asia",
    "hong kong": "Asia",
    "australia": "Oceania",
    "new zealand": "Oceania",
    "croatia": "Europe",
    "ireland": "Europe",
    "wales": "Europe",
    "scotland": "Europe",
    "england": "Europe",
    "u.s. virgin islands": "North America",
    "us virgin islands": "North America",
    "virgin islands": "North America",
    "american samoa": "Oceania",
    "puerto rico": "North America",
}


def _venue_country_label(v: dict) -> str:
    loc = (v.get("location") or "").strip()
    if "," in loc:
        return loc.split(",")[-1].strip()
    st = (v.get("state") or "").strip()
    if st and len(st) <= 3:
        return "United States"
    if loc and loc not in (v.get("city") or ""):
        return loc
    if st:
        return "United States"
    # Single-name city-states (Singapore) or bare city
    city = (v.get("city") or loc or "").strip()
    if city.lower() in _COUNTRY_CONTINENT:
        return city
    if city.lower() == "singapore":
        return "Singapore"
    if city.lower() == "hong kong":
        return "Hong Kong"
    return city or "International"


def _venue_continent(v: dict) -> str:
    """Bucket venues for directory headings. Prefer explicit country codes."""
    # Explicit ISO / territory codes on venue JSON
    cc = (v.get("country") or "").strip().upper()
    st0 = (v.get("state") or v.get("region") or "").strip().upper()
    # American Samoa is a US territory in Oceania (check before broad US → NA)
    if cc in {"AS"} or st0 == "AS":
        return "Oceania"
    if cc in {"US", "USA", "CA", "MX", "PR", "VI", "GU", "MP"}:
        return "North America"
    if cc in {"BR", "AR", "CL", "PE", "CO", "EC", "UY", "PY", "BO", "VE"}:
        return "South America"
    if cc in {"GB", "UK", "IE", "FR", "DE", "ES", "IT", "NL", "BE", "AT", "CH", "PT",
              "SE", "NO", "FI", "DK", "PL", "HU", "CZ", "GR", "RU", "TR", "HR", "RO", "UA"}:
        return "Europe"
    if cc in {"ZA", "KE", "EG", "AE", "MA", "NG", "TZ", "UG", "ET"}:
        return "Africa & Middle East"
    if cc in {"JP", "CN", "KR", "IN", "SG", "TW", "TH", "ID", "PH", "MY", "HK", "VN"}:
        return "Asia"
    if cc in {"AU", "NZ", "FJ", "PG", "WS"}:
        return "Oceania"

    st = (v.get("state") or v.get("region") or "").strip().upper()
    # US states + DC
    _US_STATES = {
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI",
        "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN",
        "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH",
        "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA",
        "WV", "WI", "WY",
    }
    # US Caribbean / Pacific territories (not states)
    _US_TERR_NA = {"PR", "VI", "GU", "MP"}  # North America / Caribbean / western Pacific US
    _US_TERR_OC = {"AS"}  # American Samoa → Oceania
    if st in _US_STATES or st in _US_TERR_NA:
        return "North America"
    if st in _US_TERR_OC:
        return "Oceania"
    # Canadian provinces commonly appear as 2-letter codes
    if st in {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}:
        return "North America"

    country = _venue_country_label(v)
    key = country.lower()
    # Territory names that appear after comma in location strings
    if key in {"vi", "u.s. virgin islands", "us virgin islands", "virgin islands",
               "puerto rico", "pr", "guam", "northern mariana islands"}:
        return "North America"
    if key in {"as", "american samoa"}:
        return "Oceania"
    if key in _COUNTRY_CONTINENT:
        return _COUNTRY_CONTINENT[key]
    city = (v.get("city") or "").strip().lower()
    if city in _COUNTRY_CONTINENT:
        return _COUNTRY_CONTINENT[city]
    # Last resort: lat/lon hemisphere hints for known gaps
    try:
        lat = float(v.get("lat") or 0)
        lng = float(v.get("lng") or v.get("lon") or 0)
        if 17 <= lat <= 19 and -66 <= lng <= -64:  # USVI
            return "North America"
        if -15 <= lat <= -13 and -172 <= lng <= -169:  # American Samoa
            return "Oceania"
    except (TypeError, ValueError):
        pass
    return "Asia"  # rare unknown intl → Asia bucket rather than orphan


def _dir_item_html(v: dict) -> str:
    loc = v.get("city") or ""
    if not loc:
        loc = (v.get("location") or "").split(",")[0].strip()
    city = esc(loc) if loc else ""
    small = f"<small>{city}</small>" if city else ""
    return (
        f'<li><a href="/field-pack/{esc(v["id"])}/">{esc(v.get("emoji") or "")} {esc(v["name"])}</a>'
        f"{small}</li>"
    )


def _dir_region_slug(title: str) -> str:
    return (
        title.lower()
        .replace("&", "and")
        .replace(" ", "-")
        .replace(",", "")
    )


def _dir_continent_html(title: str, venues: list[dict], *, heading: str = "h4") -> str:
    """Always-open region section — venue names stay visible (light structure only).

    heading: h3 when region is top-level (hubs); h4 when nested under day-type (landing).
    """
    if not venues:
        return ""
    if heading not in {"h3", "h4"}:
        heading = "h4"
    venues = sorted(
        venues,
        key=lambda x: ((x.get("city") or "").lower(), (x.get("name") or "").lower()),
    )
    items = "\n            ".join(_dir_item_html(v) for v in venues)
    slug = esc(_dir_region_slug(title))
    return (
        f'<section class="seo-dir-region" data-region="{slug}">\n'
        f'          <{heading} class="seo-dir-region-title">{esc(title)} '
        f'<span class="seo-dir-count">{len(venues)}</span></{heading}>\n'
        f'          <ul class="seo-dir-grid">\n            {items}\n          </ul>\n'
        f"        </section>"
    )


# Landing catalog: Places (type→region→venue) + Cards (group→item)
# Collapsed <details>; ~3 sample links visible before expand.
_DIR_SAMPLE_N = 10

_TYPE_DIR_META = (
    {
        "kind": "zoo",
        "id": "dir-zoos",
        "label": "Zoos",
        "hub": "/field-pack/zoos/",
        "hub_label": "All zoos",
        "sample_ids": ("dallas-zoo", "san-diego-zoo", "bronx-zoo", "singapore-zoo", "london-zoo"),
    },
    {
        "kind": "aquarium",
        "id": "dir-aquariums",
        "label": "Aquariums",
        "hub": "/field-pack/aquariums/",
        "hub_label": "All aquariums",
        "sample_ids": (
            "georgia-aquarium",
            "monterey-bay-aquarium",
            "national-aquarium-baltimore",
            "shedd-aquarium",
        ),
    },
    {
        "kind": "museum",
        "id": "dir-museums",
        "label": "Museums",
        "hub": "/field-pack/museums/",
        "hub_label": "All museums",
        "sample_ids": (
            "kennedy-space-center",
            "air-and-space",
            "amnh",
            "childrens-museum-perot",
            "thinkery",
        ),
    },
    {
        "kind": "park",
        "id": "dir-parks",
        "label": "Parks",
        "hub": "/field-pack/national-parks/",
        "hub_label": "All parks",
        "sample_ids": ("yellowstone", "yosemite", "grand-canyon", "zion", "banff"),
    },
)

# Card families pair with place types (top tabs):
#   wildlife → zoos | sealife → aquariums | attractions → museums
_WILDLIFE_GROUP_ORDER = (
    ("mammals", "Mammals", ("african-lion", "reticulated-giraffe", "giant-panda")),
    ("birds", "Birds", ("african-penguin", "caribbean-flamingo", "ostrich")),
    ("reptiles", "Reptiles", ("galapagos-tortoise",)),
)

_WILDLIFE_GROUP_BY_ID = {
    "african-elephant": "mammals",
    "african-lion": "mammals",
    "asian-small-clawed-otter": "mammals",
    "cheetah": "mammals",
    "chimpanzee": "mammals",
    "giant-panda": "mammals",
    "koala": "mammals",
    "nile-hippo": "mammals",
    "orangutan": "mammals",
    "red-panda": "mammals",
    "reticulated-giraffe": "mammals",
    "ring-tailed-lemur": "mammals",
    "sumatran-tiger": "mammals",
    "two-toed-sloth": "mammals",
    "warthog": "mammals",
    "western-lowland-gorilla": "mammals",
    "zebra": "mammals",
    "african-penguin": "birds",
    "caribbean-flamingo": "birds",
    "ostrich": "birds",
    "galapagos-tortoise": "reptiles",
}

_SEALIFE_GROUP_ORDER = (
    (
        "fish",
        "Sharks, fish &amp; turtles",
        ("shark", "clownfish", "stingray", "sea-turtle", "seahorse"),
    ),
    (
        "inverts",
        "Jellies &amp; ocean invertebrates",
        ("octopus", "jellyfish", "crab", "starfish"),
    ),
)

_SEALIFE_GROUP_BY_ID = {
    "clownfish": "fish",
    "eel": "fish",
    "freshwater-fish": "fish",
    "seahorse": "fish",
    "shark": "fish",
    "stingray": "fish",
    "sea-turtle": "fish",
    "crab": "inverts",
    "jellyfish": "inverts",
    "octopus": "inverts",
    "starfish": "inverts",
}

# Back-compat aliases used nowhere new — keep empty maps for safety
_ANIMAL_GROUP_ORDER = _WILDLIFE_GROUP_ORDER
_ANIMAL_GROUP_BY_ID = {**_WILDLIFE_GROUP_BY_ID, **_SEALIFE_GROUP_BY_ID}

# Museum / science attraction cards
_ATTRACTION_GROUP_ORDER = (
    ("space", "Space &amp; rockets", ("sci-rocket", "sci-shuttle", "sci-astronaut", "sci-planet")),
    (
        "nature-halls",
        "Dinosaurs &amp; nature halls",
        ("sci-dinosaur", "sci-mammal-hall", "sci-rainforest", "sci-aquarium-zone"),
    ),
    (
        "kids-play",
        "Kids play zones",
        (
            "cm-makery",
            "cm-imaginarium",
            "cm-toddler-garden",
            "cm-art-lab",
            "cm-waterfall",
            "cm-woven",
            "cm-free-explore",
            "sci-hands-on",
        ),
    ),
)

_ATTRACTION_GROUP_BY_ID = {
    "sci-rocket": "space",
    "sci-shuttle": "space",
    "sci-astronaut": "space",
    "sci-planet": "space",
    "sci-dinosaur": "nature-halls",
    "sci-mammal-hall": "nature-halls",
    "sci-rainforest": "nature-halls",
    "sci-aquarium-zone": "nature-halls",
    "cm-makery": "kids-play",
    "cm-imaginarium": "kids-play",
    "cm-toddler-garden": "kids-play",
    "cm-art-lab": "kids-play",
    "cm-waterfall": "kids-play",
    "cm-woven": "kids-play",
    "cm-free-explore": "kids-play",
    "sci-hands-on": "kids-play",
}


def _sort_venues(venues: list[dict]) -> list[dict]:
    return sorted(
        venues,
        key=lambda x: ((x.get("city") or "").lower(), (x.get("name") or "").lower()),
    )


def _pick_samples(items: list[dict], preferred_ids: tuple[str, ...] | list[str], n: int = _DIR_SAMPLE_N) -> list[dict]:
    """Prefer curated ids, then fill from sorted list."""
    by_id = {str(x.get("id") or ""): x for x in items}
    out: list[dict] = []
    seen: set[str] = set()
    for pid in preferred_ids or ():
        it = by_id.get(pid)
        if it and pid not in seen:
            out.append(it)
            seen.add(pid)
        if len(out) >= n:
            return out
    for it in items:
        iid = str(it.get("id") or "")
        if not iid or iid in seen:
            continue
        out.append(it)
        seen.add(iid)
        if len(out) >= n:
            break
    return out


def _venue_li_html(v: dict) -> str:
    return _dir_item_html(v)


def _item_li_html(it: dict) -> str:
    """Printable card row — print via JS; fallback link opens outing with that card."""
    iid = esc(it["id"])
    venue = esc(it.get("venue") or "")
    name = esc(it.get("name") or it["id"])
    emoji = esc(it.get("emoji") or "")
    label = f"{emoji} {name}".strip()
    href = item_public_href(it["id"], it.get("venue") or "")
    return (
        f'<li class="seo-dir-card-item">'
        f'<a class="seo-dir-card-link" href="{href}" data-print-item="{iid}"'
        f'{f" data-print-venue=\"{venue}\"" if venue else ""}>'
        f"{label}</a>"
        f'<button type="button" class="seo-dir-print-btn no-print" data-print-item="{iid}"'
        f'{f" data-print-venue=\"{venue}\"" if venue else ""} aria-label="Print {name}">Print</button>'
        f"</li>"
    )


def _samples_and_rest_html(
    items: list[dict],
    *,
    li_fn,
    preferred_ids: tuple[str, ...] = (),
    list_class: str = "seo-dir-grid",
    rest_label: str | None = None,
) -> str:
    """Always show ~3 samples; full list behind one nested details if longer."""
    if not items:
        return ""
    samples = _pick_samples(items, preferred_ids, _DIR_SAMPLE_N)
    sample_ids = {str(s.get("id") or "") for s in samples}
    rest = [x for x in items if str(x.get("id") or "") not in sample_ids]
    sample_ul = (
        f'<ul class="{list_class} seo-dir-samples">\n            '
        + "\n            ".join(li_fn(x) for x in samples)
        + "\n          </ul>"
    )
    if not rest:
        return sample_ul
    label = rest_label or f"Show all {len(items)}"
    rest_ul = (
        f'<ul class="{list_class}">\n            '
        + "\n            ".join(li_fn(x) for x in items)
        + "\n          </ul>"
    )
    return (
        f"{sample_ul}\n"
        f'          <details class="seo-dir-more">\n'
        f'            <summary class="seo-dir-more-sum">{esc(label)}</summary>\n'
        f"            {rest_ul}\n"
        f"          </details>"
    )


def _place_is_us(v: dict) -> bool:
    """US + territories; intl has explicit non-US country or no US state."""
    cc = (v.get("country") or "").strip().upper()
    st = (v.get("state") or "").strip().upper()
    if cc in {"CA", "GB", "UK", "AU", "NZ", "ZA", "JP", "FR", "HR", "AR", "CL", "PE", "KE",
              "MX", "BR", "DE", "ES", "IT", "NL", "BE", "AT", "CH", "PT", "SE", "NO", "FI",
              "DK", "PL", "HU", "CZ", "GR", "RU", "TR", "IE", "SG", "KR", "CN", "IN", "TH",
              "ID", "PH", "MY", "HK", "TW", "AE", "EG", "CO", "PE"}:
        return False
    if cc in {"US", "USA", "PR", "VI", "GU", "MP"}:
        return True
    if cc == "AS":
        return True  # American Samoa NP still “US system”
    if st and len(st) == 2:
        return True
    # Domestic places-data often omits country and uses state
    if not cc and st:
        return True
    if not cc and not st:
        # Heuristic: US city list isn't available — treat missing as US only if lat in US box
        try:
            lat = float(v.get("lat") or 0)
            lng = float(v.get("lng") or 0)
            if 24 <= lat <= 50 and -125 <= lng <= -66:
                return True
        except (TypeError, ValueError):
            pass
        return False
    return cc in {"US", "USA"} or not cc


# --- Smart L2 categories (not geography — map handles region) ---
# Only emit a category when it has enough venues (see _MIN_CAT).

_MIN_CAT = 4

_ZOO_SAFARI_IDS = frozenset(
    {
        "san-diego-safari-park",
        "singapore-night-safari",
        "nairobi-safari-walk",
        "bangalore-bannerghatta",
        "bangkok-safari-world",
        "hong-kong-ocean-park",
    }
)
_ZOO_LARGE_IDS = frozenset(
    {
        # US flagships / major metros
        "dallas-zoo",
        "fort-worth-zoo",
        "houston-zoo",
        "san-diego-zoo",
        "la-zoo",
        "bronx-zoo",
        "national-zoo",
        "national-zoo",
        "omaha-henry-doorly",
        "columbus-zoo",
        "st-louis-zoo",
        "cincinnati-zoo",
        "philadelphia-zoo",
        "detroit-zoo",
        "denver-zoo",
        "minnesota-zoo",
        "north-carolina-zoo",
        "oregon-zoo",
        "woodland-park-zoo",
        "miami-zoo",
        "toronto-zoo",
        "calgary-zoo",
        # World flagships
        "london-zoo",
        "singapore-zoo",
        "berlin-zoo",
        "beijing-zoo",
        "ueno-zoo",
        "taronga-zoo",
        "melbourne-zoo",
        "perth-zoo",
        "auckland-zoo",
        "prague-zoo",
        "vienna-zoo",
        "artis-zoo",
        "antwerp-zoo",
        "barcelona-zoo",
        "paris-zoo",
        "munich-zoo",
        "copenhagen-zoo",
        "dublin-zoo",
        "edinburgh-zoo",
        "budapest-zoo",
        "warsaw-zoo",
        "moscow-zoo",
        "seoul-zoo",
        "taipei-zoo",
        "jakarta-ragunan",
        "chapultepec-zoo",
        "sao-paulo-zoo",
        "johannesburg-zoo",
        "cairo-zoo",
        "delhi-zoo",
        "mumbai-byculla-zoo",
        "manila-zoo",
        "zurich-zoo",
        "ecoparque-ba",
    }
)
_ZOO_SMALL_IDS = frozenset(
    {
        "austin-zoo",
        "adelaide-zoo",
        "wellington-zoo",
        "honolulu-zoo",
        "oslo-zoo",
        "helsinki-zoo",
        "stockholm-skansen",
        "athens-attica-zoo",
        "al-ain-zoo",
        "point-defiance-zoo",
        "hogle-zoo",
        "audubon-zoo",
        "lima-leyendas",
        "bogota-zoo",
        "santiago-zoo",
        "rio-zoo",
        "nashville-zoo",
        "memphis-zoo",
    }
)

_AQ_COMPACT_IDS = frozenset(
    {
        "childrens-aquarium-dallas",
        "dallas-world-aquarium",
        "waikiki-aquarium",
        "lotte-aquarium-seoul",
    }
)


def _zoo_category(v: dict) -> str:
    vid = str(v.get("id") or "")
    name = f"{v.get('name') or ''} {v.get('type') or ''}".lower()
    if vid in _ZOO_SAFARI_IDS or "safari" in name or "wildlife park" in name or "biological park" in name:
        return "safari"
    if vid in _ZOO_SMALL_IDS:
        return "small"
    blurb = (v.get("blurb") or "").lower()
    if any(
        x in blurb
        for x in (
            "without a stadium",
            "compact",
            "short walkable",
            "small loop",
            "perfect first",
            "first zoo",
        )
    ):
        return "small"
    if vid in _ZOO_LARGE_IDS or (v.get("tier") or "") == "top":
        return "large"
    # quality full + many featured often = major day
    feat = v.get("featured") or []
    if (v.get("quality") or "") == "full" and len(feat) >= 10 and vid not in _ZOO_SMALL_IDS:
        return "large"
    return "other"


def _aquarium_category(v: dict) -> str:
    vid = str(v.get("id") or "")
    name = (v.get("name") or "").lower()
    if vid in _AQ_COMPACT_IDS or "children" in name or "kids" in name:
        return "compact"
    return "major"


def _museum_category(v: dict) -> str:
    raw = str(v.get("type") or "").lower().strip()
    t = raw.replace("-", " ").replace("_", " ")
    name = (v.get("name") or "").lower()
    vid = str(v.get("id") or "")
    if (
        "children" in t
        or raw in {"cm", "childrens_museum"}
        or "children" in name
        or "please touch" in name
        or "doseum" in name
        or "thinkery" in name
    ):
        return "childrens"
    # Natural history — short codes + names (before generic "science")
    if raw in {"nh", "natural_history"} or "natural history" in t or "natural history" in name:
        return "natural_history"
    if any(
        x in vid
        for x in (
            "field-museum",
            "amnh",
            "smithsonian-natural",
            "carnegie-natural",
            "nhm-london",
            "denver-museum-nature",
        )
    ):
        return "natural_history"
    # Space folds into science & space (not enough for its own bucket)
    return "science"


def _park_category(v: dict) -> str:
    return "us" if _place_is_us(v) else "world"


# kind → ordered (cat_id, label, sample_ids)
_PLACE_CATS: dict[str, tuple[tuple[str, str, tuple[str, ...]], ...]] = {
    "zoo": (
        ("large", "Large city zoos", ("dallas-zoo", "san-diego-zoo", "bronx-zoo", "singapore-zoo", "london-zoo", "berlin-zoo", "national-zoo", "houston-zoo", "taronga-zoo", "beijing-zoo")),
        ("safari", "Safari &amp; wildlife parks", ("san-diego-safari-park", "singapore-night-safari", "bangkok-safari-world", "nairobi-safari-walk", "bangalore-bannerghatta")),
        ("small", "Smaller &amp; local zoos", ("austin-zoo", "honolulu-zoo", "wellington-zoo", "adelaide-zoo", "audubon-zoo", "hogle-zoo")),
        ("other", "More zoos", ("phoenix-zoo", "milwaukee-zoo", "kansas-city-zoo", "pittsburgh-zoo", "madrid-zoo", "rome-bioparco")),
    ),
    "aquarium": (
        ("major", "Major aquariums", ("georgia-aquarium", "monterey-bay-aquarium", "shedd-aquarium", "national-aquarium-baltimore", "osaka-aquarium", "two-oceans-aquarium")),
        ("compact", "Compact &amp; kids aquariums", ("childrens-aquarium-dallas", "waikiki-aquarium", "dallas-world-aquarium", "lotte-aquarium-seoul")),
    ),
    "museum": (
        ("science", "Science &amp; space", ("kennedy-space-center", "air-and-space", "california-science-center", "perot-museum", "frost-science", "museum-of-science-boston")),
        ("natural_history", "Natural history", ("amnh", "field-museum", "smithsonian-natural-history", "carnegie-natural-history", "nhm-london")),
        ("childrens", "Children’s museums", ("childrens-museum-perot", "thinkery", "doseum", "indy-childrens-museum", "please-touch-museum")),
    ),
    "park": (
        ("us", "US national parks", ("yellowstone", "yosemite", "grand-canyon", "zion", "acadia", "rocky-mountain", "olympic", "glacier")),
        ("world", "Parks worldwide", ("banff", "kruger", "galapagos", "giant-panda-national-park", "french-island", "torres-del-paine", "iguazu-argentina")),
    ),
}


def _classify_place(kind: str, v: dict) -> str:
    if kind == "zoo":
        return _zoo_category(v)
    if kind == "aquarium":
        return _aquarium_category(v)
    if kind == "museum":
        return _museum_category(v)
    if kind == "park":
        return _park_category(v)
    return "other"


def _dir_cat_details_html(
    cat_id: str,
    title: str,
    venues: list[dict],
    preferred_ids: tuple[str, ...] = (),
) -> str:
    """L2 smart category under a place type — collapsed, samples + expand all."""
    if not venues:
        return ""
    venues = _sort_venues(venues)
    slug = esc(cat_id)
    body = _samples_and_rest_html(
        venues,
        li_fn=_venue_li_html,
        preferred_ids=preferred_ids,
        rest_label=f"Show all {len(venues)}",
    )
    return (
        f'<details class="seo-dir-region seo-dir-cat" data-cat="{slug}">\n'
        f'            <summary class="seo-dir-region-sum">'
        f'<span class="seo-dir-region-label">{title}</span> '
        f'<span class="seo-dir-count">{len(venues)}</span></summary>\n'
        f"            {body}\n"
        f"          </details>"
    )


def _bucket_places(kind: str, venues: list[dict]) -> list[tuple[str, str, tuple[str, ...], list[dict]]]:
    """Return non-empty categories; merge undersized into 'other' / last bucket."""
    specs = list(_PLACE_CATS.get(kind) or (("other", "More", ()),))
    buckets: dict[str, list[dict]] = {sid: [] for sid, _, _ in specs}
    for v in venues:
        cid = _classify_place(kind, v)
        if cid not in buckets:
            # map unknown → last bucket
            cid = specs[-1][0]
        buckets[cid].append(v)

    # Merge tiny categories into a fallthrough bucket
    fallthrough = "other" if "other" in buckets else specs[-1][0]
    if fallthrough not in buckets:
        buckets[fallthrough] = []
        specs.append((fallthrough, "More", ()))

    for sid, label, pref in list(specs):
        if sid == fallthrough:
            continue
        items = buckets.get(sid) or []
        if 0 < len(items) < _MIN_CAT:
            buckets[fallthrough].extend(items)
            buckets[sid] = []

    out: list[tuple[str, str, tuple[str, ...], list[dict]]] = []
    for sid, label, pref in specs:
        items = buckets.get(sid) or []
        if not items:
            continue
        # If only one category would remain after filters, still show it
        out.append((sid, label, pref, items))

    # If everything collapsed to one group, rename label to plain list feel
    if len(out) == 1:
        sid, label, pref, items = out[0]
        out = [(sid, "All", pref, items)]
    return out


def _dir_type_details_html(meta: dict, venues: list[dict]) -> str:
    """L1 place type — collapsed; samples + smart categories (not continents)."""
    if not venues:
        return ""
    venues = _sort_venues(venues)
    kind = meta["kind"]
    cats = _bucket_places(kind, venues)
    cat_html = "\n          ".join(
        _dir_cat_details_html(cid, label, items, pref)
        for cid, label, pref, items in cats
    )
    sample_only = _pick_samples(venues, tuple(meta.get("sample_ids") or ()), _DIR_SAMPLE_N)
    sample_ul = (
        f'<ul class="seo-dir-grid seo-dir-samples">\n            '
        + "\n            ".join(_venue_li_html(v) for v in sample_only)
        + "\n          </ul>"
    )
    kind_esc = esc(kind)
    return (
        f'<details class="seo-dir-type" data-place-type="{kind_esc}" id="{esc(meta["id"])}">\n'
        f'          <summary class="seo-dir-type-sum">'
        f'<span class="seo-dir-type-label">{meta["label"]}</span> '
        f'<span class="seo-dir-count">{len(venues)}</span>'
        f'<a class="seo-dir-hub" href="{esc(meta["hub"])}" onclick="event.stopPropagation()">{esc(meta["hub_label"])}</a>'
        f"</summary>\n"
        f'          <div class="seo-dir-type-body">\n'
        f'            <p class="seo-dir-hint">Samples — open a category for more (map above filters by place)</p>\n'
        f"            {sample_ul}\n"
        f'            <div class="seo-dir-regions seo-dir-cats">\n          {cat_html}\n            </div>\n'
        f"          </div>\n"
        f"        </details>"
    )



def load_all_catalog_cards() -> list[dict]:
    """Every FIELD_PACK_CATALOG entry with a name (for cards hub completeness)."""
    script = r"""
const fs = require('fs');
const vm = require('vm');
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const cat = ctx.window.FIELD_PACK_CATALOG || {};
const venues = ctx.window.FIELD_PACK_VENUES || {};
const home = {};
for (const [vid, v] of Object.entries(venues)) {
  for (const id of new Set([...(v.featuredAnimalIds || []), ...(v.animalIds || [])])) {
    if (!home[id]) home[id] = vid;
  }
}
const out = [];
for (const [id, it] of Object.entries(cat)) {
  if (!it || !it.name) continue;
  if (/^np-/.test(id)) continue;
  if (it.packTemplate === 'park_features') continue;
  if (/^(grsm|yell|zion|yose|grca|romo|acad|glac|arch|olym|npsa)[-_]/.test(id)) continue;
  if (/-(view|overlook|boardwalk|trail|path|summit|falls|waterfall|hoodoo|shore|meadow|grove|sign|vc|shuttle|lodge|basin|rim|creek|pebbles|fins)/.test(id)) continue;
  if (/^(cadillac|sequoia|old-faithful|yosemite-falls|smokies-)/.test(id)) continue;
  if (!home[id]) continue;
  const homeVen = venues[home[id]] || {};
  out.push({
    id,
    name: it.name,
    emoji: it.emoji || '',
    photo: String(it.photo || ''),
    photoPosition: String(it.photoPosition || it.photoFocus || ''),
    photoCredit: String(it.photoCredit || ''),
    status: String(it.status || ''),
    blurb: String(it.blurb || it.one_liner || '').slice(0, 160),
    kind: it.kind || '',
    pt: it.packTemplate || '',
    packTemplate: it.packTemplate || '',
    key: it.key && typeof it.key === 'object' ? it.key : {},
    links: it.links && typeof it.links === 'object' ? it.links : {},
    venue: home[id],
    venue_type: homeVen.type || '',
    venue_attribution: it.venue_attribution && typeof it.venue_attribution === 'object'
      ? it.venue_attribution
      : null,
  });
}
process.stdout.write(JSON.stringify(out));
"""
    cat_js = FIELD / "js" / "catalog.js"
    raw = subprocess.check_output(["node", "-e", script, str(cat_js)], text=True)
    return json.loads(raw)


def load_print_cards() -> list[dict]:
    """Animals + exhibit cards with a home venue for print/app deep links."""
    script = r"""
const fs = require('fs');
const vm = require('vm');
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const cat = ctx.window.FIELD_PACK_CATALOG || {};
const venues = ctx.window.FIELD_PACK_VENUES || {};
const byId = {};
for (const [vid, v] of Object.entries(venues)) {
  const pt = v.packTemplate || 'animals';
  for (const id of new Set([...(v.featuredAnimalIds || []), ...(v.animalIds || [])])) {
    if (!byId[id]) byId[id] = { counts: {}, venues: [] };
    byId[id].counts[pt] = (byId[id].counts[pt] || 0) + 1;
    if (byId[id].venues.length < 12) byId[id].venues.push(vid);
  }
}
function pri(c) {
  return Object.entries(c).sort((a, b) => b[1] - a[1])[0][0];
}
const out = [];
for (const [id, rec] of Object.entries(byId)) {
  const it = cat[id];
  if (!it || !it.name) continue;
  const pt = pri(rec.counts);
  if (pt === 'park_features') continue;
  if (pt === 'animals' && /^(cm-|sci-)/.test(id)) continue;
  if (/^(grsm|yell|zion|yose|grca|romo|acad|glac|arch|olym)[-_]/.test(id)) continue;
  if (/^(cadillac|sequoia|old-faithful|yosemite-falls|smokies-)/.test(id)) continue;
  const homeVen = venues[rec.venues[0]] || {};
  out.push({
    id,
    name: it.name,
    emoji: it.emoji || '',
    photo: String(it.photo || ''),
    photoPosition: String(it.photoPosition || it.photoFocus || ''),
    photoCredit: String(it.photoCredit || ''),
    status: String(it.status || ''),
    blurb: String(it.blurb || it.one_liner || '').slice(0, 160),
    kind: it.kind || '',
    pt,
    packTemplate: it.packTemplate || pt,
    venue: rec.venues[0] || '',
    venue_type: homeVen.type || '',
    venue_attribution: it.venue_attribution && typeof it.venue_attribution === 'object'
      ? it.venue_attribution
      : null,
  });
}
process.stdout.write(JSON.stringify(out));
"""
    import subprocess

    cat_js = FIELD / "js" / "catalog.js"
    raw = subprocess.check_output(
        ["node", "-e", script, str(cat_js)],
        text=True,
    )
    return json.loads(raw)


def _dir_card_group_html(
    group_id: str,
    label: str,
    items: list[dict],
    preferred_ids: tuple[str, ...] = (),
) -> str:
    if not items:
        return ""
    items = sorted(items, key=lambda x: (x.get("name") or "").lower())
    body = _samples_and_rest_html(
        items,
        li_fn=_item_li_html,
        preferred_ids=preferred_ids,
        list_class="seo-dir-grid seo-dir-card-grid",
        rest_label=f"Show all {len(items)}",
    )
    return (
        f'<details class="seo-dir-card-group" data-card-group="{esc(group_id)}">\n'
        f'            <summary class="seo-dir-region-sum">'
        f'<span class="seo-dir-region-label">{label}</span> '
        f'<span class="seo-dir-count">{len(items)}</span></summary>\n'
        f"            {body}\n"
        f"          </details>"
    )


def _split_creature_cards(cards: list[dict]) -> tuple[list[dict], list[dict]]:
    """Animal-pack cards → wildlife (land) vs sea life (aquarium)."""
    wildlife: list[dict] = []
    sealife: list[dict] = []
    for c in cards:
        if c.get("pt") != "animals":
            continue
        iid = c.get("id") or ""
        if iid in _SEALIFE_GROUP_BY_ID:
            sealife.append(c)
        else:
            wildlife.append(c)
    return wildlife, sealife


def _card_family_html(
    *,
    catalog_id: str,
    pairs_place: str,
    dom_id: str,
    label: str,
    hint: str,
    items: list[dict],
    group_order: tuple,
    group_by_id: dict,
    sample_prefs: tuple[str, ...],
    extra_label: str,
) -> str:
    if not items:
        return ""
    buckets: dict[str, list[dict]] = {gid: [] for gid, _, _ in group_order}
    for c in items:
        gid = group_by_id.get(c["id"], group_order[0][0] if group_order else "other")
        buckets.setdefault(gid, []).append(c)
    groups = [
        _dir_card_group_html(gid, glabel, buckets.get(gid) or [], pref)
        for gid, glabel, pref in group_order
    ]
    mapped = set(group_by_id)
    extra = [c for c in items if c["id"] not in mapped]
    if extra:
        groups.append(_dir_card_group_html(f"more-{catalog_id}", extra_label, extra))
    body = "\n          ".join(g for g in groups if g)
    samples = _pick_samples(
        sorted(items, key=lambda x: (x.get("name") or "").lower()),
        sample_prefs,
        _DIR_SAMPLE_N,
    )
    sample_ul = (
        f'<ul class="seo-dir-grid seo-dir-card-grid seo-dir-samples">\n            '
        + "\n            ".join(_item_li_html(x) for x in samples)
        + "\n          </ul>"
        if samples
        else ""
    )
    return (
        f'<details class="seo-dir-type seo-dir-cards" data-catalog="{esc(catalog_id)}" '
        f'data-pairs-place="{esc(pairs_place)}" id="{esc(dom_id)}">\n'
        f'          <summary class="seo-dir-type-sum">'
        f'<span class="seo-dir-type-label">{label}</span> '
        f'<span class="seo-dir-count">{len(items)}</span></summary>\n'
        f'          <div class="seo-dir-type-body">\n'
        f'            <p class="seo-dir-hint">{hint}</p>\n'
        f"            {sample_ul}\n"
        f'            <div class="seo-dir-regions">\n          {body}\n            </div>\n'
        f"          </div>\n"
        f"        </details>"
    )


def _dir_cards_rail_html(cards: list[dict]) -> str:
    """Wildlife (→zoos), sea life (→aquariums), attractions (→museums)."""
    wildlife, sealife = _split_creature_cards(cards)
    exhibits = [c for c in cards if c.get("pt") == "exhibits"]

    parts = [
        _card_family_html(
            catalog_id="wildlife",
            pairs_place="zoo",
            dom_id="dir-wildlife",
            label="Wildlife",
            hint="Zoo-day Q&amp;A cards — mammals, birds, reptiles",
            items=wildlife,
            group_order=_WILDLIFE_GROUP_ORDER,
            group_by_id=_WILDLIFE_GROUP_BY_ID,
            sample_prefs=("african-lion", "reticulated-giraffe", "giant-panda", "galapagos-tortoise"),
            extra_label="More wildlife",
        ),
        _card_family_html(
            catalog_id="sealife",
            pairs_place="aquarium",
            dom_id="dir-sealife",
            label="Sea life",
            hint="Aquarium-day Q&amp;A cards — sharks, fish, jellies…",
            items=sealife,
            group_order=_SEALIFE_GROUP_ORDER,
            group_by_id=_SEALIFE_GROUP_BY_ID,
            sample_prefs=("shark", "octopus", "jellyfish", "clownfish", "sea-turtle"),
            extra_label="More sea life",
        ),
        _card_family_html(
            catalog_id="attractions",
            pairs_place="museum",
            dom_id="dir-attractions",
            label="Attractions",
            hint="Museum-day cards — rockets, dinos, play zones",
            items=exhibits,
            group_order=_ATTRACTION_GROUP_ORDER,
            group_by_id=_ATTRACTION_GROUP_BY_ID,
            sample_prefs=("sci-rocket", "sci-dinosaur", "cm-makery"),
            extra_label="More attractions",
        ),
    ]
    return "\n        ".join(p for p in parts if p)


def _card_href(card: dict) -> str:
    iid = card.get("id") or ""
    return item_public_href(iid, card.get("venue") or "")


def _card_venue_label(card: dict, venues_by_id: dict[str, dict]) -> str:
    if not card_shows_venue_attribution(card):
        return ""
    attr = attraction_venue_attribution(card, venues_by_id)
    if attr:
        return f"· {esc(attr['venue_name'])}"
    vid = card.get("venue") or ""
    v = venues_by_id.get(vid) or {}
    name = v.get("shortName") or v.get("name") or vid.replace("-", " ").title()
    if not name:
        return ""
    return f"· {esc(name)}"


def _featured_cards(cards: list[dict]) -> list[dict]:
    by_id = {c["id"]: c for c in cards if card_may_feature(c)}
    out = []
    for cid in FEATURED_CARD_IDS:
        if cid in by_id:
            c = dict(by_id[cid])
            c["featured"] = True
            out.append(c)
    if len(out) < 12:
        for c in cards:
            if c["id"] in {x["id"] for x in out}:
                continue
            if not card_may_feature(c):
                continue
            out.append(dict(c, featured=True))
            if len(out) >= 12:
                break
    return out[:12]


def _pick_group_cards(cards: list[dict], group: str, n: int = 12) -> list[dict]:
    by_id = {
        c["id"]: c
        for c in cards
        if (c.get("group") or _card_group_key(c)) == group and card_may_feature(c)
    }
    out: list[dict] = []
    seen: set[str] = set()
    for cid in FEATURED_BY_GROUP.get(group) or ():
        if cid in by_id and cid not in seen:
            out.append(by_id[cid])
            seen.add(cid)
        if len(out) >= n:
            return out
    for c in sorted(by_id.values(), key=lambda x: (x.get("name") or "").lower()):
        if c["id"] in seen:
            continue
        out.append(c)
        seen.add(c["id"])
        if len(out) >= n:
            break
    return out


def _landing_teaser_cards(all_cards: list[dict]) -> list[dict]:
    """Featured teasers only — full animal browse lives on /field-pack/cards/ (single spine)."""
    ordered: list[dict] = []
    for c in _featured_cards(all_cards):
        cc = dict(c)
        cc["featured_all"] = True
        ordered.append(cc)
    return ordered


def _card_group_key(card: dict) -> str:
    return hub_section_id(card_kind(card))


# Cards hub bake: primary = Wildlife + Sea life only (All cards / filters).
# Beta shelf = museum/science (attractions kind). Not a peer primary.
# Parks stay unlisted via HUB_UNLISTED_SECTION_IDS — never bake a Parks accordion.
# Parent-facing count (eyebrow + places "All N") = len(published_card_ids()),
# not primary-only — keeps hub and places numbers in sync.
PRIMARY_HUB_SECTION_IDS = ("wildlife", "sealife")
EXPERIMENTAL_HUB_SECTION_IDS = ("attractions",)
EXPERIMENTAL_SHELF_LABEL = "Beta"
EXPERIMENTAL_SHELF_NOTE = "Museum stops &amp; extras"


def _landing_primary_cards(cards: list[dict]) -> list[dict]:
    """Published Wildlife + Sea life only — Beta and Parks stay off this rail."""
    published = published_card_ids()
    return [
        c
        for c in cards
        if (c.get("id") or "") in published
        and _card_group_key(c) in PRIMARY_HUB_SECTION_IDS
    ]


def _hub_filter_tabs_html(section_ids: list[str]) -> str:
    """Primary filter tabs only — museum/sci attractions are Beta."""
    buttons = [
        '<button type="button" class="place-type-tab is-active" role="tab" data-card-filter="all" aria-selected="true">All</button>'
    ]
    present = set(section_ids)
    for sid, label, _kind in HUB_SECTIONS:
        if sid not in present or sid in EXPERIMENTAL_HUB_SECTION_IDS:
            continue
        if sid in HUB_UNLISTED_SECTION_IDS:
            continue
        buttons.append(
            f'<button type="button" class="place-type-tab" role="tab" data-card-filter="{esc(sid)}" aria-selected="false">{label}</button>'
        )
    return (
        '<nav class="place-type-tabs place-type-tabs-cards no-print" aria-label="Filter cards">\n'
        '        <div class="place-type-seg" role="tablist" aria-label="Card type">\n          '
        + "\n          ".join(buttons)
        + "\n        </div>\n      </nav>"
    )


TRY_CARD_IDS = ("red-panda", "whale-shark", "octopus")

# No-JS fallback for the Animal of the day tile. aotd.js swaps photo, name, and hook.
AOTD_FALLBACK_ID = "red-panda"
AOTD_FALLBACK_NAME = "Red panda"
AOTD_FALLBACK_HOOK = "Rusty tree-climber with a ringed tail — not a giant panda!"
AOTD_CSS_TAG = '<link rel="stylesheet" href="/field-pack/css/aotd.css?v=1" />'
AOTD_JS_TAG = '<script src="/field-pack/js/aotd.js?v=1" defer></script>'


def aotd_tile_html() -> str:
    """Static Animal of the day tile. JS replaces the red-panda fallback."""
    return (
        "<!-- kz-aotd --><section class=\"aotd\" id=\"aotd\" aria-labelledby=\"aotd-heading\">\n"
        "      <h2 id=\"aotd-heading\" class=\"aotd-kicker\">Animal of the day</h2>\n"
        f'      <a class="aotd-link" id="aotd-link" href="/field-pack/cards/{AOTD_FALLBACK_ID}/#from=aotd">\n'
        f'        <img class="aotd-photo" id="aotd-photo" src="/field-pack/photos/{AOTD_FALLBACK_ID}-320-v1.webp" '
        'width="320" height="213" alt="" decoding="async" />\n'
        "        <span class=\"aotd-copy\">\n"
        f'          <span class="aotd-name" id="aotd-name">{esc(AOTD_FALLBACK_NAME)}</span>\n'
        f'          <span class="aotd-hook" id="aotd-hook">{esc(AOTD_FALLBACK_HOOK)}</span>\n'
        "        </span>\n"
        "      </a>\n"
        "    </section><!-- /kz-aotd -->"
    )


def ensure_aotd_on_landing(html: str) -> str:
    """Keep the Animal of the day tile when the places hub is patched in place."""
    if 'id="aotd"' not in html:
        needle = "</header>"
        i = html.find(needle)
        if i != -1:
            i += len(needle)
            html = html[:i] + "\n      " + aotd_tile_html() + html[i:]
    if "aotd.css" not in html:
        html = html.replace("</head>", "    " + AOTD_CSS_TAG + "\n</head>", 1)
    if "aotd.js" not in html:
        html = html.replace("</body>", "    " + AOTD_JS_TAG + "\n</body>", 1)
    return html


def write_cards_hub(venues: list[dict]) -> str:
    """Static crawlable index of every Q&A card → /field-pack/cards/."""
    cards: list[dict] = []
    try:
        cards = load_all_catalog_cards()
    except Exception as e:
        print(f"  WARN: load_all_catalog_cards failed: {e}")
        try:
            cards = load_print_cards()
        except Exception as e2:
            print(f"  WARN: load_print_cards failed for cards hub: {e2}")
            return "/field-pack/cards/"

    venues_by_id = {v["id"]: v for v in venues}
    cards = [c for c in cards if (c.get("id") or "") in published_card_ids()]
    grouped = group_cards_by_hub_section(cards)
    sections = [
        (sid, label, grouped.get(sid) or [])
        for sid, label, _kind in HUB_SECTIONS
        if grouped.get(sid) and sid not in HUB_UNLISTED_SECTION_IDS
    ]
    primary_sections = [s for s in sections if s[0] in PRIMARY_HUB_SECTION_IDS]
    experimental_sections = [
        (sid, EXPERIMENTAL_SHELF_LABEL, items)
        for sid, _label, items in sections
        if sid in EXPERIMENTAL_HUB_SECTION_IDS and items
    ]
    # One parent-facing number: every published /field-pack/cards/<id>/ page.
    total = len(published_card_ids())

    def section_html(sid: str, _label: str, items: list[dict]) -> str:
        if not items:
            return ""
        items = sorted(items, key=lambda x: (x.get("name") or "").lower())
        lis = []
        for c in items:
            href = _card_href(c)
            cid = c.get("id") or ""
            photo = (c.get("photo") or "").strip()
            if photo.startswith("photos/"):
                src = "/field-pack/" + photo.split("?")[0]
            elif photo.startswith("/field-pack/"):
                src = photo.split("?")[0]
            elif (FIELD / "photos" / f"{cid}.jpg").is_file():
                src = f"/field-pack/photos/{cid}.jpg"
            else:
                src = ""
            media = (
                f'<img class="cards-hub-thumb" src="{esc(src)}" alt="" width="120" height="90" loading="lazy" decoding="async" />'
                if src
                else f'<span class="cards-hub-emoji" aria-hidden="true">{esc(c.get("emoji") or "🎴")}</span>'
            )
            venue_bit = _card_venue_label(c, venues_by_id)
            kind = card_kind(c)
            venue_html = (
                f'<span class="cards-hub-venue">{venue_bit}</span>'
                if venue_bit and kind == "attraction"
                else ""
            )
            lis.append(
                f'<li class="cards-hub-item" data-card-id="{esc(cid)}" data-card-group="{esc(sid)}" '
                f'data-card-kind="{esc(kind)}" '
                f'data-card-search="{esc((c.get("name") or "") + " " + (c.get("blurb") or "") + " " + cid)}">'
                f'<a class="cards-hub-link" href="{href}" data-card-id="{esc(cid)}">'
                f"{media}"
                f'<span class="cards-hub-copy">'
                f'<span class="cards-hub-name">{esc(c.get("name") or cid)}</span>'
                f"{venue_html}"
                f"</span>"
                f"</a></li>"
            )
        sec_id = "cards-attractions-list" if sid == "attractions" else f"cards-{sid}"
        return (
            f'<section class="cards-hub-section" id="{esc(sec_id)}" aria-labelledby="h-{esc(sid)}">\n'
            f'  <ul class="cards-hub-list">\n    '
            + "\n    ".join(lis)
            + "\n  </ul>\n</section>"
        )

    def accordion_panel(
        sid: str,
        label: str,
        items: list[dict],
        *,
        experimental: bool = False,
        opened: bool = False,
    ) -> str:
        body = section_html(sid, label, items)
        if not body:
            return ""
        open_attr = " open" if opened else ""
        extra = " cards-experimental" if experimental else ""
        filter_attr = "" if experimental else f' data-card-filter="{esc(sid)}"'
        # Keep id=cards-attractions so #cards-attractions still opens this shelf.
        panel_id = "cards-attractions" if experimental else f"cards-{sid}-wrap"
        if experimental:
            summary = (
                f'{EXPERIMENTAL_SHELF_LABEL} '
                f'<span class="cards-experimental-note">{EXPERIMENTAL_SHELF_NOTE}</span>'
            )
        else:
            summary = f'{label} <span class="seo-dir-count">{len(items)}</span>'
        return (
            f'<details class="hub-more cards-accordion-panel cards-theme-{esc(sid)}{extra}" id="{panel_id}"'
            f'{filter_attr} data-card-accordion="{esc(sid)}"{open_attr}>\n'
            f'        <summary id="h-{esc(sid)}">{summary}</summary>\n'
            f"        {body}\n"
            f"      </details>"
        )

    accordion_panels = [
        accordion_panel(sid, label, items, opened=(sid == "wildlife"))
        for sid, label, items in primary_sections
        if items
    ]
    accordion_panels.extend(
        accordion_panel(sid, label, items, experimental=True)
        for sid, label, items in experimental_sections
        if items
    )
    accordion_html = "\n      ".join(accordion_panels)
    _hub = page_copy("/field-pack/cards/")
    title = _hub.get("title") or CARDS_HUB_TITLE
    desc = _hub.get("description") or CARDS_HUB_DESC
    url = f"{SITE}/field-pack/cards/"
    play_og = f"{SITE}/start/home-print-table.jpg"
    cards_by_id = {c.get("id"): c for c in cards}
    try_bits = []
    for cid in TRY_CARD_IDS:
        c = cards_by_id.get(cid)
        if not c:
            continue
        photo = (c.get("photo") or "").strip()
        if photo.startswith("photos/"):
            src = "/field-pack/" + photo.split("?")[0] + "?v=img2"
        elif (FIELD / "photos" / f"{cid}.jpg").is_file():
            src = f"/field-pack/photos/{cid}.jpg?v=img2"
        else:
            src = ""
        blurb = esc((c.get("blurb") or "").strip())
        try_bits.append(
            f'<a class="try-card" href="{_card_href(c)}" data-card-id="{esc(cid)}">'
            f'<img src="{esc(src)}" alt="" width="320" height="320" loading="lazy" decoding="async" />'
            f'<span class="try-card-name">{esc(c.get("name") or cid)}</span>'
            f'<span class="try-card-teaser">{blurb}</span>'
            f"</a>"
        )
    try_row = "\n          ".join(try_bits)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="{VIEWPORT}" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta name="robots" content="index,follow" />
  <link rel="icon" href="/favicon.ico?v=1" sizes="48x48" />
  <link rel="icon" type="image/png" href="/pwa/favicon-96-v1.png" sizes="96x96" />
  <link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="{BRAND_NAME}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  <meta property="og:image" content="{play_og}" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:image" content="{play_og}" />
  <base href="/field-pack/" />
  <link rel="stylesheet" href="/shell/shell.css?v={SHELL_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/styles.css?v={STYLES_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/landing.css?v={CARDS_LANDING_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/seo-venue.css?v={CARD_SEO_CSS_VER}" />
  {AOTD_CSS_TAG}
</head>
<body class="landing-body landing-hub cards-explorer">
  <div class="app landing-app landing-clean">
    <header class="oneless-shell no-print" data-product="bdo">
      <a class="shell-product" href="{HOME_HREF}">
        KidZooKit
        <small>{HEADER_TAGLINE}</small>
      </a>
{nav_more_menu_html(current="cards")}
    </header>
    {aotd_tile_html()}
    <section class="cards-play" id="cards-play" aria-labelledby="cards-play-heading">
      <img
        class="cards-play-still"
        src="/start/home-print-table.jpg"
        srcset="/start/home-print-table-480.jpg 480w, /start/home-print-table-640.jpg 640w, /start/home-print-table.jpg 1024w"
        sizes="(max-width: 720px) 100vw, 720px"
        width="1024"
        height="1536"
        alt="Animal cards on a kitchen table"
        decoding="async"
        fetchpriority="high"
      />
      <div class="cards-play-copy">
        <h1 id="cards-play-heading">{esc(page_copy("/field-pack/cards/").get("h1") or CARDS_PLAY_H1)}</h1>
        {seo_intro_html("/field-pack/cards/", "cards-play-intro seo-intro")}
        <ol class="cards-play-steps">
          <li>
            <span class="cards-play-step-num">1</span>
            <span class="cards-play-icon" aria-hidden="true">
              <svg viewBox="0 0 48 48" width="48" height="48"><rect x="10" y="8" width="28" height="32" rx="3" fill="#fff" stroke="#0a4545" stroke-width="2.4"/><path d="M16 16h16M16 22h16M16 28h10" stroke="#0a4545" stroke-width="2.2" stroke-linecap="round"/></svg>
            </span>
            <span class="cards-play-step-word">Print</span>
          </li>
          <li>
            <span class="cards-play-step-num">2</span>
            <span class="cards-play-icon" aria-hidden="true">
              <svg viewBox="0 0 48 48" width="48" height="48"><path d="M16 8l16 32M32 8L16 40" stroke="#0a4545" stroke-width="2.4" stroke-linecap="round"/><circle cx="14" cy="14" r="5" fill="none" stroke="#c45c26" stroke-width="2.4"/><circle cx="34" cy="14" r="5" fill="none" stroke="#c45c26" stroke-width="2.4"/></svg>
            </span>
            <span class="cards-play-step-word">Cut</span>
          </li>
          <li>
            <span class="cards-play-step-num">3</span>
            <span class="cards-play-icon" aria-hidden="true">
              <svg viewBox="0 0 48 48" width="48" height="48"><rect x="6" y="14" width="22" height="26" rx="3" fill="#0a4545"/><rect x="20" y="8" width="20" height="26" rx="3" fill="#fff" stroke="#c45c26" stroke-width="2.4"/><circle cx="30" cy="18" r="3" fill="#c45c26"/></svg>
            </span>
            <span class="cards-play-step-word">Hide</span>
          </li>
        </ol>
        <a class="btn btn-primary cards-play-cta" href="{CARDS_PLAY_PRINT_HREF}">{esc(CARDS_PLAY_CTA)}</a>
        <a class="cards-play-browse" href="/field-pack/cards/#try-a-card">{esc(CARDS_PLAY_BROWSE)}</a>
      </div>
    </section>
    <header class="hub-find" id="cards-find">
      <h2 id="pitch-heading">Find a card</h2>
      <div class="pitch-cta-block" data-search-mode="card">
        <form class="hero-search-form place-search-wrap silo-place" id="cards-hub-form" role="search" action="/field-pack/cards/" method="get">
          <label class="place-search-label sr-only" for="cards-hub-search" id="cards-search-label">Find a card</label>
          <div class="hero-search-row">
            <input type="search" id="cards-hub-search" name="q" class="place-search-input hero-place-search-input cards-hub-search" placeholder="Lion, shark, bison…" autocomplete="off" enterkeyhint="search" />
            <button type="submit" class="btn btn-primary hero-search-submit">Search</button>
          </div>
        </form>
      </div>
    </header>
    <main class="cards-hub" id="cards-hub" data-card-count-build="{total}">
      <section class="ready-now ready-slim try-card-row" id="try-a-card" aria-labelledby="try-card-heading">
        <h2 id="try-card-heading">Try a card</h2>
        <div class="try-card-grid" id="try-card-grid">
          {try_row}
        </div>
      </section>
      <div class="cards-library-bar">
        <p class="cards-hub-count" id="cards-hub-count">{total} cards</p>
        <button type="button" class="cards-all-btn" id="cards-all-wrap" data-card-filter="all" aria-pressed="false">All cards</button>
      </div>
      <div class="cards-accordion" id="cards-accordion">
      {accordion_html}
      </div>
    </main>
    <footer class="site-footer site-footer-slim no-print">
      <p>
        <strong>KidZooKit</strong> <span class="footer-by">by 1Less</span>
        <span class="footer-dot">·</span>
        <a href="/start/">Start</a>
        <span class="footer-dot">·</span>
        <a href="/field-pack/">All places</a>
        <span class="footer-dot">·</span>
        <a href="/field-pack/cards/">Cards</a>
        <span class="footer-dot">·</span>
        <a href="/about/">About</a>
        <span class="footer-dot">·</span>
        <!--email_off--><a href="mailto:{CONTACT_MAIL}">Contact</a><!--/email_off-->
      </p>
    </footer>
  </div>
  <script src="/shell/shell.js?v={SHELL_JS_VER}"></script>
  {qr_welcome_tag()}
  <script src="/field-pack/js/fp-analytics.js?v={FP_ANALYTICS_JS_VER}"></script>
  <script src="/field-pack/js/cards-explorer.js?v={CARDS_EXPLORER_JS_VER}"></script>
  {AOTD_JS_TAG}
</body>
</html>
"""
    # 2026-10-28: CollectionPage + ItemList built from the hub's own card links (scripts/hub_seo_ld.py).
    html = hub_seo_ld.upsert_cards_hub(html)
    out_dir = FIELD / "cards"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    extra = write_card_pages(cards, venues_by_id)
    print(f"  cards hub → /field-pack/cards/ ({total} cards) + {len(extra)} card pages")
    return ["/field-pack/cards/"] + extra



def write_card_pages(
    cards: list[dict],
    venues_by_id: dict[str, dict],
    only_ids: set[str] | None = None,
) -> list[str]:
    """Static /field-pack/cards/<id>/ pages — catalog 6-Q + real extras + VFT cam/film."""
    write_study_artifacts()
    urls: list[str] = []
    for c in cards:
        cid = (c.get("id") or "").strip()
        if not cid or "/" in cid or ".." in cid:
            continue
        if only_ids is not None and cid not in only_ids:
            continue
        if cid not in published_card_ids():
            continue
        item = enrich_item(c)
        vid = c.get("venue") or ""
        real_qa = card_talk_qa_for(item) or venue_real_qa_for_card(cid, vid)
        if real_qa:
            item["qa_card"] = real_qa
        name = item.get("name") or cid
        emoji = item.get("emoji") or "🎴"
        blurb = (item.get("blurb") or "").strip()
        v = venues_by_id.get(vid) or {}
        vname = v.get("shortName") or v.get("name") or ""
        attr = attraction_venue_attribution(c, venues_by_id)
        if attr:
            vname = attr["venue_name"]
            vid = attr["venue_slug"] or vid
            v = venues_by_id.get(vid) or v
        # Shared animal / sea-life cards are not a home zoo or aquarium.
        show_venue_chrome = card_shows_venue_attribution(c)
        if not show_venue_chrome:
            vname = ""
            chrome_vid = ""
        else:
            chrome_vid = vid
        venue_href = f"/field-pack/{esc(chrome_vid)}/#at-home" if chrome_vid else "/field-pack/cards/"
        venue_chrome = (
            f'<p class="card-page-venue">{esc(CTA_AT_HOME)} · {esc(vname)}</p>'
            if show_venue_chrome and vname
            else ""
        )
        photo = ""
        if (FIELD / "photos" / f"{cid}.jpg").is_file():
            photo = f"/field-pack/photos/{cid}.jpg?v=img2"
        elif (item.get("photo") or "").startswith("photos/"):
            photo = "/field-pack/" + str(item["photo"]).split("?")[0]
        pos_attr = _photo_position_attr(_photo_position(item, c))
        kind = card_kind(c)
        watch_live = kind in ("animal", "sea_life")
        vft = item.get("vft") or {}
        vft_href = vft.get("vft_href") or ""
        watch_href = card_watch_href(vft) if vft_can_watch_live(vft) else ""
        # One cam → one action-row link. Hero enlarges the photo (no silent cam nav).
        img_html = card_hero_photo_html(
            photo=photo,
            name=name,
            emoji=emoji,
            pos_attr=pos_attr,
            enlarge=bool(photo),
        )
        talk_html = outing_talk_html(item)
        teach_block = ""
        teach_match = re.search(r'<details class="study-teach" open>.*?</details>', talk_html)
        if teach_match:
            teach_block = teach_match.group(0)
            talk_html = talk_html[: teach_match.start()] + talk_html[teach_match.end() :]
        study_deck = default_study_deck_for(cid)
        study_scripts = ""
        study_json_tag = ""
        study_css_link = ""
        if study_deck:
            study_json_tag = (
                f'<script type="application/json" id="study-card-data">'
                f"{json.dumps(study_deck, ensure_ascii=False)}"
                f"</script>\n"
            )
            # Print duplex sheets are generated on demand into #print-sheet (print-kit.js).
            study_scripts = (
                f'  <script src="/field-pack/js/study-cards-data.js?v={STUDY_CARDS_DATA_JS_VER}"></script>\n'
                f'  <script src="/field-pack/js/study-card.js?v={STUDY_CARD_JS_VER}"></script>\n'
            )
            study_css_link = (
                f'\n  <link rel="stylesheet" href="/field-pack/css/study-card.css?v={STUDY_CARD_CSS_VER}" />'
            )
        more_links = catalog_more_links_html(item, shared=not show_venue_chrome, allow_cam=False, include_pictures=False)
        # One watch door lives in the action row. Hero photo is a lightbox, not a second cam.
        watch_html = ""
        hero_links = card_hero_links_html(more_links, watch_html)
        next_html = card_next_html(cid)
        try_next_html = study_try_next_html(cid) if study_deck else ""
        park_rail_html = animal_park_rail_html(cid)
        print_venue_attr = f' data-venue="{esc(vid)}"' if show_venue_chrome and vid else ""
        kit_sites_js = json.dumps(start_here_official_urls(), separators=(",", ":"))
        kit_names_js = json.dumps(start_here_place_names(), separators=(",", ":"))
        # Row 1: Watch (left) then Photos; Place/VFT/Cards stay on row 1 when needed.
        # Row 2: Print alone with print-spec under Print only.
        primary_bits: list[str] = []
        if watch_live and watch_href:
            watch_cta = card_watch_cta_label(vft)
            primary_bits.append(
                f'<a class="btn btn-primary card-watch-live" href="{esc(watch_href)}">{esc(watch_cta)}</a>'
            )
        if study_deck:
            # 2026-10-29: the quiz is the card's main action, so its in-page jump is always visible
            # (it used to show only with ?from=<place>). Plain #quiz anchor, no new tracking.
            # Watch film stays first. Tips sit above Take the quiz.
            if teach_block:
                primary_bits.append(teach_block)
            primary_bits.append(
                '<a class="btn btn-primary card-quiz-peer" href="#quiz">Take the quiz</a>'
            )
        elif vft_href and not watch_live:
            if vft_has_inpage_media(vft):
                film_cta = card_watch_cta_label(vft)
                primary_bits.append(
                    f'<a class="btn btn-secondary" href="{vft_href}">{esc(film_cta)}</a>'
                )
            else:
                primary_bits.append(
                    f'<a class="btn btn-secondary" href="{vft_href}">{esc(PLACE_VFT_CTA)}</a>'
                )
        photos_html = card_pictures_link_html(item)
        # Quiz cards: the outside "More photos at ..." link sits below Print, not beside the quiz entry.
        photos_below_print = bool(study_deck and photos_html)
        if photos_html and not photos_below_print:
            primary_bits.append(photos_html)
        if chrome_vid:
            primary_bits.append(
                f'<a class="btn btn-secondary" href="{venue_href}">{esc(CTA_CARD_PLACE)}</a>'
            )
        elif (not vft_href or (watch_live and not watch_href)) and not photos_html:
            # Photos-only: Row1 is Photos. Cards hub only when neither Watch nor Photos.
            primary_bits.append(
                f'<a class="btn btn-secondary" href="/field-pack/cards/">{esc(CTA_CARDS_HUB)}</a>'
            )
        primary_html = (
            (
                '<div class="card-page-actions-primary">\n        '
                + "\n        ".join(primary_bits)
                + "\n      </div>"
            )
            if primary_bits
            else ""
        )
        print_html = (
            '<div class="card-page-actions-print">\n        '
            f'<button type="button" class="btn btn-secondary" id="print-this-card" '
            f'data-card-id="{esc(cid)}"{print_venue_attr}>{esc(CTA_PRINT_CARD)}</button>\n        '
            f'<p class="print-spec no-print">{esc(PRINT_SPEC)}</p>\n      </div>'
        )
        more_html = photos_html if photos_below_print else ""
        actions_html = "\n      ".join(x for x in (primary_html, print_html, more_html) if x)
        blurb_html = f'<p class="card-page-blurb">{esc(blurb)}</p>' if blurb else ""
        card_seo = CARD_SEO.get(cid) or {}
        _approved = page_copy(f"/field-pack/cards/{cid}/")
        if kind in ("animal", "sea_life"):
            _levels = sum(1 for lv in ("easy", "hard", "zoologist") if study_deck_for_level(cid, lv))
            card_seo = animal_card_seo(name, blurb, quiz_levels=_levels)
            _approved = {}
        from seo_page_copy import CARD_TITLES as _CARD_TITLES
        title = _approved.get("title") or card_seo.get("title") or _CARD_TITLES.get(cid) or f"{name} — KidZooKit"
        desc = _approved.get("description") or card_seo.get("description") or (
            (blurb + " " if blurb else "") + f"{name} card: photo and talk prompts."
        )
        url = f"{SITE}/field-pack/cards/{cid}/"
        # Social preview: each card's own animal photo (not the Dallas mission sample).
        if photo:
            photo_path = photo.split("?")[0]
            if photo_path.startswith("http"):
                og_img = photo_path
            elif photo_path.startswith("/"):
                og_img = f"{SITE}{photo_path}"
            else:
                og_img = OG_SHARE_IMAGE
        else:
            og_img = OG_SHARE_IMAGE
            print(f"  WARN card missing photo for og:image: {cid}")
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="{VIEWPORT}" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta name="robots" content="index,follow" />
  <link rel="icon" href="/favicon.ico?v=1" sizes="48x48" />
  <link rel="icon" type="image/png" href="/pwa/favicon-96-v1.png" sizes="96x96" />
  <link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  <meta property="og:image" content="{esc(og_img)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:image" content="{esc(og_img)}" />
  <link rel="stylesheet" href="/shell/shell.css?v={SHELL_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/styles.css?v={STYLES_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/landing.css?v={LANDING_CSS_VER}" />
  <link rel="stylesheet" href="/field-pack/css/seo-venue.css?v={CARD_SEO_CSS_VER}" />{study_css_link}{card_sources.head_link(cid)}
</head>
<body class="landing-body card-page-body">
  <div class="app">
    <header class="oneless-shell no-print" data-product="bdo">
      <a class="shell-product" href="{HOME_HREF}">KidZooKit <small>{CARD_HEADER_TAGLINE}</small></a>
{nav_more_menu_html(current="cards")}
    </header>
    <main class="card-page">
      <p class="card-page-crumbs"><a href="{HOME_HREF}">KidZooKit</a> · <a href="/field-pack/cards/">Cards</a><span class="card-back-to-place" hidden> · <a href="#"></a></span></p>
      {img_html}
      <h1>{esc(emoji)} {esc(page_copy(f"/field-pack/cards/{cid}/").get("h1") or name)}</h1>
      {seo_intro_html(f"/field-pack/cards/{cid}/", "card-page-blurb seo-intro")}
      {venue_chrome}
      {blurb_html}
      {hero_links}
      {next_html}
      <div class="card-page-actions">
      {actions_html}
      </div>
      {talk_html}
      {card_sources.render_html(cid)}
      {try_next_html}
      {park_rail_html}
    </main>
  </div>
  <div id="print-sheet" class="print-sheet" aria-hidden="true"></div>
  <div id="treasure-sheet" class="print-sheet treasure-sheet" aria-hidden="true"></div>
  {study_json_tag}  <script src="/shell/shell.js?v={SHELL_JS_VER}"></script>
  <script src="/field-pack/js/fp-analytics.js?v={FP_ANALYTICS_JS_VER}"></script>
  <script src="/field-pack/js/catalog.js?v={CATALOG_JS_VER}"></script>
  <script src="/field-pack/js/print-kit.js?v={PRINT_KIT_JS_VER}"></script>
{study_scripts}{card_sources.script_tag(cid)}  <script>
    (function () {{
      var KIT_SITES = {kit_sites_js};
      var KIT_NAMES = {kit_names_js};
      var from = new URLSearchParams(window.location.search).get("from") || new URLSearchParams((window.location.hash || "").slice(1)).get("from");
      if (!from || !KIT_SITES[from]) {{
        try {{
          var refPath = new URL(document.referrer || "", window.location.href).pathname || "";
          var m = refPath.match(/^\\/field-pack\\/([a-z0-9-]+)\\/?/);
          if (m && KIT_SITES[m[1]]) from = m[1];
        }} catch (e) {{}}
      }}
      var backWrap = document.querySelector(".card-back-to-place");
      if (backWrap && from && KIT_NAMES[from]) {{
        var backA = backWrap.querySelector("a");
        if (backA) {{
          backA.setAttribute("href", "/field-pack/" + encodeURIComponent(from) + "/");
          backA.textContent = "Back to " + KIT_NAMES[from];
          backWrap.removeAttribute("hidden");
        }}
      }}
      document.querySelectorAll(".card-page-next[data-next-from]").forEach(function (nextEl) {{
        if (from === nextEl.getAttribute("data-next-from")) nextEl.removeAttribute("hidden");
      }});
      var more = document.querySelector("a.card-learn-more");
      if (more && from && KIT_SITES[from]) {{
        more.href = KIT_SITES[from];
        if (KIT_NAMES[from]) more.textContent = KIT_NAMES[from];
        more.removeAttribute("hidden");
      }}
      
      var quizPeer = document.querySelector("a.card-quiz-peer");
      if (quizPeer && from && KIT_SITES[from]) {{
        quizPeer.removeAttribute("hidden");
      }}

      document.querySelectorAll("a.card-watch-live").forEach(function (a) {{
        if (!from || !KIT_SITES[from]) return;
        try {{
          var u = new URL(a.href, window.location.origin);
          u.searchParams.set("return", from);
          a.setAttribute("href", u.pathname + u.search + u.hash);
        }} catch (e) {{}}
      }});
      document.querySelectorAll("button.card-page-photo-zoom").forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          var src = btn.getAttribute("data-photo-src") || "";
          var img = btn.querySelector("img");
          var alt = (img && img.getAttribute("alt")) || "";
          if (!src) return;
          var dlg = document.createElement("dialog");
          dlg.className = "card-photo-lightbox";
          dlg.setAttribute("aria-label", "Larger photo");
          var big = document.createElement("img");
          big.src = src;
          big.alt = alt;
          var close = document.createElement("form");
          close.method = "dialog";
          var closeBtn = document.createElement("button");
          closeBtn.type = "submit";
          closeBtn.className = "btn btn-secondary";
          closeBtn.textContent = "Close";
          close.appendChild(closeBtn);
          dlg.appendChild(big);
          dlg.appendChild(close);
          document.body.appendChild(dlg);
          if (typeof dlg.showModal === "function") dlg.showModal();
          else dlg.setAttribute("open", "");
          dlg.addEventListener("close", function () {{ dlg.remove(); }});
        }});
      }});
      if (typeof FPTrack === "function") FPTrack("card_page_viewed", {{ card_id: "{esc(cid)}" }});
      var btn = document.getElementById("print-this-card");
      if (btn) btn.addEventListener("click", function () {{
        var id = btn.getAttribute("data-card-id") || "";
        var vid = btn.getAttribute("data-venue") || "";
        if (!vid && from && KIT_SITES[from]) vid = from;
        if (typeof FPTrack === "function") FPTrack("card_opened", {{ card_id: id, source: "card_page_print" }});
        if (window.FPPrint && FPPrint.printQaForItem) FPPrint.printQaForItem(id, vid || null);
      }});
      document.querySelectorAll(".card-talk-pack .choice:not(.study-choice)").forEach(function (choice) {{
        choice.addEventListener("click", function () {{
          var group = choice.parentElement;
          var multi = group && group.getAttribute("data-multi") === "1";
          var on = choice.getAttribute("aria-pressed") === "true";
          if (!multi && group) {{
            group.querySelectorAll(".choice").forEach(function (b) {{
              b.setAttribute("aria-pressed", "false");
            }});
          }}
          choice.setAttribute("aria-pressed", on && multi ? "false" : (on ? "false" : "true"));
        }});
      }});
    }})();
  </script>
</body>
</html>
"""
        dest = FIELD / "cards" / cid
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "index.html").write_text(html, encoding="utf-8")
        urls.append(f"/field-pack/cards/{cid}/")
    return urls



def _all_places_list_html(by_type: dict[str, list[dict]], n_places: int) -> str:
    """Closed directory of every place — links live in the raw HTML for crawlers."""
    sections: list[str] = []
    for meta in _TYPE_DIR_META:
        kind = meta["kind"]
        items = sorted(
            by_type.get(kind) or [],
            key=lambda x: ((x.get("name") or "").lower(), (x.get("id") or "")),
        )
        if not items:
            continue
        lis = "\n            ".join(
            f'<li><a href="/field-pack/{esc(v["id"])}/">{esc(v.get("name") or v["id"])}</a></li>'
            for v in items
        )
        sections.append(
            f'<section class="all-places-group" data-place-kind="{esc(kind)}">\n'
            f'            <h3 class="all-places-group-title">{esc(meta["label"])} '
            f'<span class="all-places-count">{len(items)}</span></h3>\n'
            f'            <ul class="all-places-ul">\n            {lis}\n            </ul>\n'
            f"          </section>"
        )
    body = "\n          ".join(sections)
    return (
        f'<details class="all-places-dir" id="all-places-dir">\n'
        f'            <summary class="all-places-sum">All {n_places} places</summary>\n'
        f'            <nav class="all-places-nav" aria-label="All places">\n'
        f"          {body}\n            </nav>\n"
        f"          </details>"
    )


def patch_landing_directory(venues: list[dict]) -> None:
    """T5: thin cards teaser + compact places. Full animal list is /field-pack/cards/ only."""
    index = FIELD / "index.html"
    html = index.read_text(encoding="utf-8")
    venues_by_id = {v["id"]: v for v in venues}

    by_type: dict[str, list[dict]] = {m["kind"]: [] for m in _TYPE_DIR_META}
    for v in venues:
        if v.get("id") in NOINDEX_PLACE_SLUGS:  # follow-up 2026-11-16: live, not listed
            continue
        kind = venue_type_kind(v)
        if kind in by_type:
            by_type[kind].append(v)

    cards: list[dict] = []
    try:
        cards = load_print_cards()
    except Exception as e:
        print(f"  WARN: load_print_cards failed: {e}")
    all_cards: list[dict] = []
    try:
        all_cards = load_all_catalog_cards()
    except Exception:
        all_cards = cards

    for c in cards:
        c.setdefault("blurb", "")
        c["group"] = _card_group_key(c)
    for c in all_cards:
        c.setdefault("blurb", "")
        c["group"] = _card_group_key(c)

    pool = _landing_primary_cards(all_cards if all_cards else cards)
    featured = _landing_teaser_cards(pool)
    # Same number parents see on the Cards hub (all published pages).
    n_cards = len(published_card_ids())

    tile_lis = []
    for c in featured:
        g = c.get("group") or "wildlife"
        cid = c.get("id") or ""
        src = ""
        if (FIELD / "photos" / f"{cid}.jpg").is_file():
            src = f"/field-pack/photos/{cid}.jpg?v=img2"
        elif (c.get("photo") or "").startswith("photos/"):
            src = "/field-pack/" + str(c["photo"]).split("?")[0]
        if src:
            media = (
                f'<span class="cat-card-media">'
                f'<img class="cat-card-thumb" src="{esc(src)}" alt="" width="320" height="240" loading="lazy" decoding="async" />'
                f"</span>"
            )
        else:
            media = (
                f'<span class="cat-card-media cat-card-media-emoji">'
                f'<span class="cat-card-emoji" aria-hidden="true">{esc(c.get("emoji") or "🎴")}</span>'
                f"</span>"
            )
        tile_lis.append(
            f'<li class="cat-card-tile" data-card-group="{esc(g)}" data-card-id="{esc(cid)}"'
            f' data-featured-all="1">'
            f'<a class="cat-card-tile-link" href="{_card_href(c)}" data-card-id="{esc(cid)}">'
            f"{media}"
            f'<span class="cat-card-name">{esc(c.get("name") or cid)}</span>'
            f"</a></li>"
        )
    tiles_ul = (
        '<ul class="cat-card-grid" id="cat-card-grid">\n            '
        + "\n            ".join(tile_lis)
        + "\n          </ul>"
    )

    hub_meta = [
        ("zoo", "Zoos", "🦁", "/field-pack/zoos/"),
        ("aquarium", "Aquariums", "🦈", "/field-pack/aquariums/"),
        ("museum", "Museums", "🦕", "/field-pack/museums/"),
        ("park", "Parks", "🏞️", "/field-pack/national-parks/"),
    ]
    hub_cards = []
    for kind, label, emoji, href in hub_meta:
        n = len(by_type.get(kind) or [])
        hub_cards.append(
            f'<a class="cat-place-hub" href="{href}" data-place-kind="{esc(kind)}">'
            f'<span class="cat-place-emoji" aria-hidden="true">{emoji}</span>'
            f'<span class="cat-place-label">{esc(label)}</span>'
            f'<span class="cat-place-count">{n}</span>'
            f"</a>"
        )
    hubs_html = (
        '<div class="cat-place-hubs" id="cat-place-hubs">\n          '
        + "\n          ".join(hub_cards)
        + "\n        </div>"
    )

    pop_chips = []
    for pid in POPULAR_VENUE_IDS:
        v = venues_by_id.get(pid)
        if not v:
            continue
        name = v.get("shortName") or v.get("name") or pid
        emoji = v.get("emoji") or "📍"
        pop_chips.append(
            f'<a class="cat-popular-chip" href="/field-pack/{esc(pid)}/" data-venue-slug="{esc(pid)}">'
            f"{esc(emoji)} {esc(name)}</a>"
        )
    popular_html = (
        '<div class="cat-popular" id="cat-popular">'
        '<p class="cat-popular-label">Popular</p>'
        '<div class="cat-popular-chips">'
        + "".join(pop_chips)
        + "</div></div>"
    )

    n_places = sum(len(x) for x in by_type.values())
    all_places_html = _all_places_list_html(by_type, n_places)

    places_inner = (
        f'<div class="cat-places-compact" id="cat-places-compact">\n'
        f"            {hubs_html}\n"
        f"            {popular_html}\n"
        f"            {all_places_html}\n"
        f"          </div>"
    )
    cards_inner = (
        f'<div class="cat-cards-showcase" id="cat-cards-showcase">\n'
        f"            {tiles_ul}\n"
        f'<p class="cat-cards-all"><a href="/field-pack/cards/" id="cat-all-cards-link">All {n_cards} cards →</a></p>\n'
        f"          </div>"
    )

    cards_block = (
        f'<div id="seo-venue-directory" class="seo-dir-body seo-dir-body-compact seo-dir-cards-only" '
        f'data-place-count-build="{n_places}" data-card-count-build="{n_cards}">\n'
        f"          {cards_inner}\n"
        f"        </div>"
    )

    places_pat = re.compile(
        r"(<!-- SEO:PLACES-BODY:START -->)([\s\S]*?)(<!-- SEO:PLACES-BODY:END -->)",
        re.M,
    )
    cards_pat = re.compile(
        r"(<!-- SEO:CARDS-BODY:START -->)([\s\S]*?)(<!-- SEO:CARDS-BODY:END -->)",
        re.M,
    )
    dir_pat = re.compile(
        r"(<!-- SEO:DIR-BODY:START -->)([\s\S]*?)(<!-- SEO:DIR-BODY:END -->)",
        re.M,
    )

    if places_pat.search(html):
        html = places_pat.sub(rf"\1\n          {places_inner}\n          \3", html)
    if cards_pat.search(html):
        html = cards_pat.sub(rf"\1\n        {cards_block}\n        \3", html)
    elif dir_pat.search(html):
        # legacy single block
        legacy = (
            f'<div id="seo-venue-directory" class="seo-dir-body seo-dir-body-compact" '
            f'data-place-count-build="{n_places}" data-card-count-build="{n_cards}">\n'
            f"          {cards_inner}\n"
            f"          {places_inner}\n"
            f"        </div>"
        )
        html = dir_pat.sub(rf"\1\n        {legacy}\n        \3", html)
    else:
        print("  WARN: landing directory marker not found")
        return

    html = re.sub(
        r'(<section class="seo-directory"[^>]*>\s*)<h2 id="dir-heading">[^<]*</h2>\s*<p id="dir-blurb">[\s\S]*?</p>',
        r"\1",
        html,
        count=1,
    )

    html = re.sub(
        r"<span data-place-count>\d+</span>",
        f"<span data-place-count>{n_places}</span>",
        html,
        count=1,
    )
    html = re.sub(
        r"<noscript><p class=\"map-count-quiet\">\d+ places worldwide</p></noscript>",
        f'<noscript><p class="map-count-quiet">{n_places} places worldwide</p></noscript>',
        html,
        count=1,
    )
    html = ensure_aotd_on_landing(html)

    if 'href="/field-pack/cards/"' not in html:
        html = html.replace(
            f'<a href="/field-pack/" aria-current="page" role="menuitem">{NAV_PLACES_LABEL}</a>\n            <a href="{NAV_ABOUT_HREF}"',
            f'<a href="{HOME_HREF}" role="menuitem">{NAV_START_LABEL}</a>\n            <a href="/field-pack/cards/" role="menuitem">{NAV_CARDS_LABEL}</a>\n            <a href="/field-pack/virtual-field-trip/" role="menuitem">{NAV_WATCH_LABEL}</a>\n            <a href="/field-pack/" aria-current="page" role="menuitem">{NAV_PLACES_LABEL}</a>\n            <a href="{NAV_PRINTABLES_HREF}" role="menuitem">{NAV_PRINTABLES_LABEL}</a>\n            <a href="{NAV_ABOUT_HREF}"',
            1,
        )

    index.write_text(html, encoding="utf-8")
    counts = {m["kind"]: len(by_type[m["kind"]]) for m in _TYPE_DIR_META}
    print(
        f"  patched landing compact catalog places={counts} "
        f"featured_cards={len(featured)} total_cards={n_cards} popular={len(pop_chips)}"
    )


def patch_places_data_hrefs(venues: list[dict]) -> None:
    """Point places-data href to indexable /field-pack/<id>/ URLs."""
    path = PLACES_JS
    text = path.read_text(encoding="utf-8")
    for v in venues:
        # href: "places/dallas-zoo.html" → href: "/field-pack/dallas-zoo/"
        text = re.sub(
            rf'(id:\s*"{re.escape(v["id"])}"[\s\S]*?href:\s*)"(?:places/)?{re.escape(v["id"])}\.html"',
            rf'\1"/field-pack/{v["id"]}/"',
            text,
            count=1,
        )
    path.write_text(text, encoding="utf-8")
    print("  patched places-data.js hrefs → /field-pack/<id>/")


NEWSLETTER_JS_HREF = "/field-pack/js/newsletter-v1.js?v=8"
WINTER_PACK_JS_HREF = "/field-pack/js/winter-pack-notify-v2.js?v=3"
# 24 scav pages stay byte-identical for live_check; this set includes the Nov 23 batch.
WINTER_PACK_SKIP_SLUGS = TEST_SLUGS | COMPARISON_SLUGS


def winter_pack_script_tag(slug: str = "") -> str:
    """Demand-signal script. Omitted on the 24 scav pages (and so the Nov 23 batch)."""
    if slug in WINTER_PACK_SKIP_SLUGS:
        return ""
    return f'  <script src="{WINTER_PACK_JS_HREF}"></script>\n'


def add_winter_pack_script(html: str, slug: str = "") -> str:
    """Idempotent: add the script before </body> when this page may show the card."""
    if slug in WINTER_PACK_SKIP_SLUGS:
        return html
    if "winter-pack-notify-v2.js" in html:
        return html
    tag = winter_pack_script_tag(slug)
    if not tag:
        return html
    if "</body>" in html:
        return html.replace("</body>", tag + "</body>", 1)
    return html


NEWSLETTER_CSS_HREF = "/field-pack/css/newsletter-v1.css?v=6"
NEWSLETTER_NOTICE = (
    "Your email is used only to send this weekly email. "
    "Unsubscribe any time."
)
PRINTABLE_NEWSLETTER_SLUGS = ("scavenger-hunt", "animal-bingo", "zoo-day-journal", "teacher-handout")
# Round 2 (2026-11-20): the weekly email on the print path of every place page.
PLACE_PRINT_HEADING = "Printing your hunt? Get a new animal each week."


def newsletter_parent_form(placement: str) -> str:
    """Grown-up signup. printables_hub on /printables/, printable_sheet on a sheet page,
    place_print on a place page (hidden until the hunt goes to print; newsletter-v1.js shows it)."""
    heading = "For grown-ups"
    extra_class = "kz-nl--parent"
    extra_attr = ""
    submit_label = "Send me the weekly email"
    dismiss_label = "No thanks"
    dismiss_attr = ""
    if placement == "printables_hub":
        suffix = "printables"
    elif placement == "printable_sheet":
        suffix = "sheet"
    elif placement == "place_print":
        suffix = "print"
        heading = PLACE_PRINT_HEADING
        extra_class = "kz-nl--print"
        extra_attr = ' hidden data-reveal="print"'
        submit_label = "Email me"
        dismiss_label = "&times;"
        dismiss_attr = ' aria-label="No thanks"'
    else:
        raise ValueError(placement)
    return (
        f'<form class="kz-nl {extra_class} no-print" action="/api/newsletter" method="post" '
        f'data-placement="{placement}"{extra_attr} novalidate aria-labelledby="kz-nl-h-{suffix}">\n'
        f'  <h2 class="kz-nl-h" id="kz-nl-h-{suffix}">{heading}</h2>\n'
        f'  <p class="kz-nl-sub">One animal card, a short quiz, and a printable, once a week.</p>\n'
        f'  <div class="kz-nl-fields">\n'
        f'    <div class="kz-nl-field">\n'
        f'      <label for="kz-nl-email-{suffix}">Your email</label>\n'
        f'      <input id="kz-nl-email-{suffix}" name="email_address" type="email" autocomplete="email" inputmode="email" required placeholder="you@example.com" aria-describedby="kz-nl-privacy-{suffix} kz-nl-msg-{suffix}">\n'
        f'      <p class="kz-nl-privacy" id="kz-nl-privacy-{suffix}">{NEWSLETTER_NOTICE} '
        f'<a href="/privacy/">Privacy</a> '
        f'<a class="kz-nl-sample" href="/newsletter/sample/">See a sample email</a></p>\n'
        f"    </div>\n"
        f'    <div class="kz-nl-actions">\n'
        f'      <button class="kz-nl-submit" type="submit">{submit_label}</button>\n'
        f'      <button class="kz-nl-dismiss" type="button"{dismiss_attr}>{dismiss_label}</button>\n'
        f"    </div>\n"
        f"  </div>\n"
        f'  <div class="kz-nl-hp" aria-hidden="true"><label for="kz-nl-website-{suffix}">Website</label>\n'
        f'    <input id="kz-nl-website-{suffix}" name="website" type="text" tabindex="-1" autocomplete="off"></div>\n'
        f'  <input type="hidden" name="placement" value="{placement}">\n'
        f'  <p class="kz-nl-msg" id="kz-nl-msg-{suffix}" role="status" aria-live="polite"></p>\n'
        f"</form>"
    )


_NEWSLETTER_ASSET_RE = {
    "css": re.compile(r'href="/field-pack/css/newsletter-v1\.css\?v=\d+"'),
    "js": re.compile(r'src="/field-pack/js/newsletter-v1\.js\?v=\d+"'),
}


def _ensure_newsletter_asset(html: str, kind: str, href: str) -> str:
    pattern = _NEWSLETTER_ASSET_RE[kind]
    attr = "href" if kind == "css" else "src"
    if pattern.search(html):
        return pattern.sub(f'{attr}="{href}"', html, count=1)
    if kind == "css":
        tag = f'  <link rel="stylesheet" href="{href}" />\n'
        return html.replace("</head>", tag + "</head>", 1)
    tag = f'  <script defer src="{href}"></script>\n'
    needle = '<script src="/shell/shell.js'
    start = html.find(needle)
    if start == -1:
        return html.replace("</body>", tag + "</body>", 1)
    end = html.find("</script>", start)
    if end == -1:
        return html.replace("</body>", tag + "</body>", 1)
    end += len("</script>")
    if html[end : end + 1] == "\n":
        end += 1
    return html[:end] + tag + html[end:]


def _ensure_sample_link(html: str) -> str:
    """Keep the sample link immediately after the Privacy link on an existing box."""
    if 'href="/newsletter/sample/"' in html:
        return html
    needle = '<a href="/privacy/">Privacy</a>'
    if needle not in html:
        raise SystemExit("newsletter privacy link missing")
    return html.replace(
        needle,
        needle + ' <a class="kz-nl-sample" href="/newsletter/sample/">See a sample email</a>',
        1,
    )


def _insert_newsletter_form(html: str, placement: str) -> str:
    if 'class="kz-nl' in html:
        return html
    marker = 'aria-labelledby="tips-h"' if placement == "printables_hub" else 'id="before-you-print"'
    start = html.find(marker)
    if start == -1:
        raise SystemExit(f"newsletter anchor missing for {placement}")
    end = html.find("</section>", start)
    if end == -1:
        raise SystemExit(f"newsletter section end missing for {placement}")
    end += len("</section>")
    block = "\n".join(
        ("      " + line) if line else line for line in newsletter_parent_form(placement).split("\n")
    )
    return html[:end] + "\n" + block + html[end:]


def write_printable_newsletter() -> None:
    """Put the grown-up email box on the printables hub and the three sheet pages.

    Printables HTML is hand-maintained (this generator does not rebuild those
    pages). A full run still inserts the box when it is missing, and never
    puts it on card pages or the cards hub.
    """
    if re.search(r"(?i)\bfree\b", NEWSLETTER_NOTICE):
        raise SystemExit("newsletter copy must not say Free")
    root = STATIC / "printables"
    pages = [(root / "index.html", "printables_hub")]
    for slug in PRINTABLE_NEWSLETTER_SLUGS:
        pages.append((root / slug / "index.html", "printable_sheet"))
    for path, placement in pages:
        html = path.read_text(encoding="utf-8")
        html = _ensure_newsletter_asset(html, "css", NEWSLETTER_CSS_HREF)
        html = _ensure_newsletter_asset(html, "js", NEWSLETTER_JS_HREF)
        html = _insert_newsletter_form(html, placement)
        html = _ensure_sample_link(html)
        path.write_text(html, encoding="utf-8")


def place_print_newsletter_html() -> str:
    """The place_print box, indented for a venue page (goes right after the sticky print bar)."""
    return "\n".join(("  " + line) if line else line for line in newsletter_parent_form("place_print").split("\n"))


_PLACE_PRINT_FORM_RE = re.compile(r'<form class="kz-nl kz-nl--print no-print".*?</form>', re.S)
_MISSION_UI_TAG_RE = re.compile(r'<script src="/field-pack/js/mission/mission-ui\.js\?v=[0-9a-z-]+"></script>')


def add_place_print_newsletter(html: str) -> str:
    """Targeted patch for a committed venue page: CSS link, script, and the hidden box. Idempotent."""
    if 'data-placement="place_print"' in html:
        # Already patched: converge the box and asset versions on the current template.
        html = _PLACE_PRINT_FORM_RE.sub(lambda _m: place_print_newsletter_html().strip("\n").lstrip(" "), html, count=1)
        html = _ensure_newsletter_asset(html, "css", NEWSLETTER_CSS_HREF)
        return _ensure_newsletter_asset(html, "js", NEWSLETTER_JS_HREF)
    if not _MISSION_UI_TAG_RE.search(html):
        return html
    css = f'  <link rel="stylesheet" href="{NEWSLETTER_CSS_HREF}" />\n'
    m = re.search(r'  <link rel="stylesheet" href="/field-pack/css/mission\.css\?v=\d+" />\n', html)
    if not m or "newsletter-v1.css" in html:
        raise SystemExit("venue page head not as expected")
    html = html[: m.end()] + css + html[m.end():]
    start = html.find('<div class="seo-hunt-sticky no-print" id="seo-hunt-sticky"')
    end = html.find("\n  </div>", start)
    if start == -1 or end == -1:
        raise SystemExit("sticky print bar missing")
    end += len("\n  </div>")
    html = html[:end] + "\n" + place_print_newsletter_html() + html[end:]
    return _ensure_newsletter_asset(html, "js", NEWSLETTER_JS_HREF)


def write_place_print_newsletter() -> int:
    """``--place-print-newsletter``: patch every committed venue page without regenerating it."""
    n = 0
    for path in sorted((STATIC / "field-pack").glob("*/index.html")):
        html = path.read_text(encoding="utf-8")
        new = add_place_print_newsletter(html)
        if new != html:
            path.write_text(new, encoding="utf-8")
            n += 1
    print(f"  place_print newsletter box added to {n} venue pages")
    return 0


def _csv_flag(args: list[str], flag: str) -> set[str]:
    out: set[str] = set()
    i = 0
    while i < len(args):
        if args[i] == flag and i + 1 < len(args):
            out.update(x.strip() for x in args[i + 1].split(",") if x.strip())
            i += 2
            continue
        if args[i].startswith(flag + "="):
            out.update(x.strip() for x in args[i].split("=", 1)[1].split(",") if x.strip())
        i += 1
    return out


def main() -> int:
    if "--place-print-newsletter" in sys.argv[1:]:
        return write_place_print_newsletter()
    if "--map-webp" in sys.argv[1:]:
        return write_map_webp()
    if "--place-photos" in sys.argv[1:]:
        return apply_listed_place_photos()
    only_venues = _csv_flag(sys.argv[1:], "--only")
    only_cards = _csv_flag(sys.argv[1:], "--cards")
    cards_only = "--cards-only" in sys.argv[1:]
    sitemap_only = "--sitemap-only" in sys.argv[1:]
    targeted = bool(only_venues or only_cards or cards_only)
    print("Loading venues…")
    venues = load_venues()
    venues.sort(key=lambda v: (v.get("state") or "", v.get("city") or "", v["name"]))
    print(f"  {len(venues)} venues")
    if sitemap_only:
        write_sitemap(venues, extra_urls=collect_sitemap_extra_urls())
        print("  sitemap → static/sitemap.xml (sitemap-only; pages unchanged)")
        return 0

    css_path = FIELD / "css" / "seo-venue.css"
    # Prefer hand-maintained css (visual-first enhancements); seed once if missing
    if not css_path.is_file() or css_path.stat().st_size < 500:
        css_path.write_text(SEO_CSS, encoding="utf-8")
        print(f"  seeded {css_path.relative_to(REPO)}")
    else:
        print(f"  kept {css_path.relative_to(REPO)} (not overwritten)")

    # Validate mission venue data when present
    try:
        from validate_venue_data import main as validate_main
        import sys as _sys
        _rc = validate_main()
        if _rc != 0:
            print("  WARN: venue data validation reported issues")
    except Exception as ex:
        print(f"  WARN: validator skip ({ex})")

    urls = []
    for v in venues:
        if cards_only and not only_venues:
            break
        if only_venues and v["id"] not in only_venues:
            continue
        if targeted and only_cards and not only_venues:
            break
        out_dir = FIELD / v["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        mission_v = load_mission_venue(v["id"])
        if mission_v:
            try:
                html = render_mission_venue_page(v, mission_v)
                print(f"  mission page {v['id']}")
            except Exception as ex:
                print(f"  WARN mission page failed {v['id']}: {ex}; using legacy")
                html = render_venue_page(v)
        else:
            html = render_venue_page(v)
        html = with_field_trip_block(v["id"], html)
        html = apply_place_robots(v["id"], html)
        html = apply_place_notice(v["id"], html)
        html = apply_cam_honesty(v["id"], html)
        html = apply_contact_guard(v["id"], html)
        (out_dir / "index.html").write_text(html, encoding="utf-8")
        urls.append(f"/field-pack/{v['id']}/")
        text = re.sub(r"<[^>]+>", " ", html)
        words = len(re.findall(r"\w+", text))
        if words < 120:
            print(f"  WARN thin page {v['id']}: ~{words} words")

    if targeted:
        if cards_only and not only_venues and not only_cards:
            cards_urls = write_cards_hub(venues)
            if isinstance(cards_urls, str):
                cards_urls = [cards_urls]
            print(f"  wrote {len(cards_urls)} card URLs (cards-only; skipped venue pages)")
            return 0
        if only_cards:
            try:
                cards = load_all_catalog_cards()
            except Exception:
                cards = load_print_cards()
            venues_by_id = {v["id"]: v for v in venues}
            written = write_card_pages(cards, venues_by_id, only_ids=only_cards)
            print(f"  wrote {len(written)} targeted card pages")
        print(f"  wrote {len(urls)} venue pages (targeted; skipped landing/sitemap/hubs)")
        return 0

    patch_landing_directory(venues)
    patch_places_data_hrefs(venues)
    type_urls = write_type_landings(venues)
    write_cards_hub(venues)
    write_sitemap(venues, extra_urls=collect_sitemap_extra_urls())
    write_robots()
    manifest = {
        "generated": TODAY,
        # Follow-up 2026-11-16: noindex places are live but not listed for Search Console.
        "count": len([u for u in urls if u.strip("/").split("/")[-1] not in NOINDEX_PLACE_SLUGS]),
        "urls": [f"{SITE}{u}" for u in urls if u.strip("/").split("/")[-1] not in NOINDEX_PLACE_SLUGS],
        "type_landings": [f"{SITE}{u}" for u in type_urls],
        "landing": f"{SITE}/field-pack/",
    }
    (FIELD / "seo-venues.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # human-readable URL list for Search Console
    (FIELD / "SEO_URLS.txt").write_text(
        "\n".join([manifest["landing"]] + manifest["type_landings"] + manifest["urls"]) + "\n",
        encoding="utf-8",
    )
    print(f"  wrote {len(urls)} venue pages")
    print(f"  wrote {len(type_urls)} type landings")
    print(f"  sitemap → static/sitemap.xml")
    print(f"  robots  → static/robots.txt")
    print(f"  URL list → static/field-pack/SEO_URLS.txt")
    write_printable_newsletter()
    # 2026-10-29: versioned WebP <picture> pass (new files only, JPEG/PNG fallback kept).
    import webp_picture  # noqa: E402

    webp_picture.main([])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as e:
        print(e.stderr or e.stdout, file=sys.stderr)
        raise SystemExit(1)
