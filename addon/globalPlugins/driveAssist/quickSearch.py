# DriveAssist - quick search across every account, results while typing
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import threading

import gui
import wx
from gui import guiHelper

from . import backend_local as local
from . import feedback
from .lang import L

DELAY_MS = 600
MIN_CHARS = 2
LOCAL_LIMIT = 40
ONLINE_LIMIT = 30


class Result:
	def __init__(self, item, account):
		self.item = item
		self.account = account

	def label(self):
		item = self.item
		if getattr(self.account, "isApi", False):
			where = self.account.name
			owner = item.location() if hasattr(item, "location") else ""
			if owner:
				where += ", " + owner
		else:
			where = self.account.crumbs(os.path.dirname(item.path), withName=True)
		return "%s, %s, %s" % (item.displayName(), item.kind(), where)


class QuickSearchDialog(wx.Dialog):
	instance = None

	@classmethod
	def show(cls, plugin, accounts):
		if cls.instance:
			cls.instance.Raise()
			cls.instance.query.SetFocus()
			return
		gui.mainFrame.prePopup()
		cls.instance = cls(gui.mainFrame, plugin, accounts)
		cls.instance.Show()
		gui.mainFrame.postPopup()

	def __init__(self, parent, plugin, accounts):
		super().__init__(parent, title=L("ค้นหาด่วนทุกบัญชี", "Quick search in all accounts"))
		self.plugin = plugin
		self.accounts = accounts
		self.results = []
		self._generation = 0
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, lambda e: self._search(), self._timer)

		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.query = helper.addLabeledControl(
			L("พิมพ์ชื่อไฟล์ (ผลจะขึ้นเองระหว่างพิมพ์ กดลูกศรลงเพื่อไปที่ผลลัพธ์):",
				"Type a file name (results appear as you type; press Down Arrow to reach them):"),
			wx.TextCtrl, style=wx.TE_PROCESS_ENTER, size=(520, -1))
		self.query.Bind(wx.EVT_TEXT, self.onText)
		self.query.Bind(wx.EVT_TEXT_ENTER, lambda e: self._focusResults())
		self.query.Bind(wx.EVT_KEY_DOWN, self.onQueryKey)
		self.listBox = helper.addLabeledControl(L("ผลการค้นหา:", "Results:"), wx.ListBox, size=(620, 240))
		self.listBox.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.onOpen())
		self.listBox.Bind(wx.EVT_KEY_DOWN, self.onListKey)
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		b = row.addButton(self, label=L("เ&ปิด", "&Open"))
		b.Bind(wx.EVT_BUTTON, lambda e: self.onOpen())
		b = row.addButton(self, label=L("ไปยังโฟลเดอร์ที่&เก็บ", "Go to &containing folder"))
		b.Bind(wx.EVT_BUTTON, lambda e: self.onFolder())
		closeBtn = row.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Close())
		helper.addDialogDismissButtons(row)
		self.SetEscapeId(wx.ID_CLOSE)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		self.query.SetFocus()

	# ------------------------------------------------------------ searching

	def onText(self, evt):
		self._timer.StartOnce(DELAY_MS)

	def _search(self):
		text = self.query.GetValue().strip()
		self._generation += 1
		gen = self._generation
		if len(text) < MIN_CHARS:
			self.results = []
			self.listBox.Clear()
			return
		accounts = list(self.accounts)

		def cancelled():
			return gen != self._generation

		def worker():
			found = []
			for acc in accounts:
				if cancelled():
					return
				try:
					if getattr(acc, "isApi", False):
						items = acc.client.search(text, limit=ONLINE_LIMIT)
					else:
						items = local.search([s.path for s in acc.sections], text, cancelled, limit=LOCAL_LIMIT)
				except Exception:
					continue
				found.extend(Result(i, acc) for i in items)
			wx.CallAfter(self._show, gen, found)

		threading.Thread(target=worker, name="DriveAssistQuickSearch", daemon=True).start()

	def _show(self, gen, found):
		if not self or gen != self._generation:
			return
		query = self.query.GetValue().strip().casefold()
		# Names that start with the query first, then the rest
		found.sort(key=lambda r: (not r.item.displayName().casefold().startswith(query), r.item.displayName().casefold()))
		self.results = found
		self.listBox.Set([r.label() for r in found] or [L("ไม่พบ", "Nothing found")])
		if found:
			self.listBox.SetSelection(0)
		feedback.notify(L("%d รายการ", "%d results") % len(found), "success" if found else "empty")

	# ------------------------------------------------------------ keys and actions

	def _focusResults(self):
		if self.results:
			self.listBox.SetFocus()

	def onQueryKey(self, evt):
		if evt.GetKeyCode() == wx.WXK_DOWN and self.results:
			self.listBox.SetFocus()
			return
		evt.Skip()

	def onListKey(self, evt):
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			self.onOpen()
			return
		evt.Skip()

	def _selected(self):
		idx = self.listBox.GetSelection()
		if 0 <= idx < len(self.results):
			return self.results[idx]
		return None

	def onOpen(self):
		r = self._selected()
		if not r:
			return
		item, acc = r.item, r.account
		if item.isDir:
			self._openFolder(acc, item, inside=True)
			return
		if getattr(acc, "isApi", False):
			link = item.link or "https://drive.google.com/open?id=" + item.targetId
			os.startfile(local.withAccount(link, acc.email))
		else:
			os.startfile(item.path)
		feedback.notify(L("กำลังเปิด ", "Opening ") + item.displayName(), "open")

	def onFolder(self):
		r = self._selected()
		if r:
			self._openFolder(r.account, r.item, inside=False)

	def _openFolder(self, acc, item, inside):
		plugin = self.plugin
		self.Close()
		if not getattr(acc, "isApi", False):
			path = item.path if inside else os.path.dirname(item.path)
			plugin._openCommander(path=path, layout=acc)
			return

		def then(dlg):
			if inside:
				dlg.openApiFolder(item.targetId, item.name, item.driveId)
			elif item.parents:
				dlg.openApiFolder(item.parents[0], "", item.driveId, selectId=item.id)

		plugin._openCommander("my", layout=acc, then=then)

	def onClose(self, evt):
		self._generation += 1
		self._timer.Stop()
		QuickSearchDialog.instance = None
		self.Destroy()
