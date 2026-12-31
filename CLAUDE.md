# CLAUDE.md

## Project Overview

Pokemon Go raid counter helper web app. Calculates type effectiveness against raid bosses and generates in-game search strings for finding counters in your Pokemon storage. Live at https://raid.lackas.net/

## Architecture

- **Pure Python WSGI app** — no web framework, just `wsgiref` and string-built HTML with Pico CSS
- **`raid.py`** — Main web app. Handles routing, type effectiveness calculation, search string generation, and HTML rendering
- **`availableraids.py`** — Fetches current raid data from the Pokebattler JSON APIs the site's own frontend uses (`/raids` for the rotation + `breakingNews` schedule, `/pokemon` for boss types), then per-boss difficulty estimators from the fight simulation API
- **No templates** — HTML is constructed via string concatenation in `raid.py`

## URL Routing

Clean URL paths: `/<type1>` or `/<type1>/<type2>` (e.g., `/water/ghost`). Form submissions redirect to clean URLs via 302.

## JSON API (`/api/...`)

Read-only JSON, no auth (all data is public game data — a token would be friction with no security value, unlike the watchdog which exposes private infra state).

- `GET /api` — endpoint discovery + valid type names
- `GET /api/raids[?state=active|upcoming]` — current tier 5+ raids, each enriched with `types`, `effective_attackers`, `double_effective_attackers`, and a ready-to-paste `search_string`
- `GET /api/maxbattles[?state=active|upcoming]` — Max Battles, same item shape plus `max_battle: true` and a `difficulty_note`. Never carries a trainer count
- `GET /api/effectiveness/<type1>[/<type2>]` — counters for an arbitrary type combo

Implemented in `raid.py`: `build_raids_payload()`, `build_effectiveness()`, `api_response()` (routed from `application()` before the type-path handling). Covered by `smoke_test.py::test_api_raids` / `test_api_effectiveness`.

## PvP IV Calculator (`pvp.py`, `/pvp`)

A second, independent tool on the same app: given a species and an IV spread,
where does it rank in Little / Great / Ultra / Master, and what CP do its
pre-evolutions show on the way there.

- **Routes**: `/pvp`, `/pvp/<slug>`, `/pvp/<slug>/<a>-<d>-<s>`. The IV path is
  what makes a result bookmarkable, and the page rewrites it with
  `history.replaceState` as dots are clicked, so the URL in the bar is always
  the current spread. A malformed IV segment falls back to `0-0-0` rather than
  404 — a hand-edited bookmark should still land somewhere useful.
- **All maths runs in the browser.** Rank tables depend only on base stats and
  the CP cap, never on the live meta, so they are computed once per page load
  (12 tables = 3 family members x 4 leagues) and then only indexed into. An IV
  click must repaint with no round trip. `pvp.py` holds the same algorithm in
  Python for the tests and would serve an API if one is ever wanted.
- **The CPM table is hardcoded** in `pvp.py`, verified against the published
  anchors (L1 0.094, L10 0.4225, L20 0.5974, L30 0.7317, L40 0.7903, L50
  0.8403, L51 0.84530). It is a game constant that changes at most once a
  year; fetching it would add a failure mode for nothing.
- **Why pre-evolution CP is the point.** Powering a Pawniard to *its own*
  Great League ceiling (L50, CP 1466 at 0/15/13) and then evolving gives a
  Kingambit at CP 3827. The binding level is the final form's — L15.5, where
  the Pawniard in your bag still reads CP 574. That number, under each league
  table, is the one you watch while powering up.
- **Species data** comes from the same Pokebattler `/pokemon` blob the raid
  side already fetches (`stats.baseAttack/baseDefense/baseStamina`), dumped to
  `/data/pvp_pokemon.json` by `availableraids.py --pvp-output`. Shadow forms
  are skipped: their base stats are identical, so they would be exact
  duplicates in the rank table and only clutter the search.
- **Evolution lines** are walked through `parentPokemonId`, not `familyId`
  alone, because a family can branch (Eevee). `family_chain()` returns one
  line; everything else in the family is offered as links via
  `family_members()`.
- **The species list is served separately** at `/api/pvp/index` with a 6-hour
  cache, not inlined. It is ~1660 entries / 64 KB and identical on every page;
  inlining it would re-send that on every click through an evolution line.
