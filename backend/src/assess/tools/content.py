"""Demo item content for the seed: four subjects, written to look like real TVET papers."""
from __future__ import annotations

from typing import Any


def mcq(stem: str, correct: str, *wrong: str, topic: str, lo: str, level: str = "recall", marks: int = 2, kw: str = "",
        diff: float = 0.5, expl: str | None = None, fixed_last: bool = False) -> dict[str, Any]:
    opts = [{"body_html": f"<p>{correct}</p>", "is_correct": True}] + [{"body_html": f"<p>{w}</p>"} for w in wrong]
    # Store the correct answer in a stable but not always first position.
    shift = (len(stem) + len(correct)) % len(opts)
    opts = opts[shift:] + opts[:shift]
    for i, o in enumerate(opts):
        o["label"] = chr(65 + i)
    if fixed_last:
        opts[-1]["fixed_position"] = True
    return {"item_type": "mcq_single", "stem_html": f"<p>{stem}</p>", "options": opts, "marks": marks, "topic": topic,
            "outcome_code": lo, "cognitive_level": level, "difficulty_est": diff, "time_est_sec": 60 * marks,
            "keywords": [w for w in kw.split(",") if w] or [topic.lower()], "explanation": expl}


def tf(stem: str, truth: bool, *, topic: str, lo: str, kw: str) -> dict[str, Any]:
    return {"item_type": "true_false", "stem_html": f"<p>{stem}</p>", "marks": 1, "topic": topic, "outcome_code": lo,
            "cognitive_level": "recall", "difficulty_est": 0.3, "time_est_sec": 30, "keywords": kw.split(","),
            "options": [{"label": "A", "body_html": "<p>True</p>", "is_correct": truth},
                        {"label": "B", "body_html": "<p>False</p>", "is_correct": not truth}],
            "key": {"shuffle_options": False}}


def numeric(stem: str, value: float, tol: float, *, unit: str | None = None, topic: str, lo: str, level: str = "application",
            marks: int = 5, kw: str, expl: str, wrong: float) -> dict[str, Any]:
    key: dict[str, Any] = {"value": value, "tolerance": tol}
    if unit:
        key["units"] = [unit]
    return {"item_type": "numeric", "stem_html": f"<p>{stem}</p>", "marks": marks, "topic": topic, "outcome_code": lo,
            "cognitive_level": level, "difficulty_est": 0.55, "time_est_sec": 240, "keywords": kw.split(","), "key": key,
            "explanation": expl, "_wrong": wrong}


