"""Build the downloadable list of terms: site/glossary.pdf for the site, and
offline/glossary.pdf for the offline version, which adds the Bank Rakyat terms.

    pip install reportlab pypdf
    python scripts/build_glossary.py

Run it by hand after changing a definition. The weekly job does not need it.
"""
import io
import re
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
INK, SOFT, LINE, PINE = (HexColor(c) for c in ("#14272b", "#4d6166", "#cfdadb", "#0b4a4f"))

BCBS = ("Basel Committee on Banking Supervision", "BCBS")
BNM = ("Bank Negara Malaysia", "BNM")
BIS_SITE = "https://www.bis.org/committees/bcbs/"

# APA 7. Each source: author in the text (with its short form, if it has one), year, reference, link.
# Listed in reference-list order: by author, ignoring "The", then by year.
SOURCES = {
    "BNM": (BNM, "2025", "Bank Negara Malaysia. (2025, May 8). <i>Frequently asked questions (FAQ) on monetary policy</i>.",
            "https://www.bnm.gov.my/media/crhp0tpn/mps_faq_may25_en.pdf"),
    "BNM FSR": (BNM, "2026", "Bank Negara Malaysia. (2026). Assessing the resilience of financial institutions. In <i>Financial "
                "stability review: Second half 2025</i>.", "https://www.bnm.gov.my/publications/fsr2025h2/ch2c"),
    "Basel 1988": (BCBS, "1988", "Basel Committee on Banking Supervision. (1988). <i>International convergence of capital "
                   "measurement and capital standards</i>. Bank for International Settlements.", "https://www.bis.org/publ/bcbs04a.pdf"),
    "Basel LGD": (BCBS, "2020a", "Basel Committee on Banking Supervision. (2020a). CRE32: IRB approach: Risk components. In <i>Basel "
                  "framework</i>. Bank for International Settlements.",
                  BIS_SITE + "basel-framework/standard/cre/32/inforce/2023-01-01/published/2020-03-27"),
    "Basel minimum": (BCBS, "2020b", "Basel Committee on Banking Supervision. (2020b). RBC20: Calculation of minimum risk-based capital "
                      "requirements. In <i>Basel framework</i>. Bank for International Settlements.",
                      BIS_SITE + "basel-framework/standard/rbc/20/inforce/2023-01-01/published/2020-11-26"),
    "Basel buffers": (BCBS, "2023", "Basel Committee on Banking Supervision. (2023). RBC30: Buffers above the regulatory minimum. In "
                      "<i>Basel framework</i>. Bank for International Settlements.",
                      BIS_SITE + "basel-framework/standard/rbc/30/inforce/2027-01-01/published/2023-11-08"),
    "Basel stress": (BCBS, "2026", "Basel Committee on Banking Supervision. (2026). RMA30: Stress testing. In <i>Basel consolidated "
                     "guidelines</i>. Bank for International Settlements.", BIS_SITE + "basel-consolidated-guidelines/module/rma/30"),
    "CORE": (("The CORE Team", None), "2017", "The CORE Team. (2017). Glossary. In <i>The economy 1.0</i>. CORE Econ.",
             "https://books.core-econ.org/the-economy-v1/book/text/50-02-glossary.html"),
    "OpenStax": (("Greenlaw et al.", None), "2022", "Greenlaw, S. A., Shapiro, D., &amp; MacDonald, D. (2022). <i>Principles of "
                 "economics</i> (3rd ed.). OpenStax.", "https://openstax.org/books/principles-economics-3e/pages/1-introduction"),
    "FPP": (("Hyndman &amp; Athanasopoulos", None), "2021", "Hyndman, R. J., &amp; Athanasopoulos, G. (2021). <i>Forecasting: "
            "Principles and practice</i> (3rd ed.). OTexts.", "https://otexts.com/fpp3/"),
    "IMF": (("Kutlukaya &amp; Yee", None), "2020", "Kutlukaya, M., &amp; Yee, B. K. C. (2020). <i>The treatment of restructured loans "
            "for FSI compilation</i> (Special Series on COVID-19). International Monetary Fund.",
            "https://imf.org/-/media/Files/Publications/covid19-special-notes/"
            "en-special-series-on-covid-19-treatment-of-restructured-loans-for-fsi-compilation.ashx"),
    "EIA": (("U.S. Energy Information Administration", None), "n.d.", "U.S. Energy Information Administration. (n.d.). <i>Table "
            "definitions, sources, and explanatory notes</i>. Retrieved January 1, 2027, from",
            "https://www.eia.gov/dnav/pet/tbldefs/pet_pri_spt_tbldef2.asp"),
}

