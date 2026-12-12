# DriveAssist - notifications for files newly shared with online accounts
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import threading
import time

import wx

from . import feedback
from .backend_api import API, ApiItem, FILE_FIELDS, _ts, apiAccounts
from . import state
from .lang import L, conf

MAX_KEPT = 50


class Notification:
	def __init__(self, email, item, sharer, when):
		self.email = email
		self.item = item
		self.sharer = sharer
		self.when = when

	def text(self):
		return L("%s แชร์ %s (%s) ให้ %s", "%s shared %s (%s) with %s") % (
			self.sharer or L("มีคน", "Someone"), self.item.name, self.item.kind(), self.email)


class Notifier:
	def __init__(self, plugin):
		self.plugin = plugin
		self.items = []  # newest first
		self.unread = 0
		self._stop = threading.Event()
		self._wake = threading.Event()
		self._thread = threading.Thread(target=self._run, name="DriveAssistNotifier", daemon=True)
		self._thread.start()

	def terminate(self):
		self._stop.set()
		self._wake.set()

	def checkNow(self):
		self._wake.set()

	# ------------------------------------------------------------ state

	def _seen(self):
		data = state.get("notifySeen", {})
		return dict(data) if isinstance(data, dict) else {}

	def _saveSeen(self, data):
		state.set("notifySeen", data)

	# ------------------------------------------------------------ loop

	def _interval(self):
		try:
			return int(conf()["notifyInterval"])
		except Exception:
			return 5

	def _run(self):
		self._wake.wait(20)  # let NVDA finish starting
		while not self._stop.is_set():
			minutes = self._interval()
			if minutes > 0 and self.plugin.authManager:
				try:
					self._check()
				except Exception:
					pass
			self._wake.clear()
			self._wake.wait(max(minutes, 1) * 60)

	def _check(self):
		seen = self._seen()
		changed = False
		for account in apiAccounts(self.plugin.authManager):
			acc = self.plugin.authManager.account(account.email) or {}
			if acc.get("status") not in (None, "ok"):
				continue
			try:
				data = account.client._json("GET", API + "/files", {
					"q": "sharedWithMe = true and trashed = false",
					"orderBy": "sharedWithMeTime desc",
					"pageSize": 20,
					"fields": "files(%s,sharedWithMeTime,sharingUser(displayName,emailAddress))" % FILE_FIELDS,
				})
			except Exception:
				continue
			files = data.get("files", [])
			newest = max((_ts(f.get("sharedWithMeTime")) for f in files), default=0.0)
			last = seen.get(account.email)
			if last is None:
				# First check for this account: remember where we are, announce nothing
				seen[account.email] = newest or time.time()
				changed = True
				continue
			fresh = [f for f in files if _ts(f.get("sharedWithMeTime")) > last]
			if fresh:
				seen[account.email] = newest
				changed = True
				for f in reversed(fresh):
					user = f.get("sharingUser") or {}
					note = Notification(account.email, ApiItem(f),
						user.get("displayName") or user.get("emailAddress", ""), _ts(f.get("sharedWithMeTime")))
					wx.CallAfter(self._announce, note)
		if changed:
			wx.CallAfter(self._saveSeen, seen)

	def _announce(self, note):
		self.items.insert(0, note)
		del self.items[MAX_KEPT:]
		self.unread += 1
		feedback.notify(note.text(), "notify")


class NotificationsDialog(wx.Dialog):
	instance = None

	@classmethod
	def show(cls, plugin):
		import gui
		if cls.instance:
			cls.instance.Raise()
			return
		gui.mainFrame.prePopup()
		cls.instance = cls(gui.mainFrame, plugin)
		cls.instance.Show()
		gui.mainFrame.postPopup()

	def __init__(self, parent, plugin):
		from gui import guiHelper
		from . import backend_local as local
		super().__init__(parent, title=L("DriveAssist - การแจ้งเตือน", "DriveAssist - Notifications"))
		self.plugin = plugin
		self.notifier = plugin.notifier
		self.notifier.unread = 0
		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.listBox = helper.addLabeledControl(L("ไฟล์ที่แชร์มาใหม่:", "Newly shared files:"), wx.ListBox, size=(560, 200))
		labels = ["%s, %s" % (n.text(), local.formatDate(n.when)) for n in self.notifier.items]
		self.listBox.Set(labels or [L("ยังไม่มีการแจ้งเตือน", "No notifications yet")])
		if labels:
			self.listBox.SetSelection(0)
		self.listBox.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.onOpen(None))
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for label, handler in (
			(L("เ&ปิดในเบราว์เซอร์", "&Open in browser"), self.onOpen),
			(L("ไปที่ แชร์กับฉัน", "Go to Shared with me"), self.onCommander),
			(L("ตรวจ&ตอนนี้", "&Check now"), self.onCheck),
			(L("&ล้างรายการ", "C&lear"), self.onClear),
		):
			b = buttons.addButton(self, label=label)
			b.Bind(wx.EVT_BUTTON, handler)
		helper.addItem(buttons)
		close = guiHelper.ButtonHelper(wx.HORIZONTAL)
		closeBtn = close.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Close())
		helper.addDialogDismissButtons(close)
		self.SetEscapeId(wx.ID_CLOSE)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		self.listBox.SetFocus()

	def _selected(self):
		idx = self.listBox.GetSelection()
		if 0 <= idx < len(self.notifier.items):
			return self.notifier.items[idx]
		return None

	def onOpen(self, evt):
		import os
		from . import backend_local as local
		note = self._selected()
		if note:
			link = note.item.link or "https://drive.google.com/open?id=" + note.item.id
			os.startfile(local.withAccount(link, note.email))

	def onCommander(self, evt):
		note = self._selected()
		from .backend_api import apiAccounts as accountsOf
		layout = next((a for a in accountsOf(self.plugin.authManager) if note and a.email == note.email), None)
		self.Close()
		self.plugin._openCommander("sharedWithMe", layout=layout)

	def onCheck(self, evt):
		self.notifier.checkNow()
		feedback.notify(L("กำลังตรวจหาไฟล์ที่แชร์มาใหม่", "Checking for newly shared files"), "start")

	def onClear(self, evt):
		self.notifier.items.clear()
		self.listBox.Set([L("ยังไม่มีการแจ้งเตือน", "No notifications yet")])
		feedback.say(L("ล้างรายการแล้ว", "Cleared"))

	def onClose(self, evt):
		NotificationsDialog.instance = None
		self.Destroy()
