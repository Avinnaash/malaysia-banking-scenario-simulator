"""Build the downloadable list of terms: site/glossary.pdf for the site, and
offline/glossary.pdf for the offline version, which adds the Bank Rakyat terms.

    pip install reportlab fonttools brotli
    python scripts/build_glossary.py

Run it by hand after changing a definition. The weekly job does not need it.
"""
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont as SourceFont
from fontTools.varLib.instancer import instantiateVariableFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://avinnaash.github.io/malaysia-banking-scenario-simulator/"
INK, SOFT, LINE, PINE = (HexColor(c) for c in ("#14272b", "#4d6166", "#cfdadb", "#0b4a4f"))

SOURCES = {
    "CORE": ("The CORE Team, <i>The Economy</i>, glossary. The standard introductory economics course at University "
             "College London, Sciences Po Paris and the Toulouse School of Economics, according to its print publisher, "
             "Oxford University Press.",
             "https://books.core-econ.org/the-economy-v1/book/text/50-02-glossary.html"),
    "OpenStax": ("OpenStax, <i>Principles of Economics</i>, third edition, key terms for chapters 19, 22, 27 and 29. "
                 "OpenStax is based at Rice University.",
                 "https://openstax.org/books/principles-economics-3e/pages/19-key-terms"),
    "FPP": ("R. J. Hyndman and G. Athanasopoulos, <i>Forecasting: Principles and Practice</i>, chapters on simple methods "
            "and forecast accuracy.",
            "https://otexts.com/fpp3/toolbox.html"),
    "Basel": ("Basel Committee on Banking Supervision, <i>Basel Framework</i>, risk-based capital requirements (RBC20 and "
              "RBC30).",
              "https://www.bis.org/committees/bcbs/basel-framework/standard/rbc?allChapters=true"),
    "Basel LGD": ("Basel Committee on Banking Supervision, <i>Basel Framework</i>, risk components for credit risk (CRE32).",
                  "https://www.bis.org/committees/bcbs/basel-framework/81396/chapter-no-footnotes.pdf"),
    "Basel 1988": ("Basel Committee on Banking Supervision, <i>International Convergence of Capital Measurement and "
                   "Capital Standards</i>, 1988, as amended.",
                   "https://www.bis.org/publ/bcbs04a.pdf"),
    "BIS": ("Basel Committee on Banking Supervision, <i>Stress testing principles</i>, and the stress testing key terms in "
            "its consolidated guidelines.",
            "https://www.bis.org/committees/bcbs/basel-consolidated-guidelines/module/rma/30"),
    "IMF": ("International Monetary Fund, <i>Financial Soundness Indicators Compilation Guide</i>, 2019, as summarised in "
            "the IMF note on restructured loans.",
            "https://imf.org/-/media/Files/Publications/covid19-special-notes/"
            "en-special-series-on-covid-19-treatment-of-restructured-loans-for-fsi-compilation.ashx"),
    "BNM": ("Bank Negara Malaysia, <i>Frequently Asked Questions on Monetary Policy</i>, May 2025.",
            "https://www.bnm.gov.my/media/crhp0tpn/mps_faq_may25_en.pdf"),
    "BNM FSR": ("Bank Negara Malaysia, <i>Financial Stability Review</i>, second half of 2025.",
                "https://www.bnm.gov.my/publications/fsr2025h2/ch2c"),
    "EIA": ("U.S. Energy Information Administration, petroleum price definitions.",
            "https://www.eia.gov/dnav/pet/tbldefs/pet_pri_spt_tbldef2.asp"),
}

