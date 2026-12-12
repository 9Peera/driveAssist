# DriveAssist - comments and version history windows (online accounts)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import threading

import wx
from gui import guiHelper

from . import backend_local as local
from . import feedback
from .accountsDialog import errorText
from .backend_api import _ts
from .lang import L


class _AsyncDialog(wx.Dialog):
	def _async(self, work, done, startMsg=None):
		if startMsg:
			feedback.notify(startMsg, "start")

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
			return
		done(result)


class CommentsDialog(_AsyncDialog):
	@classmethod
	def run(cls, parent, client, item):
		dlg = cls(parent, client, item)
		dlg.ShowModal()
		dlg.Destroy()

	def __init__(self, parent, client, item):
		super().__init__(parent, title=L("ความคิดเห็น: ", "Comments: ") + item.name)
		self.client = client
		self.item = item
		self.comments = []
		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.showResolved = helper.addItem(wx.CheckBox(self, label=L("แสดงความคิดเห็นที่ปิดแล้ว", "Show resolved comments")))
		self.showResolved.Bind(wx.EVT_CHECKBOX, lambda e: self._fill())
		self.listBox = helper.addLabeledControl(L("ความคิดเห็น:", "Comments:"), wx.ListBox, size=(560, 150),
			choices=[L("กำลังโหลด...", "Loading...")])
		self.listBox.Bind(wx.EVT_LISTBOX, lambda e: self._showThread())
		self.thread = helper.addLabeledControl(L("รายละเอียดและคำตอบ:", "Details and replies:"), wx.TextCtrl,
			style=wx.TE_MULTILINE | wx.TE_READONLY, size=(560, 140))
		self.replyEdit = helper.addLabeledControl(L("ข้อความตอบกลับหรือความคิดเห็นใหม่:", "Reply or new comment text:"),
			wx.TextCtrl, style=wx.TE_MULTILINE, size=(560, 60))
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for label, handler in (
			(L("&ตอบกลับ", "&Reply"), self.onReply),
			(L("ปิด/เปิด&ความคิดเห็นอีกครั้ง", "Resolve / re&open"), self.onResolve),
			(L("แสดงความคิดเห็นใ&หม่", "&New comment"), self.onNew),
			(L("รี&เฟรช", "Re&fresh"), lambda e: self.load()),
		):
			b = row.addButton(self, label=label)
			b.Bind(wx.EVT_BUTTON, handler)
		helper.addItem(row)
		close = guiHelper.ButtonHelper(wx.HORIZONTAL)
		closeBtn = close.addButton(self, id=wx.ID_CLOSE, label=L("ปิดหน้าต่าง", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
		helper.addDialogDismissButtons(close)
		self.SetEscapeId(wx.ID_CLOSE)
		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		self.listBox.SetFocus()
		self.load(announce=True)

	def load(self, announce=False, selectId=None):
		def done(comments):
			self.comments = comments
			self._fill(selectId)
			if announce:
				open_ = sum(1 for c in comments if not c.get("resolved"))
				feedback.say(L("ความคิดเห็น %d รายการ ยังไม่ปิด %d", "%d comments, %d open") % (len(comments), open_))

		self._async(lambda: self.client.comments(self.item.id), done)

	def _visible(self):
		if self.showResolved.GetValue():
			return self.comments
		return [c for c in self.comments if not c.get("resolved")]

	def _fill(self, selectId=None):
		visible = self._visible()
		labels = []
		for c in visible:
			author = (c.get("author") or {}).get("displayName", "")
			text = " ".join((c.get("content") or "").split())
			label = "%s: %s" % (author, text[:120])
			replies = [r for r in c.get("replies", []) if not r.get("deleted") and r.get("content")]
			if replies:
				label += L(" (%d คำตอบ)", " (%d replies)") % len(replies)
			if c.get("resolved"):
				label += L(" [ปิดแล้ว]", " [resolved]")
			labels.append(label)
		self.listBox.Set(labels or [L("ไม่มีความคิดเห็น", "No comments")])
		if labels:
			idx = 0
			if selectId:
				idx = next((i for i, c in enumerate(visible) if c["id"] == selectId), 0)
			self.listBox.SetSelection(idx)
		self._showThread()

	def _selected(self):
		visible = self._visible()
		idx = self.listBox.GetSelection()
		if 0 <= idx < len(visible):
			return visible[idx]
		return None

	def _showThread(self):
		c = self._selected()
		if not c:
			self.thread.SetValue("")
			return
		lines = []
		quoted = (c.get("quotedFileContent") or {}).get("value")
		if quoted:
			lines.append(L("ข้อความที่อ้างถึง: ", "Quoted text: ") + quoted)
		lines.append("%s, %s:\r\n%s" % ((c.get("author") or {}).get("displayName", ""),
			local.formatDate(_ts(c.get("createdTime"))), c.get("content", "")))
		for r in c.get("replies", []):
			if r.get("deleted"):
				continue
			who = (r.get("author") or {}).get("displayName", "")
			when = local.formatDate(_ts(r.get("createdTime")))
			if r.get("action") == "resolve":
				lines.append(L("%s ปิดความคิดเห็น, %s", "%s resolved, %s") % (who, when))
			elif r.get("action") == "reopen":
				lines.append(L("%s เปิดอีกครั้ง, %s", "%s reopened, %s") % (who, when))
			if r.get("content"):
				lines.append("%s, %s:\r\n%s" % (who, when, r["content"]))
		self.thread.SetValue("\r\n\r\n".join(lines))

	def _text(self):
		text = self.replyEdit.GetValue().strip()
		if not text:
			feedback.say(L("พิมพ์ข้อความก่อน", "Type the text first"))
			self.replyEdit.SetFocus()
		return text

	def onReply(self, evt):
		c = self._selected()
		text = self._text() if c else None
		if not c or not text:
			return
		self._async(lambda: self.client.reply(self.item.id, c["id"], text), lambda _r: (
			self.replyEdit.SetValue(""), feedback.notify(L("ตอบกลับแล้ว", "Reply sent"), "success"),
			self.load(selectId=c["id"])))

	def onResolve(self, evt):
		c = self._selected()
		if not c:
			return
		action = "reopen" if c.get("resolved") else "resolve"
		text = self.replyEdit.GetValue().strip()
		self._async(lambda: self.client.reply(self.item.id, c["id"], text, action), lambda _r: (
			self.replyEdit.SetValue(""),
			feedback.notify(L("ปิดความคิดเห็นแล้ว", "Comment resolved") if action == "resolve"
				else L("เปิดความคิดเห็นอีกครั้งแล้ว", "Comment reopened"), "success"),
			self.load()))

	def onNew(self, evt):
		text = self._text()
		if not text:
			return
		self._async(lambda: self.client.addComment(self.item.id, text), lambda new: (
			self.replyEdit.SetValue(""), feedback.notify(L("เพิ่มความคิดเห็นแล้ว", "Comment added"), "success"),
			self.load(selectId=new.get("id"))))


class RevisionsDialog(_AsyncDialog):
	@classmethod
	def run(cls, parent, client, item, plugin):
		dlg = cls(parent, client, item, plugin)
		dlg.ShowModal()
		dlg.Destroy()

	def __init__(self, parent, client, item, plugin):
		super().__init__(parent, title=L("ประวัติเวอร์ชัน: ", "Version history: ") + item.name)
		self.client = client
		self.item = item
		self.plugin = plugin
		self.revs = []
		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.listBox = helper.addLabeledControl(L("เวอร์ชัน (ใหม่สุดก่อน):", "Versions (newest first):"),
			wx.ListBox, size=(520, 200), choices=[L("กำลังโหลด...", "Loading...")])
		row = guiHelper.ButtonHelper(wx.HORIZONTAL)
		b = row.addButton(self, label=L("&ดาวน์โหลดเวอร์ชันนี้", "&Download this version"))
		b.Bind(wx.EVT_BUTTON, self.onDownload)
		closeBtn = row.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
		helper.addDialogDismissButtons(row)
		self.SetEscapeId(wx.ID_CLOSE)
		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		self.listBox.SetFocus()
		self._async(lambda: self.client.revisions(self.item.targetId), self._loaded)

	def _loaded(self, revs):
		self.revs = revs
		labels = []
		for r in revs:
			who = (r.get("lastModifyingUser") or {}).get("displayName", "")
			label = local.formatDate(_ts(r.get("modifiedTime")))
			if who:
				label += L(" โดย ", " by ") + who
			if r.get("size"):
				label += ", " + local.formatSize(int(r["size"]))
			if r.get("keepForever"):
				label += L(", เก็บถาวร", ", kept forever")
			labels.append(label)
		self.listBox.Set(labels or [L("ไม่มีประวัติเวอร์ชัน", "No version history")])
		if labels:
			self.listBox.SetSelection(0)
		feedback.say(L("%d เวอร์ชัน", "%d versions") % len(revs))

	def onDownload(self, evt):
		idx = self.listBox.GetSelection()
		if not (0 <= idx < len(self.revs)):
			return
		rev = self.revs[idx]
		item = self.item
		stamp = local.formatDate(_ts(rev.get("modifiedTime"))).replace("/", "-").replace(":", ".")
		base, ext = (item.name, "." + item.exportFormats()[0][0]) if item.isGoogleNative and item.exportFormats() \
			else os.path.splitext(item.name)
		dest = local.uniquePath(local.downloadsFolder(), "%s (%s)%s" % (base, stamp, ext))
		from .transfers import Job
		client = self.client

		def work(job):
			job.currentName = os.path.basename(dest)
			client.downloadRevision(item, rev, dest, job)

		self.plugin.transfers.enqueue(Job("custom", label=L("ดาวน์โหลดเวอร์ชัน ", "Download version ") + stamp, work=work))
