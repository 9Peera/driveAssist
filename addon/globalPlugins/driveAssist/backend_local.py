# DriveAssist - backend for Google Drive for desktop (no OAuth needed)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Works with the virtual drive (usually G:) or the mirrored folder created by
Google Drive for desktop. All access goes through the normal file system, so no
Google sign-in or API verification is required."""

import ctypes
import heapq
import json
import os
import re
import string
import time
import urllib.parse

from .lang import L, conf

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4

# Folder names Google Drive for desktop uses at the top level (English and Thai UI)
MY_DRIVE_NAMES = ("my drive", "ไดรฟ์ของฉัน")
SHARED_DRIVES_NAMES = ("shared drives", "ไดรฟ์ที่แชร์", "ไดรฟ์ที่แชร์ร่วมกัน")
OTHER_COMPUTERS_NAMES = ("other computers", "คอมพิวเตอร์เครื่องอื่น", "คอมพิวเตอร์เครื่องอื่นๆ")

# Google native file shortcuts -> (Thai type, English type, URL template)
GOOGLE_TYPES = {
	".gdoc": ("Google เอกสาร", "Google Doc", "https://docs.google.com/document/d/{id}/edit"),
	".gsheet": ("Google ชีต", "Google Sheet", "https://docs.google.com/spreadsheets/d/{id}/edit"),
	".gslides": ("Google สไลด์", "Google Slides", "https://docs.google.com/presentation/d/{id}/edit"),
	".gform": ("Google ฟอร์ม", "Google Form", "https://docs.google.com/forms/d/{id}/edit"),
	".gdraw": ("Google ภาพวาด", "Google Drawing", "https://docs.google.com/drawings/d/{id}/edit"),
	".gsite": ("Google Sites", "Google Site", None),
	".gmap": ("Google My Maps", "Google My Map", None),
	".gscript": ("Apps Script", "Apps Script", "https://script.google.com/d/{id}/edit"),
	".gjam": ("Jamboard", "Jamboard", None),
}

OTHER_TYPES = {
	".pdf": ("PDF", "PDF"),
	".doc": ("เอกสาร Word", "Word document"),
	".docx": ("เอกสาร Word", "Word document"),
	".xls": ("สเปรดชีต Excel", "Excel spreadsheet"),
	".xlsx": ("สเปรดชีต Excel", "Excel spreadsheet"),
	".csv": ("ไฟล์ CSV", "CSV file"),
	".ppt": ("งานนำเสนอ PowerPoint", "PowerPoint presentation"),
	".pptx": ("งานนำเสนอ PowerPoint", "PowerPoint presentation"),
	".txt": ("ไฟล์ข้อความ", "Text file"),
	".rtf": ("ไฟล์ RTF", "RTF file"),
	".epub": ("หนังสือ EPUB", "EPUB book"),
	".brf": ("ไฟล์อักษรเบรลล์", "Braille file"),
	".jpg": ("รูปภาพ", "Image"), ".jpeg": ("รูปภาพ", "Image"), ".png": ("รูปภาพ", "Image"),
	".gif": ("รูปภาพ", "Image"), ".bmp": ("รูปภาพ", "Image"), ".webp": ("รูปภาพ", "Image"),
	".mp3": ("ไฟล์เสียง", "Audio"), ".wav": ("ไฟล์เสียง", "Audio"), ".m4a": ("ไฟล์เสียง", "Audio"),
	".ogg": ("ไฟล์เสียง", "Audio"), ".flac": ("ไฟล์เสียง", "Audio"),
	".mp4": ("วิดีโอ", "Video"), ".mkv": ("วิดีโอ", "Video"), ".mov": ("วิดีโอ", "Video"),
	".avi": ("วิดีโอ", "Video"),
	".zip": ("ไฟล์บีบอัด", "Compressed file"), ".rar": ("ไฟล์บีบอัด", "Compressed file"),
	".7z": ("ไฟล์บีบอัด", "Compressed file"),
	".exe": ("โปรแกรม", "Program"), ".msi": ("ตัวติดตั้งโปรแกรม", "Installer"),
	".nvda-addon": ("ส่วนเสริม NVDA", "NVDA add-on"),
}


class Item:
	__slots__ = ("name", "path", "isDir", "size", "mtime", "ctime")

	def __init__(self, name, path, isDir, size=0, mtime=0.0, ctime=0.0):
		self.name = name
		self.path = path
		self.isDir = isDir
		self.size = size
		self.mtime = mtime
		self.ctime = ctime

	@property
	def ext(self):
		return os.path.splitext(self.name)[1].lower()

	@property
	def isGoogleNative(self):
		return not self.isDir and self.ext in GOOGLE_TYPES

	def kind(self):
		if self.isDir:
			return L("โฟลเดอร์", "Folder")
		ext = self.ext
		if ext in GOOGLE_TYPES:
			th, en, _url = GOOGLE_TYPES[ext]
			return L(th, en)
		if ext in OTHER_TYPES:
			return L(*OTHER_TYPES[ext])
		if ext:
			return L("ไฟล์ " + ext, ext[1:].upper() + " file")
		return L("ไฟล์", "File")

	def displayName(self):
		"""Hide the technical .gdoc/.gsheet extension of Google native files."""
		if self.isGoogleNative:
			return os.path.splitext(self.name)[0]
		return self.name


class Section:
	def __init__(self, key, path, labelTh, labelEn):
		self.key = key
		self.path = path
		self.labelTh = labelTh
		self.labelEn = labelEn

	@property
	def label(self):
		return L(self.labelTh, self.labelEn)


class Layout:
	"""One Google Drive for desktop account (a drive letter or a mirrored folder)."""

	def __init__(self, root, sections, email="", manual=False):
		self.root = root
		self.sections = sections  # list of Section
		self.email = email
		self.manual = manual  # added by hand in the settings
		self.showName = False  # True when several accounts exist

	@property
	def key(self):
		return rootKey(self.root)

	@property
	def name(self):
		"""Friendly name: user-given name > e-mail > drive letter or folder name."""
		custom = accountNames().get(self.key)
		if custom:
			return custom
		if self.email:
			return self.email
		drive, rest = os.path.splitdrive(self.root)
		if rest.strip("\\/") == "":
			return L("Google Drive ไดรฟ์ %s", "Google Drive drive %s") % drive.rstrip(":")
		return os.path.basename(self.root.rstrip("\\/"))

	def describe(self):
		"""Long description for the settings list."""
		text = "%s - %s" % (self.name, self.root)
		if self.email and self.email != self.name:
			text += " (%s)" % self.email
		if self.manual:
			text += L(" [เพิ่มเอง]", " [added manually]")
		return text

	def contains(self, path):
		return self.sectionFor(path) is not None

	def section(self, key):
		for s in self.sections:
			if s.key == key:
				return s
		return None

	def sectionFor(self, path):
		"""Return the section that contains path (longest match)."""
		best = None
		np = os.path.normcase(os.path.abspath(path))
		for s in self.sections:
			sp = os.path.normcase(os.path.abspath(s.path))
			if np == sp or np.startswith(sp.rstrip("\\/") + os.sep):
				if best is None or len(sp) > len(os.path.normcase(best.path)):
					best = s
		return best

	def crumbs(self, path, withName=None):
		"""Spoken breadcrumb such as 'Work account > My Drive > Work > 2026'."""
		s = self.sectionFor(path)
		if not s:
			return path
		rel = os.path.relpath(path, s.path)
		parts = []
		if self.showName if withName is None else withName:
			parts.append(self.name)
		parts.append(s.label)
		if rel not in (".", ""):
			parts.extend(p for p in rel.split(os.sep) if p)
		return " > ".join(parts)


class Accounts:
	"""All detected accounts."""

	def __init__(self, layouts):
		self.layouts = layouts
		multi = len(layouts) > 1
		for lay in layouts:
			lay.showName = multi

	def extend(self, more):
		"""Add online accounts after the Drive for desktop ones."""
		self.layouts = self.layouts + list(more)
		multi = len(self.layouts) > 1
		for lay in self.layouts:
			lay.showName = multi
		return self

	def __len__(self):
		return len(self.layouts)

	def __iter__(self):
		return iter(self.layouts)

	def byKey(self, key):
		for lay in self.layouts:
			if lay.key == key:
				return lay
		return None

	def forPath(self, path):
		best = None
		bestLen = -1
		for lay in self.layouts:
			s = lay.sectionFor(path)
			if s and len(s.path) > bestLen:
				best, bestLen = lay, len(s.path)
		return best

	def preferred(self):
		"""The account used last, else the first one."""
		from . import state
		last = state.get("lastAccount", "")
		return self.byKey(last) or (self.layouts[0] if self.layouts else None)

	def crumbs(self, path):
		lay = self.forPath(path)
		return lay.crumbs(path) if lay else path


# ---------------------------------------------------------------- config helpers

def rootKey(root):
	return os.path.normcase(os.path.abspath(root)).rstrip("\\/")


def accountNames():
	try:
		data = json.loads(conf()["accountNames"] or "{}")
		return data if isinstance(data, dict) else {}
	except Exception:
		return {}


def setAccountName(root, name):
	data = accountNames()
	name = name.strip()
	if name:
		data[rootKey(root)] = name
	else:
		data.pop(rootKey(root), None)
	conf()["accountNames"] = json.dumps(data, ensure_ascii=False)


def extraRoots():
	roots = []
	try:
		roots = [r.strip() for r in conf()["extraRoots"].split("|") if r.strip()]
		old = conf()["driveRoot"].strip()
		if old and old not in roots:
			roots.append(old)
	except Exception:
		pass
	return roots


def setExtraRoots(roots):
	conf()["extraRoots"] = "|".join(roots)
	conf()["driveRoot"] = ""


def rememberAccount(layout):
	from . import state
	state.set("lastAccount", layout.key)


# ---------------------------------------------------------------- detection

def _volumeLabel(root):
	label = ctypes.create_unicode_buffer(261)
	fsName = ctypes.create_unicode_buffer(261)
	ok = ctypes.windll.kernel32.GetVolumeInformationW(
		ctypes.c_wchar_p(root), label, 261, None, None, None, fsName, 261
	)
	return label.value if ok else ""


def _candidateDrives():
	"""Fixed or remote drives only, so we never touch floppy/CD drives."""
	kernel32 = ctypes.windll.kernel32
	oldMode = kernel32.SetErrorMode(0x0001 | 0x8000)  # SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX
	try:
		mask = kernel32.GetLogicalDrives()
		for i, letter in enumerate(string.ascii_uppercase):
			if not mask & (1 << i):
				continue
			root = letter + ":\\"
			if kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) in (3, 4):  # FIXED, REMOTE
				yield root
	finally:
		kernel32.SetErrorMode(oldMode)


def _findChild(root, names):
	try:
		with os.scandir(root) as it:
			for entry in it:
				if entry.is_dir() and entry.name.lower() in names:
					return entry.path
	except OSError:
		pass
	return None


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def _emailFromText(text):
	m = EMAIL_RE.search(text or "")
	return m.group(0) if m else ""


_emailCache = {}


def _emailFromGoogleFiles(layout, maxEntries=3000):
	"""Google native shortcut files (.gdoc, .gsheet...) record the owner account's e-mail."""
	key = layout.key
	if key in _emailCache:
		return _emailCache[key]
	email = ""
	for section in layout.sections:
		if section.key != "my":
			continue
		for entry in walk(section.path, lambda: False, maxEntries=maxEntries):
			if os.path.splitext(entry.name)[1].lower() not in GOOGLE_TYPES:
				continue
			try:
				with open(entry.path, "r", encoding="utf-8") as f:
					email = json.load(f).get("email", "") or ""
			except (OSError, ValueError, AttributeError):
				email = ""
			if email:
				break
	_emailCache[key] = email
	return email


