# dashboard/report.py
# The downloadable PDF results report. No Streamlit in here, so it can be tested on its own.
import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import tally
import ui

BLUE = colors.HexColor(ui.IEC_BLUE)
DARK = colors.HexColor("#0F2F4F")
GREY = colors.HexColor("#6B7C8D")
LINE = colors.HexColor("#E3EAF2")
WIDTH_MM = 180


def _style(name, **kw):
    base = dict(fontName="Helvetica", fontSize=9, leading=11, textColor=DARK)
    base.update(kw)
    return ParagraphStyle(name, **base)


def _logo(key, size_mm):
    path = ui.LOGO_DIR / f"{key}.png" if key else None
    return Image(str(path), width=size_mm * mm, height=size_mm * mm, mask="auto") if path and path.exists() else ""


def _bar(share, color_hex, width_mm=46, height_mm=3.8):
    w, h = width_mm * mm, height_mm * mm
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=colors.HexColor("#EDF2F7"), strokeColor=None))
    d.add(Rect(0, 0, max(0.8, w * share / 100), h, fillColor=colors.HexColor(color_hex), strokeColor=None))
    return d


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(GREY)
    canvas.drawString(15 * mm, 9 * mm, "Unofficial prototype on a test blockchain. Not affiliated with, or endorsed by, the Electoral Commission of South Africa.")
    canvas.drawRightString(195 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _party_table(title, subtitle, row, seats, seat_label, parties, spoil, protest):
    """A ranked results table for one ballot. `row` holds votes per party, `seats` seats per party (or None)."""
    n = len(parties)
    valid = sum(row[:n])
    order = sorted(range(n), key=lambda i: (-row[i], i))
    head = _style("hd", fontSize=7.5, leading=9, textColor=GREY)
    right = _style("rh", fontSize=7.5, leading=9, textColor=GREY, alignment=2)
    name_s, num_s = _style("n", fontSize=9.5, leading=11), _style("nu", fontSize=9.5, leading=11, fontName="Helvetica-Bold", alignment=2)
    rows = [[Paragraph("#", head), "", Paragraph("PARTY", head), Paragraph("SUPPORT", head), Paragraph("VOTES", right),
             Paragraph("%", right), Paragraph(seat_label.upper() if seats else "", right)]]
    for rank, i in enumerate(order, start=1):
        p = parties[i]
        pct = row[i] / valid * 100 if valid else 0.0
        rows.append([Paragraph(str(rank), _style("r", textColor=GREY)), _logo(p["logo"], 8.5),
                     Paragraph(f"<b>{escape(p['short'])}</b><br/><font size=7 color='#6B7C8D'>{escape(p['name'])}</font>", name_s),
                     _bar(pct, p["color"]), Paragraph(ui.fmt_int(row[i]), num_s), Paragraph(f"{pct:.2f}", num_s),
                     Paragraph(str(seats[i]) if seats else "", num_s)])
    t = Table(rows, colWidths=[9 * mm, 11 * mm, 51 * mm, 46 * mm, 20 * mm, 14 * mm, 29 * mm], repeatRows=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 1, LINE),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 1), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 1), (-1, -1), 2.5)]))
    cast = valid + spoil + protest
    note = _style("note", fontSize=8, leading=10.5, textColor=GREY)
    extra = Paragraph(f"Valid party votes: <b>{ui.fmt_int(valid)}</b>. Spoilt ballots: <b>{ui.fmt_int(spoil)}</b>. "
                      f"No vote, in protest: <b>{ui.fmt_int(protest)}</b>. Ballots cast: <b>{ui.fmt_int(cast)}</b>. "
                      "Spoilt and protest ballots are not party votes and add to no party.", note)
    return [KeepTogether([Paragraph(f"<b>{escape(title)}</b>", _style("h", fontSize=12, leading=15, textColor=BLUE)),
                          Paragraph(escape(subtitle), _style("s", fontSize=8, leading=10, textColor=GREY)), Spacer(1, 2 * mm), t, Spacer(1, 2 * mm), extra]),
            Spacer(1, 7 * mm)]


