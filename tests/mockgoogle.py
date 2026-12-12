"""A small fake of Google's OAuth and Drive endpoints for tests."""

import base64
import hashlib
import http.server
import json
import re
import threading
import urllib.parse

DOC = "application/vnd.google-apps.document"
FOLDER = "application/vnd.google-apps.folder"


class State:
	def __init__(self):
		self.files = {
			"f1": {"id": "f1", "name": "รายงาน", "mimeType": DOC, "parents": ["root"], "ownedByMe": True,
				"owners": [{"displayName": "Peera"}], "capabilities": {"canShare": True}},
			"f2": {"id": "f2", "name": "a.pdf", "mimeType": "application/pdf", "size": "5", "parents": ["root"]},
			"d1": {"id": "d1", "name": "งาน", "mimeType": FOLDER, "parents": ["root"]},
		}
		self.perms = {"f1": [{"id": "o", "type": "user", "role": "owner", "emailAddress": "p@g.com"}]}
		self.uploads = {}
		self.challenges = {}
		self.fail = []  # list of (method, path-regex, status or "drop") consumed in order
		self.log = []
		self.testingMode = False
		self.comments = {}


class Handler(http.server.BaseHTTPRequestHandler):
	state = None
	base = ""

	def log_message(self, *args):
		pass

	def _json(self, code, obj, headers=None):
		data = json.dumps(obj).encode()
		self.send_response(code)
		for k, v in (headers or {}).items():
			self.send_header(k, v)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(data)))
		self.end_headers()
		self.wfile.write(data)

	def _raw(self, data):
		self.send_response(200)
		self.send_header("Content-Length", str(len(data)))
		self.end_headers()
		self.wfile.write(data)

	def _body(self):
		n = int(self.headers.get("Content-Length") or 0)
		return self.rfile.read(n)

	def _injected(self, method, path):
		for i, (m, pattern, action) in enumerate(self.state.fail):
			if m == method and re.search(pattern, path):
				del self.state.fail[i]
				return action
		return None

	def route(self, method):
		st = self.state
		u = urllib.parse.urlparse(self.path)
		qs = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
		path = u.path
		st.log.append((method, path, qs))
		action = self._injected(method, path)
		if action == "drop":
			self._body()
			self.close_connection = True
			self.connection.shutdown(2)
			return
		if isinstance(action, int):
			self._body()
			return self._json(action, {"error": {"code": action, "message": "injected", "errors": [{"reason": "backendError"}]}})

		# ---- OAuth
		if path == "/token":
			body = {k: v[0] for k, v in urllib.parse.parse_qs(self._body().decode()).items()}
			if body["grant_type"] == "authorization_code":
				ch = base64.urlsafe_b64encode(hashlib.sha256(body["code_verifier"].encode()).digest()).rstrip(b"=").decode()
				if ch != st.challenges.get(body["code"]):
					return self._json(400, {"error": "invalid_grant"})
				idt = "x." + base64.urlsafe_b64encode(json.dumps({"email": "p@g.com"}).encode()).rstrip(b"=").decode() + ".y"
				out = {"access_token": "TOK", "refresh_token": "RT1", "expires_in": 3600, "id_token": idt,
					"scope": "openid email https://www.googleapis.com/auth/drive"}
				if st.testingMode:
					out["refresh_token_expires_in"] = 604799
				return self._json(200, out)
			if body.get("refresh_token") == "RT1":
				return self._json(200, {"access_token": "TOK", "expires_in": 3600})
			return self._json(400, {"error": "invalid_grant"})
		if path == "/revoke":
			self._body()
			return self._json(200, {})

		if self.headers.get("Authorization") != "Bearer TOK":
			return self._json(401, {"error": {"code": 401, "status": "UNAUTHENTICATED"}})

		# ---- Drive
		if path == "/drive/v3/about":
			return self._json(200, {"user": {"displayName": "Peera"}, "storageQuota": {"usage": "1000", "limit": "2000"}})
		if path == "/drive/v3/files" and method == "GET":
			q = qs.get("q", "")
			if "in parents" in q:
				pid = re.match(r"'(.*?)' in parents", q).group(1)
				items = [f for f in st.files.values() if pid in f.get("parents", []) and not f.get("trashed")]
			elif "fullText" in q:
				items = [f for f in st.files.values() if "pdf" in f["name"]]
			elif "trashed = true" in q:
				items = [f for f in st.files.values() if f.get("trashed")]
			elif "sharedWithMe" in q:
				items = [f for f in st.files.values() if f.get("sharedWithMeTime")]
			else:
				items = list(st.files.values())
			start = int(qs.get("pageToken", 0))
			out = {"files": items[start:start + 2]}
			if start + 2 < len(items):
				out["nextPageToken"] = str(start + 2)
			return self._json(200, out)
		if path == "/drive/v3/files" and method == "POST":
			b = json.loads(self._body())
			nid = "n%d" % len(st.files)
			st.files[nid] = dict(b, id=nid)
			return self._json(200, st.files[nid])
		m = re.match(r"/drive/v3/files/(\w+)$", path)
		if m:
			fid = m.group(1)
			if fid not in st.files:
				self._body()
				return self._json(404, {"error": {"code": 404, "errors": [{"reason": "notFound"}], "message": "nf"}})
			if method == "PATCH":
				f = st.files[fid]
				f.update(json.loads(self._body() or b"{}"))
				if "addParents" in qs:
					f["parents"] = [qs["addParents"]]
				return self._json(200, f)
			if method == "GET" and qs.get("alt") == "media":
				return self._raw(b"%PDF-")
			if method == "GET":
				return self._json(200, st.files[fid])
			if method == "DELETE":
				st.files.pop(fid)
				self.send_response(204)
				self.end_headers()
				return
		if re.match(r"/drive/v3/files/\w+/export", path):
			if qs.get("mimeType") == "text/html":
				return self._raw('<html><head><style>p{color:red}</style></head><body>'
					'<h1 class="c1" style="x">หัวข้อ</h1><p><span>ย่อหน้า</span></p>'
					'<a href="https://www.google.com/url?q=https://example.com&amp;sa=D">ลิงก์</a></body></html>'.encode())
			if qs.get("mimeType") == "text/csv":
				return self._raw("ชื่อ,คะแนน\nก,1\nข,2\n".encode())
			return self._raw("สวัสดี DriveAssist".encode())
		cm = re.match(r"/drive/v3/files/(\w+)/copy$", path)
		if cm and method == "POST":
			b = json.loads(self._body())
			nid = "c%d" % len(st.files)
			st.files[nid] = dict(st.files[cm.group(1)], **b, id=nid)
			return self._json(200, st.files[nid])
		com = re.match(r"/drive/v3/files/(\w+)/comments(?:/(\w+)/replies)?$", path)
		if com:
			fid, cid = com.groups()
			lst = st.comments.setdefault(fid, [])
			if method == "GET":
				return self._json(200, {"comments": lst})
			b = json.loads(self._body())
			if cid:
				c = [x for x in lst if x["id"] == cid][0]
				c.setdefault("replies", []).append(dict(b, id="r%d" % len(c.get("replies", []))))
				if b.get("action") == "resolve":
					c["resolved"] = True
				if b.get("action") == "reopen":
					c["resolved"] = False
				return self._json(200, {"id": "r"})
			c = dict(b, id="cm%d" % len(lst), author={"displayName": "Peera"}, resolved=False)
			lst.append(c)
			return self._json(200, {"id": c["id"]})
		rv = re.match(r"/drive/v3/files/(\w+)/revisions(?:/(\w+))?$", path)
		if rv:
			if rv.group(2):
				return self._raw(b"OLD-" + rv.group(2).encode())
			return self._json(200, {"revisions": [
				{"id": "1", "modifiedTime": "2026-12-01T00:00:00Z", "exportLinks": {"application/pdf": self.base + "/exp/1"}},
				{"id": "2", "modifiedTime": "2026-12-10T00:00:00Z"}]})
		if path.startswith("/exp/"):
			return self._raw(b"EXPORTED-REV")
		pm = re.match(r"/drive/v3/files/(\w+)/permissions(?:/(\w+))?$", path)
		if pm:
			fid, pid = pm.groups()
			lst = st.perms.setdefault(fid, [])
			if method == "GET":
				return self._json(200, {"permissions": lst})
			if method == "POST":
				b = json.loads(self._body())
				b["id"] = "p%d" % len(lst)
				lst.append(b)
				return self._json(200, b)
			if method == "PATCH":
				b = json.loads(self._body())
				for x in lst:
					if x["id"] == pid:
						x.update(b)
				return self._json(200, {})
			if method == "DELETE":
				st.perms[fid] = [x for x in lst if x["id"] != pid]
				self.send_response(204)
				self.end_headers()
				return
		if path == "/drive/v3/drives":
			return self._json(200, {"drives": [{"id": "sd1", "name": "ทีม"}]})
		if path == "/upload/drive/v3/files" and method == "POST":
			self._body()
			sid = "s%d" % len(st.uploads)
			st.uploads[sid] = b""
			self.send_response(200)
			self.send_header("Location", self.base + "/upload/session/" + sid)
			self.send_header("Content-Length", "0")
			self.end_headers()
			return
		um = re.match(r"/upload/session/(\w+)", path)
		if um and method == "PUT":
			sid = um.group(1)
			data = self._body()
			rng = self.headers.get("Content-Range", "")
			total = int(rng.split("/")[1])
			if rng.startswith("bytes */"):
				pass  # status query
			else:
				start = int(rng.split(" ")[1].split("-")[0])
				if start != len(st.uploads[sid]):
					return self._json(400, {"error": {"code": 400, "message": "bad range"}})
				st.uploads[sid] += data
			got = len(st.uploads[sid])
			if got < total:
				self.send_response(308)
				if got:
					self.send_header("Range", "bytes=0-%d" % (got - 1))
				self.send_header("Content-Length", "0")
				self.end_headers()
				return
			return self._json(200, {"id": "up_" + sid, "name": "big.bin", "mimeType": "application/octet-stream", "size": str(total)})
		self._body()
		return self._json(404, {"error": {"code": 404, "errors": [{"reason": "notFound"}], "message": "nf"}})

	def do_GET(self):
		self.route("GET")

	def do_POST(self):
		self.route("POST")

	def do_PATCH(self):
		self.route("PATCH")

	def do_PUT(self):
		self.route("PUT")

	def do_DELETE(self):
		self.route("DELETE")


def start():
	state = State()
	handler = type("H", (Handler,), {"state": state})
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
	handler.base = "http://127.0.0.1:%d" % server.server_address[1]
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server, state, handler.base
