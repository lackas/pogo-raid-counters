"""Silhouette guessing game: a picture, you name it, the page tells you.

A party game, not a tool. It reuses what the PvP side already keeps around --
the species dump for names and types, the mirrored icons for pictures -- so it
adds no data source and no refresh job of its own.

The pool is *not* limited to mirrored icons. An unmirrored entry keeps its
remote PokeMiners URL (see `availableraids.mirror_icons`), so the game can
offer the full species list from day one and simply gets faster as the nightly
budget fills the mirror.
"""

import re

GUESS_ROUTE = "/guess"

# Forms that are unfair or duplicated in a naming game:
#   * MEGA / GIGANTAMAX  -- the name is the base name with a prefix, and the
#     icon is often literally the base icon, so two deck entries would show the
#     same picture with two "correct" answers.
#   * COSTUME / HAT / seasonal -- a party hat does not change who it is.
#   * SHADOW / PURIFIED -- same artwork, same name, plus a suffix.
# Regional forms are deliberately *kept*: Alolan Diglett and Hisuian Arcanine
# have their own names and their own artwork, and they are exactly the entries
# that separate someone who really knows the dex from someone who knows Gen 1.
EXCLUDED_FORMS = re.compile(
    r"MEGA|GIGANTAMAX|COPY|COSTUME|SHADOW|PURIFIED|HOLIDAY|HAT|FLOWER"
    r"|ANNIV|PARTY|FALL|WINTER|SPRING|SUMMER|_20\d\d",
    re.IGNORECASE,
)

# Matched against the icon's form token as well as the dump id, because the
# two disagree: the hat Pikachu is `PIKACHU_FLYING_5TH_ANNIV` in the dump and
# `pm25.fHAT.icon.png` in the mirror, so an id-only rule lets costumes through
# and an ever-growing list of id spellings is exactly the naming-convention
# guesswork the icon listing exists to avoid. The token is the authoritative
# place PokeMiners records the form.
_FORM_FROM_ICON = re.compile(r"\.f([A-Za-z0-9_]+)\.")


def form_token(image):
    """The form suffix of an icon filename, or '' for a plain one."""
    match = _FORM_FROM_ICON.search(image or "")
    return match.group(1) if match else ""

# Dex ranges per generation. Only used to label and to filter, so the upper
# bound of the last one is generous on purpose: a species the dump knows but
# this table does not must still land somewhere rather than vanish.
GENERATIONS = (
    (1, "I", 1, 151),
    (2, "II", 152, 251),
    (3, "III", 252, 386),
    (4, "IV", 387, 493),
    (5, "V", 494, 649),
    (6, "VI", 650, 721),
    (7, "VII", 722, 809),
    (8, "VIII", 810, 905),
    (9, "IX", 906, 9999),
)

_DEX_FROM_ICON = re.compile(r"pm(\d+)")


def dex_of(entry):
    """Pokedex number for an entry, read off its icon filename.

    The dump carries `pokemonNum` only for some entries, but every icon that
    PokeMiners serves is named `pm<dex>...`, and an entry without an icon never
    reaches the pool anyway.
    """
    match = _DEX_FROM_ICON.search(entry.get("image") or "")
    return int(match.group(1)) if match else 0


def generation_of(dex):
    for number, _label, low, high in GENERATIONS:
        if low <= dex <= high:
            return number
    return GENERATIONS[-1][0]


def build_pool(index):
    """Guessable entries from the species index, best entry per picture.

    Deduplicated **by image**, not by name: several dump entries can share one
    icon file (a species and its "(Normal)" variant, for instance), and two
    deck entries showing the same silhouette with different expected answers
    is the one bug a guessing game cannot survive. Where entries collide, the
    shortest name wins, which reliably picks "Deoxys" over "Deoxys (Normal)".
    """
    best = {}
    for entry in index.values():
        image = entry.get("image") or ""
        if not image:
            continue
        if EXCLUDED_FORMS.search(entry.get("id") or ""):
            continue
        if EXCLUDED_FORMS.search(form_token(image)):
            continue
        name_en = entry.get("name") or ""
        raw_de = entry.get("name_de") or ""
        name_de = raw_de or name_en
        if not name_en and not name_de:
            continue
        # Parenthesised variants are dump noise -- "Deoxys (Normal)",
        # "Formeo (Normal)" -- never a creature anyone would name differently.
        #
        # This looks at the GERMAN name only, and that is load-bearing: the
        # English names of the regional forms we deliberately keep are
        # themselves parenthesised ("Rattata (Alolan)"), while German builds
        # them as a prefix ("Alola-Rattfratz"). Testing the English name here
        # would silently drop every Alolan, Galarian, Hisuian and Paldean
        # entry -- exactly the ones that make the game hard. An entry with no
        # German name at all is left to the image dedup below, which prefers
        # the shortest name and so picks "Deoxys" over "Deoxys (Normal)".
        if raw_de and "(" in raw_de:
            continue
        dex = dex_of(entry)
        if not dex:
            continue
        current = best.get(image)
        if current is None or len(name_de) < len(current["name_de"]):
            best[image] = {
                "dex": dex,
                "name": name_en,
                "name_de": name_de,
                "image": image,
                "types": [t for t in (entry.get("types") or []) if t],
            }
    return sorted(best.values(), key=lambda e: (e["dex"], e["name"]))


