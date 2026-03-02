import asyncio
import aiohttp
import os
import sqlite3
import time
from datetime import datetime

# ===================== SPLASH =====================
def splash():
    print("\n" + "=" * 50)
    print("                  ITEM SNIPER")
    print("=" * 50 + "\n")

splash()

# ===================== CONFIG =====================
ITEMS = [
    {
        "asset_id": 126565976059224,
        "target_price": 560000,
        "name": "The Classic ROBLOX Fedora"
    }
]

CHECK_DELAY = 3  # seconds

DISCORD_WEBHOOK = os.getenv("https://discord.com/api/webhooks/1478148581499080847/MUiBru8s6EWlthy2hkQ6uzFDiNadXM9cONQtCvaEFa3QVNpKGSgVcGl8DvkX78WbpykD")
PING_ROLE_ID = os.getenv("1478147344737505452")  # optional

# ===================== DATABASE =====================
conn = sqlite3.connect("data.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS logs (
    asset_id INTEGER,
    price INTEGER,
    remaining INTEGER,
    timestamp TEXT
)
""")
conn.commit()

# ===================== DISCORD =====================
async def send_discord(session, item_name, price, remaining, velocity):
    if not DISCORD_WEBHOOK:
        return

    content = f"<@&{PING_ROLE_ID}>" if PING_ROLE_ID else None

    embed = {
        "title": f"Item Sniper | {item_name}",
        "color": 15158332,
        "fields": [
            {"name": "Price", "value": f"{price} Robux", "inline": True},
            {"name": "Remaining", "value": str(remaining), "inline": True},
            {"name": "Sales Velocity", "value": f"{velocity} / min", "inline": False}
        ],
        "timestamp": datetime.utcnow().isoformat()
    }

    payload = {
        "content": content,
        "embeds": [embed]
    }

    try:
        await session.post(DISCORD_WEBHOOK, json=payload)
    except Exception:
        pass

# ===================== API FETCH =====================
async def fetch_item(session, asset_id):
    url = f"https://economy.roblox.com/v2/assets/{asset_id}/details"
    try:
        async with session.get(url) as resp:
            if resp.status == 429:
                await asyncio.sleep(5)
                return None
            if resp.status != 200:
                return None
            return await resp.json()
    except Exception:
        return None

# ===================== VELOCITY =====================
def calculate_velocity(asset_id):
    cursor.execute("""
        SELECT remaining, timestamp
        FROM logs
        WHERE asset_id = ?
        ORDER BY timestamp DESC
        LIMIT 2
    """, (asset_id,))
    
    rows = cursor.fetchall()
    if len(rows) < 2:
        return 0

    latest_remaining, latest_time = rows[0]
    prev_remaining, prev_time = rows[1]

    time_diff = (datetime.fromisoformat(latest_time) - datetime.fromisoformat(prev_time)).total_seconds()
    if time_diff <= 0:
        return 0

    sold = prev_remaining - latest_remaining
    if sold <= 0:
        return 0

    velocity = (sold / time_diff) * 60
    return round(velocity, 2)

# ===================== LIVE DASHBOARD =====================
def display_dashboard(items_data):
    print("\033[2J\033[H", end="")  # Clear terminal
    print("="*50)
    print("                  ITEM SNIPER DASHBOARD")
    print("="*50)
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"Last Update: {now}\n")
    print(f"{'Item Name':35} | {'Price':10} | {'Remaining':10} | {'Velocity/min':12}")
    print("-"*50)
    for data in items_data:
        name = data['name'][:35]
        price = str(data['price'])
        remaining = str(data['remaining'])
        velocity = str(data['velocity'])
        print(f"{name:35} | {price:10} | {remaining:10} | {velocity:12}")
    print("\n" + "="*50 + "\n")

# ===================== MONITOR LOOP =====================
async def monitor():
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        while True:
            items_data = []
            try:
                for item in ITEMS:
                    data = await fetch_item(session, item["asset_id"])
                    if not data:
                        continue

                    price = data.get("priceInRobux")
                    remaining = data.get("remaining")
                    name = data.get("name", item["name"])

                    if price is None or remaining is None:
                        continue

                    now = datetime.utcnow().isoformat()
                    cursor.execute(
                        "INSERT INTO logs VALUES (?, ?, ?, ?)",
                        (item["asset_id"], price, remaining, now)
                    )
                    conn.commit()

                    velocity = calculate_velocity(item["asset_id"])

                    items_data.append({
                        "name": name,
                        "price": price,
                        "remaining": remaining,
                        "velocity": velocity
                    })

                    if price <= item["target_price"]:
                        await send_discord(session, name, price, remaining, velocity)

                display_dashboard(items_data)
                await asyncio.sleep(CHECK_DELAY)

            except Exception as e:
                print("Loop error:", e)
                await asyncio.sleep(5)

# ===================== AUTO-RESTART =====================
if __name__ == "__main__":
    while True:
        try:
            asyncio.run(monitor())
        except Exception as e:
            print("Fatal crash. Restarting in 5 seconds...")
            time.sleep(5)