- **Icon mirroring is budgeted** (`--pvp-icon-budget`, default 400 per run).
  The raid side mirrors ~75 bosses; this one wants ~1660. A few hundred a
  night fills the set in under a week, and an unmirrored entry keeps its
  remote URL meanwhile, so nothing is ever blank. pogoiv mirrors the same
  filenames into the same shared `pogo-icons` volume on demand, so the two
  fill it for each other.

## Silhouette Game (`guess.py`, `/guess`)

A third tool on the same app, and the only one that is a game rather than a
calculator: it shows a species as a black silhouette, the room guesses, the
page reveals the name. Built for guests at a table, so the whole round is
reachable from the keyboard (Space reveals, `→` next, `R`/`F` score, `T` hint).

- **It adds no data source.** Names, types and pictures all come from the PvP
  species dump (`PVP_DATA_PATH`) and the shared icon mirror that already exist.
  No new refresh job, no new fetch.
- **The pool is not limited to mirrored icons.** An unmirrored entry keeps its
  remote PokeMiners URL, so the game offered 1013 silhouettes over 956 species
  from the first deploy (306 mirrored, 707 still remote on 2026-12-19) and
  simply gets faster as the nightly `--pvp-icon-budget` fills the mirror.
- **Dedup is by image, not by name.** Several dump entries share one icon file
  (a species and its "(Normal)" variant), and two deck entries showing the same
  picture with two different "correct" answers is the one bug a guessing game
  cannot survive. On a collision the shortest name wins, which picks "Deoxys"
  over "Deoxys (Normal)".
- **`EXCLUDED_FORMS` is matched against the icon's form token as well as the
  dump id**, because the two disagree: the hat Pikachu is
  `PIKACHU_FLYING_5TH_ANNIV` in the dump but `pm25.fHAT.icon.png` in the
  mirror. An id-only rule let it through, and extending the id list is the
  naming-convention guesswork the icon listing exists to avoid. Mega,
  Gigantamax, costume, seasonal and shadow forms go; **regional forms stay** —
  Alolan Diglett and Hisuian Arcanine have their own names and artwork and are
  the entries that separate real dex knowledge from Gen 1.
- **The paren filter looks at the German name only.** This is load-bearing:
  the English names of the regional forms we keep are themselves parenthesised
  ("Rattata (Alolan)") while German builds them as a prefix
  ("Alola-Rattfratz"), so testing the English name silently deletes every
  Alolan, Galarian, Hisuian and Paldean entry. Covered by
  `smoke_test.py::test_guess_pool_filters`.
- **It shares the PvP language cookie** (`pvp_lang`) rather than keeping its
  own. Same visitor, same question (German or English species names), so a
  switch on either page holds on both. `?lang=de|en` sets it and redirects, as
  on `/pvp`.
- **The pool is served separately** at `/api/guess/index` with a 6-hour cache,
  same reasoning as the PvP index: identical for every visitor, ~90 KB, while
  the page itself varies by cookie and must not be cached.
- Tests: `test_guess_pool_filters`, `test_guess_script_parses`,
  `test_guess_styles_are_reachable`, `test_guess_routes`.
- `guess.py` must be listed in the Dockerfile's `COPY` line — the build copies
  modules by name, and a missing one fails every test with `No module named`.

## Infrastructure

- Docker with gunicorn (2 workers, port 8000)
- Cron job refreshes raid data daily at 3 AM UTC
- Runs as non-root `appuser`
- Connected to external `wtb-shared` Docker network (behind reverse proxy, ports not exposed)
- Raid data stored in Docker volume at `/data/available_raids.json`

## Development

```bash
pip install -r requirements.txt
python availableraids.py --output available_raids.json
RAID_DATA_PATH=./available_raids.json gunicorn -w 2 -b 0.0.0.0:8000 raid:application
```

## Dependencies

- `gunicorn` — WSGI server
- `requests` — HTTP client (used by availableraids.py)

## Linting

Ruff via GitHub Actions on push/PR to main. The workflow **pins a version**
(`.github/workflows/*.yml`, `astral-sh/ruff-action@v3` -> `version:`), and the
host has no ruff, so run it in Docker **with that same tag**:

```bash
docker run --rm -v "$PWD":/io -w /io ghcr.io/astral-sh/ruff:0.16.4 check .
```

Do not use `:latest` for this. It resolved to 0.15.12 once while CI ran
0.16.4; the local run passed and CI then failed on eight findings the older
version does not report (ISC004, I001 in function-level imports, PLW1510).
Bump the tag here whenever the workflow's pin changes.

## Environment Variables