MATHS: list[dict[str, Any]] = [
    mcq("Simplify log<sub>2</sub> 8 + log<sub>2</sub> 4.", "5", "6", "12", "32", topic="Logarithms", lo="MATH-N4-LO1",
        kw="logarithms,laws of logs", expl="log₂8 = 3 and log₂4 = 2, so the sum is 5."),
    mcq("Which expression is the derivative of f(x) = 3x<sup>4</sup> − 2x?", "12x<sup>3</sup> − 2", "12x<sup>3</sup>",
        "3x<sup>3</sup> − 2", "12x<sup>4</sup> − 2", topic="Differentiation", lo="MATH-N4-LO4", level="application",
        kw="derivative,power rule", expl="Apply the power rule to each term: 4·3x³ − 2."),
    mcq("sin<sup>2</sup>θ + cos<sup>2</sup>θ equals:", "1", "0", "tan θ", "2", topic="Trigonometry", lo="MATH-N4-LO3",
        kw="identity,trigonometry", expl="This is the Pythagorean identity."),
    mcq("What is the gradient of the line 2y = 6x − 4?", "3", "6", "−2", "2", topic="Functions and graphs", lo="MATH-N4-LO2",
        level="comprehension", kw="gradient,straight line", expl="Divide by 2: y = 3x − 2, so m = 3."),
    mcq("Solve for x: 2<sup>x</sup> = 32", "5", "4", "6", "16", topic="Logarithms", lo="MATH-N4-LO1", kw="exponents,equations",
        expl="32 = 2⁵."),
    numeric("Determine dy/dx at x = 2 if y = x<sup>3</sup> − 4x + 1.", 8, 0, topic="Differentiation", lo="MATH-N4-LO4",
            kw="derivative,gradient at a point", expl="dy/dx = 3x² − 4 = 12 − 4 = 8.", wrong=4),
    numeric("In triangle ABC, a = 7 cm, b = 9 cm and C = 60°. Calculate side c in centimetres, correct to two decimal places.",
            8.19, 0.01, unit="cm", topic="Trigonometry", lo="MATH-N4-LO3", level="application", kw="cosine rule,triangle",
            expl="c² = 7² + 9² − 2(7)(9)cos 60° = 67, so c = 8.19 cm.", wrong=11.4),
    numeric("Evaluate the definite integral of (3x<sup>2</sup> + 2) from x = 0 to x = 2.", 12, 0, topic="Integration",
            lo="MATH-N4-LO5", kw="integral,definite", expl="[x³ + 2x] from 0 to 2 = 8 + 4 = 12.", wrong=10),
    numeric("Convert 150° to radians, correct to three decimal places.", 2.618, 0.001, topic="Trigonometry", lo="MATH-N4-LO3",
            level="recall", kw="radians,conversion", expl="150 × π/180 = 2.618 rad.", wrong=2.5),
    {"item_type": "fill_blank", "stem_html": "<p>The quadratic formula is x = (−b ± √(b² − 4ac)) ÷ [[1]]. The expression "
     "b² − 4ac is called the [[2]].</p>", "marks": 5, "topic": "Algebra", "outcome_code": "MATH-N4-LO1",
     "cognitive_level": "recall", "difficulty_est": 0.35, "time_est_sec": 90, "keywords": ["quadratic formula", "discriminant"],
     "key": {"blanks": [["2a"], ["discriminant"]], "case_sensitive": False}},
    {"item_type": "fill_blank", "stem_html": "<p>In a right-angled triangle, tan θ equals the [[1]] side divided by the [[2]] "
     "side.</p>", "marks": 5, "topic": "Trigonometry", "outcome_code": "MATH-N4-LO3", "cognitive_level": "recall",
     "difficulty_est": 0.3, "time_est_sec": 60, "keywords": ["tangent", "ratios"],
     "key": {"blanks": [["opposite"], ["adjacent"]], "case_sensitive": False}},
    {"item_type": "calculation", "stem_html": "<p>A rectangular sheet of metal measures 12 cm by 8 cm. Equal squares of side "
     "x cm are cut from each corner and the sides are folded up to make an open box.</p><ol><li>Show that the volume is "
     "V = 4x³ − 40x² + 96x.</li><li>Determine the value of x that gives the maximum volume, correct to two decimal places.</li></ol>",
     "marks": 10, "topic": "Differentiation", "outcome_code": "MATH-N4-LO4", "cognitive_level": "analysis", "difficulty_est": 0.75,
     "time_est_sec": 900, "keywords": ["optimisation", "maximum volume"], "_rubric": "calc",
     "explanation": "V = x(12 − 2x)(8 − 2x) = 4x³ − 40x² + 96x. dV/dx = 12x² − 80x + 96 = 0 gives x = 1.57 cm "
                    "(x = 5.10 is outside 0 < x < 4). Accept method marks for a correct derivative."},
    {"item_type": "calculation", "stem_html": "<p>Solve the simultaneous equations 3x + 2y = 12 and x − y = −1. Show all steps "
     "and verify your answer.</p>", "marks": 10, "topic": "Algebra", "outcome_code": "MATH-N4-LO1",
     "cognitive_level": "application", "difficulty_est": 0.45, "time_est_sec": 600, "keywords": ["simultaneous equations"],
     "_rubric": "calc", "explanation": "From x = y − 1: 3(y − 1) + 2y = 12 so y = 3 and x = 2. Verification: 3(2) + 2(3) = 12."},
]

