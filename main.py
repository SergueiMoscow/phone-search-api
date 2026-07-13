# pip install -r requirements.txt
# uvicorn main:app --reload

import os
import re
from typing import Optional

import serpapi
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query

load_dotenv()

SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY")
APP_API_TOKEN = os.getenv("APP_API_TOKEN")

# Паттерны для распознавания телефона в найденном сниппете
PHONE_REGEX_PATTERNS = [
    r"\+7\s?\(\d{3}\)\s?\d{3}-\d{2}-\d{2}",
    r"\+7[\s-]?\d{3}[\s-]?\d{3}-\d{2}-\d{2}",
    r"8[\s-]?\d{3}[\s-]?\d{3}-\d{2}-\d{2}",
    r"\+7\.\d{3}\.\d{3}\.\d{2}\.\d{2}",
    r"\+7\d{10}",
    r"8\d{10}",
    r"\+7\s\d{3}\s\d{7}",
    r"8\s?\(\d{3}\)\s?\d{3}-\d{2}-\d{2}",
]

# Те же паттерны, но в виде масок для самого поискового запроса (Google trick с "?")
PHONE_QUERY_PATTERNS = [
    "+7???-???-??-??",
    "8???-???-??-??",
    "+7(???) ???-??-??",
    "+7??????????",
    "8??????????",
    "+7.???.???.??.??",
    "8-???-???-??-??",
    "+7 ??? ???????",
    "8 (???) ???-??-??",
]


def extract_phone(text: str) -> Optional[str]:
    if not text:
        return None
    for pattern in PHONE_REGEX_PATTERNS:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None


def build_query(query: str, site: str) -> str:
    phones = " OR ".join(f'"{p}"' for p in PHONE_QUERY_PATTERNS)
    return f'site:{site} "{query}" ("контакты" OR "телефон") ({phones})'


GOOGLE_RESULTS_PER_PAGE = 10


def search_google(query: str, site: str, location: str, lang: str, engine: str, num: int):
    if not SERPAPI_API_KEY:
        raise RuntimeError("SERPAPI_API_KEY is not set")

    full_query = build_query(query, site)

    items = []
    start = 0
    while len(items) < num:
        params = {
            "engine": engine,
            "q": full_query,
            "location": location,
            "hl": lang,
            "gl": lang,
            "num": GOOGLE_RESULTS_PER_PAGE,
            "api_key": SERPAPI_API_KEY,
        }
        if start > 0:
            params["start"] = start
        result = serpapi.search(**params)

        organic = result.get("organic_results", [])
        for item in organic:
            snippet = item.get("snippet", "")
            items.append({
                "url": item.get("link"),
                "title": item.get("title"),
                "snippet": snippet,
                "phone": extract_phone(snippet),
            })
            if len(items) >= num:
                break

        if len(organic) < GOOGLE_RESULTS_PER_PAGE:
            break
        start += GOOGLE_RESULTS_PER_PAGE

    return full_query, items


app = FastAPI(title="Phone Finder Search API")


def verify_token(x_api_token: Optional[str] = Header(default=None)):
    if not APP_API_TOKEN:
        raise HTTPException(status_code=500, detail="APP_API_TOKEN is not configured on the server")
    if x_api_token != APP_API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing API token")


@app.get("/search")
def search(
    site: str = Query(..., description="Домен для поиска, например instagram.com"),
    query: str = Query(..., description="Ключевые слова поиска, например 'кухни'"),
    location: str = Query("Moscow, Russia"),
    num: int = Query(10, ge=1, le=100),
    engine: str = Query("google"),
    lang: str = Query("ru", description="Используется одновременно как hl и gl"),
    _: None = Depends(verify_token),
):
    try:
        full_query, items = search_google(
            query=query,
            site=site,
            location=location,
            lang=lang,
            engine=engine,
            num=num,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"query": full_query, "results": items}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
