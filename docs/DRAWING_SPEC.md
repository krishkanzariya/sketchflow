<!-- Page 1 -->
SketchHelper: drawing method and build 
spec
Dec 18, 2026 · Krish Kanzariya
How to use this document
This is the rulebook for an app that turns an uploaded photo into a pencil-drawing lesson a 
person can follow . Export it as Markdown, save it in the repo as docs/DRAWING_SPEC.md, 
and follow the placement notes in section 10, because Antigravity cuts off any single rule 
file after 24,000 bytes.
Sections 3 to 6 are the drawing knowledge: what artists do, in what order, and why. 
Sections 7 to 9 turn that knowledge into requirements: which algorithm produces each 
step, which libraries to use, and what a correct result looks like. Section 10 is the build 
order and a prompt you can paste.
The governing rule: every step the app shows must be something a hand can do with a 
pencil. A filtered photo, a perfect edge map or an AI-restyled image is not a drawing step, 
even when it looks impressive. Photo-to-sketch apps usually feel wrong for exactly this 
reason: they show image filters, not the order in which an artist builds a drawing.
Four rules follow from it and are repeated wherever they matter:
• Steps only add. A later step never redraws or moves what an earlier step placed.
• Early steps are simple and measured: few lines, light pressure, large shapes.
• E very line shown is a line a beginner could draw in under a minute.
• Each step has a one-sentence instruction in plain words, not only an image.
Product goal and the core problem
The app takes one photo and returns a numbered sequence of drawing steps, from a first 
light frame to a finished pencil drawing, each with an image and a one-sentence 
instruction. The user draws along on paper or on a tablet.
A photo is a finished tonal image. A lesson is a construction sequence. The app has to infer 
structure the photo never states (shapes, proportions, perspective, light direction) and 
then present it in the order an artist would build it. That inference is the product; image 
filtering is only a tool inside it.
1 / 21

---

<!-- Page 2 -->
Targets for “working as intended”, to be checked in section 9:
• A beginner can finish the 10-step lesson on paper in 30 to 60 minutes.
• Step 1 to 3 contain only straight lines, ovals and simple closed shapes, never a traced 
outline.
• No step adds more than about 20% of the final line work.
• Overlaying step N on step N+1 shows step N unchanged.
• Proportions in the final step match the photo within a few percent.
The table lists the f ailure modes that photo-to-sketch software usually shows, and the fix 
for each.
Symptom Likely cause Fix
Steps look like a filtered 
photo
Edge detection or a style filter 
is used as a step
Build every step from vector 
strokes the pipeline generated
Dense line work at step 
2
Contour output shown too 
early
Separate construction layers 
from contour layers; cap stroke 
counts per step
Wobbly or doubled linesClosed mask outlines drawn 
as loops
Trace skeleton centrelines as 
open strokes, then smooth
W rong proportionsNo measurement layer Draw bounding frame, axes and 
proportion marks first
Distorted f aces or 
animals
Detected landmarks drawn 
directly
Use landmarks only to place 
and size idealised primitives
P arallel lines that do not 
converge
Perspective ignored Detect vanishing points and 
snap lines to them
Shading looks like a 
posterised photo
Colour quantisation shown as 
value
Merge into 3 to 5 smooth value 
shapes, drawn as hatch or soft 
fill
Steps do not match 
each other
Each step rendered 
independently
Render step N as layers 1 to N 
of one shared stroke list
2 / 21

---

<!-- Page 3 -->
The drawing method: photo to pencil, stage by stage
Artists draw from general to specific: the big measured shapes first, small details last. 
E very classical method (Loomis, Bargue, Vilppu, the atelier “block-in”) follows this order, 
so the lesson ladder should too.
The def ault 10-step ladder is below . Pencil grades are a guide: harder leads (H to HB) for 
light construction that can be erased, softer leads (2B to 6B) for line work and darks.
# Stage Artist’s goal What appears on the pagePencil
1 Study Read the subject before 
drawing
Grayscale reference with 
the subject’s bounding box 
and light direction arrow
None
2 Frame and 
axes
Fix size and placement 
on the paper
Bounding rectangle, centre 
line, horizon or eye line, a 
few proportion ticks
H, very 
light
3 Gesture Capture movement and 
the main direction
One or two flowing lines for 
the spine, limb direction or 
the main diagonal of a 
scene
HB, light
4 Primitives Turn the subject into 
simple solid forms
Ovals, boxes, cylinders and 
spheres at the right size, 
angle and overlap
HB, light
5 ConstructionShow the form’s 
orientation in space
Centre lines and cross-
contours wrapped around 
the forms; vanishing lines 
on scenes
HB, light
6 Landmarks Place the features by 
measurement
Eyes, nose, mouth, joints, 
windows, doors and other 
key points, each tied to the 
construction
HB to 2B
7 Line art Find the true outline Clean open strokes over 
the construction, thicker 
where forms overlap or 
turn away from light
2B
3 / 21