def _layoutFromRoot(root, manual=False, email=""):
	sections = []
	my = _findChild(root, MY_DRIVE_NAMES)
	if my:
		sections.append(Section("my", my, "ไดรฟ์ของฉัน", "My Drive"))
	shared = _findChild(root, SHARED_DRIVES_NAMES)
	if shared:
		sections.append(Section("shared", shared, "ไดรฟ์ที่แชร์", "Shared drives"))
	computers = _findChild(root, OTHER_COMPUTERS_NAMES)
	if computers:
		sections.append(Section("computers", computers, "คอมพิวเตอร์เครื่องอื่น", "Other computers"))
	if not sections:
		# The folder is itself My Drive (mirror mode or a custom folder)
		sections.append(Section("my", root, "ไดรฟ์ของฉัน", "My Drive"))
	return Layout(root, sections, email=email, manual=manual)


def _registryMountPoints():
	"""Best effort: per-account mount points saved by Drive for desktop in the registry."""
	points = []
	try:
		import winreg
		with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Google\DriveFS") as k:
			i = 0
			while True:
				try:
					name, value, _t = winreg.EnumValue(k, i)
				except OSError:
					break
				i += 1
				if not isinstance(value, str) or "mount_point" not in value:
					continue
				try:
					data = json.loads(value)
				except ValueError:
					continue
				for found in _findMountPoints(data):
					points.append(found)
	except Exception:
		pass
	return points


