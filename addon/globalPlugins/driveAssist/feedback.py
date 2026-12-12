# DriveAssist - speech and earcon feedback
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import time
from collections import deque

import nvwave
import ui

from .lang import conf

SOUNDS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sounds")

# Available earcons: open, layer, success, error, progress, start, empty


def _mode():
	try:
		return conf()["feedback"]
	except Exception:
		return "both"


def play(name):
	"""Play an earcon unless the user chose speech only."""
	if _mode() == "speech":
		return
	path = os.path.join(SOUNDS_DIR, name + ".wav")
	if os.path.isfile(path):
		try:
			nvwave.playWaveFile(path, asynchronous=True)
		except Exception:
			pass


def say(text):
	"""Always speak (information the user asked for)."""
	ui.message(text)


def notify(text, sound):
	"""Status event: earcon and/or speech depending on the feedback mode."""
	play(sound)
	if _mode() != "earcon":
		ui.message(text)


recentErrors = deque(maxlen=20)  # for the diagnostics report


def error(text):
	"""Errors are always spoken, with the error earcon."""
	recentErrors.append((time.strftime("%Y-%m-%d %H:%M:%S"), text))
	try:
		from logHandler import log
		log.warning("DriveAssist: %s" % text)
	except Exception:
		pass
	play("error")
	ui.message(text)
