import time, logging
import app

import ops

next_alert = time.monotonic() + 60
while True:
    try:
        if not app.drain():
            time.sleep(0.35)
    except Exception:
        logging.exception("Queue polling failed")
        time.sleep(3)
    if time.monotonic() >= next_alert:
        next_alert = time.monotonic() + 3600
        try:
            ops.alert(app.db)
        except Exception:
            logging.warning("Optional Slack notification failed")
