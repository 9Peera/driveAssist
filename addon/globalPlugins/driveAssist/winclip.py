# DriveAssist - share files with the Windows clipboard (File Explorer copy / paste)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Ctrl+C in Drive Commander puts real files on the Windows clipboard, so Ctrl+V works in
File Explorer, on the desktop or in e-mail. Ctrl+V in Drive Commander accepts files
copied in File Explorer."""

import ctypes
import struct

import wx

DROPEFFECT_COPY = 1
DROPEFFECT_MOVE = 2
_EFFECT_FORMAT = "Preferred DropEffect"


def sequence():
	"""Changes every time any program writes to the clipboard."""
	try:
		return ctypes.windll.user32.GetClipboardSequenceNumber()
	except Exception:
		return 0


def setFiles(paths, cut=False):
	"""Put files on the Windows clipboard. Returns the clipboard sequence number, or None."""
	paths = [p for p in paths if p]
	if not paths:
		return None
	files = wx.FileDataObject()
	for p in paths:
		files.AddFile(p)
	effect = wx.CustomDataObject(wx.DataFormat(_EFFECT_FORMAT))
	effect.SetData(struct.pack("<I", DROPEFFECT_MOVE if cut else DROPEFFECT_COPY | 4))
	data = wx.DataObjectComposite()
	data.Add(files, True)
	data.Add(effect)
	clip = wx.TheClipboard
	if not clip.Open():
		return None
	try:
		clip.SetData(data)
	finally:
		clip.Close()
	return sequence()


def getFiles():
	"""(paths, cut) of files on the Windows clipboard, or ([], False)."""
	clip = wx.TheClipboard
	if not clip.Open():
		return [], False
	try:
		files = wx.FileDataObject()
		if not clip.IsSupported(wx.DataFormat(wx.DF_FILENAME)) or not clip.GetData(files):
			return [], False
		paths = list(files.GetFilenames())
		cut = False
		effectFormat = wx.DataFormat(_EFFECT_FORMAT)
		if clip.IsSupported(effectFormat):
			effect = wx.CustomDataObject(effectFormat)
			if clip.GetData(effect):
				raw = bytes(effect.GetData())[:4]
				if len(raw) == 4:
					cut = bool(struct.unpack("<I", raw)[0] & DROPEFFECT_MOVE)
		return paths, cut
	finally:
		clip.Close()


def externalFiles(plugin):
	"""Files copied in another program after DriveAssist's own Ctrl+C, else ([], False)."""
	if sequence() == getattr(plugin, "clipSeq", None):
		return [], False
	return getFiles()
