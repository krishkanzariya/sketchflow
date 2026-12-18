"""Instruction text templates.

Deliberately template-based: no LLM is needed for v1, and the copy stays short
enough to read on a phone while drawing. Every stage maps to one of the five
passes an artist actually makes: frame the subject, block the primary masses,
add secondary shapes, refine edges and line weight, then finish with texture,
value and detail.
"""

from __future__ import annotations

PHASES = {
    "frame": "Frame & focal point",
    "masses": "Primary masses",
    "secondary": "Secondary shapes",
    "edges": "Refine edges & line weight",
    "finish": "Texture, value & detail",
}

PHASE_ORDER = ("frame", "masses", "secondary", "edges", "finish")

_PHASE_BY_STAGE = {
    "reference": "frame",
    "bbox": "frame",
    "axis": "frame",
    "divisions": "frame",
    "guides": "frame",
    "gesture": "masses",
    "primary": "masses",
    "masses": "masses",
    "secondary": "secondary",
    "landmarks": "secondary",
    "contour": "edges",
    "lineart": "edges",
    "lineart_major": "edges",
    "lineart_detail": "edges",
    "tone": "finish",
    "tone_large": "finish",
    "tone_mid": "finish",
    "tone_detail": "finish",
    "colour": "finish",
    "final_colour": "finish",
    "final_ink": "finish",
}


def phase_for(stage: str) -> str:
    """Return the human-facing pass that a ladder stage belongs to."""
    return PHASES[_PHASE_BY_STAGE.get(stage, "finish")]


REFERENCE = {
    "person": (
        "Study the reference",
        "Squint until the details drop away. Find the focal point (usually the "
        "face), the overall gesture and the direction of the light. You are "
        "drawing this simplified image, not copying the photo.",
    ),
    "animal": (
        "Study the reference",
        "Squint and find the focal point, the main body mass and the direction "
        "the animal is facing. Notice where the light hits before you draw.",
    ),
    "place": (
        "Study the reference",
        "Squint and find the focal point: the peak, the waterline or the "
        "strongest tree group. Decide where the horizon sits and where the "
        "light is coming from.",
    ),
    "generic": (
        "Study the reference",
        "Squint until the details drop away. Find the focal point, the overall "
        "silhouette and the direction of the light. Build the drawing in layers.",
    ),
}

BBOX = {
    "person": (
        "Frame the figure",
        "Box the whole figure, then mark the focal point at the face. The box "
        "fixes size and position; every other shape is measured against it.",
    ),
    "animal": (
        "Frame the animal",
        "Box the whole animal and mark the focal point, usually the head or "
        "eye. Check how much of the frame the body fills before going further.",
    ),
    "place": (
        "Frame the scene",
        "Draw a light frame around the whole scene and mark the focal point. "
        "Decide how much sky, land and water the composition needs.",
    ),
    "generic": (
        "Frame the subject",
        "Draw a light box around the whole subject and mark the focal point. "
        "This fixes the size and position of everything that follows.",
    ),
}

GUIDES = {
    "person": (
        "Frame and find the gesture",
        "Box the figure, draw the centre axis and mark the head-height units. "
        "Then sweep one line through the pose. Keep it light: these are "
        "measurements, not outlines.",
    ),
    "animal": (
        "Frame and find the gesture",
        "Box the animal, draw the centre axis and mark the head-length units. "
        "Follow the spine with one flowing line and note the facing direction.",
    ),
    "place": (
        "Frame the scene and set the horizon",
        "Draw the frame, the horizon and the centre line, then follow the main "
        "ridge with one sweeping line. Check the balance before any detail.",
    ),
    "generic": (
        "Frame and find the gesture",
        "Box in the subject, mark the centre axis and add one gesture line "
        "through its main direction. These lines set up every later shape.",
    ),
}

MASSES = {
    "person": (
        "Block the primary masses",
        "Draw an egg for the head, an oval for the ribcage and one for the "
        "pelvis. Add tapered tubes for the limbs. These are the only volumes "
        "you need at this stage.",
    ),
    "animal": (
        "Block the primary masses",
        "Start with the head, chest and haunch ovals, then join them with one "
        "simple body shape. Keep the shapes soft before you think about fur.",
    ),
    "place": (
        "Block the primary masses",
        "Join the ridge to the waterline as one big shape. Group the trees and "
        "banks into a few simple masses rather than drawing every trunk.",
    ),
    "generic": (
        "Block the primary masses",
        "Reduce the subject to its three or four largest masses. Draw them "
        "lightly and loosely; details come later.",
    ),
}

