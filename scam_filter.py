"""Explainable anti-scam filter, gig-platform blocker, and fresher fit scorer.

No external dependencies required. Works both on normalized job dicts from
sources.py and on arbitrary pasted job descriptions via check_job_text().
"""

from __future__ import annotations

import re
from typing import Any

# Hard-block patterns: if matched, the listing is flagged as blocked/scam
HARD_SCAM_PATTERNS: list[tuple[str, str, int]] = [
    (
        r"\b(registration|joining|onboarding|processing|application|security|id\s*card|verification|interview|kit|starter\s*kit)\s+(fee|fees|charge|charges|deposit|amount|payment)\b",
        "Asks for an upfront fee or deposit (real employers never charge applicants)",
        65,
    ),
    (
        r"\b(pay|fee|charge|Rs\.?\s*\d+|INR\s*\d+|\$\s*\d+)\b.{0,35}\b(for|to\s+enroll\s+in|to\s+complete|to\s+unlock|before)\b.{0,30}\b(course|training|certificate|certification|internship|placement|job|offer\s*letter|onboarding)\b",
        "Requires paying for a course, training, or certificate to get the job/internship",
        70,
    ),
    (
        r"\b(paid\s+course|course\s+fee|training\s+fee|certification\s+fee|self[-\s]?funded\s+internship|fee[-\s]?based\s+internship|training[-\s]?cum[-\s]?placement|pay[-\s]?after[-\s]?placement|guaranteed\s+placement\s+after|complete\s+(a|our|this)\s+paid\s+course|mandatory\s+paid\s+training)\b",
        "Paid course / training-cum-placement scheme disguised as a job",
        70,
    ),
    (
        r"\b(buy|purchase)\s+(our|a|the)?\s*(course|module|kit|software|license|starter\s*pack|equipment\s+from\s+us)\b",
        "Asks you to buy a course, kit, or license",
        60,
    ),
    (
        r"\b(earn|make)\s+(rs\.?|inr|₹|\$)\s*\d[\d,]*\s*(per|/|a)\s*(day|hr|hour|week)\b.{0,30}\b(typing|copy[\s-]?paste|form[\s-]?filling|captcha|sms|data\s*entry|simple\s*task|clicking|liking|rating)\b",
        "Classic 'easy daily payout' typing/captcha/task scam pattern",
        70,
    ),
    (
        r"\b(captcha\s+(entry|typing|solving)|copy[\s-]?paste\s+job|sms\s+sending\s+job|form\s+filling\s+job|like\s+and\s+subscribe\s+job|youtube\s+liking\s+job|google\s+review\s+job)\b",
        "Known fake micro-task / typing scam category",
        65,
    ),
    (
        r"\b(network\s+marketing|multi[-\s]?level\s+marketing|\bmlm\b|pyramid\s+scheme|downline|recruit\s+members\s+to\s+earn|investment\s+required|initial\s+investment|crypto\s+deposit|recharge\s+task|prepaid\s+task)\b",
        "MLM, pyramid, or prepaid investment scam indicator",
        75,
    ),
    (
        r"\b(no\s+interview|instant\s+offer\s+letter|direct\s+joining\s+without\s+interview|selected\s+without\s+interview)\b.{0,40}\b(pay|fee|deposit|whatsapp|telegram|register)\b",
        "Promises instant hiring without interview combined with risky contact/payment cues",
        60,
    ),
]

# Soft risk patterns: reduce Trust Score and show warnings
SOFT_SCAM_PATTERNS: list[tuple[str, str, int]] = [
    (
        r"\b(telegram|whatsapp)\b.{0,35}\b(only|contact|dm|message|apply|hr|interview|@)\b|\bt\.me/\w+",
        "Asks applicants to contact/apply via Telegram or WhatsApp",
        25,
    ),
    (
        r"\b(unpaid|no\s+stipend|without\s+pay|zero\s+stipend|unremunerated)\b",
        "Listing appears to be unpaid",
        35,
    ),
    (
        r"\b(100%\s*commission|commission[\s-]?only|no\s+base\s+(salary|pay)|pure\s+commission)\b",
        "Commission-only role with no guaranteed base pay",
        30,
    ),
    (
        r"\b[a-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook|rediffmail|protonmail|gmx)\.(com|in|co\.in)\b",
        "Uses a free personal email address instead of a company domain",
        18,
    ),
    (
        r"\b(earn\s+unlimited|unlimited\s+earning\s+potential|financial\s+freedom|be\s+your\s+own\s+boss|no\s+skills\s+needed.*high\s+pay|guaranteed\s+income)\b",
        "Hype/unrealistic earning claims often found in misleading listings",
        22,
    ),
    (
        r"\b(complete\s+(the|our|a)\s+course|course\s+completion|enroll\s+now|limited\s+seats\s+left|register\s+today\s+for\s+batch|boot\s*camp\s+fee)\b",
        "Mentions course enrollment / batch registration",
        28,
    ),
    (
        r"\b(google\s+form|bit\.ly|tinyurl\.com|forms\.gle)\b",
        "Uses shortened or Google Form link instead of a standard ATS/career page",
        12,
    ),
]

