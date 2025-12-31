#!/usr/bin/env python3
import requests, time, os, pymongo, sys
from datetime import datetime
from dotenv import load_dotenv

# ─── LOAD CONFIG (from Monday_data/.env) ──────────────────────────────────────
BASE_DIR = "/home/ec2-user/Monday_data"
load_dotenv(os.path.join(BASE_DIR, ".env"))

API_KEY = os.getenv("MONDAY_API_KEY")
MONGO_URI = os.getenv("MONGODB_URI")

if not API_KEY:
    print("❌ ERROR: MONDAY_API_KEY missing.")
    sys.exit(2)
if not MONGO_URI:
    print("❌ ERROR: MONGODB_URI missing.")
    sys.exit(2)

PAGE_SZ = 500
URL = "https://api.monday.com/v2"
HEADERS = {"Authorization": API_KEY, "Content-Type": "application/json"}

# ─── BOARD ID (Discarded ITEMS) ──────────────────────────────────────────────
DISCARDED_BOARD_ID = 5024552867

# ─── MONGODB ──────────────────────────────────────────────────────────────────
client = pymongo.MongoClient(MONGO_URI)
db = client["Monday"]
discard_collection = db["Discard_items"]


# ─── GRAPHQL HELPERS ─────────────────────────────────────────────────────────
def gql(query: str) -> dict:
    r = requests.post(URL, headers=HEADERS, json={"query": query})
    payload = r.json()

    if "errors" in payload:
        raise RuntimeError(payload["errors"])

    boards = payload["data"].get("boards", [])
    if not boards:
        return {}
    return boards[0]


def get_board_name(board_id):
    data = gql(f"""
    {{
      boards(ids:[{board_id}]) {{ name }}
    }}
    """)
    if not data:
        raise RuntimeError(f"Board ID {board_id} not found")
    return data["name"]


def column_map(board_id):
    data = gql(f"""
    {{
      boards(ids:[{board_id}]) {{
        columns {{ id title }}
      }}
    }}
    """)
    return {c["id"]: c["title"] for c in data.get("columns", [])}


# ─── REFRESH DISCARD BOARD ───────────────────────────────────────────────────
def refresh_discard_items(board_id):

    board_name = get_board_name(board_id)
    print(f"\n🚀 Fetching items from board: {board_name}")

    col_map = column_map(board_id)

    documents = []
    cursor = None
    page = 1

    while True:

        cursor_arg = f', cursor:"{cursor}"' if cursor else ""

        query = f"""
        {{
            boards(ids:[{board_id}]) {{
                items_page(limit:{PAGE_SZ}{cursor_arg}) {{
                    cursor
                    items {{
                        id
                        name
                        state
                        group {{ id title }}
                        column_values {{
                            id
                            type
                            text
                            value
                            ... on MirrorValue {{ display_value }}
                            ... on BoardRelationValue {{
                                linked_item_ids
                                linked_items {{ id name }}
                            }}
                        }}
                    }}
                }}
            }}
        }}
        """

        data = gql(query)
        if not data:
            print(f"⚠️ No data returned from {board_name}.")
            return []

        items_page = data["items_page"]
        items = items_page["items"]

        print(f"📦 Page {page}: {len(items)} items")
        page += 1

        for it in items:
            doc = {
                "item_id": it["id"],
                "item_name": it["name"],
                "state": it["state"],
                "group": it["group"]["title"],
                "Board": board_name,
            }

            # Add all column values dynamically
            for cv in it["column_values"]:
                doc[col_map.get(cv["id"], cv["id"])] = (
                    cv.get("text")
                    or cv.get("display_value")
                    or cv.get("value")
                    or ""
                )

            documents.append(doc)

        cursor = items_page["cursor"]
        if cursor is None:
            break

        time.sleep(0.1)

    return documents


# ─── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":

    print("🧹 Removing OLD discarded items...")
    discard_collection.delete_many({})   # FULL REFRESH
    print("✔ Old data cleared.\n")

    final_docs = refresh_discard_items(DISCARDED_BOARD_ID)

    if final_docs:
        discard_collection.insert_many(final_docs)
        print(f"\n✅ Inserted {len(final_docs)} discarded items into MongoDB")
    else:
        print("\n⚠️ No items found in Discarded ITEMS board")

    print("\n🎉 Discard refresh completed successfully!")
