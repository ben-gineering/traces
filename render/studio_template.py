"""Build a KiLeidoscope studio setup (kileidoscope-studio.json) headless.

Runs inside Blender with the KiLeidoscope add-on on disk (no KiCad GUI):

    blender -b --factory-startup --python render/studio_template.py -- BOARD.kicad_pcb [OUT.json]

It loads the board with KiLeidoscope's own loader, creates three cameras in the
board frame - hero (3/4), top (orthographic flat) and macro (detail, sharp) - a
dark gradient background and the render settings, and writes them with
KiLeidoscope's studio_setup.write() (the same file the KiCad Studio column
saves). Render with the KiLeidoscope studio CLI, see render/README.md.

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

# macro: detail crop 55 % of the board width, 85 mm, low angle, f/64 for a usable DOF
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
macro.data.dof.use_dof = False  # single-shot macro at this magnification cannot hold focus
macro.data.dof.focus_distance = dist
macro.data.dof.aperture_fstop = 64.0  # kept for switching DOF back on
macro.data.clip_start = 0.005
macro.data.clip_end = 100.0

# studio look: dark charcoal gradient, neutral studio reflections, default softboxes
scene.kileido_background = "GRADIENT"
scene.kileido_background_color = (0.012, 0.013, 0.016)
scene.kileido_background_top = (0.070, 0.078, 0.092)
scene.kileido_reflections = "studio"
scene.kileido_light_power = lighting.SOFTBOX_POWER_W
scene.kileido_show_solder = False

scene.camera = hero
scene.render.engine = "CYCLES"
scene.render.resolution_x = 1600
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.cycles.samples = 64

bpy.context.view_layer.update()
n = studio_setup.write(out, scene)
print(f"STUDIO_JSON {out} cameras={n}")