- `RAID_DATA_PATH` — path to raid data JSON (default: `/data/available_raids.json`)
- `RAID_SOURCE_TZ` — timezone for parsing raid schedules (default: `America/Los_Angeles`)
- `RAID_ICON_DIR` — where mirrored boss icons live and are served from (default: `/data/icons`); `--icon-dir ''` disables mirroring
- `PVP_DATA_PATH` — path to the PvP species dump (default: `/data/pvp_pokemon.json`)

## Key Design Decisions

- PoGo-specific type multipliers: 1.6x (super effective), 0.625x (not very effective), 0.390625x (double not very effective)
- Search strings use `@1type` (fast move) and `@2type,@3type` (charge moves) format
- Only Tier 5+ raids are displayed from Pokebattler data (the data file holds the whole rotation; `raid.py` filters)
- **Max Battles are a second, separate section**, never raid cards. They are told apart by the `max_battle` flag (`is_max_battle()` falls back to the tier string for older data files), not by tier — `RAID_LEVEL_5_MAX` and `_6_MAX` both pass `is_tier_five_or_higher()`, and a Power-Spot boss on a raid card sends people to a gym. Tier 6 renders as "Gigantamax".
- The page shows only **Max Battles tier 4 and up**; tier 3 and below is soloable and nobody organises a group for it. All tiers stay in `/api/maxbattles`.
- **Max Battles never take their trainer count from the raid estimator.** That endpoint answers for `_MAX` tiers, but it ignores the Max boss stats: checked 2026-11-14 for Dialga, the raid entry declares `hp 13000` at `cpm 0.7` while the simulation ran `stamina 9080` at level 40 with ordinary charged moves — no Max phases, no Max Move levels. It returned `1.278`, i.e. "2 trainers", for a boss whose lobby holds 4. `populate_estimators()` therefore skips them. Don't "fix" this by re-enabling the call.
- Max Battles in tiers 5/6 get dated windows from `breakingNews`; tiers 1-4 are the standing Power-Spot rotation with **no schedule at all**, so a missing window must not drop them (`build_raid_entries()`) and renders as "Always available"
- Pokebattler lookup uses Google `site:pokebattler.com` search as a workaround
- Difficulty (trainer count) comes from Pokebattler fight simulation API estimator, rounded up via `math.ceil`
- **No HTML scraping.** pokebattler.com became a client-side SPA in October 2026 (the page is a 7 KB shell, `window.REHYDRATE` is gone, boss detail pages render client-side). Everything comes from JSON now; don't reintroduce page parsing.

## Pokebattler Fight API

