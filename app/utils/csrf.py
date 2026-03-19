from functools import wraps
from flask import request
from flask_wtf.csrf import validate_csrf
from app.utils.http import error
from app.utils.logging_setup import log_info, log_error
from urllib.parse import urlparse


def require_csrf(view_func):
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        token = None
        try:
            hdrs = {k: v for k, v in request.headers.items() if k.lower() in (
                'x-csrftoken','x-csrf-token','csrf-token','content-type','x-requested-with','origin','referer'
            )}
            log_info(f"[CSRF] Validando rota={request.path} metodo={request.method} ct={request.content_type} headers={hdrs}")
        except Exception:
            pass
        # Common headers
        header_value = None
        for header in ('X-CSRFToken', 'X-CSRF-Token', 'Csrf-Token'):
            if request.headers.get(header):
                header_value = request.headers.get(header)
                break
        # Normalização do token vindo do header (pode vir duplicado e/ou com aspas)
        header_tokens = []
        if header_value:
            try:
                parts = [p.strip() for p in str(header_value).split(',') if p.strip()]
                norm = []
                for p in parts:
                    if p.startswith('"') and p.endswith('"'):
                        p = p[1:-1]
                    norm.append(p)
                header_tokens = norm
                token = header_tokens[0] if header_tokens else None
            except Exception:
                pass
        # Fallback to JSON body
        if not token:
            data = request.get_json(silent=True) or {}
            token = data.get('csrf_token')
        body_token = None
        try:
            body_token = token
        except Exception:
            body_token = None
        # Fallback ao cookie
        if not token:
            try:
                token = request.cookies.get('X-CSRFToken') or request.cookies.get('csrf_token')
            except Exception:
                token = None
        # Normalização do token do cookie
        if token:
            try:
                t = str(token).strip()
                if t.startswith('"') and t.endswith('"'):
                    token = t[1:-1]
            except Exception:
                pass
        if not token:
            try:
                has_cookie = bool(request.cookies)
                has_body = bool(request.data)
                log_error(f"[CSRF] Token ausente path={request.path} has_cookie={has_cookie} has_body={has_body}")
            except Exception:
                pass
            return error('Token CSRF ausente', 403)
        # 1) Flask-WTF
        try:
            validate_csrf(token)
            try:
                log_info(f"[CSRF] Token válido (Flask-WTF) path={request.path}")
            except Exception:
                pass
        except Exception as e_native:
            # 2) Fallback: Double-Submit Cookie + verificação de mesma origem
            try:
                cookie_token = request.cookies.get('X-CSRFToken') or request.cookies.get('csrf_token')
                if cookie_token:
                    cookie_token = str(cookie_token).split(',')[0].strip()
                    if cookie_token.startswith('"') and cookie_token.endswith('"'):
                        cookie_token = cookie_token[1:-1]
            except Exception:
                cookie_token = None
            candidates = []
            try:
                if header_tokens:
                    candidates.extend(header_tokens)
            except Exception:
                pass
            try:
                if body_token:
                    candidates.append(str(body_token))
            except Exception:
                pass
            same_token = bool(cookie_token) and any(str(c).strip() == str(cookie_token).strip() for c in candidates)
            origin_ok = True
            try:
                origin = request.headers.get('Origin') or ''
                referer = request.headers.get('Referer') or ''
                host = request.host_url.rstrip('/') if request.host_url else ''
                def same_origin(url):
                    if not url:
                        return True
                    try:
                        u = urlparse(url)
                        h = urlparse(host)
                        return (u.scheme, u.netloc) == (h.scheme, h.netloc)
                    except Exception:
                        return False
                origin_ok = same_origin(origin) and same_origin(referer)
            except Exception:
                origin_ok = True

            if same_token and origin_ok:
                try:
                    log_info(f"[CSRF] Token válido (double-submit) path={request.path}")
                except Exception:
                    pass
            else:
                try:
                    motivo = 'token_mismatch' if not same_token else 'origem_invalida'
                    log_error(f"[CSRF] Token inválido path={request.path} motivo={motivo} detalhe={str(e_native)}")
                except Exception:
                    pass
                return error('Token CSRF inválido', 403)
        return view_func(*args, **kwargs)
    return wrapper


