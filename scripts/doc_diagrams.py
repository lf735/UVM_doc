"""
Modern vector SVG diagrams for UVM 1.2 Reference Documentation.
Replaces the legacy low-resolution Accellera uvm_ref_*.gif diagrams with
crisp, readable, high-DPI UML & architecture SVGs.
"""

import html as _html
from typing import Callable, Dict, List, Optional, Tuple


class SvgCanvas:
    """Layered SVG builder for clean, modern UML and architecture diagrams."""

    FONT_SANS = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
    FONT_MONO = "'JetBrains Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace"

    THEMES = {
        "core": {
            "fill": "#eff6ff",
            "stroke": "#3b82f6",
            "text": "#1e3a8a",
            "header_fill": "#dbeafe",
            "divider": "#bfdbfe",
        },
        "uvm": {
            "fill": "#ffffff",
            "stroke": "#64748b",
            "text": "#0f172a",
            "header_fill": "#f8fafc",
            "divider": "#e2e8f0",
        },
        "user": {
            "fill": "#1e293b",
            "stroke": "#0f172a",
            "text": "#f8fafc",
            "header_fill": "#334155",
            "divider": "#475569",
        },
        "tool": {
            "fill": "#f0fdf4",
            "stroke": "#16a34a",
            "text": "#14532d",
            "header_fill": "#dcfce7",
            "divider": "#bbf7d0",
        },
        "dashed": {
            "fill": "#f8fafc",
            "stroke": "#64748b",
            "text": "#0f172a",
            "header_fill": "#f1f5f9",
            "divider": "#cbd5e1",
            "dasharray": "6 4",
        },
    }

    def __init__(self, width: int, height: int, title: str):
        self.width = width
        self.height = height
        self.title = title
        self.containers: List[str] = []
        self._edge_specs: List[dict] = []
        self._overlay_specs: List[dict] = []
        self.nodes: List[str] = []
        self.overlays: List[str] = []
        self.labels: List[str] = []

    def add_container(self, raw_svg: str) -> None:
        self.containers.append(raw_svg)

    def add_overlay(self, raw_svg: str) -> None:
        self.overlays.append(raw_svg)

    def heading(self, text: str, x: Optional[float] = None, y: float = 26) -> None:
        cx = x if x is not None else self.width / 2
        self.labels.append(
            f'<text x="{cx}" y="{y}" text-anchor="middle" '
            f'font-family="{self.FONT_SANS}" font-size="15.5" font-weight="700" '
            f'fill="#0f172a" letter-spacing="-0.01em">{_html.escape(text)}</text>'
        )

    def node(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        kind: str = "uvm",
        template: Optional[str] = None,
        methods: Optional[List[str]] = None,
        sublabel: Optional[str] = None,
        header_top: bool = False,
    ) -> None:
        theme = self.THEMES[kind]
        dash = f' stroke-dasharray="{theme["dasharray"]}"' if "dasharray" in theme else ""
        rx = 7
        parts: List[str] = []

        if methods:
            header_h = 32
            min_h = header_h + 17 + max(0, len(methods) - 1) * 16 + 14
            h = max(h, min_h)
            parts.append(
                f'<g filter="url(#uml-shadow)">'
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                f'fill="{theme["fill"]}" stroke="{theme["stroke"]}" stroke-width="1.5"{dash}/>'
                f'<path d="M {x} {y + rx} Q {x} {y} {x + rx} {y} L {x + w - rx} {y} '
                f'Q {x + w} {y} {x + w} {y + rx} L {x + w} {y + header_h} L {x} {y + header_h} Z" '
                f'fill="{theme["header_fill"]}"/>'
                f'<line x1="{x}" y1="{y + header_h}" x2="{x + w}" y2="{y + header_h}" '
                f'stroke="{theme["divider"]}" stroke-width="1.2"/>'
                f'<text x="{x + w / 2}" y="{y + 21}" text-anchor="middle" '
                f'font-family="{self.FONT_MONO}" font-size="12" font-weight="700" '
                f'fill="{theme["text"]}">{_html.escape(label)}</text>'
            )
            my = y + header_h + 17
            for m in methods:
                parts.append(
                    f'<text x="{x + 12}" y="{my}" text-anchor="start" '
                    f'font-family="{self.FONT_MONO}" font-size="11" '
                    f'fill="#334155">{_html.escape(m)}</text>'
                )
                my += 16
            parts.append("</g>")
        else:
            parts.append(
                f'<g filter="url(#uml-shadow)">'
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                f'fill="{theme["fill"]}" stroke="{theme["stroke"]}" stroke-width="1.5"{dash}/>'
            )
            if sublabel:
                parts.append(
                    f'<text x="{x + w / 2}" y="{y + h / 2 - 4}" text-anchor="middle" '
                    f'font-family="{self.FONT_MONO}" font-size="12" font-weight="600" '
                    f'fill="{theme["text"]}">{_html.escape(label)}</text>'
                    f'<text x="{x + w / 2}" y="{y + h / 2 + 12}" text-anchor="middle" '
                    f'font-family="{self.FONT_MONO}" font-size="11" '
                    f'fill="{theme["text"]}" opacity="0.85">{_html.escape(sublabel)}</text>'
                )
            elif header_top:
                parts.append(
                    f'<text x="{x + w / 2}" y="{y + 22}" text-anchor="middle" '
                    f'font-family="{self.FONT_MONO}" font-size="12" font-weight="700" '
                    f'fill="{theme["text"]}">{_html.escape(label)}</text>'
                    f'<line x1="{x}" y1="{y + 32}" x2="{x + w}" y2="{y + 32}" '
                    f'stroke="{theme["divider"]}" stroke-width="1.2"/>'
                )
            else:
                parts.append(
                    f'<text x="{x + w / 2}" y="{y + h / 2 + 4.5}" text-anchor="middle" '
                    f'font-family="{self.FONT_MONO}" font-size="12" font-weight="600" '
                    f'fill="{theme["text"]}">{_html.escape(label)}</text>'
                )
            parts.append("</g>")

        if template:
            tw = max(26, len(template) * 6.8 + 12)
            th = 17
            tx = x + w - tw + 6
            ty = y - 10
            parts.append(
                f'<rect x="{tx}" y="{ty}" width="{tw}" height="{th}" rx="4" '
                f'fill="#fef3c7" stroke="#d97706" stroke-width="1.2" stroke-dasharray="3.5 2"/>'
                f'<text x="{tx + tw / 2}" y="{ty + 12}" text-anchor="middle" '
                f'font-family="{self.FONT_MONO}" font-size="10" font-weight="700" '
                f'fill="#92400e">{_html.escape(template)}</text>'
            )

        self.nodes.append("\n".join(parts))

    def line(
        self,
        points: List[Tuple[float, float]],
        kind: str = "inherit",
        dashed: bool = False,
        color: Optional[str] = None,
        overlay: bool = False,
    ) -> None:
        spec = {
            "points": points,
            "kind": kind,
            "dashed": dashed,
            "color": color,
        }
        if overlay:
            self._overlay_specs.append(spec)
        else:
            self._edge_specs.append(spec)

    @staticmethod
    def _compile_edges(specs: List[dict], jump_r: float = 4.5) -> List[str]:
        """Compile edge polylines into SVG <path> elements, inserting semicircular jumps at crossings."""
        # Collect all vertical segments: (x, y_min, y_max, edge_index)
        v_segs: List[Tuple[float, float, float, int]] = []
        for idx, spec in enumerate(specs):
            pts = spec["points"]
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                if abs(x1 - x2) < 0.5 and abs(y1 - y2) > 0.5:
                    v_segs.append((x1, min(y1, y2), max(y1, y2), idx))

        compiled: List[str] = []
        for idx, spec in enumerate(specs):
            pts = spec["points"]
            kind = spec["kind"]
            dashed = spec["dashed"]
            color = spec["color"]

            dash = ' stroke-dasharray="5 3.5"' if dashed else ""
            if kind == "inherit":
                c = color or "#3b82f6"
                marker = ' marker-end="url(#uml-inherit)"'
            elif kind == "assoc":
                c = color or "#475569"
                marker = ' marker-end="url(#uml-arrow)"'
            elif kind == "assoc-blue":
                c = color or "#3b82f6"
                marker = ' marker-end="url(#uml-arrow-blue)"'
            elif kind == "bidir":
                c = color or "#3b82f6"
                marker = ' marker-start="url(#uml-arrow-blue-start)" marker-end="url(#uml-arrow-blue)"'
            elif kind == "comp":
                c = color or "#334155"
                marker = ' marker-start="url(#uml-diamond)"'
            elif kind == "comp-arrow":
                c = color or "#334155"
                marker = ' marker-start="url(#uml-diamond)" marker-end="url(#uml-arrow)"'
            else:
                c = color or "#64748b"
                marker = ""

            d_parts: List[str] = [f"M {pts[0][0]} {pts[0][1]}"]
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                if abs(y1 - y2) < 0.5 and abs(x1 - x2) > jump_r * 2 + 2:
                    hy = y1
                    xmin, xmax = min(x1, x2), max(x1, x2)
                    jumps = sorted(
                        {
                            vx
                            for vx, vy_min, vy_max, v_idx in v_segs
                            if v_idx != idx
                            and (xmin + jump_r + 1.5) < vx < (xmax - jump_r - 1.5)
                            and (vy_min + 2.0) < hy < (vy_max - 2.0)
                        },
                        reverse=(x2 < x1),
                    )
                    last_x = x1
                    for jx in jumps:
                        if x2 > x1:
                            if jx - jump_r < last_x:
                                continue
                            d_parts.append(f"L {jx - jump_r} {hy}")
                            d_parts.append(f"A {jump_r} {jump_r} 0 0 1 {jx + jump_r} {hy}")
                            last_x = jx + jump_r
                        else:
                            if jx + jump_r > last_x:
                                continue
                            d_parts.append(f"L {jx + jump_r} {hy}")
                            d_parts.append(f"A {jump_r} {jump_r} 0 0 0 {jx - jump_r} {hy}")
                            last_x = jx - jump_r
                d_parts.append(f"L {x2} {y2}")

            compiled.append(
                f'<path d="{" ".join(d_parts)}" fill="none" stroke="{c}" '
                f'stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"{dash}{marker}/>'
            )
        return compiled

    def label(
        self,
        x: float,
        y: float,
        text: str,
        anchor: str = "middle",
        size: float = 10.5,
        color: str = "#475569",
        mono: bool = False,
        bold: bool = False,
        halo: bool = False,
    ) -> None:
        font = self.FONT_MONO if mono else self.FONT_SANS
        weight = "700" if bold else "500"
        halo_style = (
            ' style="paint-order:stroke;stroke:#ffffff;stroke-width:3.5px;stroke-linejoin:round;"'
            if halo
            else ""
        )
        self.labels.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" '
            f'font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}"{halo_style}>{_html.escape(text)}</text>'
        )

    def note_box(self, x: float, y: float, w: float, h: float, lines: List[str]) -> None:
        parts = [
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" '
            f'fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>'
        ]
        ly = y + 17
        for ln in lines:
            parts.append(
                f'<text x="{x + 10}" y="{ly}" text-anchor="start" '
                f'font-family="{self.FONT_MONO}" font-size="10.5" font-weight="500" '
                f'fill="#334155">{_html.escape(ln)}</text>'
            )
            ly += 15
        self.labels.append("\n".join(parts))

    def render(self) -> str:
        defs = """<defs>
  <filter id="uml-shadow" x="-6%" y="-6%" width="112%" height="116%">
    <feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.06"/>
  </filter>
  <marker id="uml-inherit" viewBox="0 0 10 10" refX="9.5" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M 1 1.2 L 9.2 5 L 1 8.8 Z" fill="#ffffff" stroke="#3b82f6" stroke-width="1.5"/>
  </marker>
  <marker id="uml-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7.5" markerHeight="7.5" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M 1 1.8 L 8.8 5 L 1 8.2 Z" fill="#475569"/>
  </marker>
  <marker id="uml-arrow-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7.5" markerHeight="7.5" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M 1 1.8 L 8.8 5 L 1 8.2 Z" fill="#3b82f6"/>
  </marker>
  <marker id="uml-arrow-blue-start" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7.5" markerHeight="7.5" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M 9 1.8 L 1.2 5 L 9 8.2 Z" fill="#3b82f6"/>
  </marker>
  <marker id="uml-diamond" viewBox="0 0 14 10" refX="1" refY="5" markerWidth="11" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
    <path d="M 1 5 L 6.5 1.5 L 12 5 L 6.5 8.5 Z" fill="#1e293b" stroke="#1e293b" stroke-width="1"/>
  </marker>
</defs>"""
        edges = self._compile_edges(self._edge_specs)
        overlay_edges = self._compile_edges(self._overlay_specs)
        all_layers = self.containers + edges + self.nodes + overlay_edges + self.overlays + self.labels
        body = "\n".join(all_layers)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}" role="img" '
            f'aria-label="{_html.escape(self.title)}" style="max-width:100%;height:auto;display:block;">\n'
            f'{defs}\n'
            f'<rect width="{self.width}" height="{self.height}" fill="#ffffff" rx="6"/>\n'
            f'{body}\n'
            f'</svg>'
        )


