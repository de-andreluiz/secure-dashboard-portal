import pyodbc
from contextlib import contextmanager
from app.config.config import CONN_LOCAL


@contextmanager
def get_conn(timeout: int = 10):
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=timeout)
        yield conn
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


