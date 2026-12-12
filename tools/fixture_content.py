"""Invented resume and job content used by `tools/generate_fixtures.py`.

Every person, employer, school and job here is made up. Emails use `@example.com` and phone
numbers use the reserved `555-01xx` block. Nothing here is copied from a real resume.

Content sets and their layout plan (one set per field of work):

| set          | position order   | date style                              |
|--------------|------------------|-----------------------------------------|
| nursing      | Title - Company  | month-year plus one "Present"           |
| accounting   | Company - Title  | month-year plus "Present"               |
| construction | Title - Company  | year-only                               |
| teaching     | Company - Title  | overlapping ranges                      |
| sales        | Title - Company  | overlapping plus "Present"              |
| software     | Company - Title  | mixed (month-year, year-only, Present)  |
"""

from __future__ import annotations

from dataclasses import dataclass

TITLE_COMPANY = "title-company"
COMPANY_TITLE = "company-title"


@dataclass(frozen=True, slots=True)
class Position:
    title: str
    company: str
    location: str
    start: str
    end: str
    bullets: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Education:
    degree: str
    institution: str
    years: str


@dataclass(frozen=True, slots=True)
class ContentSet:
    field: str
    name: str
    email: str
    phone: str
    link: str
    location: str
    summary: str
    positions: tuple[Position, ...]
    education: Education
    skills: tuple[str, ...]
    order: str
    date_style: str


NURSING = ContentSet(
    field="nursing",
    name="Jordan Example",
    email="jordan.example@example.com",
    phone="555-0100",
    link="linkedin.com/in/jordan-example",
    location="Riverton",
    summary=(
        "Registered nurse with six years of experience on medical-surgical and telemetry units. "
        "Known for calm triage, clear handoffs and careful medication safety. "
        "Works well in busy teams and mentors newer staff."
    ),
    positions=(
        Position(
            title="Registered Nurse",
            company="Lakeside Medical Center",
            location="Riverton",
            start="Apr 2021",
            end="Present",
            bullets=(
                "Assess and monitor up to five patients per shift and escalate changes early.",
                "Administer medications and document doses in the electronic health record.",
                "Teach discharge care plans to patients and their families.",
            ),
        ),
        Position(
            title="Staff Nurse",
            company="Harbor Community Hospital",
            location="Northfield",
            start="Jan 2019",
            end="Mar 2021",
            bullets=(
                "Supported telemetry patients on a cardiac step-down unit.",
                "Led shift huddles that cut handoff errors by a third.",
                "Completed wound care and infection control audits each quarter.",
            ),
        ),
        Position(
            title="Nursing Assistant",
            company="Pine Ridge Care Home",
            location="Riverton",
            start="Jun 2015",
            end="Dec 2018",
            bullets=(
                "Helped residents with daily living tasks and mobility.",
                "Recorded vital signs and reported changes to the charge nurse.",
            ),
        ),
    ),
    education=Education(
        degree="Bachelor of Science in Nursing",
        institution="Northfield State College",
        years="2011 - 2015",
    ),
    skills=("IV therapy", "Triage", "Telemetry", "Wound care", "Charting", "Patient education"),
    order=TITLE_COMPANY,
    date_style="month-year plus one Present",
)

# Twelve short terms for the 3x4 table fixture (single-line cells).
NURSING_TABLE_TERMS: tuple[str, ...] = (
    "IV therapy",
    "Triage",
    "Telemetry",
    "Wound care",
    "Charting",
    "Patient ed",
    "BLS",
    "ACLS",
    "Med admin",
    "Handoffs",
    "Infection control",
    "EHR",
)

ACCOUNTING = ContentSet(
    field="accounting",
    name="Morgan Sample",
    email="morgan.sample@example.com",
    phone="555-0101",
    link="linkedin.com/in/morgan-sample",
    location="Westbrook",
    summary=(
        "Accountant with experience in month-end close, reconciliations and financial reporting. "
        "Strong with spreadsheets and ERP systems. Focused on accurate, well-documented books."
    ),
    positions=(
        Position(
            title="Senior Accountant",
            company="Northwind Ledger",
            location="Westbrook",
            start="Dec 2020",
            end="Present",
            bullets=(
                "Own the month-end close for three legal entities.",
                "Reconcile bank and intercompany accounts within five business days.",
                "Prepare a monthly variance analysis for the finance leadership team.",
            ),
        ),
        Position(
            title="Staff Accountant",
            company="Summit Retail Group",
            location="Lakeview",
            start="Feb 2018",
            end="Nov 2020",
            bullets=(
                "Processed accounts payable and receivable for twelve stores.",
                "Maintained the fixed asset register and depreciation schedules.",
            ),
        ),
    ),
    education=Education(
        degree="Bachelor of Business Administration (Accounting)",
        institution="Westbrook University",
        years="2013 - 2017",
    ),
    skills=("Excel", "QuickBooks", "Reconciliation", "Financial reporting", "Budgeting"),
    order=COMPANY_TITLE,
    date_style="month-year plus Present",
)