# ---------------------------------------------------------------------------
# 21 Modern UVM Reference Diagrams
# ---------------------------------------------------------------------------

def _build_root() -> str:
    c = SvgCanvas(450, 185, "UVM Root Class Relationships")
    c.heading("UVM Root", y=24)
    c.node(28, 48, 150, 36, "uvm_root", kind="dashed")
    c.node(272, 48, 150, 36, "uvm_phase", kind="core")
    c.node(28, 130, 150, 36, "uvm_component", kind="core")

    c.line([(178, 66), (272, 66)], kind="assoc-blue")
    c.label(224, 52, "phase queue", size=10.5, color="#475569")
    c.label(252, 62, "8..*", size=10.5, color="#0f172a", mono=True, bold=True, halo=True)

    c.line([(103, 84), (103, 130)], kind="assoc-blue")
    c.label(120, 112, "1..*", size=10.5, color="#0f172a", mono=True, bold=True, halo=True)
    return c.render()


def _build_base() -> str:
    c = SvgCanvas(490, 350, "UVM Base Class Hierarchy")
    c.heading("Base Classes", y=24)
    c.node(28, 46, 185, 34, "uvm_void", kind="core")
    c.node(28, 108, 185, 34, "uvm_object", kind="core")
    c.node(28, 170, 185, 34, "uvm_report_object", kind="core")
    c.node(28, 232, 185, 34, "uvm_component", kind="core")
    c.node(28, 294, 185, 34, "user component", kind="user")

    c.node(275, 170, 185, 34, "uvm_transaction", kind="core")
    c.node(275, 232, 185, 34, "user transaction", kind="user")

    c.line([(120, 108), (120, 80)], kind="inherit")
    c.line([(120, 170), (120, 142)], kind="inherit")
    c.line([(120, 232), (120, 204)], kind="inherit")
    c.line([(120, 294), (120, 266)], kind="inherit")

    c.line([(367, 170), (367, 156), (185, 156), (185, 142)], kind="inherit")
    c.line([(367, 232), (367, 204)], kind="inherit")
    return c.render()


