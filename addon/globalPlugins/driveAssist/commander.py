# DriveAssist - Drive Commander window
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import threading

import api
import gui
import ui
import wx

from . import backend_local as backend
import copy

from . import compat
from . import features
from . import feedback
from .lang import L, conf
from .transfers import Job

# Section shortcuts Alt+1..Alt+6, in the order of the development plan
SECTION_KEYS = ["my", "sharedWithMe", "recent", "starred", "shared", "trash"]

NOT_YET = {
	"sharedWithMe": ("\"แชร์กับฉัน\" ใช้ได้กับบัญชีออนไลน์ (Login ผ่าน DriveAssist) กด Ctrl+Tab เพื่อสลับบัญชี",
		"\"Shared with me\" works with online accounts (signed in through DriveAssist). Press Ctrl+Tab to switch account"),
	"starred": ("\"ติดดาว\" ใช้ได้กับบัญชีออนไลน์ (Login ผ่าน DriveAssist) กด Ctrl+Tab เพื่อสลับบัญชี",
		"\"Starred\" works with online accounts (signed in through DriveAssist). Press Ctrl+Tab to switch account"),
	"trash": ("ถังขยะใช้ได้กับบัญชีออนไลน์ (Login ผ่าน DriveAssist) กด Ctrl+Tab เพื่อสลับบัญชี",
		"Trash works with online accounts (signed in through DriveAssist). Press Ctrl+Tab to switch account"),
}


# Bigger files are copied to this computer before they go on the Windows clipboard
PRECOPY_BYTES = 10 * 1024 * 1024


def apiAware(fn):
	"""Send the command to ApiView while an online account is shown."""
	name = fn.__name__

	def wrapper(self, *args, **kwargs):
		view = getattr(self, "apiView", None)
		if view is not None and hasattr(view, name):
			return getattr(view, name)(*args, **kwargs)
		return fn(self, *args, **kwargs)

	wrapper.__name__ = name
	wrapper.__doc__ = fn.__doc__
	return wrapper


def keyHelpText():
	return L(
		"คีย์ลัดใน Drive Commander\n\n"
		"Enter: เปิดโฟลเดอร์หรือไฟล์\n"
		"Backspace: ย้อนขึ้นหนึ่งระดับ (หรือออกจากผลการค้นหา)\n"
		"Alt+1: ไดรฟ์ของฉัน\n"
		"Alt+2: แชร์กับฉัน (บัญชีออนไลน์)\n"
		"Alt+3: ล่าสุด\n"
		"Alt+4: ติดดาว (บัญชีออนไลน์)\n"
		"Alt+5: ไดรฟ์ที่แชร์ (Shared drives)\n"
		"Alt+6: ถังขยะ (บัญชีออนไลน์)\n"
		"Alt+ซ้าย / Alt+ขวา: ย้อนกลับ / ไปข้างหน้า\n"
		"Ctrl+J: โฟลเดอร์โปรด, Ctrl+K: เพิ่มหรือเอาออกจากโฟลเดอร์โปรด\n"
		"Alt+T: กรองตามประเภท\n"
		"Ctrl+Z: เลิกทำ (เปลี่ยนชื่อ, ย้าย, สร้างโฟลเดอร์ และในบัญชีออนไลน์: ลบ, ติดดาว)\n"
		"Ctrl+N: สร้าง Google เอกสาร ชีต สไลด์ หรือฟอร์มใหม่\n"
		"Ctrl+F: ค้นหาชื่อไฟล์ในส่วนปัจจุบัน\n"
		"Ctrl+Shift+F: ค้นหาในทุกบัญชี\n"
		"Ctrl+Tab / Ctrl+Shift+Tab: สลับไปบัญชีถัดไป / ก่อนหน้า\n"
		"Ctrl+Shift+A: เลือกบัญชีจากรายการ\n"
		"Ctrl+Shift+I: บอกบัญชีปัจจุบัน\n"
		"F2: เปลี่ยนชื่อ\n"
		"Delete: ลบ (ไปที่ถังขยะของ Google Drive)\n"
		"Ctrl+Shift+N: สร้างโฟลเดอร์ใหม่\n"
		"Ctrl+C / Ctrl+X / Ctrl+V: คัดลอก / ตัด / วาง\n"
		"Ctrl+A: เลือกทั้งหมด\n"
		"Ctrl+U: อัปโหลดไฟล์จากเครื่องมาที่โฟลเดอร์นี้\n"
		"Ctrl+D: ดาวน์โหลดไปที่โฟลเดอร์ดาวน์โหลด\n"
		"Ctrl+Shift+D: ดาวน์โหลดไปที่โฟลเดอร์ที่เลือก (จำโฟลเดอร์ล่าสุดไว้)\n"
		"Ctrl+C แล้ว Ctrl+V ใน File Explorer หรือบนเดสก์ท็อป: ดาวน์โหลดลงเครื่อง, คัดลอกใน File Explorer แล้ว Ctrl+V ที่นี่: อัปโหลด\n"
		"Ctrl+L: คัดลอกลิงก์ (ไฟล์ Google ได้ทันที ไฟล์อื่นจะเปิดหน้าเว็บให้)\n"
		"Ctrl+Shift+S: แชร์ (บัญชีออนไลน์เปิดหน้าต่างแชร์ บัญชี Drive for desktop เปิดหน้าเว็บ)\n"
		"Ctrl+T: ติดดาว (บัญชีออนไลน์)\n"
		"Ctrl+E: Export Google เอกสาร/ชีต/สไลด์ เป็น Word, Excel, PDF ฯลฯ (บัญชีออนไลน์)\n"
		"Ctrl+R: อ่านเนื้อหาในหน้าต่างอ่าน (กด H ไปทีละหัวข้อ, T ไปที่ตาราง)\n"
		"Ctrl+Shift+O: อ่านไฟล์ PDF สแกนหรือรูปภาพด้วย OCR\n"
		"Ctrl+M: ความคิดเห็นในเอกสาร (บัญชีออนไลน์)\n"
		"Ctrl+H: ประวัติเวอร์ชัน (บัญชีออนไลน์)\n"
		"Ctrl+B: ส่งไปแปลอักษรเบรลล์\n"
		"Ctrl+Shift+R: กู้คืนจากถังขยะ (ในถังขยะ Delete คือลบถาวร)\n"
		"Ctrl+I: อ่านรายละเอียด\n"
		"Ctrl+P: บอกตำแหน่งปัจจุบัน\n"
		"Ctrl+O: เปิดในเบราว์เซอร์\n"
		"Ctrl+G: ไปยังโฟลเดอร์ที่เก็บไฟล์ (ในผลการค้นหาหรือรายการล่าสุด)\n"
		"Ctrl+Shift+C: บอกความคืบหน้าการถ่ายโอนไฟล์\n"
		"F5: รีเฟรช\n"
		"Applications หรือ Shift+F10: เมนูคำสั่งทั้งหมด\n"
		"F1: หน้านี้\n"
		"Escape: ปิด",
		"Drive Commander keys\n\n"
		"Enter: open folder or file\n"
		"Backspace: go up one level (or leave search results)\n"
		"Alt+1: My Drive\n"
		"Alt+2: Shared with me (online accounts)\n"
		"Alt+3: Recent\n"
		"Alt+4: Starred (online accounts)\n"
		"Alt+5: Shared drives\n"
		"Alt+6: Trash (online accounts)\n"
		"Alt+Left / Alt+Right: back / forward\n"
		"Ctrl+J: favourites, Ctrl+K: add or remove a favourite\n"
		"Alt+T: filter by type\n"
		"Ctrl+Z: undo (rename, move, new folder; in online accounts also delete and star)\n"
		"Ctrl+N: new Google Doc, Sheet, Slides or Form\n"
		"Ctrl+F: search file names in the current section\n"
		"Ctrl+Shift+F: search all accounts\n"
		"Ctrl+Tab / Ctrl+Shift+Tab: next / previous account\n"
		"Ctrl+Shift+A: choose an account from a list\n"
		"Ctrl+Shift+I: report the current account\n"
		"F2: rename\n"
		"Delete: delete (goes to Google Drive trash)\n"
		"Ctrl+Shift+N: new folder\n"
		"Ctrl+C / Ctrl+X / Ctrl+V: copy / cut / paste\n"
		"Ctrl+A: select all\n"
		"Ctrl+U: upload files from this computer into this folder\n"
		"Ctrl+D: download to the Downloads folder\n"
		"Ctrl+Shift+D: download to a folder of your choice (the last one is remembered)\n"
		"Ctrl+C here then Ctrl+V in File Explorer or on the desktop: download; copy in File Explorer then Ctrl+V here: upload\n"
		"Ctrl+L: copy link (Google files directly, other files open on the web)\n"
		"Ctrl+Shift+S: share (sharing dialog for online accounts, website for Drive for desktop)\n"
		"Ctrl+T: star (online accounts)\n"
		"Ctrl+E: export Google Docs/Sheets/Slides as Word, Excel, PDF and more (online accounts)\n"
		"Ctrl+R: read content in a reading window (H for headings, T for tables)\n"
		"Ctrl+Shift+O: read a scanned PDF or image with OCR\n"
		"Ctrl+M: document comments (online accounts)\n"
		"Ctrl+H: version history (online accounts)\n"
		"Ctrl+B: send for braille translation\n"
		"Ctrl+Shift+R: restore from trash (in the trash, Delete deletes forever)\n"
		"Ctrl+I: read details\n"
		"Ctrl+P: report current location\n"
		"Ctrl+O: open in browser\n"
		"Ctrl+G: go to containing folder (in search results or Recent)\n"
		"Ctrl+Shift+C: report transfer progress\n"
		"F5: refresh\n"
		"Applications or Shift+F10: menu with all commands\n"
		"F1: this help\n"
		"Escape: close",
	)


