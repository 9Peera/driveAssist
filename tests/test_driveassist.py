"""DriveAssist test suite. Run from the repository root:  python -m unittest discover -s tests -v"""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stubs  # noqa: E402

stubs.install()
import mockgoogle  # noqa: E402
from driveAssist import auth, backend_api, backend_local  # noqa: E402


class FakeJob:
	def __init__(self):
		self.cancelled = False
		self.doneBytes = 0
		self.totalBytes = 0

	def progress(self):
		pass


class LocalBackendTests(unittest.TestCase):
	def setUp(self):
		self.base = tempfile.mkdtemp()
		self.roots = []
		for letter, email in (("G", "work@example.com"), ("H", "me@example.com")):
			root = os.path.join(self.base, letter)
			my = os.path.join(root, "My Drive")
			os.makedirs(os.path.join(my, "งาน", "2026"))
			os.makedirs(os.path.join(root, "Shared drives"))
			with open(os.path.join(my, "งาน", "doc.gsheet"), "w") as f:
				json.dump({"doc_id": "ABC", "email": email}, f)
			with open(os.path.join(my, "a.pdf"), "wb") as f:
				f.write(b"x" * 1000)
			self.roots.append(root)
		c = stubs.conf()
		c["extraRoots"] = "|".join(self.roots)
		c["accountNames"] = "{}"
		backend_local._emailCache.clear()

	def test_detect_multiple_accounts_and_emails(self):
		accounts = backend_local.detectAccounts(withEmail="wait")
		self.assertEqual(len(accounts), 2)
		self.assertEqual([a.email for a in accounts], ["work@example.com", "me@example.com"])
		self.assertTrue(all(a.showName for a in accounts))

	def test_names_crumbs_and_forPath(self):
		accounts = backend_local.detectAccounts()
		backend_local.setAccountName(self.roots[0], "บัญชีงาน")
		path = os.path.join(self.roots[0], "My Drive", "งาน", "2026")
		self.assertEqual(accounts.crumbs(path), "บัญชีงาน > ไดรฟ์ของฉัน > งาน > 2026")

	def test_listing_hides_extension_and_links(self):
		my = os.path.join(self.roots[0], "My Drive", "งาน")
		item = [i for i in backend_local.listDir(my) if i.isGoogleNative][0]
		self.assertEqual(item.displayName(), "doc")
		self.assertEqual(backend_local.googleLink(item), "https://docs.google.com/spreadsheets/d/ABC/edit")

	def test_search_and_unique_path(self):
		results = backend_local.search([self.roots[0]], "a.p", lambda: False)
		self.assertEqual([r.name for r in results], ["a.pdf"])
		self.assertTrue(backend_local.uniquePath(os.path.join(self.roots[0], "My Drive"), "a.pdf").endswith("a (2).pdf"))

	def test_with_account(self):
		self.assertEqual(backend_local.withAccount("https://x/y?q=1", "a@b.com"), "https://x/y?q=1&authuser=a%40b.com")


class GoogleTestCase(unittest.TestCase):
	def setUp(self):
		self.server, self.state, base = mockgoogle.start()
		auth.TOKEN_URL = base + "/token"
		auth.REVOKE_URL = base + "/revoke"
		auth.ABOUT_URL = base + "/drive/v3/about"
		backend_api.API = base + "/drive/v3"
		backend_api.UPLOAD = base + "/upload/drive/v3"
		backend_api.CHUNK = 256 * 1024
		backend_api._sleep = lambda s: None
		self.dir = tempfile.mkdtemp()
		self.store = os.path.join(self.dir, "da", "accounts.dat")

	def tearDown(self):
		self.server.shutdown()

	def browser(self, url):
		q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
		self.assertEqual(q["code_challenge_method"], "S256")
		self.state.challenges["CODE"] = q["code_challenge"]

		def go():
			time.sleep(0.2)
			urllib.request.urlopen(q["redirect_uri"] + "/?code=CODE&state=" + q["state"]).read()

		threading.Thread(target=go, daemon=True).start()

	def login(self, manager):
		done = threading.Event()
		result = {}
		manager.login(lambda e, err: (result.update(email=e, err=err), done.set()))
		done.wait(10)
		return result