def _build_comparators() -> str:
    c = SvgCanvas(600, 445, "UVM Comparators Class Hierarchy")
    c.heading("Comparators", y=24)
    c.node(24, 46, 175, 34, "uvm_object", kind="core")
    c.node(24, 102, 175, 34, "uvm_report_object", kind="core")
    c.node(24, 158, 175, 34, "uvm_component", kind="core")

    c.node(150, 222, 310, 36, "uvm_algorithmic_comparator", kind="uvm", template="BEFORE, AFTER, TRANSFORMER")
    c.node(150, 286, 290, 36, "uvm_in_order_comparator", kind="uvm", template="T, comp, convert, pair_type")
    c.node(230, 346, 340, 34, "uvm_in_order_built_in_comparator", kind="uvm", template="T")
    c.node(230, 400, 340, 34, "uvm_in_order_class_comparator", kind="uvm", template="T")

    c.line([(111, 102), (111, 80)], kind="inherit")
    c.line([(111, 158), (111, 136)], kind="inherit")
    c.line([(150, 240), (111, 240), (111, 192)], kind="inherit")
    c.line([(150, 304), (111, 304), (111, 240)], kind="plain", color="#3b82f6")
    c.line([(230, 363), (195, 363), (195, 322)], kind="inherit")
    c.line([(230, 417), (195, 417), (195, 363)], kind="plain", color="#3b82f6")
    return c.render()


def _build_components() -> str:
    c = SvgCanvas(700, 608, "UVM Pre-defined Components")
    c.heading("Pre-defined Components", y=24)
    c.node(22, 44, 170, 32, "uvm_object", kind="core")
    c.node(22, 92, 170, 32, "uvm_report_object", kind="core")
    c.node(22, 140, 170, 32, "uvm_component", kind="core")

    c.line([(107, 92), (107, 76)], kind="inherit")
    c.line([(107, 140), (107, 124)], kind="inherit")

    # Left spine from bottom-most branch (y=571) up to uvm_component (y=172)
    c.line([(107, 571), (107, 172)], kind="inherit")

    # Left column components (staggered so right-column lines pass cleanly between them)
    left_comps = [
        (206, "uvm_test"),
        (262, "uvm_env"),
        (318, "uvm_agent"),
        (374, "uvm_monitor"),
        (430, "uvm_scoreboard"),
    ]
    for cy, name in left_comps:
        c.node(148, cy - 16, 148, 32, name, kind="uvm")
        c.line([(148, cy), (107, cy)], kind="plain", color="#3b82f6")

    # Right column components
    c.node(345, 218, 225, 32, "uvm_driver", kind="uvm", template="REQ, RSP")
    c.line([(345, 234), (107, 234)], kind="plain", color="#3b82f6")

    c.node(345, 274, 225, 32, "uvm_push_driver", kind="uvm", template="REQ, RSP")
    c.line([(345, 290), (107, 290)], kind="plain", color="#3b82f6")

    c.node(345, 330, 235, 32, "uvm_sequencer_base", kind="core")
    c.line([(345, 346), (107, 346)], kind="plain", color="#3b82f6")

    c.node(345, 386, 250, 32, "uvm_sequencer_param_base", kind="uvm", template="REQ, RSP")
    c.line([(462, 386), (462, 362)], kind="inherit")
    c.line([(345, 402), (107, 402)], kind="plain", color="#3b82f6")

    c.node(345, 446, 150, 32, "uvm_sequencer", kind="uvm", template="REQ, RSP")
    c.node(515, 446, 165, 32, "uvm_push_sequencer", kind="uvm", template="REQ, RSP")
    c.line([(420, 446), (420, 418)], kind="inherit")
    c.line([(565, 446), (565, 418)], kind="inherit")
    c.line([(345, 462), (107, 462)], kind="plain", color="#3b82f6")

    c.node(345, 502, 205, 30, "uvm_subscriber", kind="uvm", template="T")
    c.line([(345, 517), (107, 517)], kind="plain", color="#3b82f6")

    c.node(345, 556, 220, 30, "uvm_random_stimulus", kind="uvm", template="T")
    c.line([(345, 571), (107, 571)], kind="plain", color="#3b82f6")
    return c.render()


