import re
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError

from db import Course, Eligibility, FAQ

# Common stop words excluded when extracting search keywords
SEARCH_STOP_WORDS = {
    "a", "about", "an", "and", "any", "are", "as", "at", "be", "by", "can",
    "could", "do", "does", "for", "from", "get", "give", "had", "has", "have",
    "how", "i", "if", "in", "info", "information", "is", "it", "its", "know",
    "me", "my", "need", "needed", "of", "on", "or", "our", "please", "tell",
    "that", "the", "their", "there", "these", "they", "this", "to", "us",
    "want", "was", "we", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your", "kgisl", "kite", "college",
    "institute", "technology", "faq", "faqs"
}

GREETING_PHRASES = {
    "hi", "hello", "hey", "hii", "helo",
    "good morning", "good afternoon", "good evening", "help"
}

# Common spelling and domain variations normalized before retrieval
SPELLING_CORRECTIONS = {
    "admision": "admission",
    "addmission": "admission",
    "admisssion": "admission",
    "adress": "address",
    "addres": "address",
    "aplication": "application",
    "aply": "apply",
    "certificat": "certificate",
    "certificte": "certificate",
    "cntact": "contact",
    "contct": "contact",
    "counselling": "counseling",
    "doc": "document",
    "docs": "documents",
    "documet": "document",
    "documnt": "document",
    "eligiblity": "eligibility",
    "eligibilty": "eligibility",
    "eligibiltiy": "eligibility",
    "enrolment": "enrollment",
    "fess": "fees",
    "hostal": "hostel",
    "hostle": "hostel",
    "locaton": "location",
    "numbr": "number",
    "programme": "program",
    "programmes": "programs",
    "scolarship": "scholarship",
    "scholership": "scholarship",
    "scholorship": "scholarship",
    "tuiton": "tuition",
    "tution": "tuition",
    "waivr": "waiver",
}

# Secondary synonym expansions so differently worded FAQ queries still match
FAQ_SYNONYMS = {
    "fee": ["tuition", "cost", "charges", "amount", "payment"],
    "tuition": ["fee", "fees"],
    "cost": ["fee", "fees"],
    "charges": ["fee", "fees"],
    "apply": ["application", "admission", "procedure", "process"],
    "enroll": ["apply", "application", "admission"],
    "join": ["apply", "application", "admission"],
    "process": ["apply", "application", "procedure"],
    "procedure": ["apply", "application", "process"],
    "document": ["certificate", "marks", "statement"],
    "certificate": ["document", "marks", "statement"],
    "marksheet": ["marks", "statement", "document"],
    "contact": ["phone", "number", "mobile", "call", "email", "enquiry"],
    "phone": ["contact", "number", "mobile", "landline"],
    "mobile": ["contact", "phone", "number"],
    "call": ["contact", "phone", "number"],
    "email": ["contact", "mail"],
    "address": ["location", "campus", "located"],
    "location": ["address", "campus", "located"],
    "where": ["address", "location", "campus", "located"],
    "scholarship": ["waiver", "concession", "ksat", "k-sat"],
    "ksat": ["k-sat", "scholarship", "assessment", "test"],
    "waiver": ["scholarship", "concession"],
    "hostel": ["accommodation", "stay", "rooms", "boys"],
    "accommodation": ["hostel", "stay", "rooms"],
    "stay": ["hostel", "accommodation"],
    "room": ["hostel", "accommodation", "capacity"],
    "lateral": ["diploma", "second"],
    "me_pg": ["m.e.", "m.e", "tancet", "postgraduate"],
}

# Keywords indicating an FAQ-oriented question rather than a broad course listing
FAQ_TOPIC_KEYWORDS = {
    "document", "documents", "doc", "docs", "certificate", "certificates",
    "fee", "fees", "fess", "tuition", "tution", "scholarship", "scholarships",
    "scholorship", "ksat", "hostel", "hostal", "hostle", "accommodation",
    "contact", "phone", "mobile", "number", "email", "address", "adress",
    "location", "apply", "application", "process", "procedure", "waiver",
    "marks", "marksheet", "transfer", "migration", "tancet", "faq", "faqs"
}

