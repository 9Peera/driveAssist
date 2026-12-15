"""Minimal stand-ins for NVDA modules so DriveAssist's logic can be tested outside NVDA."""

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_DIR = os.path.join(ROOT, "addon", "globalPlugins", "driveAssist")


class ConfigSection(dict):
	spec = {}


CONF = {
	"speechLanguage": "th", "feedback": "both", "driveRoot": "", "autoDetect": False, "extraRoots": "",
	"accountNames": "{}", "confirmDelete": True, "recentCount": 3, "buddhistYear": True,
	"notifyInterval": 5,
	"ocrLanguage": "th", "brailleProgram": "", "brailleTable": "th-g1.utb", "listDetail": "full",
	"progressReport": True, "progressEvery": "p10",
}

SPOKEN = []


def install():
	if "driveAssist" in sys.modules and getattr(sys.modules["driveAssist"], "_stubbed", False):
		return sys.modules["driveAssist"]
	config = types.ModuleType("config")
	config.conf = ConfigSection(driveAssist=dict(CONF))
	sys.modules["config"] = config
	lh = types.ModuleType("languageHandler")
	lh.getLanguage = lambda: "th"
	sys.modules["languageHandler"] = lh
	ui = types.ModuleType("ui")
	ui.message = SPOKEN.append
	ui.browseableMessage = lambda *a, **k: SPOKEN.append(a[0])
	sys.modules["ui"] = ui
	nvwave = types.ModuleType("nvwave")
	nvwave.playWaveFile = lambda *a, **k: None
	sys.modules["nvwave"] = nvwave
	wx = types.ModuleType("wx")
	wx.CallAfter = lambda f, *a, **k: f(*a, **k)
	wx.CallLater = lambda ms, f, *a, **k: f(*a, **k)
	wx.Dialog = object
	sys.modules["wx"] = wx
	pkg = types.ModuleType("driveAssist")
	pkg.__path__ = [PKG_DIR]
	pkg._stubbed = True
	sys.modules["driveAssist"] = pkg
	import tempfile
	from driveAssist import state
	state.useFile(os.path.join(tempfile.mkdtemp(), "state.json"))
	return pkg


def conf():
	return sys.modules["config"].conf["driveAssist"]
