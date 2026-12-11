"""
GI STER — THE TIE (Blender scene builder + frame renderer)

Builds the gi + belt scene procedurally and renders the scroll sequence
used on the homepage hero. Geometry follows the same beats as the web draft
(lapels close -> belt wraps twice -> knot -> pull -> tails drop).

Usage (from the repo root):
  # a few review stills
  blender -b -P 05_3d/build_gi.py -- --mode test --aspect desktop
  # full sequence
  blender -b -P 05_3d/build_gi.py -- --mode full --aspect desktop --frames 120
  blender -b -P 05_3d/build_gi.py -- --mode full --aspect mobile  --frames 120
  # just save an editable .blend at a given progress
  blender -b -P 05_3d/build_gi.py -- --mode blend --p 0.8

Output: 05_3d/renders/<aspect>/f_###.png  (transparent background)
Open 05_3d/gi_ster_tie.blend to tweak lights / materials / camera.
"""
import bpy, bmesh, math, os, sys, argparse
from mathutils import Vector

# ------------------------------------------------------------------ args
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="test", choices=["test", "full", "blend"])
ap.add_argument("--aspect", default="desktop", choices=["desktop", "mobile"])
ap.add_argument("--frames", type=int, default=120)
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--pmax", type=float, default=0.90)
ap.add_argument("--p", type=float, default=0.8)
ap.add_argument("--samples", type=int, default=48)
ap.add_argument("--engine", default="eevee", choices=["eevee", "cycles"])
ap.add_argument("--tests", default="0,0.15,0.25,0.42,0.6,0.68,0.74,0.82")
ap.add_argument("--style", default="real", choices=["real", "toon", "ink"])
ap.add_argument("--gi", default="white", choices=["white", "blue", "tkd"])
args = ap.parse_args(argv)

HERE = os.path.dirname(os.path.abspath(__file__))
TAG = args.aspect + ("" if args.style == "real" else "_" + args.style) + ("" if args.gi == "white" else "_" + args.gi)
OUT = os.path.join(HERE, "renders", TAG)
BLEND = os.path.join(HERE, "gi_ster_tie" + TAG[len(args.aspect):] + ".blend")
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ helpers
PI, TAU = math.pi, math.tau
def clamp(x, a=0.0, b=1.0): return min(b, max(a, x))
def lerp(a, b, t): return a + (b - a) * t
def ss(a, b, x):
    t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t)
def sgnpow(a, e): return math.copysign(abs(a) ** e, a)

# web (three.js, y-up) -> blender (z-up):  (x, y, z)web -> (x, -z, y)
def W(x, y, z): return Vector((x, -z, y))

# ------------------------------------------------------------------ gi shape (same as web)
Y_BOT, Y_TOP = -1.3, 1.0
H = Y_TOP - Y_BOT
V_WAIST = 0.4
Y_WAIST = Y_BOT + H * V_WAIST
PROFILE = [(0, .64), (.4, .6), (.8, .66), (.93, .68), (1, .40)]
WX, WZ, SQ = 1.1, 0.74, 0.55
OVER, OPEN_AMT = 0.42, 1.05
LAPEL_W, TAPE_W = 0.15, 0.05

S = dict(tight=0.0, openA=1.0, openB=1.0, wrapP=0.0, knotP=0.0, pullP=0.0, dropP=0.0)

def torsoR(v):
    r = PROFILE[-1][1]
    for (v0, r0), (v1, r1) in zip(PROFILE, PROFILE[1:]):
        if v0 <= v <= v1:
            r = lerp(r0, r1, (v - v0) / (v1 - v0)); break
    g = math.exp(-((v - V_WAIST) / 0.07) ** 2)
    return r * (1 - 0.035 * S["tight"] * g)

def fold(th, v):
    """Cloth detail: soft drape below the chest + gathers where the belt cinches."""
    drape = 0.006 * math.sin(9 * th + 1.3) * (1 - v) ** 1.5
    g = math.exp(-((v - V_WAIST) / 0.075) ** 2)
    gather = S["tight"] * 0.016 * g * abs(math.sin(13 * th + 0.4)) * (1 - math.exp(-((v - V_WAIST) / 0.03) ** 2))
    return drape + gather

def xz(r, th): return r * WX * sgnpow(math.sin(th), SQ), r * WZ * sgnpow(math.cos(th), SQ)

def baseLen(v):
    vV = 0.56
    if v < vV: return PI + OVER
    return lerp(PI + OVER, PI - 0.16, ((v - vV) / (1 - vV)) ** 1.15)
def lenA(v): return baseLen(v) - S["openA"] * OPEN_AMT * (0.55 + 0.45 * v)
def lenB(v): return baseLen(v) - S["openB"] * OPEN_AMT * (0.55 + 0.45 * v)