# AI gig / project / crowd-task marketplace indicators (user explicitly wants real jobs, not Mercor/projects)
GIG_PROJECT_PATTERNS: list[tuple[str, str]] = [
    (
        r"\b(ai\s+(?:\w+\s+)?trainer|ai\s+training\s+project|ai\s+(?:\w+\s+)?evaluator|ai\s+(?:\w+\s+)?annotat\w*|rlhf|llm\s+evaluat\w*|model\s+trainer|response\s+rater|search\s+quality\s+rater|ads\s+quality\s+rater|prompt\s+writer\s+project|domain\s+expert\s+for\s+ai|freelance\s+audio\s+evaluat\w*)\b",
        "AI training/rating project gig (not a standard salaried role)",
    ),
    (
        r"\b(task[-\s]?based\s+project|per[-\s]?task\s+pay|no\s+guaranteed\s+hours.*project|flexible\s+project\s+work\s+evaluating|freelance\s+ai\s+contributor|mercor\s+network|outlier\s+platform)\b",
        "Crowd/task marketplace project rather than a regular job",
    ),
]

# Reputable domains / sources bonus
TRUSTED_SOURCES = {
    "remotive",
    "jobicy",
    "himalayas",
    "remoteok",
    "weworkremotely",
    "arbeitnow",
}

# Seniority & experience indicators (strict 0-experience fresher filtering)
SENIOR_TITLE_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|vice\s+president|head\s+of|architect|distinguished|chief|cxo|cto|cfo|ceo|founding|expert|tier\s*3|level\s*3|l3|l4|l5|iii|iv|v)\b",
    re.IGNORECASE,
)
EXPERIENCED_TITLE_RE = re.compile(
    r"\b(mid[\s-]?level|middle|intermediate|2nd\s+level|level\s*2|tier\s*2|l2|engineer\s+2|developer\s+2|analyst\s+2|ii)\b",
    re.IGNORECASE,
)
HIGH_YEARS_RE = re.compile(
    r"\b([2-9]|1[0-9])\s*\+?\s*(years?|yrs?)\b.{0,28}\b(?:of\s+)?(?:experience|exp|professional|commercial|hands[\s-]?on|industry|relevant|work)\b",
    re.IGNORECASE,
)
ZERO_EXP_DESC_RE = re.compile(
    r"\b(no\s+prior\s+experience|0\s*[-–to]+\s*[12]\s*(?:years?|yrs?)|freshers?\s+(?:can|are|welcome)|recent\s+graduate|new\s+graduate|final[\s-]?year|current\s+student|entry[\s-]?level|training\s+provided|we\s+will\s+train|zero\s+experience)\b",
    re.IGNORECASE,
)
FRESHER_TITLE_RE = re.compile(
    r"\b(fresher|entry[\s-]?level|junior|jr\.?|associate|graduate|grad|trainee|intern|internship|apprentice|assistant|coordinator|specialist|executive|analyst|representative|support|helpdesk|qa\s+tester|tester|l1|tier\s*1|new\s+grad|early\s+career|0[\s-]+1|0[\s-]+2)\b",
    re.IGNORECASE,
)
ZERO_EXP_TITLE_RE = re.compile(
    r"\b(fresher|entry[\s-]?level|intern|internship|trainee|apprentice|graduate|grad|new\s+grad|junior|jr\.?|l1|tier\s*1)\b",
    re.IGNORECASE,
)
MID_TITLE_HINTS = re.compile(r"\b(mid[\s-]?level|middle|intermediate|2nd\s+level|level\s*2|tier\s*2|l2|ii)\b", re.IGNORECASE)