# (term, definition, how the site uses it, sources). No source means the site's own explanation.
# The citation goes at the end of the definition, or at {cite} if an example of ours follows it.
SECTIONS = [
    ("Economy", [
        ("Gross domestic product (GDP)", "What an economy’s output of finished goods and services is worth over a period, "
         "at market prices. Goods used up in making other goods are left out so nothing is counted twice.", "", ["CORE", "OpenStax"]),
        ("Economic growth", "How fast GDP is rising once price increases have been stripped out. That is what “real” means.",
         "The “Economic Growth” slider. Measured against the same quarter a year earlier.", ["OpenStax"]),
        ("Recession", "A spell in which national output falls. Some economists instead count the whole time output stays below normal.",
         "Used in the names of the two BNM stress tests under “Scenario Selection”.", ["CORE", "OpenStax"]),
        ("Global financial crisis", "The banking crisis of 2008 and the long recession that followed it in many countries.",
         "A ready-made scenario under “Scenario Selection”, and shaded on the History tab from 2008 Q4 to 2009 Q3.", ["CORE"]),
        ("Unemployment rate", "Out of everyone in the labour force, the percentage without a job. The labour force counts people "
         "working and people who want work, not everyone of working age.", "The “Unemployment” slider.", ["CORE"]),
        ("Inflation", "A broad, continuing rise in prices, normally quoted as a percentage over a year.",
         "The “Inflation” slider. Uses the average of the three monthly rates in each quarter.", ["CORE", "OpenStax"]),
        ("Consumer price index (CPI)", "The yardstick behind the inflation rate. It tracks what a fixed shopping basket, typical of what "
         "households buy, costs over time.", "", ["CORE", "OpenStax"]),
        ("Overnight Policy Rate (OPR)", "Malaysia’s policy interest rate, decided by Bank Negara’s Monetary Policy Committee. When it "
         "moves, the rates that banks charge borrowers and pay savers tend to follow.",
         "The “Overnight Policy Rate” slider. Uses the rate in force on the last day of each quarter.", ["BNM", "CORE"]),
        ("Exchange rate", "What one currency costs in another. Quoted as ringgit per US dollar, a higher number means a weaker "
         "ringgit, known as a depreciation. A lower number means a stronger one, known as an appreciation.",
         "The “Exchange rate (RM per US$)” slider.", ["CORE", "OpenStax"]),
        ("Brent crude oil", "A blend of oil from the North Sea whose price is the reference point for many other crude oils.",
         "The “Brent Oil Price (US$ per barrel)” slider.", ["EIA"]),
        ("Point and basis point", "A point (percentage point) is the gap between two percentages: from 3% to 4% is one point. "
         "A basis point is a hundredth of that, so 100 basis points make one point.", "The sliders for growth, unemployment, inflation and the Overnight Policy Rate are in points (“pts”).", []),
        ("Quarter", "Three months. 2026 Q3 is July to September 2026.", "", []),
    ]),
    ("Banks and Lending", [
        ("Bad loans", "Loans that borrowers have stopped repaying properly. The usual test is a payment 90 days or more late, or clear "
         "signs, such as bankruptcy, that the loan won’t be repaid in full. Also called non-performing or impaired loans.",
         "Shown as “Bad loans, % of all loans”. “How bad loans react?” sets how strongly they respond to a shock.", ["IMF"]),
        ("Impaired financing", "The same idea at an Islamic bank. Islamic banks provide “financing” rather than interest-bearing loans.",
         "Used on the Bank Rakyat tab.", []),
        ("Loan growth", "How much larger total lending is than a year ago, in percent.", "Shown as “Loan growth on a year earlier, %”.", []),
        ("Default risk", "The chance that a borrower will not pay back what was lent.", "", ["CORE"]),
        ("Repayment holiday", "A period when borrowers may pause repayments. Loans on pause are not counted as late, so bad loans can "
         "look lower than the stress borrowers are under.", "Why 2020 Q2 to 2021 Q4 is left out of the models.", []),
        ("Salary deduction", "Repayments taken from a borrower’s pay before it reaches them, which lowers the chance of missed payments.",
         "", []),
        ("Bad loans clearing", "Bad loans leaving the books because they are repaid, recovered or written off.",
         "The “Banks clear bad loans over time” box. It uses the pace estimated for Malaysia since 2007.", []),
        ("Credit loss", "The part of a bad loan the bank never gets back, after recoveries.",
         "Shown as “Extra credit losses so far, RM billion”. “Bank profits used to cover losses” sets how much of it profits pay for.", []),
        ("Loss given default (LGD)", "How much of what a borrower owes at the moment of default the bank ends up losing, as a percentage {cite}. "
         "At 40%, the bank loses RM40 of every RM100 owed.",
         "The “Loss on each new bad loan (Loss given default (LGD))” slider. It starts at 40%.", ["Basel LGD"]),
        ("Assets and liabilities", "What a bank owns, mostly loans, and what it owes, mostly deposits. A balance sheet lists both.",
         "", ["CORE", "OpenStax"]),
        ("Bank capital", "What is left for the owners when everything a bank owes is subtracted from everything it owns. Losses come out of this "
         "first, so it protects depositors. Regulators set their own rules on what counts.", "", ["OpenStax", "CORE"]),
        ("Risk-weighted assets", "A bank’s assets added up after scaling each by how risky it is. Safer assets count for less, riskier "
         "ones for more.", "", ["Basel minimum", "Basel 1988"]),
        ("Capital ratio", "A bank’s regulatory capital as a percentage of its risk-weighted assets. The higher it is, the more losses the "
         "bank can take.", "Shown as “Bank capital, % of risk-weighted assets” on the chart and “Capital ratio, %” in the table.", ["Basel minimum"]),
        ("Required minimum, 10.5%", "The international floor for total capital is 8% of risk-weighted assets. A further 2.5%, the capital "
         "conservation buffer, is built up in good times to use in bad ones. A bank that dips into it can keep operating but "
         "faces limits on payouts such as dividends.", "The dashed line on the bank capital chart.", ["Basel minimum", "Basel buffers"]),
        ("Basel I and Basel III", "Two generations of global bank capital rules. Basel I, from 1988, set the 8% standard with simple risk "
         "weights. Basel III is the current version and is stricter about what counts as capital.",
         "The 10.5% line follows Basel III.", ["Basel 1988", "Basel minimum"]),
        ("Capital relief", "A rise in the capital ratio that comes from having fewer risk-weighted assets, not more capital.",
         "Left out on purpose, so slower lending never makes banks look safer.", []),
    ]),
    ("Scenarios", [
        ("Scenario", "A made-up but coherent set of economic conditions, used to ask “what if?” {cite}. It is not a forecast.", "Chosen under “Scenario Selection”, or made by moving the sliders.", ["Basel stress"]),
        ("Shock", "A sudden change that comes from outside, such as a jump in oil prices.",
         "Each slider sets the size of one shock. “How long does it last?” sets its length.", ["CORE"]),
        ("No shock (baseline)", "What the model shows if none of the shocks happen. Results are judged against it.",
         "The dotted line on each chart, and the “no shock” columns under “With and Without the Shock (Over Three Years)”.", ["Basel stress"]),
        ("Stress test", "A check on how a bank, or a whole banking system, would hold up in conditions that are severe but could "
         "really happen.", "", ["Basel stress"]),
        ("AS1 and AS2", "Adverse Scenarios 1 and 2 in Bank Negara’s own stress test: a sharp recession, and a milder but longer one.",
         "Both are under “Scenario Selection”.", ["BNM FSR"]),
    ]),
    ("Results", [
        ("Model", "A simplified set of equations describing how one thing responds to others.", "", []),
        ("Range of estimates", "The effects behind the results are not known exactly. The shaded band covers the middle 80% of results "
         "across plausible values. Real outcomes can still fall outside it.", "The shaded areas on the charts, which hold eight in ten of the estimates.", []),
        ("Regression", "A method that uses past data to estimate how much one measure tends to move when others change.", "", []),
        ("Bayesian estimate", "An estimate that starts from what earlier research suggests and is then revised by new data.",
         "Used for “As they have in Malaysia since 2007” under “How bad loans react?”.", []),
        ("Draws", "Many plausible versions of an estimate, picked at random. Running a scenario through each one gives the range.", "", []),
        ("Student-t distribution", "A pattern of random errors that allows for a few very unusual values, so odd quarters don’t "
         "distort the estimates.", "", []),
        ("Correlation and cause", "Two things can move together without either causing the other. Showing a cause takes evidence of how "
         "one leads to the other.", "Why the exchange-rate effect comes with a warning.", ["CORE"]),
        ("Backtesting", "Refitting a model as if at an earlier date, then comparing its forecast with what happened.",
         "The section “Would It Have Predicted the Past?” on the Accuracy tab.", ["FPP"]),
        ("Typical error", "The usual size of a forecast’s miss, with big misses counting for more. The technical name is root mean "
         "squared error.", "Shown in Table 2 on the Accuracy tab, in percentage points.", ["FPP"]),
        ("Simple guess", "A basic forecast that any useful model should beat. The best known is that nothing changes from the latest value.",
         "The comparison in Table 2 on the Accuracy tab.", ["FPP"]),
    ]),
]