MASSES_ALL = {
    "person": (
        "Block the primary and secondary masses",
        "Start with the head, ribcage and pelvis, then add the neck, limbs, "
        "hands and feet as simple shapes. Keep every line light and general.",
    ),
    "animal": (
        "Block the primary and secondary masses",
        "Block the head, chest and haunch, then add the muzzle, ears and legs. "
        "Keep the far-side shapes lighter and simpler.",
    ),
    "place": (
        "Block the land, water and tree masses",
        "Join the ridge to the waterline, mirror the main ridge as a reflection "
        "and group the trees into a few clear masses.",
    ),
    "generic": (
        "Block the big masses",
        "Reduce the subject to its three or four largest masses, then add the "
        "next biggest shapes. Keep the lines light and loose.",
    ),
}

SECONDARY = {
    "person": (
        "Add the secondary shapes",
        "Add the neck, shoulder line, hands and feet as simple shapes. Check "
        "each joint against the guide marks, and keep the far-side limbs "
        "lighter.",
    ),
    "animal": (
        "Add the secondary shapes",
        "Add the ears, muzzle and legs with simple shapes. On a full body, "
        "check the shoulder and hip joints before refining anything.",
    ),
    "place": (
        "Add the waterline and reflection",
        "Mirror the main ridge below the waterline as one calm line. Add the "
        "largest tree groups and the main changes in the shoreline.",
    ),
    "generic": (
        "Add the secondary shapes",
        "Add the smaller shapes inside the main silhouette, still using light "
        "construction lines. Stop before you start shading.",
    ),
}

LANDMARKS = {
    "person": (
        "Place the features and joints",
        "Mark the eye line, nose and mouth, then cross the shoulder and hip "
        "joints. These points keep the figure believable when you refine it.",
    ),
    "animal": (
        "Place the features and joints",
        "Mark the eyes, nose and ear roots. In a full-body view, cross the "
        "shoulder and hip joints too. Use light marks, not finished details.",
    ),
    "place": (
        "Mark the key points",
        "Mark the highest peak, the ends of the waterline and the main vertical "
        "accents. These anchors keep the scene from drifting.",
    ),
    "generic": (
        "Place the landmarks",
        "Mark the highest, lowest, widest and narrowest points of the subject, "
        "plus the centre of mass. These are your anchor points.",
    ),
}

GESTURE = {
    "person": (
        "Find the line of action",
        "Draw one long, sweeping line through the pose, from the head through "
        "the spine to the supporting foot. It carries the movement of the "
        "whole figure.",
    ),
    "animal": (
        "Find the gesture line",
        "Follow the curve of the spine with one flowing line, then mark the "
        "direction the animal is facing. The gesture comes before anatomy.",
    ),
    "place": (
        "Find the main ridge",
        "Follow the mountain or skyline with one sweeping line. This is the "
        "landscape's line of action; keep it loose and simple.",
    ),
    "generic": (
        "Find the main direction",
        "Draw one long line through the subject that captures its tilt and "
        "movement. Keep it light; it guides every shape that follows.",
    ),
}

CONTOUR = {
    "person": (
        "Refine the figure's edges",
        "Replace the boxy construction with the real contour. Press harder "
        "where a form turns away or casts a shadow, and lighten the line on "
        "the lit side.",
    ),
    "animal": (
        "Refine the animal's edges",
        "Replace the construction with the real contour. Vary the line weight: "
        "heavier around the head and chest, lighter along the back and far "
        "legs.",
    ),
    "place": (
        "Refine the scene's edges",
        "Replace the construction lines with the real ridge, shoreline and "
        "tree silhouettes. Keep far edges lighter than near ones.",
    ),
    "generic": (
        "Refine the outline and line weight",
        "Replace the boxy construction with the real contour. Press harder "
        "where a form turns away or casts a shadow, and lighten the line on "
        "the lit side.",
    ),
}