# Non-English / non-target script heuristic (user is looking for English remote roles from India)
NON_ENGLISH_TITLE_RE = re.compile(
    r"(\(m/w/d\)|\(m/f/d\)|\(w/m/d\)|\(gn\)|\bmitarbeiter\b|\bentwickler\b|\bberater\b|\bpraktikant\b|\bwerkstudent\b|\bsachbearbeiter\b|\bkundenservice\b|\bvertrieb\b|\bdocente\b|\basistente\b|\basecor\b|\basesor\b|\bventas\b|\bdesarrollador\b|\banalista\b|\baprendiz\b|\bremoto\b|\bturnos\b|\bcampaña\b|\bbecario\b|\bprácticas\b|\bstage\b|\bdéveloppeur\b|\balternance\b|\bcommercial\b|\bdesenvolvedor\b|\bestágio\b|\bgerente\b|\boperador\b)",
    re.IGNORECASE,
)

# Role category matchers
CATEGORY_PATTERNS: dict[str, tuple[str, list[str]]] = {
    "software_it": (
        "Software / Web / IT",
        [
            r"\b(software|developer|engineer|programming|coding|web\s+dev|frontend|front[\s-]?end|backend|back[\s-]?end|full[\s-]?stack|python|javascript|typescript|react|node|java|php|html|css|sql|devops|cloud|it\s+support|technical\s+support|tech\s+support|help\s*desk|qa\b|quality\s+assurance|software\s+test|manual\s+test|automation\s+test|sysadmin|system\s+admin|wordpress|shopify|nocode|no[\s-]?code|low[\s-]?code|api\s+support|application\s+support|support\s+engineer)\b",
        ],
    ),
    "data_analytics": (
        "Data / Analytics",
        [
            r"\b(data\s+analyst|business\s+analyst|bi\s+analyst|analytics|reporting\s+analyst|data\s+operations|data\s+ops|data\s+entry|data\s+specialist|data\s+coordinator|data\s+quality|excel|power\s*bi|tableau|looker|sql|research\s+analyst|market\s+research|junior\s+data|data\s+intern|product\s+analyst|operations\s+analyst)\b",
        ],
    ),
    "support_ops": (
        "Support / VA / Operations",
        [
            r"\b(customer\s+support|customer\s+service|customer\s+success|customer\s+experience|client\s+support|client\s+services|virtual\s+assistant|executive\s+assistant|admin\s+assistant|administrative|operations\s+associate|operations\s+coordinator|operations\s+specialist|back\s+office|order\s+processing|chat\s+support|email\s+support|community\s+manager|community\s+support|moderation|moderator|onboarding\s+specialist|scheduling|billing\s+support|office\s+assistant|project\s+coordinator|logistics\s+coordinator|hr\s+assistant|recruiting\s+coordinator)\b",
        ],
    ),
    "general_fresher": (
        "General Fresher / Other",
        [
            r"\b(content\s+writer|copywriter|editor|proofread|social\s+media|seo|digital\s+marketing|marketing\s+assistant|marketing\s+associate|graphic\s+design|ui/ux|video\s+editor|sales\s+development|sdr|bdr|account\s+coordinator|tutor|instructor|teacher|research\s+assistant|catalog|compliance|trust\s+and\s+safety|junior|associate|trainee|intern|fresher|entry[\s-]?level)\b",
        ],
    ),
}

# Location eligibility classifier (tailored for India-based user)
WORLDWIDE_RE = re.compile(
    r"\b(anywhere|worldwide|global|remote\s*[-–]?\s*global|all\s+countries|international|any\s+location|work\s+from\s+anywhere|no\s+location\s+restriction|anywhere\s+in\s+the\s+world|global\s+remote)\b",
    re.IGNORECASE,
)
INDIA_RE = re.compile(r"\b(india|indian|ist\b|bangalore|bengaluru|mumbai|delhi|hyderabad|pune|chennai|noida|gurgaon|gurugram|kolkata)\b", re.IGNORECASE)
APAC_RE = re.compile(r"\b(apac|asia[\s-]?pacific|south\s+asia|asia|gmt\s*\+\s*5|utc\s*\+\s*5|india)\b", re.IGNORECASE)
RESTRICTED_RE = re.compile(
    r"\b(usa\s+only|us\s+only|united\s+states\s+only|u\.s\.\s+only|canada\s+only|uk\s+only|united\s+kingdom\s+only|eu\s+only|europe\s+only|emea\s+only|latam\s+only|latin\s+america\s+only|australia\s+only|germany\s+only|france\s+only|spain\s+only|mexico\s+only|brazil\s+only|colombia\s+only|philippines\s+only|us\s+citizens?\s+only|authorized\s+to\s+work\s+in\s+the\s+u\.?s\.?|must\s+reside\s+in\s+(the\s+)?(us|usa|uk|canada|eu|europe|germany|australia))\b",
    re.IGNORECASE,
)
EXACT_US_EU_GEO = {
    "usa", "us", "united states", "canada", "uk", "united kingdom", "germany",
    "france", "spain", "italy", "netherlands", "poland", "brazil", "mexico",
    "colombia", "argentina", "chile", "peru", "australia", "new zealand",
    "ireland", "sweden", "norway", "denmark", "switzerland", "austria",
    "belgium", "portugal", "romania", "ukraine", "israel", "south africa",
    "nigeria", "kenya", "philippines", "egypt", "pakistan", "eu", "europe",
    "emea", "latam", "north america", "south america", "americas", "eea",
    "usa, canada", "canada, usa", "uk, ireland", "united states, canada",
}


def strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    # Minimal HTML entity unescape without losing readability
    entities = {
        "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"',
        "&#39;": "'", "&apos;": "'", "&nbsp;": " ", "&ndash;": "-", "&mdash;": "—",
    }
    for k, v in entities.items():
        text = text.replace(k, v)
    text = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))) if int(m.group(1)) < 0x110000 else " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_employment_type(raw_type: str, title: str = "", desc: str = "") -> str:
    blob = f"{raw_type} {title}".lower()
    if any(k in blob for k in ["intern", "internship", "apprentice", "trainee"]):
        return "internship"
    if any(k in blob for k in ["part-time", "part time", "part_time", "parttime"]):
        return "part_time"
    if any(k in blob for k in ["contract", "contractor", "freelance", "fixed term", "fixed-term", "temporary"]):
        return "contract"
    if any(k in blob for k in ["full-time", "full time", "full_time", "fulltime", "permanent", "regular"]):
        return "full_time"
    # Fallback peek at opening snippet of description
    head = (desc or "")[:400].lower()
    if "part-time" in head or "part time" in head:
        return "part_time"
    if "internship" in head:
        return "internship"
    return "full_time"


def classify_location(location: str, desc: str = "", title: str = "") -> str:
    """Return one of: 'india_ok', 'worldwide', 'apac', 'restricted', 'unspecified'."""
    loc = (location or "").strip()
    loc_lower = loc.lower().strip(" ,.-")

    # Check explicit country restriction in job title (e.g. "General Virtual Assistant (Mexico)")
    title_str = title or ""
    if title_str:
        if INDIA_RE.search(title_str):
            return "india_ok"
        m_paren = re.search(
            r"\(\s*(usa|u\.s\.a\.?|us|u\.s\.|canada|uk|united\s+kingdom|mexico|brazil|colombia|argentina|chile|peru|philippines|latam|latin\s+america|europe|eu|emea|germany|france|spain|australia|poland|nigeria|egypt|south\s+africa|kenya|morocco|pakistan|bangladesh|vietnam|indonesia)\s*(?:[-/].*)?\)",
            title_str,
            re.IGNORECASE,
        )
        if m_paren:
            return "restricted"

    if not loc_lower:
        # Check description hints
        head = (desc or "")[:600]
        if INDIA_RE.search(head):
            return "india_ok"
        if WORLDWIDE_RE.search(head):
            return "worldwide"
        if RESTRICTED_RE.search(head):
            return "restricted"
        return "unspecified"

    if INDIA_RE.search(loc_lower):
        return "india_ok"
    if WORLDWIDE_RE.search(loc_lower):
        return "worldwide"
    if APAC_RE.search(loc_lower):
        return "apac"
    if RESTRICTED_RE.search(loc_lower) or loc_lower in EXACT_US_EU_GEO:
        return "restricted"

    # Multi-country lists (e.g. from Himalayas)
    parts = [p.strip().lower() for p in re.split(r"[,;/|]", loc) if p.strip()]
    if len(parts) >= 2:
        if any("india" in p for p in parts):
            return "india_ok"
        if all(p in EXACT_US_EU_GEO for p in parts):
            return "restricted"
        if len(parts) >= 12:
            return "worldwide"
    # Single country / city not matching India/APAC
    if len(parts) == 1 and re.search(
        r"\b(germany|berlin|munich|hamburg|darmstadt|frankfurt|france|paris|london|uk|spain|madrid|barcelona|usa|united states|new york|san francisco|texas|california|florida|toronto|canada|sydney|melbourne|australia|poland|warsaw|brazil|mexico|colombia|argentina|netherlands|amsterdam|dublin|ireland|singapore|japan|tokyo|korea|manila|philippines|dubai|uae|saudi|austria|vienna|zurich|switzerland|stockholm|sweden|oslo|norway|copenhagen|denmark|milan|italy|lisbon|portugal|prague|czech|bucharest|romania|budapest|hungary|egypt|cairo|lagos|nigeria|nairobi|kenya|cape town|johannesburg|morocco|casablanca|rabat|tunisia|turkey|istanbul|vietnam|thailand|malaysia|indonesia)\b",
        loc_lower,
    ):
        return "restricted"

    return "unspecified"


