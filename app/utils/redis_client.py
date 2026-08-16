import os
import redis

REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')

# Cliente "de texto" (decode_responses=True) - usado pelo nosso próprio código
# (contadores de tentativas de login em JSON, ver app/utils/helpers.py).
redis_client = redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

# Cliente binário (decode_responses=False) - obrigatório para o Flask-Session,
# que serializa a sessão com pickle. Se decode_responses fosse True aqui, o
# redis-py tentaria decodificar os bytes do pickle como UTF-8 e quebraria.
redis_client_binary = redis.from_url(REDIS_URL, decode_responses=False, socket_connect_timeout=2, socket_timeout=2)