class CommanderDialog(wx.Dialog):
	instance = None

	@classmethod
	def showFor(cls, plugin, accounts, layout, sectionKey="my", path=None):
		dlg = cls.instance
		if dlg is None:
			gui.mainFrame.prePopup()
			dlg = cls(gui.mainFrame, plugin, accounts, layout)
			cls.instance = dlg
			dlg.Show()
			gui.mainFrame.postPopup()
			feedback.play("open")
		else:
			dlg.setAccounts(accounts, layout)
			dlg.Raise()
		if path and not getattr(dlg.layout, "isApi", False):
			dlg.browse(path)
		else:
			dlg.openSection(sectionKey)
		return dlg

	def __init__(self, parent, plugin, accounts, layout):
		super().__init__(
			parent,
			title=L("DriveAssist - Google Drive", "DriveAssist - Google Drive"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.plugin = plugin
		self.accounts = accounts
		self.layout = layout
		self.apiView = self._makeApiView(layout)
		self._announcedAccount = None
		self.mode = "browse"  # browse, recent, search
		self.currentDir = None
		self.returnDir = None  # where Backspace goes from search / recent
		self.items = []
		self.sortKey = "name"
		self.sortReverse = False
		self._generation = 0
		self._busy = False
		self.history = []  # visited locations for Alt+Left / Alt+Right
		self.historyIndex = -1
		self._restoring = False
		self.filterKey = "all"

		main = wx.BoxSizer(wx.VERTICAL)
		helper = gui.guiHelper.BoxSizerHelper(self, sizer=main)

		self.accountChoice = helper.addLabeledControl(L("บัญชี:", "Account:"), wx.Choice, choices=[])
		self.accountChoice.Bind(wx.EVT_CHOICE, self.onAccountChoice)
		self._fillAccountChoice()

		self.sectionChoice = helper.addLabeledControl(L("ส่วน:", "Section:"), wx.Choice, choices=[])
		self._fillSectionChoice()
		self.sectionChoice.Bind(wx.EVT_CHOICE, self.onSectionChoice)

		self.locationText = helper.addLabeledControl(
			L("ตำแหน่ง:", "Location:"), wx.TextCtrl, style=wx.TE_READONLY, size=(500, -1)
		)

		self.list = helper.addLabeledControl(
			L("ไฟล์และโฟลเดอร์", "Files and folders"), wx.ListCtrl,
			style=wx.LC_REPORT, size=(650, 380),
		)
		self.list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.onActivate)
		self.list.Bind(wx.EVT_CONTEXT_MENU, self.onContextMenu)

		buttons = gui.guiHelper.ButtonHelper(wx.HORIZONTAL)
		for label, handler in (
			(L("เ&ปิด", "&Open"), lambda e: self.openSelected()),
			(L("ขึ้นไป&ระดับบน", "&Up one level"), lambda e: self.goUp()),
			(L("&โฟลเดอร์ใหม่", "&New folder"), lambda e: self.newFolder()),
			(L("อัป&โหลด...", "U&pload..."), lambda e: self.uploadDialog()),
			(L("เ&มนูคำสั่ง", "Co&mmands"), lambda e: self.showMenu()),
			(L("&ช่วยเหลือ", "&Help"), lambda e: self.showHelp()),
		):
			b = buttons.addButton(self, label=label)
			b.Bind(wx.EVT_BUTTON, handler)
		closeBtn = buttons.addButton(self, id=wx.ID_CANCEL, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Close())
		helper.addDialogDismissButtons(buttons)

		self.SetEscapeId(wx.ID_CANCEL)
		self.Bind(wx.EVT_CHAR_HOOK, self.onCharHook)
		self.Bind(wx.EVT_CLOSE, self.onClose)

		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(main, proportion=1, flag=wx.ALL | wx.EXPAND, border=gui.guiHelper.BORDER_FOR_DIALOGS)
		self.SetSizer(outer)
		outer.Fit(self)
		self.CentreOnScreen()

	# ------------------------------------------------------------ accounts

	def _fillAccountChoice(self):
		self.accountChoice.Set([lay.name for lay in self.accounts])
		self._selectAccountChoice()

	def _selectAccountChoice(self):
		for idx, lay in enumerate(self.accounts):
			if lay.key == self.layout.key:
				self.accountChoice.SetSelection(idx)
				return

	def _makeApiView(self, layout):
		if getattr(layout, "isApi", False):
			from .apiView import ApiView
			return ApiView(self, layout)
		return None

	def setAccounts(self, accounts, layout):
		"""Called when the window is reopened: detection may have found new accounts."""
		self.accounts = accounts
		newLayout = accounts.byKey(layout.key) or layout
		if newLayout.key != self.layout.key or (self.apiView is None) != (not getattr(newLayout, "isApi", False)):
			self.apiView = self._makeApiView(newLayout)
		self.layout = newLayout
		self._fillAccountChoice()
		self._fillSectionChoice()

	def _useAccount(self, layout):
		if layout.key == self.layout.key:
			return False
		self.layout = layout
		self.apiView = self._makeApiView(layout)
		backend.rememberAccount(layout)
		self._selectAccountChoice()
		self._fillSectionChoice()
		return True

	def switchAccount(self, layout, sectionKey=None):
		"""Switch to another account and open the same section there."""
		if sectionKey is None:
			if self.apiView is not None:
				sectionKey = self.apiView._sectionKey() or "my"
			else:
				current = self.layout.sectionFor(self.currentDir) if self.currentDir else None
				sectionKey = current.key if current else "my"
		self._useAccount(layout)
		if self.apiView is not None:
			self.apiView.openSection(sectionKey if layout.section(sectionKey) else "my")
			return
		target = layout.section(sectionKey) or (layout.sections[0] if layout.sections else None)
		if target:
			self.browse(target.path)

	def onAccountChoice(self, evt):
		idx = self.accountChoice.GetSelection()
		layouts = list(self.accounts)
		if 0 <= idx < len(layouts):
			self.switchAccount(layouts[idx])

	def cycleAccount(self, step):
		layouts = list(self.accounts)
		if len(layouts) < 2:
			feedback.say(L("มีบัญชีเดียว: ", "Only one account: ") + self.layout.name)
			return
		idx = next((i for i, lay in enumerate(layouts) if lay.key == self.layout.key), 0)
		self.switchAccount(layouts[(idx + step) % len(layouts)])

	def chooseAccount(self):
		layouts = list(self.accounts)
		if len(layouts) < 2:
			feedback.say(L("มีบัญชีเดียว: ", "Only one account: ") + self.layout.name)
			return
		with wx.SingleChoiceDialog(self, L("เลือกบัญชี Google Drive:", "Choose a Google Drive account:"),
				L("บัญชี", "Accounts"), [lay.describe() for lay in layouts]) as d:
			current = next((i for i, lay in enumerate(layouts) if lay.key == self.layout.key), 0)
			d.SetSelection(current)
			if d.ShowModal() != wx.ID_OK:
				return
			self.switchAccount(layouts[d.GetSelection()])

	def reportAccount(self):
		lay = self.layout
		text = lay.name
		if getattr(lay, "isApi", False):
			text += L(", Login ผ่าน DriveAssist", ", signed in through DriveAssist")
		else:
			if lay.email and lay.email != lay.name:
				text += ", " + lay.email
			text += ", Drive for desktop " + lay.root
		if len(self.accounts) > 1:
			text += L(", บัญชีที่ %d จาก %d", ", account %d of %d") % (
				[x.key for x in self.accounts].index(lay.key) + 1, len(self.accounts))
		feedback.say(text)

	# ------------------------------------------------------------ sections

	def _fillSectionChoice(self):
		self._choiceKeys = []
		labels = []
		for s in self.layout.sections:
			self._choiceKeys.append(s.key)
			labels.append(s.label)
		if not getattr(self.layout, "isApi", False):
			self._choiceKeys.append("recent")
			labels.append(L("ล่าสุด", "Recent"))
		self.sectionChoice.Set(labels)

	def _selectChoice(self, key):
		if key in self._choiceKeys:
			self.sectionChoice.SetSelection(self._choiceKeys.index(key))

	def onSectionChoice(self, evt):
		idx = self.sectionChoice.GetSelection()
		if 0 <= idx < len(self._choiceKeys):
			self.openSection(self._choiceKeys[idx], focusList=False)

	@apiAware
	def openSection(self, key, focusList=True):
		if key in NOT_YET:
			feedback.say(L(*NOT_YET[key]))
			return
		if key == "recent":
			self.showRecent(focusList)
			return
		section = self.layout.section(key)
		if section is None:
			if key == "shared":
				feedback.say(L("ไม่พบไดรฟ์ที่แชร์ในบัญชีนี้", "No shared drives found for this account"))
			else:
				feedback.say(L("ไม่พบส่วนนี้", "Section not found"))
			return
		self.browse(section.path, focusList=focusList)

	# ------------------------------------------------------------ listing

	def _columns(self, withLocation):
		"""Columns NVDA reads for each row, by the 'list detail' setting."""
		try:
			detail = conf()["listDetail"]
		except Exception:
			detail = "full"
		cols = ["name"]
		if detail in ("full", "short"):
			cols.append("type")
		if detail == "full":
			cols += ["size", "modified"]
		if withLocation:
			cols.append("location")
		return cols

	def _setColumns(self, cols):
		titles = {"name": (L("ชื่อ", "Name"), 260), "type": (L("ประเภท", "Type"), 130),
			"size": (L("ขนาด", "Size"), 90), "modified": (L("แก้ไขล่าสุด", "Modified"), 140),
			"location": (L("ตำแหน่ง", "Location"), 220)}
		self.list.ClearAll()
		for i, col in enumerate(cols):
			title, width = titles[col]
			self.list.InsertColumn(i, title, width=width)

	def _cell(self, item, col):
		if col == "type":
			return item.kind()
		if col == "size":
			return "" if (item.isDir or item.isGoogleNative) else backend.formatSize(item.size)
		if col == "modified":
			return backend.formatDate(item.mtime)
		if col == "location":
			if hasattr(item, "location"):
				return item.location()
			return self.accounts.crumbs(os.path.dirname(item.path))
		return item.displayName()

	def _populate(self, items, withLocation=False, selectPath=None):
		self.allItems = items
		if self.filterKey != "all":
			items = [i for i in items if features.matches(i, self.filterKey)]
		self.items = items
		cols = self._columns(withLocation)
		self.list.Freeze()
		try:
			self._setColumns(cols)
			for idx, item in enumerate(items):
				self.list.InsertItem(idx, item.displayName())
				for c, col in enumerate(cols[1:], start=1):
					self.list.SetItem(idx, c, self._cell(item, col))
		finally:
			self.list.Thaw()
		target = 0
		if selectPath:
			norm = os.path.normcase(selectPath)
			for idx, item in enumerate(items):
				if os.path.normcase(item.path) == norm:
					target = idx
					break
		if items:
			self.list.Focus(target)
			self.list.Select(target)

	def browse(self, path, selectPath=None, focusList=True, announce=True):
		try:
			items = backend.sortItems(backend.listDir(path), self.sortKey, self.sortReverse)
		except OSError as e:
			feedback.error(L("เปิดโฟลเดอร์ไม่ได้: ", "Cannot open folder: ") + str(e.strerror or e))
			return
		self._generation += 1
		owner = self.accounts.forPath(path)
		if owner:
			self._useAccount(owner)
		self.mode = "browse"
		self.currentDir = path
		self.plugin.lastFolder = path
		section = self.layout.sectionFor(path)
		if section:
			self._selectChoice(section.key)
		self.locationText.SetValue(self.layout.crumbs(path) + self._filterSuffix())
		self._populate(items, selectPath=selectPath)
		self.recordLocation({"account": self.layout.key, "path": path})
		if focusList:
			self.list.SetFocus()
		if announce:
			name = self.layout.crumbs(path).split(" > ")[-1]
			if self.items:
				msg = L("%s, %d รายการ", "%s, %d items") % (name, len(self.items))
			elif items:
				msg = L("%s, ไม่มีรายการตรงกับตัวกรอง", "%s, nothing matches the filter") % name
			else:
				msg = L("%s, โฟลเดอร์ว่าง", "%s, empty folder") % name
			if len(self.accounts) > 1 and self._announcedAccount != self.layout.key:
				msg = L("บัญชี ", "Account ") + self.layout.name + ", " + msg
			self._announcedAccount = self.layout.key
			wx.CallLater(200, ui.message, msg)

	@apiAware
	def refresh(self):
		if self.mode == "browse" and self.currentDir:
			focused = self.focusedItem()
			self.browse(self.currentDir, selectPath=focused.path if focused else None, announce=False)
		elif self.mode == "recent":
			self.showRecent()

	def _runScan(self, startMsg, work, onResult):
		"""Run a slow scan (search / recent) in a thread and show results."""
		self._generation += 1
		gen = self._generation
		feedback.notify(startMsg, "start")

		def cancelled():
			return gen != self._generation or CommanderDialog.instance is not self

		def worker():
			try:
				result = work(cancelled)
			except Exception as e:
				result = e
			if not cancelled():
				wx.CallAfter(onResult, gen, result)

		threading.Thread(target=worker, daemon=True).start()

	@apiAware
	def showRecent(self, focusList=True):
		roots = [s.path for s in self.layout.sections]
		count = conf()["recentCount"]
		if self.mode == "browse":
			self.returnDir = self.currentDir

		def done(gen, result):
			if gen != self._generation or isinstance(result, Exception):
				return
			self.mode = "recent"
			self._selectChoice("recent")
			text = L("ไฟล์ที่แก้ไขล่าสุด", "Recently modified files")
			if len(self.accounts) > 1:
				text += L(" ในบัญชี ", " in account ") + self.layout.name
			self.locationText.SetValue(text)
			self._populate(result, withLocation=True)
			if focusList:
				self.list.SetFocus()
			wx.CallLater(200, feedback.notify, L("ไฟล์ล่าสุด %d รายการ", "%d recent files") % len(result), "success")

		self._runScan(
			L("กำลังรวบรวมไฟล์ล่าสุด", "Collecting recent files"),
			lambda cancelled: backend.recent(roots, cancelled, count),
			done,
		)

	@apiAware
	def searchDialog(self, allAccounts=False):
		if allAccounts:
			prompt = L("ค้นหาชื่อไฟล์หรือโฟลเดอร์ในทุกบัญชี:", "Search file or folder names in all accounts:")
		else:
			prompt = L("ค้นหาชื่อไฟล์หรือโฟลเดอร์:", "Search file or folder names:")
		with wx.TextEntryDialog(self, prompt, L("ค้นหา", "Search")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			query = d.GetValue().strip()
		if not query:
			return
		if self.mode == "browse" and self.currentDir:
			self.returnDir = self.currentDir
		if allAccounts:
			roots = [s.path for lay in self.accounts for s in lay.sections]
		elif self.mode == "browse" and self.currentDir:
			section = self.layout.sectionFor(self.currentDir)
			roots = [section.path] if section else [s.path for s in self.layout.sections]
		else:
			roots = [s.path for s in self.layout.sections]

		def done(gen, result):
			if gen != self._generation or isinstance(result, Exception):
				return
			self.mode = "search"
			self.locationText.SetValue(L("ผลการค้นหา: ", "Search results: ") + query)
			self._populate(result, withLocation=True)
			self.list.SetFocus()
			if result:
				wx.CallLater(200, feedback.notify, L("พบ %d รายการ", "Found %d items") % len(result), "success")
			else:
				wx.CallLater(200, feedback.notify, L("ไม่พบ \"%s\"", "Nothing found for \"%s\"") % query, "empty")

		self._runScan(
			L("กำลังค้นหา ", "Searching for ") + query,
			lambda cancelled: backend.search(roots, query, cancelled),
			done,
		)

	# ------------------------------------------------------------ selection

	def focusedItem(self):
		idx = self.list.GetFocusedItem()
		if 0 <= idx < len(self.items):
			return self.items[idx]
		return None

	def selectedItems(self):
		result = []
		idx = self.list.GetFirstSelected()
		while idx != -1:
			if idx < len(self.items):
				result.append(self.items[idx])
			idx = self.list.GetNextSelected(idx)
		if not result:
			item = self.focusedItem()
			if item:
				result.append(item)
		return result

	def _requireItem(self):
		item = self.focusedItem()
		if not item:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
		else:
			self.plugin.lastItemPath = item.path
		return item

	def _requireBrowse(self):
		if self.mode != "browse" or not self.currentDir:
			feedback.say(L("ทำได้เฉพาะเมื่ออยู่ในโฟลเดอร์ กด Backspace เพื่อกลับไปที่โฟลเดอร์",
				"Only available inside a folder. Press Backspace to return to a folder"))
			return False
		return True

	# ------------------------------------------------------------ commands

	def onActivate(self, evt):
		self.openSelected()

	@apiAware
	def openSelected(self):
		item = self._requireItem()
		if not item:
			return
		if item.isDir:
			if self.mode != "browse":
				self.returnDir = None
			self.browse(item.path)
			return
		try:
			os.startfile(item.path)
			feedback.notify(L("กำลังเปิด ", "Opening ") + item.displayName(), "open")
		except OSError as e:
			feedback.error(L("เปิดไฟล์ไม่ได้: ", "Cannot open file: ") + str(e.strerror or e))

	@apiAware
	def goUp(self):
		if self.mode != "browse":
			target = self.returnDir or (self.layout.sections[0].path if self.layout.sections else None)
			if target:
				self.browse(target)
			return
		section = self.layout.sectionFor(self.currentDir)
		if section and os.path.normcase(os.path.abspath(section.path)) == os.path.normcase(os.path.abspath(self.currentDir)):
			feedback.play("empty")
			feedback.say(L("อยู่ระดับบนสุดของ ", "Already at the top of ") + section.label)
			return
		parent = os.path.dirname(self.currentDir.rstrip("\\/"))
		self.browse(parent, selectPath=self.currentDir)

	@apiAware
	def goToContainingFolder(self):
		item = self._requireItem()
		if not item:
			return
		self.returnDir = None
		self.browse(os.path.dirname(item.path), selectPath=item.path)

	@apiAware
	def rename(self):
		if not self._requireBrowse():
			return
		item = self._requireItem()
		if not item:
			return
		ext = item.ext if item.isGoogleNative else ""
		with wx.TextEntryDialog(self, L("ชื่อใหม่:", "New name:"), L("เปลี่ยนชื่อ", "Rename"),
				value=item.displayName()) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			newName = d.GetValue().strip()
		if not newName or newName == item.displayName():
			return
		if not backend.isValidName(newName):
			feedback.error(L("ชื่อมีอักขระที่ใช้ไม่ได้: ", "The name contains invalid characters: ") + backend.INVALID_CHARS)
			return
		newPath = os.path.join(os.path.dirname(item.path), newName + ext)
		if os.path.exists(newPath):
			feedback.error(L("มีชื่อนี้อยู่แล้ว", "That name already exists"))
			return
		try:
			os.rename(item.path, newPath)
		except OSError as e:
			feedback.error(L("เปลี่ยนชื่อไม่ได้: ", "Cannot rename: ") + str(e.strerror or e))
			return
		oldPath = item.path
		self.plugin.undoStack.push(L("เปลี่ยนชื่อเป็น ", "rename to ") + newName, lambda: os.rename(newPath, oldPath))
		self.browse(self.currentDir, selectPath=newPath, announce=False)
		feedback.notify(L("เปลี่ยนชื่อเป็น ", "Renamed to ") + newName, "success")

	@apiAware
	def newFolder(self):
		if not self._requireBrowse():
			return
		with wx.TextEntryDialog(self, L("ชื่อโฟลเดอร์ใหม่:", "New folder name:"),
				L("โฟลเดอร์ใหม่", "New folder"), value=L("โฟลเดอร์ใหม่", "New folder")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			name = d.GetValue().strip()
		if not backend.isValidName(name):
			feedback.error(L("ชื่อมีอักขระที่ใช้ไม่ได้: ", "The name contains invalid characters: ") + backend.INVALID_CHARS)
			return
		path = backend.uniquePath(self.currentDir, name)
		try:
			os.mkdir(path)
		except OSError as e:
			feedback.error(L("สร้างโฟลเดอร์ไม่ได้: ", "Cannot create folder: ") + str(e.strerror or e))
			return
		self.plugin.undoStack.push(L("สร้างโฟลเดอร์ ", "create folder ") + os.path.basename(path), lambda: os.rmdir(path))
		self.browse(self.currentDir, selectPath=path, announce=False)
		feedback.notify(L("สร้างโฟลเดอร์ ", "Created folder ") + os.path.basename(path), "success")

	@apiAware
	def delete(self):
		items = self.selectedItems()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		if len(items) == 1:
			what = items[0].displayName()
		else:
			what = L("%d รายการ", "%d items") % len(items)
		if conf()["confirmDelete"]:
			msg = L(
				"ลบ %s?\nรายการจะไปอยู่ในถังขยะของ Google Drive และกู้คืนได้ภายใน 30 วัน",
				"Delete %s?\nItems go to the Google Drive trash and can be restored within 30 days",
			) % what
			if not compat.ask(msg, L("ยืนยันการลบ", "Confirm delete"), self):
				return
		self.plugin.transfers.enqueue(Job(
			"delete", [i.path for i in items], label=L("ลบ ", "Delete ") + what,
			onDone=lambda job: self._afterJob(),
		))

	@apiAware
	def copyOrCut(self, cut):
		items = self.selectedItems()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		self.plugin.clipboard = ([i.path for i in items], cut)
		self.plugin.clipboardKind = "local"
		from . import winclip
		plugin = self.plugin
		n = len(items)
		what = items[0].displayName() if n == 1 else (L("%d รายการ", "%d items") % n)
		big = any(i.isDir or i.size > PRECOPY_BYTES for i in items)
		if big and not cut:
			# Large files on the Google Drive virtual drive: File Explorer would stream them from the
			# cloud while pasting and stop responding, freezing NVDA with it. Copy them to this
			# computer first and put the local copy on the clipboard.
			plugin.clipSeq = winclip.sequence()
			feedback.notify(L("คัดลอก %s กำลังเตรียมไฟล์ให้วางใน File Explorer รอฟังคำว่า พร้อมวาง",
				"Copied %s; preparing it for File Explorer, wait for ready to paste") % what, "start")
			self._prepareLocalForExplorer([i.path for i in items], what)
			return
		winclip.setFilesAsync([i.path for i in items], cut, lambda seq: setattr(plugin, "clipSeq", seq))
		hint = L(" วางได้ทั้งใน Drive Commander และ File Explorer", ", ready to paste here or in File Explorer")
		if cut:
			feedback.notify(L("ตัด ", "Cut ") + what + hint, "success")
		else:
			feedback.notify(L("คัดลอก ", "Copied ") + what + hint, "success")

	def _prepareLocalForExplorer(self, paths, what):
		import tempfile
		import time
		from . import winclip
		plugin = self.plugin
		target = os.path.join(tempfile.gettempdir(), "DriveAssist", "clipboard", time.strftime("%Y%m%d-%H%M%S"))
		os.makedirs(target, exist_ok=True)
		clipKey = plugin.clipboard

		def done(job):
			if job.cancelled or job.errors or plugin.clipboard is not clipKey:
				return  # failed, cancelled, or something else was copied meanwhile
			copies = [os.path.join(target, name) for name in sorted(os.listdir(target))]

			def ready(seq):
				if seq is None:
					return
				plugin.clipSeq = seq
				feedback.notify(L(
					"%s พร้อมวางใน File Explorer แล้ว กด Ctrl+V ในโฟลเดอร์ที่ต้องการ",
					"%s is ready to paste in File Explorer: press Ctrl+V in any folder") % what, "success")

			winclip.setFilesAsync(copies, False, ready)

		plugin.transfers.enqueue(Job("copy", paths, target, label=L("เตรียมวาง ", "Preparing to paste ") + what, onDone=done))

	@apiAware
	def paste(self):
		if not self._requireBrowse():
			return
		from . import winclip
		# The clipboard is read on a background thread; continue when it answers
		winclip.externalFilesAsync(self.plugin, self._pasteWith)

	def _pasteWith(self, external):
		if not self or self.apiView is not None or self.mode != "browse":
			return
		external, externalCut = external
		from . import winclip
		if external:
			# Files copied in File Explorer (or elsewhere) after DriveAssist's own Ctrl+C
			self.plugin.clipboard = (external, externalCut)
			self.plugin.clipboardKind = "local"
			self.plugin.clipSeq = winclip.sequence()
		apiClip = getattr(self.plugin, "apiClipboard", None)
		if getattr(self.plugin, "clipboardKind", None) == "api" and apiClip:
			from .apiView import enqueueDownload
			_key, items, _cut, client = apiClip
			enqueueDownload(self.plugin, client, items, self.currentDir, onDone=lambda job: self._afterJob())
			return
		clip = self.plugin.clipboard
		if not clip:
			feedback.say(L("ยังไม่ได้คัดลอกหรือตัดรายการใด", "Nothing has been copied or cut"))
			return
		paths, cut = clip
		paths = [p for p in paths if os.path.exists(p)]
		if not paths:
			feedback.error(L("ไม่พบรายการที่คัดลอกไว้แล้ว", "The copied items no longer exist"))
			self.plugin.clipboard = None
			return
		what = os.path.basename(paths[0]) if len(paths) == 1 else (L("%d รายการ", "%d items") % len(paths))
		dest = self.currentDir
		label = (L("ย้าย ", "Move ") if cut else L("คัดลอก ", "Copy ")) + what
		srcAccount = self.accounts.forPath(paths[0])
		if srcAccount and srcAccount.key != self.layout.key:
			label += L(" จากบัญชี %s", " from account %s") % srcAccount.name
			if cut:
				feedback.say(L(
					"ย้ายข้ามบัญชี: ไฟล์จะถูกคัดลอกไปบัญชีนี้แล้วลบจากบัญชีเดิม เจ้าของไฟล์จะเปลี่ยนเป็นบัญชีนี้",
					"Moving between accounts: files are copied here and then deleted from the other account; this account becomes the owner",
				))
		def done(job):
			if cut and job.results:
				moves = list(job.results)

				def moveBack():
					for src, dst in reversed(moves):
						os.rename(dst, src)

				self.plugin.undoStack.push(label, moveBack)
			self._afterJob()

		self.plugin.transfers.enqueue(Job("move" if cut else "copy", paths, dest, label=label, onDone=done))
		if cut:
			self.plugin.clipboard = None

	@apiAware
	def uploadDialog(self):
		if not self._requireBrowse():
			return
		with wx.FileDialog(self, L("เลือกไฟล์ที่จะอัปโหลด", "Choose files to upload"),
				style=wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			paths = d.GetPaths()
		self.uploadPaths(paths, self.currentDir)

	@apiAware
	def uploadFolderDialog(self):
		if not self._requireBrowse():
			return
		with wx.DirDialog(self, L("เลือกโฟลเดอร์ที่จะอัปโหลด", "Choose a folder to upload")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			path = d.GetPath()
		self.uploadPaths([path], self.currentDir)

	def uploadPaths(self, paths, dest):
		what = os.path.basename(paths[0]) if len(paths) == 1 else (L("%d รายการ", "%d items") % len(paths))
		self.plugin.transfers.enqueue(Job("copy", paths, dest, label=L("อัปโหลด ", "Upload ") + what,
			onDone=lambda job: self._afterJob()))

	@apiAware
	def download(self):
		items = self.selectedItems()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		native = [i for i in items if i.isGoogleNative]
		items = [i for i in items if not i.isGoogleNative]
		if native and not items:
			feedback.say(L(
				"ไฟล์ Google เอกสาร ชีต หรือสไลด์ ดาวน์โหลดจากโหมดนี้ไม่ได้ กด Ctrl+L เพื่อคัดลอกลิงก์ หรือ Ctrl+O เพื่อเปิดในเบราว์เซอร์",
				"Google Docs, Sheets and Slides cannot be downloaded in this mode. Press Ctrl+L to copy the link or Ctrl+O to open it in the browser",
			))
			return
		dest = backend.downloadsFolder()
		what = items[0].displayName() if len(items) == 1 else (L("%d รายการ", "%d items") % len(items))
		label = L("ดาวน์โหลด ", "Download ") + what
		self.plugin.transfers.enqueue(Job("copy", [i.path for i in items], dest, label=label))
		if native:
			feedback.say(L("ข้ามไฟล์ Google %d รายการที่ดาวน์โหลดไม่ได้", "Skipped %d Google files that cannot be downloaded") % len(native))

	def chooseDownloadFolder(self):
		"""Ask where to download; the last choice is remembered."""
		from . import state
		start = state.get("downloadFolder") or backend.downloadsFolder()
		with wx.DirDialog(self, L("ดาวน์โหลดไปที่โฟลเดอร์:", "Download to folder:"), defaultPath=start) as d:
			if d.ShowModal() != wx.ID_OK:
				return None
			path = d.GetPath()
		state.set("downloadFolder", path)
		return path

	@apiAware
	def downloadTo(self):
		items = self.selectedItems()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		native = [i for i in items if i.isGoogleNative]
		items = [i for i in items if not i.isGoogleNative]
		if not items:
			feedback.say(L(
				"ไฟล์ Google เอกสาร ชีต หรือสไลด์ ดาวน์โหลดจากโหมดนี้ไม่ได้ ใช้บัญชีออนไลน์ หรือ Ctrl+O เพื่อเปิดในเบราว์เซอร์",
				"Google Docs, Sheets and Slides cannot be downloaded in this mode. Use an online account, or Ctrl+O to open it in the browser"))
			return
		dest = self.chooseDownloadFolder()
		if not dest:
			return
		what = items[0].displayName() if len(items) == 1 else (L("%d รายการ", "%d items") % len(items))
		self.plugin.transfers.enqueue(Job("copy", [i.path for i in items], dest,
			label=L("ดาวน์โหลด %s ไปที่ %s", "Download %s to %s") % (what, os.path.basename(dest) or dest)))
		if native:
			feedback.say(L("ข้ามไฟล์ Google %d รายการที่ดาวน์โหลดไม่ได้", "Skipped %d Google files that cannot be downloaded") % len(native))

	@apiAware
	def copyLink(self):
		item = self._requireItem()
		if not item:
			return
		link = backend.googleLink(item)
		if not link:
			self.handoffToWeb(item, "C", L("คัดลอกลิงก์", "copy the link"))
			return
		api.copyToClip(link)
		self.plugin.lastLink = link
		feedback.notify(L("คัดลอกลิงก์ของ ", "Copied link to ") + item.displayName(), "success")

	@apiAware
	def openInBrowser(self):
		item = self._requireItem()
		if not item:
			return
		link = backend.googleLink(item)
		if link:
			os.startfile(backend.withAccount(link, self._emailFor(item)))
			feedback.notify(L("เปิด ", "Opening ") + item.displayName() + L(" ในเบราว์เซอร์", " in the browser"), "open")
			return
		os.startfile(backend.webSearchLink(item, self._emailFor(item)))
		feedback.notify(L(
			"เปิดหน้าค้นหาชื่อนี้ใน Google Drive บนเว็บ",
			"Opening a Google Drive web search for this name",
		), "open")

	def _emailFor(self, item):
		lay = self.accounts.forPath(item.path) or self.layout
		return lay.email

	def handoffToWeb(self, item, layerKey, actionName):
		"""Open the file on the Drive website (right account) and explain the next key to press."""
		os.startfile(backend.webSearchLink(item, self._emailFor(item)))
		feedback.play("open")
		msg = L(
			"เปิด %s บนเว็บ Google Drive เพื่อ%s เมื่อหน้าเว็บโหลดเสร็จ กด NVDA+Shift+G ตามด้วย 2 เพื่อไปที่รายการไฟล์ "
			"เลือกไฟล์ แล้วกด NVDA+Shift+G ตามด้วย %s",
			"Opening %s on the Google Drive website to %s. When the page has loaded, press NVDA+Shift+G then 2 "
			"to reach the items list, select the file, then press NVDA+Shift+G then %s",
		) % (item.displayName(), actionName, layerKey)
		wx.CallLater(600, feedback.say, msg)

	@apiAware
	def share(self):
		item = self._requireItem()
		if item:
			self.handoffToWeb(item, "E", L("แชร์", "share it"))

	@apiAware
	def info(self):
		item = self._requireItem()
		if not item:
			return
		parts = [item.displayName(), item.kind()]
		if item.isDir:
			try:
				parts.append(L("มี %d รายการ", "contains %d items") % len(backend.listDir(item.path)))
			except OSError:
				pass
		elif not item.isGoogleNative:
			parts.append(L("ขนาด ", "size ") + backend.formatSize(item.size))
		parts.append(L("แก้ไขล่าสุด ", "modified ") + backend.formatDate(item.mtime))
		if item.ctime:
			parts.append(L("สร้างเมื่อ ", "created ") + backend.formatDate(item.ctime))
		parts.append(L("อยู่ที่ ", "in ") + self.accounts.crumbs(os.path.dirname(item.path)))
		if item.isGoogleNative:
			parts.append(L("มีลิงก์ กด Ctrl+L เพื่อคัดลอก", "has a link, press Ctrl+L to copy"))
		feedback.say(", ".join(parts))

	@apiAware
	def reportLocation(self):
		feedback.say(self.locationText.GetValue())

	@apiAware
	def setSort(self, key):
		if self.sortKey == key:
			self.sortReverse = not self.sortReverse
		else:
			self.sortKey = key
			self.sortReverse = key in ("date", "size")
		names = {"name": L("ชื่อ", "name"), "date": L("วันที่", "date"),
			"size": L("ขนาด", "size"), "type": L("ประเภท", "type")}
		order = L("มากไปน้อย", "descending") if self.sortReverse else L("น้อยไปมาก", "ascending")
		if self.mode == "browse":
			self.refresh()
		else:
			focused = self.focusedItem()
			self._populate(backend.sortItems(getattr(self, "allItems", self.items), self.sortKey, self.sortReverse), withLocation=True,
				selectPath=focused.path if focused else None)
		feedback.say(L("เรียงตาม", "Sorted by ") + names[key] + " " + order)

	def selectAll(self):
		for idx in range(self.list.GetItemCount()):
			self.list.Select(idx)
		feedback.say(L("เลือกทั้งหมด %d รายการ", "Selected all %d items") % self.list.GetItemCount())

	@apiAware
	def toggleStar(self):
		self._onlineOnly(L("การติดดาว", "Starring"))

	@apiAware
	def exportDialog(self):
		self._onlineOnly("Export")

	@apiAware
	def readContent(self):
		item = self._requireItem()
		if not item:
			return
		ext = item.ext
		from .backend_api import TEXT_EXTS, OCR_EXTS
		if not item.isDir and ext in TEXT_EXTS and item.size <= 2 * 1024 * 1024:
			from . import reader
			with open(item.path, "rb") as f:
				reader.show(item.displayName(), reader.forFile(item.name, f.read()))
			return
		if not item.isDir and ext in OCR_EXTS:
			feedback.say(L("ไฟล์นี้เป็นภาพหรือ PDF กด Ctrl+Shift+O เพื่ออ่านด้วย OCR",
				"This is an image or PDF. Press Ctrl+Shift+O to read it with OCR"))
			return
		self._onlineOnly(L("การอ่านเนื้อหาเอกสาร Google", "Reading Google document content"))

	@apiAware
	def ocr(self, keep=False):
		item = self._requireItem()
		if not item:
			return
		from .backend_api import OCR_EXTS
		if item.isDir or item.ext not in OCR_EXTS:
			feedback.say(L("OCR ใช้กับไฟล์ PDF และรูปภาพ", "OCR works with PDF and image files"))
			return
		self.plugin.ocrLocalFile(item.path, keepIn=self.currentDir if keep else None,
			onDone=(lambda: self._afterJob()) if keep else None)

	def ocrKeep(self):
		self.ocr(keep=True)

	@apiAware
	def comments(self):
		self._onlineOnly(L("ความคิดเห็นในเอกสาร", "Document comments"))

	@apiAware
	def revisions(self):
		self._onlineOnly(L("ประวัติเวอร์ชัน", "Version history"))

	@apiAware
	def sendToBraille(self):
		item = self._requireItem()
		if not item or item.isDir:
			return
		if item.isGoogleNative:
			self._onlineOnly(L("การส่ง Google เอกสารไปแปลอักษรเบรลล์", "Sending Google Docs for braille"))
			return
		from . import braille
		braille.translate(item.path, outDir=braille.workFolder())

	@apiAware
	def restore(self):
		self._onlineOnly(L("การกู้คืนจากถังขยะ", "Restoring from the trash"))

	def _onlineOnly(self, what):
		feedback.say(L(
			"%s ใช้ได้กับบัญชีออนไลน์ (Login ผ่าน DriveAssist) กด Ctrl+Tab เพื่อสลับบัญชี หรือ NVDA+Shift+G แล้ว Shift+A เพื่อเพิ่มบัญชี",
			"%s works with online accounts (signed in through DriveAssist). Press Ctrl+Tab to switch, or NVDA+Shift+G then Shift+A to add one",
		) % what)

	# ------------------------------------------------------------ history, filter, favourites, undo, new files

	def _filterSuffix(self):
		if self.filterKey == "all":
			return ""
		return L(" (กรอง: %s)", " (filter: %s)") % features.filterLabel(self.filterKey)

	def recordLocation(self, entry):
		if self._restoring:
			self._restoring = False
			return
		if 0 <= self.historyIndex < len(self.history) and self.history[self.historyIndex] == entry:
			return
		del self.history[self.historyIndex + 1:]
		self.history.append(entry)
		del self.history[:-50]
		self.historyIndex = len(self.history) - 1

	def goBack(self):
		self._goHistory(-1)

	def goForward(self):
		self._goHistory(1)

	def _goHistory(self, step):
		target = self.historyIndex + step
		if not (0 <= target < len(self.history)):
			feedback.play("empty")
			feedback.say(L("ไม่มีตำแหน่งก่อนหน้า", "No earlier location") if step < 0 else L("ไม่มีตำแหน่งถัดไป", "No later location"))
			return
		entry = self.history[target]
		layout = self.accounts.byKey(entry["account"])
		if layout is None:
			feedback.error(L("ไม่พบบัญชีของตำแหน่งนั้นแล้ว", "That location's account is no longer available"))
			return
		self.historyIndex = target
		self._restoring = True
		self._useAccount(layout)
		if "path" in entry:
			if os.path.isdir(entry["path"]):
				self.browse(entry["path"])
			else:
				self._restoring = False
				feedback.error(L("โฟลเดอร์นั้นไม่มีแล้ว", "That folder no longer exists"))
		elif self.apiView is not None:
			self.apiView.stack = copy.deepcopy(entry["stack"])
			self.apiView.refresh()

	def chooseFilter(self):
		labels = [L(th, en) for _k, th, en, _m, _e in features.FILTERS]
		keys = [k for k, *_rest in features.FILTERS]
		with wx.SingleChoiceDialog(self, L("แสดงเฉพาะ:", "Show only:"), L("กรองตามประเภท", "Filter by type"), labels) as d:
			d.SetSelection(keys.index(self.filterKey))
			if d.ShowModal() != wx.ID_OK:
				return
			self.filterKey = keys[d.GetSelection()]
		focused = self.focusedItem()
		top = self.apiView._top() if self.apiView is not None else None
		withLocation = (self.mode in ("recent", "search")) or bool(top and top["kind"] != "folder" and top.get("key") != "shared")
		self._populate(getattr(self, "allItems", self.items), withLocation=withLocation,
			selectPath=focused.path if focused else None)
		text = self.locationText.GetValue().split(" (")[0]
		self.locationText.SetValue(text + self._filterSuffix())
		self.list.SetFocus()
		feedback.say(L("%s, %d รายการ", "%s, %d items") % (features.filterLabel(self.filterKey), len(self.items)))

	def _favoriteEntry(self):
		"""The focused folder, or the folder being shown."""
		item = self.focusedItem()
		if self.apiView is not None:
			view = self.apiView
			if item is not None and item.isDir:
				return {"account": self.layout.key, "id": item.targetId, "driveId": item.driveId, "name": item.name,
					"label": "%s > %s" % (self.layout.name, item.name)}
			folder = view._currentFolder()
			if folder:
				name = folder.get("name") or self.layout.section("my").label
				return {"account": self.layout.key, "id": folder["id"], "driveId": folder.get("driveId"), "name": name,
					"label": view._crumbs() or name}
			return None
		path = item.path if (item is not None and item.isDir) else (self.currentDir if self.mode == "browse" else None)
		if not path:
			return None
		return {"account": self.layout.key, "path": path, "name": os.path.basename(path.rstrip("\\/")) or path,
			"label": self.accounts.crumbs(path)}

	def toggleFavorite(self):
		entry = self._favoriteEntry()
		if not entry:
			feedback.say(L("เลือกโฟลเดอร์ หรือเข้าไปในโฟลเดอร์ก่อน", "Select a folder or open one first"))
			return
		if features.toggleFavorite(entry):
			feedback.notify(L("เพิ่ม %s ในโฟลเดอร์โปรดแล้ว", "Added %s to favourites") % entry["name"], "success")
		else:
			feedback.notify(L("เอา %s ออกจากโฟลเดอร์โปรดแล้ว", "Removed %s from favourites") % entry["name"], "success")

	def showFavorites(self):
		favs = features.favorites()
		if not favs:
			feedback.say(L("ยังไม่มีโฟลเดอร์โปรด กด Ctrl+K ที่โฟลเดอร์เพื่อเพิ่ม", "No favourites yet. Press Ctrl+K on a folder to add it"))
			return
		with wx.SingleChoiceDialog(self, L("ไปที่โฟลเดอร์โปรด:", "Go to favourite:"), L("โฟลเดอร์โปรด", "Favourites"),
				[f.get("label") or f.get("name", "") for f in favs]) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			fav = favs[d.GetSelection()]
		self.openFavorite(fav)

	def openFavorite(self, fav):
		layout = self.accounts.byKey(fav.get("account"))
		if layout is None:
			feedback.error(L("ไม่พบบัญชีของโฟลเดอร์โปรดนี้", "This favourite's account is not available"))
			return
		self._useAccount(layout)
		if fav.get("path"):
			if os.path.isdir(fav["path"]):
				self.browse(fav["path"])
			else:
				feedback.error(L("โฟลเดอร์นี้ไม่มีแล้ว", "This folder no longer exists"))
		elif self.apiView is not None:
			self.openApiFolder(fav["id"], fav.get("name", ""), fav.get("driveId"))

	def openApiFolder(self, folderId, name, driveId=None, selectId=None):
		view = self.apiView
		if view is None:
			return
		label = self.layout.section("my").label
		view.stack = [{"kind": "section", "key": "my", "label": label},
			{"kind": "folder", "id": folderId, "name": "" if folderId == "root" else name, "driveId": driveId}]
		view._loadFolder(selectId=selectId)

	def undo(self):
		self.plugin.undoStack.undo(onDone=lambda: self.refresh() if self else None)

	@apiAware
	def newGoogleFile(self):
		kinds = self._chooseGoogleKind()
		if not kinds:
			return
		_mime, urlPart, label = kinds
		url = backend.withAccount("https://docs.google.com/%s/create" % urlPart, self.layout.email)
		os.startfile(url)
		feedback.notify(L(
			"กำลังสร้าง %s ใหม่ในเบราว์เซอร์ ไฟล์จะอยู่ที่ระดับบนสุดของไดรฟ์ของฉัน",
			"Creating a new %s in the browser; it will be at the top level of My Drive") % label, "open")

	def _chooseGoogleKind(self):
		options = [
			("application/vnd.google-apps.document", "document", L("Google เอกสาร", "Google Doc")),
			("application/vnd.google-apps.spreadsheet", "spreadsheets", L("Google ชีต", "Google Sheet")),
			("application/vnd.google-apps.presentation", "presentation", L("Google สไลด์", "Google Slides")),
			("application/vnd.google-apps.form", "forms", L("Google ฟอร์ม", "Google Form")),
		]
		with wx.SingleChoiceDialog(self, L("สร้างไฟล์ใหม่:", "Create a new file:"), L("สร้างไฟล์ Google", "New Google file"),
				[o[2] for o in options]) as d:
			if d.ShowModal() != wx.ID_OK:
				return None
			return options[d.GetSelection()]

	def notYet(self, what):
		feedback.say(L("%s จะมาในระยะถัดไป (Web Helper หรือโหมด API)",
			"%s comes in a later phase (Web Helper or API mode)") % what)

	def showHelp(self):
		compat.browseable(keyHelpText(), L("ช่วยเหลือ DriveAssist", "DriveAssist help"))

	def _afterJob(self):
		if CommanderDialog.instance is self:
			self.refresh()

	# ------------------------------------------------------------ menu & keys

	def _menuEntries(self):
		return [
			(L("เปิด\tEnter", "Open\tEnter"), self.openSelected),
			(L("ขึ้นไประดับบน\tBackspace", "Up one level\tBackspace"), self.goUp),
			(L("ไปยังโฟลเดอร์ที่เก็บ\tCtrl+G", "Go to containing folder\tCtrl+G"), self.goToContainingFolder),
			None,
			(L("ย้อนกลับ\tAlt+ซ้าย", "Back\tAlt+Left"), self.goBack),
			(L("ไปข้างหน้า\tAlt+ขวา", "Forward\tAlt+Right"), self.goForward),
			(L("โฟลเดอร์โปรด...\tCtrl+J", "Favourites...\tCtrl+J"), self.showFavorites),
			(L("เพิ่ม/เอาออกจากโฟลเดอร์โปรด\tCtrl+K", "Add to / remove from favourites\tCtrl+K"), self.toggleFavorite),
			(L("กรองตามประเภท...\tAlt+T", "Filter by type...\tAlt+T"), self.chooseFilter),
			None,
			(L("ค้นหา\tCtrl+F", "Search\tCtrl+F"), self.searchDialog),
			(L("ค้นหาทุกบัญชี\tCtrl+Shift+F", "Search all accounts\tCtrl+Shift+F"), lambda: self.searchDialog(True)),
			(L("ไฟล์ล่าสุด\tAlt+3", "Recent files\tAlt+3"), lambda: self.openSection("recent")),
			None,
			(L("บัญชีถัดไป\tCtrl+Tab", "Next account\tCtrl+Tab"), lambda: self.cycleAccount(1)),
			(L("บัญชีก่อนหน้า\tCtrl+Shift+Tab", "Previous account\tCtrl+Shift+Tab"), lambda: self.cycleAccount(-1)),
			(L("เลือกบัญชี...\tCtrl+Shift+A", "Choose account...\tCtrl+Shift+A"), self.chooseAccount),
			(L("บอกบัญชีปัจจุบัน\tCtrl+Shift+I", "Report current account\tCtrl+Shift+I"), self.reportAccount),
			(L("จัดการบัญชี Google...", "Manage Google accounts..."), self.plugin.showAccounts),
			None,
			(L("เลิกทำ\tCtrl+Z", "Undo\tCtrl+Z"), self.undo),
			(L("สร้างไฟล์ Google ใหม่...\tCtrl+N", "New Google file...\tCtrl+N"), self.newGoogleFile),
			(L("โฟลเดอร์ใหม่\tCtrl+Shift+N", "New folder\tCtrl+Shift+N"), self.newFolder),
			(L("เปลี่ยนชื่อ\tF2", "Rename\tF2"), self.rename),
			(L("ลบ\tDelete", "Delete\tDelete"), self.delete),
			(L("คัดลอก\tCtrl+C", "Copy\tCtrl+C"), lambda: self.copyOrCut(False)),
			(L("ตัด\tCtrl+X", "Cut\tCtrl+X"), lambda: self.copyOrCut(True)),
			(L("วาง\tCtrl+V", "Paste\tCtrl+V"), self.paste),
			None,
			(L("อัปโหลดไฟล์...\tCtrl+U", "Upload files...\tCtrl+U"), self.uploadDialog),
			(L("อัปโหลดโฟลเดอร์...", "Upload folder..."), self.uploadFolderDialog),
			(L("ดาวน์โหลดไปที่โฟลเดอร์ดาวน์โหลด\tCtrl+D", "Download to the Downloads folder\tCtrl+D"), self.download),
			(L("ดาวน์โหลดไปที่โฟลเดอร์ที่เลือก...\tCtrl+Shift+D", "Download to a folder of your choice...\tCtrl+Shift+D"), self.downloadTo),
			(L("ความคืบหน้าการถ่ายโอน\tCtrl+Shift+C", "Transfer progress\tCtrl+Shift+C"),
				lambda: feedback.say(self.plugin.transfers.status())),
			(L("ยกเลิกการถ่ายโอนปัจจุบัน", "Cancel current transfer"), self.cancelTransfer),
			None,
			(L("แชร์...\tCtrl+Shift+S", "Share...\tCtrl+Shift+S"), self.share),
			(L("ติดดาว / เอาดาวออก\tCtrl+T", "Star / unstar\tCtrl+T"), self.toggleStar),
			(L("Export เป็นรูปแบบอื่น...\tCtrl+E", "Export as...\tCtrl+E"), self.exportDialog),
			(L("อ่านเนื้อหา\tCtrl+R", "Read content\tCtrl+R"), self.readContent),
			(L("กู้คืนจากถังขยะ\tCtrl+Shift+R", "Restore from trash\tCtrl+Shift+R"), self.restore),
			None,
			(L("อ่านด้วย OCR\tCtrl+Shift+O", "Read with OCR\tCtrl+Shift+O"), self.ocr),
			(L("OCR แล้วบันทึกเป็น Google เอกสาร", "OCR and save as Google Doc"), self.ocrKeep),
			(L("ความคิดเห็น...\tCtrl+M", "Comments...\tCtrl+M"), self.comments),
			(L("ประวัติเวอร์ชัน...\tCtrl+H", "Version history...\tCtrl+H"), self.revisions),
			(L("ส่งไปแปลอักษรเบรลล์\tCtrl+B", "Send for braille\tCtrl+B"), self.sendToBraille),
			(L("คัดลอกลิงก์\tCtrl+L", "Copy link\tCtrl+L"), self.copyLink),
			(L("เปิดในเบราว์เซอร์\tCtrl+O", "Open in browser\tCtrl+O"), self.openInBrowser),
			(L("รายละเอียด\tCtrl+I", "Details\tCtrl+I"), self.info),
			(L("บอกตำแหน่ง\tCtrl+P", "Report location\tCtrl+P"), self.reportLocation),
			None,
			(L("เรียงตามชื่อ", "Sort by name"), lambda: self.setSort("name")),
			(L("เรียงตามวันที่แก้ไข", "Sort by date modified"), lambda: self.setSort("date")),
			(L("เรียงตามขนาด", "Sort by size"), lambda: self.setSort("size")),
			(L("เรียงตามประเภท", "Sort by type"), lambda: self.setSort("type")),
			(L("รีเฟรช\tF5", "Refresh\tF5"), self.refresh),
			None,
			(L("ช่วยเหลือ\tF1", "Help\tF1"), self.showHelp),
		]

	def showMenu(self):
		menu = wx.Menu()
		for entry in self._menuEntries():
			if entry is None:
				menu.AppendSeparator()
				continue
			label, handler = entry
			mi = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, h=handler: h(), mi)
		self.PopupMenu(menu)
		menu.Destroy()

	def onContextMenu(self, evt):
		self.showMenu()

	def cancelTransfer(self):
		if self.plugin.transfers.cancelCurrent():
			feedback.say(L("กำลังยกเลิก", "Cancelling"))
		else:
			feedback.say(L("ไม่มีงานถ่ายโอนไฟล์ที่กำลังทำอยู่", "No file transfers in progress"))

	def onCharHook(self, evt):
		key = evt.GetKeyCode()
		ctrl = evt.ControlDown()
		alt = evt.AltDown()
		shift = evt.ShiftDown()
		inList = self.FindFocus() is self.list

		if alt and not ctrl and key == wx.WXK_LEFT:
			self.goBack()
			return
		if alt and not ctrl and key == wx.WXK_RIGHT:
			self.goForward()
			return
		if alt and not ctrl and not shift and key == ord("T"):
			self.chooseFilter()
			return
		if ctrl and not alt and key == wx.WXK_TAB:
			self.cycleAccount(-1 if shift else 1)
			return
		if alt and not ctrl and ord("1") <= key <= ord("6"):
			self.openSection(SECTION_KEYS[key - ord("1")])
			return
		if key == wx.WXK_F1 and not (ctrl or alt):
			self.showHelp()
			return
		if key == wx.WXK_F5 and not (ctrl or alt):
			self.refresh()
			feedback.play("success")
			return
		if ctrl and not alt:
			handlers = {
				ord("F"): self.searchDialog,
				ord("U"): self.uploadDialog,
				ord("D"): self.download,
				ord("L"): self.copyLink,
				ord("I"): self.info,
				ord("P"): self.reportLocation,
				ord("O"): self.openInBrowser,
				ord("G"): self.goToContainingFolder,
				ord("T"): self.toggleStar,
				ord("M"): self.comments,
				ord("H"): self.revisions,
				ord("B"): self.sendToBraille,
				ord("K"): self.toggleFavorite,
				ord("J"): self.showFavorites,
				ord("N"): self.newGoogleFile,
				ord("Z"): self.undo,
				ord("E"): self.exportDialog,
				ord("R"): self.readContent,
			}
			shiftHandlers = {
				ord("N"): self.newFolder,
				ord("D"): self.downloadTo,
				ord("F"): lambda: self.searchDialog(True),
				ord("A"): self.chooseAccount,
				ord("I"): self.reportAccount,
				ord("R"): self.restore,
				ord("O"): self.ocr,
				ord("S"): self.share,
				ord("C"): lambda: feedback.say(self.plugin.transfers.status()),
			}
			listHandlers = {
				ord("C"): lambda: self.copyOrCut(False),
				ord("X"): lambda: self.copyOrCut(True),
				ord("V"): self.paste,
				ord("A"): self.selectAll,
			}
			if shift and key in shiftHandlers:
				shiftHandlers[key]()
				return
			if not shift and key in handlers:
				handlers[key]()
				return
			if not shift and inList and key in listHandlers:
				listHandlers[key]()
				return
		if inList and not (ctrl or alt):
			if key == wx.WXK_BACK:
				self.goUp()
				return
			if key in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
				self.delete()
				return
			if key == wx.WXK_F2:
				self.rename()
				return
		evt.Skip()

	def onClose(self, evt):
		self._generation += 1
		CommanderDialog.instance = None
		self.Destroy()