def pool_payload(index):
    """Compact JSON for the browser: one array per entry, not one object.

    ~1250 entries travel on every first load; keys would roughly double that
    for no gain, and the page knows the column order.
    """
    return {
        # [dex, English name, German name, icon, "type,type"]
        "pokemon": [
            [e["dex"], e["name"], e["name_de"], e["image"], ",".join(e["types"])]
            for e in build_pool(index)
        ],
        "generations": [[n, label, low, high] for n, label, low, high in GENERATIONS],
    }


GUESS_STYLES = """
        .stage { position: relative; max-width: 320px; margin: 0 auto 0.5rem;
                 aspect-ratio: 1 / 1; display: flex; align-items: center;
                 justify-content: center; background: #11131a;
                 border-radius: 1rem; overflow: hidden; }
        .stage img { max-width: 82%; max-height: 82%;
                     /* Silhouette: black, but the alpha channel survives, so
                        what is left is exactly the outline. */
                     filter: brightness(0) saturate(0);
                     transition: filter 0.45s ease; }
        .stage.revealed img { filter: none; }
        .stage .qmark { position: absolute; bottom: -0.5rem; font-size: 4rem;
                        font-weight: 700; color: #ffffff12; line-height: 1;
                        pointer-events: none; }
        .stage.revealed .qmark { display: none; }
        .answer { text-align: center; min-height: 6.5rem; }
        .answer .name { font-size: 1.8rem; font-weight: 700; line-height: 1.15;
                        opacity: 0; transition: opacity 0.35s ease; }
        .answer.revealed .name { opacity: 1; }
        .answer .alt { color: var(--pico-muted-color); font-size: 0.95rem; }
        .answer .hint { color: #b06c00; font-size: 0.95rem; min-height: 1.3em; }
        /* flex: 1 1 0 statt Inhaltsbreite, sonst richtet sich jede Taste nach
           der Laenge ihrer Beschriftung und die beiden Reihen stehen versetzt. */
        .guess-controls { display: flex; gap: 0.5rem; margin-bottom: 0.5rem; }
        .guess-controls button { flex: 1 1 0; margin: 0; padding: 0.6rem 0.4rem;
                                 white-space: nowrap; }
        /* Pico faerbt outline-Tasten ueber --pico-secondary, also reicht es,
           den Token pro Taste zu setzen. */
        .guess-controls button.ok { --pico-secondary: #3f9e55;
                                    --pico-secondary-hover: #4cb864; }
        .guess-controls button.no { --pico-secondary: #c2605a;
                                    --pico-secondary-hover: #d4726b; }
        .scoreline { display: flex; justify-content: center; gap: 1.5rem;
                     border-top: 1px solid var(--pico-muted-border-color);
                     padding-top: 0.75rem; font-variant-numeric: tabular-nums; }
        .scoreline div { text-align: center; }
        .scoreline b { display: block; font-size: 1.3rem; }
        .scoreline small { color: var(--pico-muted-color); font-size: 0.72rem;
                           text-transform: uppercase; letter-spacing: 0.05em; }
        .genbar { display: flex; flex-wrap: wrap; gap: 0.35rem; }
        .genbar button { margin: 0; padding: 0.3rem 0.7rem; font-size: 0.85rem;
                         width: auto; }
        .genbar button[aria-pressed="false"] { filter: grayscale(1) opacity(0.55); }
"""