CONSTRUCTION = ContentSet(
    field="construction",
    name="Casey Placeholder",
    email="casey.placeholder@example.com",
    phone="555-0102",
    link="linkedin.com/in/casey-placeholder",
    location="Millbrook",
    summary=(
        "Site supervisor with a background in residential and light commercial builds. "
        "Plans schedules, manages subcontractors and keeps projects safe and on budget. "
        "Reads drawings confidently."
    ),
    positions=(
        Position(
            title="Site Supervisor",
            company="Ironwood Builders",
            location="Millbrook",
            start="2017",
            end="2021",
            bullets=(
                "Coordinated five subcontract crews across three active sites.",
                "Ran weekly safety walks and kept an incident-free record for two years.",
                "Tracked material orders against the project budget.",
            ),
        ),
        Position(
            title="Carpenter",
            company="Cedar Point Construction",
            location="Millbrook",
            start="2012",
            end="2016",
            bullets=(
                "Framed walls, roofs and stairs for new homes.",
                "Read blueprints and checked measurements before each cut.",
            ),
        ),
    ),
    education=Education(
        degree="Certificate in Construction Management",
        institution="Millbrook Technical College",
        years="2009 - 2011",
    ),
    skills=("Scheduling", "OSHA 30", "Blueprint reading", "Estimating", "Subcontractor management"),
    order=TITLE_COMPANY,
    date_style="year-only",
)

TEACHING = ContentSet(
    field="teaching",
    name="Riley Mockton",
    email="riley.mockton@example.com",
    phone="555-0103",
    link="linkedin.com/in/riley-mockton",
    location="Eastvale",
    summary=(
        "Secondary school teacher of mathematics with ten years in the classroom. "
        "Builds clear lessons, differentiates for every learner and works closely with families."
    ),
    positions=(
        Position(
            title="Mathematics Teacher",
            company="Eastvale High School",
            location="Eastvale",
            start="2018",
            end="2022",
            bullets=(
                "Plan units with clear learning goals and regular checks for understanding.",
                "Lead the department's end-of-year assessment review.",
                "Run after-school sessions for students who need extra support.",
            ),
        ),
        Position(
            title="Math Teacher",
            company="Lakeview Middle School",
            location="Lakeview",
            start="2015",
            end="2019",
            bullets=(
                "Taught algebra and geometry to classes of up to 30 students.",
                "Introduced weekly problem sets that raised pass rates.",
            ),
        ),
    ),
    education=Education(
        degree="Master of Education (Secondary Mathematics)",
        institution="Eastvale University",
        years="2012 - 2014",
    ),
    skills=("Lesson planning", "Assessment", "Differentiation", "Classroom management"),
    order=COMPANY_TITLE,
    date_style="overlapping ranges",
)

SALES = ContentSet(
    field="sales",
    name="Taylor Fictional",
    email="taylor.fictional@example.com",
    phone="555-0104",
    link="linkedin.com/in/taylor-fictional",
    location="Harborview",
    summary=(
        "Account executive focused on software and services sales to mid-sized companies. "
        "Consistently meets quota through discovery, clear proposals and steady follow-up."
    ),
    positions=(
        Position(
            title="Account Executive",
            company="Bluewater Software",
            location="Harborview",
            start="2019",
            end="Present",
            bullets=(
                "Manage a pipeline of 60 to 80 opportunities across three regions.",
                "Exceeded annual quota in four of the last five years.",
                "Negotiate contracts with procurement and legal teams.",
            ),
        ),
        Position(
            title="Sales Representative",
            company="Greenfield Supplies",
            location="Fairmont",
            start="2016",
            end="2020",
            bullets=(
                "Opened new accounts and grew repeat orders by 25 percent.",
                "Presented product demonstrations to buyers and operations managers.",
            ),
        ),
    ),
    education=Education(
        degree="Bachelor of Arts (Communications)",
        institution="Harborview State University",
        years="2012 - 2016",
    ),
    skills=("CRM", "Negotiation", "Prospecting", "Forecasting", "Salesforce"),
    order=TITLE_COMPANY,
    date_style="overlapping plus Present",
)

SOFTWARE = ContentSet(
    field="software",
    name="Avery Testcase",
    email="avery.testcase@example.com",
    phone="555-0105",
    link="github.com/avery-testcase",
    location="Lakeshore",
    summary=(
        "Software engineer building web services and data pipelines. "
        "Writes tested, readable code and enjoys making slow systems faster. "
        "Works across backend and frontend teams."
    ),
    positions=(
        Position(
            title="Software Engineer",
            company="Quillstone Labs",
            location="Lakeshore",
            start="Jun 2021",
            end="Present",
            bullets=(
                "Build and maintain REST APIs for a document platform.",
                "Cut nightly job run time by half with better indexing.",
                "Review code and mentor two junior engineers.",
            ),
        ),
        Position(
            title="Junior Developer",
            company="Brightpath Analytics",
            location="Lakeshore",
            start="2019",
            end="2021",
            bullets=(
                "Added dashboards and reports used by the operations team.",
                "Wrote automated tests that reduced production incidents.",
            ),
        ),
        Position(
            title="Web Developer",
            company="Tallgrass Digital",
            location="Lakeshore",
            start="Mar 2016",
            end="Dec 2018",
            bullets=(
                "Built responsive sites and internal tools in JavaScript.",
                "Maintained a Python script that generated weekly sales exports.",
            ),
        ),
    ),
    education=Education(
        degree="Bachelor of Science (Computer Science)",
        institution="Lakeshore Institute of Technology",
        years="2012 - 2016",
    ),
    skills=("Python", "SQL", "REST APIs", "Docker", "Git", "Testing"),
    order=COMPANY_TITLE,
    date_style="mixed",
)

