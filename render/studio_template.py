"""Build a KiLeidoscope studio scene for a board, headless.

Runs inside Blender with the KiLeidoscope add-on on disk (no KiCad GUI):

    blender -b --factory-startup --python render/studio_template.py -- BOARD.kicad_pcb [OUT.json]

It loads the board with KiLeidoscope's own loader, creates three cameras in the
board frame - hero (3/4), top (orthographic flat) and macro (detail, sharp) - a
dark gradient background and the render settings, writes kileidoscope-studio.json
with KiLeidoscope's studio_setup.write() (the same file the KiCad Studio column
saves) and saves OUT.blend. Render from the .blend: it carries the colour
management (Khronos PBR Neutral, exposure) that the json does not store. See
render/README.md.

Set KILEIDO_ADDON to the add-on folder if the plugin lives elsewhere.
"""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
board = Path(argv[0]).resolve()
out = Path(argv[1]).resolve() if len(argv) > 1 else board.parent / "kileidoscope-studio.json"
blend = out.with_suffix(".blend")

ADDON = Path(os.environ.get(
    "KILEIDO_ADDON",
    Path.home() / ".local/share/kicad/10.0/plugins/com.github.nvrooijen.kileidoscope/blender_addon"))
sys.path.insert(0, str(ADDON))

import kileido  # noqa: E402
from kileido import camera, lighting, studio, studio_setup  # noqa: E402

kileido.register()
lighting.ensure_background()
bpy.context.scene.kileido_color_mode = "REALISTIC"

for warning in studio_setup.load_board(board):
    print("warn:", warning)
scene = bpy.context.scene            # load_board() replaces the scene
for obj in list(bpy.data.objects):   # the auto-framed default: the template names its own
    if obj.type == "CAMERA" and obj.name.startswith("KLS Camera"):
        bpy.data.objects.remove(obj, do_unlink=True)

# 1:1 output, set before framing: camera.frame() fits for the render aspect
scene.render.resolution_x = 1600
scene.render.resolution_y = 1600
scene.render.resolution_percentage = 100
scene.render.engine = "CYCLES"
scene.cycles.samples = 64


def new_cam(name, lens=70.0, ortho=False):
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "CAMERA":
        obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(obj)
    d = obj.data
    d.type = "ORTHO" if ortho else "PERSP"
    d.lens = lens
    d.sensor_width = 36.0
    d.sensor_fit = "AUTO"
    d.shift_x = d.shift_y = 0.0
    return obj


# hero: 3/4 view from the front right, 30 deg above the board, 70 mm
hero = new_cam("hero", 70.0)
camera.frame(rotation=Euler((math.radians(60.0), 0.0, math.radians(30.0))),
             margin=1.04, camera=hero)

# top: straight down, orthographic, KiCad Y up in the image
top = new_cam("top", 70.0, ortho=True)
camera.frame(rotation=Euler((0.0, 0.0, 0.0)), camera=top)

# macro: detail crop 55 % of the board width, 85 mm, low angle, no DOF (a single
# shot at this magnification cannot hold focus: f/16..f/64 blur most of it)
low, high = studio.board_bounds(False)
centre = (Vector(low) + Vector(high)) / 2
size = Vector(high) - Vector(low)
target = centre + Vector((0.08 * size.x, -0.03 * size.y, 0.0))
elev, az = math.radians(18.0), math.radians(35.0)
dirv = Vector((math.sin(az) * math.cos(elev), -math.cos(az) * math.cos(elev), math.sin(elev)))
lens = 85.0
dist = (0.55 * size.x / 2) / (18.0 / lens)
loc = target + dirv * dist
macro = new_cam("macro", lens)
macro.matrix_world = Matrix.Translation(loc) @ (target - loc).to_track_quat("-Z", "Y").to_matrix().to_4x4()
macro.data.dof.use_dof = False
macro.data.dof.focus_distance = dist
macro.data.dof.aperture_fstop = 64.0
macro.data.clip_start = 0.005
macro.data.clip_end = 100.0

# studio look: dark charcoal gradient, neutral studio reflections, default softboxes
scene.kileido_background = "GRADIENT"
scene.kileido_background_color = (0.006, 0.0065, 0.008)
scene.kileido_background_top = (0.035, 0.039, 0.047)
scene.kileido_reflections = "studio"
scene.kileido_light_power = lighting.SOFTBOX_POWER_W
scene.kileido_show_solder = False

# colour management - not part of the studio json, saved in the .blend:
# AgX with "Medium High Contrast" at -0.5 stops lands the default light power on
# a dark-studio exposure (board midtones ~0.45 sRGB, no clipped highlights).
# Khronos PBR Neutral clips the white solder mask (22 % of the top view at 1.0):
# its shoulder is hard; AgX rolls highlights off.
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -0.5

scene.camera = hero
bpy.context.view_layer.update()
n = studio_setup.write(out, scene)
print(f"STUDIO_JSON {out} cameras={n}")
bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
print(f"STUDIO_BLEND {blend}")