# Course-name / department abbreviation expansions for targeted course search
COURSE_ABBREVIATIONS = {
    "cse": "computer science",
    "ece": "electronics and communication",
    "eee": "electrical and electronics",
    "it": "information technology",
    "mech": "mechanical",
    "mechanical": "mechanical",
    "aiml": "artificial intelligence and machine learning",
    "aids": "artificial intelligence and data science",
    "ai": "artificial intelligence",
    "csbs": "computer science and business systems",
    "cyber": "cybersecurity",
    "cybersecurity": "cybersecurity",
    "robotics": "robotics",
    "automation": "automation",
    "mba": "master of business administration",
    "applied": "applied electronics",
    "electronics": "electronics",
}

COURSE_TRIGGER_WORDS = {
    "course", "courses", "program", "programs", "programme",
    "programmes", "degree", "degrees", "branch", "branches",
    "department", "departments", "stream", "streams"
}

FEE_KEYWORDS = {
    "fee", "fees", "fess", "tuition", "tution",
    "payment", "payments", "cost", "charges"
}

NON_SUBJECT_WORDS = {
    "undergraduate", "postgraduate", "doctoral", "offer", "offered",
    "available", "list", "show", "tell", "details", "detail", "explain",
    "describe", "structure", "admission", "admissions", "student", "students",
    "year", "years", "duration", "be", "btech", "me_pg", "bsc", "phd", "ug", "pg"
}

ELIGIBILITY_TRIGGER_WORDS = {
    "eligibility", "eligible", "qualification", "qualifications",
    "requirement", "requirements", "criteria", "percentage", "marks", "cutoff"
}


def is_greeting(message_text):
    """
    Return True if the user message is a simple greeting.
    """
    cleaned = re.sub(r"[^a-z\s]", "", (message_text or "").lower()).strip()
    return cleaned in GREETING_PHRASES


def _generate_word_variants(token):
    """
    Generate singular and plural variants for a normalized token.
    """
    variants = [token]

    if len(token) > 4 and token.endswith("ies"):
        variants.append(token[:-3] + "y")
    elif len(token) > 3 and token.endswith("y") and token[-2] not in "aeiou":
        variants.append(token[:-1] + "ies")
    elif len(token) > 4 and token.endswith(("ches", "shes", "sses", "xes", "zes")):
        variants.append(token[:-2])
    elif len(token) > 4 and token.endswith("es") and not token.endswith("ses"):
        variants.append(token[:-1])
        variants.append(token[:-2])
    elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        variants.append(token[:-1])
    elif len(token) >= 3 and not token.endswith("s"):
        if token.endswith(("s", "sh", "ch", "x", "z")):
            variants.append(token + "es")
        else:
            variants.append(token + "s")

    return list(dict.fromkeys(variants))


def _normalize_phrase(message_text):
    """
    Normalize punctuation, abbreviations, and common spelling variations.
    """
    text = (message_text or "").strip()

    has_me_degree = bool(
        re.search(r"\bM\.?\s*E\.?\b", text)
        or re.search(r"\bm\.\s*e\.?\b", text.lower())
    )

    lowered = text.lower()
    lowered = re.sub(r"\bk[\s\-]+sat\b", "ksat", lowered)
    lowered = re.sub(r"\be[\s\-]+mail\b", "email", lowered)
    lowered = re.sub(r"\b1st\b", "first", lowered)
    lowered = re.sub(r"\b2nd\b", "second", lowered)
    lowered = re.sub(r"\bii\s+year\b", "second year", lowered)
    lowered = re.sub(r"\b(?:contact|phone|mobile)\s+no\.?\b", "contact number", lowered)
    lowered = re.sub(r"\bb\.?\s*e\.?\b", "be", lowered)
    lowered = re.sub(r"\bb\.?\s*tech\b", "btech", lowered)
    lowered = re.sub(r"\bb\.?\s*sc\b", "bsc", lowered)
    lowered = re.sub(r"\bm\.?\s*e\.?\b", "me_pg", lowered)

    cleaned = re.sub(r"[^a-z0-9_\s]", " ", lowered)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    corrected_tokens = [
        SPELLING_CORRECTIONS.get(tok, tok)
        for tok in cleaned.split()
    ]

    if has_me_degree and "me_pg" not in corrected_tokens:
        corrected_tokens.append("me_pg")

    return " ".join(corrected_tokens), corrected_tokens