# ------------------------------------------------------------------ scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ------------------------------------------------------------------ materials
def principled(name, color, rough=0.85, sheen=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    for k, v in (("Sheen Weight", sheen), ("Sheen Roughness", 0.45), ("Coat Weight", coat)):
        if k in b.inputs: b.inputs[k].default_value = v
    return m, nt, b

def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def add_weave(nt, b, scale=180.0, strength=0.35):
    """Pearl-weave bump on generated/object coords (no UVs needed)."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    v1 = nt.nodes.new("ShaderNodeTexVoronoi"); v1.inputs["Scale"].default_value = scale
    v1.feature = "F1"
    n1 = nt.nodes.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 38.0
    n1.inputs["Detail"].default_value = 6.0
    mix = nt.nodes.new("ShaderNodeMath"); mix.operation = "ADD"
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], v1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    nt.links.new(v1.outputs["Distance"], mix.inputs[0])
    nt.links.new(n1.outputs["Fac"], mix.inputs[1])
    nt.links.new(mix.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])

GI_IVORY = srgb("#1F3F7A") if args.gi == "blue" else srgb("#EDE8DE")
m_gi, nt, b = principled("Gi", GI_IVORY, rough=0.92, sheen=0.35); add_weave(nt, b, 220, 0.3)
m_lapel, nt, b = principled("Lapel", {"white": srgb("#F4F0E8"), "blue": srgb("#264C8F"), "tkd": srgb("#141414")}[args.gi], rough=0.88, sheen=0.3); add_weave(nt, b, 160, 0.45)
m_tape, _, _ = principled("Tape", srgb("#1E4A8C"), rough=0.7, sheen=0.2)
m_belt, nt, b = principled("Belt", srgb("#121212"), rough=0.52, sheen=0.25); add_weave(nt, b, 300, 0.15)
m_red, _, _ = principled("RankBar", srgb("#B3261E"), rough=0.55, sheen=0.2)

# ------------------------------------------------------------------ webtoon style (optional)
def toon(mat, stops, tone=0.78):
    """Cel shading: flat colour bands from the light, ink-dot screentone in the shadow band."""
    nt = mat.node_tree; nt.nodes.clear(); N = nt.nodes; L = nt.links.new
    out = N.new("ShaderNodeOutputMaterial"); dif = N.new("ShaderNodeBsdfDiffuse")
    s2r = N.new("ShaderNodeShaderToRGB"); ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
    els[1].position, els[1].color = stops[1][0], (*stops[1][1], 1)
    for pos, col in stops[2:]:
        e = els.new(pos); e.color = (*col, 1)
    L(dif.outputs[0], s2r.inputs[0]); L(s2r.outputs["Color"], ramp.inputs["Fac"])
    # screentone: regular dot grid in screen space, only where it is in shadow
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (RES[0] / 7.0, RES[1] / 7.0, 1)
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Randomness"].default_value = 0.0
    dot = N.new("ShaderNodeMath"); dot.operation = "LESS_THAN"; dot.inputs[1].default_value = 0.28
    sh = N.new("ShaderNodeMath"); sh.operation = "LESS_THAN"; sh.inputs[1].default_value = stops[1][0]
    both = N.new("ShaderNodeMath"); both.operation = "MULTIPLY"
    dark = N.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.blend_type = "MULTIPLY"
    dark.inputs["Factor"].default_value = 1.0
    dark.inputs[7].default_value = (tone, tone, tone, 1)
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    em = N.new("ShaderNodeEmission")
    L(tc.outputs["Window"], mp.inputs["Vector"]); L(mp.outputs[0], vo.inputs["Vector"])
    L(vo.outputs["Distance"], dot.inputs[0]); L(s2r.outputs["Color"], sh.inputs[0])
    L(dot.outputs[0], both.inputs[0]); L(sh.outputs[0], both.inputs[1])
    L(ramp.outputs["Color"], dark.inputs[6]); L(both.outputs[0], mix.inputs["Factor"])
    L(ramp.outputs["Color"], mix.inputs[6]); L(dark.outputs[2], mix.inputs[7])
    L(mix.outputs[2], em.inputs["Color"]); L(em.outputs[0], out.inputs["Surface"])

# ------------------------------------------------------------------ ink / woodcut illustration style
def ink(mat, paper, inkc, t_dark=0.10, t_mid=0.22, t_light=0.40, period=6.0, width=0.42, grain=True, invert=False, expo=0.28):
    """Hand-printed look: paper where lit, diagonal hatching in half-shade,
    cross-hatching in shadow, solid ink in the core. invert=True: ink base with paper highlights (black belt)."""
    nt = mat.node_tree; nt.nodes.clear(); N = nt.nodes; L = nt.links.new
    out = N.new("ShaderNodeOutputMaterial"); dif = N.new("ShaderNodeBsdfDiffuse")
    s2r = N.new("ShaderNodeShaderToRGB"); bw = N.new("ShaderNodeRGBToBW")
    L(dif.outputs[0], s2r.inputs[0]); L(s2r.outputs["Color"], bw.inputs[0])
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L(tc.outputs["Window"], sep.inputs[0])
    def mathn(op, a=None, b=None, va=None, vb=None):
        m = N.new("ShaderNodeMath"); m.operation = op
        if a is not None: L(a, m.inputs[0])
        elif va is not None: m.inputs[0].default_value = va
        if b is not None: L(b, m.inputs[1])
        elif vb is not None: m.inputs[1].default_value = vb
        return m.outputs[0]
    X = mathn("MULTIPLY", sep.outputs[0], vb=RES[0] / period)
    Y = mathn("MULTIPLY", sep.outputs[1], vb=RES[1] / period)
    # wobble the lines a little so they read as hand-cut
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 40.0
    L(tc.outputs["Window"], nz.inputs["Vector"])
    wob = mathn("MULTIPLY", nz.outputs["Fac"], vb=0.30)
    d1 = mathn("FRACT", mathn("ADD", mathn("ADD", X, Y), wob))
    d2 = mathn("FRACT", mathn("ADD", mathn("SUBTRACT", X, Y), wob))
    lum = mathn("MULTIPLY", bw.outputs[0], vb=expo)   # bring lit values into 0..1
    def ramp01(x, a, b):     # 0 at a, 1 at b (clamped)
        m = N.new("ShaderNodeMapRange"); m.clamp = True
        L(x, m.inputs["Value"]); m.inputs["From Min"].default_value = a; m.inputs["From Max"].default_value = b
        return m.outputs["Result"]
    if not invert:
        # tonal hatching: line width grows smoothly as it gets darker (no hard blotches)
        t1 = ramp01(lum, t_light, t_mid)                 # 0 lit -> 1 at mid
        t2 = ramp01(lum, t_mid, t_dark)                  # cross-hatch in shadow
        h1 = mathn("LESS_THAN", d1, b=mathn("MULTIPLY", t1, vb=width))
        h2 = mathn("LESS_THAN", d2, b=mathn("MULTIPLY", t2, vb=width * 0.9))
        core = mathn("LESS_THAN", lum, vb=t_dark * 0.6)
        inkmask = mathn("MAXIMUM", core, mathn("MAXIMUM", h1, h2))
    else:
        hi = ramp01(lum, t_light * 0.55, t_light)        # paper strokes only on the brightest parts
        hl = mathn("LESS_THAN", d1, b=mathn("MULTIPLY", hi, vb=width))
        inkmask = mathn("SUBTRACT", va=1.0, b=hl)
    if grain:   # paper tooth: knock random specks out of the ink
        gn = N.new("ShaderNodeTexNoise"); gn.inputs["Scale"].default_value = 900.0; gn.inputs["Detail"].default_value = 2.0
        L(tc.outputs["Window"], gn.inputs["Vector"])
        speck = mathn("GREATER_THAN", gn.outputs["Fac"], vb=0.71)
        inkmask = mathn("MULTIPLY", inkmask, mathn("SUBTRACT", va=1.0, b=speck))
        gn2 = N.new("ShaderNodeTexNoise"); gn2.inputs["Scale"].default_value = 700.0; gn2.inputs["Detail"].default_value = 1.0
        L(tc.outputs["Window"], gn2.inputs["Vector"])
        dots = mathn("GREATER_THAN", gn2.outputs["Fac"], vb=0.77)   # stray ink specks on the paper
        inkmask = mathn("MAXIMUM", inkmask, dots)
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    mix.inputs[6].default_value = (*paper, 1); mix.inputs[7].default_value = (*inkc, 1)
    L(inkmask, mix.inputs["Factor"])
    em = N.new("ShaderNodeEmission"); L(mix.outputs[2], em.inputs["Color"]); L(em.outputs[0], out.inputs["Surface"])

# ------------------------------------------------------------------ mesh utils
def grid_mesh(name, U, V, mat, solid=0.0, subd=2):
    me = bpy.data.meshes.new(name)
    verts = [(0, 0, 0)] * ((U + 1) * (V + 1))
    faces = [(j * (U + 1) + i, j * (U + 1) + i + 1, (j + 1) * (U + 1) + i + 1, (j + 1) * (U + 1) + i)
             for j in range(V) for i in range(U)]
    me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    for p in me.polygons: p.use_smooth = True
    if solid:
        sm = ob.modifiers.new("Thickness", "SOLIDIFY"); sm.thickness = solid; sm.offset = 1.0
    if subd:
        sd = ob.modifiers.new("Smooth", "SUBSURF"); sd.levels = 1; sd.render_levels = subd
    ob["U"], ob["V"] = U, V
    return ob

def set_surface(ob, thetaFn, rOff, vMin=0.0, vMax=1.0, folds=True):
    U, V = ob["U"], ob["V"]; co = []
    for j in range(V + 1):
        v = lerp(vMin, vMax, j / V); y = Y_BOT + v * H
        for i in range(U + 1):
            th = thetaFn(i / U, v)
            r = torsoR(v) + rOff + (fold(th, v) if folds else 0.0)
            x, z = xz(r, th); co.extend(W(x, y, z))
    ob.data.vertices.foreach_set("co", co); ob.data.update()

# ------------------------------------------------------------------ build gi
gA = grid_mesh("Gi_Right", 72, 48, m_gi, 0.012)
gB = grid_mesh("Gi_Left", 72, 48, m_gi, 0.012)
gLA = grid_mesh("Lapel_Right", 8, 48, m_lapel, 0.026)
gLB = grid_mesh("Lapel_Left", 8, 48, m_lapel, 0.026)
gTA = grid_mesh("Tape_Right", 3, 48, m_tape, 0.004, subd=1)
gTB = grid_mesh("Tape_Left", 3, 48, m_tape, 0.004, subd=1)

def update_jacket():
    set_surface(gA, lambda u, v: PI + u * lenA(v), 0.0)
    set_surface(gB, lambda u, v: PI - u * lenB(v), 0.016)
    set_surface(gLA, lambda u, v: PI + lenA(v) - (1 - u) * LAPEL_W / torsoR(v), 0.008, folds=False)
    set_surface(gLB, lambda u, v: PI - lenB(v) + (1 - u) * LAPEL_W / torsoR(v), 0.030, folds=False)
    set_surface(gTA, lambda u, v: PI + lenA(v) - (1 - u) * TAPE_W / torsoR(v), -0.004, folds=False)
    set_surface(gTB, lambda u, v: PI - lenB(v) + (1 - u) * TAPE_W / torsoR(v), 0.012, folds=False)

def sleeve(side):
    bpy.ops.mesh.primitive_cylinder_add(vertices=4, radius=1, depth=1.12, end_fill_type="NOTHING")
    ob = bpy.context.active_object; ob.name = f"Sleeve_{'L' if side < 0 else 'R'}"
    me = ob.data
    for vtx in me.vertices:          # taper: 0.20 at shoulder -> 0.235 at cuff (web radii)
        t = (0.56 - vtx.co.z) / 1.12
        rad = lerp(0.20, 0.235, t)
        vtx.co.x *= rad; vtx.co.y *= rad
        vtx.co.z -= 0.56
    # rotate square section 45deg like the web version
    ob.rotation_euler = (0, 0, PI / 4); bpy.ops.object.transform_apply(rotation=True)
    loc = W(side * 0.62, 0.86, -0.02)
    ob.location = loc
    # web: rot.x = 0.10, rot.z = side*0.40 (web z = blender -Y)
    ob.rotation_mode = "XYZ"
    ob.rotation_euler = (0.10, -side * 0.40, 0)
    ob.data.materials.append(m_gi)
    for p in me.polygons: p.use_smooth = True
    bv = ob.modifiers.new("Soft corners", "BEVEL"); bv.width = 0.05; bv.segments = 3
    sm = ob.modifiers.new("Thickness", "SOLIDIFY"); sm.thickness = 0.012; sm.offset = 1
    sd = ob.modifiers.new("Smooth", "SUBSURF"); sd.levels = 1; sd.render_levels = 2
    # cuff band
    bpy.ops.mesh.primitive_cylinder_add(vertices=4, radius=0.245, depth=0.09, end_fill_type="NOTHING")
    cf = bpy.context.active_object; cf.name = ob.name + "_Cuff"
    cf.rotation_euler = (0, 0, PI / 4); bpy.ops.object.transform_apply(rotation=True)
    cf.location = (0, 0, -1.1); cf.parent = ob
    cf.data.materials.append(m_lapel)
    for p in cf.data.polygons: p.use_smooth = True
    bv = cf.modifiers.new("Soft corners", "BEVEL"); bv.width = 0.05; bv.segments = 3
    sm = cf.modifiers.new("Thickness", "SOLIDIFY"); sm.thickness = 0.02; sm.offset = 1
    return ob
sleeve(-1); sleeve(1)

# ------------------------------------------------------------------ belt (swept box section)
BELT_W, BELT_T = 0.13, 0.014

def catmull(points, n_per=24):
    """Centripetal Catmull-Rom through points, densely sampled."""
    P = [points[0] + (points[0] - points[1])] + list(points) + [points[-1] + (points[-1] - points[-2])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        def tj(ti, a, c): return ti + max((c - a).length, 1e-6) ** 0.5
        t0 = 0; t1 = tj(t0, p0, p1); t2 = tj(t1, p1, p2); t3 = tj(t2, p2, p3)
        for k in range(n_per):
            t = lerp(t1, t2, k / n_per)
            A1 = p0 * ((t1 - t) / (t1 - t0)) + p1 * ((t - t0) / (t1 - t0))
            A2 = p1 * ((t2 - t) / (t2 - t1)) + p2 * ((t - t1) / (t2 - t1))
            A3 = p2 * ((t3 - t) / (t3 - t2)) + p3 * ((t - t2) / (t3 - t2))
            B1 = A1 * ((t2 - t) / (t2 - t0)) + A2 * ((t - t0) / (t2 - t0))
            B2 = A2 * ((t3 - t) / (t3 - t1)) + A3 * ((t - t1) / (t3 - t1))
            out.append(B1 * ((t2 - t) / (t2 - t1)) + B2 * ((t - t1) / (t2 - t1)))
    out.append(points[-1].copy())
    return out

def resample(pts, N):
    d = [0.0]
    for a, b in zip(pts, pts[1:]): d.append(d[-1] + (b - a).length)
    L = d[-1]; res = []; j = 0
    for i in range(N + 1):
        s = L * i / N
        while j < len(d) - 2 and d[j + 1] < s: j += 1
        t = (s - d[j]) / max(d[j + 1] - d[j], 1e-9)
        res.append(pts[j].lerp(pts[j + 1], t))
    return res, L

def sweep(name, pts, mat_idx_fn=None, radial=None, width=BELT_W, thick=BELT_T, cap=True):
    """Box section swept along pts (blender coords). radial(p)->outward dir."""
    bm = bmesh.new(); rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        T = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
        R = radial(p) if radial else Vector((p.x, p.y, 0))
        if R.length < 1e-6: R = Vector((0, -1, 0))
        R.normalize()
        Wd = T.cross(R)
        if Wd.length < 1e-6: Wd = Vector((0, 0, 1))
        Wd.normalize(); Rn = Wd.cross(T).normalized()
        hw, ht = Wd * (width / 2), Rn * (thick / 2)
        rings.append([bm.verts.new(p + hw + ht), bm.verts.new(p - hw + ht),
                      bm.verts.new(p - hw - ht), bm.verts.new(p + hw - ht)])
    for i in range(n - 1):
        a, c = rings[i], rings[i + 1]
        mi = mat_idx_fn(i) if mat_idx_fn else 0
        for k in range(4):
            f = bm.faces.new((a[k], a[(k + 1) % 4], c[(k + 1) % 4], c[k])); f.material_index = mi; f.smooth = True
    if cap and n > 1:
        f = bm.faces.new(rings[0][::-1]); f.material_index = mat_idx_fn(0) if mat_idx_fn else 0
        f = bm.faces.new(rings[-1]); f.material_index = mat_idx_fn(n - 2) if mat_idx_fn else 0
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return me

def belt_object(name):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    bv = ob.modifiers.new("Soft edges", "BEVEL"); bv.width = 0.004; bv.segments = 2; bv.limit_method = "ANGLE"
    return ob

belt_main, belt_tail, knot = belt_object("Belt_Main"), belt_object("Belt_Tail"), belt_object("Belt_Knot")

def swap_mesh(ob, me):
    old = ob.data; ob.data = me
    if len(me.materials) == 0:   # (clearing slots would reset the red face indices)
        me.materials.append(m_belt); me.materials.append(m_red)
    if old and old.users == 0: bpy.data.meshes.remove(old)

def update_belt():
    rW = torsoR(V_WAIST) + 0.068; rB = rW * WZ; y0 = Y_WAIST
    wp, kp, pp, dp = S["wrapP"], S["knotP"], S["pullP"], S["dropP"]
    pts = []; Wn = 64
    for i in range(Wn + 1):
        t = i / Wn; th = 0.02 + t * (2 * TAU - 0.30)   # starts hidden under the knot
        y = y0 + 0.05 * (1 - 2 * ss(0.38, 0.62, t))
        bx, bz = xz(rW + 0.016 * ss(0.38, 0.62, t), th); pts.append(W(bx, y, bz))
    pts += [W(-0.07, y0 + 0.01, rB + 0.035), W(-0.01, y0 + 0.065, rB + 0.07),
            W(0.05, y0, rB + 0.105), W(0.055, y0 - 0.07, rB + 0.1)]
    pulled = [W(0.32, y0 - 0.05, rB + 0.12), W(0.62, y0 - 0.03, rB + 0.11), W(0.92 + 0.12 * pp, y0 - 0.01, rB + 0.07)]
    hang = [W(0.11, y0 - 0.26, rB + 0.11), W(0.17, y0 - 0.52, rB + 0.09), W(0.22, y0 - 0.78, rB + 0.07)]
    pts += [a.lerp(b, dp) for a, b in zip(pulled, hang)]
    dense = catmull(pts)
    N = 560; rs, L = resample(dense, N)
    wrapLen = sum((pts[i] - pts[i - 1]).length for i in range(1, Wn + 1))
    wf = wrapLen / L
    reveal = clamp(wp * wf + kp * (1 - wf))
    cnt = int(reveal * N)

    def red(i):
        fromEnd = (1 - i / N) * L
        return 1 if 0.07 < fromEnd < 0.20 else 0
    if cnt >= 2:
        swap_mesh(belt_main, sweep("Belt_Main", rs[:cnt + 1], red))
    else:
        swap_mesh(belt_main, bpy.data.meshes.new("Belt_Main"))

    # second tail (comes out of the knot to the other side)
    t2p = [W(-0.03, y0 - 0.01, rB + 0.08), W(-0.32, y0 - 0.05, rB + 0.12), W(-0.62, y0 - 0.03, rB + 0.11), W(-0.92 - 0.12 * pp, y0 - 0.01, rB + 0.07)]
    t2h = [W(-0.03, y0 - 0.01, rB + 0.08), W(-0.10, y0 - 0.28, rB + 0.11), W(-0.16, y0 - 0.54, rB + 0.09), W(-0.2, y0 - 0.75, rB + 0.07)]
    tpts = [a.lerp(b, dp) for a, b in zip(t2p, t2h)]
    trs, _ = resample(catmull(tpts), 150)
    tc = int(clamp((kp - 0.3) / 0.7) * 150)
    swap_mesh(belt_tail, sweep("Belt_Tail", trs[:tc + 1]) if tc >= 2 else bpy.data.meshes.new("Belt_Tail"))

    # knot: a horizontal band wrapped around the crossing
    ks = ss(0.35, 1, kp) * (1 - 0.12 * pp + 0.12 * dp)
    if ks > 0.02:
        c = W(0.02, y0 + 0.008, rB + 0.07)
        loop = []
        for k in range(49):
            a = TAU * k / 48
            ry, rz = 0.072 * ks, 0.045 * ks           # web y (height) and z (depth)
            loop.append(c + W(0, ry * math.sin(a), rz * math.cos(a)))
        rad = lambda p, c=c: Vector((0, p.y - c.y, p.z - c.z))
        swap_mesh(knot, sweep("Belt_Knot", loop, radial=rad, width=0.15 * max(ks, .3), cap=False))
    else:
        swap_mesh(knot, bpy.data.meshes.new("Belt_Knot"))

# ------------------------------------------------------------------ lights / world
world = bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]; bg.inputs["Color"].default_value = (*srgb("#171717"), 1)
bg.inputs["Strength"].default_value = 0.35

def area(name, loc, rot, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    return ob
def look(ob, target=(0, 0, 0)):
    d = Vector(target) - ob.location; ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

key = area("Key", W(-2.8, 3.2, 4.2), (0, 0, 0), 900, 3.2, (1.0, 0.96, 0.9)); look(key)
rim = area("Rim", W(3.2, 1.6, -3.0), (0, 0, 0), 650, 2.0, (0.72, 0.8, 1.0)); look(rim)
rim2 = area("Rim2", W(-3.0, 0.8, -2.6), (0, 0, 0), 300, 2.0, (1, 1, 1)); look(rim2)
fill = area("Fill", W(2.4, -1.0, 3.6), (0, 0, 0), 140, 4.0); look(fill)
top = area("Top", W(0, 4.0, 0.6), (0, 0, 0), 260, 2.5); look(top)

# ------------------------------------------------------------------ camera
cam_data = bpy.data.cameras.new("Camera"); cam = bpy.data.objects.new("Camera", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam_data.sensor_fit = "VERTICAL"; cam_data.angle_y = math.radians(32)
cam_data.clip_start = 0.05; cam_data.clip_end = 50
cam_data.dof.use_dof = True

CAM = [  # progress, position, target   (web coords, same as the draft)
    (0.00, (0, 0.15, 6.4), (0, -0.05, 0)),
    (0.10, (0, 0.10, 5.6), (0, -0.05, 0)),
    (0.30, (0.7, 0.25, 3.7), (0, 0.05, 0)),
    (0.50, (-1.9, -0.1, 2.7), (0, -0.35, 0)),
    (0.66, (-0.5, -0.25, 1.75), (0, -0.42, 0)),
    (0.75, (0.15, -0.36, 1.85), (0, -0.45, 0)),
    (0.81, (0.2, -0.58, 2.6), (0, -0.62, 0)),
    (0.88, (0, -0.25, 3.0), (0, -0.4, 0)),
    (1.00, (0, 0.0, 4.6), (0, -0.2, 0)),
]
if args.aspect == "desktop":
    RES = (1600, 900); camK = 1.0
else:
    RES = (720, 1280); a = 720 / 1280; camK = clamp(1.25 / a, 1, 2.4) * 0.82 + 0.18

def camera_at(p):
    for i in range(len(CAM) - 1):
        p0, a0, t0 = CAM[i]; p1, a1, t1 = CAM[i + 1]
        if p <= p1 or i == len(CAM) - 2:
            t = ss(p0, p1, p)
            pos = Vector(a0).lerp(Vector(a1), t); tgt = Vector(t0).lerp(Vector(t1), t)
            pos = (pos - tgt) * camK + tgt
            P, T = W(*pos), W(*tgt)
            cam.location = P
            cam.rotation_euler = (T - P).to_track_quat("-Z", "Y").to_euler()
            cam_data.dof.focus_distance = (T - P).length
            close = 1 - clamp(((T - P).length - 1.8) / 3.0)
            cam_data.dof.aperture_fstop = lerp(8.0, 2.4, close)
            return

# ------------------------------------------------------------------ render settings
r = scene.render
r.resolution_x, r.resolution_y = RES; r.resolution_percentage = 100
r.film_transparent = True
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"
r.image_settings.compression = 30
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass

if args.engine == "cycles":
    r.engine = "CYCLES"; scene.cycles.samples = args.samples; scene.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "CUDA"; prefs.get_devices()
        for d in prefs.devices: d.use = True
        scene.cycles.device = "GPU"
    except Exception as e:
        print("GPU setup failed:", e)
else:
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try: r.engine = eng; break
        except TypeError: continue
    ee = scene.eevee
    for attr, val in (("taa_render_samples", args.samples), ("use_raytracing", True),
                      ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                      ("use_gtao", True), ("gtao_distance", 0.4)):
        if hasattr(ee, attr):
            try: setattr(ee, attr, val)
            except Exception: pass
    if hasattr(ee, "ray_tracing_options"):
        try: ee.ray_tracing_options.resolution_scale = "1"
        except Exception: pass

if args.style == "toon":
    if args.gi in ("white", "tkd"):
        toon(m_gi,    [(0.0, srgb("#AEB4C2")), (0.16, srgb("#D9DCE3")), (0.42, srgb("#FBFAF6"))])
        if args.gi == "white":
            toon(m_lapel, [(0.0, srgb("#B4BAC6")), (0.16, srgb("#DEE1E7")), (0.42, srgb("#FFFFFF"))])
        else:  # taekwondo dobok: black V collar
            toon(m_lapel, [(0.0, srgb("#050505")), (0.22, srgb("#151515")), (0.62, srgb("#3A3A3A"))], tone=1.0)
    else:
        toon(m_gi,    [(0.0, srgb("#0F2347")), (0.16, srgb("#1A3C78")), (0.42, srgb("#2A5AA8"))], tone=0.7)
        toon(m_lapel, [(0.0, srgb("#132B55")), (0.16, srgb("#21478A")), (0.42, srgb("#3466B5"))], tone=0.7)
        toon(m_tape,  [(0.0, srgb("#B9BDC6")), (0.25, srgb("#F4F2EC"))], tone=0.9)
    toon(m_tape,  [(0.0, srgb("#12305C")), (0.25, srgb("#1E4A8C"))], tone=0.85)
    toon(m_belt,  [(0.0, srgb("#050505")), (0.22, srgb("#161616")), (0.62, srgb("#4A4A4A"))], tone=1.0)
    toon(m_red,   [(0.0, srgb("#7E1A14")), (0.22, srgb("#C42B22"))], tone=1.0)
    scene.view_settings.view_transform = "Standard"
    try: scene.view_settings.look = "None"
    except Exception: pass
    cam_data.dof.use_dof = False
    r.use_freestyle = True; r.line_thickness_mode = "ABSOLUTE"
    r.line_thickness = 2.4 if args.aspect == "desktop" else 2.0
    fs = scene.view_layers[0].freestyle_settings
    fs.crease_angle = math.radians(150)
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new("Ink")
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.new("InkStyle")
    ls.select_by_visibility = True; ls.visibility = "VISIBLE"
    for k in ("select_silhouette", "select_border", "select_crease", "select_external_contour"):
        setattr(ls, k, True)
    ls.linestyle.color = srgb("#141414"); ls.linestyle.thickness = 1.0

if args.style == "ink":
    PAPER, INK = srgb("#F0EDE5"), srgb("#111111")
    ink(m_gi, PAPER, INK, t_dark=0.16, t_mid=0.32, t_light=0.52)
    ink(m_lapel, srgb("#F6F3EC"), INK, t_dark=0.12, t_mid=0.24, t_light=0.42)
    ink(m_tape, srgb("#1E4A8C"), INK, t_dark=0.05, t_mid=0.12, t_light=0.25)
    ink(m_belt, PAPER, INK, t_light=0.85, period=7.0, width=0.28, invert=True)
    ink(m_red, srgb("#C0291F"), INK, t_dark=0.04, t_mid=0.10, t_light=0.18, grain=False)
    scene.view_settings.view_transform = "Standard"
    try: scene.view_settings.look = "None"
    except Exception: pass
    cam_data.dof.use_dof = False
    r.use_freestyle = True; r.line_thickness_mode = "ABSOLUTE"
    r.line_thickness = 3.2 if args.aspect == "desktop" else 2.6
    fs = scene.view_layers[0].freestyle_settings
    fs.crease_angle = math.radians(145)
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new("Ink")
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.new("InkStyle")
    ls.select_by_visibility = True; ls.visibility = "VISIBLE"
    for k in ("select_silhouette", "select_border", "select_crease", "select_external_contour"):
        setattr(ls, k, True)
    sty = ls.linestyle; sty.color = INK; sty.thickness = 1.0
    for m_, c_ in ((m_gi, INK), (m_lapel, INK), (m_tape, INK), (m_red, INK), (m_belt, srgb("#8C8A85"))):
        m_.line_color = (*c_, 1)
    try:
        cm = sty.color_modifiers.new("Per material", "MATERIAL"); cm.material_attribute = "LINE"; cm.blend = "MIX"; cm.influence = 1.0
    except Exception as e:
        print("material line colour skipped:", e)
    for attr in ("use_raytracing", "use_gtao"):
        if hasattr(scene.eevee, attr): setattr(scene.eevee, attr, False)
    try:   # brush feel: tapered, slightly wobbly strokes
        sty.thickness_modifiers.new("Taper", "ALONG_STROKE")
        sty.thickness_modifiers.new("Brush", "CALLIGRAPHY").thickness_max = 4.5
        g = sty.geometry_modifiers.new("Wobble", "PERLIN_NOISE_1D"); g.amplitude = 1.6; g.frequency = 12
    except Exception as e:
        print("linestyle extras skipped:", e)

# ------------------------------------------------------------------ state per progress
jacket_objs = [o for o in scene.objects if o.type == "MESH" and o.parent is None]
root = bpy.data.objects.new("GI_ROOT", None); scene.collection.objects.link(root)
for o in jacket_objs: o.parent = root

def set_progress(p):
    S["openA"] = 1 - ss(0.09, 0.21, p)
    S["openB"] = 1 - ss(0.17, 0.30, p)
    S["wrapP"] = ss(0.31, 0.54, p)
    S["knotP"] = ss(0.55, 0.70, p)
    S["pullP"] = ss(0.70, 0.76, p) * (1 - ss(0.78, 0.84, p))
    S["tight"] = ss(0.71, 0.77, p)
    S["dropP"] = ss(0.76, 0.83, p)
    update_jacket(); update_belt()
    root.rotation_euler = (0, 0, lerp(-0.32, 0.0, ss(0.0, 0.2, p)))   # slow turn-in at the start
    camera_at(p)

def render_to(path):
    r.filepath = path; bpy.ops.render.render(write_still=True)

# ------------------------------------------------------------------ run
if args.mode == "blend":
    set_progress(args.p)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
elif args.mode == "test":
    for ps in args.tests.split(","):
        p = float(ps); set_progress(p)
        render_to(os.path.join(OUT, f"test_{p:.2f}.png")); print("rendered", p)
    set_progress(0.8)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
else:
    for f in range(args.start, args.frames):
        p = args.pmax * f / (args.frames - 1)
        set_progress(p)
        render_to(os.path.join(OUT, f"f_{f:03d}.png")); print(f"frame {f}/{args.frames} p={p:.3f}", flush=True)
