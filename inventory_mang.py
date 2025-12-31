#!/usr/bin/env python3
import requests, time, os, pymongo, sys
from datetime import datetime
from dotenv import load_dotenv

# ─── LOAD CONFIG ─────────────────────────────────────────────────────────────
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

# ─── NEW BOARD IDS ───────────────────────────────────────────────────────────
BOARD_IDS = [
   2067686760 # Add your board IDs here
]

# ─── MONGODB ───────────────────────────────────────────────────────────────
client = pymongo.MongoClient(MONGO_URI)
db = client["Monday"]
collection = db["Inventory_mang"]

# 🔐 UNIQUE INDEX (item_id + group + date)
collection.create_index(
    [("item_id", 1), ("group", 1), ("date", 1)],
    unique=True
)

# ─── GRAPHQL HELPERS ───────────────────────────────────────────────────────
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


# ─── REFRESH FUNCTION (ALL GROUPS) ─────────────────────────────────────────
def refresh_board(BOARD_ID):

    board_name = get_board_name(BOARD_ID)
    print(f"\n🔄 Refreshing Board: {board_name}")

    col_map = column_map(BOARD_ID)
    grp_map = group_map(BOARD_ID)

    documents = []
    cursor = None
    page = 1

    # ⭐ Date in DD-MM-YYYY format
    today = datetime.now().strftime("%d-%m-%Y")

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
            print(f"⚠️ No data received from board {board_name}.")
            return

        items_page = page_data["items_page"]
        items = items_page["items"]

        print(f"📦 Page {page}: {len(items)} items")
        page += 1

        for it in items:
            group_title = grp_map.get(it["group"]["id"], "")

            doc = {
                "item_id": it["id"],
                "item_name": it["name"],
                "group": group_title,
                "Board": board_name,
                "date": today
            }

            for cv in it["column_values"]:
                doc[col_map.get(cv["id"], cv["id"])] = extract_value(cv)

            documents.append(doc)

        cursor = items_page["cursor"]
        if cursor is None:
            break

        time.sleep(0.1)

    # Insert new records only
    inserted_count = 0
    for doc in documents:
        try:
            collection.insert_one(doc)
            inserted_count += 1
        except pymongo.errors.DuplicateKeyError:
            pass  # Duplicate → skip

    print(f"✅ Inserted {inserted_count} new items for {board_name}")


# ─── MAIN ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    for board in BOARD_IDS:
        try:
            refresh_board(board)
        except Exception as e:
            print(f"⚠️ Skipped board {board}: {e}")

    print("\n🎉 Refresh completed successfully!")
