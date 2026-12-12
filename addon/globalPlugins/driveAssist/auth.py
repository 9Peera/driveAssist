# DriveAssist - Google sign-in (OAuth 2.0 for desktop apps) and account storage
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Sign-in uses the loopback flow with PKCE: the browser opens Google's sign-in page
and Google sends the result back to a tiny web server on 127.0.0.1 run by DriveAssist.

A built-in Client ID (client_default.json, published by the add-on author after
Google verification) is used when present; otherwise each user supplies their own
OAuth Client ID (type "Desktop app") from their own Google Cloud project. Tokens and the client secret are encrypted with Windows DPAPI,
so only the same Windows user on the same computer can read them."""

import base64
import ctypes
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
ABOUT_URL = "https://www.googleapis.com/drive/v3/about"
SCOPES = "openid email https://www.googleapis.com/auth/drive"
LOGIN_TIMEOUT = 300  # seconds
CONSOLE = "https://console.cloud.google.com"


def consoleUrl(page, projectId=""):
	"""Google Cloud Console page for the user's project: 'driveApi', 'audience' or 'clients'."""
	paths = {
		"driveApi": "/apis/library/drive.googleapis.com",
		"audience": "/auth/audience",
		"clients": "/auth/clients",
		"home": "/",
	}
	url = CONSOLE + paths.get(page, "/")
	if projectId:
		url += "?project=" + urllib.parse.quote(projectId)
	return url


class AuthError(Exception):
	def __init__(self, code, message=""):
		super().__init__(message or code)
		self.code = code
		self.message = message


# ---------------------------------------------------------------- DPAPI

class _Blob(ctypes.Structure):
	_fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _toBlob(data):
	buf = ctypes.create_string_buffer(data, len(data))
	return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _fromBlob(blob):
	data = ctypes.string_at(blob.pbData, blob.cbData)
	ctypes.windll.kernel32.LocalFree(blob.pbData)
	return data


def protect(data):
	if os.name != "nt":  # only used by the test suite
		return b"TEST" + base64.b64encode(data)
	inBlob, _keep = _toBlob(data)
	outBlob = _Blob()
	if not ctypes.windll.crypt32.CryptProtectData(
		ctypes.byref(inBlob), "DriveAssist", None, None, None, 0x1, ctypes.byref(outBlob)
	):
		raise ctypes.WinError()
	return _fromBlob(outBlob)


def unprotect(data):
	if os.name != "nt":
		return base64.b64decode(data[4:])
	inBlob, _keep = _toBlob(data)
	outBlob = _Blob()
	if not ctypes.windll.crypt32.CryptUnprotectData(
		ctypes.byref(inBlob), None, None, None, None, 0x1, ctypes.byref(outBlob)
	):
		raise ctypes.WinError()
	return _fromBlob(outBlob)


# ---------------------------------------------------------------- HTTP helpers

def _b64url(data):
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decodeJwtPayload(token):
	try:
		payload = token.split(".")[1]
		payload += "=" * (-len(payload) % 4)
		return json.loads(base64.urlsafe_b64decode(payload))
	except Exception:
		return {}


def _request(url, data=None, headers=None, method=None, timeout=30):
	body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
	req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
	if body is not None:
		req.add_header("Content-Type", "application/x-www-form-urlencoded")
	try:
		with urllib.request.urlopen(req, timeout=timeout) as resp:
			raw = resp.read()
			return json.loads(raw) if raw else {}
	except urllib.error.HTTPError as e:
		try:
			info = json.loads(e.read() or b"{}")
		except ValueError:
			info = {}
		err = info.get("error")
		if isinstance(err, dict):  # Drive API style
			raise AuthError(str(err.get("status") or e.code), err.get("message", ""))
		raise AuthError(err or str(e.code), info.get("error_description", ""))
	except urllib.error.URLError as e:
		raise AuthError("network", str(e.reason))


# ---------------------------------------------------------------- loopback server

_PAGE = """<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8"><title>DriveAssist</title></head>
<body><main><h1>{title}</h1><p>{text}</p><p lang="en">{textEn}</p></main></body></html>"""