CONTENT_SETS: tuple[ContentSet, ...] = (
    NURSING,
    ACCOUNTING,
    CONSTRUCTION,
    TEACHING,
    SALES,
    SOFTWARE,
)

JOB_TEXTS: dict[str, str] = {
    "nursing": (
        "Registered Nurse, Medical-Surgical Unit. Northfield Health is hiring a registered "
        "nurse for a 36-hour weekly shift on our medical-surgical unit. You will assess "
        "patients, give medications safely and tell the care team about changes quickly. "
        "Required: a current nursing licence in the state and at least two years of acute "
        "care experience. Required: current Basic Life Support certification. Required: a "
        "Bachelor of Science in Nursing or an Associate degree in Nursing. Preferred: "
        "Advanced Cardiac Life Support or telemetry experience. Preferred: experience with "
        "electronic health records. Candidates with ACLS are encouraged to apply. You must be "
        "able to work night and weekend rotations. The role includes mentoring new graduates "
        "and taking part in quality improvement projects."
    ),
    "accounting": (
        "Senior Accountant, Financial Close. Westbridge Holdings is looking for a senior "
        "accountant to lead month-end close for our regional group. You will reconcile "
        "accounts, review journal entries and prepare reports for finance leadership. "
        "Required: a Bachelor degree in Accounting or Finance. Required: at least four years "
        "of general ledger experience. Required: strong Excel skills, including pivot tables "
        "and lookups. Preferred: a CPA or CMA qualification. Preferred: experience with "
        "NetSuite or SAP. Candidates with an ACCA or CPA qualification will be considered. "
        "The role requires some travel to our subsidiaries and support for the annual "
        "external audit. Applicants should be comfortable working with large data sets and "
        "documenting controls for internal audit purposes."
    ),
    "construction": (
        "Site Supervisor, Residential Projects. Brackenridge Builders needs a site supervisor "
        "to run two residential projects at the same time. You will schedule trades, manage "
        "subcontractors and keep every site safe. Required: at least five years of "
        "construction experience, with supervision of crews. Required: a current OSHA 10 or "
        "OSHA 30 card. Required: ability to read blueprints and specifications. Preferred: "
        "experience with estimating software. Preferred: a construction management "
        "certificate. Candidates with a valid driver licence or a commercial driver licence "
        "are welcome. You will need a reliable vehicle for travel between sites and must be "
        "comfortable working outdoors. The position is based in our Millbrook office, and you "
        "will report to the project director each week."
    ),
    "teaching": (
        "Secondary Mathematics Teacher. Eastvale Academy is recruiting a mathematics teacher "
        "for Years 9 to 11. You will plan lessons, assess progress and communicate with "
        "families. Required: a teaching credential or a state teaching licence. Required: a "
        "degree in Mathematics or Education. Required: experience teaching algebra or "
        "geometry. Preferred: experience with online learning platforms. Preferred: a "
        "master's degree in education. Applicants with a PGCE or an equivalent credential are "
        "encouraged to apply. Lessons must be differentiated for learners with a range of "
        "needs. The role includes after-school support sessions and participation in "
        "department reviews. Teachers at Eastvale Academy also contribute to extracurricular "
        "clubs and to the wider school community each term."
    ),
    "sales": (
        "Account Executive, Mid-Market. Bluewater Software seeks an account executive to win "
        "and grow relationships with mid-sized companies. You will run discovery calls, "
        "present proposals and close deals. Required: at least three years of B2B sales "
        "experience. Required: a track record of meeting or exceeding quota. Required: "
        "experience with a CRM system such as Salesforce or HubSpot. Preferred: experience "
        "selling software subscriptions. Preferred: strong forecasting and pipeline "
        "management skills. Candidates with a Bachelor degree or equivalent work experience "
        "will be considered. The role involves regular travel within your territory and close "
        "work with our customer success team. Successful candidates build trust quickly and "
        "listen carefully to customer needs."
    ),
    "software": (
        "Software Engineer, Backend Platform. Quillworks is hiring a software engineer to "
        "build and run our document processing platform. You will design APIs, improve data "
        "pipelines and review code. Required: at least three years of professional software "
        "development. Required: proficiency in Python or Go. Required: experience with SQL "
        "databases and REST APIs. Preferred: experience with Docker or Kubernetes. Preferred: "
        "familiarity with cloud services such as AWS or Azure. Candidates with a degree in "
        "Computer Science or a bootcamp background are welcome. You will write automated "
        "tests, take part in on-call rotations and help mentor junior engineers. You will "
        "also contribute to design reviews and write clear documentation for the engineering "
        "team."
    ),
}
