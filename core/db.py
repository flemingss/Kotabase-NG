import os
import psycopg2
from psycopg2.extras import RealDictCursor

DB = dict(
    host=os.environ.get("KOTOBASE_DB_HOST", "localhost"),
    dbname=os.environ.get("KOTOBASE_DB_NAME", "kotobase"),
    user=os.environ.get("KOTOBASE_DB_USER", "postgres"),
    password=os.environ.get("KOTOBASE_DB_PASSWORD", "postgres"),
)


def get_conn():
    return psycopg2.connect(cursor_factory=RealDictCursor, **DB)