class _Handler(http.server.BaseHTTPRequestHandler):
	def do_GET(self):  # noqa: N802 (name required by BaseHTTPRequestHandler)
		query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
		if "code" not in query and "error" not in query:
			self.send_response(404)
			self.end_headers()
			return
		self.server.result = {k: v[0] for k, v in query.items()}
		if "code" in query:
			page = _PAGE.format(
				title="ลงชื่อเข้าใช้สำเร็จ",
				text="DriveAssist ได้รับการอนุญาตแล้ว ปิดหน้านี้แล้วกลับไปที่ NVDA ได้เลย",
				textEn="Sign-in complete. You can close this page and return to NVDA.",
			)
		else:
			page = _PAGE.format(
				title="ลงชื่อเข้าใช้ไม่สำเร็จ",
				text="ไม่ได้รับการอนุญาต ปิดหน้านี้แล้วกลับไปที่ NVDA",
				textEn="Sign-in was not completed. Close this page and return to NVDA.",
			)
		data = page.encode("utf-8")
		self.send_response(200)
		self.send_header("Content-Type", "text/html; charset=utf-8")
		self.send_header("Content-Length", str(len(data)))
		self.end_headers()
		self.wfile.write(data)

	def log_message(self, *args):
		pass


# ---------------------------------------------------------------- account manager