---

<!-- Page 4 -->
# Stage Artist’s goal What appears on the pagePencil
8 Shadow 
shapes
See light as flat shapesOne flat tone filling the 
shadow side and cast 
shadows
2B to 4B
9 Form shadingModel volume Hatching or soft tone in 3 to 
4 values, strokes following 
the form
2B to 6B
10 Finish Add the accents that 
make it read
Darkest darks, lifted 
highlights, texture, line 
weight cleanup
4B to 6B, 
eraser
The 6-step ladder merges 1 to 2, 3 to 4, and 5 to 6, and keeps 7, 8 to 9, and 10 as its last 
three. The 14-step ladder splits 3 into gesture and secondary forms, 5 into cross-contours 
and plane breaks, 6 into landmarks and measured corrections, and 9 into mid-tones, darks 
and cast shadows. The order never changes; only the granularity does.
Five principles sit under every step and should be encoded as rules, not left to the model:
• Measure before drawing. Compare every length and angle to one base unit (the head 
height, the width of a door) and check with vertical and horizontal plumb lines.
• Relationships, not objects. Place things by where they sit relative to each other: this 
eye is above that corner of the mouth, this window lines up with that edge.
• General to specific. Never draw an eyelash before the head’s shape and tilt are right. 
Each step may only be more detailed than the last.
• Squint for values. Reduce the scene to 3 to 5 flat tones. Detail comes after the big 
light and dark shapes are settled.
• Light must be consistent. One main light direction decides every shadow shape, cast 
shadow and highlight in the drawing.
Proportion conventions give a starting point that measurement then corrects. For an 
adult f ace seen from the front: the eyes sit about halfway down the head, the head is 
about five eye-widths wide, the nose base lies about halfway between eyes and chin, and 
the mouth about one third of the way from the nose to the chin. An adult figure measures 
roughly seven to eight head heights. Treat all of these as def aults to be overridden by 
what the photo measures.
4 / 21

---

<!-- Page 5 -->
Perspective: reading depth and rebuilding it
The photo already contains perspective, because the camera lens projected the 3D scene 
onto a flat image. The app’s job is to detect that perspective, show it as construction lines, 
and have the drawing obey it. It should not “correct” the photo’s perspective unless the 
user asks.
All of perspective comes from a few f acts:
• The horizon line is the viewer’s eye level. Lines above it slope down toward it; lines 
below it slope up.
• P arallel lines that recede from the viewer converge at a vanishing point (VP). 
Different directions have different VPs.
• Things f arther away are smaller, overlap what is behind them, and have less contrast 
and detail (atmospheric perspective).
• A circle seen at an angle becomes an ellipse. The more tilted the view , the narrower 
the ellipse, and its short axis points along the direction of depth.
• Foreshortening: a form pointing at the viewer is drawn shorter than its real length, 
and overlaps more.
• Seen from above, cross-contour lines around a form bow downward like a smile; seen 
from below they bow upward like a frown.
The table shows the perspective types the app must recognise and what it draws for 
each.
Type When it happens Photo signs What the app draws
One-pointA f ace of the subject is 
parallel to the picture 
plane (corridor, road, 
front-on building)
Receding lines meet at 
one VP; horizontals and 
verticals stay parallel to 
the frame
Horizon, one VP, a front-
f acing rectangle, lines 
running from its corners 
to the VP
Two-point A corner points at the 
viewer (building 
corner, box seen from 
an angle)
Two sets of receding 
lines; verticals stay 
vertical
Horizon, two VPs (often 
off the page), a vertical 
corner edge, lines to 
both VPs
Three-
point
Strong look up or down 
(tall building, bird’s-eye 
view)
Verticals also converge, 
up or down
Horizon, two side VPs, 
one VP f ar above or 
below
5 / 21

---