class AuthTests(GoogleTestCase):
	def manager(self, defaultPath=None):
		return auth.AccountManager(self.store, openBrowser=self.browser, defaultClientPath=defaultPath)

	def importClient(self, m):
		path = os.path.join(self.dir, "client.json")
		with open(path, "w") as f:
			json.dump({"installed": {"client_id": "1.apps.googleusercontent.com", "client_secret": "S", "project_id": "p1"}}, f)
		m.importClientJson(path)

	def test_login_refresh_reload_remove(self):
		m = self.manager()
		self.importClient(m)
		self.assertEqual(m.projectId(), "p1")
		result = self.login(m)
		self.assertEqual(result, {"email": "p@g.com", "err": None})
		self.assertFalse(m.account("p@g.com")["testing"])
		m.account("p@g.com")["expires_at"] = 0
		self.assertEqual(m.about("p@g.com")["user"]["displayName"], "Peera")
		with open(self.store, "rb") as f:
			self.assertNotIn(b"RT1", f.read())
		self.assertEqual([a["email"] for a in auth.AccountManager(self.store).accounts()], ["p@g.com"])
		self.assertTrue(m.remove("p@g.com"))
		self.assertEqual(m.accounts(), [])

	def test_testing_mode_detected(self):
		self.state.testingMode = True
		m = self.manager()
		self.importClient(m)
		self.login(m)
		self.assertTrue(m.account("p@g.com")["testing"])

	def test_default_client_used_and_stored_per_account(self):
		path = os.path.join(self.dir, "client_default.json")
		with open(path, "w") as f:
			json.dump({"installed": {"client_id": "D.apps.googleusercontent.com", "client_secret": "DS"}}, f)
		m = self.manager(path)
		self.assertTrue(m.usingDefault())
		self.login(m)
		self.assertTrue(m.account("p@g.com")["client"]["default"])

	def test_bad_inputs(self):
		m = self.manager()
		with self.assertRaises(auth.AuthError):
			m.setClient("bad", "x")
		path = os.path.join(self.dir, "web.json")
		with open(path, "w") as f:
			json.dump({"web": {"client_id": "1.apps.googleusercontent.com"}}, f)
		with self.assertRaises(auth.AuthError) as ctx:
			m.importClientJson(path)
		self.assertEqual(ctx.exception.code, "web_client")

	def test_cancel(self):
		m = auth.AccountManager(self.store, openBrowser=lambda url: None)
		self.importClient(m)
		cancel = threading.Event()
		done = threading.Event()
		result = {}
		m.login(lambda e, err: (result.update(err=err.code if err else None), done.set()), cancel)
		time.sleep(0.2)
		cancel.set()
		done.wait(5)
		self.assertEqual(result["err"], "cancelled")


class FakeManager:
	def accessToken(self, email, forceRefresh=False):
		return "TOK"