def build_pdf(election_name, election_open, state, as_at, latest_block, contract_address, network_name):
    """state is the dict made by tally.build. Returns the PDF as bytes."""
    n = state["party_slots"]
    parties = ui.party_list(n)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=16 * mm,
                            title=f"{election_name} Results", author="Unofficial prototype")
    story = []

    title = Paragraph(f"<b>{escape(election_name)}</b> Results", _style("t", fontSize=16, leading=20, textColor=colors.white))
    sub = Paragraph("<b>" + ("LIVE RESULTS" if election_open else "VOTING CLOSED - FINAL RESULTS") + "</b>", _style("s", fontSize=8.5, leading=11, textColor=colors.white))
    banner = Table([[_logo("iec", 20), [title, sub]]], colWidths=[26 * mm, (WIDTH_MM - 26) * mm])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BLUE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                                ("LINEBELOW", (0, 0), (-1, -1), 2.5, colors.HexColor(ui.IEC_BLUE_DARK))]))
    story += [banner, Spacer(1, 5 * mm)]

    label = _style("l", fontSize=7.5, leading=9, textColor=GREY)
    val = _style("v", fontSize=15, leading=18, fontName="Helvetica-Bold")
    cards = [("VOTERS", ui.fmt_int(state["voters"])), ("BALLOTS COUNTED", ui.fmt_int(state["ballots_counted"])),
             ("NO VOTE (PROTEST)", ui.fmt_int(state["protest"])), ("RESULTS AS AT", as_at)]
    kpi = Table([[Paragraph(a, label) for a, _ in cards], [Paragraph(escape(b), val if i < 3 else _style("v2", fontSize=9.5, leading=18, fontName="Helvetica-Bold")) for i, (_, b) in enumerate(cards)]],
                colWidths=[40 * mm, 45 * mm, 45 * mm, 50 * mm])
    kpi.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE), ("LINEABOVE", (0, 0), (-1, 0), 2.5, BLUE),
                             ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [kpi, Spacer(1, 6 * mm)]

    nat, prov = state["ballots"][1], state["ballots"][0]
    story += _party_table("National ballot: National Assembly", f"All of South Africa. {tally.NATIONAL_SEATS} seats, quota and largest remainder method.",
                          nat["nat"], state["seats_nat"], "Seats", parties, nat["nat"][n], nat["nat"][n + 1])
    combined = [sum(state["seats_prov"][p][i] for p in range(9)) for i in range(n)]
    story += _party_table("Provincial ballot: all provinces combined", f"Seats in all nine provincial legislatures ({sum(tally.PROVINCIAL_SEATS)}).",
                          prov["nat"], combined, "Seats", parties, prov["nat"][n], prov["nat"][n + 1])

    # province by province
    head = _style("hd2", fontSize=7.5, leading=9, textColor=GREY)
    rows = [[Paragraph(x, head) for x in ("PROVINCE", "BALLOTS", "SEATS", "SEATS WON")]]
    cell = _style("c", fontSize=8.5, leading=10.5)
    for p in range(9):
        r = prov["prov"][p]
        won = sorted(((state["seats_prov"][p][i], parties[i]["short"]) for i in range(n) if state["seats_prov"][p][i] > 0), key=lambda x: (-x[0], x[1]))
        text = ", ".join(f"{s} {escape(name)}" for s, name in won) or "No votes counted yet"
        rows.append([Paragraph(f"<b>{tally.PROVINCE_NAMES[p]}</b>", cell), Paragraph(ui.fmt_int(sum(r)), cell), Paragraph(str(tally.PROVINCIAL_SEATS[p]), cell), Paragraph(text, cell)])
    pt = Table(rows, colWidths=[34 * mm, 20 * mm, 14 * mm, 112 * mm], repeatRows=1)
    pt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1, LINE), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                            ("TOPPADDING", (0, 1), (-1, -1), 3), ("BOTTOMPADDING", (0, 1), (-1, -1), 3)]))
    story += [KeepTogether([Paragraph("<b>Provincial legislatures: seats by province</b>", _style("h3", fontSize=12, leading=15, textColor=BLUE)), Spacer(1, 2 * mm), pt]), Spacer(1, 6 * mm)]

    note = _style("note2", fontSize=8, leading=10.5, textColor=GREY)
    story.append(Paragraph(f"<b>Source.</b> These figures are rebuilt from the public vote records of the election smart contract on {escape(network_name)}. "
                           f"Contract address: {escape(contract_address)}. Latest block read: {ui.fmt_int(latest_block)}. Anyone can check them on the block explorer. "
                           "Seats use the quota and largest remainder method on valid party votes only.", note))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