LINEART = {
    "person": "Start with the longest contours: head, shoulders, outer arms and legs. Vary the line weight and save faces and hands for the detail pass.",
    "animal": "Follow the outside contour first, then the eye, ear and muzzle lines. Simplify fur into a few clear edges and keep the far side lighter.",
    "place": "Draw the ridge and waterline first, then the largest tree groups. Let far-away detail stay loose and light.",
    "generic": "Trace the strongest outlines first, working from the outside in. Vary the line weight and keep the line confident.",
}


def describe(stage: str, subject_type: str) -> tuple[str, str, str]:
    subject = subject_type if subject_type in MASSES else "generic"
    phase = phase_for(stage)

    if stage == "reference":
        return (*REFERENCE[subject], phase)
    if stage == "bbox":
        return (*BBOX[subject], phase)
    if stage == "divisions":
        if subject == "place":
            return (
                "Mark the proportions",
                "Check where the ridge, waterline and largest tree groups sit "
                "against the thirds of the frame. Move the horizon now if the "
                "balance feels wrong.",
                phase,
            )
        return (
            "Mark the proportions",
            "Use the head-height units to check where the chin, shoulders, "
            "waist and knees fall. Adjust the marks before drawing any detail.",
            phase,
        )
    if stage == "axis":
        return (
            "Find the centre axis",
            "Draw a light vertical line through the middle of the subject and "
            "check that the left and right masses balance around it.",
            phase,
        )
    if stage == "gesture":
        return (*GESTURE[subject], phase)
    if stage == "guides":
        return (*GUIDES[subject], phase)
    if stage == "primary":
        return (*MASSES[subject], phase)
    if stage == "masses":
        return (*MASSES_ALL[subject], phase)
    if stage == "secondary":
        return (*SECONDARY[subject], phase)
    if stage == "landmarks":
        return (*LANDMARKS[subject], phase)
    if stage == "contour":
        return (*CONTOUR[subject], phase)
    if stage == "lineart":
        return ("Draw the clean line sketch", LINEART[subject], phase)
    if stage == "lineart_major":
        return (
            "Ink the main contours",
            "Ink the largest contours first with confident strokes, pressing "
            "harder where the form turns away. Do not sketch over the same "
            "line twice.",
            phase,
        )
    if stage == "lineart_detail":
        return (
            "Add the fine line work",
            "Add the smaller edges: features, folds, texture and anything that "
            "gives the subject character. Keep these lines lighter than the "
            "main contour.",
            phase,
        )
    if stage == "tone":
        return (
            "Add texture, value and detail",
            "Squint at the photo and block the big shadow shapes first, then "
            "build the midtones and save the darkest accents for last. Add "
            "texture only where it supports the focal point.",
            phase,
        )
    if stage == "tone_large":
        return (
            "Block the big shadow shapes",
            "Identify the largest areas of shadow and fill them with one mid "
            "value. Ignore small details; this pass is about the big "
            "light-and-dark pattern.",
            phase,
        )
    if stage == "tone_mid":
        return (
            "Build the middle values",
            "Add the next layer of value. Keep boundaries soft where the form "
            "turns gradually and crisp where a cast shadow has an edge.",
            phase,
        )
    if stage == "tone_detail":
        return (
            "Add texture and darkest accents",
            "Place the darkest values in the deepest shadows, then add texture "
            "with a few deliberate marks. Leave paper showing for highlights.",
            phase,
        )
    if stage == "colour":
        return (
            "Lay in flat colour",
            "Fill each shape with its dominant colour. Stay flat for now; the "
            "values and line weight will do the modelling.",
            phase,
        )
    if stage == "final_colour":
        return (
            "Finish with colour and detail",
            "Bring the line work back on top and check the colour against the "
            "values. Strengthen the focal point, then stop before it becomes "
            "overworked.",
            phase,
        )
    if stage == "final_ink":
        return (
            "Finish the line drawing",
            "Strengthen the final contour and darken the accents around the "
            "focal point. Leave the construction lines faded behind the "
            "drawing.",
            phase,
        )
    return ("Continue the drawing", "Add the next layer of the sketch.", phase)


__all__ = ["PHASES", "PHASE_ORDER", "describe", "phase_for"]
