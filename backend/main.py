from fastapi import FastAPI, File, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from dotenv import load_dotenv
import cloudinary
import cloudinary.uploader
import requests
import httpx
import re
import os

# ============================================================
# INIT
# ============================================================
load_dotenv(dotenv_path=Path(__file__).parent / ".env")
app = FastAPI()

# ============================================================
# CORS
# ============================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# CLOUDINARY CONFIG
# ============================================================
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)
)

# ============================================================
# API KEYS — 🔴 ONLY CHANGE GROQ KEY
# ============================================================
SERPAPI_KEY = os.getenv("SERPAPI_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# ============================================================
# ROOT
# ============================================================
@app.get("/")
def root():
    return {"message": "Backend Running with Groq 🚀"}


# ============================================================
# IMAGE SCAN API (existing feature)
# ============================================================
@app.post("/scan")
async def scan_image(file: UploadFile = File(...)):
    upload_result = cloudinary.uploader.upload(file.file)
    image_url = upload_result["secure_url"]

    params = {
        "engine": "google_lens",
        "url": image_url,
        "api_key": SERPAPI_KEY
    }

    response = requests.get("https://serpapi.com/search", params=params)
    results = response.json()

    products = []

    if "visual_matches" in results:
        for item in results["visual_matches"][:9]:
            price_data = item.get("price", "Not available")
            price = "Not available"

            if isinstance(price_data, dict):
                raw_price = price_data.get("value", "")
                match = re.search(r"\d+(\.\d+)?", raw_price)
                if match:
                    usd_price = float(match.group())
                    inr_price = usd_price * 83
                    price = f"₹{int(inr_price)}"

            products.append({
                "title": item.get("title"),
                "link": item.get("link"),
                "thumbnail": item.get("thumbnail"),
                "price": price
            })

    return {
        "uploaded_image": image_url,
        "products": products
    }


# ============================================================
# SEARCH OUTFIT ITEMS VIA SERPAPI (for AI assistant)
# ============================================================
def search_outfit_item(query: str):
    """Search for a fashion item using SerpAPI Google Shopping"""
    try:
        params = {
            "engine": "google_shopping",
            "q": query + " india buy online",
            "api_key": SERPAPI_KEY,
            "gl": "in",
            "hl": "en",
            "num": "6"
        }
        response = requests.get("https://serpapi.com/search", params=params, timeout=10)
        results = response.json()

        products = []
        shopping_results = results.get("shopping_results", [])

        for item in shopping_results[:6]:
            price_raw = item.get("price", "")
            price = "Not available"

            if price_raw:
                # Try to convert price to INR
                match = re.search(r"[\d,]+\.?\d*", price_raw.replace(",", ""))
                if match:
                    amount = float(match.group().replace(",", ""))
                    # If price looks like USD (small number), convert
                    if amount < 1000:
                        amount = amount * 83
                    price = f"₹{int(amount)}"
                else:
                    price = price_raw

            thumbnail = item.get("thumbnail", "")

            # Upload thumbnail to Cloudinary so it loads reliably
            img_url = thumbnail
            if thumbnail:
                try:
                    upload = cloudinary.uploader.upload(
                        thumbnail,
                        folder="outfit_items",
                        transformation=[{"width": 300, "height": 300, "crop": "fill"}]
                    )
                    img_url = upload.get("secure_url", thumbnail)
                except Exception:
                    img_url = thumbnail

            products.append({
                "title": item.get("title", query),
                "link": item.get("link") or item.get("product_link", "#"),
                "thumbnail": img_url,
                "price": price,
                "source": item.get("source", ""),
            })

        return products

    except Exception as e:
        print(f"SerpAPI search error: {e}")
        return []


# ============================================================
# SEARCH OUTFIT ENDPOINT (called by frontend)
# ============================================================
@app.get("/search-outfit")
async def search_outfit(query: str):
    """Search real products for an outfit item"""
    products = search_outfit_item(query)
    return {"products": products}


# ============================================================
# AI CHAT — GROQ (100% Free)
# ============================================================
@app.post("/api/chat")
async def groq_chat(request: Request):
    try:
        body = await request.json()
        user_messages = body.get("messages", [])
        system_prompt = body.get("system", "")

        # Extract text from messages
        simple_messages = []
        for msg in user_messages:
            if isinstance(msg["content"], list):
                text = " ".join(
                    p["text"] for p in msg["content"] if p.get("type") == "text"
                )
                simple_messages.append({"role": msg["role"], "content": text})
            else:
                simple_messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.1-8b-instant",
                    "messages": [
                        {"role": "system", "content": system_prompt}
                    ] + simple_messages,
                    "max_tokens": 1000,
                },
            )

        result = response.json()
        print("GROQ STATUS:", response.status_code)
        print("GROQ RESULT:", result)

        if "error" in result:
            return {"error": result["error"].get("message", "Groq error")}

        text = result["choices"][0]["message"]["content"]

        return {
            "content": [{"type": "text", "text": text}]
        }

    except httpx.TimeoutException:
        return {"error": "Groq timeout — try again"}
    except Exception as e:
        return {"error": str(e)}
















   


    