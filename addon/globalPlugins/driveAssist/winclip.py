# DriveAssist - share files with the Windows clipboard (File Explorer copy / paste)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Ctrl+C in Drive Commander puts real files on the Windows clipboard, so Ctrl+V works in
File Explorer, on the desktop or in e-mail. Ctrl+V in Drive Commander accepts files
copied in File Explorer.

Important: this uses the plain Win32 clipboard with the data rendered at once
(CF_HDROP in global memory), NOT the OLE clipboard. With the OLE clipboard the data
stays inside NVDA, so File Explorer calls back into NVDA when pasting while NVDA may
be waiting on File Explorer for accessibility information: both freeze. All clipboard
access also runs on a background thread so NVDA's main thread never waits for it."""

import ctypes
import struct
import threading
import time
from ctypes import wintypes

import wx

CF_HDROP = 15
GMEM_MOVEABLE = 0x0002
DROPEFFECT_COPY = 1
DROPEFFECT_MOVE = 2
DROPEFFECT_LINK = 4
_DROPFILES_SIZE = 20  # DWORD pFiles; POINT pt; BOOL fNC; BOOL fWide
_EFFECT_FORMAT = "Preferred DropEffect"

_lock = threading.Lock()
_api = None


def _win():
	"""ctypes declarations with full 64-bit handle types (default int would truncate them)."""
	global _api
	if _api is not None:
		return _api
	user32 = ctypes.WinDLL("user32", use_last_error=True)
	kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
	shell32 = ctypes.WinDLL("shell32")
	HGLOBAL = ctypes.c_void_p
	user32.OpenClipboard.argtypes = [wintypes.HWND]
	user32.OpenClipboard.restype = wintypes.BOOL
	user32.CloseClipboard.argtypes = []
	user32.CloseClipboard.restype = wintypes.BOOL
	user32.EmptyClipboard.argtypes = []
	user32.EmptyClipboard.restype = wintypes.BOOL
	user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
	user32.SetClipboardData.restype = ctypes.c_void_p
	user32.GetClipboardData.argtypes = [wintypes.UINT]
	user32.GetClipboardData.restype = ctypes.c_void_p
	user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
	user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
	user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
	user32.RegisterClipboardFormatW.restype = wintypes.UINT
	user32.GetClipboardSequenceNumber.argtypes = []
	user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
	kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
	kernel32.GlobalAlloc.restype = HGLOBAL
	kernel32.GlobalLock.argtypes = [HGLOBAL]
	kernel32.GlobalLock.restype = ctypes.c_void_p
	kernel32.GlobalUnlock.argtypes = [HGLOBAL]
	kernel32.GlobalUnlock.restype = wintypes.BOOL
	kernel32.GlobalFree.argtypes = [HGLOBAL]
	kernel32.GlobalFree.restype = HGLOBAL
	kernel32.GlobalSize.argtypes = [HGLOBAL]
	kernel32.GlobalSize.restype = ctypes.c_size_t
	shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
	shell32.DragQueryFileW.restype = wintypes.UINT
	_api = (user32, kernel32, shell32)
	return _api


def sequence():
	"""Changes every time any program writes to the clipboard."""
	try:
		return _win()[0].GetClipboardSequenceNumber()
	except Exception:
		return 0


def _open(user32, tries=20):
	# Another program may hold the clipboard for a moment
	for _i in range(tries):
		if user32.OpenClipboard(None):
			return True
		time.sleep(0.05)
	return False


def _globalFromBytes(kernel32, data):
	handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
	if not handle:
		return None
	ptr = kernel32.GlobalLock(handle)
	if not ptr:
		kernel32.GlobalFree(handle)
		return None
	ctypes.memmove(ptr, data, len(data))
	kernel32.GlobalUnlock(handle)
	return handle


def dropFilesBytes(paths):
	"""DROPFILES header followed by double-null-terminated UTF-16 paths."""
	header = struct.pack("<IiiII", _DROPFILES_SIZE, 0, 0, 0, 1)
	body = ("\0".join(paths) + "\0\0").encode("utf-16-le")
	return header + body