def _findMountPoints(data):
	if isinstance(data, dict):
		for k, v in data.items():
			if "mount_point" in str(k).lower() and isinstance(v, str) and v:
				yield v if len(v) > 1 else v + ":\\"
			else:
				yield from _findMountPoints(v)
	elif isinstance(data, list):
		for v in data:
			yield from _findMountPoints(v)


def _mirrorFolders():
	"""Mirror-mode folders such as '~/My Drive' or '~/My Drive (name@gmail.com)'."""
	home = os.path.expanduser("~")
	found = []
	try:
		for entry in os.scandir(home):
			if not entry.is_dir():
				continue
			low = entry.name.lower()
			if low.startswith(("my drive", "ไดรฟ์ของฉัน")):
				found.append((entry.path, _emailFromText(entry.name)))
	except OSError:
		pass
	return found


def detectAccounts(withEmail=True):
	"""Return Accounts with every Google Drive for desktop account found (may be empty)."""
	layouts = []
	seen = set()

	def add(root, manual=False, email=""):
		if not root or not os.path.isdir(root):
			return
		k = rootKey(root)
		if k in seen:
			return
		seen.add(k)
		email = email or _emailFromText(os.path.basename(root.rstrip("\\/")))
		layouts.append(_layoutFromRoot(root, manual=manual, email=email))

	try:
		auto = conf()["autoDetect"]
	except Exception:
		auto = True
	if auto:
		# 1. Virtual drives (stream mode): one drive letter per account
		for root in _candidateDrives():
			try:
				label = _volumeLabel(root)
			except Exception:
				label = ""
			if "google drive" in label.lower() or _findChild(root, MY_DRIVE_NAMES):
				add(root, email=_emailFromText(label))
		# 2. Mount points recorded by Drive for desktop (custom drive letters or folders)
		for p in _registryMountPoints():
			if _findChild(p, MY_DRIVE_NAMES) or _findChild(p, SHARED_DRIVES_NAMES):
				add(p)
		# 3. Mirror-mode folders in the user profile
		for p, email in _mirrorFolders():
			add(p, email=email)
	# 4. Folders the user added by hand
	for p in extraRoots():
		add(p, manual=True)

	if withEmail:
		for lay in layouts:
			if not lay.email:
				if lay.key in _emailCache:
					lay.email = _emailCache[lay.key]
				elif withEmail == "wait":
					lay.email = _emailFromGoogleFiles(lay)
				else:
					_scanEmailLater(lay)
	return Accounts(layouts)