def classify_category(title: str, tags: list[str], desc: str) -> str:
    tag_str = " ".join(tags or [])
    primary_blob = f"{title} {tag_str}"
    # Check title + tags first for accuracy
    for cat_key in ("software_it", "data_analytics", "support_ops", "general_fresher"):
        _, patterns = CATEGORY_PATTERNS[cat_key]
        if any(re.search(p, primary_blob, re.IGNORECASE) for p in patterns):
            return cat_key
    # Fallback to description start
    head = (desc or "")[:800]
    for cat_key in ("software_it", "data_analytics", "support_ops", "general_fresher"):
        _, patterns = CATEGORY_PATTERNS[cat_key]
        if any(re.search(p, head, re.IGNORECASE) for p in patterns):
            return cat_key
    return "other"


def is_english_job(title: str, desc: str) -> bool:
    if NON_ENGLISH_TITLE_RE.search(title or ""):
        return False
    # Check for heavy non-ASCII scripts in title (Cyrillic, CJK, Arabic, etc. — allow common symbols)
    non_latin = sum(1 for ch in (title or "") if ord(ch) > 0x024F and ch not in "–—’‘“”•₹€£•·|/")
    if len(title or "") > 0 and non_latin / len(title) > 0.25:
        return False
    # Quick common Spanish/German stopword density check in first 400 chars
    sample = f" {(title or '')} {(desc or '')[:350]} ".lower()
    foreign_hits = sum(
        sample.count(w)
        for w in [" para ", " con ", " los ", " las ", " una ", " del ", " que ", " por ", " und ", " für ", " mit ", " der ", " die ", " das ", " ist ", " bei ", " pour ", " avec ", " vous ", " dans ", " com ", " uma ", " você "]
    )
    return foreign_hits < 4


NEGATION_OR_BENEFIT_RE = re.compile(
    r"\b(never|do\s+not|don['’]t|does\s+not|doesn['’]t|will\s+not|won['’]t|no|zero|without|free\s+of|not\s+charge|reimburs\w*|cover(?:s|ed|ing)?|company[\s-]?paid|employer[\s-]?paid|we\s+pay|paid\s+by\s+(?:the\s+)?company|stipend\s+for|allowance\s+for)\b",
    re.IGNORECASE,
)


def _is_negated_or_reimbursed(text: str, start: int, end: int) -> bool:
    """Detect legitimate disclaimers like 'we never charge application fees' or 'certification fee reimbursement'."""
    prefix = text[max(0, start - 65):start]
    suffix = text[end:min(len(text), end + 35)]
    if NEGATION_OR_BENEFIT_RE.search(prefix):
        return True
    if re.search(r"^\s*(reimburs\w*|covered|allowance|stipend|waived)", suffix, re.IGNORECASE):
        return True
    return False


