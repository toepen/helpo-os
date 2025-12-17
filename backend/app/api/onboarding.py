import base64
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, Depends, File, UploadFile
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.api.deps import get_current_tenant_id

try:
    from pdf2image import convert_from_bytes
except ImportError:
    convert_from_bytes = None

router = APIRouter()


class ExtractedItem(BaseModel):
    category: str
    name: str
    description: Optional[str] = None
    price_cents: int


class ExtractionResponse(BaseModel):
    items: List[ExtractedItem]


def _encode_upload_to_base64_list(file: UploadFile) -> List[str]:
    """
    Support images and PDFs (all pages). Returns list of base64-encoded JPEGs.
    """
    content = file.file.read()
    file.file.seek(0)
    if file.content_type == "application/pdf":
        if convert_from_bytes is None:
            raise RuntimeError("pdf2image is required for PDF parsing")
        pages = convert_from_bytes(content, fmt="jpeg")
        if not pages:
            raise RuntimeError("PDF contains no pages")
        images_b64 = []
        for page in pages:
            buf = BytesIO()
            page.save(buf, format="JPEG")
            images_b64.append(base64.b64encode(buf.getvalue()).decode("utf-8"))
        return images_b64
    return [base64.b64encode(content).decode("utf-8")]


@router.post("/parse-menu-image")
async def parse_menu_image(file: UploadFile = File(...), tenant_id: str = Depends(get_current_tenant_id)):
    """
    Takes a photo/PDF of a menu, returns structured JSON for review (draft).
    """
    base64_images = _encode_upload_to_base64_list(file)

    llm = ChatOpenAI(model="gpt-4o", max_tokens=4096)

    prompt = """
    You are a Data Extraction Assistant.
    Analyze this German Menu image. Extract all food items into a structured JSON list.

    RULES:
    1. Extract Category (e.g., "Vorspeisen", "Pizza", "Getränke").
    2. Extract Name and Description (ingredients).
    3. Extract Price. CONVERT to Cents (e.g., 6,50€ -> 650).
    4. If an item has sizes (e.g. Pizza 26cm / 32cm), create TWO separate items:
       - "Pizza Salami (26cm)"
       - "Pizza Salami (32cm)"
    5. Ignore non-food text (Phone numbers, addresses).
    6. Return only valid food/drink items.
    """

    messages = [{"type": "text", "text": prompt}]
    for b64 in base64_images:
        messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

    msg = HumanMessage(content=messages)

    structured_llm = llm.with_structured_output(ExtractionResponse)
    result = await structured_llm.ainvoke([msg])
    return result
