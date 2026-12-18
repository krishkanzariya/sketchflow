"""Assemble the individual stages into a teachable N-step ladder."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .context import Context, Fill, Step, Stroke
from .fills import fill_area
from .instructions import describe
from .stages.colour import build_colour
from .stages.guides import build_guides
from .stages.lineart import build_lineart
from .stages.masses import build_masses, build_structure
from .stages.tone import build_hatching, build_tone

Progress = Callable[[str, int], None]


@dataclass
class Artwork:
    groups: dict[str, list[Stroke]]
    lineart: list[Stroke]
    tone: list[Fill]
    colour: list[Fill]
    palette: list[str]

    def ids(self, *names: str) -> list[str]:
        return [stroke.id for name in names for stroke in self.groups.get(name, [])]

    def line_ids(self) -> list[str]:
        return [stroke.id for stroke in self.lineart]


def _collect(context: Context, progress: Progress | None) -> Artwork:
    groups: dict[str, list[Stroke]] = {}

    if progress:
        progress("guides", 30)
    guide_groups = build_guides(context)
    prefix_by_group = {
        "bbox": "gb",
        "axis": "ga",
        "divisions": "gd",
        "gesture": "gg",
        "horizon": "gh",
        "perspective": "gp",
    }
    for name, strokes in guide_groups.items():
        context.add_strokes(strokes, prefix_by_group.get(name, "g"))
        groups[name] = strokes

    mass_groups = build_masses(context)
    for name, prefix in (("primary", "mp"), ("secondary", "ms")):
        strokes = mass_groups.get(name, [])
        context.add_strokes(strokes, prefix)
        groups[name] = strokes

    structure_groups = build_structure(context)
    for name, prefix in (("landmarks", "sl"), ("contour", "sc")):
        strokes = structure_groups.get(name, [])
        context.add_strokes(strokes, prefix)
        groups[name] = strokes

    if progress:
        progress("lineart", 52)
    lineart = build_lineart(context)
    context.add_strokes(lineart, "la")
    groups["lineart"] = lineart

    if progress:
        progress("tone", 68)
    tone = build_tone(context)
    hatching, accents = build_hatching(context)
    context.add_strokes(hatching, "th")
    context.add_strokes(accents, "ac")
    groups["hatching"] = hatching
    groups["accents"] = accents

    if progress:
        progress("colour", 78)
    colour, palette = build_colour(context)
    context.palette = palette

    return Artwork(groups=groups, lineart=lineart, tone=tone, colour=colour, palette=palette)


def _tone_splits(fills: list[Fill]) -> tuple[list[Fill], list[Fill], list[Fill]]:
    ordered = sorted(fills, key=fill_area, reverse=True)
    total = len(ordered)
    if total == 0:
        return [], [], []
    large = ordered[: max(1, total // 3)]
    mid = ordered[: max(1, (2 * total) // 3)]
    return large, mid, ordered


def _split_lineart(ids: list[str]) -> tuple[list[str], list[str]]:
    if len(ids) <= 1:
        return ids, []
    cutoff = max(1, min(len(ids) - 1, round(len(ids) * 0.55)))
    return ids[:cutoff], ids[cutoff:]


def build_ladder(context: Context, progress: Progress | None = None) -> Context:
    art = _collect(context, progress)
    g = art.ids
    line_ids = art.line_ids()
    line_major, line_detail = _split_lineart(line_ids)
    tone_large, tone_mid, tone_all = _tone_splits(art.tone)
    colour_fills = art.colour
    has_colour = context.include_colour and bool(colour_fills)
    count = context.step_count if context.step_count in (6, 10, 14) else 10

    # (stage, new stroke ids, fills, step kind, ink-all-strokes, include photo)
    specs: list[tuple[str, list[str], list[Fill], str, bool, bool]] = []

    reference = ("reference", [], [], "reference", False, True)

    if count == 6:
        specs.append(reference)
        specs.append(
            (
                "guides",
                g("bbox", "axis", "divisions", "gesture", "horizon", "perspective"),
                [],
                "construction",
                False,
                False,
            )
        )
        specs.append(
            (
                "masses",
                g("primary", "secondary"),
                [],
                "construction",
                False,
                False,
            )
        )
        specs.append(("lineart", g("contour") + line_ids, [], "lineart", False, False))
        specs.append(("tone", g("hatching"), tone_all, "tone", False, False))
        if has_colour:
            specs.append(("final_colour", g("accents"), colour_fills, "colour", True, False))
        else:
            specs.append(("final_ink", g("accents"), [], "lineart", True, False))

    elif count == 10:
        specs.append(reference)
        specs.append(
            (
                "guides",
                g("bbox", "axis", "divisions", "horizon", "perspective"),
                [],
                "construction",
                False,
                False,
            )
        )
        specs.append(("gesture", g("gesture"), [], "construction", False, False))
        specs.append(("primary", g("primary"), [], "construction", False, False))
        specs.append(("secondary", g("secondary"), [], "construction", False, False))
        specs.append(("landmarks", g("landmarks"), [], "construction", False, False))
        specs.append(("contour", g("contour"), [], "construction", False, False))
        specs.append(("lineart", line_ids, [], "lineart", False, False))
        specs.append(("tone", g("hatching"), tone_all, "tone", False, False))
        if has_colour:
            specs.append(("final_colour", g("accents"), colour_fills, "colour", True, False))
        else:
            specs.append(("final_ink", g("accents"), [], "lineart", True, False))

    else:  # 14
        specs.append(reference)
        specs.append(("bbox", g("bbox"), [], "construction", False, False))
        specs.append(("divisions", g("divisions", "axis"), [], "construction", False, False))
        specs.append(("gesture", g("gesture", "horizon", "perspective"), [], "construction", False, False))
        specs.append(("primary", g("primary"), [], "construction", False, False))
        specs.append(("secondary", g("secondary"), [], "construction", False, False))
        specs.append(("landmarks", g("landmarks"), [], "construction", False, False))
        specs.append(("contour", g("contour"), [], "construction", False, False))
        specs.append(("lineart_major", line_major, [], "lineart", False, False))
        specs.append(("lineart_detail", line_detail, [], "lineart", False, False))
        specs.append(("tone_large", [], tone_large, "tone", False, False))
        if has_colour:
            specs.append(("tone", g("hatching"), tone_all, "tone", False, False))
            specs.append(("colour", [], colour_fills, "colour", False, False))
            specs.append(("final_colour", g("accents"), colour_fills, "colour", True, False))
        else:
            specs.append(("tone_mid", g("hatching"), tone_mid, "tone", False, False))
            specs.append(("tone_detail", [], tone_all, "tone", False, False))
            specs.append(("final_ink", g("accents"), [], "lineart", True, False))

    stroke_map = context.stroke_map()
    kind_by_group = {
        "bbox": ("guide", 0.35),
        "axis": ("guide", 0.35),
        "divisions": ("guide", 0.35),
        "horizon": ("guide", 0.40),
        "perspective": ("guide", 0.35),
        "gesture": ("guide", 0.45),
        "primary": ("primitive", 0.42),
        "secondary": ("primitive", 0.42),
        "landmarks": ("landmark", 0.50),
        "contour": ("line", 0.85),
        "lineart": ("line", 0.95),
        "hatching": ("tone", 0.50),
        "accents": ("accent", 0.82),
    }

    cumulative: list[str] = []
    cumulative_fills: list[Fill] = []
    steps: list[Step] = []
    for index, (stage, new_ids, fills, kind, ink, include_photo) in enumerate(specs, start=1):
        valid_new: list[str] = []
        for stroke_id in new_ids:
            stroke = stroke_map.get(stroke_id)
            if stroke is None:
                continue
            if stroke_id not in cumulative:
                valid_new.append(stroke_id)
                cumulative.append(stroke_id)
                stroke.step = index
                s_kind, s_opacity = kind_by_group.get(stroke.group, ("line", 0.9))
                stroke.kind = s_kind  # type: ignore[assignment]
                stroke.opacity = s_opacity

        if fills:
            for f in fills:
                f.step = index
            # Keep cumulative fills when stepping within tone or from tone -> final_ink,
            # and layer colour fills on top of tone when colour is introduced.
            if stage in ("final_ink", "tone", "tone_mid", "tone_detail"):
                for f in fills:
                    if f not in cumulative_fills:
                        cumulative_fills.append(f)
                step_fills = list(cumulative_fills)
            else:
                step_fills = list(fills)
        elif stage == "final_ink":
            step_fills = list(cumulative_fills)
        else:
            step_fills = []

        title, instruction, phase = describe(stage, context.subject_type)
        steps.append(
            Step(
                index=index,
                stage=stage,
                phase=phase,
                title=title,
                instruction=instruction,
                kind=kind,  # type: ignore[arg-type]
                stroke_ids=list(cumulative),
                new_stroke_ids=valid_new,
                fills=step_fills,
                include_photo=include_photo,
                ink=ink,
            )
        )

    context.steps = steps
    context.meta["stroke_count"] = len(context.strokes)
    context.meta["fill_count"] = len(art.tone) + len(art.colour)
    return context
