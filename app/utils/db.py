import psycopg2
import psycopg2.extensions
from psycopg2 import pool as pg_pool
from psycopg2.extras import NamedTupleCursor
from contextlib import contextmanager
from app.config.config import DB_CONFIG, DB_CONN_TIMEOUT

# Pool de conexões por processo (cada worker do Gunicorn tem o seu). Evita o
# custo de abrir uma conexão TCP+autenticação nova a cada requisição.
_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        _pool = pg_pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=5,
            cursor_factory=NamedTupleCursor,
            connect_timeout=DB_CONN_TIMEOUT,
            **DB_CONFIG,
        )
    return _pool


class _PooledConnection:
    """Envelope fino em volta de uma conexão do pool: .close() devolve a
    conexão ao pool em vez de encerrá-la de verdade. O restante da interface
    (cursor(), commit(), rollback(), etc.) é repassado direto para a conexão
    real, então o resto do código não precisa saber que existe um pool."""

    def __init__(self, conn, pool):
        self._conn = conn
        self._pool = pool
        self._closed = False

    def close(self):
        if self._closed:
            return
        conn = self._conn
        try:
            if conn.closed:
                self._pool.putconn(conn, close=True)
            else:
                if conn.get_transaction_status() != psycopg2.extensions.TRANSACTION_STATUS_IDLE:
                    conn.rollback()
                self._pool.putconn(conn)
        except Exception:
            try:
                self._pool.putconn(conn, close=True)
            except Exception:
                pass
        self._closed = True

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def connect(timeout: int = None):
    """Obtém uma conexão do pool (cursor com acesso por atributo, row.COLUNA).

    O parâmetro timeout é mantido só por compatibilidade de assinatura com o
    código existente - como as conexões do pool já estão abertas na maior
    parte das vezes, ele só tem efeito quando o pool precisa abrir uma
    conexão física nova (controlado por DB_CONN_TIMEOUT no momento em que o
    pool é criado).
    """
    pool = _get_pool()
    conn = pool.getconn()
    return _PooledConnection(conn, pool)


@contextmanager
def get_conn(timeout: int = 10):
    conn = None
    try:
        conn = connect(timeout=timeout)
        yield conn
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
