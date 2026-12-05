import httpx
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
import uvicorn
import os

app = FastAPI(title="Wildberries MCP Server")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json"
}

@app.get("/sse")
async def sse_endpoint(request: Request):
    """Эндпоинт, который слушает Алиса"""
    async def event_generator():
        # Отправляем сообщение о подключении
        yield "event: endpoint\ndata: /messages\n\n"
        while True:
            if await request.is_disconnected():
                break
            # Здесь можно добавить логику ожидания
            yield ": ping\n\n"
            import asyncio
            await asyncio.sleep(15)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/messages")
async def handle_message(request: Request):
    """Эндпоинт для приема команд от Алисы"""
    data = await request.json()
    
    # Разбираем команду Алисы
    method = data.get("method")
    params = data.get("params", {})
    msg_id = data.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "serverInfo": {"name": "WB-Search", "version": "1.0.0"}
            }
        }
        
    elif method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "tools": [
                    {
                        "name": "search_wb",
                        "description": "Поиск товаров на Wildberries",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string"},
                                "max_price": {"type": "integer", "default": 10000}
                            },
                            "required": ["query"]
                        }
                    }
                ]
            }
        }
        
    elif method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments", {})
        
        if tool_name == "search_wb":
            query = args.get("query")
            max_price = args.get("max_price", 10000)
            
            # Логика поиска
            url = "https://search.wb.ru/exactmatch/ru/common/v4/search"
            search_params = {
                "appType": "1", "curr": "rub", "dest": "-1257786", "query": query,
                "resultset": "catalog", "sort": "popular", "spp": "30", "suppressSpellcheck": "false"
            }
            
            try:
                async with httpx.AsyncClient() as client:
                    r = await client.get(url, params=search_params, headers=HEADERS, timeout=15.0)
                    r.raise_for_status()
                    products = r.json().get("data", {}).get("products", [])
                    
                    filtered = []
                    for p in products:
                        price = p.get("salePriceU", 0) / 100
                        rating = p.get("reviewRating", 0)
                        feedbacks = p.get("feedbacks", 0)
                        
                        if price <= max_price and rating >= 4.5 and feedbacks >= 50:
                            filtered.append(f"📌 {p.get('name')}\n🏷 {p.get('brand')}\n💰 {price} ₽\n⭐ {rating} ({feedbacks} отз.)\n🔗 https://www.wildberries.ru/catalog/{p.get('id')}/detail.aspx")
                    
                    if not filtered:
                        result_text = f"По запросу '{query}' ничего не найдено с указанными фильтрами."
                    else:
                        result_text = "Найдено:\n\n" + "\n\n".join(filtered[:5])
                        
                    return {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {
                            "content": [{"type": "text", "text": result_text}]
                        }
                    }
            except Exception as e:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Ошибка поиска: {str(e)}"}]
                    }
                }

    return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