# Terms that only the offline version's Bank Rakyat page uses.
OFFLINE_ONLY = {"Impaired financing", "Salary deduction"}
OFFLINE_NOTES = {"Basel I and Basel III": "The national ratio uses Basel III and Bank Rakyat’s uses Basel I, so don’t compare them."}


def sections(offline):
    if offline:
        return [(name, [(t, d, OFFLINE_NOTES.get(t, use), s) for t, d, use, s in entries]) for name, entries in SECTIONS]
    return [(name, [e for e in entries if e[0] not in OFFLINE_ONLY]) for name, entries in SECTIONS]


# Helvetica and Arial have the same letter widths, so the page is laid out with the PDF library's own
# Helvetica and then labelled as Arial. Arial itself is not ours to hand out, so it is not inside the file:
# the reader's own copy is used. Every Windows PC, Mac and iPhone has one; others show a near-identical font.
ARIAL = {"Helvetica": ("ArialMT", 0, 80), "Helvetica-Bold": ("Arial-BoldMT", 0, 138), "Helvetica-Oblique": ("Arial-ItalicMT", -12, 80)}


def use_arial(source, path):
    writer = PdfWriter(clone_from=source)
    for item in writer._objects:
        if not isinstance(item, DictionaryObject) or item.get("/Type") != "/Font":
            continue
        old = item["/BaseFont"][1:]
        name, slant, stem = ARIAL[old]
        widths = pdfmetrics.getFont(old).widths
        descriptor = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/FontDescriptor"), NameObject("/FontName"): NameObject(f"/{name}"),
            NameObject("/Flags"): NumberObject(32 + (64 if slant else 0)), NameObject("/ItalicAngle"): NumberObject(slant),
            NameObject("/Ascent"): NumberObject(905), NameObject("/Descent"): NumberObject(-212), NameObject("/CapHeight"): NumberObject(716),
            NameObject("/StemV"): NumberObject(stem),
            NameObject("/FontBBox"): ArrayObject(NumberObject(n) for n in (-665, -325, 2000, 1040))}))
        item.update({
            NameObject("/Subtype"): NameObject("/TrueType"), NameObject("/BaseFont"): NameObject(f"/{name}"),
            NameObject("/FirstChar"): NumberObject(32), NameObject("/LastChar"): NumberObject(255),
            NameObject("/Widths"): ArrayObject(FloatObject(w) for w in widths[32:256]), NameObject("/FontDescriptor"): descriptor})
    writer.write(path)