<!-- Page 6 -->
Type When it happens Photo signs What the app draws
None or 
organic
F aces, animals, 
portraits, clouds, tight 
crops
No dominant straight-
line f amilies
No perspective grid; use 
ellipses, centre lines and 
cross-contours on the 
forms
How the app finds it from one photo:
1. Detect straight line segments in the image (an LSD-style detector).
2. Group segments by direction with RANSAC or a similar robust method; each group 
that converges is a vanishing point candidate.
3. Accept a VP only when it is supported by enough long segments (a minimum count 
and total length, tuned on samples). Reject weak groups.
4. Fit the horizon through the accepted VPs. If only one VP is found, take the horizon 
from a camera-calibration model (see section 8).
5. Classify the scene as one-point, two-point, three-point or none from how many VPs 
were accepted and whether verticals converge.
6. Store the horizon, VPs and the per-segment group labels in the project data, so later 
steps can snap their strokes to them.
How the lesson teaches it, for scenes and objects:
• Step 2 draws the horizon and marks each VP, even when it lies off the page (draw the 
converging lines and let them run out of the frame).
• Step 4 blocks the main masses as boxes whose edges point at the VPs, not as free-
hand outlines.
• Step 5 subdivides: the middle of a receding plane is where its diagonals cross, and 
equal spacing (windows, fence posts) is found by extending lines to the VP and 
diagonals through the first bay.
• Circles on receding surf aces (wheels, round windows, cups) are drawn as ellipses 
inside a perspective square, not as circles.
• Line art snaps each stroke to its nearest VP direction when the angle error is small, so 
parallel edges converge cleanly.
Out of scope for the first release: drawing the same scene from a different viewpoint than 
the photo. That needs depth estimation plus novel-view synthesis or full 3D 
reconstruction, and its output is not a pencil step an artist would measure. Add it later as 
an optional “change the angle” feature.
6 / 21

---

<!-- Page 7 -->
Subject guides: person, animal, place, object
The ladder in section 3 is the same for every subject. What changes is the recipe: which 
primitives step 4 uses, what step 5 wraps around them, and which landmarks step 6 
places. A classifier picks the recipe from the photo (person, animal, place, object), and the 
user can override it. Unknown subjects f all back to a generic recipe: oriented bounding 
shapes fitted to the subject’s mask.
Subject Step 4: 
primitives
Step 5: 
construction
Step 6: 
landmarks
Detector
F ace or 
portrait
Sphere with the 
sides sliced off, 
a jaw wedge, a 
neck cylinder
Centre line, brow 
line, nose line, chin 
line, all curved to 
match head tilt
Eyes, brows, 
nose base, 
mouth corners, 
ears, jaw 
corners, hairline
F ace landmark 
model (about 478 
points)
Full 
figure
Egg for the 
ribcage, box for 
the pelvis, 
cylinders for 
limbs, spheres 
for joints
Spine curve, 
shoulder and hip 
tilt lines, weight 
line from the neck 
to the supporting 
foot
Head, 
shoulders, 
elbows, wrists, 
hips, knees, 
ankles
Pose landmark 
model (33 points), 
hand model (21 
points per hand)
Animal Two masses 
(ribcage and 
pelvis) joined 
by the spine, a 
sphere plus a 
muzzle box for 
the head, 
cylinders for 
limbs
Spine as one 
continuous curve, 
tail as its 
continuation, limb 
joint angles
Eyes, nose, ears, 
shoulder, elbow , 
hock or knee, 
paws, tail base
Segmentation for 
the body; an animal 
pose model where 
available
Place or 
scene
Horizon, ground 
plane, boxes for 
buildings, 
cylinders and 
cones for trees 
and towers
Vanishing lines, 
layer boundaries 
(foreground, 
middle, 
background), the 
sun direction
Corners of 
masses, door 
and window 
edges, treeline, 
skyline
Semantic 
segmentation (sky, 
ground, plants, 
buildings, water), 
line detector, depth 
model
7 / 21

---