ENGSCI: list[dict[str, Any]] = [
    mcq("The SI unit of power is the:", "watt", "joule", "newton", "pascal", topic="Work, energy and power", lo="ES-N4-LO2",
        kw="power,SI units"),
    mcq("A body moving in a circle at a constant speed has:", "an acceleration towards the centre", "no acceleration",
        "an acceleration along the tangent", "a constant velocity", topic="Kinematics", lo="ES-N4-LO1", level="comprehension",
        kw="circular motion,centripetal"),
    mcq("Which of the following quantities is a vector?", "Displacement", "Mass", "Energy", "Temperature", topic="Kinematics",
        lo="ES-N4-LO1", kw="vector,scalar"),
    mcq("Heat transfer through a solid takes place mainly by:", "conduction", "convection", "radiation", "evaporation",
        topic="Heat", lo="ES-N4-LO4", kw="heat transfer,conduction"),
    mcq("Young's modulus is the ratio of:", "stress to strain", "strain to stress", "force to area", "load to extension",
        topic="Stress and strain", lo="ES-N4-LO3", level="comprehension", kw="elasticity,Young's modulus"),
    numeric("A car accelerates uniformly from rest to 25 m/s in 10 s. Calculate the distance travelled in metres.", 125, 0.5,
            unit="m", topic="Kinematics", lo="ES-N4-LO1", kw="equations of motion,distance",
            expl="s = ½(u + v)t = ½(0 + 25)(10) = 125 m.", wrong=250),
    numeric("A force of 400 N moves a load 15 m in 30 s. Calculate the power developed in watts.", 200, 0.5, unit="W",
            topic="Work, energy and power", lo="ES-N4-LO2", kw="power,work done", expl="P = Fs/t = 400 × 15 ÷ 30 = 200 W.",
            wrong=6000),
    numeric("A steel bar 2 m long extends by 1.2 mm under load. Calculate the strain, giving your answer as a number × 10<sup>−4</sup>.",
            6, 0.05, topic="Stress and strain", lo="ES-N4-LO3", kw="strain,extension",
            expl="Strain = 1.2 × 10⁻³ ÷ 2 = 6 × 10⁻⁴.", wrong=0.6),
    {"item_type": "matching", "stem_html": "<p>Match each quantity with its SI unit.</p>", "marks": 5, "topic": "Units",
     "outcome_code": "ES-N4-LO2", "cognitive_level": "recall", "difficulty_est": 0.25, "time_est_sec": 120,
     "keywords": ["SI units"], "key": {"pairs": [["Force", "newton"], ["Pressure", "pascal"], ["Energy", "joule"],
                                                 ["Frequency", "hertz"], ["Electric charge", "coulomb"]]}},
    {"item_type": "short", "stem_html": "<p>State the law which says that the total momentum of a closed system remains constant.</p>",
     "marks": 5, "topic": "Momentum", "outcome_code": "ES-N4-LO2", "cognitive_level": "recall", "difficulty_est": 0.4,
     "time_est_sec": 90, "keywords": ["momentum", "conservation"],
     "key": {"accepted": ["conservation of momentum", "law of conservation of momentum", "the law of conservation of momentum",
                          "principle of conservation of momentum", "the principle of conservation of momentum"]},
     "_right": "The law of conservation of momentum", "_wrong": "Newton's first law"},
    {"item_type": "short", "stem_html": "<p>Name the type of energy a body has because of its height above a reference level.</p>",
     "marks": 5, "topic": "Work, energy and power", "outcome_code": "ES-N4-LO2", "cognitive_level": "recall", "difficulty_est": 0.2,
     "time_est_sec": 45, "keywords": ["potential energy"], "key": {"accepted": ["potential energy", "gravitational potential energy"]},
     "_right": "Gravitational potential energy", "_wrong": "Kinetic energy"},
    {"item_type": "long", "stem_html": "<p>Explain how a bimetallic strip thermostat controls the temperature of an electric oven. "
     "Refer to linear expansion and to the electrical circuit, and describe a labelled sketch of the strip.</p>", "marks": 10,
     "topic": "Heat", "outcome_code": "ES-N4-LO4", "cognitive_level": "comprehension", "difficulty_est": 0.6, "time_est_sec": 720,
     "keywords": ["thermostat", "bimetallic strip", "expansion"], "_rubric": "explain",
     "explanation": "Two metals with different coefficients of linear expansion are bonded. On heating the strip bends towards the "
                    "metal with the lower coefficient, opening the contacts and switching the element off; on cooling it "
                    "straightens and closes the circuit again. A sketch shows brass and invar, the contacts and the adjustment screw."},
]

