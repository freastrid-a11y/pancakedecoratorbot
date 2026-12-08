import argparse
from datetime import datetime
from getpass import getpass
from pathlib import Path
import textwrap
from typing import Literal
from uuid import uuid4
import xml.etree.ElementTree as ET

from google import genai
from pydantic import BaseModel


class Order(BaseModel):
    action: Literal["draw", "clarify", "unsupported"]
    birthday_name: str | None
    text: str | None
    icon: Literal["heart", "smiley"] | None
    style: Literal["rounded", "block"] | None
    message: str | None


TEST_REQUESTS = (
    "Draw a heart without any writing.",
    "A smiley, please. No heart and no words.",
    'Write "BOB" and add a heart.',
    "Birthday pancake for Ann-Marie with a heart.",
    'Write "Happy graduation, Bob!" exactly.',
    "A heart—actually, make that a smiley. No words.",
    "Add a heart and a smiley.",
    'Write "生日快乐" and add a heart.',
)

INK_COLOR = "#713819"
FONTS = {
    "rounded": "'Arial Rounded MT Bold', 'Trebuchet MS', Arial, sans-serif",
    "block": "Consolas, 'Courier New', monospace",
}


def new_svg(action: str, height: int = 520) -> ET.Element:
    root = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": "480",
            "height": str(height),
            "viewBox": f"0 0 480 {height}",
            "data-action": action,
        },
    )
    ET.SubElement(root, "rect", width="480", height=str(height), fill="#fbf9f5")
    return root


def resolve_text(order: Order) -> str | None:
    if order.text is not None:
        return order.text
    if order.birthday_name:
        return f"Happy birthday, {order.birthday_name}"
    return None


def add_icon(parent: ET.Element, icon: str, style: str, y: int, scale: float) -> None:
    group = ET.SubElement(
        parent,
        "g",
        {
            "id": "icon",
            "data-icon": icon,
            "transform": f"translate(240 {y}) scale({scale})",
            "fill": "none",
            "stroke": INK_COLOR,
            "stroke-width": "4",
            "stroke-linecap": "round" if style == "rounded" else "square",
            "stroke-linejoin": "round" if style == "rounded" else "miter",
        },
    )
    if icon == "heart":
        heart_paths = {
            "rounded": (
                "M 0 43 C -13 34 -45 11 -45 -16 "
                "C -45 -41 -15 -47 0 -25 "
                "C 15 -47 45 -41 45 -16 "
                "C 45 11 13 34 0 43 Z"
            ),
            "block": (
                "M 0 43 L -45 -2 L -45 -27 L -25 -43 "
                "L 0 -22 L 25 -43 L 45 -27 L 45 -2 Z"
            ),
        }
        ET.SubElement(group, "path", d=heart_paths[style])
        return

    if style == "rounded":
        ET.SubElement(group, "circle", cx="0", cy="0", r="45")
        ET.SubElement(group, "circle", cx="-15", cy="-12", r="3", fill=INK_COLOR)
        ET.SubElement(group, "circle", cx="15", cy="-12", r="3", fill=INK_COLOR)
        ET.SubElement(group, "path", d="M -23 9 Q 0 33 23 9")
    else:
        ET.SubElement(group, "rect", x="-45", y="-45", width="90", height="90")
        ET.SubElement(group, "rect", x="-18", y="-15", width="6", height="6", fill=INK_COLOR)
        ET.SubElement(group, "rect", x="12", y="-15", width="6", height="6", fill=INK_COLOR)
        ET.SubElement(group, "path", d="M -23 9 L -10 22 L 10 22 L 23 9")


def render_design(order: Order) -> str:
    text = resolve_text(order)
    if not text and not order.icon:
        raise ValueError("The draw order contains no text or icon.")

    style = order.style or "rounded"
    root = new_svg("draw")
    ET.SubElement(root, "title").text = "Pancake decoration preview"
    ET.SubElement(
        root, "circle", id="pancake-background", cx="240", cy="245", r="185",
        fill="#f3c879", stroke="#d39144", **{"stroke-width": "4"},
    )
    decoration = ET.SubElement(root, "g", id="decoration", **{"data-style": style})

    if order.icon:
        add_icon(decoration, order.icon, style, y=175 if text else 245, scale=1.45 if text else 2.4)

    if text:
        lines = textwrap.wrap(
            text, width=18, break_long_words=False, break_on_hyphens=False,
            expand_tabs=False, replace_whitespace=False,
        )
        if not lines:
            raise ValueError("The requested text is blank.")
        available_height = 84 if order.icon else 220
        font_size = min(30, available_height / (len(lines) * 1.3))
        line_height = font_size * 1.3
        center_y = 326 if order.icon else 245
        first_y = center_y - (len(lines) - 1) * line_height / 2
        text_group = ET.SubElement(decoration, "g", id="lettering", **{"data-text": text})
        for index, line in enumerate(lines):
            attributes = {
                "x": "240",
                "y": f"{first_y + index * line_height:.2f}",
                "fill": INK_COLOR,
                "font-family": FONTS[style],
                "font-size": f"{font_size:.2f}",
                "font-weight": "bold",
                "text-anchor": "middle",
                "dominant-baseline": "middle",
                "textLength": f"{min(270, len(line) * font_size * 0.62):.2f}",
                "lengthAdjust": "spacingAndGlyphs",
                "style": "white-space: pre",
                "{http://www.w3.org/XML/1998/namespace}space": "preserve",
            }
            ET.SubElement(text_group, "text", attributes).text = line

    label = ET.SubElement(
        root, "text", x="240", y="475", fill=INK_COLOR,
        **{"font-family": "Arial, sans-serif", "font-size": "16", "text-anchor": "middle"},
    )
    label.text = f"Style: {style}"
    return ET.tostring(root, encoding="unicode")