def extract_faq_terms(message_text):
    """
    Extract primary keyword groups (with singular/plural forms) and secondary
    synonym terms for PostgreSQL FAQ search.
    """
    cleaned, tokens = _normalize_phrase(message_text)

    meaningful = [
        t for t in tokens
        if (len(t) >= 2 or t == "k") and t not in SEARCH_STOP_WORDS
    ]

    if not meaningful:
        meaningful = [
            t for t in tokens
            if len(t) >= 3 and t not in {"the", "and", "for", "are", "you"}
        ]

    primary_groups = []
    synonym_terms = []
    seen_primary = set()
    seen_synonyms = set()

    for token in meaningful:
        if token in seen_primary:
            continue
        seen_primary.add(token)

        if token == "me_pg":
            variants = ["m.e.", "m.e", "me degree"]
        elif token == "ksat":
            variants = ["k-sat", "ksat"]
        elif token == "be":
            variants = ["b.e.", "b.e"]
        elif token == "btech":
            variants = ["b.tech", "btech"]
        elif token == "bsc":
            variants = ["b.sc", "bsc"]
        else:
            variants = _generate_word_variants(token)

        primary_groups.append(variants)

        lookup_keys = [token] + [v for v in variants if v != token]
        for key in lookup_keys:
            for syn in FAQ_SYNONYMS.get(key, []):
                if syn not in seen_synonyms:
                    seen_synonyms.add(syn)
                    synonym_terms.append(syn)

    return cleaned, primary_groups, synonym_terms


def analyze_question_intent(message_text):
    """
    Extract structured intent attributes (programme level, community, admission type,
    and topic flags) from the student's question.
    """
    user_question = (message_text or "").lower()
    normalized_question = (
        user_question
        .replace(".", " ")
        .replace("-", " ")
        .replace(",", " ")
        .replace("?", " ")
        .replace("!", " ")
    )
    question_words = normalized_question.split()

    # Programme level
    program_level = None
    if "ug" in question_words or "undergraduate" in question_words:
        program_level = "UG"
    elif "pg" in question_words or "postgraduate" in question_words:
        program_level = "PG"
    elif "phd" in question_words or "doctoral" in question_words or "ph d" in normalized_question:
        program_level = "Ph.D."

    # Course / Eligibility / Fee / FAQ flags
    is_course_question = any(word in question_words for word in COURSE_TRIGGER_WORDS)
    is_eligibility_question = any(word in question_words for word in ELIGIBILITY_TRIGGER_WORDS)
    is_explicit_faq_request = any(word in question_words for word in ("faq", "faqs"))

    is_fee_question = any(
        SPELLING_CORRECTIONS.get(word, word) in FEE_KEYWORDS
        for word in question_words
    ) or ("fee structure" in normalized_question)

    has_faq_topic_intent = is_fee_question or any(
        SPELLING_CORRECTIONS.get(word, word) in FAQ_TOPIC_KEYWORDS
        for word in question_words
    ) or bool(re.search(r"\bk[\s\-]*sat\b", user_question))

    # Community category
    community = None
    if "bc" in question_words:
        community = "BC"
    elif "mbc" in question_words:
        community = "MBC"
    elif "oc" in question_words or "obc" in question_words:
        community = "Other Communities"
    elif any(word in question_words for word in ("sc", "sca", "st")):
        community = "SC/SCA/ST"
    elif "other" in question_words and "community" in question_words:
        community = "Other Communities"

    # Admission type
    admission_type = None
    if "lateral" in question_words:
        admission_type = "Lateral Entry"
    elif "first" in question_words and "year" in question_words:
        admission_type = "First Year"

    # Course-specific terms (abbreviations or multi-char subject words)
    _, corrected_tokens = _normalize_phrase(message_text)
    course_search_terms = []
    for tok in corrected_tokens:
        if tok in COURSE_ABBREVIATIONS:
            course_search_terms.append(COURSE_ABBREVIATIONS[tok])
        elif (
            len(tok) >= 4
            and tok not in SEARCH_STOP_WORDS
            and tok not in COURSE_TRIGGER_WORDS
            and tok not in ELIGIBILITY_TRIGGER_WORDS
            and tok not in FAQ_TOPIC_KEYWORDS
            and tok not in NON_SUBJECT_WORDS
        ):
            course_search_terms.append(tok)

    return {
        "program_level": program_level,
        "community": community,
        "admission_type": admission_type,
        "is_course_question": is_course_question,
        "is_eligibility_question": is_eligibility_question,
        "is_explicit_faq_request": is_explicit_faq_request,
        "is_fee_question": is_fee_question,
        "has_faq_topic_intent": has_faq_topic_intent,
        "course_search_terms": list(dict.fromkeys(course_search_terms)),
        "question_words": question_words,
    }