BUSENG: list[dict[str, Any]] = [
    mcq("Choose the correctly punctuated sentence.", "The report, which was late, was finally submitted on Friday.",
        "The report which was late, was finally submitted on Friday.", "The report, which was late was finally submitted, on Friday.",
        "The report which, was late was finally submitted on Friday.", topic="Language conventions", lo="BE-L3-LO1",
        level="application", kw="punctuation,commas"),
    mcq("Which word is a synonym for <em>concise</em>?", "Brief", "Lengthy", "Vague", "Careful", topic="Vocabulary",
        lo="BE-L3-LO1", kw="synonyms,vocabulary"),
    mcq("A formal letter that opens with “Dear Ms Naidoo” should close with:", "Yours sincerely", "Yours faithfully", "Cheers",
        "Best wishes", topic="Business correspondence", lo="BE-L3-LO2", level="comprehension", kw="letters,complimentary close"),
    mcq("Which sentence is the passive form of “The manager approved the budget”?", "The budget was approved by the manager.",
        "The manager has approved the budget.", "The budget approves the manager.", "The manager was approving the budget.",
        topic="Language conventions", lo="BE-L3-LO1", level="application", kw="passive voice"),
    mcq("Which of the following is a primary source of information?", "An interview you conducted yourself", "A textbook",
        "An encyclopaedia article", "A newspaper summary of a report", topic="Research skills", lo="BE-L3-LO3", kw="sources,research"),
    {"item_type": "long", "stem_html": "<p>Write a formal email of 150 to 200 words to your supervisor, Mr Dube, requesting two days' "
     "leave to attend a family event. Include a subject line, the dates, how your work will be covered while you are away, and an "
     "appropriate closing.</p>", "marks": 15, "topic": "Business correspondence", "outcome_code": "BE-L3-LO2",
     "cognitive_level": "application", "difficulty_est": 0.5, "time_est_sec": 1200, "keywords": ["email", "formal writing"],
     "_rubric": "writing", "explanation": "Award marks with the rubric. A strong answer is polite and concise, gives exact dates, "
                                           "explains the handover and ends with a professional sign-off."},
    {"item_type": "long", "stem_html": "<p>A customer, Mrs Pillay, complains that the office chair she ordered arrived damaged and "
     "two days late. Write a reply letter of 180 to 220 words that apologises, explains what happened and offers a fair solution.</p>",
     "marks": 15, "topic": "Customer communication", "outcome_code": "BE-L3-LO2", "cognitive_level": "evaluation",
     "difficulty_est": 0.6, "time_est_sec": 1500, "keywords": ["complaint", "letter", "customer service"], "_rubric": "writing",
     "explanation": "Award marks with the rubric. Look for a sincere apology, a brief explanation without blaming others, a concrete "
                    "remedy (replacement, collection, refund or discount) and a courteous close."},
]

