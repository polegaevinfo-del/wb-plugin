import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.sse import SseServerTransport
from starlette.applications import Starlette
from starlette.routing import Route, Mount
import uvicorn
import os

# Инициализация MCP-сервера
mcp = FastMCP("Wildberries_Parser")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

@mcp.tool()
async def search_wb(query: str, max_price: int = 10000, min_rating: float = 4.5, min_feedbacks: int = 50) -> str:
    """Поиск товаров на Wildberries по запросу с фильтрами."""
    url = "https://search.wb.ru/exactmatch/ru/common/v4/search"
    params = {
        "appType": "1", "curr": "rub", "dest": "-1257786", "query": query,
        "resultset": "catalog", "sort": "popular", "spp": "30", "suppressSpellcheck": "false"
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, headers=HEADERS, timeout=15.0)
            response.raise_for_status()
            data = response.json()
            products = data.get("data", {}).get("products", [])
            filtered = []
            for p in products:
                price = p.get("salePriceU", 0) / 100
                rating = p.get("reviewRating", 0)
                feedbacks = p.get("feedbacks", 0)
                if price <= max_price and rating >= min_rating and feedbacks >= min_feedbacks:
                    filtered.append({
                        "id": p.get("id"), "name": p.get("name"), "brand": p.get("brand"),
                        "price": price, "rating": rating, "feedbacks": feedbacks,
                        "url": f"https://www.wildberries.ru/catalog/{p.get('id')}/detail.aspx"
                    })
            if not filtered:
                return f"По запросу '{query}' ничего не найдено."
            result_text = f"Найдено товаров: {len(filtered)}\n\n"
            for item in filtered[:5]:
                result_text += f"📌 **{item['name']}**\n🏷 Бренд: {item['brand']}\n💰 Цена: {item['price']} ₽\n⭐ Рейтинг: {item['rating']} (отзывов: {item['feedbacks']})\n🔗 [Ссылка]({item['url']})\n\n"
            return result_text
    except Exception as e:
        return f"Ошибка при поиске на WB: {str(e)}"

@mcp.tool()
async def get_wb_details(product_id: int) -> str:
    """Получить подробную информацию о товаре по его ID."""
    url = f"https://card.wb.ru/cards/detail?appType=1&curr=rub&dest=-1257786&spp=30&nm={product_id}"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=HEADERS, timeout=15.0)
            response.raise_for_status()
            data = response.json()
            products = data.get("data", {}).get("products", [])
            if not products:
                return f"Товар с ID {product_id} не найден."
            p = products[0]
            price = p.get("salePriceU", 0) / 100
            result = f"📌 **{p.get('name')}**\n🏷 Бренд: {p.get('brand')}\n💰 Цена: {price} ₽\n⭐ Рейтинг: {p.get('reviewRating', 0)} (отзывов: {p.get('feedbacks', 0)})\n🔗 [Ссылка](https://www.wildberries.ru/catalog/{product_id}/detail.aspx)\n"
            return result
    except Exception as e:
        return f"Ошибка при получении данных: {str(e)}"

# Настройка SSE транспорта для работы через веб
sse = SseServerTransport("/messages/")

async def handle_sse(request):
    async with sse.connect_sse(request.scope, request.receive, request._send) as (read_stream, write_stream):
        await mcp._mcp_server.run(read_stream, write_stream, mcp._mcp_server.create_initialization_options())

app = Starlette(
    routes=[
        Route("/sse", endpoint=handle_sse),
        Mount("/messages/", app=sse.handle_post_message),
    ]
)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

