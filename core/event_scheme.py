"""
Raikō - a full theme for any event, generated from its colour.

Uses Google's Material Color Utilities (the "Material You" engine) to turn one
seed colour into a complete, matching dark colour scheme, then maps it onto
Raikō's roles - the theme engine re-colours the whole app from those:

  bg      surface (near-black, tinted with the event)   text   on-surface
  violet  primary   (main accent: buttons, highlights)
  sky     secondary          amber  tertiary            gold   primary-fixed-dim
  green / red / pink / orange keep their meaning (done / alert / ...) but are
          harmonised towards the event colour so nothing clashes

Dark only (most people keep Raikō dark; light event looks are kept to a
minimum). Every scheme passes the same contrast checks as the built-in themes.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Dict, Tuple

_SEMANTIC = {"green": "#34d399", "red": "#f87171", "pink": "#f472b6", "orange": "#fb923c"}


def _argb(hexs: str) -> int:
    return 0xFF000000 | int(hexs.lstrip("#")[:6], 16)


def _hex(argb: int) -> str:
    return "#%06x" % (argb & 0xFFFFFF)


@lru_cache(maxsize=64)
def roles_for(seed: str, style: str = "vibrant") -> Tuple[Tuple[str, str], ...]:
    """Raikō roles generated from a seed colour (cached)."""
    from materialyoucolor.blend import Blend
    from materialyoucolor.dynamiccolor.material_dynamic_colors import MaterialDynamicColors as M
    from materialyoucolor.hct import Hct
    if style == "tonal":
        from materialyoucolor.scheme.scheme_tonal_spot import SchemeTonalSpot as Scheme
    elif style == "expressive":
        from materialyoucolor.scheme.scheme_expressive import SchemeExpressive as Scheme
    else:
        from materialyoucolor.scheme.scheme_vibrant import SchemeVibrant as Scheme
    s = Scheme(Hct.from_int(_argb(seed)), True, 0.0)

    def c(role) -> str:
        return _hex(role.get_hct(s).to_int())
    roles = {
        "bg": c(M.surfaceDim),                  # dark, lightly tinted with the event
        "text": c(M.onSurface),
        "violet": c(M.primary),
        "sky": c(M.secondary),
        "amber": c(M.tertiary),
        "gold": c(M.primaryFixedDim),
    }
    for k, v in _SEMANTIC.items():
        roles[k] = _hex(Blend.harmonize(_argb(v), _argb(seed)))
    return tuple(roles.items())


def make_readable(roles: Dict[str, str]) -> Dict[str, str]:
    """Belt and braces: every accent must read on the background and carry dark
    button text, like the hand-made themes (the generator usually does already)."""
    from core.events import readable_accent
    from ui.theme import contrast
    out = dict(roles)
    if contrast(out["text"], out["bg"]) < 7:
        out["text"] = "#f4f5fa"
    for k in ("violet", "sky", "amber", "gold", "green", "red", "pink", "orange"):
        if contrast(out[k], out["bg"]) < 3 or contrast("#0b0d12", out[k]) < 4.5:
            out[k] = readable_accent(out[k])
    return out


def seed_of(ev: Dict) -> str:
    """The event's own colour: its palette, its effect colours, a show's colour."""
    for c in (ev.get("color"), *(ev.get("palette") or []),
              *((ev.get("extra") or {}).get("ambient") or {}).get("colors", [])):
        if c and str(c).startswith("#") and str(c).lower() not in ("#ffffff", "#fff", "#fff3c4", "#fffbe6",
                                                                   "#fff6fa", "#fff1dc"):
            return str(c)
    return "#8b7bff"


def theme_for(ev: Dict):
    """The full Raikō Theme for an event (or a show's premiere / farewell)."""
    from ui.theme import Theme
    style = "tonal" if ev.get("category") == "seasons" else "vibrant"
    roles = make_readable(dict(roles_for(seed_of(ev), style)))
    tid = ("show-" if ev.get("dynamic") else "event:") + str(ev["id"])
    fonts = {"display": ev["font"]} if ev.get("font") else {}
    extra = {**(ev.get("extra") or {}), "event": ev["id"], "event_level": "full"}
    if ev.get("radius"):
        extra["radius"] = ev["radius"]
    if ev.get("outfit"):
        extra["mascot"] = ev["outfit"]
    return Theme(tid, ev.get("name") or "Event", roles, dark=True, fonts=fonts, extra=extra)