_scanning = set()


def _scanEmailLater(layout):
	"""Look for the account e-mail in a background thread; it is used from the next command on."""
	import threading
	if layout.key in _scanning:
		return
	_scanning.add(layout.key)

	def work():
		try:
			_emailFromGoogleFiles(layout)
		finally:
			_scanning.discard(layout.key)

	threading.Thread(target=work, name="DriveAssistEmailScan", daemon=True).start()


def detect():
	"""Compatibility helper: the preferred account, or None."""
	return detectAccounts().preferred()


# ---------------------------------------------------------------- listing

def _isHidden(entry):
	if entry.name.startswith(".") or entry.name.lower() in ("desktop.ini", "thumbs.db"):
		return True
	try:
		attrs = entry.stat(follow_symlinks=False).st_file_attributes
		return bool(attrs & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM))
	except (OSError, AttributeError):
		return False


def _itemFromEntry(entry):
	try:
		isDir = entry.is_dir()
		st = entry.stat()
		return Item(entry.name, entry.path, isDir, 0 if isDir else st.st_size, st.st_mtime, st.st_ctime)
	except OSError:
		return Item(entry.name, entry.path, False)


def listDir(path):
	items = []
	with os.scandir(path) as it:
		for entry in it:
			if _isHidden(entry):
				continue
			items.append(_itemFromEntry(entry))
	return items


def itemFromPath(path):
	st = os.stat(path)
	isDir = os.path.isdir(path)
	return Item(os.path.basename(path.rstrip("\\/")) or path, path, isDir,
		0 if isDir else st.st_size, st.st_mtime, st.st_ctime)


