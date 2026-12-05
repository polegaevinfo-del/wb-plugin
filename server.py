import httpx
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import os
import asyncio

app = FastAPI(title="Wildberries MCP Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ДОБАВИЛИ КУКИ И ЗАГОЛОВКИ, ЧТОБЫ WB НЕ БЛОКИРОВАЛ
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Origin": "https://www.wildberries.ru",
    "Referer": "https://www.wildberries.ru/",
    "Cookie": "_wbauid=123456789; __zzatw-wb=123456789; _wbid=123456789" # Тестовые куки
}

@app.get("/sse")
async def sse_endpoint(request: Request):
    async def event_generator():
        yield "event: endpoint\ndata: /messages\n\n"
        while True:
            if await request.is_disconnected():
                break
            yield ": ping\n\n"
            await asyncio.sleep(15)
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/sse")
async def handle_sse_post(request: Request):
    try:
        data = await request.json()
        return await process_mcp_request(data)
    except Exception as e:
        return {"jsonrpc": "2.0", "error": {"code": -32603, "message": str(e)}}

@app.post("/messages")
async def handle_message(request: Request):
    try:
        data = await request.json()
        return await process_mcp_request(data)
    except Exception as e:
        return {"jsonrpc": "2.0", "error": {"code": -32603, "message": str(e)}}

async def process_mcp_request(data: dict):
    method = data.get("method")
    params = data.get("params", {})
    msg_id = data.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "WB-Search", "version": "1.0.0"}
            }
        }
        
    elif method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "tools": [{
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
                }]
            }
        }
        
    elif method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments", {})
        
        if tool_name == "search_wb":
            query = args.get("query")
            max_price = args.get("max_price", 10000)
            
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
                        result_text = f"По запросу '{query}' ничего не найдено."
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
                        "content": [{"type": "text", "text": f"Ошибка: {str(e)}"}]
                    }
                }

    return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