class DriveApiTests(GoogleTestCase):
	def setUp(self):
		super().setUp()
		self.c = backend_api.DriveClient(FakeManager(), "p@g.com")

	def test_listing_pagination_and_kinds(self):
		items = self.c.listFolder("root")
		self.assertEqual([i.name for i in items], ["รายงาน", "a.pdf", "งาน"])
		self.assertEqual(items[0].kind(), "Google เอกสาร")
		self.assertTrue(items[2].isDir)

	def test_search_quotes(self):
		self.c.search("it's")
		q = [entry for entry in self.state.log if "fullText" in entry[2].get("q", "")][-1][2]["q"]
		self.assertIn("'it\\'s'", q)

	def test_changes(self):
		f = self.c.createFolder("root", "ใหม่")
		self.assertTrue(f.isDir)
		self.assertEqual(self.c.rename("f2", "b.pdf").name, "b.pdf")
		self.assertTrue(self.c.setStarred("f2", True).starred)
		self.c.setTrashed("f2", True)
		self.assertEqual([i.name for i in self.c.trash()], ["b.pdf"])
		self.assertEqual(self.c.move("f2", "d1", ["root"]).parents, ["d1"])
		self.c.deleteForever(f.id)
		with self.assertRaises(auth.AuthError) as ctx:
			self.c.get(f.id)
		self.assertEqual(ctx.exception.code, "notFound")

	def test_read_export_download(self):
		doc = backend_api.ApiItem(self.state.files["f1"])
		self.assertEqual(self.c.readText(doc), "สวัสดี DriveAssist")
		self.c.export(doc, "application/pdf", os.path.join(self.dir, "x.pdf"), FakeJob())
		self.c.download(backend_api.ApiItem(self.state.files["f2"]), os.path.join(self.dir, "y.pdf"), FakeJob())
		with open(os.path.join(self.dir, "y.pdf"), "rb") as f:
			self.assertEqual(f.read(), b"%PDF-")

	def test_upload_multi_chunk(self):
		path = os.path.join(self.dir, "big.bin")
		data = os.urandom(700 * 1024)
		with open(path, "wb") as f:
			f.write(data)
		job = FakeJob()
		item = self.c.upload(path, "root", job)
		self.assertIsNotNone(item)
		self.assertEqual(self.state.uploads["s0"], data)
		self.assertEqual(job.doneBytes, len(data))

	def test_upload_resumes_after_dropped_connection(self):
		path = os.path.join(self.dir, "big.bin")
		data = os.urandom(700 * 1024)
		with open(path, "wb") as f:
			f.write(data)
		# Drop the connection on the second chunk; the client must ask for status and continue
		self.state.fail.append(("PUT", r"/upload/session/", 503))
		self.state.fail.append(("PUT", r"/upload/session/", "drop"))
		job = FakeJob()
		item = self.c.upload(path, "root", job)
		self.assertIsNotNone(item)
		self.assertEqual(self.state.uploads["s0"], data)
		self.assertEqual(job.doneBytes, len(data))

	def test_retry_on_server_errors(self):
		self.state.fail.append(("GET", r"/drive/v3/files$", 503))
		self.state.fail.append(("GET", r"/drive/v3/files$", 429))
		self.assertEqual(len(self.c.listFolder("root")), 3)

	def test_sharing(self):
		self.c.share("f1", "a@b.com", "writer", True, "สวัสดี")
		roles = [(p["role"], p.get("emailAddress")) for p in self.c.permissions("f1")]
		self.assertIn(("writer", "a@b.com"), roles)
		self.c.setLinkSharing("f1", "reader")
		self.c.setLinkSharing("f1", "commenter")
		self.assertEqual([p["role"] for p in self.c.permissions("f1") if p["type"] == "anyone"], ["commenter"])
		self.c.setLinkSharing("f1", None)
		self.assertEqual([p for p in self.c.permissions("f1") if p["type"] == "anyone"], [])