def sortItems(items, key="name", reverse=False):
	if key == "date":
		k = lambda i: i.mtime
	elif key == "size":
		k = lambda i: i.size
	elif key == "type":
		k = lambda i: (i.kind().lower(), i.name.lower())
	else:
		k = lambda i: i.displayName().lower()
	folders = sorted((i for i in items if i.isDir), key=k, reverse=reverse)
	files = sorted((i for i in items if not i.isDir), key=k, reverse=reverse)
	return folders + files


def walk(root, cancelled, maxEntries=50000):
	"""Yield entries under root without following hidden folders."""
	stack = [root]
	count = 0
	while stack:
		if cancelled():
			return
		current = stack.pop()
		try:
			with os.scandir(current) as it:
				entries = list(it)
		except OSError:
			continue
		for entry in entries:
			if _isHidden(entry):
				continue
			count += 1
			if count > maxEntries:
				return
			yield entry
			try:
				if entry.is_dir(follow_symlinks=False):
					stack.append(entry.path)
			except OSError:
				pass


def search(roots, query, cancelled, limit=500):
	q = query.casefold().strip()
	results = []
	for root in roots:
		for entry in walk(root, cancelled):
			if q in entry.name.casefold():
				results.append(_itemFromEntry(entry))
				if len(results) >= limit:
					return results
	return results


def recent(roots, cancelled, count=50):
	heap = []
	for root in roots:
		for entry in walk(root, cancelled):
			try:
				if entry.is_dir():
					continue
				mtime = entry.stat().st_mtime
			except OSError:
				continue
			if len(heap) < count:
				heapq.heappush(heap, (mtime, entry.path, entry))
			elif mtime > heap[0][0]:
				heapq.heapreplace(heap, (mtime, entry.path, entry))
	items = [_itemFromEntry(e) for _m, _p, e in heap]
	items.sort(key=lambda i: i.mtime, reverse=True)
	return items


# ---------------------------------------------------------------- helpers

def googleLink(item):
	"""Web link for Google native shortcut files (.gdoc, .gsheet...), else None."""
	if not item.isGoogleNative:
		return None
	template = GOOGLE_TYPES[item.ext][2]
	try:
		with open(item.path, "r", encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		return None
	url = data.get("url")
	if url:
		return url
	docId = data.get("doc_id")
	if docId and template:
		link = template.format(id=docId)
		resourceKey = data.get("resource_key")
		if resourceKey:
			link += "?resourcekey=" + urllib.parse.quote(resourceKey)
		return link
	return None


def withAccount(url, email):
	"""Ask Google to open the link with a specific signed-in account."""
	if not email:
		return url
	sep = "&" if "?" in url else "?"
	return url + sep + "authuser=" + urllib.parse.quote(email)


def webSearchLink(item, email=""):
	return withAccount("https://drive.google.com/drive/search?q=" + urllib.parse.quote(item.displayName()), email)


def formatSize(size):
	units = [("ไบต์", "bytes"), ("KB", "KB"), ("MB", "MB"), ("GB", "GB"), ("TB", "TB")]
	value = float(size)
	idx = 0
	while value >= 1024 and idx < len(units) - 1:
		value /= 1024
		idx += 1
	unit = L(*units[idx])
	if idx == 0:
		return "%d %s" % (size, unit)
	return "%.1f %s" % (value, unit)


def formatDate(ts):
	if not ts:
		return ""
	t = time.localtime(ts)
	year = t.tm_year
	try:
		useBE = conf()["buddhistYear"]
	except Exception:
		useBE = True
	if L(True, False) and useBE:
		year += 543
	return "%02d/%02d/%d %02d:%02d" % (t.tm_mday, t.tm_mon, year, t.tm_hour, t.tm_min)


def uniquePath(destDir, name):
	"""Return a path in destDir that does not exist yet: 'name (2).ext' style."""
	candidate = os.path.join(destDir, name)
	if not os.path.exists(candidate):
		return candidate
	base, ext = os.path.splitext(name)
	n = 2
	while True:
		candidate = os.path.join(destDir, "%s (%d)%s" % (base, n, ext))
		if not os.path.exists(candidate):
			return candidate
		n += 1


INVALID_CHARS = '<>:"/\\|?*'


def isValidName(name):
	name = name.strip()
	if not name or name in (".", ".."):
		return False
	return not any(c in INVALID_CHARS for c in name)


def downloadsFolder():
	try:
		import shlobj
		return shlobj.SHGetKnownFolderPath(shlobj.FolderId.DOWNLOADS)
	except Exception:
		pass
	return os.path.join(os.path.expanduser("~"), "Downloads")
