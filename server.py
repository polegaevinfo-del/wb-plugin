import httpx
from mcp.server.fastmcp import FastMCP

# Инициализация MCP-сервера
mcp = FastMCP("Wildberries_Parser")

# Базовые заголовки для запросов к WB
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

@mcp.tool()
async def search_wb(query: str, max_price: int = 10000, min_rating: float = 4.5, min_feedbacks: int = 50) -> str:
    """
    Поиск товаров на Wildberries по запросу с фильтрами.
    :param query: Поисковый запрос (например, 'футболка мужская')
    :param max_price: Максимальная цена в рублях
    :param min_rating: Минимальный рейтинг товара
    :param min_feedbacks: Минимальное количество отзывов
    """
    url = "https://search.wb.ru/exactmatch/ru/common/v4/search"
    params = {
        "appType": "1",
        "curr": "rub",
        "dest": "-1257786", # Москва
        "query": query,
        "resultset": "catalog",
        "sort": "popular",
        "spp": "30",
        "suppressSpellcheck": "false"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, headers=HEADERS, timeout=15.0)
            response.raise_for_status()
            data = response.json()
            
            products = data.get("data", {}).get("products", [])
            
            # Фильтрация
            filtered = []
            for p in products:
                price = p.get("salePriceU", 0) / 100  # Цена в копейках
                rating = p.get("reviewRating", 0)
                feedbacks = p.get("feedbacks", 0)
                
                if price <= max_price and rating >= min_rating and feedbacks >= min_feedbacks:
                    filtered.append({
                        "id": p.get("id"),
                        "name": p.get("name"),
                        "brand": p.get("brand"),
                        "price": price,
                        "rating": rating,
                        "feedbacks": feedbacks,
                        "url": f"https://www.wildberries.ru/catalog/{p.get('id')}/detail.aspx"
                    })
            
            # Формируем красивый ответ
            if not filtered:
                return f"По запросу '{query}' с вашими фильтрами (до {max_price}₽, рейтинг от {min_rating}, отзывов от {min_feedbacks}) ничего не найдено. Попробуйте изменить параметры."
            
            result_text = f"Найдено товаров: {len(filtered)}\n\n"
            for item in filtered[:5]: # Выводим топ-5
                result_text += f"📌 **{item['name']}**\n"
                result_text += f"🏷 Бренд: {item['brand']}\n"
                result_text += f"💰 Цена: {item['price']} ₽\n"
                result_text += f"⭐ Рейтинг: {item['rating']} (отзывов: {item['feedbacks']})\n"
                result_text += f"🔗 [Ссылка на WB]({item['url']})\n\n"
                
            return result_text
            
    except Exception as e:
        return f"Ошибка при поиске на WB: {str(e)}"


@mcp.tool()
async def get_wb_details(product_id: int) -> str:
    """
    Получить подробную информацию о товаре по его ID (артикулу).
    :param product_id: ID товара на Wildberries
    """
    # Упрощенный эндпоинт для получения карточки товара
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
            rating = p.get("reviewRating", 0)
            feedbacks = p.get("feedbacks", 0)
            
            result = f"📌 **{p.get('name')}**\n"
            result += f"🏷 Бренд: {p.get('brand')}\n"
            result += f"💰 Цена: {price} ₽\n"
            result += f"⭐ Рейтинг: {rating} (отзывов: {feedbacks})\n"
            result += f"🔗 [Ссылка на WB](https://www.wildberries.ru/catalog/{product_id}/detail.aspx)\n"
            
            return result
            
    except Exception as e:
        return f"Ошибка при получении данных о товаре: {str(e)}"


if __name__ == "__main__":
    # Для локального тестирования через stdio
    mcp.run()