- Base: `https://fight.pokebattler.com`
- `GET /raids` — `tiers[]` holds the live rotation per tier; `_FUTURE`/`_LEGACY`/`RAID_LEVEL_UNSET` are catalogues and must be skipped, `_MAX` is a different game mode
- `GET /raids` → `breakingNews[]` — the schedule: `startDate`/`endDate` keyed by `(pokemon, tier)`, as epoch ms. With `localTime: true` (the normal case) these are **wall-clock times in California** that apply in each player's own timezone, which is what `RAID_SOURCE_TZ` renders and `raid.py` reads back
- `GET /pokemon` — pokedex (7 MB); `type`/`type2` give boss types without PokeAPI's form-name guesswork
- Estimator path: `attackers[0].randomMove.total.estimator` (NOT `attackers[0].total.estimator`)
- Pokemon slugs use forms like `LUGIA_SHADOW_FORM`, `HO_OH_SHADOW_FORM`, `KYUREM_BLACK_FORM`
- Tier values (e.g. `RAID_LEVEL_5_SHADOW`, `RAID_LEVEL_MEGA_5`) work directly as API path params
- **Pokemon pictures do not come from Pokebattler.** They used to: a `pokemonId` -> filename table scraped out of a hash-named JS chunk, discovered page -> `assets/index-*.js` -> icon chunk. That chunk moved twice (`pokebattler-*` -> `pokemon-icons-*` -> `raidTierList-*`), each move left a decoy behind, the scrape "succeeded" with a handful of stale entries, and every boss silently lost its picture. Worse, the table was simply **wrong**: measured 2026-12-12, **127 PvP entries pointed at `pokemon_icon_201_00.png`, which is Unown** -- Aegislash, Alcremie, Archaludon, Barraskewda, Calyrex and others all showed Icognito on the live site. Pokebattler's CDN 404s for those species (checked for 681, 847, 869, 898, 947, 1018), so the Unown image was its own fallback and nothing could be salvaged from that route. All of it is gone: no `ICON_CHUNK_PATTERNS`, no `MIN_ICON_ENTRIES`, no ~230-request sweep.
- **Pictures come from PokeMiners, by Pokedex number, through its own file listing.** `fetch_icon_index()` fetches one subtree listing (`ICON_TREE_URL`, ~1.1 MB, reported untruncated) and `parse_icon_listing()` turns it into `{dex: [(form, filename)]}`; `icon_name()` then picks a file for a `pokemonId` using `dex_map_from_pokedex()` (`pokedex.pokemonNum`, which the pokedex blob already carries for the German names). **The listing is the point, not a naming convention**: some species exist *only* with a form suffix -- Aegislash has `pm681.fBLADE` and `pm681.fSHIELD` and no plain icon -- so a computed name would silently miss them. Picking order: longest matching form token (so `ICE_RIDER` wins over `ICE`), then the formless file, then any of that species' own files; `_SHADOW_FORM` reuses the base. A species the listing has no file for gets **no** picture, never another species'. Still strictly best-effort -- a failure is a warning and a pictureless run. Covered by `smoke_test.py::test_icon_index_from_listing` and `::test_icon_index_survives_a_broken_listing`.
- **Which PokeMiners set, and why.** `Images/Pokemon - 256x256/Addressable Assets`. Measured 2026-12-12 by (dex, form) pair: the legacy `Images/Pokemon` set has 964 files and lacks newer species, `Images/Pokemon/Addressable Assets` has 1311 pairs / 927 species, and the 256x256 one 1438 pairs / 964 species -- a **strict superset** of the smaller Addressable set, not one pair missing, plus 37 species it lacks (Barraskewda, Brambleghast, Grimmsnarl). It also renders better: the small set ships Deino at 68x131, which this site upscales to 100px wide, against a 256x256 padded square (17 KB against 9 KB, once, because every icon is mirrored). Result of the switch, over all 1566 PvP entries: 1427 correct pictures stayed correct, 37 of the Unown cases became correct, 12 blanks became correct, and the remaining 90 Unown cases became blank because PokeMiners has no asset for them either. **0 wrong pictures, 1476 correct, up from 1427.**
- **The mirror is a shared Docker volume**, `pogo-icons`, mounted at `/data/icons` here and at `/home/pogoiv/icons` in pogoiv (`~/src/pogoiv`). Both projects resolve a species through the same listing into the same filename, so whichever mirrors a file first saves the other the fetch. The volume is `external: true` in both compose files and must exist (`docker volume create pogo-icons`); it is owned by uid 1000 because pogoiv runs as that user, while this container runs as root and can write regardless. `mirror_icons()` copies each file once during the refresh and never re-fetches, served from `/icons/<name>` by `icon_response()` out of `RAID_ICON_DIR` against an exact whitelist. Names need no flattening any more -- PokeMiners' are already `[A-Za-z0-9._-]` -- but `mirrored_icon_name()` stays as the guard.
- Max Battle trainer counts and counters come from a **precomputed JS table**, not an API: page `/max/<any>` → `useMaxData-*.js` → `maxbattles-*.js` → `max-bosses-compact-*.js`, decoded by `_js_object_to_json()` (backtick strings, bare keys). The live calculator (`max-ranking`, `max-battle`) sits behind a JWT and a quota gate — don't try to use it. The table lags the rotation: on 2026-11-14 it matched 49 of 60 live Max bosses and was missing both current tier-5 ones, so a miss is normal and must leave the entry without an estimate rather than blank. `ETERNATUS_ETERNAMAX_FORM` is filtered out as unobtainable — it tops every list by a factor of 3-4 and would make every estimate unreachable in practice. **Tier 6 output is discarded entirely** by `_is_saturated()`: for both Gigantamax bosses three quarters of the counter list sits at 96-99.5, i.e. pinned to a ceiling, and Gigantamax Machamp — the counter every guide names against fighting-weak Duraludon — ranks last at 99.52. The model does not represent a Gigantamax fight (groups of four with Max Guard tanks and Max Spirit healers, not everyone attacking). Tier 4 and 5 spread cleanly and are kept

## Deployment

- `restart.sh` — convenience script: `docker compose down && docker compose up --build -d`
- On container start, `entrypoint.sh` primes raid data if missing or >24h old
- To manually refresh raid data: `docker compose exec raid-web python3 /app/availableraids.py --output /data/available_raids.json`
- Host has no `python` (only `python3`), and no `requests` module outside Docker — test inside container
