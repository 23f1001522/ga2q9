from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uuid
import time
import base64

app = FastAPI()

# ---------------- CORS ----------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- CONFIG ----------------

TOTAL_ORDERS = 59
RATE_LIMIT = 16
WINDOW = 10

# ---------------- MEMORY ----------------

idempotency_store = {}

rate_limit_store = {}


# ---------------- MODELS ----------------

class OrderCreate(BaseModel):
    item: Optional[str] = "item"


# ---------------- RATE LIMIT ----------------

def check_rate_limit(client_id: str, response: Response):

    now = time.time()

    timestamps = rate_limit_store.get(client_id, [])

    timestamps = [t for t in timestamps if now - t < WINDOW]

    if len(timestamps) >= RATE_LIMIT:

        retry = WINDOW - (now - timestamps[0])

        response.headers["Retry-After"] = str(max(1, int(retry)))

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded"
        )

    timestamps.append(now)

    rate_limit_store[client_id] = timestamps


# ---------------- POST /orders ----------------

@app.post("/orders", status_code=201)
def create_order(
    order: OrderCreate,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    client_id: str = Header("default", alias="X-Client-Id"),
):

    check_rate_limit(client_id, response)

    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    new_order = {
        "id": str(uuid.uuid4()),
        "item": order.item,
    }

    idempotency_store[idempotency_key] = new_order

    return new_order


# ---------------- GET /orders ----------------

@app.get("/orders")
def list_orders(
    response: Response,
    limit: int = 10,
    cursor: Optional[str] = None,
    client_id: str = Header("default", alias="X-Client-Id"),
):

    check_rate_limit(client_id, response)

    start = 1

    if cursor:

        try:
            start = int(base64.b64decode(cursor).decode())

        except Exception:

            start = 1

    end = min(start + limit - 1, TOTAL_ORDERS)

    items = []

    for i in range(start, end + 1):

        items.append({
            "id": i,
            "name": f"Order {i}"
        })

    if end < TOTAL_ORDERS:

        next_cursor = base64.b64encode(str(end + 1).encode()).decode()

    else:

        next_cursor = None

    return {
        "items": items,
        "next_cursor": next_cursor
    }