class PhaseCTests(GoogleTestCase):
	def setUp(self):
		super().setUp()
		self.c = backend_api.DriveClient(FakeManager(), "p@g.com")

	def test_structured_html(self):
		from driveAssist import reader
		doc = backend_api.ApiItem(self.state.files["f1"])
		body = reader.sanitizeHtml(reader.decode(self.c.exportBytes(doc, "text/html")))
		self.assertIn("<h1>หัวข้อ</h1>", body)
		self.assertNotIn("style", body)
		self.assertNotIn("<span>", body)
		self.assertIn('href="https://example.com"', body)

	def test_csv_table(self):
		from driveAssist import reader
		table = reader.csvToHtml("ชื่อ,คะแนน\nก,1\n")
		self.assertIn('<th scope="col">ชื่อ</th>', table)
		self.assertIn("<td>1</td>", table)

	def test_ocr_copy_and_upload_conversion(self):
		pdf = backend_api.ApiItem(self.state.files["f2"])
		doc = self.c.ocrCopy(pdf, "th")
		self.assertEqual(doc.mimeType, backend_api.DOC)
		copyCall = [e for e in self.state.log if e[1].endswith("/copy")][-1]
		self.assertEqual(copyCall[2].get("ocrLanguage"), "th")
		path = os.path.join(self.dir, "scan.png")
		with open(path, "wb") as f:
			f.write(b"\x89PNG" + os.urandom(1000))
		self.c.upload(path, "root", convertTo=backend_api.DOC, ocrLanguage="th")
		start = [e for e in self.state.log if e[1] == "/upload/drive/v3/files"][-1]
		self.assertEqual(start[2].get("ocrLanguage"), "th")

	def test_comments_flow(self):
		new = self.c.addComment("f1", "ตรวจหน่อย")
		self.c.reply("f1", new["id"], "ได้เลย")
		self.c.reply("f1", new["id"], "", "resolve")
		comments = self.c.comments("f1")
		self.assertTrue(comments[0]["resolved"])
		self.assertEqual(len(comments[0]["replies"]), 2)

	def test_revisions_download(self):
		revs = self.c.revisions("f2")
		self.assertEqual([r["id"] for r in revs], ["2", "1"])
		dest = os.path.join(self.dir, "old.pdf")
		self.c.downloadRevision(backend_api.ApiItem(self.state.files["f2"]), revs[1], dest)
		with open(dest, "rb") as f:
			self.assertEqual(f.read(), b"OLD-1")
		dest2 = os.path.join(self.dir, "old-doc.pdf")
		doc = backend_api.ApiItem(dict(self.state.files["f1"]))
		doc.exportFormats = lambda: [("pdf", "application/pdf", "PDF")]
		self.c.downloadRevision(doc, revs[1], dest2)
		with open(dest2, "rb") as f:
			self.assertEqual(f.read(), b"EXPORTED-REV")


class PhaseBTests(unittest.TestCase):
	def test_type_filters(self):
		from driveAssist import features
		doc = backend_api.ApiItem({"id": "1", "name": "รายงาน", "mimeType": backend_api.DOC})
		pic = backend_api.ApiItem({"id": "2", "name": "photo", "mimeType": "image/jpeg"})
		folder = backend_api.ApiItem({"id": "3", "name": "งาน", "mimeType": backend_api.FOLDER})
		brf = backend_local.Item("book.brf", "/x/book.brf", False)
		xlsx = backend_local.Item("budget.xlsx", "/x/budget.xlsx", False)
		self.assertTrue(features.matches(doc, "docs"))
		self.assertTrue(features.matches(pic, "images"))
		self.assertFalse(features.matches(pic, "docs"))
		self.assertTrue(features.matches(folder, "folders"))
		self.assertFalse(features.matches(folder, "docs"))
		self.assertTrue(features.matches(brf, "braille"))
		self.assertTrue(features.matches(xlsx, "sheets"))
		self.assertTrue(all(features.matches(i, "all") for i in (doc, pic, folder, brf)))

	def test_favorites_toggle(self):
		from driveAssist import features
		entry = {"account": "g", "path": "/G/My Drive/งาน", "name": "งาน"}
		self.assertTrue(features.toggleFavorite(entry))
		self.assertTrue(features.isFavorite(entry))
		self.assertFalse(features.toggleFavorite(dict(entry)))
		self.assertFalse(features.isFavorite(entry))

	def test_undo_stack(self):
		from driveAssist import features
		said = []
		features.feedback.notify = lambda text, sound: said.append(text)
		features.feedback.say = lambda text: said.append(text)
		log = []
		undo = features.UndoStack()
		undo.push("a", lambda: log.append("undo a"))
		undo.push("b", lambda: log.append("undo b"))
		undo.undo()
		self.assertEqual(log, ["undo b"])
		done = threading.Event()
		undo.push("c", lambda: log.append("undo c"), background=True)
		undo.undo(onDone=done.set)
		self.assertTrue(done.wait(5))
		self.assertEqual(log, ["undo b", "undo c"])
		undo.undo()
		undo.undo()
		self.assertEqual(log[-1], "undo a")
		self.assertIn("ไม่มีอะไรให้เลิกทำ", said[-1])

	def test_create_google_file(self):
		server, state, base = mockgoogle.start()
		try:
			backend_api.API = base + "/drive/v3"
			c = backend_api.DriveClient(FakeManager(), "p@g.com")
			new = c.createFile("root", "บันทึก", backend_api.SHEET)
			self.assertEqual(new.mimeType, backend_api.SHEET)
			self.assertEqual(new.name, "บันทึก")
		finally:
			server.shutdown()