def _build_factory() -> str:
    c = SvgCanvas(640, 210, "UVM Factory Classes")
    c.heading("Factory Classes", y=24)
    c.node(24, 52, 145, 38, "uvm_factory", kind="core")
    c.node(225, 52, 380, 38, "uvm_object_wrapper", kind="core")
    c.node(225, 146, 180, 38, "uvm_component_registry", kind="uvm", template="T, Tname")
    c.node(425, 146, 180, 38, "uvm_object_registry", kind="uvm", template="T, Tname")

    c.line([(169, 71), (225, 71)], kind="assoc-blue")
    c.label(182, 63, "1", size=10.5, color="#0f172a", mono=True, bold=True, halo=True)
    c.label(210, 63, "*", size=10.5, color="#0f172a", mono=True, bold=True, halo=True)

    c.line([(315, 146), (315, 90)], kind="inherit")
    c.line([(515, 146), (515, 90)], kind="inherit")
    return c.render()


def _build_phases_uml() -> str:
    c = SvgCanvas(660, 385, "UVM Phasing UML")
    c.heading("UVM Phasing Architecture", y=24)
    c.node(220, 44, 155, 34, "uvm_object", kind="core")
    c.node(220, 100, 155, 34, "uvm_phase", kind="core")

    c.node(22, 178, 198, 44, "uvm_task / topdown /", kind="uvm", sublabel="bottomup_phase")
    c.node(242, 182, 132, 34, "uvm_domain", kind="core")
    c.node(460, 56, 170, 165, "uvm_component", kind="core", header_top=True)

    c.node(40, 252, 162, 34, "uvm_NAME_phase", kind="uvm")
    c.node(40, 320, 162, 34, "uvm_NAME_phase", kind="uvm", template="T = uvm_component")
    c.node(460, 252, 170, 36, "custom component", kind="user")

    # Inheritance
    c.line([(297, 100), (297, 78)], kind="inherit")
    c.line([(308, 182), (308, 134)], kind="inherit")
    c.line([(121, 178), (121, 156), (308, 156)], kind="plain", color="#3b82f6")
    c.line([(121, 252), (121, 222)], kind="inherit")
    c.line([(121, 320), (121, 286)], kind="inherit")
    c.line([(545, 252), (545, 221)], kind="inherit")

    # Compositions from uvm_component
    c.line([(460, 117), (375, 117)], kind="comp-arrow")
    c.label(474, 121, "[overrides]", anchor="start", size=10.5, color="#1e3a8a", mono=True)
    c.label(394, 109, "0..*", size=10.5, color="#0f172a", mono=True, bold=True, halo=True)

    c.line([(460, 199), (374, 199)], kind="comp-arrow")
    c.label(474, 203, "[domain]", anchor="start", size=10.5, color="#1e3a8a", mono=True)

    # Dashed link custom component -> template badge (T = uvm_component spans x=80.4..208, y=310..327)
    c.line([(460, 270), (240, 270), (240, 318.5), (208, 318.5)], kind="plain", dashed=True, color="#94a3b8")
    return c.render()


