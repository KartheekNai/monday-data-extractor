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

URL = "https://api.monday.com/v2"
HEADERS = {"Authorization": API_KEY, "Content-Type": "application/json"}
PAGE_SZ = 500

# ─── TARGET BOARDS ───────────────────────────────────────────────────────────
BOARD_IDS = [
    5025261895,
    2069479891
]

# ─── MONGODB ──────────────────────────────────────────────────────────────────
client = pymongo.MongoClient(MONGO_URI)
db = client["Monday"]
collection = db["logistics"]


# ─── GRAPHQL HELPERS ─────────────────────────────────────────────────────────
def gql(query: str) -> dict:
    r = requests.post(URL, headers=HEADERS, json={"query": query})
    payload = r.json()
    if "errors" in payload:
        raise RuntimeError(payload["errors"])

    boards = payload["data"].get("boards", [])
    return boards[0] if boards else {}


def get_board_name(board_id):
    d = gql(f"""{{ boards(ids:[{board_id}]) {{ name }} }}""")
    return d["name"]


def column_map(board_id):
    d = gql(f"""{{ boards(ids:[{board_id}]) {{ columns {{ id title }} }} }}""")
    return {c["id"]: c["title"] for c in d.get("columns", [])}


def group_map(board_id):
    d = gql(f"""{{ boards(ids:[{board_id}]) {{ groups {{ id title }} }} }}""")
    return {g["id"]: g["title"] for g in d.get("groups", [])}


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


# ─── CORE PROCESSING ─────────────────────────────────────────────────────────
def process_board(BOARD_ID):

    board_name = get_board_name(BOARD_ID)
    print(f"\n🚀 Processing Board: {board_name}")

    col_map = column_map(BOARD_ID)
    grp_map = group_map(BOARD_ID)

    documents_done_monday = []     # snapshot list
    documents_other = []           # refresh list

    cursor = None
    page = 1

    # ─── FETCH ALL ITEMS ─────────────────────────────────────────────────────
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

        d = gql(query)
        if not d:
            print(f"⚠️ No data found for {board_name}")
            return

        items_page = d["items_page"]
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
                "snapshot_date": datetime.now().strftime("%d-%m-%Y")
            }

            # Add column values
            for cv in it["column_values"]:
                doc[col_map.get(cv["id"], cv["id"])] = extract_value(cv)

            # Save Done group separately
            if group_title.lower() == "done":
                documents_done_monday.append(doc)
            else:
                documents_other.append(doc)

        cursor = items_page["cursor"]
        if cursor is None:
            break

        time.sleep(0.15)

    # ─────────────────────────────────────────────────────────────────────────
    #   STEP 1: Refresh NON-DONE groups
    # ─────────────────────────────────────────────────────────────────────────
    delete_other = collection.delete_many({
        "Board": board_name,
        "group": {"$ne": "Done"}
    })
    print(f"🧹 Deleted {delete_other.deleted_count} old NON-DONE items")

    if documents_other:
        collection.insert_many(documents_other)
        print(f"🔄 Inserted {len(documents_other)} refreshed NON-DONE items")

    # ─────────────────────────────────────────────────────────────────────────
    #   STEP 2: DONE GROUP — CHECK REQUEST IDs FROM MONGODB → MONDAY.COM
    # ─────────────────────────────────────────────────────────────────────────

    # Fetch existing Request IDs from MongoDB
    existing_done_cursor = collection.find(
        {"Board": board_name, "group": "Done"},
        {"Request ID": 1}
    )

    existing_ids = {
        d.get("Request ID")
        for d in existing_done_cursor
        if d.get("Request ID")
    }

    new_done_records = []

    for doc in documents_done_monday:
        req_id = doc.get("Request ID")

        if not req_id:
            continue

        # Check from MongoDB → Monday.com
        if req_id not in existing_ids:
            new_done_records.append(doc)

    if new_done_records:
        collection.insert_many(new_done_records)
        print(f"📸 Added {len(new_done_records)} NEW Done snapshot records")
    else:
        print("⛔ No NEW Request IDs found in Done group")

    print(f"✅ Completed Board: {board_name}")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    for board in BOARD_IDS:
        try:
            process_board(board)
        except Exception as e:
            print(f"⚠️ Error processing board {board}: {e}")

    print("\n🎉 All boards processed successfully!")
