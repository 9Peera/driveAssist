# DriveAssist - Google Drive for NVDA
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import shutil

import addonHandler
import api
import globalPluginHandler
import globalVars
import gui
import ui
import wx
from scriptHandler import script

from .lang import L, conf, registerConfig

# The config spec must exist before anything reads settings
registerConfig()

from . import backend_local as backend  # noqa: E402
from . import compat  # noqa: E402
from . import feedback  # noqa: E402
from . import state  # noqa: E402
from .transfers import TransferManager, Job  # noqa: E402
from . import webHelper  # noqa: E402

try:
	addonHandler.initTranslation()
except Exception:
	pass

CATEGORY = "DriveAssist"

LAYER_GESTURES = {
	"kb:d": "layerCommander",
	"kb:m": "layerMyDrive",
	"kb:s": "layerSharedDrives",
	"kb:w": "layerSharedWithMe",
	"kb:r": "layerRecent",
	"kb:t": "layerStarred",
	"kb:f": "layerSearch",
	"kb:u": "layerUploadFromExplorer",
	"kb:p": "layerProgress",
	"kb:shift+p": "layerToggleProgress",
	"kb:q": "layerQuota",
	"kb:l": "layerCopyLink",
	"kb:a": "layerAccount",
	"kb:shift+a": "layerManageAccounts",
	"kb:shift+n": "layerNotifications",
	"kb:shift+o": "layerOcrExplorer",
	"kb:shift+f": "layerFavorites",
	"kb:h": "layerHelp",
	"kb:escape": "layerCancel",
}


def layerHelpText():
	return L(
		"คีย์ layer ของ DriveAssist\n"
		"กด NVDA+Shift+G ก่อน แล้วตามด้วย:\n\n"
		"D: เปิด Drive Commander (กลับไปโฟลเดอร์ล่าสุด)\n"
		"M: ไดรฟ์ของฉัน\n"
		"S: ไดรฟ์ที่แชร์ (Shared drives)\n"
		"W: แชร์กับฉัน (โหมด API ระยะถัดไป)\n"
		"R: ไฟล์ล่าสุด\n"
		"A: เลือกบัญชี Google Drive (เมื่อมีหลายบัญชี)\n"
		"Shift+A: จัดการบัญชี Google (เพิ่ม, Login, ลบ)\n"
		"Shift+N: รายการแจ้งเตือนไฟล์ที่แชร์มาใหม่\n"
		"Shift+O: อ่านไฟล์ PDF สแกนหรือรูปภาพที่เลือกใน File Explorer ด้วย OCR\n"
		"T: ติดดาว (โหมด API ระยะถัดไป)\n"
		"F: ค้นหาด่วนทุกบัญชี (ผลขึ้นระหว่างพิมพ์)\n"
		"Shift+F: โฟลเดอร์โปรด\n"
		"U: อัปโหลดไฟล์ที่เลือกใน File Explorer\n"
		"P: บอกความคืบหน้าการถ่ายโอนไฟล์\n"
		"Shift+P: เปิดหรือปิดการอ่านความคืบหน้าอัตโนมัติ\n"
		"Q: บอกพื้นที่เก็บข้อมูลของทุกบัญชี\n"
		"L: คัดลอกลิงก์ล่าสุดอีกครั้ง\n"
		"H: หน้านี้\n"
		"Escape: ยกเลิก layer",
		"DriveAssist layer keys\n"
		"Press NVDA+Shift+G, then:\n\n"
		"D: open Drive Commander (last folder)\n"
		"M: My Drive\n"
		"S: Shared drives\n"
		"W: Shared with me (API mode, later phase)\n"
		"R: Recent files\n"
		"A: choose a Google Drive account (when you have several)\n"
		"Shift+A: manage Google accounts (add, sign in, remove)\n"
		"Shift+N: notifications of newly shared files\n"
		"Shift+O: read the scanned PDF or image selected in File Explorer with OCR\n"
		"T: Starred (API mode, later phase)\n"
		"F: quick search in all accounts (results as you type)\n"
		"Shift+F: favourite folders\n"
		"U: upload the files selected in File Explorer\n"
		"P: report transfer progress\n"
		"Shift+P: turn automatic progress announcements on or off\n"
		"Q: report storage of every account\n"
		"L: copy the last link again\n"
		"H: this help\n"
		"Escape: cancel the layer",
	)