class ClipboardTests(unittest.TestCase):
	def test_external_files_only_after_own_copy(self):
		from driveAssist import winclip
		seq = {"n": 10}
		winclip.sequence = lambda: seq["n"]
		winclip.getFiles = lambda: (["C:/Users/me/a.pdf"], False)
		plugin = type("P", (), {"clipSeq": 10})()
		self.assertEqual(winclip.externalFiles(plugin), ([], False))
		seq["n"] = 11  # copied in File Explorer afterwards
		self.assertEqual(winclip.externalFiles(plugin), (["C:/Users/me/a.pdf"], False))


class DropFilesTests(unittest.TestCase):
	def test_dropfiles_layout(self):
		import struct
		from driveAssist import winclip
		data = winclip.dropFilesBytes(["C:\\a.pdf", "D:\\ข.txt"])
		pFiles, x, y, fNC, fWide = struct.unpack("<IiiII", data[:20])
		self.assertEqual((pFiles, fNC, fWide), (20, 0, 1))
		self.assertEqual(data[20:].decode("utf-16-le"), "C:\\a.pdf\0D:\\ข.txt\0\0")


class BrailleTests(unittest.TestCase):
	def test_translate_with_tbs(self):
		from driveAssist import braille
		folder = tempfile.mkdtemp()
		tbs = os.path.join(folder, "tbs.exe")
		# A stand-in for tbs.exe: records its arguments and writes the -o file
		with open(tbs, "w") as f:
			f.write("#!/bin/sh\necho \"$@\" > \"%s\"\nwhile [ $# -gt 0 ]; do if [ \"$1\" = \"-o\" ]; then echo BRF > \"$2\"; fi; shift; done\n"
				% os.path.join(folder, "args.txt"))
		os.chmod(tbs, 0o755)
		stubs.conf()["brailleProgram"] = tbs
		stubs.conf()["brailleTable"] = "th-g2.ctb"
		src = os.path.join(folder, "เอกสาร.docx")
		open(src, "wb").close()
		out = os.path.join(folder, "out")
		os.makedirs(out)
		done = threading.Event()
		result = {}
		braille.reveal = lambda path: None  # don't start Explorer
		braille.translate(src, onDone=lambda path: (result.update(path=path), done.set()), outDir=out)
		self.assertTrue(done.wait(10))
		self.assertEqual(result["path"], os.path.join(out, "เอกสาร.brf"))
		with open(os.path.join(folder, "args.txt"), encoding="utf-8") as f:
			args = f.read()
		self.assertIn("translate -f", args)
		self.assertIn("--table th-g2.ctb", args)
		stubs.conf()["brailleProgram"] = ""