<!-- Page 8 -->
Subject Step 4: 
primitives
Step 5: 
construction
Step 6: 
landmarks
Detector
Object 
or still 
life
Box, cylinder, 
sphere or cone 
per object
Axis of symmetry, 
ellipses at rims and 
bases, hidden 
edges drawn 
lightly
Rim points, 
handles, label 
edges, contact 
points with the 
table
Segmentation per 
object
Rules that apply across recipes:
• Idealise before tracing. Landmarks decide where and how big a shape is. The shape 
drawn is a clean ellipse, box or wedge, never the raw detected points joined up.
• Check symmetry on faces. Mirror the left and right landmark sets about the centre 
line; if they differ by more than a threshold, show the steps with the averaged 
placement and warn that the head is turned.
• Hair, fur and foliage are masses. Draw one outer shape and two or three inner clump 
shapes; add strand and leaf strokes only in the last step.
• Hands and feet are blocks first. A mitten shape and a wedge, then divided into 
fingers and toes in step 7.
• Draw through the form. Show the hidden side of boxes and the f ar edge of ellipses 
lightly in steps 4 and 5; erase nothing in the app, just let line art in step 7 darken the 
visible edges.
• Light first for scenes. Mark the sun or window direction in step 1, and use it for every 
shadow shape in step 8.
Values, edges and pencil technique
Shading is where most generated sketches f all apart, because software tends to 
reproduce every photo tone. A pencil drawing instead uses a small set of deliberate 
values, and the lesson has to teach that.
Value scale. Use five values: white of the paper, light, mid, dark, and darkest dark. Three 
values suffice for the 6-step ladder. In the photo, convert to grayscale, smooth it so 
texture disappears, and merge tones into those few levels. Keep each value region as one 
connected shape, with small isolated patches removed.
Light model. A lit form has six named parts, and the app should draw them in this order:
1. Highlight: the brightest spot where light hits directly. Leave the paper white.
8 / 21

---

<!-- Page 9 -->
2. Light: the lit side of the form.
3. Halftone: the gradual turn from light to shadow .
4. Core shadow: the darkest band on the form, just before the edge of the shadow side.
5. Reflected light: a slightly lighter strip inside the shadow , bounced from nearby 
surf aces. Keep it darker than the halftone.
6. Cast shadow: the shadow the form throws on the surf ace. It is the darkest value, and 
its edge is sharpest near the object.
Edges. Not every edge is a line. Sharp edges (an object against a bright background) get a 
firm line. Soft edges (turning forms, hair, fur, clouds) get a gradient or no line, which artists 
call a lost edge. Rule for the app: use line weight to encode depth and light.
• Thickest, darkest line where forms overlap or on the shadow side.
• Thinner line on the lit side and for distant objects.
• Broken or missing line where light is strongest.
Pencil moves the app can teach, and how to render each:
Technique Use Rendering rule
Hatching E ven tone, mid valuesP arallel strokes, one direction per region, 
spaced closer for darker values
Cross-hatching Dark values A second layer at 45 to 90 degrees to the 
first; add a third for the darkest areas
Contour hatchingRound forms Strokes follow the cross-contour curves 
from step 5, not straight lines
Blending or 
smudging
Skin, sky, soft 
gradients
Smooth gradient fill from a low-frequency 
tone map, with a f aint grain texture
Lifting out Highlights Erase highlight shapes from the tone as the 
last step
Line weight Depth and edges Stroke width 1 to 3 times the base width, set 
by the edge rules above
Pressure and layering: build tone in light layers, never one heavy pass. In the app, draw 
each value level as a separate layer with its own opacity, so the user sees the tone grow 
from light to dark.
9 / 21

---

<!-- Page 10 -->
Tone must stay inside its shape. For each value region, generate hatching lines in the 
direction chosen for that region, clip them to the region polygon, and vary spacing with 
the value. Do not draw hatching across region borders.
Mapping each drawing stage to code
The pipeline produces one shared list of vector strokes, each tagged with the step that 
introduces it. A step’s image is the render of every stroke with that step number or lower. 
This is what guarantees that steps only add.
Before step 1, the pipeline prepares the photo: correct the EXIF rotation, cap the longest 
side at about 2048 px, convert to grayscale, and lightly denoise (bilateral filter or similar) 
so texture does not produce stray lines. Then it analyses the subject: classify it, cut out a 
subject mask, and run the perspective detector from section 4.
Step Input Method Output
1 Study Grayscale photo, 
subject mask, light 
estimate
Bounding box from mask 
(ignore outlier pixels at the 
1st and 99th percentile); light 
direction from the 
brightness gradient across 
the subject
Dimmed 
reference, box, 
light arrow
2 Frame and 
axes
Box, landmarks or 
mask, horizon
P ad the box; principal axis by 
PCA on the mask or from the 
landmark centre line; 
proportion ticks at head 
units (people) or thirds 
(scenes)
3 to 6 straight 
strokes
3 Gesture Pose or spine 
landmarks, mask 
skeleton
Longest path in the mask’s 
medial axis, or the pose 
spine; smooth with a spline
1 to 3 curved 
strokes
10 / 21

