from flask import jsonify


def ok(data=None, message: str | None = None):
    payload = {"success": True}
    if data is not None:
        payload["data"] = data
    if message:
        payload["message"] = message
    return jsonify(payload), 200


def error(message: str, code: int = 400, details: str | None = None):
    payload = {"success": False, "error": message}
    if details:
        payload["details"] = details
    return jsonify(payload), code