# (term, definition, how the site uses it, sources). No source means the site's own explanation.
SECTIONS = [
    ("The economy", [
        ("Gross domestic product (GDP)", "What an economy’s output of finished goods and services is worth over a period, "
         "at market prices. Goods used up in making other goods are left out so nothing is counted twice.", "", ["CORE", "OpenStax"]),
        ("Economic growth", "How fast GDP is rising once price increases have been stripped out. That is what “real” means.",
         "The change from the same quarter a year earlier.", ["OpenStax"]),
        ("Recession", "A spell in which national output falls. Some economists instead count the whole time output stays below normal.",
         "Used in the names of the two Bank Negara scenarios.", ["CORE", "OpenStax"]),
        ("Global financial crisis", "The banking crisis of 2008 and the long recession that followed it in many countries.",
         "Shaded on the History page from 2008 Q4 to 2009 Q3.", ["CORE"]),
        ("Unemployment rate", "Out of everyone in the labour force, the percentage without a job. The labour force counts people "
         "working and people who want work, not everyone of working age.", "", ["CORE"]),
        ("Inflation", "A broad, continuing rise in prices, normally quoted as a percentage over a year.",
         "The average of the three monthly rates in each quarter.", ["CORE", "OpenStax"]),
        ("Consumer price index (CPI)", "The yardstick behind the inflation rate. It tracks what a fixed shopping basket, typical of what "
         "households buy, costs over time.", "", ["CORE", "OpenStax"]),
        ("Overnight Policy Rate (OPR)", "Malaysia’s policy interest rate, decided by Bank Negara’s Monetary Policy Committee. When it "
         "moves, the rates that banks charge borrowers and pay savers tend to follow.",
         "The rate in force on the last day of each quarter.", ["BNM", "CORE"]),
        ("Exchange rate", "What one currency costs in another. Quoted as ringgit per US dollar, a higher number means a weaker "
         "ringgit (a depreciation) and a lower number a stronger one (an appreciation).",
         "Shown as “Exchange rate (RM per US$)”.", ["CORE", "OpenStax"]),
        ("Brent crude oil", "A blend of oil from the North Sea whose price is the reference point for many other crude oils.",
         "In US dollars a barrel.", ["EIA"]),
        ("Point and basis point", "A point (percentage point) is the gap between two percentages: from 3% to 4% is one point. "
         "A basis point is a hundredth of that, so 100 basis points make one point.", "Sliders for rates are in points (“pts”).", []),
        ("Quarter", "Three months. 2026 Q3 is July to September 2026.", "", []),
    ]),
    ("Banks and lending", [
        ("Bad loans", "Loans that borrowers have stopped repaying properly. The usual test is a payment 90 days or more late, or clear "
         "signs, such as bankruptcy, that the loan won’t be repaid in full. Also called non-performing or impaired loans.",
         "Shown as a percentage of all loans. The site calls this the bad loan ratio.", ["IMF"]),
        ("Impaired financing", "The same idea at an Islamic bank. Islamic banks provide “financing” rather than interest-bearing loans.",
         "Used on the Bank Rakyat page.", []),
        ("Loan growth", "How much larger total lending is than a year ago, in percent.", "", []),
        ("Default risk", "The chance that a borrower will not pay back what was lent.", "", ["CORE"]),
        ("Repayment holiday", "A period when borrowers may pause repayments. Loans on pause are not counted as late, so bad loans can "
         "look lower than the stress borrowers are under.", "Why 2020 Q2 to 2021 Q4 is left out of the models.", []),
        ("Salary deduction", "Repayments taken from a borrower’s pay before it reaches them, which lowers the chance of missed payments.",
         "", []),
        ("Bad loans clearing", "Bad loans leaving the books because they are repaid, recovered or written off.",
         "“Banks clear bad loans over time” uses the pace estimated for Malaysia since 2007.", []),
        ("Credit loss", "The part of a bad loan the bank never gets back, after recoveries.",
         "", []),
        ("Loss given default (LGD)", "How much of what a borrower owes at the moment of default the bank ends up losing, as a percentage. "
         "At 40%, the bank loses RM40 of every RM100 owed.",
         "Set by “Loss on each new bad loan”. It starts at 40%.", ["Basel LGD"]),
        ("Assets and liabilities", "What a bank owns, mostly loans, and what it owes, mostly deposits. A balance sheet lists both.",
         "", ["CORE", "OpenStax"]),
        ("Bank capital", "What is left for the owners when everything a bank owes is subtracted from everything it owns. Losses come out of this "
         "first, so it protects depositors. Regulators set their own rules on what counts.", "", ["OpenStax", "CORE"]),
        ("Risk-weighted assets", "A bank’s assets added up after scaling each by how risky it is. Safer assets count for less, riskier "
         "ones for more.", "", ["Basel", "Basel 1988"]),
        ("Capital ratio", "A bank’s regulatory capital as a percentage of its risk-weighted assets. The higher it is, the more losses the "
         "bank can take.", "Shown as “Bank capital, % of risk-weighted assets”.", ["Basel"]),
        ("Required minimum, 10.5%", "The international floor for total capital is 8% of risk-weighted assets. A further 2.5%, the capital "
         "conservation buffer, is built up in good times to use in bad ones. A bank that dips into it can keep operating but "
         "faces limits on payouts such as dividends.", "The dashed line on the capital chart.", ["Basel"]),
        ("Basel I and Basel III", "Two generations of global bank capital rules. Basel I, from 1988, set the 8% standard with simple risk "
         "weights. Basel III is the current version and is stricter about what counts as capital.",
         "The 10.5% line follows Basel III.", ["Basel 1988", "Basel"]),
        ("Capital relief", "A rise in the capital ratio that comes from having fewer risk-weighted assets, not more capital.",
         "Left out on purpose, so slower lending never makes banks look safer.", []),
    ]),
    ("Scenarios", [
        ("Scenario", "A made-up but coherent set of economic conditions, used to ask “what if?”. It is not a forecast.", "", ["BIS"]),
        ("Shock", "A sudden change that comes from outside, such as a jump in oil prices.",
         "Each slider sets the size of one shock.", ["CORE"]),
        ("No shock (baseline)", "What the model shows if none of the shocks happen. Results are judged against it.",
         "The dotted line on each chart.", ["BIS"]),
        ("Stress test", "A check on how a bank, or a whole banking system, would hold up in conditions that are severe but could "
         "really happen.", "", ["BIS"]),
        ("AS1 and AS2", "Adverse Scenarios 1 and 2 in Bank Negara’s own stress test: a sharp recession, and a milder but longer one.",
         "Both can be loaded in the simulator.", ["BNM FSR"]),
    ]),
    ("Reading the results", [
        ("Model", "A simplified set of equations describing how one thing responds to others.", "", []),
        ("Range of estimates", "The effects behind the results are not known exactly. The shaded band covers the middle 80% of results "
         "across plausible values. Real outcomes can still fall outside it.", "The pink band on the charts.", []),
        ("Regression", "A method that uses past data to estimate how much one measure tends to move when others change.", "", []),
        ("Bayesian estimate", "An estimate that starts from what earlier research suggests and is then revised by new data.",
         "Used for the Malaysian effects.", []),
        ("Draws", "Many plausible versions of an estimate, picked at random. Running a scenario through each one gives the range.", "", []),
        ("Student-t distribution", "A pattern of random errors that allows for a few very unusual values, so odd quarters don’t "
         "distort the estimates.", "", []),
        ("Correlation and cause", "Two things can move together without either causing the other. Showing a cause takes evidence of how "
         "one leads to the other.", "Why the exchange-rate effect comes with a warning.", ["CORE"]),
        ("Tested on the past", "Refitting a model as if at an earlier date, then comparing its forecast with what happened. Also called "
         "backtesting.", "", ["FPP"]),
        ("Typical error", "The usual size of a forecast’s miss, with big misses counting for more. The technical name is root mean "
         "squared error.", "", ["FPP"]),
        ("Simple guess", "A basic forecast that any useful model should beat. The best known is that nothing changes from the latest value.",
         "The comparison on the Accuracy page.", ["FPP"]),
    ]),
]