---

<!-- Page 11 -->
Step Input Method Output
4 Primitives P art masks or 
landmark regions
Fit circle, ellipse 
( cv2.fitEllipse), oriented 
rectangle 
( cv2.minAreaRect) or 
simplified polygon 
( cv2.approxPolyDP) to each 
part; keep the best IoU; cap 
at about 12 primary shapes
Closed light 
strokes, one per 
form
5 
Construction
Fitted primitives, 
VPs
P arametric cross-contours 
and centre lines on ellipses 
and boxes; perspective lines 
to each accepted VP
Curves and 
straight guides
6 Landmarks Detector output Place points, then snap them 
to the idealised shapes from 
step 4; flag any ratio f ar 
outside the def aults for 
review
Small marks and 
short strokes
7 Line art Smoothed 
grayscale, subject 
mask, VP groups
Edge map (see section 8) → 
binary → thin to a one-pixel 
skeleton → trace into ordered 
open polylines → prune short 
spurs → join small gaps → 
simplify and smooth (spline) 
→ snap to VP directions → set 
line weight
40 to 150 open 
strokes with 
weights
8 Shadow 
shapes
Smoothed 
grayscale, light 
direction
Multi-level Otsu threshold 
into 3 to 5 classes → 
morphological open and 
close → drop tiny regions → 
simplify the outlines → fill the 
darkest classes flat
Polygons with a 
flat tone
11 / 21

---

<!-- Page 12 -->
Step Input Method Output
9 Form 
shading
Value regions, 
cross-contours
For each region, a line f amily 
at the angle from the form or 
the local gradient; spacing 
set by value; clip to the 
region; second layer for dark 
values
Hatch strokes 
clipped per region, 
in layers
10 Finish Specular and 
extreme-tone pixels
Brightest 1 to 2% inside the 
subject → highlight shapes 
lifted from the tone; darkest 
5% → accents; local line-
weight pass
Highlight shapes, 
accent strokes
Implementation rules:
• One stroke model. E very stroke has an id, step, kind (guide, primitive, landmark, line, 
tone, accent), points, width, and opacity. Render it to S VG first; derive PNG, PDF and 
GIF from the S VG.
• Caps per step. Each step has a maximum stroke count and a maximum share of the 
total ink. Exceeding a cap triggers simplification (raise the simplification tolerance, 
drop the shortest strokes), never a silently dense step.
• Deterministic. The same photo and options must give the same result. Seed every 
random choice.
• Fallbacks, not failures. If a detector f ails (no f ace found, no VP found), use the generic 
recipe for that step and record the f allback in the project data for debugging.
• Debug overlays. Each step can also render its intermediates (mask, edge map, VPs, 
landmarks) over the photo. Tuning is impossible without them.
• Instructions from facts. The one-sentence instruction for a step is generated from 
templates filled with measured values (“Draw an oval about 1.3 times as tall as it is 
wide, tilted 8 degrees left”), never invented text.
Recommended tools, models and libraries
Start with classical computer vision plus a few small detectors; they are f ast, explainable 
and tunable. Add the heavier learned models only where a step still looks wrong. Check 
each licence before shipping a commercial product (see the notes under the table).
12 / 21

---

