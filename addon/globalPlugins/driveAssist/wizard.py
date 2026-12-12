# DriveAssist - first-run setup wizard
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os

import gui
import ui
import wx
from gui import guiHelper

from . import backend_local as backend
from . import feedback
from . import state
from .lang import L, conf

LANG_VALUES = ["auto", "th", "en"]
FEEDBACK_VALUES = ["both", "speech", "earcon"]
NOTIFY_VALUES = [0, 1, 3, 5, 15, 30]


class SetupWizard(wx.Dialog):
	instance = None

	@classmethod
	def show(cls, plugin):
		if cls.instance:
			cls.instance.Raise()
			return
		gui.mainFrame.prePopup()
		cls.instance = cls(gui.mainFrame, plugin)
		cls.instance.Show()
		gui.mainFrame.postPopup()

	def __init__(self, parent, plugin):
		super().__init__(parent, title=L("ตัวช่วยตั้งค่า DriveAssist", "DriveAssist setup"))
		self.plugin = plugin
		self.page = 0
		self.sizer = wx.BoxSizer(wx.VERTICAL)

		self.titleText = wx.StaticText(self, label="")
		self.sizer.Add(self.titleText, flag=wx.ALL, border=10)
		# Explanations sit in a read-only text box so NVDA can read them line by line
		self.body = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(560, 170))
		self.sizer.Add(self.body, flag=wx.LEFT | wx.RIGHT | wx.EXPAND, border=10)

		self.pages = [self._pageWelcome(), self._pageDesktop(), self._pageOnline(),
			self._pageFeedback(), self._pageTry()]
		for panel in self.pages:
			self.sizer.Add(panel, flag=wx.ALL | wx.EXPAND, border=10)

		nav = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.backBtn = nav.addButton(self, label=L("< &ย้อนกลับ", "< &Back"))
		self.backBtn.Bind(wx.EVT_BUTTON, lambda e: self.go(self.page - 1))
		self.nextBtn = nav.addButton(self, label=L("&ถัดไป >", "&Next >"))
		self.nextBtn.Bind(wx.EVT_BUTTON, self.onNext)
		closeBtn = nav.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Close())
		self.sizer.Add(nav.sizer, flag=wx.ALL | wx.ALIGN_RIGHT, border=10)
		self.SetEscapeId(wx.ID_CLOSE)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		self.SetSizer(self.sizer)
		self.go(0)
		self.CentreOnScreen()

	# ------------------------------------------------------------ pages

	def _panel(self):
		panel = wx.Panel(self)
		helper = guiHelper.BoxSizerHelper(panel, orientation=wx.VERTICAL)
		panel.SetSizer(helper.sizer)
		return panel, helper

	def _pageWelcome(self):
		panel, helper = self._panel()
		self.langChoice = helper.addLabeledControl(
			L("ภาษาของ DriveAssist:", "DriveAssist language:"), wx.Choice,
			choices=[L("ตามภาษาของ NVDA", "Same as NVDA"), "ไทย (Thai)", "English"])
		self.langChoice.SetSelection(LANG_VALUES.index(conf()["speechLanguage"]))
		self.langChoice.Bind(wx.EVT_CHOICE, self.onLanguage)
		return panel

	def _pageDesktop(self):
		panel, helper = self._panel()
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		b = row.addButton(panel, label=L("ตรวจหา&ใหม่", "Detect &again"))
		b.Bind(wx.EVT_BUTTON, lambda e: self.go(self.page))
		b = row.addButton(panel, label=L("เปิดหน้า&ดาวน์โหลด Drive for desktop", "Open Drive for desktop &download page"))
		b.Bind(wx.EVT_BUTTON, lambda e: os.startfile("https://www.google.com/drive/download/"))
		self.desktopFirst = b
		helper.addItem(row)
		return panel

	def _pageOnline(self):
		panel, helper = self._panel()
		b = helper.addItem(wx.Button(panel, label=L("เปิดหน้าต่าง &จัดการบัญชี Google", "Open Google &accounts window")))
		b.Bind(wx.EVT_BUTTON, lambda e: self.plugin.showAccounts())
		self.onlineFirst = b
		return panel

	def _pageFeedback(self):
		panel, helper = self._panel()
		c = conf()
		self.feedbackChoice = helper.addLabeledControl(L("การแจ้งสถานะ:", "Status feedback:"), wx.Choice, choices=[
			L("เสียงพูดและเสียงสัญญาณ", "Speech and earcons"),
			L("เสียงพูดอย่างเดียว", "Speech only"),
			L("เสียงสัญญาณอย่างเดียว", "Earcons only")])
		self.feedbackChoice.SetSelection(FEEDBACK_VALUES.index(c["feedback"]))
		self.notifyChoice = helper.addLabeledControl(
			L("แจ้งเตือนเมื่อมีคนแชร์ไฟล์ให้:", "Notify me when files are shared with me:"), wx.Choice,
			choices=[L("ปิด", "Off")] + [L("ตรวจทุก %d นาที", "Check every %d minutes") % m for m in NOTIFY_VALUES[1:]])
		current = c["notifyInterval"]
		self.notifyChoice.SetSelection(NOTIFY_VALUES.index(current) if current in NOTIFY_VALUES else 3)
		return panel

	def _pageTry(self):
		panel, helper = self._panel()
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		b = row.addButton(panel, label=L("เปิด Drive &Commander", "Open Drive &Commander"))
		b.Bind(wx.EVT_BUTTON, self.onTryCommander)
		self.tryFirst = b
		b = row.addButton(panel, label=L("เปิด&การ์ดคีย์ลัด", "Open &quick reference"))
		b.Bind(wx.EVT_BUTTON, lambda e: self.plugin.showQuickRef())
		helper.addItem(row)
		return panel

	# ------------------------------------------------------------ texts

	def _texts(self, page):
		if page == 0:
			return (L("ขั้นที่ 1 จาก 5: ยินดีต้อนรับ", "Step 1 of 5: Welcome"), L(
				"DriveAssist ช่วยให้ใช้ Google Drive ด้วยคีย์บอร์ดได้ง่าย\r\n"
				"ตัวช่วยนี้ใช้เวลาประมาณ 3 นาที ปิดได้ทุกเมื่อ และเปิดใหม่ได้จากเมนู NVDA > เครื่องมือ > DriveAssist\r\n\r\n"
				"เลือกภาษาที่ต้องการให้ DriveAssist พูด แล้วกด ถัดไป",
				"DriveAssist makes Google Drive easy to use from the keyboard.\r\n"
				"This setup takes about 3 minutes. You can close it at any time and reopen it from NVDA menu > Tools > DriveAssist.\r\n\r\n"
				"Choose the language DriveAssist should speak, then press Next"))
		if page == 1:
			accounts = list(backend.detectAccounts(withEmail=False))
			if accounts:
				found = "\r\n".join("- " + a.describe() for a in accounts)
				text = L("พบ Google Drive for desktop %d บัญชี:\r\n%s\r\n\r\nบัญชีเหล่านี้ใช้งานใน Drive Commander ได้ทันที ไม่ต้องตั้งค่าเพิ่ม",
					"Found %d Google Drive for desktop accounts:\r\n%s\r\n\r\nThey work in Drive Commander right away") % (len(accounts), found)
			else:
				text = L(
					"ไม่พบ Google Drive for desktop ในเครื่องนี้\r\n\r\n"
					"ไม่ติดตั้งก็ได้ ถ้าจะใช้แบบ Login ผ่าน DriveAssist (ขั้นถัดไป) "
					"แต่ถ้าติดตั้ง จะได้ไดรฟ์ G: ที่ใช้กับโปรแกรมอื่นได้ด้วย",
					"Google Drive for desktop was not found.\r\n\r\n"
					"It is optional if you sign in through DriveAssist (next step), "
					"but installing it also gives you a G: drive usable from other programs")
			return (L("ขั้นที่ 2 จาก 5: Google Drive for desktop", "Step 2 of 5: Google Drive for desktop"), text)
		if page == 2:
			n = len(self.plugin.authManager.accounts()) if self.plugin.authManager else 0
			if n:
				status = L("ตอนนี้ Login ไว้ %d บัญชีแล้ว", "%d accounts are signed in") % n
			else:
				status = L("ยังไม่ได้ Login บัญชีใด", "No account signed in yet")
			if self.plugin.authManager and self.plugin.authManager.usingDefault():
				how = L("กดปุ่มด้านล่าง แล้วกด เพิ่มบัญชี เพื่อ Login ในเบราว์เซอร์",
					"Press the button below, then Add account to sign in in your browser")
			else:
				how = L("กดปุ่มด้านล่าง แล้วทำตาม คู่มือสร้าง Client ID ก่อน Login ครั้งแรก (ทำครั้งเดียว)",
					"Press the button below and follow the Client ID guide before the first sign-in (once)")
			return (L("ขั้นที่ 3 จาก 5: บัญชีออนไลน์ (ไม่บังคับ)", "Step 3 of 5: Online accounts (optional)"), L(
				"บัญชีที่ Login ผ่าน DriveAssist ทำได้มากกว่า: แชร์กับฉัน ติดดาว ถังขยะ หน้าต่างแชร์ไฟล์ "
				"Export เป็น Word หรือ PDF อ่านเนื้อหาเอกสาร และแจ้งเตือนเมื่อมีคนแชร์ไฟล์ให้\r\n\r\n%s\r\n%s",
				"Accounts signed in through DriveAssist can do more: Shared with me, Starred, Trash, a sharing dialog, "
				"export to Word or PDF, reading documents and notifications of new shares.\r\n\r\n%s\r\n%s") % (status, how))
		if page == 3:
			return (L("ขั้นที่ 4 จาก 5: เสียงและการแจ้งเตือน", "Step 4 of 5: Sounds and notifications"), L(
				"เลือกว่าจะให้ DriveAssist แจ้งสถานะด้วยเสียงพูด เสียงสัญญาณ หรือทั้งสองอย่าง "
				"และความถี่ในการตรวจไฟล์ที่มีคนแชร์มาให้ เปลี่ยนภายหลังได้ในหน้าตั้งค่า NVDA หมวด DriveAssist",
				"Choose whether DriveAssist reports status with speech, earcons or both, and how often to check for "
				"files shared with you. You can change these later in NVDA settings, DriveAssist category"))
		return (L("ขั้นที่ 5 จาก 5: ลองใช้งาน", "Step 5 of 5: Try it"), L(
			"คีย์ที่ใช้บ่อยที่สุด:\r\n"
			"- NVDA+Shift+G แล้ว M: เปิดไดรฟ์ของฉัน\r\n"
			"- NVDA+Shift+G แล้ว F: ค้นหาไฟล์\r\n"
			"- NVDA+Shift+G แล้ว H: รายการคีย์ทั้งหมด\r\n"
			"- ใน Drive Commander: Enter เปิด, Backspace ย้อนกลับ, Ctrl+Tab สลับบัญชี, Applications เมนูคำสั่งทั้งหมด\r\n\r\n"
			"กด ถัดไป เพื่อจบการตั้งค่า",
			"Most used keys:\r\n"
			"- NVDA+Shift+G then M: open My Drive\r\n"
			"- NVDA+Shift+G then F: search\r\n"
			"- NVDA+Shift+G then H: list every key\r\n"
			"- In Drive Commander: Enter opens, Backspace goes back, Ctrl+Tab switches account, Applications lists all commands\r\n\r\n"
			"Press Next to finish"))

	# ------------------------------------------------------------ navigation

	def go(self, page):
		page = max(0, min(page, len(self.pages) - 1))
		self._applyChoices()
		self.page = page
		title, text = self._texts(page)
		self.titleText.SetLabel(title)
		self.body.SetValue(text)
		for i, panel in enumerate(self.pages):
			panel.Show(i == page)
		self.backBtn.Enable(page > 0)
		self.nextBtn.SetLabel(L("&เสร็จสิ้น", "&Finish") if page == len(self.pages) - 1 else L("&ถัดไป >", "&Next >"))
		self.sizer.Layout()
		self.Fit()
		self.body.SetFocus()
		self.body.SetInsertionPoint(0)
		wx.CallLater(150, ui.message, title)

	def onNext(self, evt):
		if self.page == len(self.pages) - 1:
			self._finish()
		else:
			self.go(self.page + 1)

	def onLanguage(self, evt):
		conf()["speechLanguage"] = LANG_VALUES[self.langChoice.GetSelection()]
		feedback.say(L("ภาษาไทย", "English"))

	def _applyChoices(self):
		if not hasattr(self, "feedbackChoice"):
			return
		c = conf()
		c["feedback"] = FEEDBACK_VALUES[self.feedbackChoice.GetSelection()]
		c["notifyInterval"] = NOTIFY_VALUES[self.notifyChoice.GetSelection()]

	def onTryCommander(self, evt):
		self._finish(openCommander=True)

	def _finish(self, openCommander=False):
		plugin = self.plugin
		self._applyChoices()
		state.set("wizardDone", True)
		self.Close()
		feedback.notify(L("ตั้งค่าเสร็จแล้ว", "Setup finished"), "success")
		if openCommander:
			plugin._openCommander("my")

	def onClose(self, evt):
		self._applyChoices()
		state.set("wizardDone", True)
		SetupWizard.instance = None
		self.Destroy()