COMPRAC: list[dict[str, Any]] = [
    mcq("Which keyboard shortcut copies selected text in Microsoft Windows?", "Ctrl + C", "Ctrl + V", "Ctrl + X", "Ctrl + Z",
        topic="Operating systems", lo="CP-N4-LO1", kw="shortcuts,copy"),
    mcq("In a spreadsheet, the formula =SUM(B2:B6) adds:", "the values in cells B2 to B6", "only cells B2 and B6",
        "the values in column B", "five to the value in B2", topic="Spreadsheets", lo="CP-N4-LO3", level="comprehension",
        kw="SUM,ranges"),
    mcq("What does the absolute reference $A$1 mean in a spreadsheet?", "The reference does not change when the formula is copied",
        "Cell A1 contains a currency value", "Cell A1 is locked for editing", "The formula is hidden", topic="Spreadsheets",
        lo="CP-N4-LO3", level="comprehension", kw="absolute reference"),
    mcq("Which password is the strongest?", "Kh7!mQ2#pL", "password123", "Thandi1990", "qwerty", topic="Computer security",
        lo="CP-N4-LO5", kw="passwords,security"),
    mcq("Mail merge combines a main document with:", "a data source", "a template gallery", "a macro", "a style sheet",
        topic="Word processing", lo="CP-N4-LO2", kw="mail merge"),
    mcq("The default file format of a Microsoft Excel 365 workbook is:", ".xlsx", ".docx", ".pptx", ".csv", topic="Spreadsheets",
        lo="CP-N4-LO3", kw="file formats"),
    mcq("Phishing is:", "a fraudulent attempt to obtain sensitive information", "a way to compress files",
        "a type of spreadsheet chart", "a backup method", topic="Computer security", lo="CP-N4-LO5", kw="phishing,security"),
    mcq("Which function returns the largest value in a range?", "MAX", "MIN", "COUNT", "AVERAGE", topic="Spreadsheets",
        lo="CP-N4-LO3", kw="functions,MAX"),
    mcq("Which feature numbers the pages of a long document automatically?", "Page numbers in the header or footer",
        "Track changes", "Format painter", "Spelling and grammar", topic="Word processing", lo="CP-N4-LO2", kw="page numbering"),
    mcq("A file with the extension .pdf is normally opened with:", "a document reader such as Acrobat Reader", "a spreadsheet program",
        "an image editor only", "a database program", topic="Operating systems", lo="CP-N4-LO1", kw="file types"),
    {"item_type": "ordering", "stem_html": "<p>Put the steps for completing a mail merge in the correct order.</p>", "marks": 5,
     "topic": "Word processing", "outcome_code": "CP-N4-LO2", "cognitive_level": "application", "difficulty_est": 0.45,
     "time_est_sec": 120, "keywords": ["mail merge", "steps"],
     "options": [{"label": "A", "body_html": "<p>Select the document type</p>"}, {"label": "B", "body_html": "<p>Select the recipients</p>"},
                 {"label": "C", "body_html": "<p>Insert the merge fields</p>"}, {"label": "D", "body_html": "<p>Preview the results</p>"},
                 {"label": "E", "body_html": "<p>Complete the merge</p>"}], "key": {"scoring": "partial"}},
    tf("A USB flash drive is an example of secondary storage.", True, topic="Hardware", lo="CP-N4-LO1", kw="storage"),
    tf("Ctrl + S closes the current document.", False, topic="Operating systems", lo="CP-N4-LO1", kw="shortcuts"),
    tf("A database table is made up of records and fields.", True, topic="Databases", lo="CP-N4-LO4", kw="databases"),
    tf("RAM keeps its contents when the computer is switched off.", False, topic="Hardware", lo="CP-N4-LO1", kw="memory"),
    tf("A firewall can block unauthorised network access.", True, topic="Computer security", lo="CP-N4-LO5", kw="firewall"),
]

