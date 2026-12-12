# DriveAssist - type filters, favourites and undo
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import threading

import wx

from . import feedback
from . import state
from .lang import L

DOC = "application/vnd.google-apps.document"
SHEET = "application/vnd.google-apps.spreadsheet"
SLIDES = "application/vnd.google-apps.presentation"

# key -> (Thai, English, Google mime types, extensions); "folders" and "all" are special
FILTERS = [
	("all", "ทั้งหมด", "Everything", (), ()),
	("folders", "โฟลเดอร์", "Folders", (), ()),
	("docs", "เอกสาร (Google เอกสาร, Word, ข้อความ)", "Documents (Google Docs, Word, text)",
		(DOC,), (".gdoc", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md")),
	("sheets", "สเปรดชีต (Google ชีต, Excel, CSV)", "Spreadsheets (Google Sheets, Excel, CSV)",
		(SHEET,), (".gsheet", ".xls", ".xlsx", ".ods", ".csv")),
	("slides", "งานนำเสนอ (Google สไลด์, PowerPoint)", "Presentations (Google Slides, PowerPoint)",
		(SLIDES,), (".gslides", ".ppt", ".pptx", ".odp")),
	("pdf", "PDF", "PDF", ("application/pdf",), (".pdf",)),
	("images", "รูปภาพ", "Images", (), (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic")),
	("audio", "ไฟล์เสียง", "Audio", (), (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma")),
	("video", "วิดีโอ", "Video", (), (".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm")),
	("braille", "อักษรเบรลล์ (BRF, PEF)", "Braille (BRF, PEF)", (), (".brf", ".pef", ".brl")),
]


def filterLabel(key):
	for k, th, en, _m, _e in FILTERS:
		if k == key:
			return L(th, en)
	return key


def matches(item, key):
	if key == "all":
		return True
	if key == "folders":
		return item.isDir
	if item.isDir:
		return False
	for k, _th, _en, mimes, exts in FILTERS:
		if k == key:
			mime = getattr(item, "mimeType", "") or ""
			if mime in mimes:
				return True
			prefix = {"images": "image/", "audio": "audio/", "video": "video/"}.get(k)
			if prefix and mime.startswith(prefix):
				return True
			return item.ext in exts
	return True


# ------------------------------------------------------------ favourites

def favorites():
	data = state.get("favorites", [])
	return list(data) if isinstance(data, list) else []


def _sameFavorite(a, b):
	return a.get("account") == b.get("account") and a.get("path") == b.get("path") and a.get("id") == b.get("id")


def toggleFavorite(entry):
	"""Add the folder, or remove it if it is already a favourite. Returns True when added."""
	items = favorites()
	for i, fav in enumerate(items):
		if _sameFavorite(fav, entry):
			del items[i]
			state.set("favorites", items)
			return False
	items.append(entry)
	state.set("favorites", items)
	return True


def isFavorite(entry):
	return any(_sameFavorite(f, entry) for f in favorites())


# ------------------------------------------------------------ undo

class UndoStack:
	MAX = 20

	def __init__(self):
		self._items = []

	def push(self, description, action, background=False):
		"""action() reverses the change. background=True runs it in a thread (network calls)."""
		self._items.append((description, action, background))
		del self._items[:-self.MAX]

	def clear(self):
		self._items.clear()

	def __len__(self):
		return len(self._items)

	def undo(self, onDone=None):
		if not self._items:
			feedback.say(L("ไม่มีอะไรให้เลิกทำ", "Nothing to undo"))
			return
		description, action, background = self._items.pop()

		def finish(err):
			if err is not None:
				feedback.error(L("เลิกทำไม่สำเร็จ: ", "Undo failed: ") + (getattr(err, "message", "") or str(err)))
			else:
				feedback.notify(L("เลิกทำแล้ว: ", "Undone: ") + description, "success")
			if onDone:
				onDone()

		if not background:
			try:
				action()
				finish(None)
			except Exception as e:
				finish(e)
			return
		feedback.play("start")

		def worker():
			try:
				action()
				err = None
			except Exception as e:
				err = e
			wx.CallAfter(finish, err)

		threading.Thread(target=worker, daemon=True).start()
