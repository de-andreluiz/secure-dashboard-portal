import multiprocessing
import os


def post_fork(server, worker):
    """Descarta qualquer pool de conexões Postgres herdado do processo mestre
    (preload_app=True importa a app antes do fork). Sem isso, todos os workers
    compartilhariam os mesmos file descriptors de socket abertos no mestre,
    corrompendo as conexões. Cada worker recria seu próprio pool sob demanda."""
    import app.utils.db as db_module
    db_module._pool = None


bind = os.getenv("GUNICORN_BIND", "localhost:5500")
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "gthread"
threads = max(2, multiprocessing.cpu_count())
timeout = 120
graceful_timeout = 120
keepalive = 65
backlog = 2048
worker_connections = 1000
preload_app = True
max_requests = 5000
max_requests_jitter = 500
reuse_port = True
errorlog = os.getenv("GUNICORN_ERROR_LOG", "/var/log/oxen/gunicorn-error.log")
accesslog = os.getenv("GUNICORN_ACCESS_LOG", "/var/log/oxen/gunicorn-access.log")
loglevel = "info"
capture_output = True
forwarded_allow_ips = '*'
proxy_allow_ips = '*'