<!-- Page 13 -->
Need Def ault choice Alternatives Notes
Image 
processing
OpenCV (opencv-python-headless), 
NumPy, Pillow
scikit-image for 
thresholds and 
skeletons
Already in the repo
Subject mask Ultralytics Y OL O segmentation SAM 3 with text 
or click prompts; 
rembg for single 
subjects
Ultralytics is AGPL-
3.0 unless you buy an 
enterprise licence; 
SAM 3 uses Meta’s 
custom SAM License, 
royalty-free for 
commercial use with 
listed prohibited uses
F ace, body, 
hands
MediaPipe F ace, Pose and Hand 
Landmarker (about 478, 33 and 21 points)
Dlib; RTMPose in 
MMPose
Runs in the browser 
and on phones too
Animal 
landmarks
Mask skeleton plus a generic quadruped 
template
MMPose animal 
models; 
DeepLabCut 
model zoo
Verify an animal 
model against your 
own samples before 
relying on it
Scene parts SegFormer or Mask2Former trained on 
ADE20K, via Hugging F ace transformers
OneFormer Gives sky, ground, 
plants, buildings, 
water for layers
Line segmentsOpenCV LineSegmentDetector or 
cv2.ximgproc.createFastLineDetector
DeepLSD for 
cluttered scenes
Classical detectors 
are enough for strong 
architecture
Vanishing 
points and 
horizon
RANSAC grouping of line segments (write 
this, about 150 lines)
GeoCalib or 
Perspective 
Fields for 
horizon, pitch 
and field of view
Check the licence of 
each learned model
Depth, for 
layers and 
atmospheric 
perspective
Depth Anything 3: DA3-Small, DA3-Base 
and the monocular and metric models are 
Apache 2.0
MiDaS Larger DA3 variants 
are CC B Y-NC 4.0, so 
non-commercial only
Edge and line 
extraction
XDoG or flow-based DoG (OpenCV), then 
skeleton tracing
Informative 
Drawings (an 
ONNX export 
exists); PiDiNet; 
DexiNed; HED
Use learned edges 
only to rank 
candidate lines; 
always trace and 
simplify them
13 / 21

---

<!-- Page 14 -->
Need Def ault choice Alternatives Notes
Skeleton and 
tracing
skimage.morphology.skeletonize, skan 
for graph analysis
centerline, 
OpenCV 
thinning
Needed for open 
strokes instead of 
outlines
Curve fitting 
and smoothing
scipy.interpolate.splprep, Douglas-
Peucker (cv2.approxPolyDP, 
shapely.simplify)
Chaikin or 
Catmull-Rom 
smoothing
Smooth after 
simplifying, never 
before
Geometry and 
clipping
shapely pyclipper Clip hatch lines to 
region polygons
Vector render Generate S VG; render with cairosvg skia-python, 
resvg
S VG keeps strokes 
editable and light to 
store
Export pypdf plus reportlab or fpdf2 for 
worksheets; Pillow for GIF
imageio for 
video
Worksheets can print 
a f aint grid and the 
step image
Language and 
planning
A vision-language model (Claude or 
Gemini) to describe the subject, pick a 
recipe, and critique results
None needed for 
geometry
Keep it out of the 
drawing path; use it 
for review and 
wording only
Web and mobileReact and Vite PWA (current), Capacitor 
for Android and iOS
Tauri for 
desktop; Flutter
ONNX Runtime Web 
or transformers.js 
for small on-device 
models
Guidance on choosing:
• Day one stack: OpenCV, scikit-image, shapely, SciPy, MediaPipe, one segmentation 
model, and your own vanishing-point code. All run on a laptop CPU.
• Add later, in this order: a depth model (for layered scenes), a learned line extractor 
(for noisy photos), a camera-calibration model (for weak perspective cues), then a 
vision-language critic.
• Avoid for the steps themselves: diffusion models and style-transfer. They generate 
plausible sketches but not a consistent construction sequence. They can still be used 
for a final reference “finished drawing” image, clearly labelled as AI-made.
• Licences: open-source does not mean free for commercial use. Check Ultralytics 
(AGPL-3.0), larger Depth Anything 3 variants (non-commercial) and each learned 
model before launch.
14 / 21

---

<!-- Page 15 -->
Architecture, step contract and acceptance tests
The system is a one-way pipeline: analysis first, then one generator per step, all writing 
into one stroke list, then renderers. Nothing downstream edits what an earlier generator 
wrote.
pipeline · analysis, step generators, stroke list, renderers
Analysis runs once per photo; each generator only adds strokes to the shared list, and 
every step image is the render of that list up to that step.
Step contract. The backend returns this structure for a finished project. Coordinates are 
in pixels of the processed image, whose width and height are included.
15 / 21

---

