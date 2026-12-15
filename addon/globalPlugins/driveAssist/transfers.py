# DriveAssist - background copy / move / delete queue with spoken progress
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import queue
import shutil
import threading
import time

import wx

from . import feedback
from .backend_local import formatSize, uniquePath
from .lang import L, conf

CHUNK = 1024 * 1024
# Choices for how often progress is spoken: pN = every N percent, tN = every N seconds
PROGRESS_VALUES = ["p1", "p5", "p10", "p20", "p25", "p30", "p40", "p50", "t10", "t30", "t60", "t120"]
# Shortest gap between two spoken percentages, so speech never falls behind
MIN_GAP = 1.5
# In percent mode, remind the user that work is still running when nothing was said for this long
REMIND_AFTER = 60


def progressSettings():
	"""(enabled, mode, amount) where mode is "p" (percent) or "t" (seconds)."""
	try:
		c = conf()
		enabled = bool(c["progressReport"])
		every = c["progressEvery"]
	except Exception:
		enabled, every = True, "p10"
	if every not in PROGRESS_VALUES:
		every = "p10"
	return enabled, every[0], int(every[1:])


def progressChoiceLabels():
	labels = []
	for value in PROGRESS_VALUES:
		n = int(value[1:])
		if value[0] == "p":
			labels.append(L("ทุก %d เปอร์เซ็นต์", "Every %d percent") % n)
		elif n < 60:
			labels.append(L("ทุก %d วินาที", "Every %d seconds") % n)
		else:
			labels.append(L("ทุก %d นาที", "Every %d minutes") % (n // 60))
	return labels


class Job:
	def __init__(self, op, sources=(), destDir=None, label=None, onDone=None, work=None, totalBytes=0):
		self.op = op  # "copy", "move", "delete", "custom"
		self.work = work  # for "custom": work(job), may raise; sets job.totalBytes/doneBytes
		self._manager = None
		self.sources = list(sources)
		self.destDir = destDir
		self.label = label
		self.onDone = onDone
		self.totalBytes = totalBytes
		self.doneBytes = 0
		self.currentName = ""
		self.errors = []
		self.cancelled = False
		self.lastStep = 0  # last percent step that was spoken
		self.lastSpoken = 0.0  # time of the last progress announcement
		self.started = 0.0
		self.results = []  # (source, destination) of each top-level item, for undo

	def describe(self):
		if self.op == "copy":
			return self.label or L("คัดลอก", "Copying")
		if self.op == "move":
			return self.label or L("ย้าย", "Moving")
		return self.label or L("ลบ", "Deleting")

	def verb(self):
		"""Short word for progress messages: the first word of the label."""
		text = self.describe().strip()
		return text.split()[0] if text else ""

	def progress(self):
		if self._manager is not None:
			self._manager._progress(self)

	def percent(self):
		if not self.totalBytes:
			return 0
		return int(self.doneBytes * 100 / self.totalBytes)


def _sizeOf(path):
	if os.path.isfile(path):
		try:
			return os.path.getsize(path)
		except OSError:
			return 0
	total = 0
	for dirpath, _dirs, files in os.walk(path):
		for f in files:
			try:
				total += os.path.getsize(os.path.join(dirpath, f))
			except OSError:
				pass
	return total


def _sameVolume(a, b):
	return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def _isInside(child, parent):
	c = os.path.normcase(os.path.abspath(child))
	p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
	return c == p or c.startswith(p + os.sep)


class TransferManager:
	def __init__(self):
		self._queue = queue.Queue()
		self._current = None
		self._pending = []
		self._lock = threading.Lock()
		self._thread = threading.Thread(target=self._run, name="DriveAssistTransfers", daemon=True)
		self._stop = False
		self._thread.start()
		self._tick = threading.Event()
		self._ticker = threading.Thread(target=self._tickLoop, name="DriveAssistProgress", daemon=True)
		self._ticker.start()

	def terminate(self):
		self._stop = True
		self._tick.set()
		with self._lock:
			if self._current:
				self._current.cancelled = True
		self._queue.put(None)

	def enqueue(self, job):
		with self._lock:
			self._pending.append(job)
		self._queue.put(job)
		busy = self._current is not None or len(self._pending) > 1
		if busy:
			feedback.notify(L("เพิ่มในคิวแล้ว: ", "Queued: ") + job.describe(), "start")

	def cancelCurrent(self):
		with self._lock:
			job = self._current
		if job:
			job.cancelled = True
			return True
		return False

	def status(self):
		with self._lock:
			job = self._current
			waiting = len(self._pending)
		if not job:
			return L("ไม่มีงานถ่ายโอนไฟล์ที่กำลังทำอยู่", "No file transfers in progress")
		text = L("%s %d เปอร์เซ็นต์", "%s %d percent") % (job.describe(), job.percent())
		if job.totalBytes:
			text += L(" (%s จาก %s)", " (%s of %s)") % (formatSize(job.doneBytes), formatSize(job.totalBytes))
		if job.currentName:
			text += L(", ไฟล์ ", ", file ") + job.currentName
		if waiting:
			text += L(", รอในคิวอีก %d งาน", ", %d more waiting") % waiting
		return text

	# ------------------------------------------------------------ worker

	def _run(self):
		while not self._stop:
			job = self._queue.get()
			if job is None:
				break
			with self._lock:
				if job in self._pending:
					self._pending.remove(job)
				self._current = job
			try:
				self._process(job)
			except Exception as e:  # never let the worker die
				job.errors.append(getattr(e, "message", "") or str(e))
			finally:
				with self._lock:
					self._current = None
			wx.CallAfter(self._finish, job)

	def _finish(self, job):
		if job.cancelled:
			feedback.error(L("ยกเลิกแล้ว: ", "Cancelled: ") + job.describe())
		elif job.errors:
			feedback.error(
				L("%s เสร็จแต่มีข้อผิดพลาด %d รายการ: %s", "%s finished with %d errors: %s")
				% (job.describe(), len(job.errors), job.errors[0])
			)
		else:
			feedback.notify(L("เสร็จแล้ว: ", "Done: ") + job.describe(), "success")
		if job.onDone:
			try:
				job.onDone(job)
			except Exception:
				pass

	def _process(self, job):
		job._manager = self
		job.started = job.lastSpoken = time.monotonic()
		if job.op == "custom":
			self._announceStart(job)
			job.work(job)
			return
		if job.op == "delete":
			self._delete(job)
			return
		job.totalBytes = sum(_sizeOf(s) for s in job.sources)
		self._announceStart(job)
		for src in job.sources:
			if job.cancelled:
				return
			name = os.path.basename(src.rstrip("\\/"))
			if os.path.isdir(src) and _isInside(job.destDir, src):
				job.errors.append(L("วางโฟลเดอร์ไว้ในตัวเองไม่ได้: ", "Cannot put a folder inside itself: ") + name)
				continue
			# Moving inside the same folder does nothing
			if job.op == "move" and os.path.normcase(os.path.dirname(os.path.abspath(src))) == os.path.normcase(os.path.abspath(job.destDir)):
				continue
			dest = uniquePath(job.destDir, name)
			try:
				if job.op == "move" and _sameVolume(src, job.destDir):
					os.rename(src, dest)
					job.results.append((src, dest))
					job.doneBytes += _sizeOf(dest)
					self._progress(job)
				else:
					self._copyAny(job, src, dest)
					if job.op == "move" and not job.cancelled:
						if os.path.isdir(src):
							shutil.rmtree(src)
						else:
							os.remove(src)
			except OSError as e:
				job.errors.append("%s: %s" % (name, e.strerror or e))

	def _copyAny(self, job, src, dest):
		if os.path.isdir(src):
			os.makedirs(dest, exist_ok=True)
			for entry in os.scandir(src):
				if job.cancelled:
					return
				self._copyAny(job, entry.path, os.path.join(dest, entry.name))
			return
		job.currentName = os.path.basename(src)
		with open(src, "rb") as fin, open(dest, "wb") as fout:
			while True:
				if job.cancelled:
					break
				chunk = fin.read(CHUNK)
				if not chunk:
					break
				fout.write(chunk)
				job.doneBytes += len(chunk)
				self._progress(job)
		if job.cancelled:
			try:
				os.remove(dest)
			except OSError:
				pass
			return
		try:
			shutil.copystat(src, dest)
		except OSError:
			pass

	def _announceStart(self, job):
		text = L("เริ่ม", "Starting ") + job.describe()
		if job.totalBytes:
			text += " " + formatSize(job.totalBytes)
		text += L(
			" ทำงานอยู่เบื้องหลัง ใช้เครื่องต่อได้เลย",
			", working in the background, you can keep using your computer")
		wx.CallAfter(feedback.notify, text, "start")

	def _say(self, job, text):
		job.lastSpoken = time.monotonic()
		wx.CallAfter(feedback.notify, text, "progress")

	def _progress(self, job):
		"""Called from the worker after each chunk: percent-step announcements."""
		enabled, mode, amount = progressSettings()
		if not enabled or mode != "p" or not job.totalBytes:
			return
		pct = job.percent()
		step = (pct // amount) * amount
		if step <= job.lastStep or not 0 < step < 100:
			return
		if time.monotonic() - job.lastSpoken < MIN_GAP:
			return  # too soon; the next chunk will say the newer number
		job.lastStep = step
		if amount < 5:
			self._say(job, L("%d เปอร์เซ็นต์", "%d percent") % pct)
		else:
			self._say(job, L("%s %d เปอร์เซ็นต์", "%s %d percent") % (job.verb(), pct))

	def _stillWorking(self, job):
		if job.totalBytes:
			return L("%s ยังไม่เสร็จ ทำงานอยู่เบื้องหลัง %d เปอร์เซ็นต์",
				"%s is still running in the background, %d percent") % (job.verb(), job.percent())
		if job.doneBytes:
			return L("%s ยังไม่เสร็จ ทำงานอยู่เบื้องหลัง ทำไปแล้ว %s",
				"%s is still running in the background, %s done") % (job.verb(), formatSize(job.doneBytes))
		return L("%s ยังไม่เสร็จ ทำงานอยู่เบื้องหลัง", "%s is still running in the background") % job.verb()

	def _tickLoop(self):
		"""Time-based announcements and still-running reminders, even when a read is stalled."""
		while not self._stop:
			self._tick.wait(1)
			if self._stop:
				break
			with self._lock:
				job = self._current
			if not job or job.cancelled or not job.started:
				continue
			enabled, mode, amount = progressSettings()
			if not enabled:
				continue
			quiet = time.monotonic() - job.lastSpoken
			if mode == "t" and quiet >= amount:
				self._say(job, self._stillWorking(job))
			elif mode == "p" and quiet >= REMIND_AFTER:
				self._say(job, self._stillWorking(job))

	def _delete(self, job):
		for src in job.sources:
			if job.cancelled:
				return
			name = os.path.basename(src.rstrip("\\/"))
			job.currentName = name
			try:
				if os.path.isdir(src):
					shutil.rmtree(src)
				else:
					os.remove(src)
			except OSError as e:
				job.errors.append("%s: %s" % (name, e.strerror or e))