RUBRICS: dict[str, dict[str, Any]] = {
    "calc": {"name": "Calculation (10)", "criteria": [
        ("Method and working", [("No method", 0), ("Partly correct", 2), ("Mostly correct", 4), ("Complete and correct", 6)]),
        ("Final answer", [("Incorrect", 0), ("Minor error", 1), ("Correct", 2)]),
        ("Presentation and units", [("Unclear", 0), ("Adequate", 1), ("Clear and logical", 2)])]},
    "explain": {"name": "Explanation (10)", "criteria": [
        ("Scientific principle", [("Missing", 0), ("Partly stated", 2), ("Mostly correct", 3), ("Accurate and complete", 4)]),
        ("Operation described", [("Missing", 0), ("Partly described", 2), ("Mostly described", 3), ("Clear sequence", 4)]),
        ("Sketch and terms", [("None", 0), ("Some terms", 1), ("Labelled and precise", 2)])]},
    "writing": {"name": "Business writing (15)", "criteria": [
        ("Content and purpose", [("Off task", 0), ("Some points", 2), ("Most points", 4), ("All points, well judged", 6)]),
        ("Structure and format", [("No format", 0), ("Some format", 2), ("Correct format", 4), ("Polished format", 5)]),
        ("Language and tone", [("Many errors", 0), ("Some errors", 2), ("Few errors, suitable tone", 3), ("Accurate and professional", 4)])]},
}

# Written answers by quality tier (0 weak, 1 fair, 2 strong).
ANSWERS: dict[str, list[str]] = {
    "calc": [
        "<p>V = l x b x h = 12 x 8 x x. I am not sure how to continue.</p>",
        "<p>V = x(12 − 2x)(8 − 2x) = 4x³ − 40x² + 96x. dV/dx = 12x² − 80x + 96 = 0. x = 1.6</p>",
        "<p>Length = 12 − 2x, breadth = 8 − 2x, height = x, so V = x(12 − 2x)(8 − 2x) = 4x³ − 40x² + 96x.</p><p>dV/dx = 12x² − 80x + 96 = 0, "
        "so 3x² − 20x + 24 = 0 and x = (20 ± √112) ÷ 6. x = 5.10 is not possible because 8 − 2x &lt; 0, therefore x = 1.57 cm.</p>",
    ],
    "explain": [
        "<p>The thermostat switches the oven off when it is hot. It uses a strip.</p>",
        "<p>A bimetallic strip is made of two metals like brass and iron. When it gets hot it bends because the metals expand "
        "differently. This opens a switch and the oven element switches off.</p>",
        "<p>A bimetallic strip consists of two metals, for example brass and invar, riveted together. Brass has a higher coefficient of "
        "linear expansion, so when the oven heats up the strip bends towards the invar side. This bending separates the contacts "
        "and breaks the circuit to the heating element. When the oven cools the strip straightens, the contacts close and the "
        "element is switched on again. An adjusting screw sets the gap and therefore the temperature. Sketch: strip fixed at one "
        "end, contacts at the free end, labelled brass, invar, contacts and screw.</p>",
    ],
    "writing6": [
        "<p>hi mr dube i want leave for 2 days because my family have event. thanks</p>",
        "<p>Subject: Leave request</p><p>Dear Mr Dube</p><p>I would like to ask for leave on Thursday and Friday next week because my "
        "cousin is getting married in Durban. My colleague will help with my work while I am away. Please let me know if this is okay.</p>"
        "<p>Regards<br>Lindiwe</p>",
        "<p>Subject: Request for leave on 11 and 12 December</p><p>Dear Mr Dube</p><p>I would like to request two days' annual leave on "
        "Thursday 11 and Friday 12 December to attend my sister's wedding in Durban. I have completed the monthly stock report early, "
        "and Ms Khoza has agreed to handle my customer queries and the daily cash-up while I am away. I have also briefed her on the "
        "two open orders.</p><p>I will be reachable by phone for anything urgent and will be back at work on Monday 15 December. "
        "Thank you for considering my request.</p><p>Kind regards<br>Lindiwe Ngcobo<br>Sales Administrator</p>",
    ],
    "writing7": [
        "<p>Dear Mrs Pillay sorry about the chair. it was the courier fault not ours. you can bring it back.</p>",
        "<p>Dear Mrs Pillay</p><p>We are sorry that your chair arrived damaged and late. The courier had a problem with deliveries "
        "last week. We will send you a new chair or you can get your money back. Please contact us.</p><p>Yours sincerely<br>Customer Service</p>",
        "<p>Dear Mrs Pillay</p><p>Thank you for letting us know about your order. Please accept our sincere apologies that your office "
        "chair arrived damaged and two days later than promised. We have investigated and found that the chair was not packed in its "
        "protective casing before it left our warehouse, which we have since corrected.</p><p>We would like to put this right. A "
        "replacement chair will be delivered to you on Tuesday at no cost, and our driver will collect the damaged chair at the same "
        "time. As a gesture of goodwill we will also refund your delivery fee of R150.</p><p>We value your custom and look forward to "
        "serving you again.</p><p>Yours sincerely<br>Ayesha Khan<br>Customer Care Manager</p>",
    ],
}
SHARED_ESSAY = ("<p>Subject: Leave request for 11 and 12 December</p><p>Dear Mr Dube</p><p>I would like to request two days of leave on "
                "Thursday 11 and Friday 12 December to attend a family wedding in Pietermaritzburg. Before I go I will finish the weekly "
                "orders report, and my colleague Mr Sithole has agreed to answer my emails and process the deliveries while I am away. "
                "I will hand over the open files on Wednesday afternoon so that nothing is delayed. I will be back on Monday morning and "
                "can be reached on my cell phone if anything urgent comes up. Thank you for considering my request.</p>"
                "<p>Kind regards</p>")