def setFiles(paths, cut=False):
	"""Put files on the clipboard (call from a background thread). Returns the sequence number or None."""
	paths = [p for p in paths if p]
	if not paths:
		return None
	user32, kernel32, _shell32 = _win()
	with _lock:
		if not _open(user32):
			return None
		try:
			user32.EmptyClipboard()
			hdrop = _globalFromBytes(kernel32, dropFilesBytes(paths))
			if not hdrop or not user32.SetClipboardData(CF_HDROP, hdrop):
				if hdrop:
					kernel32.GlobalFree(hdrop)
				return None
			effect = DROPEFFECT_MOVE if cut else (DROPEFFECT_COPY | DROPEFFECT_LINK)
			fmt = user32.RegisterClipboardFormatW(_EFFECT_FORMAT)
			heffect = _globalFromBytes(kernel32, struct.pack("<I", effect))
			if heffect and not user32.SetClipboardData(fmt, heffect):
				kernel32.GlobalFree(heffect)
		finally:
			user32.CloseClipboard()
		return user32.GetClipboardSequenceNumber()


def getFiles():
	"""(paths, cut) of files on the clipboard, or ([], False). Call from a background thread."""
	user32, kernel32, shell32 = _win()
	if not user32.IsClipboardFormatAvailable(CF_HDROP):
		return [], False
	with _lock:
		if not _open(user32):
			return [], False
		try:
			hdrop = user32.GetClipboardData(CF_HDROP)
			if not hdrop:
				return [], False
			count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
			paths = []
			for i in range(count):
				length = shell32.DragQueryFileW(hdrop, i, None, 0)
				buf = ctypes.create_unicode_buffer(length + 1)
				shell32.DragQueryFileW(hdrop, i, buf, length + 1)
				paths.append(buf.value)
			cut = False
			fmt = user32.RegisterClipboardFormatW(_EFFECT_FORMAT)
			if user32.IsClipboardFormatAvailable(fmt):
				handle = user32.GetClipboardData(fmt)
				if handle and kernel32.GlobalSize(handle) >= 4:
					ptr = kernel32.GlobalLock(handle)
					if ptr:
						cut = bool(struct.unpack("<I", ctypes.string_at(ptr, 4))[0] & DROPEFFECT_MOVE)
						kernel32.GlobalUnlock(handle)
			return paths, cut
		finally:
			user32.CloseClipboard()


def externalFiles(plugin):
	"""Files copied in another program after DriveAssist's own Ctrl+C, else ([], False)."""
	if sequence() == getattr(plugin, "clipSeq", None):
		return [], False
	return getFiles()


# ------------------------------------------------------------ background helpers

def _inBackground(work, onDone):
	def worker():
		try:
			result = work()
		except Exception:
			result = None
		if onDone:
			wx.CallAfter(onDone, result)

	threading.Thread(target=worker, name="DriveAssistClipboard", daemon=True).start()


def setFilesAsync(paths, cut, onDone=None):
	"""onDone(sequence or None) runs on the main thread."""
	_inBackground(lambda: setFiles(paths, cut), onDone)


def externalFilesAsync(plugin, onDone):
	"""onDone((paths, cut)) runs on the main thread."""
	_inBackground(lambda: externalFiles(plugin), lambda result: onDone(result or ([], False)))


def cleanupTemp(maxAgeHours=24):
	"""Remove old copies made for pasting in File Explorer (runs at NVDA start, in the background)."""
	import os
	import shutil
	import tempfile

	def work():
		base = os.path.join(tempfile.gettempdir(), "DriveAssist", "clipboard")
		limit = time.time() - maxAgeHours * 3600
		try:
			entries = list(os.scandir(base))
		except OSError:
			return
		for entry in entries:
			try:
				if entry.is_dir() and entry.stat().st_mtime < limit:
					shutil.rmtree(entry.path, ignore_errors=True)
			except OSError:
				pass

	threading.Thread(target=work, name="DriveAssistTempCleanup", daemon=True).start()
