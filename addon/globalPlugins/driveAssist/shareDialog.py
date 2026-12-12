# DriveAssist - accessible sharing dialog for online accounts
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import re
import threading

import api
import wx
from gui import guiHelper

from . import backend_local as local
from . import compat
from . import feedback
from .accountsDialog import errorText
from .backend_api import ROLES, roleLabel
from .lang import L

EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
GENERAL_VALUES = [None, "reader", "commenter", "writer"]


def generalLabels():
	return [
		L("จำกัด: เฉพาะคนที่เพิ่มไว้เปิดได้", "Restricted: only people added can open"),
		L("ทุกคนที่มีลิงก์: ผู้ดู", "Anyone with the link: viewer"),
		L("ทุกคนที่มีลิงก์: ผู้แสดงความคิดเห็น", "Anyone with the link: commenter"),
		L("ทุกคนที่มีลิงก์: ผู้แก้ไข", "Anyone with the link: editor"),
	]


class ShareDialog(wx.Dialog):
	@classmethod
	def run(cls, parent, client, item, account):
		dlg = cls(parent, client, item, account)
		dlg.ShowModal()
		dlg.Destroy()

	def __init__(self, parent, client, item, account):
		super().__init__(parent, title=L("แชร์: ", "Share: ") + item.name)
		self.client = client
		self.item = item
		self.account = account
		self.people = []
		self.anyone = None

		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)

		self.peopleList = helper.addLabeledControl(L("ผู้ที่เข้าถึงได้:", "People with access:"),
			wx.ListBox, size=(480, 120), choices=[L("กำลังโหลด...", "Loading...")])
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.changeBtn = row.addButton(self, label=L("เปลี่ยน&สิทธิ์...", "Change &role..."))
		self.changeBtn.Bind(wx.EVT_BUTTON, self.onChange)
		self.removeBtn = row.addButton(self, label=L("&นำออก", "&Remove access"))
		self.removeBtn.Bind(wx.EVT_BUTTON, self.onRemove)
		helper.addItem(row)

		self.emailEdit = helper.addLabeledControl(
			L("เพิ่มคน: อีเมล (คั่นหลายคนด้วยจุลภาค):", "Add people: e-mail (separate several with commas):"),
			wx.TextCtrl, size=(380, -1))
		self.roleChoice = helper.addLabeledControl(L("สิทธิ์:", "Role:"), wx.Choice,
			choices=[roleLabel(r) for r in ROLES])
		self.roleChoice.SetSelection(0)
		self.notifyCheck = helper.addItem(wx.CheckBox(self, label=L("ส่งอีเมลแจ้งผู้ได้รับแชร์", "Notify people by e-mail")))
		self.notifyCheck.SetValue(True)
		self.messageEdit = helper.addLabeledControl(L("ข้อความในอีเมล (ไม่บังคับ):", "Message (optional):"),
			wx.TextCtrl, style=wx.TE_MULTILINE, size=(380, 60))
		self.shareBtn = helper.addItem(wx.Button(self, label=L("แ&ชร์", "&Share")))
		self.shareBtn.Bind(wx.EVT_BUTTON, self.onShare)

		self.generalChoice = helper.addLabeledControl(L("การเข้าถึงทั่วไป:", "General access:"),
			wx.Choice, choices=generalLabels())
		self.generalBtn = helper.addItem(wx.Button(self, label=L("&บันทึกการเข้าถึงทั่วไป", "Save &general access")))
		self.generalBtn.Bind(wx.EVT_BUTTON, self.onGeneral)

		bottom = guiHelper.ButtonHelper(wx.HORIZONTAL)
		linkBtn = bottom.addButton(self, label=L("คัดลอก&ลิงก์", "Copy &link"))
		linkBtn.Bind(wx.EVT_BUTTON, self.onCopyLink)
		closeBtn = bottom.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
		helper.addDialogDismissButtons(bottom)
		self.SetEscapeId(wx.ID_CLOSE)

		canShare = item.caps.get("canShare", True)
		for ctrl in (self.changeBtn, self.removeBtn, self.emailEdit, self.roleChoice, self.notifyCheck,
				self.messageEdit, self.shareBtn, self.generalChoice, self.generalBtn):
			ctrl.Enable(bool(canShare))

		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		if not canShare:
			wx.CallLater(400, feedback.say, L("คุณไม่มีสิทธิ์แชร์รายการนี้", "You are not allowed to share this item"))
		self.load()
		self.emailEdit.SetFocus() if canShare else self.peopleList.SetFocus()

	# ------------------------------------------------------------ data

	def _async(self, work, done):
		def worker():
			try:
				result, err = work(), None
			except Exception as e:
				result, err = None, e
			wx.CallAfter(self._finish, done, result, err)

		threading.Thread(target=worker, daemon=True).start()

	def _finish(self, done, result, err):
		if not self:
			return
		if err is not None:
			feedback.error(errorText(err))
			self.load(quiet=True)
			return
		done(result)

	def load(self, quiet=False):
		self._async(lambda: self.client.permissions(self.item.id), lambda perms: self._loaded(perms, quiet))

	def _loaded(self, perms, quiet):
		self.anyone = next((p for p in perms if p.get("type") == "anyone"), None)
		order = {"owner": 0, "organizer": 1, "fileOrganizer": 2, "writer": 3, "commenter": 4, "reader": 5}
		self.people = sorted((p for p in perms if p.get("type") != "anyone"),
			key=lambda p: (order.get(p.get("role"), 9), (p.get("displayName") or p.get("emailAddress") or "").lower()))
		labels = []
		for p in self.people:
			who = p.get("displayName") or p.get("emailAddress") or p.get("domain") or ""
			if p.get("emailAddress") and p.get("displayName"):
				who = "%s (%s)" % (p["displayName"], p["emailAddress"])
			if p.get("type") == "domain":
				who = L("ทุกคนใน ", "Everyone at ") + (p.get("domain") or "")
			labels.append("%s - %s" % (who, roleLabel(p.get("role", ""))))
		self.peopleList.Set(labels or [L("ยังไม่ได้แชร์กับใคร", "Not shared with anyone")])
		if labels:
			self.peopleList.SetSelection(0)
		role = self.anyone.get("role") if self.anyone else None
		self.generalChoice.SetSelection(GENERAL_VALUES.index(role) if role in GENERAL_VALUES else 0)
		if not quiet:
			summary = L("เข้าถึงได้ %d คน", "%d people have access") % len(self.people)
			summary += ", " + generalLabels()[self.generalChoice.GetSelection()]
			wx.CallLater(300, feedback.say, summary)

	def _selectedPerson(self):
		idx = self.peopleList.GetSelection()
		if 0 <= idx < len(self.people):
			return self.people[idx]
		return None

	# ------------------------------------------------------------ actions

	def onShare(self, evt):
		raw = self.emailEdit.GetValue()
		emails = [e.strip() for e in re.split(r"[,;\s]+", raw) if e.strip()]
		bad = [e for e in emails if not EMAIL_RE.match(e)]
		if not emails or bad:
			feedback.error(L("อีเมลไม่ถูกต้อง: ", "Invalid e-mail: ") + (", ".join(bad) if bad else raw))
			self.emailEdit.SetFocus()
			return
		role = ROLES[self.roleChoice.GetSelection()]
		notify = self.notifyCheck.GetValue()
		message = self.messageEdit.GetValue().strip()

		def work():
			for e in emails:
				self.client.share(self.item.id, e, role, notify, message)

		def done(_r):
			feedback.notify(L("แชร์ให้ %s เป็น%s แล้ว", "Shared with %s as %s") % (", ".join(emails), roleLabel(role)), "success")
			self.emailEdit.SetValue("")
			self.messageEdit.SetValue("")
			self.load(quiet=True)
			self.peopleList.SetFocus()

		self._async(work, done)

	def onChange(self, evt):
		p = self._selectedPerson()
		if not p:
			return
		if p.get("role") == "owner":
			feedback.say(L("เปลี่ยนสิทธิ์ของเจ้าของไม่ได้", "The owner's role cannot be changed"))
			return
		with wx.SingleChoiceDialog(self, L("สิทธิ์ใหม่ของ %s:", "New role for %s:") % (p.get("displayName") or p.get("emailAddress", "")),
				L("เปลี่ยนสิทธิ์", "Change role"), [roleLabel(r) for r in ROLES]) as d:
			if p.get("role") in ROLES:
				d.SetSelection(ROLES.index(p["role"]))
			if d.ShowModal() != wx.ID_OK:
				return
			role = ROLES[d.GetSelection()]
		self._async(lambda: self.client.updatePermission(self.item.id, p["id"], role), lambda _r: (
			feedback.notify(L("เปลี่ยนเป็น", "Changed to ") + roleLabel(role), "success"), self.load(quiet=True)))

	def onRemove(self, evt):
		p = self._selectedPerson()
		if not p:
			return
		if p.get("role") == "owner":
			feedback.say(L("นำเจ้าของออกไม่ได้", "The owner cannot be removed"))
			return
		who = p.get("displayName") or p.get("emailAddress", "")
		if not compat.ask(L("นำ %s ออกจากการแชร์?", "Remove access for %s?") % who, L("ยืนยัน", "Confirm"), self):
			return
		self._async(lambda: self.client.removePermission(self.item.id, p["id"]), lambda _r: (
			feedback.notify(L("นำ %s ออกแล้ว", "Removed %s") % who, "success"), self.load(quiet=True)))

	def onGeneral(self, evt):
		role = GENERAL_VALUES[self.generalChoice.GetSelection()]
		label = generalLabels()[self.generalChoice.GetSelection()]
		self._async(lambda: self.client.setLinkSharing(self.item.id, role), lambda _r: (
			feedback.notify(L("บันทึกแล้ว: ", "Saved: ") + label, "success"), self.load(quiet=True)))

	def onCopyLink(self, evt):
		link = self.item.link or "https://drive.google.com/open?id=" + self.item.id
		api.copyToClip(local.withAccount(link, "") or link)
		feedback.notify(L("คัดลอกลิงก์แล้ว", "Link copied"), "success")