FIRST_NAMES = ["Lindiwe", "Thabo", "Ayesha", "Sipho", "Nandi", "Pieter", "Zanele", "Kagiso", "Refilwe", "Ruan", "Nomsa", "Bongani",
               "Priya", "Lethabo", "Musa", "Anele", "Keabetswe", "Tshepo", "Michelle", "Siyabonga", "Palesa", "Junaid", "Karabo",
               "Liam", "Nokuthula", "Vusi", "Amahle", "Dineo", "Themba", "Chantelle", "Mpho", "Sibongile", "Tumelo", "Precious",
               "Kyle", "Naledi", "Lwazi", "Busisiwe", "Hendrik", "Zinhle"]
LAST_NAMES = ["Ngcobo", "Mokoena", "Khan", "Dlamini", "Nkosi", "Venter", "Mabaso", "Molefe", "Sithole", "Pretorius", "Zulu", "Khumalo",
              "Naidoo", "Mahlangu", "Shabalala", "Mthembu", "Modise", "Masilela", "Adams", "Cele", "Radebe", "Pillay", "Maseko",
              "Jacobs", "Ndlovu", "Mabuza", "Buthelezi", "Mokwena", "Hlongwane", "Daniels", "Tau", "Ntuli", "Phiri", "Baloyi",
              "Botha", "Mthethwa", "Gumede", "Nxumalo", "Smit", "Zwane"]