_TEXT = {
    "de": {
        "title": "Wer ist das?",
        "reveal": "Auflösen",
        "hint": "Tipp",
        "next": "Nächstes",
        "right": "Richtig",
        "wrong": "Daneben",
        "s_right": "richtig",
        "s_wrong": "daneben",
        "s_rate": "Quote",
        "s_streak": "Serie",
        "gens": "Generationen",
        "all": "alle",
        "loading": "lädt …",
        "empty": "Mit dieser Auswahl bleibt nichts übrig.",
        "reshuffled": "Stapel durch — frisch gemischt.",
        "letters": "Buchstaben",
        "starts": "beginnt mit",
        "nodata": "Noch keine Artendaten vorhanden.",
    },
    "en": {
        "title": "Who's that?",
        "reveal": "Reveal",
        "hint": "Hint",
        "next": "Next",
        "right": "Correct",
        "wrong": "Missed",
        "s_right": "correct",
        "s_wrong": "missed",
        "s_rate": "Rate",
        "s_streak": "Streak",
        "gens": "Generations",
        "all": "all",
        "loading": "loading …",
        "empty": "Nothing left with this selection.",
        "reshuffled": "Deck exhausted — reshuffled.",
        "letters": "letters",
        "starts": "starts with",
        "nodata": "No species data yet.",
    },
}


def text(lang):
    return _TEXT.get(lang) or _TEXT["de"]


def render_guess_page(lang="de", has_data=True):
    """Return (body, script) for the game page.

    The pool is fetched from /api/guess/index rather than inlined, for the same
    reason the PvP search box does it: it is the same ~90 KB on every visit and
    the endpoint is cacheable, while the page itself must not be.
    """
    t = text(lang)
    if not has_data:
        return (f'<article><p>{t["nodata"]}</p></article>', "")

    body = f"""
    <article>
      <div class="stage" id="stage">
        <img id="pic" alt="" decoding="async">
        <span class="qmark">?</span>
      </div>
      <div class="answer" id="answer">
        <div class="name" id="name">…</div>
        <div class="alt" id="alt"></div>
        <div id="badges"></div>
        <div class="hint" id="hint"></div>
      </div>
      <div class="guess-controls">
        <button id="revealBtn">{t["reveal"]}</button>
        <button id="hintBtn" class="secondary outline">{t["hint"]}</button>
        <button id="nextBtn" class="contrast outline">{t["next"]}</button>
      </div>
      <div class="guess-controls">
        <button id="okBtn" class="secondary outline ok">{t["right"]}</button>
        <button id="noBtn" class="secondary outline no">{t["wrong"]}</button>
      </div>
      <div class="scoreline">
        <div><b id="sRight">0</b><small>{t["s_right"]}</small></div>
        <div><b id="sWrong">0</b><small>{t["s_wrong"]}</small></div>
        <div><b id="sRate">—</b><small>{t["s_rate"]}</small></div>
        <div><b id="sStreak">0</b><small>{t["s_streak"]}</small></div>
      </div>
    </article>
    <details>
      <summary>{t["gens"]}</summary>
      <div class="genbar" id="genbar"></div>
      <p><small id="poolInfo">{t["loading"]}</small></p>
    </details>
    """

    script = (
        "<script>\n"
        f"const LANG = {lang!r};\n".replace("'", '"')
        + f"const T = {{"
          f'"letters":"{t["letters"]}","starts":"{t["starts"]}",'
          f'"empty":"{t["empty"]}","reshuffled":"{t["reshuffled"]}",'
          f'"reveal":"{t["reveal"]}","all":"{t["all"]}","loading":"{t["loading"]}"'
          f"}};\n"
        + _GUESS_JS
        + "</script>"
    )
    return (body, script)


