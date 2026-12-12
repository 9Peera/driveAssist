# DriveAssist - wrappers for NVDA GUI APIs that changed between releases
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""NVDA 2025.1 deprecated gui.messageBox in favour of gui.message.MessageDialog, and added
copy / close buttons to ui.browseableMessage. These helpers use the current API and fall
back to the older one, so the rest of the add-on stays simple."""

import ui
import wx


def ask(message, caption, parent=None):
	"""Yes/No question. Returns True for Yes."""
	try:
		from gui.message import MessageDialog, ReturnCode
		return MessageDialog.ask(message, caption, parent) == ReturnCode.YES
	except (ImportError, AttributeError, TypeError):
		import gui
		return gui.messageBox(message, caption, wx.YES_NO | wx.ICON_QUESTION, parent) == wx.YES


def alert(message, caption, parent=None):
	try:
		from gui.message import MessageDialog
		MessageDialog.alert(message, caption, parent)
	except (ImportError, AttributeError, TypeError):
		import gui
		gui.messageBox(message, caption, wx.OK | wx.ICON_INFORMATION, parent)


def browseable(text, title, isHtml=False):
	"""Reading window with Copy and Close buttons where NVDA supports them (2025.1+)."""
	try:
		ui.browseableMessage(text, title, isHtml=isHtml, closeButton=True, copyButton=True)
	except TypeError:
		ui.browseableMessage(text, title, isHtml)
