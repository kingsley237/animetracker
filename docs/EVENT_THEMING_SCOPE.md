# Event theming — scope

> **Status (2026-12-21): phases 1, 2, 3, 4 and 6 built; phase 5 (national holidays) dropped at the user's
> request.** Colours from Material Color Utilities; 7 bundled OFL fonts; Fluent Emoji icons (Iconify); official
> TMDB/AniList art for title-tied events; procedural centrepieces instead of Lottie (no per-file licensing, lighter
> CPU); Rai outfits; playful wording (Add button, watched / finished messages); Ed25519-signed remote catalog
> (`tools/sign_events.py`, key only in secrets.local.json).

**Goal:** every event changes the whole app automatically: colours, fonts,
shapes, artwork, motion and wording. Christmas already does this because it
was hand-made. This makes it automatic for any event in the catalog,
including ones added later.

## 1. What changes, and which tool does it

| Layer | What changes per event | How | Library / API |
|---|---|---|---|
| **Colour system** | Every colour in the app: background, panels, cards, text, accent, buttons, badges, progress bars, hover and selected states | One "seed" colour (or the event's artwork) generates a complete, matching colour scheme, the same method as Android's "Material You". The theme engine already re-colours every screen; it just gets a full scheme instead of one accent. | **Material Color Utilities** (Google, Apache-2.0; Python port `materialyoucolor`). It produces a full tonal palette from a colour **or an image**, with contrast built in. |
| **Typography** | Headings and display text (body text stays readable) | Each event names a display font; it's downloaded once, cached, and loaded only while the event is on | **Google Fonts** (files from the `google/fonts` repository, SIL OFL licence; no API key needed) |
| **Shape** | Corner roundness, borders, card style | Already in the engine (radius scale); the event spec sets it | — |
| **Artwork** | Home header art, a spotlight centrepiece, sidebar accent | Film/TV and anime events use **official promotional art** (title logos and backdrops from TMDB, posters, banners and characters from AniList). Holidays use open-licence illustrations. | TMDB images API and AniList (already used); **Iconify** API for open-licence icons and illustrations (CC0/MIT/CC-BY sets, credited) |
| **Motion** | Animated centrepiece (fireworks, falling sakura, a lantern…) | Lottie animations rendered to frames: light, sharp at any size, paused when motion is off | **Lottie** (`rlottie-python`, MIT) with CC0/free-licence Lottie files, credited |
| **Mascot** | Rai's outfit and pose | Procedural drawing (already exists): new outfits per event | — |
| **Icons** | The logo plus a few key icons (Home, Hall of Fame) | Event icon picked from an open set | Iconify |
| **Words** | Greeting, banner, empty states, a few button labels ("Add to your crew" on One Piece Day) | Text overrides in the event spec; anything not overridden stays normal | — |
| **Dates** | Public holidays for your country, with the right dates every year | Looked up instead of typed in | **Nager.Date** API (free, open data, about 100 countries); AniList for anime; TMDB for film premieres |

Sound: deliberately left out. Autoplaying sound is an accessibility and
etiquette problem, and nobody wants a chime on opening a tracker.

## 2. How it works

```
events.json (catalog)                 event spec: seed colour or seed image, font,
   │                                  radius, artwork refs, Lottie ref, mascot outfit,
   ▼                                  icon, text overrides, ambient effect
validate (as today: safe fields only)
   ▼
Theme builder ──► Material Color Utilities: seed → full scheme (light or dark)
   │              contrast check on every text/background pair (WCAG AA), auto-fix
   ▼
Asset cache (~/.animetracker/event_assets): fonts, art, Lottie, icons
   │   downloaded in the background before the event starts; licences recorded
   ▼
Theme engine (existing) applies it: whole app, instantly, reversibly
```

- **Seed from artwork:** for an anime premiere or a film event, the scheme
  comes from the show's own key art, so One Piece day looks like One Piece.
- **Hand-made themes stay:** Christmas, New Year and Halloween keep their
  crafted looks; the builder covers everything else.
- **Safety:** a catalog downloaded after the November account compromise must
  be signed. Raikō verifies an Ed25519 signature before using any downloaded
  catalog or asset list. Assets are fetched only from an allow-list of hosts
  (TMDB, AniList, Google Fonts, Iconify, LottieFiles CDN) and are data only:
  images, fonts and JSON, never code.

## 3. Your control

Unchanged rules: your own theme is never replaced unless you choose that.
- **Automatic** (default): the full event theme on Raikō Night; decorations
  only if you picked a theme yourself.
- **Full / Decorations / Off** per event, plus **Preview** for every event
  (not just Christmas).
- Reduced motion is respected (Lottie and particles freeze); the contrast
  check can't be switched off.

## 4. Performance budget

- The theme is built once per event (well under 50 ms) and cached.
- Assets download before the event starts, never on the screen you're using.
- Lottie runs at 30 fps only while visible, paused when minimised, and
  "Calm" (the default motion setting) caps it lower.
- Target: no more than 1% extra CPU at idle compared with no event.

## 5. Phases

1. **Colour engine:** Material Color Utilities scheme from a seed colour or
   image; every catalog event gets Full + Preview. *(biggest visible change)*
2. **Fonts and shape:** Google Fonts download and cache; per-event display
   font and corner style.
3. **Artwork and icons:** official TMDB/AniList art for film/anime events;
   Iconify illustrations for holidays; event logo icons.
4. **Motion:** Lottie centrepieces, Rai's new outfits.
5. **Dates:** Nager.Date for public holidays in your region, opt-in per
   holiday (as now).
6. **Signed catalog:** Ed25519 signing of the remote catalog and asset
   allow-list.

Each phase ships on its own and is tested by you before release.

## 6. Open questions for you

1. **Region:** use your country (Cameroon) for public holidays from Nager.Date
   (opt-in each, as now), or keep only global events?
2. **Light themes:** some events suit light (Sakura, Valentine's). Allow event
   themes to switch Raikō to light, or always keep dark?
3. **How far wording goes:** greetings and banners only, or also playful
   labels on buttons during fan days?