<!-- Page 16 -->
{ 
  "project": { "id": "p_123", "subject": "person", "step_count": 10, "style": 
"pencil", "width": 1536, "height": 2048 }, 
  "analysis": { 
    "bbox": [210, 180, 900, 1700], 
    "light": { "azimuth_deg": 315, "elevation": "high" }, 
    "perspective": { "type": "two_point", "horizon_y": 860, 
"vanishing_points": [[-1800, 860], [3400, 860]] }, 
    "fallbacks": ["no_hand_landmarks"] 
  }, 
  "strokes": [ 
    { "id": "s12", "step": 4, "kind": "primitive", "closed": true, "width": 
1.2, "opacity": 0.5, "points": [[400, 300], [412, 296]] } 
  ], 
  "steps": [ 
    { "n": 4, "title": "Primitives", "instruction": "Draw an oval about 1.3 
times as tall as it is wide, tilted 8 degrees left.", "new_stroke_ids": 
["s12"], "image": "step_04.svg" } 
  ] 
}
Stroke kinds are guide, primitive, landmark, line, tone and accent. A step image is 
the render of all strokes with step at or below that step, with the new strokes in a 
highlight colour.
Acceptance tests. The thresholds are starting values; tune them on the sample set and 
keep them in one config file.
Test How it is measured P ass
Steps only add Strokes of step N are a subset of 
step N+1, with unchanged 
coordinates
100% of steps
Early steps are 
simple
Count strokes and vertices in 
steps 1 to 3
At most 12 strokes, no stroke 
over 30 vertices, no traced 
outline
Ink grows graduallyCumulative stroke length as a 
share of the final total
No step adds over 20%; steps 1 
to 5 together under 25%
16 / 21

---

<!-- Page 17 -->
Test How it is measured P ass
Proportion fidelityDistance between final-step 
landmarks and the photo’s, 
divided by the image diagonal
Under 3%
Line quality Self-crossings, duplicate parallel 
lines within 2 px, strokes shorter 
than 12 px
None above the threshold
Perspective 
consistency
Angle between each VP-snapped 
stroke and its VP direction
Under 3 degrees for 90% of 
such strokes
Tone fidelity Correlation between the final 
tone map and the blurred photo 
luminance
At least 0.8
Deterministic 
output
Hash of the stroke list from two 
runs with the same input
Equal
Speed Wall-clock time for a 2048 px 
photo on a typical laptop CPU
Under 60 seconds
Automated tests do not replace looking. Keep a sample set of at least two photos per 
subject type, including a front-on portrait, a three-quarter portrait, a pet, a two-point 
building, a one-point corridor, and a still life. After every pipeline change, render a contact 
sheet of all steps for every sample and review it by eye against section 3. A change that 
passes the numbers but makes step 4 look unlike a construction drawing is a f ailure.
Build plan and prompt for Antigra vity
Build in phases, and do not start a phase until the previous one passes its tests and its 
contact sheet looks right. Each phase is small enough to review in one sitting.
1. Audit. Run the current pipeline on the sample set, render a contact sheet of every 
step, and list where the output breaks the rules in section 1 and the tests in section 9. 
W rite the list down before changing code.
2. Stroke model and renderer. One stroke list, one SVG renderer, the step contract, and 
the additivity and determinism tests.
3. Analysis. Subject mask, subject classifier, bounding box, light direction, and debug 
overlays for each.
17 / 21

---

