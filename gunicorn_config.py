import multiprocessing

bind = "0.0.0.0:5500"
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
errorlog = "/home/dashboards/Dashboards/logs/gunicorn-error.log"
accesslog = "/home/dashboards/Dashboards/logs/gunicorn-access.log"
loglevel = "info"
capture_output = True
forwarded_allow_ips = '*'
proxy_allow_ips = '*'