class NotifierTests(unittest.TestCase):
	def test_announces_only_new_shares(self):
		from driveAssist import notifier
		said = []
		notifier.feedback.notify = lambda text, sound: said.append(text)
		files = [{"id": "a", "name": "old.pdf", "mimeType": "application/pdf", "sharedWithMeTime": "2026-12-01T00:00:00Z"}]

		class Client:
			def _json(self, *a, **k):
				return {"files": list(files)}

		class Account:
			email = "p@g.com"
			client = Client()

		class Manager:
			def account(self, email):
				return {"status": "ok"}

		notifier.apiAccounts = lambda m: [Account()]
		notifier.state.set("notifySeen", {})
		n = notifier.Notifier.__new__(notifier.Notifier)
		n.plugin = type("P", (), {"authManager": Manager()})()
		n.items, n.unread = [], 0
		n._check()
		self.assertEqual(said, [])
		files.insert(0, {"id": "b", "name": "แผน", "mimeType": backend_api.DOC,
			"sharedWithMeTime": "2026-12-12T05:00:00Z", "sharingUser": {"displayName": "สมหญิง"}})
		n._check()
		n._check()
		self.assertEqual(len(said), 1)
		self.assertIn("สมหญิง", said[0])


class ProgressTests(unittest.TestCase):
	def setUp(self):
		from driveAssist import transfers
		self.transfers = transfers
		self.mgr = transfers.TransferManager.__new__(transfers.TransferManager)
		self.said = []
		self._notify = transfers.feedback.notify
		transfers.feedback.notify = lambda text, sound: self.said.append(text)
		self._gap = transfers.MIN_GAP
		transfers.MIN_GAP = 0
		self.conf = stubs.conf()
		self.conf["progressReport"], self.conf["progressEvery"] = True, "p10"

	def tearDown(self):
		self.transfers.feedback.notify = self._notify
		self.transfers.MIN_GAP = self._gap
		self.conf["progressReport"], self.conf["progressEvery"] = True, "p10"

	def run_job(self, chunks=100):
		job = self.transfers.Job("copy", label="วาง big.mp4 ไปที่ เอกสาร", totalBytes=chunks)
		for _ in range(chunks):
			job.doneBytes += 1
			self.mgr._progress(job)
		return job

	def test_percent_steps(self):
		self.run_job()
		self.assertEqual(len(self.said), 9)  # 10..90, never 100 (finish has its own message)
		self.assertEqual(self.said[0], "วาง 10 เปอร์เซ็นต์")
		self.said.clear()
		self.conf["progressEvery"] = "p25"
		self.run_job()
		self.assertEqual(len(self.said), 3)
		self.said.clear()
		self.conf["progressEvery"] = "p1"
		self.run_job()
		self.assertEqual(len(self.said), 99)
		self.assertEqual(self.said[0], "1 เปอร์เซ็นต์")

	def test_off_and_time_mode_are_silent_per_chunk(self):
		self.conf["progressReport"] = False
		self.run_job()
		self.conf["progressReport"], self.conf["progressEvery"] = True, "t30"
		self.run_job()
		self.assertEqual(self.said, [])

	def test_still_working_message(self):
		job = self.transfers.Job("copy", label="วาง big.mp4", totalBytes=200)
		job.doneBytes = 50
		self.assertIn("ยังไม่เสร็จ ทำงานอยู่เบื้องหลัง 25 เปอร์เซ็นต์", self.mgr._stillWorking(job))
		self.assertEqual(len(self.transfers.progressChoiceLabels()), len(self.transfers.PROGRESS_VALUES))

	def test_start_message_says_background(self):
		job = self.transfers.Job("copy", label="วาง big.mp4", totalBytes=5 * 1024 * 1024)
		self.mgr._announceStart(job)
		self.assertIn("เบื้องหลัง", self.said[-1])

	def test_ticker_reminds(self):
		mgr = self.transfers.TransferManager()
		try:
			self.conf["progressEvery"] = "t10"
			job = self.transfers.Job("copy", label="วาง big.mp4", totalBytes=100)
			job.started = time.monotonic()
			job.lastSpoken = job.started - 11
			with mgr._lock:
				mgr._current = job
			time.sleep(1.5)
			self.assertTrue(any("ยังไม่เสร็จ" in t for t in self.said))
		finally:
			with mgr._lock:
				mgr._current = None
			mgr.terminate()


if __name__ == "__main__":
	unittest.main()
