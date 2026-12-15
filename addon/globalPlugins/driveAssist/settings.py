# DriveAssist - NVDA settings panel
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import json

import gui
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel

from . import backend_local as backend
from . import compat
from .transfers import PROGRESS_VALUES, progressChoiceLabels
from .lang import L, conf

LANG_VALUES = ["auto", "th", "en"]
FEEDBACK_VALUES = ["both", "speech", "earcon"]
NOTIFY_VALUES = [0, 1, 3, 5, 15, 30]
OCR_VALUES = ["th", "en", "auto"]
TABLE_VALUES = ["th-g0.utb", "th-g1.utb", "th-g2.ctb"]
DETAIL_VALUES = ["full", "short", "name"]


class DriveAssistSettingsPanel(SettingsPanel):
	title = "DriveAssist"

	def makeSettings(self, settingsSizer):
		helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		c = conf()

		self.langChoice = helper.addLabeledControl(
			L("ภาษาของเสียงพูดและหน้าต่าง DriveAssist:", "DriveAssist speech and window language:"),
			wx.Choice,
			choices=[L("ตามภาษาของ NVDA", "Same as NVDA"), "ไทย (Thai)", "English"],
		)
		self.langChoice.SetSelection(LANG_VALUES.index(c["speechLanguage"]))

		self.feedbackChoice = helper.addLabeledControl(
			L("การแจ้งสถานะ:", "Status feedback:"),
			wx.Choice,
			choices=[
				L("เสียงพูดและเสียงสัญญาณ", "Speech and earcons"),
				L("เสียงพูดอย่างเดียว", "Speech only"),
				L("เสียงสัญญาณอย่างเดียว", "Earcons only"),
			],
		)
		self.feedbackChoice.SetSelection(FEEDBACK_VALUES.index(c["feedback"]))

		self.progressCheck = helper.addItem(wx.CheckBox(self, label=L(
			"อ่านความคืบหน้าการคัดลอก ดาวน์โหลด และอัปโหลดที่ทำอยู่เบื้องหลัง",
			"Speak the progress of copies, downloads and uploads running in the background")))
		self.progressCheck.SetValue(c["progressReport"])
		self.progressChoice = helper.addLabeledControl(
			L("แจ้งความคืบหน้า:", "Report progress:"), wx.Choice, choices=progressChoiceLabels())
		every = c["progressEvery"]
		self.progressChoice.SetSelection(PROGRESS_VALUES.index(every) if every in PROGRESS_VALUES else 2)
		self.progressChoice.Enable(self.progressCheck.GetValue())
		self.progressCheck.Bind(wx.EVT_CHECKBOX, lambda e: self.progressChoice.Enable(self.progressCheck.GetValue()))

		# Pending changes, applied in onSave
		self._extra = backend.extraRoots()
		self._names = backend.accountNames()
		self._layouts = []

		self.autoCheck = helper.addItem(wx.CheckBox(
			self, label=L("ตรวจหาบัญชี Google Drive for desktop อัตโนมัติ", "Detect Google Drive for desktop accounts automatically")))
		self.autoCheck.SetValue(c["autoDetect"])
		self.autoCheck.Bind(wx.EVT_CHECKBOX, lambda e: self.refreshAccounts())

		self.accountList = helper.addLabeledControl(
			L("บัญชี Google Drive ที่พบ:", "Google Drive accounts found:"), wx.ListBox, size=(-1, 110))
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for label, handler in (
			(L("ตั้ง&ชื่อบัญชี...", "&Name account..."), self.onRename),
			(L("เ&พิ่มโฟลเดอร์...", "&Add folder..."), self.onAdd),
			(L("เอาโฟลเดอร์&ออก", "&Remove folder"), self.onRemove),
			(L("ตรวจหา&ใหม่", "&Detect again"), lambda e: self.refreshAccounts(announce=True)),
			(L("จัดการบัญชี &Google...", "Manage &Google accounts..."), self.onManage),
			(L("ตัวช่วยตั้ง&ค่า...", "Setup &wizard..."), lambda e: self._plugin() and self._plugin().showWizard()),
			(L("คัดลอกข้อมูลวินิจฉัย", "Copy diagnostics"), lambda e: self._plugin() and self._plugin().copyDiagnostics()),
		):
			btn = buttons.addButton(self, label=label)
			btn.Bind(wx.EVT_BUTTON, handler)
		helper.addItem(buttons)
		self.refreshAccounts()

		self.confirmCheck = helper.addItem(wx.CheckBox(self, label=L("ถามก่อนลบ", "Ask before deleting")))
		self.confirmCheck.SetValue(c["confirmDelete"])

		self.beCheck = helper.addItem(wx.CheckBox(self, label=L("ใช้ปี พ.ศ. เมื่อพูดภาษาไทย", "Use Buddhist Era years in Thai")))
		self.beCheck.SetValue(c["buddhistYear"])

		self.notifyChoice = helper.addLabeledControl(
			L("แจ้งเตือนเมื่อมีคนแชร์ไฟล์ให้ (บัญชีออนไลน์):", "Notify me when files are shared with me (online accounts):"),
			wx.Choice, choices=[L("ปิด", "Off")] + [L("ตรวจทุก %d นาที", "Check every %d minutes") % m for m in NOTIFY_VALUES[1:]])
		current = c["notifyInterval"]
		self.notifyChoice.SetSelection(NOTIFY_VALUES.index(current) if current in NOTIFY_VALUES else 3)

		self.detailChoice = helper.addLabeledControl(
			L("การอ่านรายการใน Drive Commander:", "What Drive Commander reads for each item:"), wx.Choice, choices=[
				L("ละเอียด: ชื่อ ประเภท ขนาด วันที่", "Full: name, type, size, date"),
				L("สั้น: ชื่อและประเภท", "Short: name and type"),
				L("ชื่ออย่างเดียว", "Name only")])
		self.detailChoice.SetSelection(DETAIL_VALUES.index(c["listDetail"]))

		self.ocrChoice = helper.addLabeledControl(L("ภาษาหลักสำหรับ OCR:", "Main OCR language:"), wx.Choice,
			choices=["ไทย (Thai)", "English", L("ให้ Google เลือกเอง", "Let Google decide")])
		self.ocrChoice.SetSelection(OCR_VALUES.index(c["ocrLanguage"]))

		self.tableChoice = helper.addLabeledControl(L("เกรดอักษรเบรลล์ (Thai Braille Studio):", "Braille grade (Thai Braille Studio):"),
			wx.Choice, choices=[L("เกรด 0", "Grade 0"), L("เกรด 1", "Grade 1"), L("เกรด 2", "Grade 2")])
		self.tableChoice.SetSelection(TABLE_VALUES.index(c["brailleTable"]))
		self.brailleEdit = helper.addLabeledControl(
			L("ตำแหน่ง tbs.exe ของ Thai Braille Studio หรือโปรแกรมแปลอักษรเบรลล์อื่น (เว้นว่าง = ค้นหา Thai Braille Studio อัตโนมัติ):",
				"Thai Braille Studio's tbs.exe or another braille program (empty = find Thai Braille Studio automatically):"), wx.TextCtrl)
		self.brailleEdit.SetValue(c["brailleProgram"])
		brailleBtn = helper.addItem(wx.Button(self, label=L("เลือก&โปรแกรม...", "Choose &program...")))
		brailleBtn.Bind(wx.EVT_BUTTON, self.onBrailleProgram)

		self.recentSpin = helper.addLabeledControl(
			L("จำนวนไฟล์ในรายการล่าสุด:", "Number of recent files:"),
			gui.nvdaControls.SelectOnFocusSpinCtrl, min=10, max=500, initial=c["recentCount"],
		)

	def _detectPending(self):
		"""Run detection with the not-yet-saved choices of this panel."""
		c = conf()
		saved = (c["autoDetect"], c["extraRoots"], c["driveRoot"], c["accountNames"])
		try:
			c["autoDetect"] = self.autoCheck.GetValue()
			c["extraRoots"] = "|".join(self._extra)
			c["driveRoot"] = ""
			c["accountNames"] = json.dumps(self._names, ensure_ascii=False)
			accounts = backend.detectAccounts(withEmail="wait")
			labels = [lay.describe() for lay in accounts]
		finally:
			c["autoDetect"], c["extraRoots"], c["driveRoot"], c["accountNames"] = saved
		return list(accounts), labels

	def refreshAccounts(self, announce=False):
		sel = self.accountList.GetSelection()
		self._layouts, labels = self._detectPending()
		if labels:
			self.accountList.Set(labels)
			self.accountList.SetSelection(min(max(sel, 0), len(labels) - 1))
		else:
			self.accountList.Set([L("ไม่พบบัญชี", "No accounts found")])
		if announce:
			if self._layouts:
				msg = L("พบ %d บัญชี", "Found %d accounts") % len(self._layouts)
			else:
				msg = L(
					"ไม่พบ Google Drive for desktop กรุณาติดตั้งและลงชื่อเข้าใช้ หรือกดปุ่มเพิ่มโฟลเดอร์",
					"Google Drive for desktop was not found. Install and sign in, or use Add folder",
				)
			compat.alert(msg, "DriveAssist", self)

	def onBrailleProgram(self, evt):
		with wx.FileDialog(self, L("เลือกโปรแกรม", "Choose a program"), wildcard="Programs (*.exe)|*.exe",
				style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self.brailleEdit.SetValue(d.GetPath())

	def _plugin(self):
		import globalPluginHandler
		for plugin in globalPluginHandler.runningPlugins:
			if hasattr(plugin, "showAccounts") and getattr(plugin, "authManager", None):
				return plugin
		return None

	def onManage(self, evt):
		plugin = self._plugin()
		if plugin:
			plugin.showAccounts()

	def _selected(self):
		idx = self.accountList.GetSelection()
		if 0 <= idx < len(self._layouts):
			return self._layouts[idx]
		return None

	def onRename(self, evt):
		lay = self._selected()
		if not lay:
			return
		current = self._names.get(lay.key, "")
		with wx.TextEntryDialog(self, L(
				"ชื่อที่ต้องการให้ DriveAssist ใช้เรียกบัญชีนี้ (เว้นว่างเพื่อใช้อีเมลหรือชื่อไดรฟ์):",
				"Name DriveAssist should use for this account (empty = e-mail or drive name):"),
				L("ตั้งชื่อบัญชี", "Name account"), value=current) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			name = d.GetValue().strip()
		if name:
			self._names[lay.key] = name
		else:
			self._names.pop(lay.key, None)
		self.refreshAccounts()

	def onAdd(self, evt):
		with wx.DirDialog(self, L(
				"เลือกโฟลเดอร์ Google Drive (ไดรฟ์ เช่น H:\\ หรือโฟลเดอร์ ไดรฟ์ของฉัน)",
				"Choose a Google Drive folder (a drive such as H:\\ or a My Drive folder)")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			path = d.GetPath()
		if backend.rootKey(path) not in [backend.rootKey(p) for p in self._extra]:
			self._extra.append(path)
		self.refreshAccounts()

	def onRemove(self, evt):
		lay = self._selected()
		if not lay:
			return
		if not lay.manual:
			compat.alert(L(
				"บัญชีนี้ตรวจพบอัตโนมัติ เอาออกได้เฉพาะโฟลเดอร์ที่เพิ่มเอง หากไม่ต้องการ ให้ยกเลิกการเชื่อมต่อบัญชีใน Google Drive for desktop",
				"This account was detected automatically. Only folders you added can be removed. Disconnect the account in Google Drive for desktop instead",
			), "DriveAssist", self)
			return
		self._extra = [p for p in self._extra if backend.rootKey(p) != lay.key]
		self.refreshAccounts()

	def onSave(self):
		c = conf()
		c["speechLanguage"] = LANG_VALUES[self.langChoice.GetSelection()]
		c["feedback"] = FEEDBACK_VALUES[self.feedbackChoice.GetSelection()]
		c["progressReport"] = self.progressCheck.GetValue()
		c["progressEvery"] = PROGRESS_VALUES[self.progressChoice.GetSelection()]
		c["autoDetect"] = self.autoCheck.GetValue()
		backend.setExtraRoots(self._extra)
		c["accountNames"] = json.dumps(self._names, ensure_ascii=False)
		c["confirmDelete"] = self.confirmCheck.GetValue()
		c["buddhistYear"] = self.beCheck.GetValue()
		c["recentCount"] = self.recentSpin.GetValue()
		c["notifyInterval"] = NOTIFY_VALUES[self.notifyChoice.GetSelection()]
		c["ocrLanguage"] = OCR_VALUES[self.ocrChoice.GetSelection()]
		c["brailleProgram"] = self.brailleEdit.GetValue().strip()
		c["brailleTable"] = TABLE_VALUES[self.tableChoice.GetSelection()]
		c["listDetail"] = DETAIL_VALUES[self.detailChoice.GetSelection()]
