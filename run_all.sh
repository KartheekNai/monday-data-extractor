#!/bin/bash

LOG_FILE="/home/ec2-user/Monday_data/boards/run_all.log"
FAILED_SCRIPTS=""

# Start of the run
echo "===== Run started: $(date) =====" >> "$LOG_FILE"

run_script() {
    SCRIPT_PATH="$1"
    SCRIPT_NAME=$(basename "$SCRIPT_PATH")

    echo "▶ Running: $SCRIPT_NAME" | tee -a "$LOG_FILE"

    # Run script and capture output into log
    python3 "$SCRIPT_PATH" >> "$LOG_FILE" 2>&1
    STATUS=$?

    if [ $STATUS -ne 0 ]; then
        echo "❌ FAILED: $SCRIPT_NAME" | tee -a "$LOG_FILE"
        FAILED_SCRIPTS="${FAILED_SCRIPTS}${SCRIPT_NAME}, "
    else
        echo "✅ SUCCESS: $SCRIPT_NAME" | tee -a "$LOG_FILE"
    fi
}

# ---- Add activity scripts here ----
run_script "/home/ec2-user/Monday_data/boards/discarded.py"
run_script "/home/ec2-user/Monday_data/boards/inventory_in_out.py"
run_script "/home/ec2-user/Monday_data/boards/inventory_mang.py"
run_script "/home/ec2-user/Monday_data/boards/under_qc.py"
run_script "/home/ec2-user/Monday_data/boards/under_qc_done.py"

# ------------------------------------------------
# ✅ ADD YOUR STATUS SNAPSHOT SCRIPT HERE
# (must run AFTER inventory_mang.py)
# ------------------------------------------------
run_script "/home/ec2-user/Monday_data/daily_status_snapshot.py"


# Clean up trailing comma
FAILED_SCRIPTS=$(echo "$FAILED_SCRIPTS" | sed 's/, $//')

# Final status handling
if [ -n "$FAILED_SCRIPTS" ]; then
    echo "❌ Some scripts failed: $FAILED_SCRIPTS" | tee -a "$LOG_FILE"

    # Trigger email alert with failed script list
    python3 /home/ec2-user/Monday_data/boards/alert_email.py "$FAILED_SCRIPTS"

    echo "===== Run finished: $(date) =====" >> "$LOG_FILE"
    echo "" >> "$LOG_FILE"

    exit 1
else
    echo "🎉 All scripts completed successfully!" | tee -a "$LOG_FILE"

    echo "===== Run finished: $(date) =====" >> "$LOG_FILE"
    echo "" >> "$LOG_FILE"

    exit 0
fi