def _pick(rng: Any, options: list[str]) -> str:
    """Rotate through the alternatives by candidate number so that two candidates rarely share several
    sentences (rng carries the candidate number in `rng.k` and a slot counter in `rng.slot`)."""
    k = getattr(rng, "k", None)
    if k is None:
        return str(options[rng.randrange(len(options))])
    rng.slot = getattr(rng, "slot", 0) + 1
    return str(options[(k + rng.slot * (k // len(options) + 1)) % len(options)])


def compose_email(rng: Any, tier: int, name: str) -> str:
    """A leave-request email in the student's own words: sentences vary per student so that honest answers
    do not look alike to the similarity check."""
    if tier == 0:
        return ANSWERS["writing6"][0]
    day = _pick(rng, ["Thursday 11 and Friday 12 December", "Monday 15 and Tuesday 16 December", "Wednesday 10 and Thursday 11 December",
                      "the 17th and 18th of December"])
    why = _pick(rng, ["to attend my sister's wedding in Durban", "because my grandmother turns ninety and the family is gathering in "
                      "Polokwane", "to help my parents move house in Mthatha", "for my cousin's traditional ceremony in Kimberley",
                      "to attend my brother's graduation at the University of the Free State"])
    cover = _pick(rng, ["Ms Khoza has agreed to handle my customer queries", "my colleague Bongani will look after the reception desk",
                        "Mrs Daniels offered to process the delivery notes", "the team leader will reassign my calls for those days",
                        "I arranged for Thabiso to answer my emails"])
    prep = _pick(rng, ["I will finish the monthly stock report before I leave.", "All my filing will be up to date by Wednesday.",
                       "I have already completed the supplier reconciliations for this month.",
                       "The petty cash will be balanced and signed off before I go."])
    close = _pick(rng, ["Thank you for considering my request.", "I appreciate your understanding.", "Please let me know if you need "
                        "anything else from me.", "I look forward to your reply."])
    subject = _pick(rng, ["Request for two days' leave", "Leave application", "Annual leave request", "Request for time off"])
    body = f"<p>Subject: {subject}</p><p>Dear Mr Dube</p><p>I would like to request leave on {day} {why}. "
    if tier == 1:
        return body + f"{cover.capitalize()}. {close}</p><p>Regards<br>{name}</p>"
    back = _pick(rng, ["I will be back at my desk on the following Monday", "I return to work the next working day",
                       "I will be back in the office right after the two days"])
    reach = _pick(rng, ["and can be reached on my cell phone if something urgent comes up.", "and I will check my messages once a day.",
                        "and have left my contact number with the supervisor on duty."])
    return (body + f"{prep} While I am away, {cover}, and I have briefed them on the open orders.</p><p>{back} {reach} {close}</p>"
            f"<p>Kind regards<br>{name}<br>Administrative Assistant</p>")


def compose_complaint(rng: Any, tier: int, name: str) -> str:
    if tier == 0:
        return ANSWERS["writing7"][0]
    apology = _pick(rng, ["Please accept our sincere apologies", "We are very sorry", "I apologise on behalf of the company",
                          "We regret"])
    cause = _pick(rng, ["the chair was not packed in its protective casing", "the courier's vehicle broke down on the N3",
                        "our warehouse sent the order a day late during stock-taking", "the parcel was mislabelled at our depot"])
    remedy = _pick(rng, ["A replacement chair will be delivered to you on Tuesday at no cost",
                         "We will collect the damaged chair and refund the full amount within five working days",
                         "We have dispatched a new chair by overnight courier",
                         "You may choose a replacement or a full refund, whichever suits you"])
    goodwill = _pick(rng, ["we will also refund your delivery fee of R150", "please accept a R200 voucher for your next order",
                           "your next delivery will be free of charge", "we have added a free lumbar cushion to your order"])
    sign = _pick(rng, ["Customer Care Manager", "Customer Service Officer", "Sales Administrator"])
    if tier == 1:
        return (f"<p>Dear Mrs Pillay</p><p>{apology} that your chair arrived damaged and late. The problem was that {cause}. "
                f"{remedy}. Please contact us if you have questions.</p><p>Yours sincerely<br>{name}</p>")
    return (f"<p>Dear Mrs Pillay</p><p>Thank you for letting us know about your order. {apology} that your office chair arrived damaged "
            f"and two days later than promised. We looked into it and found that {cause}, and we have taken steps so that it does "
            f"not happen again.</p><p>{remedy}, and as a gesture of goodwill {goodwill}. We value your custom and hope to serve you "
            f"again.</p><p>Yours sincerely<br>{name}<br>{sign}</p>")
