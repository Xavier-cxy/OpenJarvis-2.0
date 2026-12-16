"""make3d tool - build a simple 3D model (.glb) from primitive parts and show it on the board.

Pure Python, no extra dependencies.  Each part becomes its own mesh so the board's
'explode' works.  Files go to <BAREHANDS_DIR>/media/holo (blue hologram) or
<BAREHANDS_DIR>/media/models (solid colors).
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

_SHAPES = ("box", "sphere", "cylinder", "cone", "pyramid", "wedge", "torus")
_MAX_PARTS = 60
Vec = Tuple[float, float, float]


# ---------------------------------------------------------------- geometry
def _unit_mesh(shape: str):
    """Return (vertices, normals, triangles) of a unit shape centred on the origin (Y up)."""
    V: List[Vec] = []
    N: List[Vec] = []
    T: List[Tuple[int, int, int]] = []

    def quad(a, b, c, d, n):
        i = len(V)
        for p in (a, b, c, d):
            V.append(p)
            N.append(n)
        T.extend([(i, i + 1, i + 2), (i, i + 2, i + 3)])

    def face(*points):
        a, b, c = points[:3]
        u = tuple(y - x for x, y in zip(a, b))
        w = tuple(y - x for x, y in zip(a, c))
        normal = tuple(u[i - 2] * w[i - 1] - u[i - 1] * w[i - 2] for i in range(3))
        length = math.hypot(*normal)
        normal = tuple(x / length for x in normal)
        offset = len(V)
        V.extend(points)
        N.extend([normal] * len(points))
        T.extend((offset, offset + i, offset + i + 1) for i in range(1, len(points) - 1))

    if shape == "box":
        h = 0.5
        quad((-h, -h, h), (h, -h, h), (h, h, h), (-h, h, h), (0, 0, 1))
        quad((h, -h, -h), (-h, -h, -h), (-h, h, -h), (h, h, -h), (0, 0, -1))
        quad((h, -h, h), (h, -h, -h), (h, h, -h), (h, h, h), (1, 0, 0))
        quad((-h, -h, -h), (-h, -h, h), (-h, h, h), (-h, h, -h), (-1, 0, 0))
        quad((-h, h, h), (h, h, h), (h, h, -h), (-h, h, -h), (0, 1, 0))
        quad((-h, -h, -h), (h, -h, -h), (h, -h, h), (-h, -h, h), (0, -1, 0))
    elif shape in ("pyramid", "wedge"):
        a, b = (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5)
        c, d = (0.5, -0.5, -0.5), (-0.5, -0.5, -0.5)
        face(d, c, b, a)
        if shape == "pyramid":
            top = (0, 0.5, 0)
            for start, end in ((a, b), (b, c), (c, d), (d, a)):
                face(start, end, top)
        else:
            left, right = (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5)
            face(a, b, right, left)
            face(b, c, right)
            face(c, d, left, right)
            face(d, a, left)
    elif shape == "torus":
        segments, sides = 32, 12
        for i in range(segments):
            angle = math.tau * i / segments
            ca, sa = math.cos(angle), math.sin(angle)
            for j in range(sides):
                turn = math.tau * j / sides
                ct, st = math.cos(turn), math.sin(turn)
                radius = 0.35 + 0.15 * ct
                V.append((radius * ca, 0.5 * st, radius * sa))
                normal = (ct * ca / 0.15, st / 0.5, ct * sa / 0.15)
                length = math.hypot(*normal)
                N.append(tuple(value / length for value in normal))
                a = i * sides + j
                b = ((i + 1) % segments) * sides + j
                c = ((i + 1) % segments) * sides + (j + 1) % sides
                d = i * sides + (j + 1) % sides
                T.extend([(a, d, b), (d, c, b)])
    elif shape == "sphere":
        lat, lon = 14, 24
        for i in range(lat + 1):
            th = math.pi * i / lat
            for j in range(lon + 1):
                ph = 2 * math.pi * j / lon
                n = (math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph))
                V.append((n[0] * 0.5, n[1] * 0.5, n[2] * 0.5))
                N.append(n)
        for i in range(lat):
            for j in range(lon):
                a = i * (lon + 1) + j
                b = a + lon + 1
                if i > 0:
                    T.append((a, a + 1, b))
                if i < lat - 1:
                    T.append((a + 1, b + 1, b))
    else:  # cylinder / cone
        seg = 28
        top_r = 0.5 if shape == "cylinder" else 0.0
        slope = 0.5 / 1.0 if shape == "cone" else 0.0
        for j in range(seg + 1):
            ph = 2 * math.pi * j / seg
            c, s = math.cos(ph), math.sin(ph)
            n = (c, slope, s)
            ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
            n = (n[0] / ln, n[1] / ln, n[2] / ln)
            V.append((0.5 * c, -0.5, 0.5 * s)); N.append(n)
            V.append((top_r * c, 0.5, top_r * s)); N.append(n)
        for j in range(seg):
            a = j * 2
            T.append((a, a + 1, a + 2))
            if shape == "cylinder":
                T.append((a + 1, a + 3, a + 2))
        for y, ny in ((-0.5, -1.0), (0.5, 1.0)):
            if y > 0 and shape == "cone":
                continue
            c0 = len(V)
            V.append((0, y, 0)); N.append((0, ny, 0))
            for j in range(seg + 1):
                ph = 2 * math.pi * j / seg
                r = 0.5 if y < 0 else top_r
                V.append((r * math.cos(ph), y, r * math.sin(ph))); N.append((0, ny, 0))
            for j in range(seg):
                if ny > 0:
                    T.append((c0, c0 + 2 + j, c0 + 1 + j))
                else:
                    T.append((c0, c0 + 1 + j, c0 + 2 + j))
    return V, N, T


def _rot(deg: List[float]):
    rx, ry, rz = (math.radians(d) for d in deg)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    mx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    my = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    mz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    return mul(mz, mul(my, mx))


def _apply(m, v):
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def _hex(color: str) -> List[float]:
    c = str(color or "#9fe8ff").strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        c = "9fe8ff"
    return [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [1.0]


def _num3(value, default) -> List[float]:
    try:
        out = [float(x) for x in value]
        if len(out) == 3 and all(math.isfinite(x) for x in out):
            return out
    except (TypeError, ValueError):
        pass
    return list(default)


def build_glb(parts: List[Dict[str, Any]]) -> bytes:
    if not parts or any(not isinstance(part, dict) for part in parts):
        raise ValueError("parts must contain one or more objects")
    baked = []
    for p in parts:
        shape = str(p.get("shape", "box"))
        if shape not in _SHAPES:
            raise ValueError(f"unknown shape {shape!r}; use {', '.join(_SHAPES)}")
        size = [max(abs(x), 0.01) for x in _num3(p.get("size"), (1, 1, 1))]
        pos = _num3(p.get("position"), (0, 0, 0))
        rot = _rot(_num3(p.get("rotation"), (0, 0, 0)))
        V, N, T = _unit_mesh(shape)
        V2 = []
        for v in V:
            s = (v[0] * size[0], v[1] * size[1], v[2] * size[2])
            r = _apply(rot, s)
            V2.append((r[0] + pos[0], r[1] + pos[1], r[2] + pos[2]))
        N2 = []
        for n in N:
            r = _apply(rot, tuple(component / scale for component, scale in zip(n, size)))
            ln = math.sqrt(sum(c * c for c in r)) or 1.0
            N2.append((r[0] / ln, r[1] / ln, r[2] / ln))
        baked.append((V2, N2, T, _hex(p.get("color"))))

    allv = [v for b in baked for v in b[0]]
    lo = [min(v[i] for v in allv) for i in range(3)]
    hi = [max(v[i] for v in allv) for i in range(3)]
    ctr = [(lo[i] + hi[i]) / 2 for i in range(3)]
    ext = max(hi[i] - lo[i] for i in range(3)) or 1.0
    k = 1.0 / ext

    blob = bytearray()
    views, accessors, meshes, nodes, materials = [], [], [], [], []

    def add_view(data: bytes, target: int) -> int:
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        return len(views) - 1

    for idx, (V, N, T, rgba) in enumerate(baked):
        pos = [((v[0] - ctr[0]) * k, (v[1] - ctr[1]) * k, (v[2] - ctr[2]) * k) for v in V]
        pv = add_view(b"".join(struct.pack("<3f", *v) for v in pos), 34962)
        nv = add_view(b"".join(struct.pack("<3f", *n) for n in N), 34962)
        iv = add_view(b"".join(struct.pack("<3I", *t) for t in T), 34963)
        base = len(accessors)
        accessors.append({"bufferView": pv, "componentType": 5126, "count": len(pos), "type": "VEC3",
                          "min": [min(v[i] for v in pos) for i in range(3)],
                          "max": [max(v[i] for v in pos) for i in range(3)]})
        accessors.append({"bufferView": nv, "componentType": 5126, "count": len(N), "type": "VEC3"})
        accessors.append({"bufferView": iv, "componentType": 5125, "count": len(T) * 3, "type": "SCALAR"})
        materials.append({"pbrMetallicRoughness": {"baseColorFactor": rgba, "metallicFactor": 0.1,
                                                   "roughnessFactor": 0.6}})
        meshes.append({"primitives": [{"attributes": {"POSITION": base, "NORMAL": base + 1},
                                       "indices": base + 2, "material": idx}]})
        nodes.append({"mesh": idx, "name": f"part{idx + 1}"})

    gltf = {
        "asset": {"version": "2.0", "generator": "openjarvis-make3d"},
        "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes, "meshes": meshes, "materials": materials,
        "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    total = 12 + 8 + len(js) + 8 + len(blob)
    return (struct.pack("<III", 0x46546C67, 2, total)
            + struct.pack("<II", len(js), 0x4E4F534A) + js
            + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


# -------------------------------------------------------------------- tool
@ToolRegistry.register("make3d")
class Make3DTool(BaseTool):
    tool_id = "make3d"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="make3d",
            description=(
                "Build a simple 3D model from primitive parts and show it on the hologram board. "
                "Use it when the user asks you to make, draw or build something in 3D. Describe the "
                "object as 'parts'. Each part has: shape (box, sphere, cylinder, cone, pyramid, wedge or torus), position "
                "[x,y,z], size [x,y,z] and color (hex like #ff8800). Y is up; the ground is y=0. "
                "A cylinder or cone stands upright; rotation [x,y,z] in degrees tips it. Example "
                "house: box size [2,1.2,2] at [0,0.6,0] + cone size [2.6,1,2.6] at [0,1.7,0]. "
                "Use 3 to 25 parts and give each a color. style 'holo' shows a blue hologram, "
                "'solid' keeps the colors."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Short name, letters and numbers."},
                    "parts": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "shape": {"type": "string", "enum": list(_SHAPES)},
                                "position": {"type": "array", "items": {"type": "number"}},
                                "size": {"type": "array", "items": {"type": "number"}},
                                "rotation": {"type": "array", "items": {"type": "number"}},
                                "color": {"type": "string"},
                            },
                            "required": ["shape"],
                        },
                    },
                    "style": {"type": "string", "enum": ["holo", "solid"]},
                },
                "required": ["name", "parts"],
            },
            category="board",
            timeout_seconds=20.0,
        )

    def execute(self, **params: Any) -> ToolResult:
        parts = params.get("parts")
        if not isinstance(parts, list) or not parts:
            return ToolResult(tool_name="make3d", success=False, content="parts must be a non-empty list.")
        if len(parts) > _MAX_PARTS:
            return ToolResult(tool_name="make3d", success=False, content=f"Too many parts (max {_MAX_PARTS}).")
        name = re.sub(r"[^a-z0-9_-]+", "-", str(params.get("name", "model")).lower()).strip("-")[:40] or "model"
        style = "solid" if params.get("style") == "solid" else "holo"
        try:
            data = build_glb(parts)
        except (ValueError, TypeError, OverflowError, struct.error) as exc:
            return ToolResult(tool_name="make3d", success=False, content=f"Could not build the model: {exc}")
        folder_name = "models" if style == "solid" else "holo"
        root = Path(os.environ.get("BAREHANDS_DIR", "~/barehands")).expanduser()
        folder = root / "media" / folder_name
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{name}.glb").write_bytes(data)
        except OSError as exc:
            return ToolResult(tool_name="make3d", success=False, content=f"Cannot save the model: {exc}")
        src = f"{folder_name}/{name}.glb"
        url = os.environ.get("BAREHANDS_URL", "http://127.0.0.1:8794").rstrip("/")
        req = urllib.request.Request(url + "/cmd", data=json.dumps({"a": "hand", "src": src}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                ok = resp.status == 204
            note = "the board did not accept it"
        except urllib.error.HTTPError as exc:
            ok = False
            note = f"the board rejected it (HTTP {exc.code})"
        except (urllib.error.URLError, OSError):
            return ToolResult(tool_name="make3d", success=False,
                              content=f"Saved {src}, but the board is not running. Start it with: "
                                      "cd ~/barehands && python3 server.py")
        if ok:
            return ToolResult(tool_name="make3d", success=True,
                              content=f"Built '{name}' ({len(parts)} parts) and sent it to the board.")
        return ToolResult(tool_name="make3d", success=False, content=f"Saved {src}, but {note}.")


__all__ = ["Make3DTool", "build_glb"]