# Plain script, no build step, like the rest of the site. State lives in one
# object so the whole page redraws from `render()` and nowhere else.
_GUESS_JS = r"""
const $ = (id) => document.getElementById(id);
let POOL = [], GENS = [];
const S = { gens: [], deck: [], pos: 0, revealed: false, hinted: false,
            counted: false, right: 0, wrong: 0, streak: 0 };

const KEY = "guess-v1";
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* ignore */ }
}
function load() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) || "null");
    if (s && Array.isArray(s.deck)) Object.assign(S, s);
  } catch (e) { /* ignore */ }
}

const genOf = (dex) => {
  const g = GENS.find((x) => dex >= x[2] && dex <= x[3]);
  return g ? g[0] : 0;
};
const genLabel = (dex) => {
  const g = GENS.find((x) => dex >= x[2] && dex <= x[3]);
  return g ? g[1] : "?";
};

function shuffle(a) {
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
const pool = () => POOL.filter((p) => S.gens.includes(genOf(p[0])));
function buildDeck() {
  S.deck = shuffle(pool().map((p) => p[3]));
  S.pos = 0;
}
const current = () => POOL.find((p) => p[3] === S.deck[S.pos]) || null;

const nameOf = (p) => (LANG === "en" ? p[1] : p[2]) || p[1] || p[2];
const otherOf = (p) => (LANG === "en" ? p[2] : p[1]) || "";

function render() {
  const p = current();
  const btns = ["revealBtn", "hintBtn", "nextBtn", "okBtn", "noBtn"];
  if (!p) {
    for (const b of btns) $(b).disabled = true;
    $("name").textContent = T.empty;
    $("answer").classList.add("revealed");
    $("alt").textContent = ""; $("badges").innerHTML = ""; $("hint").textContent = "";
    $("pic").removeAttribute("src");
    return;
  }
  for (const b of btns) $(b).disabled = false;

  $("pic").src = p[3];
  $("pic").alt = S.revealed ? nameOf(p) : "";
  $("stage").classList.toggle("revealed", S.revealed);
  $("answer").classList.toggle("revealed", S.revealed);
  $("name").textContent = S.revealed ? nameOf(p) : "…";

  const meta = "#" + p[0] + " · Gen " + genLabel(p[0]);
  $("alt").textContent = S.revealed
    ? (otherOf(p) && otherOf(p) !== nameOf(p) ? otherOf(p) + " · " + meta : meta)
    : "";
  const types = p[4] ? p[4].split(",") : [];
  $("badges").innerHTML = S.revealed
    ? types.map((x) => '<span class="type-badge type-' + x + '">' + x + "</span>").join("")
    : "";

  if (S.hinted && !S.revealed) {
    const n = nameOf(p);
    const letters = n.replace(/[^\p{L}]/gu, "").length;
    $("hint").textContent = types.join(" / ") + " · " + letters + " " + T.letters +
      " · " + T.starts + " „" + n[0] + "“";
  } else {
    $("hint").textContent = "";
  }

  $("revealBtn").disabled = S.revealed;
  $("hintBtn").disabled = S.revealed;
  $("sRight").textContent = S.right;
  $("sWrong").textContent = S.wrong;
  const tot = S.right + S.wrong;
  $("sRate").textContent = tot ? Math.round((S.right / tot) * 100) + "%" : "—";
  $("sStreak").textContent = S.streak;

  // Next picture into the cache while the table is still guessing this one.
  const nxt = S.deck[S.pos + 1];
  if (nxt) { const im = new Image(); im.src = nxt; }
  $("poolInfo").textContent = (S.pos + 1) + " / " + S.deck.length;
  save();
}

function reveal() { if (current() && !S.revealed) { S.revealed = true; render(); } }
function next() {
  if (!current()) return;
  S.pos++;
  if (S.pos >= S.deck.length) buildDeck();
  S.revealed = false; S.hinted = false; S.counted = false;
  render();
}
function mark(ok) {
  if (!current() || S.counted) return;
  S.counted = true;
  if (ok) { S.right++; S.streak++; } else { S.wrong++; S.streak = 0; }
  S.revealed = true;
  render();
  setTimeout(next, 700);
}
function restart() {
  buildDeck();
  S.revealed = false; S.hinted = false; S.counted = false;
  syncGens(); render();
}
function syncGens() {
  for (const b of $("genbar").children) {
    if (!b.dataset.gen) continue;
    b.setAttribute("aria-pressed", String(S.gens.includes(Number(b.dataset.gen))));
  }
}

function wire() {
  $("revealBtn").onclick = reveal;
  $("nextBtn").onclick = next;
  $("okBtn").onclick = () => mark(true);
  $("noBtn").onclick = () => mark(false);
  $("hintBtn").onclick = () => { S.hinted = true; render(); };

  const bar = $("genbar");
  bar.innerHTML = GENS.map((g) =>
    '<button data-gen="' + g[0] + '" aria-pressed="true">Gen ' + g[1] + "</button>").join("") +
    '<button data-all="1" class="contrast">' + T.all + "</button>";
  bar.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.all) { S.gens = GENS.map((g) => g[0]); restart(); return; }
    const g = Number(b.dataset.gen);
    S.gens = S.gens.includes(g) ? S.gens.filter((x) => x !== g) : [...S.gens, g];
    restart();
  };

  addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, summary")) return;
    const k = e.key.toLowerCase();
    if (e.code === "Space" || k === "enter") { e.preventDefault(); S.revealed ? next() : reveal(); }
    else if (k === "arrowright") { e.preventDefault(); next(); }
    else if (k === "r") mark(true);
    else if (k === "f") mark(false);
    else if (k === "t") { S.hinted = true; render(); }
  });
}

(async function start() {
  try {
    const d = await (await fetch("/api/guess/index")).json();
    POOL = d.pokemon || [];
    GENS = d.generations || [];
  } catch (e) {
    $("name").textContent = "⚠";
    return;
  }
  if (!S.gens.length) S.gens = GENS.map((g) => g[0]);
  load();
  if (!S.gens.length) S.gens = GENS.map((g) => g[0]);
  wire();
  if (!S.deck.length || !current()) buildDeck();
  syncGens();
  render();
})();
"""