def _build_recording() -> str:
    c = SvgCanvas(540, 275, "UVM Transaction Recording")
    c.heading("Transaction Recording", y=24)
    c.node(30, 50, 195, 38, "uvm_tr_database", kind="core")
    c.node(30, 130, 195, 38, "uvm_tr_stream", kind="core")
    c.node(30, 210, 195, 38, "uvm_recorder", kind="core")

    c.node(315, 50, 195, 38, "<tool>_tr_database", kind="tool")
    c.node(315, 130, 195, 38, "<tool>_tr_stream", kind="tool")
    c.node(315, 210, 195, 38, "<tool>_recorder", kind="tool")

    c.line([(315, 69), (225, 69)], kind="inherit")
    c.line([(315, 149), (225, 149)], kind="inherit")
    c.line([(315, 229), (225, 229)], kind="inherit")

    c.line([(127, 130), (127, 88)], kind="assoc")
    c.label(140, 102, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(140, 124, "*", size=10.5, mono=True, bold=True, halo=True)

    c.line([(127, 210), (127, 168)], kind="assoc")
    c.label(140, 182, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(140, 204, "*", size=10.5, mono=True, bold=True, halo=True)

    c.line([(412, 130), (412, 88)], kind="assoc", dashed=True)
    c.label(425, 102, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(425, 124, "*", size=10.5, mono=True, bold=True, halo=True)

    c.line([(412, 210), (412, 168)], kind="assoc", dashed=True)
    c.label(425, 182, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(425, 204, "*", size=10.5, mono=True, bold=True, halo=True)
    return c.render()


def _build_reg_class_map() -> str:
    c = SvgCanvas(860, 550, "UVM Register Class Map")
    c.heading("Register Abstraction Layer (RAL) Class Map", y=24)

    # UVM base classes
    c.node(690, 40, 140, 36, "uvm_object", kind="core")
    c.node(50, 138, 145, 36, "uvm_reg_block", kind="core")
    c.node(335, 104, 145, 36, "uvm_reg", kind="core")
    c.node(595, 168, 145, 36, "uvm_reg_field", kind="core")
    c.node(595, 242, 145, 36, "uvm_reg_file", kind="core")
    c.node(335, 402, 145, 36, "uvm_reg_map", kind="core")
    c.node(335, 484, 145, 36, "uvm_mem", kind="core")
    c.node(595, 484, 145, 36, "uvm_mam", kind="core")

    # User-extended classes
    c.node(50, 222, 145, 36, "my_block", kind="user")
    c.node(335, 168, 145, 36, "my_reg", kind="user")
    c.node(335, 310, 145, 36, "my_regfile", kind="user")

    # uvm_object inheritance spine on far right (x=795)
    c.line([(795, 464), (795, 76)], kind="inherit")
    c.line([(122, 138), (122, 90), (795, 90)], kind="plain", color="#3b82f6")
    c.line([(407, 104), (407, 90)], kind="plain", color="#3b82f6")
    c.line([(667, 168), (667, 90)], kind="plain", color="#3b82f6")
    c.line([(667, 242), (667, 224), (795, 224)], kind="plain", color="#3b82f6")
    c.line([(407, 402), (407, 384), (795, 384)], kind="plain", color="#3b82f6")
    c.line([(407, 484), (407, 464), (795, 464)], kind="plain", color="#3b82f6")

    # User class inheritance
    c.line([(122, 222), (122, 174)], kind="inherit")
    c.line([(407, 168), (407, 140)], kind="inherit")
    c.line([(407, 310), (407, 292), (667, 292), (667, 278)], kind="inherit")

    # Compositions from my_block (spacious trunk at x=228)
    c.line([(195, 240), (228, 240)], kind="comp")
    c.line([(228, 178), (228, 502)], kind="plain", color="#334155")
    c.line([(228, 178), (335, 178)], kind="plain", color="#334155")
    c.line([(228, 320), (335, 320)], kind="plain", color="#334155")
    c.line([(228, 420), (335, 420)], kind="plain", color="#334155")
    c.line([(228, 502), (335, 502)], kind="plain", color="#334155")

    # Self-composition on my_block
    c.line([(212, 240), (212, 278), (18, 278), (18, 240), (50, 240)], kind="plain", color="#334155")
    c.label(32, 230, "0..*", size=9.5, mono=True, bold=True, halo=True)

    for py in (170, 312, 412, 494):
        c.label(316, py, "0..*", size=9.5, mono=True, bold=True, halo=True)

    # my_reg -> uvm_reg_field
    c.line([(480, 186), (595, 186)], kind="comp")
    c.label(576, 178, "0..*", size=9.5, mono=True, bold=True, halo=True)

    # my_regfile -> my_reg & self (evenly spaced between my_reg y=204 and inherit y=292)
    c.line([(480, 328), (514, 328), (514, 263), (266, 263), (266, 188), (335, 188)], kind="comp")
    c.line([(514, 328), (514, 366), (266, 366), (266, 336), (335, 336)], kind="plain", color="#334155")

    # uvm_reg_map -> my_reg (evenly spaced at y=233)
    c.line([(480, 420), (542, 420), (542, 233), (286, 233), (286, 198), (335, 198)], kind="plain", color="#64748b")

    # uvm_mem -> uvm_mam
    c.line([(480, 502), (595, 502)], kind="comp")
    return c.render()


def _build_reporting() -> str:
    c = SvgCanvas(640, 290, "UVM Reporting Classes")
    c.heading("Reporting Classes", y=24)
    c.node(24, 46, 170, 36, "uvm_object", kind="core")
    c.node(24, 108, 170, 36, "uvm_report_object", kind="core")
    c.node(24, 170, 170, 36, "uvm_component", kind="core")
    c.node(24, 232, 170, 40, "user-defined", kind="user", sublabel="component")

    c.node(248, 108, 170, 36, "uvm_report_handler", kind="uvm")
    c.node(462, 108, 160, 36, "uvm_report_server", kind="uvm")

    c.line([(109, 108), (109, 82)], kind="inherit")
    c.line([(109, 170), (109, 144)], kind="inherit")
    c.line([(109, 232), (109, 206)], kind="inherit")

    c.line([(194, 126), (248, 126)], kind="assoc-blue")
    c.label(210, 118, "1..*", size=10.5, mono=True, bold=True, halo=True)
    c.label(236, 118, "1", size=10.5, mono=True, bold=True, halo=True)

    c.line([(418, 126), (462, 126)], kind="assoc-blue")
    c.label(429, 118, "*", size=10.5, mono=True, bold=True, halo=True)
    c.label(451, 118, "1", size=10.5, mono=True, bold=True, halo=True)
    return c.render()


def _build_sequence() -> str:
    c = SvgCanvas(710, 460, "UVM Sequence Class Hierarchy")
    c.heading("Sequence Class Hierarchy", y=24)
    c.node(20, 46, 155, 34, "uvm_void", kind="core")
    c.node(20, 108, 155, 34, "uvm_object", kind="core")
    c.node(20, 170, 155, 34, "uvm_report_object", kind="core")
    c.node(20, 232, 155, 34, "uvm_component", kind="core")
    c.node(20, 294, 155, 34, "user component", kind="user")

    c.node(195, 170, 155, 34, "uvm_transaction", kind="core")
    c.node(195, 232, 155, 34, "user transaction", kind="user")

    c.node(365, 232, 165, 34, "uvm_sequence_item", kind="core")
    c.node(365, 294, 165, 34, "user sequence item", kind="user")

    c.node(535, 294, 155, 34, "uvm_sequence_base", kind="core")
    c.node(535, 358, 155, 34, "uvm_sequence", kind="uvm", template="REQ, RSP")
    c.node(535, 412, 155, 32, "user sequence", kind="user")

    c.line([(97, 108), (97, 80)], kind="inherit")
    c.line([(97, 170), (97, 142)], kind="inherit")
    c.line([(97, 232), (97, 204)], kind="inherit")
    c.line([(97, 294), (97, 266)], kind="inherit")

    c.line([(272, 170), (272, 156), (155, 156), (155, 142)], kind="inherit")
    c.line([(272, 232), (272, 204)], kind="inherit")

    c.line([(447, 232), (447, 218), (330, 218), (330, 204)], kind="inherit")
    c.line([(447, 294), (447, 266)], kind="inherit")

    c.line([(612, 294), (612, 280), (508, 280), (508, 266)], kind="inherit")
    c.line([(612, 358), (612, 328)], kind="inherit")
    c.line([(612, 412), (612, 392)], kind="inherit")
    return c.render()


def _build_sequencer() -> str:
    c = SvgCanvas(490, 455, "UVM Sequencer Class Hierarchy")
    c.heading("Sequencer Classes", y=24)
    c.node(24, 44, 185, 32, "uvm_void", kind="core")
    c.node(24, 94, 185, 32, "uvm_object", kind="core")
    c.node(24, 144, 185, 32, "uvm_report_object", kind="core")
    c.node(24, 194, 185, 32, "uvm_component", kind="core")

    c.node(24, 252, 245, 34, "uvm_sequencer_base", kind="core")
    c.node(24, 314, 245, 34, "uvm_sequencer_param_base", kind="uvm", template="REQ, RSP")
    c.node(24, 376, 165, 34, "uvm_sequencer", kind="uvm", template="REQ, RSP")
    c.node(230, 376, 200, 34, "uvm_push_sequencer", kind="uvm", template="REQ, RSP")

    c.line([(116, 94), (116, 76)], kind="inherit")
    c.line([(116, 144), (116, 126)], kind="inherit")
    c.line([(116, 194), (116, 176)], kind="inherit")
    c.line([(146, 252), (146, 238), (116, 238), (116, 226)], kind="inherit")
    c.line([(146, 314), (146, 286)], kind="inherit")
    c.line([(106, 376), (106, 348)], kind="inherit")
    c.line([(330, 376), (330, 362), (220, 362), (220, 348)], kind="inherit")

    c.label(245, 434, "REQ = user's request sequence item  |  RSP = user's response sequence item", size=10.5, color="#475569")
    return c.render()


def _build_seq_item_ports() -> str:
    c = SvgCanvas(700, 310, "Sequence Item Port, Export, and Imp")
    c.heading("Sequence Item port, export, and imp", y=24)

    c.node(45, 50, 170, 36, "seq_if_base", kind="core", template="REQ, RSP")
    c.node(465, 50, 185, 36, "uvm_component", kind="core")

    c.node(45, 126, 170, 36, "uvm_port_base", kind="core", template="IF")
    c.node(465, 126, 185, 36, "uvm_port_component", kind="uvm", template="PORT")

    c.node(20, 252, 200, 36, "uvm_seq_item_pull_port", kind="uvm", template="REQ, RSP")
    c.node(245, 252, 205, 36, "uvm_seq_item_pull_export", kind="uvm", template="REQ, RSP")
    c.node(475, 252, 205, 36, "uvm_seq_item_pull_imp", kind="uvm", template="REQ, RSP, IMP")

    c.line([(130, 126), (130, 86)], kind="inherit")
    c.line([(557, 126), (557, 86)], kind="inherit")
    c.line([(215, 144), (465, 144)], kind="bidir")
    c.label(230, 136, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(450, 136, "1", size=10.5, mono=True, bold=True, halo=True)

    c.note_box(146, 166, 194, 40, ["PORT = uvm_port_base<IF>", "IF = seq_if_base<REQ,RSP>"])

    c.line([(130, 218), (130, 162)], kind="inherit")
    c.line([(120, 252), (120, 218), (577, 218), (577, 252)], kind="plain", color="#3b82f6")
    c.line([(347, 252), (347, 218)], kind="plain", color="#3b82f6")
    return c.render()


def _build_sync() -> str:
    c = SvgCanvas(640, 175, "UVM Synchronization Classes")
    c.heading("Synchronization Classes", y=24)
    c.node(24, 44, 145, 34, "uvm_object", kind="core")

    c.node(24, 122, 135, 34, "uvm_event", kind="uvm")
    c.node(176, 122, 135, 34, "uvm_barrier", kind="uvm")
    c.node(328, 122, 135, 34, "uvm_pool", kind="uvm", template="KEY, T")
    c.node(480, 122, 140, 34, "uvm_event_callback", kind="uvm")

    c.line([(96, 98), (96, 78)], kind="inherit")
    c.line([(91, 122), (91, 98), (550, 98), (550, 122)], kind="plain", color="#3b82f6")
    c.line([(243, 122), (243, 98)], kind="plain", color="#3b82f6")
    c.line([(395, 122), (395, 98)], kind="plain", color="#3b82f6")
    return c.render()


def _build_tlm_analysis_if() -> str:
    c = SvgCanvas(280, 140, "uvm_analysis_if")
    c.heading("TLM Analysis Interface", y=24)
    c.node(40, 48, 200, 72, "uvm_analysis_if", kind="core", template="T", methods=["write"])
    return c.render()


def _build_tlm_put_ifs() -> str:
    c = SvgCanvas(460, 255, "TLM Put Interfaces")
    c.heading("TLM Put Interfaces", y=24)
    c.node(24, 48, 195, 76, "uvm_blocking_put_if", kind="core", template="T", methods=["put"])
    c.node(240, 48, 195, 84, "uvm_nonblocking_put_if", kind="core", template="T", methods=["try_put", "can_put"])
    c.node(132, 156, 195, 86, "uvm_put_if", kind="uvm", template="T", methods=["put", "try_put", "can_put"])

    c.line([(165, 156), (165, 124)], kind="inherit")
    c.line([(295, 156), (295, 132)], kind="inherit")
    return c.render()


def _build_tlm_transport_ifs() -> str:
    c = SvgCanvas(510, 245, "TLM Transport Interfaces")
    c.heading("TLM Transport Interfaces", y=24)
    c.node(20, 48, 215, 74, "uvm_blocking_transport_if", kind="core", template="REQ, RSP", methods=["transport"])
    c.node(260, 48, 230, 74, "uvm_nonblocking_transport_if", kind="core", template="REQ, RSP", methods=["nb_transport"])
    c.node(142, 150, 225, 78, "uvm_transport_if", kind="uvm", template="REQ, RSP", methods=["transport", "nb_transport"])

    c.line([(188, 150), (188, 122)], kind="inherit")
    c.line([(322, 150), (322, 122)], kind="inherit")
    return c.render()


def _build_tlm_get_peek_ifs() -> str:
    c = SvgCanvas(765, 565, "TLM Get & Peek Interfaces")
    c.heading("TLM Get & Peek Interfaces", y=24)

    c.node(16, 48, 172, 74, "uvm_blocking_get_if", kind="core", template="T", methods=["get"])
    c.node(200, 48, 182, 82, "uvm_nonblocking_get_if", kind="core", template="T", methods=["try_get", "can_get"])
    c.node(394, 48, 172, 74, "uvm_blocking_peek_if", kind="core", template="T", methods=["peek"])
    c.node(578, 48, 172, 82, "uvm_nonblocking_peek_if", kind="core", template="T", methods=["try_peek", "can_peek"])

    c.node(105, 156, 175, 96, "uvm_get_if", kind="uvm", template="T", methods=["get", "try_get", "can_get"])
    c.node(485, 156, 175, 96, "uvm_peek_if", kind="uvm", template="T", methods=["peek", "try_peek", "can_peek"])

    c.node(115, 284, 215, 82, "uvm_blocking_get_peek_if", kind="uvm", template="T", methods=["get", "peek"])
    c.node(385, 284, 235, 112, "uvm_nonblocking_get_peek_if", kind="uvm", template="T", methods=["try_get", "can_get", "try_peek", "can_peek"])

    c.node(265, 412, 215, 142, "uvm_get_peek_if", kind="uvm", template="T", methods=["get", "try_get", "can_get", "peek", "try_peek", "can_peek"])

    c.line([(145, 156), (145, 122)], kind="inherit")
    c.line([(235, 156), (235, 130)], kind="inherit")
    c.line([(525, 156), (525, 122)], kind="inherit")
    c.line([(615, 156), (615, 130)], kind="inherit")

    c.line([(165, 284), (165, 266), (68, 266), (68, 122)], kind="inherit")
    c.line([(265, 284), (265, 266), (432, 266), (432, 122)], kind="inherit")

    c.line([(445, 284), (445, 258), (322, 258), (322, 130)], kind="inherit")
    c.line([(545, 284), (545, 258), (695, 258), (695, 130)], kind="inherit")

    c.line([(300, 412), (300, 366)], kind="inherit")
    c.line([(440, 412), (440, 396)], kind="inherit")
    return c.render()


def _build_tlm_master_slave_ifs() -> str:
    c = SvgCanvas(840, 580, "TLM Master & Slave Interfaces")
    c.heading("TLM Master & Slave Interfaces", y=24)

    c.node(16, 48, 184, 44, "uvm_blocking_put_if", kind="core", template="T")
    c.node(216, 48, 200, 44, "uvm_nonblocking_put_if", kind="core", template="T")
    c.node(432, 48, 188, 44, "uvm_blocking_get_peek_if", kind="core", template="T")
    c.node(636, 48, 188, 44, "uvm_nonblocking_get_peek_if", kind="core", template="T")

    c.node(16, 184, 180, 96, "uvm_blocking_master_if", kind="uvm", template="REQ, RSP", methods=["put (REQ)", "get (RSP)", "peek (RSP)"])
    c.node(212, 184, 200, 142, "uvm_nonblocking_master_if", kind="uvm", template="REQ, RSP", methods=["try_put (REQ)", "can_put (REQ)", "try_get (RSP)", "can_get (RSP)", "try_peek (RSP)", "can_peek (RSP)"])
    c.node(428, 184, 180, 96, "uvm_blocking_slave_if", kind="uvm", template="REQ, RSP", methods=["get (REQ)", "peek (REQ)", "put (RSP)"])
    c.node(624, 184, 200, 142, "uvm_nonblocking_slave_if", kind="uvm", template="REQ, RSP", methods=["try_get (REQ)", "can_get (REQ)", "try_peek (REQ)", "can_peek (REQ)", "try_put (RSP)", "can_put (RSP)"])

    c.node(100, 368, 205, 192, "uvm_master_if", kind="uvm", template="REQ, RSP", methods=[
        "put (REQ)", "try_put (REQ)", "can_put (REQ)",
        "get (RSP)", "try_get (RSP)", "can_get (RSP)",
        "peek (RSP)", "try_peek (RSP)", "can_peek (RSP)"
    ])
    c.node(525, 368, 205, 192, "uvm_slave_if", kind="uvm", template="REQ, RSP", methods=[
        "get (REQ)", "try_get (REQ)", "can_get (REQ)",
        "peek (REQ)", "try_peek (REQ)", "can_peek (REQ)",
        "put (RSP)", "try_put (RSP)", "can_put (RSP)"
    ])

    # Straight vertical inheritance lines (distinct X coordinates)
    c.line([(58, 184), (58, 92)], kind="inherit")
    c.label(38, 108, "T=REQ", size=9, mono=True, halo=True)

    c.line([(264, 184), (264, 92)], kind="inherit")
    c.label(244, 108, "T=REQ", size=9, mono=True, halo=True)

    c.line([(548, 184), (548, 92)], kind="inherit")
    c.label(568, 108, "T=REQ", size=9, mono=True, halo=True)

    c.line([(758, 184), (758, 92)], kind="inherit")
    c.label(778, 108, "T=REQ", size=9, mono=True, halo=True)

    # Cross-routed inheritance lines (line jumps added automatically at crossings)
    c.line([(670, 184), (670, 114), (330, 114), (330, 92)], kind="inherit")
    c.label(350, 108, "T=RSP", size=9, mono=True, halo=True)

    c.line([(470, 184), (470, 128), (118, 128), (118, 92)], kind="inherit")
    c.label(138, 108, "T=RSP", size=9, mono=True, halo=True)

    c.line([(102, 184), (102, 142), (492, 142), (492, 92)], kind="inherit")
    c.label(472, 108, "T=RSP", size=9, mono=True, halo=True)

    c.line([(312, 184), (312, 156), (702, 156), (702, 92)], kind="inherit")
    c.label(682, 108, "T=RSP", size=9, mono=True, halo=True)

    c.line([(140, 368), (140, 280)], kind="inherit")
    c.line([(260, 368), (260, 326)], kind="inherit")
    c.line([(565, 368), (565, 280)], kind="inherit")
    c.line([(685, 368), (685, 326)], kind="inherit")
    return c.render()


def _build_tlm_ports_generic(title: str, if_tpl: str, port_tpl: str, imp_tpl: str) -> str:
    c = SvgCanvas(700, 310, title)
    c.heading(title, y=24)

    c.node(45, 50, 175, 36, "uvm_tlm_if_base", kind="core", template=if_tpl)
    c.node(465, 50, 185, 36, "uvm_component", kind="core")

    c.node(45, 126, 175, 36, "uvm_port_base", kind="core", template="IF")
    c.node(465, 126, 185, 36, "uvm_port_component", kind="uvm", template="PORT")

    c.node(24, 252, 185, 36, "uvm_*_port", kind="uvm", template=port_tpl)
    c.node(252, 252, 185, 36, "uvm_*_export", kind="uvm", template=port_tpl)
    c.node(480, 252, 195, 36, "uvm_*_imp", kind="uvm", template=imp_tpl)

    c.line([(132, 126), (132, 86)], kind="inherit")
    c.line([(557, 126), (557, 86)], kind="inherit")
    c.line([(220, 144), (465, 144)], kind="bidir")
    c.label(235, 136, "1", size=10.5, mono=True, bold=True, halo=True)
    c.label(450, 136, "1", size=10.5, mono=True, bold=True, halo=True)

    c.note_box(148, 166, 198, 40, [f"IF = tlm_if_base<{if_tpl}>", "PORT = uvm_port_base<IF>"])

    c.line([(132, 218), (132, 162)], kind="inherit")
    c.line([(116, 252), (116, 218), (577, 218), (577, 252)], kind="plain", color="#3b82f6")
    c.line([(344, 252), (344, 218)], kind="plain", color="#3b82f6")
    return c.render()


def _build_tlm_hierarchy() -> str:
    c = SvgCanvas(740, 325, "TLM Hierarchical Port/Export/Imp Connection")
    c.heading("TLM Hierarchical Connection", y=24)

    # Nested component containers (drawn in containers layer)
    c.add_container('<rect x="18" y="38" width="704" height="222" rx="10" fill="#f8fafc" stroke="#64748b" stroke-width="1.5"/>')
    c.add_container('<rect x="38" y="68" width="250" height="174" rx="8" fill="#ffffff" stroke="#3b82f6" stroke-width="1.5"/>')
    c.add_container('<rect x="58" y="100" width="168" height="122" rx="8" fill="#eff6ff" stroke="#3b82f6" stroke-width="1.4"/>')
    c.add_container('<rect x="358" y="68" width="344" height="174" rx="8" fill="#ffffff" stroke="#16a34a" stroke-width="1.5"/>')
    c.add_container('<rect x="422" y="96" width="260" height="128" rx="8" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.4"/>')
    c.add_container('<rect x="486" y="124" width="176" height="86" rx="8" fill="#ffffff" stroke="#16a34a" stroke-width="1.4"/>')

    # Container labels
    c.label(32, 56, "env", anchor="start", size=12.5, color="#0f172a", mono=True, bold=True)
    c.label(52, 87, "comp1", anchor="start", size=12, color="#1e3a8a", mono=True, bold=True)
    c.label(72, 120, "leaf1", anchor="start", size=12, color="#1e3a8a", mono=True, bold=True)
    c.label(134, 196, "put (trans)", anchor="middle", size=11.5, color="#0f172a", mono=True)
    c.label(372, 87, "comp2", anchor="start", size=12, color="#14532d", mono=True, bold=True)
    c.label(436, 114, "subcomp2", anchor="start", size=12, color="#14532d", mono=True, bold=True)
    c.label(500, 142, "leaf2", anchor="start", size=12, color="#14532d", mono=True, bold=True)
    c.label(580, 192, "task put( T t );", anchor="middle", size=11.5, color="#0f172a", mono=True)

    # Arrows & port/export/imp glyphs (drawn in overlay layer above containers)
    c.add_overlay('<path d="M 145 178 Q 178 150 212 151" fill="none" stroke="#0f172a" stroke-width="1.5" marker-end="url(#uml-arrow)"/>')
    c.line([(235, 151), (278, 151)], kind="assoc", color="#0f172a", overlay=True)
    c.line([(297, 151), (348, 151)], kind="assoc", color="#0f172a", overlay=True)
    c.line([(367, 151), (412, 151)], kind="assoc", color="#0f172a", overlay=True)
    c.line([(431, 151), (476, 151)], kind="assoc", color="#0f172a", overlay=True)
    c.add_overlay('<path d="M 496 151 Q 530 151 554 174" fill="none" stroke="#0f172a" stroke-width="1.5" marker-end="url(#uml-arrow)"/>')

    # Ports (squares) on leaf1 (x=226) & comp1 (x=288)
    c.add_overlay('<rect x="218" y="143" width="16" height="16" rx="2" fill="#3b82f6" stroke="#1e3a8a" stroke-width="1.5"/>')
    c.label(242, 174, "port", size=10, color="#1e3a8a", mono=True, halo=True)
    c.add_overlay('<rect x="280" y="143" width="16" height="16" rx="2" fill="#3b82f6" stroke="#1e3a8a" stroke-width="1.5"/>')
    c.label(304, 174, "port", size=10, color="#1e3a8a", mono=True, halo=True)

    # Exports / Imp (circles) on comp2 (x=358), subcomp2 (x=422), leaf2 (x=486)
    c.add_overlay('<circle cx="358" cy="151" r="8" fill="#16a34a" stroke="#14532d" stroke-width="1.5"/>')
    c.label(376, 174, "export", size=10, color="#14532d", mono=True, halo=True)
    c.add_overlay('<circle cx="422" cy="151" r="8" fill="#16a34a" stroke="#14532d" stroke-width="1.5"/>')
    c.label(440, 174, "export", size=10, color="#14532d", mono=True, halo=True)
    c.add_overlay('<circle cx="486" cy="151" r="8" fill="#f59e0b" stroke="#92400e" stroke-width="1.5"/>')
    c.label(498, 174, "imp", size=10, color="#92400e", mono=True, halo=True)

    # Legend
    c.add_overlay('<rect x="24" y="280" width="15" height="15" rx="2" fill="#3b82f6" stroke="#1e3a8a" stroke-width="1.4"/>')
    c.label(47, 292, "= port", anchor="start", size=11.5, color="#334155")

    c.add_overlay('<circle cx="130" cy="287" r="7.5" fill="#16a34a" stroke="#14532d" stroke-width="1.4"/>')
    c.label(145, 292, "= export / imp", anchor="start", size=11.5, color="#334155")

    c.add_overlay('<polygon points="274,278 283,287 274,296 265,287" fill="#a855f7" stroke="#6b21a8" stroke-width="1.4"/>')
    c.label(291, 292, "= analysis port", anchor="start", size=11.5, color="#334155")
    return c.render()


DIAGRAM_BUILDERS: Dict[str, Callable[[], str]] = {
    "uvm_ref_root.gif": _build_root,
    "uvm_ref_base.gif": _build_base,
    "uvm_ref_comparators.gif": _build_comparators,
    "uvm_ref_components.gif": _build_components,
    "uvm_ref_factory.gif": _build_factory,
    "uvm_ref_phases_uml.gif": _build_phases_uml,
    "uvm_ref_recording.gif": _build_recording,
    "uvm_ref_reg_class_map.gif": _build_reg_class_map,
    "uvm_ref_reporting.gif": _build_reporting,
    "uvm_ref_sequence.gif": _build_sequence,
    "uvm_ref_sequencer.gif": _build_sequencer,
    "uvm_ref_seq_item_ports.gif": _build_seq_item_ports,
    "uvm_ref_sync.gif": _build_sync,
    "uvm_ref_tlm_analysis_if.gif": _build_tlm_analysis_if,
    "uvm_ref_tlm_put_ifs.gif": _build_tlm_put_ifs,
    "uvm_ref_tlm_get_peek_ifs.gif": _build_tlm_get_peek_ifs,
    "uvm_ref_tlm_transport_ifs.gif": _build_tlm_transport_ifs,
    "uvm_ref_tlm_master_slave_ifs.gif": _build_tlm_master_slave_ifs,
    "uvm_ref_tlm_uni_ports.gif": lambda: _build_tlm_ports_generic(
        "TLM Unidirectional Ports", "T, T", "T", "T, IMP"
    ),
    "uvm_ref_tlm_bidir_ports.gif": lambda: _build_tlm_ports_generic(
        "TLM Bidirectional Ports", "REQ, RSP", "REQ, RSP", "REQ, RSP, IMP"
    ),
    "uvm_ref_tlm_hierarchy.gif": _build_tlm_hierarchy,
}


def get_modern_diagram_svg(filename: str) -> Optional[str]:
    """Return a modern inline SVG string for a legacy UVM diagram filename, if available."""
    builder = DIAGRAM_BUILDERS.get(filename)
    if builder is None:
        return None
    return builder()