class AccountManager:
	def __init__(self, storePath, openBrowser=None, defaultClientPath=None):
		self.storePath = storePath
		self.defaultClientPath = defaultClientPath
		self._openBrowser = openBrowser or webbrowser.open
		self._lock = threading.RLock()
		self._data = self._load()

	# ------------------------------------------------------------ storage

	def _load(self):
		try:
			with open(self.storePath, "rb") as f:
				return json.loads(unprotect(f.read()).decode("utf-8"))
		except FileNotFoundError:
			return {"client": {}, "accounts": {}}
		except Exception:
			# Unreadable (another Windows user or a damaged file): start clean, keep a backup
			try:
				os.replace(self.storePath, self.storePath + ".bad")
			except OSError:
				pass
			return {"client": {}, "accounts": {}}

	def _save(self):
		os.makedirs(os.path.dirname(self.storePath), exist_ok=True)
		tmp = self.storePath + ".tmp"
		with open(tmp, "wb") as f:
			f.write(protect(json.dumps(self._data).encode("utf-8")))
		os.replace(tmp, self.storePath)

	# ------------------------------------------------------------ client id

	def defaultClient(self):
		"""The built-in client shipped with the add-on, if any."""
		if not self.defaultClientPath:
			return {}
		try:
			with open(self.defaultClientPath, "r", encoding="utf-8") as f:
				info = json.load(f).get("installed", {})
		except (OSError, ValueError, AttributeError):
			return {}
		if not str(info.get("client_id", "")).endswith(".apps.googleusercontent.com"):
			return {}
		return {"client_id": info["client_id"], "client_secret": info.get("client_secret", ""),
			"project_id": info.get("project_id", ""), "default": True}

	def ownClient(self):
		c = self._data.get("client", {})
		return c if c.get("client_id") else {}

	def activeClient(self):
		return self.ownClient() or self.defaultClient()

	def usingDefault(self):
		return not self.ownClient() and bool(self.defaultClient())

	def clientConfigured(self):
		return bool(self.activeClient())

	def clientId(self):
		return self.ownClient().get("client_id", "")

	def projectId(self):
		return self.ownClient().get("project_id", "")

	def setClient(self, clientId, clientSecret, projectId=""):
		clientId = clientId.strip()
		if not clientId.endswith(".apps.googleusercontent.com"):
			raise AuthError("bad_client_id")
		with self._lock:
			self._data["client"] = {"client_id": clientId, "client_secret": clientSecret.strip(),
				"project_id": projectId.strip()}
			self._save()

	def importClientJson(self, path):
		"""Read the client_secret_*.json file downloaded from Google Cloud Console."""
		try:
			with open(path, "r", encoding="utf-8") as f:
				data = json.load(f)
		except (OSError, ValueError):
			raise AuthError("bad_json")
		if "installed" in data:
			info = data["installed"]
		elif "web" in data:
			raise AuthError("web_client")
		else:
			raise AuthError("bad_json")
		self.setClient(info.get("client_id", ""), info.get("client_secret", ""), info.get("project_id", ""))
		return info.get("client_id", "")

	def clearClient(self):
		with self._lock:
			self._data["client"] = {}
			self._save()

	# ------------------------------------------------------------ accounts

	def accounts(self):
		with self._lock:
			return sorted(self._data.get("accounts", {}).values(), key=lambda a: a.get("email", "").lower())

	def account(self, email):
		return self._data.get("accounts", {}).get(email)

	def login(self, onDone, cancelEvent=None, loginHint=None):
		"""Run the browser sign-in in a thread. onDone(email, error) is called from that thread."""
		if not self.clientConfigured():
			onDone(None, AuthError("no_client"))
			return
		threading.Thread(target=self._loginThread, args=(onDone, cancelEvent, loginHint),
			name="DriveAssistLogin", daemon=True).start()

	def _loginThread(self, onDone, cancelEvent, loginHint):
		try:
			email = self._doLogin(cancelEvent, loginHint)
		except AuthError as e:
			onDone(None, e)
			return
		except Exception as e:
			onDone(None, AuthError("unexpected", str(e)))
			return
		onDone(email, None)

	def _doLogin(self, cancelEvent, loginHint):
		client = self.activeClient()
		server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
		server.timeout = 0.5
		server.result = None
		redirect = "http://127.0.0.1:%d" % server.server_address[1]
		verifier = _b64url(secrets.token_bytes(48))
		challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
		state = secrets.token_urlsafe(24)
		params = {
			"client_id": client["client_id"],
			"redirect_uri": redirect,
			"response_type": "code",
			"scope": SCOPES,
			"code_challenge": challenge,
			"code_challenge_method": "S256",
			"state": state,
			"access_type": "offline",
			"prompt": "select_account consent",
		}
		if loginHint:
			params["login_hint"] = loginHint
		try:
			self._openBrowser(AUTH_URL + "?" + urllib.parse.urlencode(params))
			deadline = time.time() + LOGIN_TIMEOUT
			while server.result is None:
				if cancelEvent is not None and cancelEvent.is_set():
					raise AuthError("cancelled")
				if time.time() > deadline:
					raise AuthError("timeout")
				server.handle_request()
		finally:
			server.server_close()
		result = server.result
		if result.get("state") != state:
			raise AuthError("bad_state")
		if "error" in result:
			raise AuthError(result["error"])
		tokens = _request(TOKEN_URL, {
			"client_id": client["client_id"],
			"client_secret": client.get("client_secret", ""),
			"code": result["code"],
			"code_verifier": verifier,
			"redirect_uri": redirect,
			"grant_type": "authorization_code",
		})
		claims = _decodeJwtPayload(tokens.get("id_token", ""))
		email = claims.get("email")
		if not email:
			raise AuthError("no_email")
		if not tokens.get("refresh_token"):
			raise AuthError("no_refresh_token")
		granted = tokens.get("scope", SCOPES)
		with self._lock:
			self._data.setdefault("accounts", {})[email] = {
				"email": email,
				"refresh_token": tokens["refresh_token"],
				"access_token": tokens.get("access_token", ""),
				"expires_at": time.time() + int(tokens.get("expires_in", 3600)) - 60,
				"full_drive": "https://www.googleapis.com/auth/drive" in granted.split(),
				# Remember which client signed in: refresh must use the same one
				"client": {"client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
					"project_id": client.get("project_id", ""), "default": bool(client.get("default"))},
				# Google sends an expiry for refresh tokens only while the project is in Testing
				"testing": bool(tokens.get("refresh_token_expires_in")),
				"added": time.time(),
				"status": "ok",
			}
			self._save()
		return email

	def accessToken(self, email, forceRefresh=False):
		with self._lock:
			acc = self.account(email)
			if not acc:
				raise AuthError("unknown_account")
			if not forceRefresh and acc.get("access_token") and acc.get("expires_at", 0) > time.time():
				return acc["access_token"]
			client = acc.get("client") or self._data.get("client", {})
			refreshToken = acc["refresh_token"]
		try:
			tokens = _request(TOKEN_URL, {
				"client_id": client.get("client_id", ""),
				"client_secret": client.get("client_secret", ""),
				"refresh_token": refreshToken,
				"grant_type": "refresh_token",
			})
		except AuthError as e:
			if e.code == "invalid_grant":
				with self._lock:
					acc["status"] = "expired"
					acc["access_token"] = ""
					self._save()
			raise
		with self._lock:
			acc["access_token"] = tokens["access_token"]
			acc["expires_at"] = time.time() + int(tokens.get("expires_in", 3600)) - 60
			acc["status"] = "ok"
			self._save()
			return acc["access_token"]

	def apiGet(self, email, url, params=None):
		if params:
			url += "?" + urllib.parse.urlencode(params)
		for attempt in (0, 1):
			token = self.accessToken(email, forceRefresh=bool(attempt))
			try:
				return _request(url, headers={"Authorization": "Bearer " + token})
			except AuthError as e:
				if attempt == 0 and e.code in ("401", "UNAUTHENTICATED"):
					continue
				raise

	def about(self, email):
		return self.apiGet(email, ABOUT_URL, {"fields": "user(displayName,emailAddress),storageQuota(limit,usage)"})

	def remove(self, email, revoke=True):
		"""Revoke DriveAssist's access at Google (best effort) and forget the account."""
		with self._lock:
			acc = self._data.get("accounts", {}).pop(email, None)
			self._save()
		if acc and revoke:
			try:
				_request(REVOKE_URL, {"token": acc.get("refresh_token", "")})
			except AuthError:
				return False
		return True