def _score_course_match(course, course_terms):
    """
    Score how closely a Course record matches the extracted subject terms.
    """
    name = (course.course_name or "").lower()
    desc = (course.description or "").lower()
    score = 0

    joined_terms = " ".join(course_terms)
    if len(course_terms) >= 2 and joined_terms in name:
        score += 20

    for term in course_terms:
        word_regex = rf"(?<!\w){re.escape(term)}(?!\w)"
        if re.search(word_regex, name):
            score += 6
        elif term in name:
            score += 3

        if re.search(word_regex, desc):
            score += 2
        elif term in desc:
            score += 1

    return score


def _retrieve_courses(intent, limit=20):
    """
    Retrieve relevant Course records using safe parameterized SQLAlchemy queries.
    Avoids returning all courses for fee/FAQ queries or specific-course queries.
    """
    program_level = intent["program_level"]
    course_terms = intent["course_search_terms"]
    is_course_question = intent["is_course_question"]
    is_fee_question = intent["is_fee_question"]
    has_faq_topic_intent = intent["has_faq_topic_intent"]

    # Fee and FAQ-topic questions must prioritize FAQ retrieval over course listings,
    # even when the user mentions "B.Tech" or "courses" (e.g. "fee structure for B.Tech courses").
    if is_fee_question or (has_faq_topic_intent and not is_course_question):
        return []

    base_query = Course.query
    if program_level:
        base_query = base_query.filter_by(program_level=program_level)

    # Specific course-name / subject search
    if course_terms:
        name_filters = []
        for term in course_terms:
            pattern = f"%{term}%"
            name_filters.append(Course.course_name.ilike(pattern))
            name_filters.append(Course.description.ilike(pattern))

        candidates = (
            base_query
            .filter(or_(*name_filters))
            .order_by(Course.course_id.asc())
            .all()
        )
        if candidates:
            scored = [
                (_score_course_match(course, course_terms), course)
                for course in candidates
            ]
            max_score = max(s for s, _ in scored)
            if max_score > 0:
                best_matches = [
                    course for s, course in scored if s == max_score
                ]
                return best_matches[:limit]

        # Do not fall back to dumping all courses when a specific subject did not match
        return []

    # Broad course / level listing (e.g., "What are the UG courses?")
    if is_course_question or program_level:
        return base_query.order_by(Course.course_id.asc()).limit(limit).all()

    return []


def _retrieve_eligibility(intent, limit=10):
    """
    Retrieve relevant Eligibility records using safe parameterized SQLAlchemy filters.
    """
    is_elig = intent["is_eligibility_question"]
    community = intent["community"]
    admission_type = intent["admission_type"]
    program_level = intent["program_level"]

    if not (is_elig or community or admission_type):
        return []

    query = Eligibility.query
    if program_level:
        query = query.filter_by(program_level=program_level)
    if community:
        query = query.filter_by(community=community)
    if admission_type:
        query = query.filter_by(admission_type=admission_type)

    return query.order_by(Eligibility.eligibility_id.asc()).limit(limit).all()