<!-- Page 18 -->
4. Steps 1 to 6. Frame and axes, gesture, primitives, construction lines, landmarks, with 
stroke caps and the f allbacks for f ailed detectors.
5. Perspective. Line segments, RANSAC vanishing points, horizon, scene classification, 
and the scene recipe from section 5.
6. Line art. Edge map, skeleton, ordered open strokes, smoothing, snapping to VPs, line 
weights.
7. Tone. Shadow shapes, hatching clipped to regions, highlights and accents.
8. Lesson text and UI. Instruction templates, the viewer highlighting each step’s new 
strokes, photo overlay with f ade, exports.
9. Tune and extend. Tune thresholds on the sample set, then add learned models one at 
a time (depth, learned lines, camera calibration), each behind a flag and each judged 
by the contact sheet.
Where to put this in Antigravity. Antigravity loads AGENTS.md, GEMINI.md and 
.agents/rules/*.md from the workspace, and truncates any single rule file beyond 
24,000 bytes. This spec is longer than that, so split the delivery:
• Keep the full text at docs/DRAWING_SPEC.md for reading and for the agent to open on 
demand.
• Put a short AGENTS.md at the repo root with the governing rule and four rules from 
section 1, the stroke model, and a pointer to the spec by plain path (not an inlining 
@[...] link, which would pull in all of it).
• Optionally split sections 3 to 6, 7 and 9 into separate files under .agents/rules/, 
each under 24,000 bytes, starting with front matter like the example below . Files 
without a valid trigger are silently ignored.
--- 
trigger: model_decision 
description: Drawing method, step ladder and acceptance tests for 
SketchHelper. Read before changing anything under services/api/pipeline. 
---
Prompt to paste for the first session. Start with phase 1 only, and ask for a plan before 
code.
18 / 21

---

<!-- Page 19 -->
You are working on SketchHelper (this repo). Before touching code, read 
docs/DRAWING_SPEC.md in full. 
The app turns an uploaded photo into a step-by-step pencil drawing lesson. 
The spec defines the drawing method, the 10-step ladder, the stroke model, 
and acceptance tests. Treat it as the requirements. 
Hard rules: 
1. Every step must be something a hand can do with a pencil. Never show a 
filtered photo as a step. 
2. Steps only add. Step N+1 contains all strokes of step N unchanged. 
3. Steps 1 to 3 use only straight lines, ovals and simple closed shapes. 
4. Line art uses skeletonised open strokes, not closed mask outlines. 
5. Tone uses 3 to 5 flat value regions, then hatching clipped to each region. 
6. Output must be deterministic for the same input. 
Phase 1 only: audit the current pipeline against these rules. 
- Run it on every image in samples/ and add any missing ones listed in 
section 9. 
- Produce a contact sheet of all steps for each sample. 
- Write docs/AUDIT.md listing each place the output breaks a hard rule or a 
test in section 9, with the file and function responsible. 
- Then propose an implementation plan for phase 2 (stroke model and 
renderer). Do not start phase 2 until I approve the plan.
Books and references
Read or skim these to check the spec against how artists actually teach. The first group 
matches the ladder in section 3 most closely.
Drawing method and construction
• Andrew Loomis: Drawing the Head and Hands, Figure Drawing for All It’s W orth, Fun 
with a Pencil. The source of the head-as-sphere method and head-height proportions.
• Kimon Nicolaïdes: The Natural Way to Draw. Gesture and contour drawing.
• Glenn Vilppu: The Vilppu Drawing Manual. Gesture, then forms, then anatomy.
• George B. Bridgman: Constructive Anatomy. The figure built from simple solid forms.
• Charles Bargue and Jean-Léon Gérôme: Drawing Course. Plates that teach measured 
block-in and shadow shapes.
19 / 21

---

<!-- Page 20 -->
• Juliette Aristides: Classical Drawing Atelier. A modern account of the atelier 
sequence.
• Betty Edwards: Drawing on the Right Side of the Brain. Seeing edges, negative space 
and relationships.
Perspective
• Scott Robertson with Thomas Bertling: How to Draw. Perspective, ellipses and 
construction for objects and scenes.
• Marcos Mateu-Mestre: Framed Perspective, Vol. 1. Perspective applied to 
composition.
Free courses
• Proko (YouTube): figure, f ace and gesture drawing, with value and light.
• Drawabox: box and cylinder construction, ellipses and perspective, free.
• Ctrl+P aint: light, shadow and value, free video lessons.
Papers behind the methods (search by title)
• Kang, Lee and Chui, “Coherent Line Drawing” (flow-based difference of Gaussians for 
clean lines).
• Winnemöller et al., “XDoG: An eX tended difference-of-Gaussians compendium”.
• von Gioi et al., “LSD: a Line Segment Detector”.
• Chan et al., “Learning to Generate Line Drawings that Convey Geometry and 
Semantics” (Informative Drawings).
• Li et al., “Im2Pencil: Controllable Pencil Illustration from Photographs”.
• P autrat et al., “DeepLSD” (CVPR 2023); Jin et al., “Perspective Fields for Single Image 
Camera Calibration” (CVPR 2023); Veicht et al., “GeoCalib” (2024).
Sources
P ages opened or found while preparing the tool and licence notes, as of 2026-12-18. 
Licences and model releases change; confirm them before shipping.
• Antigravity rules documentation: rule file locations, triggers and the 24,000-byte limit.
• SAM 3 licence summary (Roboflow): terms of Meta’s SAM License.
• Depth Anything 3 README: model variants and their licences.
20 / 21

---

<!-- Page 21 -->
• SAM 3 repository, DeepLSD paper, GeoCalib paper, Perspective Fields paper, 
Informative Drawings repository, Im2Pencil paper: found in search results and 
confirmed to exist; their licences were not checked.
21 / 21