def _latinKey(gesture):
	"""Letter or digit of the physical key, independent of the keyboard layout."""
	vk = getattr(gesture, "vkCode", None)
	if vk is None:
		return None
	mods = {m[0] for m in (getattr(gesture, "modifiers", None) or ())}
	prefix = ""
	if mods:
		if mods <= {0x10, 0xA0, 0xA1}:  # Shift only
			prefix = "shift+"
		else:
			return None
	if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
		return prefix + chr(vk).lower()
	return None


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORY

	def __init__(self):
		super().__init__()
		self._layerActive = False
		self._layerMap = {}
		self.clipboard = None  # ([paths], isCut)
		self.lastFolder = None
		self.lastItemPath = None
		self.lastLink = None
		self.apiClipboard = None
		self.clipboardKind = None
		from .features import UndoStack
		self.undoStack = UndoStack()
		self.transfers = None
		self.authManager = None
		self.notifier = None
		self._toolsItem = None
		if globalVars.appArgs.secure:
			return
		self.transfers = TransferManager()
		from .auth import AccountManager
		self.authManager = AccountManager(
			os.path.join(globalVars.appArgs.configPath, "driveAssist", "accounts.dat"),
			defaultClientPath=os.path.join(os.path.dirname(__file__), "client_default.json"))
		from .notifier import Notifier
		self.notifier = Notifier(self)
		from . import winclip
		winclip.cleanupTemp()
		self._toolsItem = None
		try:
			self._buildToolsMenu()
		except Exception:
			self._toolsItem = None
		from .settings import DriveAssistSettingsPanel
		self._panel = DriveAssistSettingsPanel
		gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(DriveAssistSettingsPanel)

	def terminate(self):
		try:
			if self._toolsItem:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._toolsItem)
		except Exception:
			pass
		try:
			from .wizard import SetupWizard
			if SetupWizard.instance:
				SetupWizard.instance.Destroy()
				SetupWizard.instance = None
		except Exception:
			pass
		try:
			from .accountsDialog import AccountsDialog
			if AccountsDialog.instance:
				AccountsDialog.instance.Destroy()
				AccountsDialog.instance = None
		except Exception:
			pass
		try:
			gui.settingsDialogs.NVDASettingsDialog.categoryClasses.remove(self._panel)
		except (AttributeError, ValueError):
			pass
		from .commander import CommanderDialog
		dlg = CommanderDialog.instance
		if dlg:
			try:
				dlg.Destroy()
			except Exception:
				pass
			CommanderDialog.instance = None
		if self.transfers:
			self.transfers.terminate()
		if self.notifier:
			self.notifier.terminate()
		try:
			from .notifier import NotificationsDialog
			if NotificationsDialog.instance:
				NotificationsDialog.instance.Destroy()
				NotificationsDialog.instance = None
		except Exception:
			pass
		super().terminate()

	# ------------------------------------------------------------ layer

	def getScript(self, gesture):
		if not self._layerActive:
			if self._isExplorerPasteOfOurs(gesture):
				return self.script_explorerPaste
			return super().getScript(gesture)
		# Pressing Shift (or another modifier) on its own is also a gesture in NVDA.
		# Keep the layer open so combinations such as Shift+A reach it.
		if getattr(gesture, "isModifier", False):
			return super().getScript(gesture)
		script_ = super().getScript(gesture)
		if not script_:
			# Thai (or other non-Latin) keyboard layout: match the physical key instead
			key = _latinKey(gesture)
			name = self._layerMap.get("kb:" + key) if key else None
			if name:
				script_ = getattr(self, "script_" + name, None)
		self._finishLayer()
		if script_:
			return script_
		mods = {m[0] for m in (getattr(gesture, "modifiers", None) or ())}
		if mods - {0x10, 0xA0, 0xA1}:
			# Ctrl / Alt / NVDA combinations are not layer keys: close the layer quietly and let
			# the key do its normal job (for example Ctrl+F inside Drive Commander).
			feedback.play("empty")
			return super().getScript(gesture)
		key = _latinKey(gesture)
		self._unknownGesture = gesture
		if key and key in webHelper.WEB_COMMANDS:
			return self.script_layerWebOnly
		return self.script_layerUnknown

	# ------------------------------------------------------------ Ctrl+V in File Explorer

	def _isExplorerPasteOfOurs(self, gesture):
		"""Ctrl+V in a File Explorer file list while the clipboard still holds what DriveAssist
		copied, and that copy is large or online. Cheap checks only (no COM, no disk)."""
		if getattr(gesture, "vkCode", None) != 0x56 or not self.transfers:
			return False
		mods = {m[0] for m in (getattr(gesture, "modifiers", None) or ())}
		if not mods or not mods <= {0x11, 0xA2, 0xA3}:  # Ctrl only
			return False
		kind = self.clipboardKind
		if kind not in ("local", "api"):
			return False
		if kind == "local" and not getattr(self, "clipBig", False):
			return False  # small files: File Explorer pastes them quickly itself
		try:
			from . import winclip
			if winclip.sequence() != getattr(self, "clipSeq", None):
				return False  # something else was copied since
			fg = api.getForegroundObject()
			if not fg or fg.appModule.appName != "explorer":
				return False
			import controlTypes
			focus = api.getFocusObject()
			if focus.role == controlTypes.Role.EDITABLETEXT or controlTypes.State.EDITABLE in focus.states:
				return False  # address bar, search box, renaming: paste text normally
		except Exception:
			return False
		return True

	def script_explorerPaste(self, gesture):
		from .explorerBridge import getCurrentFolder
		try:
			dest, name = getCurrentFolder()
		except Exception:
			dest, name = None, None
		if not dest:
			# Virtual place (This PC, Home...): let File Explorer handle it
			gesture.send()
			return
		if self.clipboardKind == "api" and self.apiClipboard:
			from .apiView import enqueueDownload
			_key, items, cut, client = self.apiClipboard
			what = items[0].displayName() if len(items) == 1 else (L("%d รายการ", "%d items") % len(items))
			enqueueDownload(self, client, items, dest,
				label=L("ดาวน์โหลด %s ไปที่ %s", "Download %s to %s") % (what, name))
			return
		paths, cut = self.clipboard or ([], False)
		paths = [p for p in paths if os.path.exists(p)]
		if not paths:
			gesture.send()
			return
		what = os.path.basename(paths[0].rstrip("\\/")) if len(paths) == 1 else (L("%d รายการ", "%d items") % len(paths))
		label = (L("ย้าย %s ไปที่ %s", "Move %s to %s") if cut else L("วาง %s ไปที่ %s", "Paste %s to %s")) % (what, name)
		self.transfers.enqueue(Job("move" if cut else "copy", paths, dest, label=label))
		if cut:
			self.clipboard = None
			self.clipboardKind = None

	def _finishLayer(self):
		self._layerActive = False
		self.clearGestureBindings()
		self.bindGestures(self.__gestures)

	@script(
		description=L("เข้าสู่ layer คำสั่ง DriveAssist", "Enter the DriveAssist command layer"),
		gesture="kb:NVDA+shift+g",
	)
	def script_layer(self, gesture):
		if globalVars.appArgs.secure:
			return
		if self._layerActive:
			self._finishLayer()
			feedback.play("empty")
			return
		self._layerActive = True
		self._layerMap = dict(LAYER_GESTURES)
		if webHelper.onDrivePage():
			self._layerMap.update(webHelper.WEB_LAYER_GESTURES)
		self.bindGestures(self._layerMap)
		feedback.play("layer")
		if feedback._mode() == "speech":
			ui.message("DriveAssist")

	def script_layerUnknown(self, gesture):
		feedback.play("error")
		try:
			keyName = gesture.displayName
		except Exception:
			keyName = ""
		ui.message(L("ไม่มีคำสั่งสำหรับปุ่ม %s กด NVDA+Shift+G แล้ว H เพื่อดูคีย์ทั้งหมด",
			"No command for %s. Press NVDA+Shift+G then H for help") % keyName)

	def script_layerWebOnly(self, gesture):
		feedback.error(L(
			"ปุ่มนี้เป็นคีย์ Web Helper ใช้ได้เมื่ออยู่บนหน้าเว็บ drive.google.com เท่านั้น "
			"ส่วนใน Drive Commander ให้กดคีย์ลัดตรงๆ โดยไม่ต้องกด NVDA+Shift+G ก่อน เช่น Ctrl+Shift+S เพื่อแชร์",
			"This is a Web Helper key and works only on the drive.google.com page. "
			"In Drive Commander press shortcuts directly, without NVDA+Shift+G first, for example Ctrl+Shift+S to share",
		))

	def script_layerCancel(self, gesture):
		feedback.play("empty")

	# ------------------------------------------------------------ helpers

	def _accounts(self):
		from .backend_api import apiAccounts
		accounts = backend.detectAccounts().extend(apiAccounts(self.authManager))
		if not len(accounts):
			feedback.error(L(
				"ยังไม่มีบัญชี Google Drive: ติดตั้ง Google Drive for desktop หรือกด NVDA+Shift+G แล้ว Shift+A เพื่อ Login ผ่าน DriveAssist",
				"No Google Drive account yet: install Google Drive for desktop, or press NVDA+Shift+G then Shift+A to sign in through DriveAssist",
			))
			return None
		return accounts

	def _currentAccount(self, accounts):
		"""The account shown in Drive Commander, else the one used last."""
		from .commander import CommanderDialog
		dlg = CommanderDialog.instance
		if dlg is not None:
			lay = accounts.byKey(dlg.layout.key)
			if lay:
				return lay
		return accounts.preferred()

	def _openCommander(self, sectionKey="my", path=None, then=None, layout=None):
		accounts = self._accounts()
		if not accounts:
			return
		if layout is None:
			layout = accounts.forPath(path) if path else None
			layout = layout or self._currentAccount(accounts)
		if sectionKey in ("sharedWithMe", "starred", "trash") and not getattr(layout, "isApi", False):
			online = [lay for lay in accounts if getattr(lay, "isApi", False)]
			if online:
				# Prefer the online account with the same e-mail as the current one
				layout = next((lay for lay in online if lay.email.lower() == (layout.email or "").lower()), online[0])
		backend.rememberAccount(layout)

		def show():
			from .commander import CommanderDialog
			dlg = CommanderDialog.showFor(self, accounts, layout, sectionKey, path)
			if then:
				wx.CallLater(300, then, dlg)

		wx.CallAfter(show)

	# ------------------------------------------------------------ layer commands

	@script(description=L("เปิด Drive Commander", "Open Drive Commander"))
	def script_layerCommander(self, gesture):
		from .commander import CommanderDialog
		if CommanderDialog.instance is not None:
			wx.CallAfter(CommanderDialog.instance.Raise)
			wx.CallAfter(CommanderDialog.instance.list.SetFocus)
			return
		if self.lastFolder and os.path.isdir(self.lastFolder) and not (state.get("lastAccount") or "").startswith("api:"):
			self._openCommander(path=self.lastFolder)
		else:
			self._openCommander("my")

	@script(description=L("เปิดไดรฟ์ของฉัน", "Open My Drive"))
	def script_layerMyDrive(self, gesture):
		self._openCommander("my")

	@script(description=L("เปิดไดรฟ์ที่แชร์", "Open Shared drives"))
	def script_layerSharedDrives(self, gesture):
		self._openCommander("shared")

	@script(description=L("เปิดแชร์กับฉัน", "Open Shared with me"))
	def script_layerSharedWithMe(self, gesture):
		self._openCommander("sharedWithMe")

	@script(description=L("เปิดไฟล์ล่าสุด", "Open recent files"))
	def script_layerRecent(self, gesture):
		self._openCommander("recent")

	@script(description=L("เปิดไฟล์ที่ติดดาว", "Open starred files"))
	def script_layerStarred(self, gesture):
		self._openCommander("starred")

	@script(description=L("ค้นหาด่วนทุกบัญชี", "Quick search in all accounts"))
	def script_layerSearch(self, gesture):
		accounts = self._accounts()
		if not accounts:
			return
		from .quickSearch import QuickSearchDialog
		wx.CallAfter(QuickSearchDialog.show, self, accounts)

	@script(description=L("โฟลเดอร์โปรด", "Favourite folders"))
	def script_layerFavorites(self, gesture):
		from .commander import CommanderDialog
		if CommanderDialog.instance is not None:
			wx.CallAfter(CommanderDialog.instance.Raise)
			wx.CallAfter(CommanderDialog.instance.showFavorites)
			return
		self._openCommander(then=lambda dlg: dlg.showFavorites())

	@script(description=L("เลือกบัญชี Google Drive", "Choose a Google Drive account"))
	def script_layerAccount(self, gesture):
		accounts = self._accounts()
		if not accounts:
			return
		if len(accounts) == 1:
			only = list(accounts)[0]
			feedback.say(L("มีบัญชีเดียว: ", "Only one account: ") + only.name)
			return

		def pick():
			layouts = list(accounts)
			current = self._currentAccount(accounts)
			gui.mainFrame.prePopup()
			try:
				with wx.SingleChoiceDialog(gui.mainFrame, L("เลือกบัญชี Google Drive:", "Choose a Google Drive account:"),
						"DriveAssist", [lay.describe() for lay in layouts]) as d:
					d.SetSelection(next((i for i, lay in enumerate(layouts) if lay.key == current.key), 0))
					ok = d.ShowModal() == wx.ID_OK
					chosen = layouts[d.GetSelection()] if ok else None
			finally:
				gui.mainFrame.postPopup()
			if chosen:
				from .commander import CommanderDialog
				dlg = CommanderDialog.instance
				if dlg is not None:
					dlg.Raise()
					dlg.switchAccount(chosen)
				else:
					self._openCommander("my", layout=chosen)

		wx.CallAfter(pick)

	def _buildToolsMenu(self):
		tray = gui.mainFrame.sysTrayIcon
		menu = wx.Menu()
		for label, handler in (
			(L("&จัดการบัญชี Google...", "Google &accounts..."), self.showAccounts),
			(L("ตัวช่วย&ตั้งค่า...", "&Setup wizard..."), self.showWizard),
			(L("การ์ด&คีย์ลัด", "&Quick reference"), self.showQuickRef),
			(L("การแ&จ้งเตือน...", "&Notifications..."), lambda: self.script_layerNotifications(None)),
			(L("&คู่มือ", "&User guide"), self.showGuide),
			(L("คัดลอกข้อมูล&วินิจฉัย", "Copy &diagnostics"), self.copyDiagnostics),
		):
			item = menu.Append(wx.ID_ANY, label)
			tray.Bind(wx.EVT_MENU, lambda e, h=handler: h(), item)
		self._toolsItem = tray.toolsMenu.AppendSubMenu(menu, "DriveAssist")

	def _docPath(self, name):
		from .lang import isThai
		base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "doc")
		for lang in (("th", "en") if isThai() else ("en", "th")):
			path = os.path.join(base, lang, name)
			if os.path.isfile(path):
				return path
		return None

	def showQuickRef(self):
		path = self._docPath("quickref.html")
		if path:
			os.startfile(path)
		else:
			compat.browseable(layerHelpText(), "DriveAssist")

	def showGuide(self):
		path = self._docPath("readme.html")
		if path:
			os.startfile(path)

	def copyDiagnostics(self):
		from .diagnostics import report
		api.copyToClip(report(self))
		feedback.notify(L(
			"คัดลอกข้อมูลวินิจฉัยแล้ว วางในรายงานปัญหาได้เลย ไม่มีรหัสผ่าน อีเมล หรือชื่อไฟล์",
			"Diagnostics copied. Paste them into your report; they contain no tokens, e-mails or file names"), "success")

	def showWizard(self):
		if globalVars.appArgs.secure or not self.transfers:
			return
		from .wizard import SetupWizard
		wx.CallAfter(SetupWizard.show, self)

	def _ocrAccount(self, path=None):
		"""The online account used for OCR: same e-mail as the file's Drive account if possible."""
		from .backend_api import apiAccounts
		online = apiAccounts(self.authManager)
		if not online:
			return None
		if path:
			owner = backend.detectAccounts(withEmail=False).forPath(path)
			email = (getattr(owner, "email", "") or "").lower()
			for acc in online:
				if acc.email.lower() == email:
					return acc
		return online[0]

	def ocrLocalFile(self, path, keepIn=None, onDone=None):
		"""OCR a file from this computer through Google Drive, then show the text.
		The temporary Google Doc is deleted; with keepIn the result is saved there as a Word file."""
		import threading
		from . import reader
		from .apiView import ocrLanguage
		from .backend_api import DOC
		account = self._ocrAccount(path)
		if account is None:
			feedback.error(L(
				"OCR ต้องมีบัญชีออนไลน์อย่างน้อย 1 บัญชี กด NVDA+Shift+G แล้ว Shift+A เพื่อ Login",
				"OCR needs at least one online account. Press NVDA+Shift+G then Shift+A to sign in"))
			return
		client = account.client
		name = os.path.basename(path)
		feedback.notify(L("กำลังแปลงภาพเป็นข้อความด้วย OCR อาจใช้เวลาสักครู่", "Running OCR, this can take a moment"), "start")

		def work():
			doc = client.upload(path, "root", name=os.path.splitext(name)[0] + " (OCR)",
				convertTo=DOC, ocrLanguage=ocrLanguage())
			try:
				body = reader.sanitizeHtml(reader.decode(client.exportBytes(doc, "text/html")))
				saved = None
				if keepIn:
					saved = backend.uniquePath(keepIn, os.path.splitext(name)[0] + " (OCR).docx")
					client.export(doc, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", saved)
			finally:
				try:
					client.deleteForever(doc.id)
				except Exception:
					pass
			return body, saved

		def done(result, err):
			if err is not None:
				from .accountsDialog import errorText
				feedback.error(errorText(err))
				return
			body, saved = result
			reader.show("OCR: " + name, body)
			if saved:
				feedback.notify(L("บันทึกผล OCR เป็น ", "Saved the OCR result as ") + os.path.basename(saved), "success")
				if onDone:
					onDone()

		def worker():
			try:
				result, err = work(), None
			except Exception as e:
				result, err = None, e
			wx.CallAfter(done, result, err)

		threading.Thread(target=worker, daemon=True).start()

	@script(description=L("อ่านไฟล์ที่เลือกใน File Explorer ด้วย OCR", "Read the file selected in File Explorer with OCR"))
	def script_layerOcrExplorer(self, gesture):
		from .backend_api import OCR_EXTS
		try:
			from .explorerBridge import getSelectedPaths
			paths = getSelectedPaths()
		except Exception:
			paths = []
		paths = [p for p in paths if os.path.splitext(p)[1].lower() in OCR_EXTS]
		if not paths:
			feedback.error(L(
				"เลือกไฟล์ PDF หรือรูปภาพใน File Explorer ก่อน แล้วกด NVDA+Shift+G ตามด้วย Shift+O",
				"Select a PDF or image in File Explorer first, then press NVDA+Shift+G followed by Shift+O"))
			return
		self.ocrLocalFile(paths[0])

	def showAccounts(self):
		if not self.authManager:
			return
		from .accountsDialog import AccountsDialog
		wx.CallAfter(AccountsDialog.show, self)

	@script(description=L("จัดการบัญชี Google", "Manage Google accounts"))
	def script_layerManageAccounts(self, gesture):
		self.showAccounts()

	@script(description=L("รายการแจ้งเตือนไฟล์ที่แชร์มาใหม่", "Notifications of newly shared files"))
	def script_layerNotifications(self, gesture):
		if not self.notifier:
			return
		from .notifier import NotificationsDialog
		wx.CallAfter(NotificationsDialog.show, self)

	@script(description=L("อัปโหลดไฟล์ที่เลือกใน File Explorer ไปยัง Google Drive", "Upload the files selected in File Explorer to Google Drive"))
	def script_layerUploadFromExplorer(self, gesture):
		accounts = self._accounts()
		if not accounts:
			return
		try:
			from .explorerBridge import getSelectedPaths
			paths = getSelectedPaths()
		except Exception:
			paths = []
		if not paths:
			feedback.error(L(
				"ไม่พบไฟล์ที่เลือก ให้เลือกไฟล์ใน File Explorer ก่อน แล้วกด NVDA+Shift+G ตามด้วย U",
				"No files selected. Select files in File Explorer first, then press NVDA+Shift+G followed by U",
			))
			return
		from .commander import CommanderDialog
		dlg = CommanderDialog.instance
		view = dlg.apiView if dlg is not None else None
		if view is not None and view._currentFolder():
			feedback.say(L("อัปโหลดไปที่ ", "Uploading to ") + view._crumbs())
			view.uploadPaths(paths)
			return
		if self.lastFolder and os.path.isdir(self.lastFolder) and accounts.forPath(self.lastFolder):
			dest = self.lastFolder
		else:
			localAccounts = [lay for lay in accounts if not getattr(lay, "isApi", False)]
			if not localAccounts:
				feedback.error(L(
					"เปิด Drive Commander ที่โฟลเดอร์ปลายทางของบัญชีออนไลน์ก่อน แล้วกดคำสั่งนี้อีกครั้ง",
					"Open Drive Commander at the destination folder of the online account first, then try again"))
				return
			dest = localAccounts[0].sections[0].path
		if accounts.forPath(paths[0]) is not None:
			feedback.error(L("ไฟล์นี้อยู่ใน Google Drive อยู่แล้ว", "These files are already in Google Drive"))
			return
		what = os.path.basename(paths[0]) if len(paths) == 1 else (L("%d รายการ", "%d items") % len(paths))
		feedback.say(L("อัปโหลด %s ไปที่ %s", "Uploading %s to %s") % (what, accounts.crumbs(dest)))

		def refresh(job):
			from .commander import CommanderDialog
			if CommanderDialog.instance:
				CommanderDialog.instance.refresh()

		self.transfers.enqueue(Job("copy", paths, dest, label=L("อัปโหลด ", "Upload ") + what, onDone=refresh))

	@script(description=L("บอกความคืบหน้าการถ่ายโอนไฟล์", "Report file transfer progress"))
	def script_layerProgress(self, gesture):
		if self.transfers:
			feedback.say(self.transfers.status())

	@script(description=L("เปิดหรือปิดการอ่านความคืบหน้าการถ่ายโอนไฟล์อัตโนมัติ",
		"Turn automatic file transfer progress announcements on or off"))
	def script_layerToggleProgress(self, gesture):
		from .transfers import PROGRESS_VALUES, progressChoiceLabels
		c = conf()
		c["progressReport"] = not c["progressReport"]
		if c["progressReport"]:
			every = c["progressEvery"]
			label = progressChoiceLabels()[PROGRESS_VALUES.index(every)] if every in PROGRESS_VALUES else ""
			feedback.say(L("เปิดการอ่านความคืบหน้า ", "Progress announcements on, ") + label)
		else:
			feedback.say(L(
				"ปิดการอ่านความคืบหน้า จะแจ้งเฉพาะตอนเริ่มและตอนเสร็จ",
				"Progress announcements off; only start and finish will be spoken"))

	@script(description=L("บอกพื้นที่เก็บข้อมูล Google Drive", "Report Google Drive storage"))
	def script_layerQuota(self, gesture):
		apiEmails = [a["email"] for a in self.authManager.accounts()] if self.authManager else []
		accounts = backend.detectAccounts()
		if not len(accounts) and not apiEmails:
			self._accounts()  # speaks the "not found" message
			return
		parts = []
		for lay in accounts:
			try:
				usage = shutil.disk_usage(lay.root)
			except OSError:
				parts.append(L("%s: อ่านข้อมูลไม่ได้", "%s: not available") % lay.name)
				continue
			used = usage.total - usage.free
			pct = int(used * 100 / usage.total) if usage.total else 0
			parts.append(L(
				"%s ใช้ไป %s จาก %s (%d เปอร์เซ็นต์) เหลือ %s",
				"%s used %s of %s (%d percent), %s free",
			) % (lay.name, backend.formatSize(used), backend.formatSize(usage.total), pct, backend.formatSize(usage.free)))
			if os.path.splitdrive(lay.root)[1].strip("\\/"):
				# Mirror folder: the numbers are the local disk, not the Google quota
				parts[-1] += L(" (เป็นพื้นที่ดิสก์ในเครื่อง)", " (local disk space)")
		desktopEmails = {lay.email for lay in accounts if lay.email}
		apiOnly = [e for e in apiEmails if e not in desktopEmails]
		if not apiOnly:
			feedback.say(". ".join(parts))
			return
		if parts:
			feedback.say(". ".join(parts))

		def work():
			results = []
			for email in apiOnly:
				try:
					q = self.authManager.about(email).get("storageQuota", {})
					used, limit = int(q.get("usage", 0)), int(q.get("limit", 0) or 0)
					if limit:
						results.append(L("%s ใช้ไป %s จาก %s", "%s used %s of %s") % (
							email, backend.formatSize(used), backend.formatSize(limit)))
					else:
						results.append(L("%s ใช้ไป %s", "%s used %s") % (email, backend.formatSize(used)))
				except Exception:
					results.append(L("%s: ต้อง Login ใหม่หรือไม่มีอินเทอร์เน็ต", "%s: sign in again or no internet") % email)
			wx.CallAfter(feedback.say, ". ".join(results))

		import threading
		threading.Thread(target=work, daemon=True).start()

	@script(description=L("คัดลอกลิงก์ล่าสุดอีกครั้ง", "Copy the last link again"))
	def script_layerCopyLink(self, gesture):
		if self.lastLink:
			api.copyToClip(self.lastLink)
			feedback.notify(L("คัดลอกลิงก์ล่าสุดแล้ว", "Copied the last link"), "success")
		else:
			feedback.say(L("ยังไม่มีลิงก์ ให้กด Ctrl+L ใน Drive Commander ก่อน",
				"No link yet. Press Ctrl+L in Drive Commander first"))

	@script(description=L("แสดงคีย์ทั้งหมดของ DriveAssist", "Show all DriveAssist keys"))
	def script_layerHelp(self, gesture):
		text = layerHelpText()
		if webHelper.onDrivePage():
			text += webHelper.helpText()
		else:
			text += L(
				"\n\nเมื่ออยู่บนหน้าเว็บ Google Drive จะมีคีย์ Web Helper เพิ่ม กด H บนหน้าเว็บเพื่อดูรายการ",
				"\n\nOn the Google Drive website more Web Helper keys are available; press H there to list them",
			)
		compat.browseable(text, L("ช่วยเหลือ DriveAssist", "DriveAssist help"))

	def script_webCommand(self, gesture):
		webHelper.run(_latinKey(gesture) or gesture.mainKeyName.lower(), self)
