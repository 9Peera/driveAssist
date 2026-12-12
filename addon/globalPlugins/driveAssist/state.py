# DriveAssist - small runtime state kept outside NVDA's configuration
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Things DriveAssist remembers by itself (last account, notification bookmarks,
first-run flag) are not user settings. Keeping them in NVDA's config would write them
into whichever configuration profile is active (for example a browser profile) and
save NVDA's config far more often, so they live in driveAssist/state.json instead."""

import json
import os
import threading

_lock = threading.Lock()
_data = None
_path = None


def _file():
	global _path
	if _path is None:
		try:
			import globalVars
			base = globalVars.appArgs.configPath
		except Exception:
			base = os.path.join(os.path.expanduser("~"), ".driveAssist")
		_path = os.path.join(base, "driveAssist", "state.json")
	return _path


def _load():
	global _data
	if _data is None:
		try:
			with open(_file(), "r", encoding="utf-8") as f:
				_data = json.load(f)
			if not isinstance(_data, dict):
				_data = {}
		except (OSError, ValueError):
			_data = {}
	return _data


def get(key, default=None):
	with _lock:
		return _load().get(key, default)


def set(key, value):  # noqa: A001 (module-level API name)
	with _lock:
		data = _load()
		if data.get(key) == value:
			return
		data[key] = value
		path = _file()
		try:
			os.makedirs(os.path.dirname(path), exist_ok=True)
			tmp = path + ".tmp"
			with open(tmp, "w", encoding="utf-8") as f:
				json.dump(data, f, ensure_ascii=False)
			os.replace(tmp, path)
		except OSError:
			pass


def useFile(path):
	"""For tests: keep state in another file."""
	global _path, _data
	with _lock:
		_path = path
		_data = None