# Terms that only the offline version's Bank Rakyat page uses.
OFFLINE_ONLY = {"Impaired financing", "Salary deduction"}
OFFLINE_NOTES = {"Basel I and Basel III": "The national ratio uses Basel III and Bank Rakyat’s uses Basel I, so don’t compare them."}


def sections(offline):
    if offline:
        return [(name, [(t, d, OFFLINE_NOTES.get(t, use), s) for t, d, use, s in entries]) for name, entries in SECTIONS]
    return [(name, [e for e in entries if e[0] not in OFFLINE_ONLY]) for name, entries in SECTIONS]


def register_fonts(folder):
    def cut(source, weight, name, **axes):
        font = instantiateVariableFont(SourceFont(ROOT / "site" / "fonts" / source), {"wght": weight, **axes})
        font.flavor = None
        for record in font["name"].names:  # each weight needs its own name, or PDF readers show them all alike
            if record.nameID in (1, 4, 6):
                record.string = name
        path = Path(folder) / f"{name}.ttf"
        font.save(path)
        pdfmetrics.registerFont(TTFont(name, str(path)))

    cut("public-sans-latin-wght-normal.woff2", 400, "Body")
    cut("public-sans-latin-wght-normal.woff2", 680, "BodyBold")
    cut("bricolage-grotesque-latin-wght-normal.woff2", 600, "Heading")
    # No italic is bundled with the site, so book titles use the bold cut.
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="BodyBold", italic="BodyBold", boldItalic="BodyBold")


