import logging
import os
import sys

import psycopg
from fastapi import FastAPI, HTTPException

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    try:
        with psycopg.connect(
            conninfo=os.getenv("DATABASE_URL", ""), connect_timeout=2
        ) as connection:
            connection.cursor().execute("SELECT 1")
    except psycopg.OperationalError as e:
        logger.error("Database connection failed: %s", e)
        raise HTTPException(status_code=503, detail="connection failed")
    return {"status": "ready"}
