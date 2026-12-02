from getpass import getpass
from pathlib import Path
from typing import Literal

from google import genai
from pydantic import BaseModel


class Order(BaseModel):
    action: Literal["draw", "clarify", "unsupported"]
    birthday_name: str | None
    text: str | None
    icon: Literal["heart", "smiley"] | None
    style: Literal["rounded", "block"] | None
    message: str | None


rules = Path(__file__).with_name("prompt.txt").read_text(encoding="utf-8-sig")
api_key = getpass("Gemini API key: ").strip()
request = input("What would you like on your pancake? ").strip()

client = genai.Client(api_key=api_key)
result = client.interactions.create(
    model="gemini-3.5-flash-lite",
    system_instruction=rules,
    input=request,
    response_format={
        "type": "text",
        "mime_type": "application/json",
        "schema": Order.model_json_schema(),
    },
)

if not result.output_text:
    raise SystemExit("Gemini returned no text.")

order = Order.model_validate_json(result.output_text)
if order.action == "draw":
    text = order.text
    if text is None and order.birthday_name:
        text = f"Happy birthday, {order.birthday_name}"
    if not text and not order.icon:
        raise SystemExit("The request produced no drawable text or icon.")
    print(f"Preview: text={text!r}, icon={order.icon}, style={order.style}")
else:
    print(order.message or "Could you clarify the design?")

if (
    order.action == "draw"
    and order.icon == "heart"
    and order.style == "rounded"
    and order.text is None
    and order.birthday_name is None
):
    svg_path = Path(__file__).with_name("pancake-preview.svg")
    svg_path.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg"
         width="320" height="320" viewBox="0 0 200 200">
  <circle cx="100" cy="100" r="87"
          fill="#f3c879" stroke="#d39144" stroke-width="4"/>
  <path d="M 100 143
           C 87 134 55 111 55 84
           C 55 59 85 53 100 75
           C 115 53 145 59 145 84
           C 145 111 113 134 100 143 Z"
        fill="none" stroke="#713819" stroke-width="5"
        stroke-linejoin="round"/>
</svg>
""",
        encoding="utf-8",
    )
    print(f"SVG saved to {svg_path}")