def style(name, size, lead, font="Body", color=INK, **more):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=color, **more)


class Glossary(BaseDocTemplate):
    def afterFlowable(self, flowable):
        if getattr(flowable, "outline", None):
            key = flowable.outline.replace(" ", "-")
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(flowable.outline, key, 0)


def furniture(canvas, doc):
    canvas.saveState()
    canvas.setFont("Body", 9)
    canvas.setFillColor(SOFT)
    canvas.drawString(20 * mm, 11 * mm, "Malaysia Banking Scenario Simulator: glossary")
    canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build(path, offline=False):
    chosen = sections(offline)
    title = style("title", 26, 30, "Heading", PINE, spaceAfter=8)
    heading = style("heading", 16, 20, "Heading", PINE, spaceBefore=14, spaceAfter=5)
    body = style("body", 11, 15.5, spaceAfter=7)
    term = style("term", 11, 15, "BodyBold")
    meaning = style("meaning", 11, 15)
    note = style("note", 10, 13.5, color=SOFT, spaceBefore=2)
    order = {key: i for i, key in enumerate(SOURCES, 1)}

    def section(text):
        p = Paragraph(text, heading)
        p.outline = text
        return p

    count = sum(len(entries) for _, entries in chosen)
    story = [
        Paragraph("Glossary of terms", title),
        Paragraph(f"Plain-language meanings for the {count} economic, banking and forecasting terms used in the "
                  f'<a href="{SITE}" color="#0b4a4f"><u>Malaysia Banking Scenario Simulator</u></a>.', body),
        Paragraph("Definitions are written in our own words. The numbers in square brackets show the textbook or official source each one "
                  "follows, listed at the end. Entries without a number are this project’s own explanations.", body),
    ]
    for name, entries in chosen:
        story += [CondPageBreak(30 * mm), section(name)]
        rows = []
        for word, text, use, sources in entries:
            tags = " ".join(f'<a href="#source{order[s]}" color="#0b4a4f">[{order[s]}]</a>' for s in sorted(sources, key=order.get))
            cell = [Paragraph(f"{text} {tags}".strip(), meaning)]
            if use:
                cell.append(Paragraph(f"On the site: {use}", note))
            rows.append([Paragraph(word, term), cell])
        table = Table(rows, colWidths=[46 * mm, 124 * mm], splitInRow=0)
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.6, LINE),
            ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (0, 0), (0, -1), 8), ("RIGHTPADDING", (1, 0), (1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(table)
    story += [PageBreak(), section("Sources")]
    for key, (text, link) in SOURCES.items():
        story.append(Paragraph(f'<a name="source{order[key]}"/>[{order[key]}] {text} <a href="{link}" color="#0b4a4f"><u>Open source</u></a>',
                               style("source", 10.5, 14.5, leftIndent=20, firstLineIndent=-20, spaceAfter=5)))
    story += [Spacer(1, 6), Paragraph("Sources were read on 31 December 2026 and 1 January 2027. This is an independent project. None of the authors or "
                                      "institutions listed has reviewed or endorsed this glossary or the simulator.", note)]
    doc = Glossary(str(path), pagesize=A4, title="Glossary of terms: Malaysia Banking Scenario Simulator",
                   author="Avinnaash Suresh", subject="Definitions of the economic and banking terms used on the site", lang="en-GB",
                   leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm)
    doc.addPageTemplates(PageTemplate("page", [Frame(20 * mm, 20 * mm, A4[0] - 40 * mm, A4[1] - 38 * mm, 0, 0, 0, 0)], onPage=furniture))
    doc.build(story)
    return count


if __name__ == "__main__":
    unused = set(SOURCES) - {s for _, entries in SECTIONS for *_, sources in entries for s in sources}
    assert not unused, f"sources never cited: {unused}"
    with tempfile.TemporaryDirectory() as folder:
        register_fonts(folder)
        print(build(ROOT / "site" / "glossary.pdf"), "terms in the site glossary")
        print(build(ROOT / "offline" / "glossary.pdf", offline=True), "terms in the offline glossary")
