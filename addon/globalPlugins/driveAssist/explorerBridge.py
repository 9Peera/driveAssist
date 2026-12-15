# DriveAssist - read the selected files in Windows File Explorer
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import api
import comtypes.client


def getSelectedPaths():
	"""Return the paths selected in the foreground File Explorer window ([] if none)."""
	fg = api.getForegroundObject()
	if not fg or fg.appModule.appName != "explorer":
		return []
	hwnd = fg.windowHandle
	shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
	windows = shell.Windows()
	for i in range(windows.Count):
		try:
			w = windows.Item(i)
			if w is None or int(w.HWND) != hwnd:
				continue
			selected = w.Document.SelectedItems()
			return [selected.Item(j).Path for j in range(selected.Count)]
		except Exception:
			continue
	return []


def _desktopFolder():
	try:
		import shlobj
		return shlobj.SHGetKnownFolderPath(shlobj.FolderId.DESKTOP)
	except Exception:
		import os
		return os.path.join(os.path.expanduser("~"), "Desktop")


def getCurrentFolder():
	"""(path, name) of the folder shown in the foreground File Explorer window or the desktop,
	or (None, None) for virtual places such as This PC or Home."""
	import os
	fg = api.getForegroundObject()
	if not fg or fg.appModule.appName != "explorer":
		return None, None
	if fg.windowClassName in ("Progman", "WorkerW"):
		path = _desktopFolder()
		return path, os.path.basename(path)
	hwnd = fg.windowHandle
	title = (fg.name or "").lower()
	shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
	windows = shell.Windows()
	candidates = []
	for i in range(windows.Count):
		try:
			w = windows.Item(i)
			if w is None or int(w.HWND) != hwnd:
				continue
			path = str(w.Document.Folder.Self.Path)
			name = str(w.LocationName or "")
		except Exception:
			continue
		if path and not path.startswith("::") and os.path.isdir(path):
			candidates.append((path, name))
	if not candidates:
		return None, None
	if len(candidates) > 1:
		# Windows 11 tabs share one window: the active tab's name starts the window title
		for path, name in candidates:
			if name and title.startswith(name.lower()):
				return path, name
	return candidates[0]
