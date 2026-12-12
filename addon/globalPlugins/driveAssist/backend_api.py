# DriveAssist - online backend (Google Drive API v3)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Talks to the Drive REST API directly with urllib (pure Python, no extra
packages), using tokens from auth.AccountManager."""

import datetime
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

from .auth import AuthError
from .backend_local import OTHER_TYPES
from .lang import L

API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3"
FOLDER = "application/vnd.google-apps.folder"
SHORTCUT = "application/vnd.google-apps.shortcut"
FILE_FIELDS = (
	"id,name,mimeType,size,modifiedTime,createdTime,starred,trashed,webViewLink,shared,ownedByMe,"
	"owners(displayName,emailAddress),lastModifyingUser(displayName),parents,driveId,"
	"shortcutDetails(targetId,targetMimeType),"
	"capabilities(canEdit,canShare,canTrash,canRename,canDownload,canCopy,canDelete,canUntrash,canAddChildren)"
)
LIST_FIELDS = "nextPageToken,files(%s)" % FILE_FIELDS
CHUNK = 8 * 1024 * 1024  # upload chunk, a multiple of 256 KB
MAX_TRIES = 5
RETRY_STATUS = (429, 500, 502, 503, 504)
RETRY_REASONS = ("rateLimitExceeded", "userRateLimitExceeded", "backendError", "internalError")
_sleep = time.sleep  # replaced in tests


def _backoff(attempt):
	"""Exponential backoff with jitter: about 1, 2, 4, 8 seconds."""
	_sleep(min(2 ** attempt, 16) + random.random())
DOWNLOAD_CHUNK = 512 * 1024

DOC = "application/vnd.google-apps.document"
SHEET = "application/vnd.google-apps.spreadsheet"
SLIDES = "application/vnd.google-apps.presentation"
DRAWING = "application/vnd.google-apps.drawing"

# Google native types: (Thai, English, export formats [(ext, mime, label)], mime used to read as text)
NATIVE = {
	DOC: ("Google เอกสาร", "Google Doc", [
		("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Word (.docx)"),
		("pdf", "application/pdf", "PDF (.pdf)"),
		("txt", "text/plain", "Text (.txt)"),
		("odt", "application/vnd.oasis.opendocument.text", "OpenDocument (.odt)"),
		("rtf", "application/rtf", "Rich Text (.rtf)"),
		("epub", "application/epub+zip", "EPUB (.epub)"),
		("html", "application/zip", "Web page (.zip)"),
	], "text/plain"),
	SHEET: ("Google ชีต", "Google Sheet", [
		("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Excel (.xlsx)"),
		("pdf", "application/pdf", "PDF (.pdf)"),
		("csv", "text/csv", "CSV (.csv)"),
		("ods", "application/vnd.oasis.opendocument.spreadsheet", "OpenDocument (.ods)"),
	], "text/csv"),
	SLIDES: ("Google สไลด์", "Google Slides", [
		("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation", "PowerPoint (.pptx)"),
		("pdf", "application/pdf", "PDF (.pdf)"),
		("txt", "text/plain", "Text (.txt)"),
		("odp", "application/vnd.oasis.opendocument.presentation", "OpenDocument (.odp)"),
	], "text/plain"),
	DRAWING: ("Google ภาพวาด", "Google Drawing", [
		("pdf", "application/pdf", "PDF (.pdf)"),
		("png", "image/png", "PNG (.png)"),
		("svg", "image/svg+xml", "SVG (.svg)"),
	], None),
	"application/vnd.google-apps.form": ("Google ฟอร์ม", "Google Form", [], None),
	"application/vnd.google-apps.site": ("Google Sites", "Google Site", [], None),
	"application/vnd.google-apps.script": ("Apps Script", "Apps Script", [], None),
	"application/vnd.google-apps.jam": ("Jamboard", "Jamboard", [("pdf", "application/pdf", "PDF (.pdf)")], None),
	"application/vnd.google-apps.map": ("Google My Maps", "Google My Map", [], None),
}

# Plain files that can be read aloud directly
TEXT_EXTS = (".txt", ".csv", ".md", ".log", ".json", ".xml", ".html", ".htm", ".srt", ".brf")
OCR_EXTS = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff")
READ_LIMIT = 2 * 1024 * 1024

ROLES = ["reader", "commenter", "writer"]


def roleLabel(role):
	return {
		"owner": L("เจ้าของ", "owner"),
		"organizer": L("ผู้จัดการ", "manager"),
		"fileOrganizer": L("ผู้จัดการเนื้อหา", "content manager"),
		"writer": L("ผู้แก้ไข", "editor"),
		"commenter": L("ผู้แสดงความคิดเห็น", "commenter"),
		"reader": L("ผู้ดู", "viewer"),
	}.get(role, role)


def _ts(value):
	if not value:
		return 0.0
	try:
		return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
	except ValueError:
		return 0.0


def q(text):
	"""Quote a value for a Drive search query."""
	return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


class ApiItem:
	def __init__(self, data, isDrive=False):
		self.data = data
		self.id = data.get("id", "")
		self.name = data.get("name", "")
		self.isDrive = isDrive  # a shared drive shown as a folder
		mime = data.get("mimeType", FOLDER if isDrive else "")
		self.isShortcut = mime == SHORTCUT
		if self.isShortcut:
			details = data.get("shortcutDetails", {})
			self.targetId = details.get("targetId", self.id)
			mime = details.get("targetMimeType", "")
		else:
			self.targetId = self.id
		self.mimeType = mime
		self.isDir = isDrive or mime == FOLDER
		self.size = int(data.get("size", 0) or 0)
		self.mtime = _ts(data.get("modifiedTime"))
		self.ctime = _ts(data.get("createdTime"))
		self.starred = bool(data.get("starred"))
		self.trashed = bool(data.get("trashed"))
		self.link = data.get("webViewLink", "")
		self.driveId = data.get("driveId") or (self.id if isDrive else None)
		self.parents = data.get("parents", [])
		self.caps = data.get("capabilities", {})
		self.path = "api:" + self.id

	@property
	def ext(self):
		return os.path.splitext(self.name)[1].lower()

	@property
	def isGoogleNative(self):
		return self.mimeType in NATIVE

	def displayName(self):
		return self.name

	def kind(self):
		if self.isDrive:
			return L("ไดรฟ์ที่แชร์", "Shared drive")
		if self.isDir:
			text = L("โฟลเดอร์", "Folder")
		elif self.mimeType in NATIVE:
			text = L(NATIVE[self.mimeType][0], NATIVE[self.mimeType][1])
		elif self.ext in OTHER_TYPES:
			text = L(*OTHER_TYPES[self.ext])
		elif self.ext:
			text = L("ไฟล์ " + self.ext, self.ext[1:].upper() + " file")
		else:
			text = L("ไฟล์", "File")
		if self.isShortcut:
			text = L("ทางลัดไปยัง", "Shortcut to ") + " " + text
		if self.starred:
			text += L(", ติดดาว", ", starred")
		return text

	def owner(self):
		owners = self.data.get("owners") or []
		if owners:
			return owners[0].get("displayName") or owners[0].get("emailAddress", "")
		return ""

	def location(self):
		"""Text for the location column in search / special views."""
		if self.data.get("ownedByMe") is False:
			return L("ของ ", "owned by ") + self.owner()
		return ""

	def exportFormats(self):
		return NATIVE.get(self.mimeType, ("", "", [], None))[2]

	def readMime(self):
		if self.mimeType in NATIVE:
			return NATIVE[self.mimeType][3]
		if self.ext in TEXT_EXTS:
			return "raw"
		return None


class DriveClient:
	def __init__(self, manager, email):
		self.manager = manager
		self.email = email

	# ------------------------------------------------------------ HTTP

	def _open(self, method, url, params=None, body=None, data=None, headers=None, retry=True):
		"""Send a request. Retries rate limits, server errors and dropped connections
		with exponential backoff, and refreshes the access token once on 401."""
		if params:
			url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
		payload = data
		allHeaders = dict(headers or {})
		if body is not None:
			payload = json.dumps(body).encode("utf-8")
			allHeaders["Content-Type"] = "application/json; charset=UTF-8"
		refreshed = False
		attempt = 0
		while True:
			token = self.manager.accessToken(self.email, forceRefresh=refreshed)
			req = urllib.request.Request(url, data=payload, method=method,
				headers=dict(allHeaders, Authorization="Bearer " + token))
			try:
				return urllib.request.urlopen(req, timeout=60)
			except urllib.error.HTTPError as e:
				if e.code == 308:  # resumable upload: "resume incomplete"
					return e
				if e.code == 401 and not refreshed:
					refreshed = True
					continue
				err = _apiError(e)
				if retry and attempt < MAX_TRIES - 1 and (e.code in RETRY_STATUS or err.code in RETRY_REASONS):
					_backoff(attempt)
					attempt += 1
					continue
				raise err
			except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
				if retry and attempt < MAX_TRIES - 1:
					_backoff(attempt)
					attempt += 1
					continue
				raise AuthError("network", str(getattr(e, "reason", e)))

	def _json(self, method, url, params=None, body=None):
		with self._open(method, url, params, body) as resp:
			raw = resp.read()
		return json.loads(raw) if raw else {}

	def _list(self, params, limit=None):
		items = []
		params = dict(params)
		params.setdefault("fields", LIST_FIELDS)
		params.setdefault("pageSize", 1000 if not limit else min(limit, 1000))
		params.setdefault("supportsAllDrives", "true")
		params.setdefault("includeItemsFromAllDrives", "true")
		while True:
			data = self._json("GET", API + "/files", params)
			items.extend(ApiItem(f) for f in data.get("files", []))
			token = data.get("nextPageToken")
			if not token or (limit and len(items) >= limit):
				break
			params["pageToken"] = token
		return items[:limit] if limit else items

	# ------------------------------------------------------------ listing

	def listFolder(self, folderId, driveId=None):
		params = {"q": "%s in parents and trashed = false" % q(folderId), "orderBy": "folder,name_natural"}
		if driveId:
			params.update(corpora="drive", driveId=driveId)
		return self._list(params)

	def sharedWithMe(self):
		return self._list({"q": "sharedWithMe = true and trashed = false", "orderBy": "sharedWithMeTime desc"})

	def starred(self):
		return self._list({"q": "starred = true and trashed = false", "orderBy": "folder,name_natural"})

	def trash(self):
		return self._list({"q": "trashed = true", "orderBy": "modifiedTime desc"})

	def recent(self, count=50):
		return self._list({
			"q": "trashed = false and mimeType != %s" % q(FOLDER),
			"orderBy": "modifiedTime desc", "pageSize": count,
		}, limit=count)

	def search(self, text, limit=300):
		return self._list({
			"q": "(name contains %s or fullText contains %s) and trashed = false" % (q(text), q(text)),
		}, limit=limit)

	def drives(self):
		items = []
		params = {"pageSize": 100, "fields": "nextPageToken,drives(id,name)"}
		while True:
			data = self._json("GET", API + "/drives", params)
			items.extend(ApiItem(d, isDrive=True) for d in data.get("drives", []))
			token = data.get("nextPageToken")
			if not token:
				return items
			params["pageToken"] = token

	def get(self, fileId):
		return ApiItem(self._json("GET", API + "/files/" + fileId,
			{"fields": FILE_FIELDS, "supportsAllDrives": "true"}))

	def about(self):
		return self._json("GET", API + "/about", {"fields": "user(displayName,emailAddress),storageQuota(limit,usage)"})

	# ------------------------------------------------------------ changes

	def _patch(self, fileId, body=None, params=None):
		p = {"fields": FILE_FIELDS, "supportsAllDrives": "true"}
		p.update(params or {})
		return ApiItem(self._json("PATCH", API + "/files/" + fileId, p, body or {}))

	def rename(self, fileId, name):
		return self._patch(fileId, {"name": name})

	def createFolder(self, parentId, name):
		return ApiItem(self._json("POST", API + "/files", {"fields": FILE_FIELDS, "supportsAllDrives": "true"},
			{"name": name, "mimeType": FOLDER, "parents": [parentId]}))

	def createFile(self, parentId, name, mimeType):
		"""Create an empty Google Doc, Sheet, Slides or Form."""
		return ApiItem(self._json("POST", API + "/files", {"fields": FILE_FIELDS, "supportsAllDrives": "true"},
			{"name": name, "mimeType": mimeType, "parents": [parentId]}))

	def setTrashed(self, fileId, trashed=True):
		return self._patch(fileId, {"trashed": trashed})

	def deleteForever(self, fileId):
		with self._open("DELETE", API + "/files/" + fileId, {"supportsAllDrives": "true"}):
			pass

	def setStarred(self, fileId, starred):
		return self._patch(fileId, {"starred": starred})

	def move(self, fileId, newParent, oldParents):
		return self._patch(fileId, params={"addParents": newParent, "removeParents": ",".join(oldParents)})

	def copy(self, fileId, parentId, name=None):
		body = {"parents": [parentId]}
		if name:
			body["name"] = name
		return ApiItem(self._json("POST", API + "/files/%s/copy" % fileId,
			{"fields": FILE_FIELDS, "supportsAllDrives": "true"}, body))

	# ------------------------------------------------------------ content

	def _stream(self, resp, destPath, job):
		with open(destPath, "wb") as f:
			while True:
				if job is not None and job.cancelled:
					break
				chunk = resp.read(DOWNLOAD_CHUNK)
				if not chunk:
					break
				f.write(chunk)
				if job is not None:
					job.doneBytes += len(chunk)
					job.progress()
		if job is not None and job.cancelled:
			try:
				os.remove(destPath)
			except OSError:
				pass

	def download(self, item, destPath, job=None):
		with self._open("GET", API + "/files/" + item.targetId, {"alt": "media", "supportsAllDrives": "true"}) as resp:
			self._stream(resp, destPath, job)

	def export(self, item, mime, destPath, job=None):
		with self._open("GET", API + "/files/%s/export" % item.targetId, {"mimeType": mime}) as resp:
			self._stream(resp, destPath, job)

	def readText(self, item):
		mode = item.readMime()
		if mode is None:
			raise AuthError("not_readable")
		if mode == "raw":
			if item.size > READ_LIMIT:
				raise AuthError("too_large")
			url, params = API + "/files/" + item.targetId, {"alt": "media", "supportsAllDrives": "true"}
		else:
			url, params = API + "/files/%s/export" % item.targetId, {"mimeType": mode}
		with self._open("GET", url, params) as resp:
			raw = resp.read(READ_LIMIT + 1)
		for enc in ("utf-8-sig", "cp874", "latin-1"):
			try:
				return raw.decode(enc)
			except UnicodeDecodeError:
				continue
		return raw.decode("utf-8", "replace")

	def upload(self, localPath, parentId, job=None, name=None, convertTo=None, ocrLanguage=None):
		"""Resumable upload; works for any size and reports progress.
		convertTo=DOC with an image or PDF asks Google to convert it to a Google Doc (with OCR)."""
		size = os.path.getsize(localPath)
		meta = {"name": name or os.path.basename(localPath), "parents": [parentId]}
		params = {"uploadType": "resumable", "supportsAllDrives": "true", "fields": FILE_FIELDS}
		if convertTo:
			meta["mimeType"] = convertTo
			if ocrLanguage:
				params["ocrLanguage"] = ocrLanguage
		with self._open("POST", UPLOAD + "/files", params,
				body=meta, headers={"X-Upload-Content-Length": str(size)}) as resp:
			session = resp.headers.get("Location")
		if not session:
			raise AuthError("upload_failed")
		if size == 0:
			with self._open("PUT", session, data=b"", headers={"Content-Length": "0"}) as resp:
				return ApiItem(json.loads(resp.read() or b"{}"))
		offset = 0
		failures = 0
		reported = 0
		with open(localPath, "rb") as f:
			while offset < size:
				if job is not None and job.cancelled:
					try:
						self._open("DELETE", session, retry=False).close()
					except AuthError:
						pass
					return None
				f.seek(offset)
				chunk = f.read(CHUNK)
				end = offset + len(chunk) - 1
				try:
					resp = self._open("PUT", session, data=chunk, retry=False, headers={
						"Content-Length": str(len(chunk)),
						"Content-Range": "bytes %d-%d/%d" % (offset, end, size),
					})
				except AuthError as e:
					# Connection dropped or server error: ask Google how much arrived, then continue there
					if e.code not in ("network",) + tuple(str(c) for c in RETRY_STATUS) + RETRY_REASONS:
						raise
					failures += 1
					if failures >= MAX_TRIES:
						raise
					_backoff(failures - 1)
					done, item = self._uploadStatus(session, size)
					if item is not None:
						return item
					offset = done
					continue
				status = getattr(resp, "status", None) or getattr(resp, "code", 200)
				body = resp.read()
				rangeHeader = resp.headers.get("Range", "") if resp.headers else ""
				resp.close()
				if status in (200, 201):
					offset = size
				elif rangeHeader.startswith("bytes="):
					offset = int(rangeHeader.split("-")[-1]) + 1
				else:
					offset = end + 1
				if job is not None:
					job.doneBytes += max(0, offset - reported)
					reported = offset
					job.progress()
				if status in (200, 201):
					return ApiItem(json.loads(body or b"{}"))
		return None

	def _uploadStatus(self, session, size):
		"""Returns (bytes received, None) or (size, ApiItem) if the upload already finished."""
		resp = self._open("PUT", session, data=b"", headers={
			"Content-Length": "0", "Content-Range": "bytes */%d" % size})
		status = getattr(resp, "status", None) or getattr(resp, "code", 200)
		body = resp.read()
		rangeHeader = resp.headers.get("Range", "") if resp.headers else ""
		resp.close()
		if status in (200, 201):
			return size, ApiItem(json.loads(body or b"{}"))
		if rangeHeader.startswith("bytes="):
			return int(rangeHeader.split("-")[-1]) + 1, None
		return 0, None

	def exportBytes(self, item, mime, limit=10 * 1024 * 1024):
		with self._open("GET", API + "/files/%s/export" % item.targetId, {"mimeType": mime}) as resp:
			return resp.read(limit)

	def mediaBytes(self, item, limit=READ_LIMIT):
		with self._open("GET", API + "/files/" + item.targetId, {"alt": "media", "supportsAllDrives": "true"}) as resp:
			return resp.read(limit + 1)

	# ------------------------------------------------------------ OCR

	def ocrCopy(self, item, ocrLanguage=None, name=None, parentId=None):
		"""Copy an image or PDF as a Google Doc; Google runs OCR during the conversion."""
		body = {"mimeType": DOC, "name": name or (os.path.splitext(item.name)[0] + " (OCR)")}
		if parentId:
			body["parents"] = [parentId]
		params = {"fields": FILE_FIELDS, "supportsAllDrives": "true"}
		if ocrLanguage:
			params["ocrLanguage"] = ocrLanguage
		return ApiItem(self._json("POST", API + "/files/%s/copy" % item.targetId, params, body))

	# ------------------------------------------------------------ comments

	def comments(self, fileId):
		items = []
		params = {
			"fields": "nextPageToken,comments(id,content,createdTime,modifiedTime,resolved,deleted,"
				"author(displayName,me),quotedFileContent(value),"
				"replies(id,content,createdTime,action,deleted,author(displayName,me)))",
			"pageSize": 100, "includeDeleted": "false",
		}
		while True:
			data = self._json("GET", API + "/files/%s/comments" % fileId, params)
			items.extend(c for c in data.get("comments", []) if not c.get("deleted"))
			token = data.get("nextPageToken")
			if not token:
				return items
			params["pageToken"] = token

	def addComment(self, fileId, content):
		return self._json("POST", API + "/files/%s/comments" % fileId, {"fields": "id"}, {"content": content})

	def reply(self, fileId, commentId, content="", action=None):
		body = {"content": content}
		if action:
			body["action"] = action  # "resolve" or "reopen"
		return self._json("POST", API + "/files/%s/comments/%s/replies" % (fileId, commentId), {"fields": "id"}, body)

	# ------------------------------------------------------------ revisions

	def revisions(self, fileId):
		data = self._json("GET", API + "/files/%s/revisions" % fileId, {
			"fields": "revisions(id,modifiedTime,size,keepForever,originalFilename,lastModifyingUser(displayName),exportLinks)",
			"pageSize": 200,
		})
		revs = data.get("revisions", [])
		revs.reverse()  # newest first
		return revs

	def downloadRevision(self, item, revision, destPath, job=None):
		links = revision.get("exportLinks") or {}
		if item.isGoogleNative:
			formats = item.exportFormats()
			mime = formats[0][1] if formats else None
			url = links.get(mime) if mime else None
			if not url:
				raise AuthError("not_readable")
			resp = self._open("GET", url)
		else:
			resp = self._open("GET", API + "/files/%s/revisions/%s" % (item.targetId, revision["id"]), {"alt": "media"})
		with resp:
			self._stream(resp, destPath, job)

	# ------------------------------------------------------------ sharing

	def permissions(self, fileId):
		data = self._json("GET", API + "/files/%s/permissions" % fileId, {
			"fields": "permissions(id,type,role,emailAddress,displayName,domain,allowFileDiscovery,deleted)",
			"supportsAllDrives": "true",
		})
		return [p for p in data.get("permissions", []) if not p.get("deleted")]

	def share(self, fileId, email, role, notify=True, message=""):
		params = {"supportsAllDrives": "true", "sendNotificationEmail": "true" if notify else "false",
			"fields": "id,type,role,emailAddress,displayName"}
		if notify and message:
			params["emailMessage"] = message
		return self._json("POST", API + "/files/%s/permissions" % fileId, params,
			{"type": "user", "role": role, "emailAddress": email})

	def updatePermission(self, fileId, permId, role):
		return self._json("PATCH", API + "/files/%s/permissions/%s" % (fileId, permId),
			{"supportsAllDrives": "true"}, {"role": role})

	def removePermission(self, fileId, permId):
		with self._open("DELETE", API + "/files/%s/permissions/%s" % (fileId, permId), {"supportsAllDrives": "true"}):
			pass

	def setLinkSharing(self, fileId, role):
		"""role None = restricted; otherwise anyone with the link gets that role."""
		current = [p for p in self.permissions(fileId) if p.get("type") == "anyone"]
		if role is None:
			for p in current:
				self.removePermission(fileId, p["id"])
			return
		if current:
			self.updatePermission(fileId, current[0]["id"], role)
		else:
			self._json("POST", API + "/files/%s/permissions" % fileId, {"supportsAllDrives": "true"},
				{"type": "anyone", "role": role, "allowFileDiscovery": False})


def _apiError(e):
	try:
		info = json.loads(e.read() or b"{}")
	except ValueError:
		info = {}
	err = info.get("error")
	if isinstance(err, dict):
		reason = ""
		errors = err.get("errors") or []
		if errors:
			reason = errors[0].get("reason", "")
		return AuthError(reason or str(err.get("status") or e.code), err.get("message", ""))
	if isinstance(err, str):
		return AuthError(err, info.get("error_description", ""))
	return AuthError(str(e.code))


class ApiSection:
	def __init__(self, key, labelTh, labelEn):
		self.key = key
		self.labelTh = labelTh
		self.labelEn = labelEn
		self.path = None

	@property
	def label(self):
		return L(self.labelTh, self.labelEn)


class ApiAccount:
	"""An account signed in through DriveAssist. Duck-types backend_local.Layout."""

	isApi = True
	manual = False

	def __init__(self, manager, email):
		self.manager = manager
		self.email = email
		self.root = email
		self.showName = False
		self.client = DriveClient(manager, email)
		self.sections = [
			ApiSection("my", "ไดรฟ์ของฉัน", "My Drive"),
			ApiSection("sharedWithMe", "แชร์กับฉัน", "Shared with me"),
			ApiSection("recent", "ล่าสุด", "Recent"),
			ApiSection("starred", "ติดดาว", "Starred"),
			ApiSection("shared", "ไดรฟ์ที่แชร์", "Shared drives"),
			ApiSection("trash", "ถังขยะ", "Trash"),
		]

	@property
	def key(self):
		return "api:" + self.email.lower()

	@property
	def name(self):
		return self.email + L(" (ออนไลน์)", " (online)")

	def describe(self):
		acc = self.manager.account(self.email) or {}
		status = L("พร้อมใช้งาน", "ready") if acc.get("status", "ok") == "ok" else L("ต้อง Login ใหม่", "needs sign-in")
		return "%s - %s" % (self.name, status)

	def section(self, key):
		for s in self.sections:
			if s.key == key:
				return s
		return None

	def sectionFor(self, path):
		return None

	def contains(self, path):
		return False

	def crumbs(self, path, withName=None):
		return path


def apiAccounts(manager):
	if manager is None:
		return []
	return [ApiAccount(manager, a["email"]) for a in manager.accounts()]