def check_job_text(
    text: str,
    title: str = "",
    company: str = "",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Analyze any job posting text for paid-course scams, fees, or gig-platform projects."""
    cfg = config or {}
    filters = cfg.get("filters", {})
    blocked_companies = [c.strip().lower() for c in filters.get("blocked_companies", []) if c.strip()]
    blocked_keywords = [k.strip().lower() for k in filters.get("blocked_keywords", []) if k.strip()]

    full_text = f"{title}\n{company}\n{text}"
    full_lower = full_text.lower()
    company_lower = (company or "").strip().lower()

    red_flags: list[str] = []
    warnings: list[str] = []
    blocked_reasons: list[str] = []
    penalty = 0

    # 1. Blocked AI gig / project marketplace companies
    if filters.get("block_ai_gig_marketplaces", True):
        for bc in blocked_companies:
            if bc and (bc == company_lower or re.search(rf"\b{re.escape(bc)}\b", company_lower)):
                reason = f"Blocked gig/project platform: {company or bc} (filtered out because you asked for regular jobs, not Mercor/AI projects)"
                blocked_reasons.append(reason)
                penalty += 60
                break
        if not blocked_reasons:
            for bc in ("mercor", "outlier ai", "alignerr", "remotasks", "dataannotation.tech", "crowdgen"):
                if re.search(rf"\b{re.escape(bc)}\b", f"{title} {text[:400]}", re.IGNORECASE):
                    blocked_reasons.append(f"References crowd/project platform '{bc}'")
                    penalty += 55
                    break

    # 2. Volunteer / unpaid roles explicitly labeled in the title
    if filters.get("block_unpaid", True) and re.search(r"\b(volunteer|unpaid|no\s+stipend)\b", title or "", re.IGNORECASE):
        msg = f"Unpaid or volunteer listing in title (\"{title}\")"
        red_flags.append(msg)
        blocked_reasons.append(msg)
        penalty += 55

    # 3. Hard scam / paid-course patterns (with negation/reimbursement guard)
    for pattern, explanation, weight in HARD_SCAM_PATTERNS:
        for m in re.finditer(pattern, full_text, re.IGNORECASE):
            if _is_negated_or_reimbursed(full_text, m.start(), m.end()):
                continue
            matched = m.group(0).strip()[:60]
            if explanation not in red_flags:
                red_flags.append(f"{explanation} (matched: \"{matched}\")")
            blocked_reasons.append(f"{explanation} [matched: \"{matched}\"]")
            penalty += weight
            break

    # 4. Custom blocked keywords from config.json (with word-boundary + negation guard)
    if filters.get("block_paid_courses", True):
        for kw in blocked_keywords:
            if len(kw) <= 5:
                m_kw = re.search(rf"\b{re.escape(kw)}\b", full_lower)
                if not m_kw:
                    continue
                idx = m_kw.start()
            else:
                idx = full_lower.find(kw)
                if idx == -1:
                    continue
            if kw in ("unpaid internship",) and not filters.get("block_unpaid", True):
                continue
            if kw in ("commission only", "100% commission") and not filters.get("block_commission_only", True):
                continue
            if any(term in kw for term in ("fee", "deposit", "charge", "payment")) and _is_negated_or_reimbursed(full_text, idx, idx + len(kw)):
                continue
            msg = f"Contains blocked phrase: \"{kw}\""
            if msg not in red_flags:
                red_flags.append(msg)
            blocked_reasons.append(msg)
            penalty += 45
            break

    # 5. Soft warning patterns
    for pattern, explanation, weight in SOFT_SCAM_PATTERNS:
        if explanation.startswith("Listing appears to be unpaid") and not filters.get("block_unpaid", True):
            continue
        if explanation.startswith("Commission-only") and not filters.get("block_commission_only", True):
            continue
        m = re.search(pattern, full_text, re.IGNORECASE)
        if m:
            if _is_negated_or_reimbursed(full_text, m.start(), m.end()) and "unpaid" in explanation.lower():
                continue
            warnings.append(f"{explanation} (matched: \"{m.group(0).strip()[:50]}\")")
            penalty += weight

    # 6. AI training / task-project patterns
    if filters.get("block_ai_gig_marketplaces", True):
        for pattern, explanation in GIG_PROJECT_PATTERNS:
            m = re.search(pattern, f"{title}\n{text[:1000]}", re.IGNORECASE)
            if m:
                msg = f"{explanation} (matched: \"{m.group(0).strip()[:50]}\")"
                blocked_reasons.append(msg)
                warnings.append(msg)
                penalty += 45
                break

    trust_score = max(0, min(100, 88 - penalty))
    if blocked_reasons:
        if any("paid" in r.lower() or "fee" in r.lower() or "scam" in r.lower() or "mlm" in r.lower() or "course" in r.lower() or "typing" in r.lower() for r in blocked_reasons):
            verdict = "SCAM_OR_PAID_COURSE"
        else:
            verdict = "BLOCKED_PLATFORM_OR_PROJECT"
    elif trust_score < 50:
        verdict = "HIGH_RISK"
    elif warnings:
        verdict = "CAUTION"
    else:
        verdict = "LIKELY_SAFE"

    return {
        "verdict": verdict,
        "is_blocked": bool(blocked_reasons),
        "trust_score": trust_score,
        "red_flags": red_flags,
        "warnings": warnings,
        "blocked_reasons": list(dict.fromkeys(blocked_reasons)),
    }


def evaluate_job(job: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Enrich a normalized job dict with anti-scam trust score, fit score, badges, and block reason."""
    profile = config.get("profile", {})
    title = job.get("title", "") or ""
    company = job.get("company", "") or ""
    raw_desc = job.get("description", "") or ""
    clean_desc = strip_html(raw_desc)
    tags = job.get("tags") or []
    source = (job.get("source") or "").lower()
    url = job.get("url") or ""

    # Anti-scam & gig-platform check
    scam_res = check_job_text(clean_desc, title=title, company=company, config=config)
    trust_score = scam_res["trust_score"]

    # Bonus trust signals for verified listings
    trust_bonuses: list[str] = []
    source_kind = job.get("source_kind") or "board"
    if source_kind == "direct_ats":
        trust_score += 12
        trust_bonuses.append("Direct company career page (first-party ATS)")
    elif source_kind == "startup_board":
        trust_score += 10
        trust_bonuses.append("Direct startup hiring board (founder/team posted)")
    elif source in TRUSTED_SOURCES:
        trust_score += 8
        trust_bonuses.append(f"Listed on {source}")
    if company and len(company) >= 2 and company.lower() not in ("confidential", "unknown", "stealth", "n/a"):
        trust_score += 4
        trust_bonuses.append("Named employer")
    if job.get("salary"):
        trust_score += 5
        trust_bonuses.append("Transparent pay info")
    if url.startswith("https://"):
        trust_score += 3
    if len(clean_desc) >= 250:
        trust_score += 3
        trust_bonuses.append("Detailed job description")
    trust_score = max(0, min(100, trust_score))

    emp_type = normalize_employment_type(job.get("employment_type", ""), title, clean_desc)
    loc_eligibility = classify_location(job.get("location", ""), clean_desc, title=title)
    category = classify_category(title, tags, clean_desc)
    is_english = is_english_job(title, clean_desc)

    # Experience / seniority assessment (strict 0-experience fresher mode)
    raw_seniority = str(job.get("seniority") or "").lower()
    desc_head = clean_desc[:2200]
    m_yrs = HIGH_YEARS_RE.search(desc_head)
    required_years: int | None = int(m_yrs.group(1)) if m_yrs else None
    has_zero_exp_range = bool(re.search(r"\b0\s*[-–to]+\s*[12]\s*(?:years?|yrs?)\b", desc_head, re.IGNORECASE))
    is_zero_exp_title = bool(ZERO_EXP_TITLE_RE.search(title) or emp_type == "internship")
    requires_2plus = bool(
        required_years is not None
        and required_years >= 2
        and not has_zero_exp_range
        and not re.search(r"\b(intern|internship|trainee|fresher|apprentice)\b", title, re.IGNORECASE)
    )
    is_experienced_title = bool(
        EXPERIENCED_TITLE_RE.search(title)
        and not re.search(r"\b(intern|internship|trainee|fresher)\b", title, re.IGNORECASE)
    )
    is_senior = bool(
        SENIOR_TITLE_RE.search(title)
        or any(s in raw_seniority for s in ("senior", "director", "vp", "executive", "principal", "lead"))
        or (required_years is not None and required_years >= 5 and not is_zero_exp_title)
    )
    is_experienced_role = bool(is_senior or is_experienced_title or requires_2plus or "mid" in raw_seniority)
    is_fresher_friendly = bool(
        not is_senior
        and not requires_2plus
        and not is_experienced_title
        and (
            is_zero_exp_title
            or FRESHER_TITLE_RE.search(title)
            or any(s in raw_seniority for s in ("entry", "junior", "intern", "graduate", "trainee"))
            or ZERO_EXP_DESC_RE.search(desc_head)
        )
    )
    is_zero_exp_friendly = bool(
        not is_experienced_role
        and (
            is_zero_exp_title
            or ZERO_EXP_DESC_RE.search(desc_head)
            or has_zero_exp_range
        )
    )

    # Company tier classification (startup/mid-size vs large MNC/enterprise)
    mnc_list = [c.strip().lower() for c in config.get("filters", {}).get("large_mnc_companies", []) if c.strip()]
    comp_lower = company.strip().lower()
    is_mnc = any(
        comp_lower == mc or re.search(rf"\b{re.escape(mc)}\b", comp_lower)
        for mc in mnc_list
    )
    company_tier = "mnc_enterprise" if is_mnc else "startup_mid"

    # Built-in non-PII resume skill match scoring
    resume_skills = [s.strip().lower() for s in profile.get("resume_skills", []) if s.strip()]
    skill_blob = f" {title} {clean_desc[:2500]} {' '.join(tags)} ".lower()
    matched_skills: list[str] = []
    if resume_skills:
        seen_sk: set[str] = set()
        for sk in resume_skills:
            if sk in seen_sk:
                continue
            if re.search(rf"(?<![a-z0-9]){re.escape(sk)}(?![a-z0-9])", skill_blob):
                matched_skills.append(sk)
                seen_sk.add(sk)
    skill_match_pct = min(100, len(matched_skills) * 18) if matched_skills else 0

    # Compute Fit Score (0-100) tailored to 0-exp fresher at startups & mid-size companies
    fit_score = 32
    fit_reasons: list[str] = []

    if company_tier == "startup_mid":
        fit_score += 12
        fit_reasons.append("Startup / mid-size company")
    else:
        fit_score -= 18

    target_cats = set(profile.get("target_categories", ["software_it", "data_analytics", "support_ops", "general_fresher"]))
    if category in target_cats:
        if category in ("software_it", "data_analytics", "support_ops"):
            fit_score += 16
            fit_reasons.append(f"Matches {CATEGORY_PATTERNS[category][0]}")
        else:
            fit_score += 8
            fit_reasons.append("Fresher-friendly general role")
    else:
        fit_score -= 10

    allowed_types = set(profile.get("employment_types", ["internship", "part_time", "full_time", "contract"]))
    if emp_type in allowed_types:
        if emp_type in ("internship", "part_time"):
            fit_score += 12
            fit_reasons.append(emp_type.replace("_", "-").title())
        elif emp_type == "full_time":
            fit_score += 10
            fit_reasons.append("Full-Time")
        else:
            fit_score += 5
            fit_reasons.append("Contract role")

    if is_zero_exp_friendly:
        fit_score += 24
        fit_reasons.append("0-exp / fresher / intern friendly")
    elif is_fresher_friendly:
        fit_score += 14
        fit_reasons.append("Junior / entry-level friendly")
    elif is_experienced_role:
        fit_score -= 32

    if matched_skills:
        fit_score += min(18, len(matched_skills) * 5)
        fit_reasons.append(f"Skills: {', '.join(matched_skills[:4])}")

    if loc_eligibility == "india_ok":
        fit_score += 14
        fit_reasons.append("Accepts India")
    elif loc_eligibility == "worldwide":
        fit_score += 12
        fit_reasons.append("Worldwide remote")
    elif loc_eligibility == "apac":
        fit_score += 6
        fit_reasons.append("APAC timezone/region")
    elif loc_eligibility == "restricted":
        fit_score -= 22

    if job.get("salary"):
        fit_score += 4
        fit_reasons.append("Pay listed")

    if not is_english:
        fit_score -= 40

    fit_score = max(0, min(100, fit_score))

    # Determine final filter status
    blocked_reasons = list(scam_res["blocked_reasons"])
    is_blocked = scam_res["is_blocked"]

    if not is_blocked and profile.get("exclude_senior_only", True) and is_senior:
        is_blocked = True
        blocked_reasons.append("Senior/lead role (filtered for fresher focus)")

    if not is_blocked and profile.get("exclude_non_english", True) and not is_english:
        is_blocked = True
        blocked_reasons.append("Non-English listing")

    if not is_blocked and trust_score < int(profile.get("min_trust_score", 55)):
        is_blocked = True
        blocked_reasons.append(f"Trust score {trust_score} below minimum threshold")

    # Build clean short summary (first ~240 chars)
    snippet = re.sub(r"\s+", " ", clean_desc).strip()
    if len(snippet) > 260:
        snippet = snippet[:257].rsplit(" ", 1)[0] + "..."

    enriched = dict(job)
    enriched.update({
        "employment_type": emp_type,
        "location_eligibility": loc_eligibility,
        "category": category,
        "category_label": CATEGORY_PATTERNS.get(category, ("Other", []))[0],
        "company_tier": company_tier,
        "is_fresher_friendly": is_fresher_friendly,
        "is_zero_exp_friendly": is_zero_exp_friendly,
        "is_experienced_role": is_experienced_role,
        "required_years": required_years,
        "skill_match_pct": skill_match_pct,
        "matched_skills": matched_skills[:8],
        "is_senior": is_senior,
        "is_english": is_english,
        "trust_score": trust_score,
        "fit_score": fit_score,
        "verdict": scam_res["verdict"] if not is_blocked else (scam_res["verdict"] if scam_res["is_blocked"] else "FILTERED_FIT"),
        "is_blocked": is_blocked,
        "blocked_reasons": blocked_reasons,
        "red_flags": scam_res["red_flags"],
        "warnings": scam_res["warnings"],
        "trust_bonuses": trust_bonuses,
        "fit_reasons": fit_reasons,
        "snippet": snippet,
    })
    return enriched
