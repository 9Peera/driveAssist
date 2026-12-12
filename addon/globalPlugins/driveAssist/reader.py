# DriveAssist - structured reading window
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Turns documents into clean HTML for NVDA's browseable message, so headings (H),
tables (T), lists (L) and links (K) can be navigated with the usual browse mode keys."""

import csv
import html
import io
import re

from .lang import L

MAX_ROWS = 2000


def decode(raw):
	for enc in ("utf-8-sig", "cp874"):
		try:
			return raw.decode(enc)
		except UnicodeDecodeError:
			continue
	return raw.decode("latin-1")


_DROP_BLOCKS = re.compile(r"<(head|style|script|noscript)\b[^>]*>.*?</\1\s*>", re.I | re.S)
_DROP_ATTRS = re.compile(r"\s(?:style|class|id|dir|width|height|cellpadding|cellspacing|border|bgcolor)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_EMPTY_SPANS = re.compile(r"<span>(.*?)</span>", re.I | re.S)
_GOOGLE_REDIRECT = re.compile(r'href="https://www\.google\.com/url\?q=([^&"]+)[^"]*"', re.I)


def sanitizeHtml(source):
	"""Keep structure (headings, lists, tables, links, image alt text), drop styling noise."""
	text = _DROP_BLOCKS.sub("", source)
	body = re.search(r"<body\b[^>]*>(.*)</body>", text, re.I | re.S)
	if body:
		text = body.group(1)
	text = _DROP_ATTRS.sub("", text)
	for _i in range(3):
		text = _EMPTY_SPANS.sub(r"\1", text)
	# Google wraps links in a redirect; show the real address
	text = _GOOGLE_REDIRECT.sub(lambda m: 'href="%s"' % html.escape(_unquote(m.group(1))), text)
	text = re.sub(r"<p>\s*</p>", "", text)
	return text


def _unquote(value):
	import urllib.parse
	return urllib.parse.unquote(value)


def csvToHtml(text, caption=""):
	rows = list(csv.reader(io.StringIO(text)))
	rows = [r for r in rows if any(cell.strip() for cell in r)]
	if not rows:
		return "<p>%s</p>" % html.escape(L("(ตารางว่าง)", "(empty table)"))
	truncated = len(rows) > MAX_ROWS
	rows = rows[:MAX_ROWS]
	out = ["<table>"]
	if caption:
		out.append("<caption>%s</caption>" % html.escape(caption))
	out.append("<tr>" + "".join('<th scope="col">%s</th>' % html.escape(c) for c in rows[0]) + "</tr>")
	for r in rows[1:]:
		out.append("<tr>" + "".join("<td>%s</td>" % html.escape(c) for c in r) + "</tr>")
	out.append("</table>")
	if truncated:
		out.append("<p>%s</p>" % html.escape(L("แสดง %d แถวแรก", "Showing the first %d rows") % MAX_ROWS))
	return "\n".join(out)


def textToHtml(text):
	paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
	parts = []
	for p in paragraphs:
		p = p.strip("\n")
		if p.strip():
			parts.append("<p>%s</p>" % html.escape(p).replace("\n", "<br>"))
	return "\n".join(parts) or "<p>%s</p>" % html.escape(L("(ไม่มีข้อความ)", "(no text)"))


def page(title, bodyHtml):
	return "<h1>%s</h1>\n%s" % (html.escape(title), bodyHtml)


def forFile(name, raw):
	"""Build reading HTML for a plain file's bytes by its extension."""
	low = name.lower()
	text = decode(raw)
	if low.endswith(".csv"):
		return csvToHtml(text)
	if low.endswith((".html", ".htm")):
		return sanitizeHtml(text)
	return textToHtml(text)


def show(title, bodyHtml):
	from . import compat
	compat.browseable(page(title, bodyHtml), title, isHtml=True)
