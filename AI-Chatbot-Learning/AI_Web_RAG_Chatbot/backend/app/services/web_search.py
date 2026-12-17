from typing import Any, Dict, List
from tavily import AsyncTavilyClient
from app.core.config import settings


async def search_web(query: str, max_results: int = 4) -> List[Dict[str, Any]]:
    """Search the web using Tavily API and return cleaned results with URLs."""
    if not settings.TAVILY_API_KEY:
        return []

    client = AsyncTavilyClient(api_key=settings.TAVILY_API_KEY)
    response = await client.search(
        query=query,
        search_depth="basic",
        max_results=max_results,
        include_answer=False,
    )

    results: List[Dict[str, Any]] = []
    for item in response.get("results", []):
        results.append(
            {
                "title": item.get("title", "Web Result"),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": round(float(item.get("score", 0.0)), 3),
                "source_type": "web",
            }
        )
    return results
