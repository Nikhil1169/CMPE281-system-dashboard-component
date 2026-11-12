"""One process that serves the three neighbor stubs under /f2, /f3 and /f4.

In Docker this runs as its own container (F2_URL=http://stubs:9000/f2 ...).
In dev-lite and tests the dashboard calls these apps in-process.
"""
from fastapi import FastAPI

from stubs import db
from stubs.f2_devices import app as f2_app
from stubs.f3_alerts import app as f3_app
from stubs.f4_data import app as f4_app

db.create_all()

app = FastAPI(title="SafeNest neighbor stubs (F2, F3, F4)")
app.mount("/f2", f2_app)
app.mount("/f3", f3_app)
app.mount("/f4", f4_app)


@app.get("/health")
def health():
    return {"status": "up", "stubs": ["f2", "f3", "f4"]}
