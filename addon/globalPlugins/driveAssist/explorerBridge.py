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