def retrieve_ranked_faqs(message_text, limit=3):
    """
    Search FAQs in PostgreSQL using safe ILIKE filters and return top-ranked FAQ models.
    """
    cleaned_phrase, primary_groups, synonym_terms = extract_faq_terms(message_text)

    if not primary_groups and len(cleaned_phrase) < 3:
        return []

    filters = []
    if len(cleaned_phrase) >= 4:
        phrase_pattern = f"%{cleaned_phrase}%"
        filters.extend([
            FAQ.question.ilike(phrase_pattern),
            FAQ.answer.ilike(phrase_pattern),
            FAQ.category.ilike(phrase_pattern),
        ])

    search_terms = [term for group in primary_groups for term in group] + synonym_terms
    for term in dict.fromkeys(search_terms):
        if len(term) < 2:
            continue
        pattern = f"%{term}%"
        filters.extend([
            FAQ.question.ilike(pattern),
            FAQ.answer.ilike(pattern),
            FAQ.category.ilike(pattern),
        ])

    if not filters:
        return []

    candidates = FAQ.query.filter(or_(*filters)).all()
    if not candidates:
        return []

    scored = []
    for faq in candidates:
        q_text = (faq.question or "").lower()
        a_text = (faq.answer or "").lower()
        c_text = (faq.category or "").lower()

        score = 0
        direct_matched_groups = 0
        matched_in_question_or_category = False

        if len(cleaned_phrase) >= 4:
            if cleaned_phrase in q_text:
                score += 20
                matched_in_question_or_category = True
            if c_text and (cleaned_phrase == c_text or c_text in cleaned_phrase):
                score += 12
                matched_in_question_or_category = True

        for variants in primary_groups:
            group_best = 0
            group_hit_q_or_c = False

            for term in variants:
                word_regex = rf"(?<!\w){re.escape(term)}(?!\w)"
                term_score = 0

                if re.search(word_regex, q_text):
                    term_score += 8
                    group_hit_q_or_c = True
                elif len(term) >= 4 and term in q_text:
                    term_score += 4
                    group_hit_q_or_c = True

                if c_text and re.search(word_regex, c_text):
                    term_score += 7
                    group_hit_q_or_c = True
                elif c_text and len(term) >= 4 and term in c_text:
                    term_score += 4
                    group_hit_q_or_c = True

                if re.search(word_regex, a_text):
                    term_score += 3
                elif len(term) >= 5 and term in a_text:
                    term_score += 1

                if term_score > group_best:
                    group_best = term_score

            if group_best > 0:
                direct_matched_groups += 1
                if group_hit_q_or_c:
                    matched_in_question_or_category = True
                score += group_best

        if direct_matched_groups == 0:
            continue

        for syn in synonym_terms:
            syn_regex = rf"(?<!\w){re.escape(syn)}(?!\w)"
            if re.search(syn_regex, q_text) or (c_text and re.search(syn_regex, c_text)):
                score += 3
                matched_in_question_or_category = True
            elif re.search(syn_regex, a_text):
                score += 1

        if len(primary_groups) >= 2 and direct_matched_groups < 2 and not matched_in_question_or_category:
            continue

        if len(primary_groups) >= 3 and direct_matched_groups < 2 and not (
            len(cleaned_phrase) >= 4 and cleaned_phrase in q_text
        ):
            continue

        if score >= 3:
            scored.append((score, faq))

    scored.sort(key=lambda item: (-item[0], item[1].faq_id))
    return [faq for _, faq in scored[:limit]]


def _extract_urls(text):
    """
    Extract http/https URLs from text, stripping trailing punctuation.
    """
    if not text:
        return []
    urls = []
    for raw in re.findall(r"https?://[^\s<>\"']+", text):
        cleaned = raw.rstrip(".,;:!?)")
        if cleaned and cleaned not in urls:
            urls.append(cleaned)
    return urls


def retrieve_admission_context(message_text):
    """
    Retrieve relevant Course, Eligibility, and FAQ records plus official source URLs
    from PostgreSQL for the given student question.
    """
    intent = analyze_question_intent(message_text)

    try:
        course_rows = _retrieve_courses(intent)
        elig_rows = _retrieve_eligibility(intent)
        faq_rows = retrieve_ranked_faqs(message_text, limit=3)
    except SQLAlchemyError:
        return {
            "courses": [],
            "eligibility": [],
            "faqs": [],
            "source_urls": [],
            "has_results": False,
            "db_error": True,
            "intent": intent,
        }

    courses = [
        {
            "course_id": c.course_id,
            "course_name": c.course_name,
            "duration": c.duration,
            "description": c.description,
            "program_level": c.program_level,
        }
        for c in course_rows
    ]

    eligibility = [
        {
            "eligibility_id": e.eligibility_id,
            "program_level": e.program_level,
            "admission_type": e.admission_type,
            "community": e.community,
            "criteria": e.criteria,
            "source_url": e.source_url,
        }
        for e in elig_rows
    ]

    faqs = [
        {
            "faq_id": f.faq_id,
            "question": f.question,
            "answer": f.answer,
            "category": f.category,
        }
        for f in faq_rows
    ]

    source_urls = []
    for item in eligibility:
        url = (item.get("source_url") or "").strip()
        if url and url not in source_urls:
            source_urls.append(url)
    for item in faqs:
        for url in _extract_urls(item.get("answer")):
            if url not in source_urls:
                source_urls.append(url)

    return {
        "courses": courses,
        "eligibility": eligibility,
        "faqs": faqs,
        "source_urls": source_urls,
        "has_results": bool(courses or eligibility or faqs),
        "db_error": False,
        "intent": intent,
    }