def render_status(action: str, message: str) -> str:
    lines = textwrap.wrap(message, width=36) or ["Please clarify the design."]
    root = new_svg(action, height=max(520, 180 + 26 * len(lines)))
    title = {
        "clarify": "Clarification needed",
        "unsupported": "Supported options",
        "error": "Request failed",
    }[action]
    ET.SubElement(root, "title").text = title
    heading = ET.SubElement(
        root, "text", x="240", y="90", fill=INK_COLOR,
        **{"font-family": "Arial, sans-serif", "font-size": "27", "font-weight": "bold", "text-anchor": "middle"},
    )
    heading.text = title
    for index, line in enumerate(lines):
        node = ET.SubElement(
            root, "text", x="240", y=str(150 + index * 26), fill="#3f3731",
            **{
                "font-family": "Arial, 'Microsoft YaHei', sans-serif",
                "font-size": "18",
                "text-anchor": "middle",
                "textLength": f"{min(390, len(line) * 10):.2f}",
                "lengthAdjust": "spacingAndGlyphs",
            },
        )
        node.text = line
    return ET.tostring(root, encoding="unicode")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SVG previews for pancake orders.")
    parser.add_argument("--test", action="store_true", help="Send all eight test requests to Gemini and save eight SVG files.")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Gemini model ID available to your API project.")
    args = parser.parse_args()
    project_folder = Path(__file__).resolve().parent
    rules = (project_folder / "prompt.txt").read_text(encoding="utf-8-sig")
    api_key = getpass("Gemini API key: ").strip()
    if not api_key:
        raise SystemExit("Enter an API key.")

    requests = TEST_REQUESTS if args.test else (input("What would you like on your pancake? ").strip(),)
    if not requests[0]:
        raise SystemExit("Enter a pancake request.")

    run_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}-{uuid4().hex[:8]}"
    output_folder = project_folder / "previews" / run_id
    output_folder.mkdir(parents=True)

    client = genai.Client(api_key=api_key)
    for index, request in enumerate(requests, start=1):
        print(f"\n[{index}/{len(requests)}] {request}")
        try:
            result = client.models.generate_content(
                model=args.model,
                contents=request,
                config={
                    "system_instruction": rules,
                    "response_mime_type": "application/json",
                    "response_json_schema": Order.model_json_schema(),
                },
            )
            if not result.text:
                raise ValueError("Gemini returned no text.")
            order = Order.model_validate_json(result.text)
            print(order.model_dump_json(indent=2))
            if order.action == "draw":
                svg = render_design(order)
                print(f"Preview: text={resolve_text(order)!r}, icon={order.icon}, style={order.style or 'rounded'}")
            else:
                message = order.message or "What text or icon would you like?"
                svg = render_status(order.action, message)
                print(message)
        except Exception as error:
            detail = str(error).replace(api_key, "[hidden]")
            print(f"Request failed ({type(error).__name__}): {detail}")
            svg = render_status("error", "The API request or its response failed. See the terminal for details, then retry this order.")

        filename = f"{index:02d}.svg" if args.test else f"order-{run_id}.svg"
        output_path = output_folder / filename
        output_path.write_text(svg, encoding="utf-8")
        print(f"SVG saved to {output_path}")

        if not args.test:
            latest_path = project_folder / "pancake-preview.svg"
            latest_temp = project_folder / f".pancake-preview-{uuid4().hex}.svg"
            try:
                latest_temp.write_text(svg, encoding="utf-8")
                latest_temp.replace(latest_path)
            finally:
                latest_temp.unlink(missing_ok=True)
            print(f"Latest preview: {latest_path}")

    if args.test:
        print(f"\nPreview folder: {output_folder}")


if __name__ == "__main__":
    main()
