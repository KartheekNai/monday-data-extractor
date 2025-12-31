#!/usr/bin/env python3
import requests, time, os, pymongo, sys
from dotenv import load_dotenv

# ─── LOAD CONFIG (from Monday_data/.env) ──────────────────────────────────────
BASE_DIR = "/home/ec2-user/Monday_data"
load_dotenv(os.path.join(BASE_DIR, ".env"))

API_KEY = os.getenv("MONDAY_API_KEY")
MONGO_URI = os.getenv("MONGODB_URI")

if not API_KEY:
    print("❌ ERROR: MONDAY_API_KEY missing. Check Monday_data/.env")
    sys.exit(2)

if not MONGO_URI:
    print("❌ ERROR: MONGODB_URI missing. Check Monday_data/.env")
    sys.exit(2)

PAGE_SZ = 500
URL = "https://api.monday.com/v2"
HEADERS = {"Authorization": API_KEY, "Content-Type": "application/json"}

# ─── MANUAL BOARD IDS ─────────────────────────────────────────────────────────
BOARD_IDS = [
    5001711445,
    5001711856,
    5001712049,
    5001712079,
    5011472939,
    5001712107
]

# ─── MONGODB (db=Monday, collection=Boards_data) ─────────────────────────────
try:
    client = pymongo.MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client.server_info()
except Exception as e:
    print(f"❌ Cannot connect to MongoDB: {e}")
    sys.exit(3)

db = client["Monday"]
collection = db["Boards_data"]

# ─── GRAPHQL HELPERS ─────────────────────────────────────────────────────────
def gql(query: str) -> dict:
    r = requests.post(URL, headers=HEADERS, json={"query": query})

    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text}")

    payload = r.json()
    if "errors" in payload:
        raise RuntimeError(payload["errors"])

    boards = payload["data"].get("boards", [])
    return boards[0] if boards else {}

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

# ─── FINAL FUNCTION WITH UNIQUE KEY (Item ID + Board + Group + created_at) ───
def extract_to_mongodb(BOARD_ID):

    board_name = get_board_name(BOARD_ID)
    print(f"\n🚀 Processing Board: {board_name}")

    col_map = column_map(BOARD_ID)
    grp_map = group_map(BOARD_ID)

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
                        created_at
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
            print(f"⚠️ Board ID {BOARD_ID} returned no data. Skipping.")
            return

        items_page = page_data["items_page"]
        items = items_page["items"]

        print(f"📦 Page {page}: {len(items)} items")
        page += 1

        for it in items:

            group_title = grp_map.get(it["group"]["id"], "")
            created_at = it.get("created_at", "")

            # ❌ Skip unwanted groups
            if group_title.lower() in ["to do", "working on it"]:
                continue

            # ✅ Unique check based on 4 fields:
            exists = collection.find_one({
                "item_id": it["id"],
                "Board": board_name,
                "group": group_title,
                "created_at": created_at
            })

            if exists:
                continue  # skip duplicate

            # Build document
            doc = {
                "item_id": it["id"],
                "item_name": it["name"],
                "group": group_title,
                "Board": board_name,
                "created_at": created_at
            }

            for cv in it["column_values"]:
                doc[col_map.get(cv["id"], cv["id"])] = extract_value(cv)

            documents.append(doc)

        cursor = items_page["cursor"]
        if cursor is None:
            break

        time.sleep(0.1)

    if documents:
        collection.insert_many(documents)
        print(f"✅ Inserted {len(documents)} items into MongoDB for {board_name}")
    else:
        print(f"⚠️ No new unique items for {board_name}")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    for board in BOARD_IDS:
        try:
            extract_to_mongodb(board)
        except Exception as e:
            print(f"⚠️ Error on board {board}: {e}")
            continue

    print("\n🎉 All boards processed successfully!")
