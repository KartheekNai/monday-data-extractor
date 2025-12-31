#!/usr/bin/env python3
import requests, time, os, pymongo, sys
from datetime import datetime
from dotenv import load_dotenv
import pytz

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

# ─── BOARD IDS ────────────────────────────────────────────────────────────────
BOARD_IDS = [
    5001711445,
    5001711856,
    5001712049,
    5001712079,
    5001712107,
    5011472939
]

# ─── MONGODB ──────────────────────────────────────────────────────────────────
client = pymongo.MongoClient(MONGO_URI)
db = client["Monday"]
collection = db["Boards_data"]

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


def group_map(board_id):
    data = gql(f"""
    {{
      boards(ids:[{board_id}]) {{
        groups {{ id title }}
      }}
    }}
    """)
    return {g["id"]: g["title"] for g in data.get("groups", [])}


def extract_value(cv):
    if cv.get("text"):
        return cv["text"]
    if cv.get("type") == "mirror":
        return cv.get("display_value") or ""
    if cv.get("type") == "board_relation":
        if cv.get("linked_items"):
            return "; ".join(i["name"] for i in cv["linked_items"])
        return "; ".join(cv.get("linked_item_ids", []))
    return cv.get("value") or ""


# ─── SNAPSHOT FUNCTION ────────────────────────────────────────────────────────
def snapshot_to_mongodb(BOARD_ID):

    board_name = get_board_name(BOARD_ID)
    print(f"\n🚀 Processing Board: {board_name}")

    col_map = column_map(BOARD_ID)
    grp_map = group_map(BOARD_ID)

    # ⭐ DELETE EXISTING To Do + Working on it items for this board
    delete_result = collection.delete_many({
        "Board": board_name,
        "group": {"$in": ["TO DO", "WORKING ON IT"]}
    })

    print(f"🧹 Cleaned {delete_result.deleted_count} old items from MongoDB ({board_name})")

    documents = []
    cursor = None
    page = 1

    while True:
        cursor_arg = f', cursor:"{cursor}"' if cursor else ""
        query = f"""
        {{
            boards(ids:[{BOARD_ID}]) {{
                items_page(limit:{PAGE_SZ}{cursor_arg}) {{
                    cursor
                    items {{
                        id
                        name
                        group {{ id }}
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

        page_data = gql(query)
        if not page_data:
            print(f"⚠️ Board {board_name} returned no data. Skipping.")
            return

        items_page = page_data["items_page"]
        items = items_page["items"]

        print(f"📦 Page {page}: {len(items)} items")
        page += 1

        for it in items:

            group_title = grp_map.get(it["group"]["id"], "")

            # Only To Do + Working on it
            if group_title.lower() not in ["to do", "working on it"]:
                continue

            doc = {
                "item_id": it["id"],
                "item_name": it["name"],
                "group": group_title,
                "Board": board_name
            }

            for cv in it["column_values"]:
                doc[col_map.get(cv["id"], cv["id"])] = extract_value(cv)

            documents.append(doc)

        cursor = items_page["cursor"]
        if cursor is None:
            break

        time.sleep(0.1)

    # Insert fresh data
    if documents:
        collection.insert_many(documents)
        print(f"✅ Inserted {len(documents)} fresh items for {board_name}")
    else:
        print(f"⚠️ No items found for {board_name}")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    for board in BOARD_IDS:
        try:
            snapshot_to_mongodb(board)
        except Exception as e:
            print(f"⚠️ Skipping board {board}: {e}")

    print("\n🎉 All boards processed successfully!")
