# DriveAssist - language and configuration helpers
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Announcement language is chosen independently of NVDA's interface language."""

import config
import languageHandler

CONF_SECTION = "driveAssist"

confspec = {
	# auto = follow NVDA language, th = Thai, en = English
	"speechLanguage": "option('auto', 'th', 'en', default='auto')",
	# both = speech + earcons, speech = speech only, earcon = earcons only for status events
	"feedback": "option('both', 'speech', 'earcon', default='both')",
	# Old single-folder setting (0.1.0); still honoured as an extra folder
	"driveRoot": "string(default='')",
	# Detect every Google Drive for desktop account automatically
	"autoDetect": "boolean(default=True)",
	# Folders added by hand, separated by |
	"extraRoots": "string(default='')",
	# JSON {normalised root: friendly name}
	"accountNames": "string(default='{}')",
	"confirmDelete": "boolean(default=True)",
	"recentCount": "integer(default=50, min=10, max=500)",
	# What NVDA reads for each row in Drive Commander: full, short (name + type) or name
	"listDetail": "option('full', 'short', 'name', default='full')",
	# Use Buddhist Era (พ.ศ.) when speaking Thai dates
	"buddhistYear": "boolean(default=True)",
	# Minutes between checks for newly shared files (0 = off)
	"notifyInterval": "integer(default=5, min=0, max=60)",
	# OCR language hint for Google: th, en or auto
	"ocrLanguage": "option('th', 'en', 'auto', default='th')",
	# Program that opens files sent for braille translation (empty = Windows default)
	"brailleProgram": "string(default='')",
	# Thai Braille Studio table for translation
	"brailleTable": "option('th-g0.utb', 'th-g1.utb', 'th-g2.ctb', default='th-g1.utb')",
	# Speak the progress of copies, downloads and uploads running in the background
	"progressReport": "boolean(default=True)",
	# How often: pN = every N percent, tN = every N seconds
	"progressEvery": "option('p1', 'p5', 'p10', 'p20', 'p25', 'p30', 'p40', 'p50', 't10', 't30', 't60', 't120', default='p10')",
}


def registerConfig():
	config.conf.spec[CONF_SECTION] = confspec


def conf():
	return config.conf[CONF_SECTION]


def isThai():
	try:
		lang = conf()["speechLanguage"]
	except Exception:
		lang = "auto"
	if lang == "auto":
		try:
			return languageHandler.getLanguage().lower().startswith("th")
		except Exception:
			return False
	return lang == "th"


def L(th, en):
	"""Return the Thai or English string according to the DriveAssist language setting."""
	return th if isThai() else en
