# 📊 Monday.com Data Extractor & Analytics Pipeline

An end-to-end data extraction and analytics pipeline that pulls data from Monday.com, stores it in MongoDB, exposes it via FastAPI, and enables seamless reporting in Power BI.

This project is designed for automation, scalability, and reliability, running fully on AWS EC2 with cron-based scheduling.

## 🚀 Features

- 🔄 Automated extraction from Monday.com (Boards, Items, Groups, Activity Logs)
- 📦 MongoDB storage with snapshot & refresh strategies
- ⚡ FastAPI endpoints to serve structured data
- 📈 Power BI ready (API-based integration)
- ⏱️ Cron-based scheduling for daily runs
- 🧪 Duplicate handling & incremental updates
- 📜 Centralized logging and failure detection
- 🔐 Environment-based configuration (.env)

## 🏗️ Architecture Overview
```
Monday.com (GraphQL API)
        ↓
Python Extraction Scripts
        ↓
MongoDB (AWS EC2)
        ↓
FastAPI (REST API)
        ↓
Power BI Dashboards
```

## 📂 Project Structure
```
Monday_data/
│
├── boards/                    # Board & item extraction scripts
├── activity/                  # Activity log extraction
├── Current_asset_snapshot/    # Snapshot-based data refresh
├── forms/                     # Form ingestion & processing
│
├── app.py                     # FastAPI application
├── daily_status_snapshot.py   # Daily snapshot automation
├── run_all.sh                 # Master runner script
├── .env                       # Environment variables (not committed)
└── README.md
```

## ⚙️ Tech Stack
- Python 3
- Monday.com GraphQL API
- MongoDB
- FastAPI
- AWS EC2 (Ubuntu/Amazon Linux)
- Cron Jobs
- Power BI

## Included Scripts

- **alert_email.py**: Sends alert emails based on board activity.
- **discarded.py**: Handles discarded items from boards.
- **inventory_in_out.py**: Manages inventory in and out operations.
- **inventory_mang.py**: Inventory management automation.
- **run_all.sh**: Shell script to run all board-related scripts.
- **under_qc_done.py**: Processes items marked as QC done.
- **under_qc.py**: Handles items currently under QC.

## Usage

1. Clone the repository.
2. Configure any required environment variables or API keys.
3. Run the desired Python or shell script as needed.

## Detailed Function Descriptions (Step-by-Step)

### alert_email.py
1. Loads email credentials from environment variables.
2. Composes an alert email if a cron job fails.
3. Sends the email using SMTP (Gmail).
4. Used by run_all.sh to notify failures.

### discarded.py
1. Loads Monday.com API and MongoDB credentials from environment variables.
2. Connects to the Monday.com API and MongoDB.
3. Fetches discarded items from a specific board using GraphQL queries.
4. Maps board columns and groups for data extraction.
5. Stores discarded items in the MongoDB 'Discard_items' collection.

### inventory_in_out.py
1. Loads Monday.com API and MongoDB credentials from environment variables.
2. Connects to the Monday.com API and MongoDB.
3. Fetches inventory data from target boards using GraphQL queries.
4. Maps board columns and groups for logistics data extraction.
5. Stores inventory in/out data in the MongoDB 'logistics' collection.

### inventory_mang.py
1. Loads Monday.com API and MongoDB credentials from environment variables.
2. Connects to the Monday.com API and MongoDB.
3. Creates a unique index for inventory management.
4. Fetches inventory management data from target boards using GraphQL queries.
5. Stores inventory management data in the MongoDB 'Inventory_mang' collection.

### under_qc_done.py
1. Loads Monday.com API and MongoDB credentials from environment variables.
2. Connects to the Monday.com API and MongoDB.
3. Fetches items marked as QC done from multiple boards using GraphQL queries.
4. Stores QC done items in the MongoDB 'Boards_data' collection.

### under_qc.py
1. Loads Monday.com API and MongoDB credentials from environment variables.
2. Connects to the Monday.com API and MongoDB.
3. Fetches items currently under QC from multiple boards using GraphQL queries.
4. Stores under QC items in the MongoDB 'Boards_data' collection.

### run_all.sh
1. Runs all board-related Python scripts sequentially.
2. Logs the output and status of each script.
3. Tracks failed scripts and triggers alert_email.py if any fail.
4. Cleans up log and status at the end of execution.

## License

MIT License
