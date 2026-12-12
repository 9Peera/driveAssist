# DriveAssist - diagnostics report (no tokens, no e-mail addresses, no file names)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import platform

from . import backend_local as backend
from . import feedback
from .lang import conf


def _addonVersion():
	try:
		import addonHandler
		addon = addonHandler.getCodeAddon()
		return addon.version
	except Exception:
		return "?"


def _nvdaVersion():
	try:
		import versionInfo
		return versionInfo.version
	except Exception:
		return "?"


def report(plugin):
	c = conf()
	lines = [
		"DriveAssist diagnostics",
		"DriveAssist: %s" % _addonVersion(),
		"NVDA: %s" % _nvdaVersion(),
		"Windows: %s" % platform.platform(),
		"Python: %s" % platform.python_version(),
		"Language: %s, feedback: %s, notify every %s min" % (c["speechLanguage"], c["feedback"], c["notifyInterval"]),
	]
	try:
		accounts = list(backend.detectAccounts(withEmail=False))
		lines.append("Drive for desktop accounts: %d" % len(accounts))
		for i, lay in enumerate(accounts, 1):
			kind = "drive letter" if not os.path.splitdrive(lay.root)[1].strip("\\/") else "folder"
			lines.append("  %d. %s, %s, sections: %s%s" % (
				i, kind, os.path.splitdrive(lay.root)[0] or "-",
				",".join(s.key for s in lay.sections), ", manual" if lay.manual else ""))
	except Exception as e:
		lines.append("Drive for desktop detection failed: %s" % e)
	manager = getattr(plugin, "authManager", None)
	if manager:
		accs = manager.accounts()
		client = "built-in" if manager.usingDefault() else ("own" if manager.ownClient() else "none")
		lines.append("Online accounts: %d, client: %s" % (len(accs), client))
		for i, a in enumerate(accs, 1):
			lines.append("  %d. status %s, testing %s, full drive %s" % (
				i, a.get("status"), a.get("testing"), a.get("full_drive")))
	try:
		from .braille import findTbs
		lines.append("Thai Braille Studio tbs.exe: %s, table %s" % ("found" if findTbs() else "not found", c["brailleTable"]))
	except Exception:
		pass
	transfers = getattr(plugin, "transfers", None)
	if transfers:
		lines.append("Transfers: %s" % transfers.status())
	lines.append("Recent errors:")
	if feedback.recentErrors:
		lines.extend("  %s  %s" % e for e in list(feedback.recentErrors)[-10:])
	else:
		lines.append("  (none)")
	return "\n".join(lines)