def style(name, size, lead, font="Helvetica", color=INK, **more):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=color, **more)


class Glossary(BaseDocTemplate):
    def afterFlowable(self, flowable):
        if getattr(flowable, "outline", None):
            key = flowable.outline.replace(" ", "-")
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(flowable.outline, key, 0)


def furniture(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(SOFT)
    canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


def web_address(link, width):
    """The link, with any line breaks placed after a slash or hyphen so that no word is cut."""
    lines = [""]
    for piece in re.findall(r"[^/-]*[/-]*", link):
        if stringWidth(lines[-1] + piece, "Helvetica", 11) > width:
            lines.append("")
        lines[-1] += piece
    shown = "<br/>".join(f'<a href="{link}" color="#0b4a4f">{text}</a>' for text in lines)
    return shown if len(lines) == 1 else "<br/>" + shown


def build(path, offline=False):
    chosen = sections(offline)
    title = style("title", 24, 29, "Helvetica-Bold", PINE, spaceAfter=8)
    heading = style("heading", 15, 19, "Helvetica-Bold", PINE, spaceBefore=14, spaceAfter=5)
    term = style("term", 11, 14, "Helvetica-Bold")
    meaning = style("meaning", 11, 14)
    note = style("note", 10, 12.5, color=SOFT, spaceBefore=2)
    order = {key: i for i, key in enumerate(SOURCES, 1)}
    introduced = set()

    def cite(keys):
        """(Author, year; Author, year), with a short form once an institution has been introduced."""
        groups = {}
        for key in sorted(keys, key=order.get):
            groups.setdefault(SOURCES[key][0], []).append(key)
        parts = []
        for (name, short), members in groups.items():
            shown = name if not short else short if short in introduced else f"{name} [{short}]"
            introduced.add(short)
            years = ", ".join(f'<a href="#source{order[k]}" color="#0b4a4f">{SOURCES[k][1]}</a>' for k in members)
            parts.append(f"{shown}, {years}")
        return f"({'; '.join(parts)})"

    def section(text):
        p = Paragraph(text, heading)
        p.outline = text
        return p

    count = sum(len(entries) for _, entries in chosen)
    story = [Paragraph("Glossary", title)]
    for name, entries in chosen:
        story += [CondPageBreak(30 * mm), section(name)]
        rows = []
        for word, text, use, sources in entries:
            if sources and "{cite}" not in text:
                text = text.removesuffix(".") + " {cite}."
            cited = text.replace("{cite}", cite(sources)) if sources else text
            cell = [Paragraph(cited, meaning)]
            if use:
                cell.append(Paragraph(f"On the site: {use}", note))
            rows.append([Paragraph(word, term), cell])
        table = Table(rows, colWidths=[46 * mm, 124 * mm], splitInRow=0)
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.6, LINE),
            ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (0, 0), (0, -1), 8), ("RIGHTPADDING", (1, 0), (1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(table)
    story += [PageBreak(), section("References")]
    reference = style("reference", 11, 16, leftIndent=36, firstLineIndent=-36, spaceAfter=8)
    for key, (_, _, text, link) in SOURCES.items():
        story.append(Paragraph(f'<a name="source{order[key]}"/>{text} {web_address(link, 170 * mm - 40)}', reference))
    draft = io.BytesIO()
    doc = Glossary(draft, pagesize=A4, title="Glossary: Malaysia Banking Scenario Simulator",
                   author="Avinnaash Suresh", subject="Definitions of the economic and banking terms used on the site", lang="en-GB",
                   leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm)
    doc.addPageTemplates(PageTemplate("page", [Frame(20 * mm, 20 * mm, A4[0] - 40 * mm, A4[1] - 38 * mm, 0, 0, 0, 0)], onPage=furniture))
    doc.build(story)
    use_arial(draft, path)
    return count


if __name__ == "__main__":
    unused = set(SOURCES) - {s for _, entries in SECTIONS for *_, sources in entries for s in sources}
    assert not unused, f"sources never cited: {unused}"
    print(build(ROOT / "site" / "glossary.pdf"), "terms in the site glossary")
    print(build(ROOT / "offline" / "glossary.pdf", offline=True), "terms in the offline glossary")
