
RELATIVE_ADVERB_RULE_VERSION = "4.3.3a"

RELATIVE_ADVERBS = {
    "where": "place",
    "when": "time",
    "why": "reason"
}

NOMINAL_POS = {
    "NOUN",
    "PROPN",
    "PRON"
}

PREDICATE_POS = {
    "VERB",
    "AUX",
    "ADJ"
}

PHRASE_DEPS = {
    "det",
    "poss",
    "compound",
    "amod",
    "nummod",
    "quantmod",
    "predet",
    "flat"
}

TIME_NOUNS = {
    "time",
    "day",
    "night",
    "morning",
    "afternoon",
    "evening",
    "week",
    "month",
    "year",
    "decade",
    "century",
    "moment",
    "period",
    "season",
    "age",
    "era",
    "occasion",
    "date",
    "hour",
    "minute",
    "second",
    "instant",
    "epoch"
}

PLACE_NOUNS = {
    "place",
    "location",
    "area",
    "region",
    "city",
    "town",
    "village",
    "country",
    "house",
    "room",
    "building",
    "school",
    "museum",
    "station",
    "park",
    "site",
    "position",
    "spot",
    "point",
    "stage",
    "case",
    "situation",
    "system",
    "environment",
    "context"
}

REASON_NOUNS = {
    "reason"
}


def in_sentence(token, sent):

    return sent.start <= token.i < sent.end


def compatible_nominal(token, word):

    lemma = token.lemma_.lower()

    if word == "when":

        return (
            lemma in TIME_NOUNS
            or token.ent_type_ in {"DATE", "TIME"}
        )

    if word == "where":

        return (
            lemma in PLACE_NOUNS
            or token.ent_type_ in {
                "GPE", "LOC", "FAC"
            }
        )

    if word == "why":

        return lemma in REASON_NOUNS

    return False


def find_adverb_clause(token, sent):

    if token.tag_ != "WRB":
        return None

    if token.dep_ != "advmod":
        return None

    governor = token.head

    if not in_sentence(governor, sent):
        return None

    if governor.pos_ not in PREDICATE_POS:
        return None

    clause = governor
    antecedent = clause.head

    if not in_sentence(antecedent, sent):
        return None

    if antecedent.pos_ not in NOMINAL_POS:
        return None

    if antecedent.i >= token.i:
        return None

    if clause.dep_ == "relcl":

        return (
            clause,
            governor,
            antecedent,
            "nominal_relative_clause"
        )

    if clause.dep_ == "advcl":

        if compatible_nominal(
            antecedent, token.lower_
        ):

            return (
                clause,
                governor,
                antecedent,
                "recovered_nominal_advcl"
            )

    return None


def antecedent_phrase(head, sent, boundary):

    selected = {}
    queue = [head]

    while queue:

        token = queue.pop()

        if token.i in selected:
            continue

        if not in_sentence(token, sent):
            continue

        if token.i >= boundary:
            continue

        selected[token.i] = token

        for child in token.children:

            if child.dep_ in PHRASE_DEPS:
                queue.append(child)

    return sorted(
        selected.values(),
        key=lambda t: t.i
    )


def tokens_to_text(tokens):

    if not tokens:
        return ""

    text = tokens[0].text

    for previous, current in zip(
        tokens, tokens[1:]
    ):

        if current.i == previous.i + 1:

            text += (
                previous.whitespace_
                + current.text
            )

        else:

            text += " " + current.text

    return text


def analyze_relative_adverbs(sent):

    results = []

    for token in sent:

        word = token.lower_

        if word not in RELATIVE_ADVERBS:
            continue

        detected = find_adverb_clause(
            token, sent
        )

        if detected is None:
            continue

        clause, governor, head, evidence = detected

        clause_tokens = sorted(
            [
                t for t in clause.subtree
                if in_sentence(t, sent)
                and not t.is_punct
            ],
            key=lambda t: t.i
        )

        if not clause_tokens:
            continue

        if token.i != clause_tokens[0].i:
            continue

        if governor.i not in {
            t.i for t in clause_tokens
        }:
            continue

        first = clause_tokens[0].i
        last = clause_tokens[-1].i

        if head.i >= first:
            continue

        clause_indices = [
            t.i - sent.start
            for t in clause_tokens
        ]

        ant_tokens = antecedent_phrase(
            head, sent, first
        )

        if not ant_tokens:
            continue

        results.append({

            "relativeWord": token.text,

            "relativeType": "adverb",

            "relativeRole": "M",

            "adverbType": RELATIVE_ADVERBS[word],

            "relativeTokenIndex":
                token.i - sent.start,

            "governor": governor.text,

            "governorTokenIndex":
                governor.i - sent.start,

            "clauseHead": clause.text,

            "clauseHeadTokenIndex":
                clause.i - sent.start,

            "clauseText":
                sent.doc[first:last + 1].text,

            "clauseTokenIndices":
                clause_indices,

            "antecedent": {

                "text": tokens_to_text(ant_tokens),

                "head": head.text,

                "headTokenIndex":
                    head.i - sent.start,

                "tokenIndices": [
                    t.i - sent.start
                    for t in ant_tokens
                ],

                "certainty": "candidate",

                "evidence": evidence
            },

            "certainty": "candidate",

            "evidence": evidence
        })

    return results



# Extended relative adverb analysis: 4.3.3b

BRIDGE_VERBS = {
    "say", "think", "believe", "claim",
    "suppose", "assume", "report",
    "expect", "imagine", "suggest"
}

RELATIVE_MARKERS = {
    "where", "when", "why",
    "who", "whom", "whose",
    "which", "that"
}


def _ra_predicate(token):

    return token.pos_ in PREDICATE_POS


def _ra_finite(token):

    if token.tag_ in {"VBD", "VBP", "VBZ", "MD"}:
        return True

    return any(
        child.dep_ in {"aux", "auxpass"}
        and child.tag_ in {
            "VBD", "VBP", "VBZ", "MD"
        }
        for child in token.children
    )


def _ra_bridge(parent, child):

    return (
        child.dep_ == "ccomp"
        and parent.lemma_.lower() in BRIDGE_VERBS
        and _ra_finite(child)
    )


def _ra_find_attachment(token, sent):

    if token.tag_ != "WRB":
        return None

    if token.dep_ != "advmod":
        return None

    governor = token.head

    if not _ra_predicate(governor):
        return None

    current = governor
    branch = governor

    crossed_complement = False
    crossed_coordination = False

    visited = set()

    while current.i not in visited:

        visited.add(current.i)

        if not in_sentence(current, sent):
            return None

        if current.dep_ == "ccomp":

            parent = current.head

            if not _ra_bridge(parent, current):
                return None

            if token.i >= parent.i:
                return None

            crossed_complement = True
            current = parent
            branch = current
            continue

        if current.dep_ == "conj":

            parent = current.head

            if not _ra_predicate(parent):
                return None

            crossed_coordination = True
            current = parent
            continue

        break

    root = current
    antecedent = root.head

    if not in_sentence(antecedent, sent):
        return None

    if antecedent.pos_ not in NOMINAL_POS:
        return None

    if antecedent.i >= token.i:
        return None

    if root.dep_ == "relcl":

        evidence = "nominal_relative_clause"

    elif (
        root.dep_ == "advcl"
        and compatible_nominal(
            antecedent, token.lower_
        )
    ):

        evidence = "recovered_nominal_advcl"

    else:

        return None

    if crossed_complement:

        evidence = "embedded_relative_adverb"

    if crossed_coordination:

        evidence = "coordinated_relative_adverb"

    return {
        "root": root,
        "branch": branch,
        "governor": governor,
        "antecedent": antecedent,
        "evidence": evidence
    }


def _ra_has_explicit_marker(branch):

    tokens = sorted(
        [
            t for t in branch.subtree
            if not t.is_punct
        ],
        key=lambda t: t.i
    )

    if not tokens:
        return False

    first = tokens[0]

    return (
        first.lower_ in RELATIVE_MARKERS
        and first.tag_ in {
            "WRB", "WP", "WP$", "WDT"
        }
    )


def _ra_branch_tokens(root, sent):

    excluded = set()
    queue = [root]

    while queue:

        current = queue.pop()

        for child in current.children:

            if child.dep_ != "conj":
                continue

            if not _ra_predicate(child):
                continue

            if _ra_has_explicit_marker(child):

                excluded.update(
                    t.i for t in child.subtree
                )

                for cc in current.children:

                    if (
                        cc.dep_ == "cc"
                        and current.i < cc.i < child.i
                    ):

                        excluded.add(cc.i)

            else:

                queue.append(child)

    return sorted(
        [
            t for t in root.subtree
            if in_sentence(t, sent)
            and not t.is_punct
            and t.i not in excluded
        ],
        key=lambda t: t.i
    )


def _ra_governor_candidates(governor, token, sent):

    candidates = {governor.i: governor}
    current = governor

    while current.lemma_.lower() in BRIDGE_VERBS:

        children = []

        for child in current.children:

            if not _ra_bridge(current, child):
                continue

            if not in_sentence(child, sent):
                continue

            if any(
                t.tag_ in {"WRB", "WP", "WP$", "WDT"}
                and t.i > current.i
                for t in child.subtree
            ):

                continue

            children.append(child)

        if len(children) != 1:
            break

        current = children[0]
        candidates[current.i] = current

    return sorted(
        candidates.values(),
        key=lambda t: t.i
    )


def _ra_shared_predicates(root, indices, sent):

    predicates = {}
    queue = [root]

    while queue:

        current = queue.pop()

        if current.i - sent.start not in indices:
            continue

        predicates[current.i] = current

        for child in current.children:

            if (
                child.dep_ == "conj"
                and _ra_predicate(child)
                and not _ra_has_explicit_marker(child)
            ):

                queue.append(child)

    return sorted(
        predicates.values(),
        key=lambda t: t.i
    )


def analyze_relative_adverbs(sent):

    results = []

    for token in sent:

        word = token.lower_

        if word not in RELATIVE_ADVERBS:
            continue

        attachment = _ra_find_attachment(
            token, sent
        )

        if attachment is None:
            continue

        root = attachment["root"]
        branch = attachment["branch"]
        governor = attachment["governor"]
        head = attachment["antecedent"]

        branch_tokens = _ra_branch_tokens(
            branch, sent
        )

        if (
            branch_tokens
            and branch_tokens[0].i == token.i
            and (
                branch.i == root.i
                or _ra_has_explicit_marker(branch)
            )
        ):

            clause = branch
            clause_tokens = branch_tokens

        else:

            clause = root

            clause_tokens = _ra_branch_tokens(
                root, sent
            )

        if not clause_tokens:
            continue

        if clause_tokens[0].i != token.i:
            continue

        selected = {
            t.i for t in clause_tokens
        }

        if governor.i not in selected:
            continue

        if clause.i not in selected:
            continue

        first = clause_tokens[0].i
        last = clause_tokens[-1].i

        if any(
            t.i not in selected
            and not t.is_punct
            for t in sent.doc[first:last + 1]
        ):

            continue

        ant_tokens = antecedent_phrase(
            head, sent, first
        )

        if not ant_tokens:
            continue

        clause_indices = [
            t.i - sent.start
            for t in clause_tokens
        ]

        candidates = _ra_governor_candidates(
            governor, token, sent
        )

        candidates = [
            t for t in candidates
            if t.i in selected
        ]

        shared = _ra_shared_predicates(
            clause, set(clause_indices), sent
        )

        evidence = attachment["evidence"]

        results.append({

            "relativeWord": token.text,

            "relativeType": "adverb",

            "relativeRole": "M",

            "adverbType": RELATIVE_ADVERBS[word],

            "relativeTokenIndex":
                token.i - sent.start,

            "governor": governor.text,

            "governorTokenIndex":
                governor.i - sent.start,

            "governorCandidates": [
                {
                    "text": t.text,
                    "tokenIndex": t.i - sent.start
                }
                for t in candidates
            ],

            "governorAmbiguity": (
                "possible"
                if len(candidates) > 1
                else "single_candidate"
            ),

            "sharedPredicates": [
                {
                    "text": t.text,
                    "tokenIndex": t.i - sent.start
                }
                for t in shared
            ] if len(shared) > 1 else [],

            "clauseHead": clause.text,

            "clauseHeadTokenIndex":
                clause.i - sent.start,

            "coordinationGroupHeadTokenIndex":
                root.i - sent.start,

            "clauseText":
                sent.doc[first:last + 1].text,

            "clauseTokenIndices":
                clause_indices,

            "antecedent": {

                "text": tokens_to_text(ant_tokens),

                "head": head.text,

                "headTokenIndex":
                    head.i - sent.start,

                "tokenIndices": [
                    t.i - sent.start
                    for t in ant_tokens
                ],

                "certainty": "candidate",

                "evidence": evidence
            },

            "certainty": "candidate",

            "evidence": evidence
        })

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3b"



# Shared predicate correction: 4.3.3b1

def _ra_has_explicit_marker(branch):

    tokens = sorted(
        [
            t for t in branch.subtree
            if not t.is_punct
        ],
        key=lambda t: t.i
    )

    if not tokens:
        return False

    first = tokens[0]

    if first.lower_ not in RELATIVE_MARKERS:
        return False

    if first.tag_ not in {
        "WRB", "WP", "WP$", "WDT"
    }:
        return False

    selected = {t.i for t in tokens}

    if any(
        t.i not in selected
        and not t.is_punct
        for t in branch.doc[
            tokens[0].i:tokens[-1].i + 1
        ]
    ):
        return False

    if branch.dep_ == "conj":

        if first.i <= branch.head.i:
            return False

    return True


RELATIVE_ADVERB_RULE_VERSION = "4.3.3b1"



# Extended antecedents: 4.3.3c1

_RA_C1_BASE_ANALYZER = analyze_relative_adverbs

_RA_C1_BASIC_DEPS = {
    "det",
    "poss",
    "compound",
    "amod",
    "nummod",
    "quantmod",
    "predet",
    "flat"
}


def _ra_c1_modifier_type(token):

    if token.dep_ == "prep":
        return "prepositional_phrase"

    if token.dep_ == "acl":

        if token.tag_ == "VBN":
            return "past_participle"

        if token.tag_ == "VBG":
            return "present_participle"

    return None


def _ra_c1_bounded_subtree(root, sent, boundary):

    if not sent.start <= root.i < boundary:
        return []

    selected = {}
    queue = [root]

    while queue:

        token = queue.pop()

        if token.i in selected:
            continue

        if not sent.start <= token.i < boundary:
            continue

        if token.is_punct:
            continue

        selected[token.i] = token

        for child in token.children:

            if child.i >= boundary:
                continue

            queue.append(child)

    return sorted(
        selected.values(),
        key=lambda t: t.i
    )


def _ra_c1_contiguous(tokens):

    if not tokens:
        return False

    indices = [t.i for t in tokens]

    return indices == list(
        range(indices[0], indices[-1] + 1)
    )


def _ra_c1_span_text(tokens):

    if not tokens:
        return ""

    if _ra_c1_contiguous(tokens):

        return tokens[0].doc[
            tokens[0].i:tokens[-1].i + 1
        ].text

    return tokens_to_text(tokens)


def _ra_c1_extended_antecedent(sent, record):

    base = record["antecedent"]

    head = sent[base["headTokenIndex"]]

    boundary = (
        sent.start
        + record["relativeTokenIndex"]
    )

    selected = {
        sent[i].i: sent[i]
        for i in base["tokenIndices"]
    }

    modifiers = []

    for child in sorted(
        head.children,
        key=lambda t: t.i
    ):

        if child.i >= boundary:
            continue

        modifier_type = _ra_c1_modifier_type(
            child
        )

        if modifier_type is None:
            continue

        tokens = _ra_c1_bounded_subtree(
            child,
            sent,
            boundary
        )

        if not tokens:
            continue

        if not _ra_c1_contiguous(tokens):
            continue

        proposed = dict(selected)

        for token in tokens:

            proposed[token.i] = token

        combined = sorted(
            proposed.values(),
            key=lambda t: t.i
        )

        if not _ra_c1_contiguous(combined):
            continue

        selected = proposed

        modifiers.append({
            "type": modifier_type,
            "text": _ra_c1_span_text(tokens),
            "head": child.text,
            "headTokenIndex": child.i - sent.start,
            "tokenIndices": [
                t.i - sent.start
                for t in tokens
            ]
        })

    tokens = sorted(
        selected.values(),
        key=lambda t: t.i
    )

    return {
        "text": _ra_c1_span_text(tokens),
        "head": head.text,
        "headTokenIndex": head.i - sent.start,
        "tokenIndices": [
            t.i - sent.start
            for t in tokens
        ],
        "modifiers": modifiers,
        "certainty": "candidate",
        "evidence": "bounded_nominal_expansion"
    }


def analyze_relative_adverbs(sent):

    results = _RA_C1_BASE_ANALYZER(sent)

    for record in results:

        record["antecedentExtended"] = (
            _ra_c1_extended_antecedent(
                sent,
                record
            )
        )

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3c1"



# Complex antecedents: 4.3.3c2

_RA_C2_BASE_ANALYZER = analyze_relative_adverbs


def _ra_c2_phrase_record(tokens, head, sent):

    tokens = sorted(
        tokens,
        key=lambda t: t.i
    )

    return {
        "text": _ra_c1_span_text(tokens),
        "head": head.text,
        "headTokenIndex": head.i - sent.start,
        "tokenIndices": [
            t.i - sent.start
            for t in tokens
        ]
    }


def _ra_c2_coordination(sent, head, boundary):

    root = head
    visited = set()

    while (
        root.dep_ == "conj"
        and root.head.pos_ in NOMINAL_POS
        and root.i not in visited
    ):

        visited.add(root.i)
        root = root.head

    members = {}
    queue = [root]

    while queue:

        current = queue.pop()

        if current.i in members:
            continue

        if not sent.start <= current.i < boundary:
            continue

        members[current.i] = current

        for child in current.children:

            if (
                child.dep_ == "conj"
                and child.pos_ in NOMINAL_POS
                and child.i < boundary
            ):

                queue.append(child)

    if len(members) < 2:
        return None

    ordered = sorted(
        members.values(),
        key=lambda t: t.i
    )

    connectors = {}

    for member in ordered:

        for child in member.children:

            if (
                child.dep_ == "cc"
                and ordered[0].i < child.i < ordered[-1].i
            ):

                connectors[child.i] = child

    connector_words = {
        t.lower_
        for t in connectors.values()
    }

    if connector_words == {"and"}:

        coordination_type = "and"

    elif connector_words == {"or"}:

        coordination_type = "or"

    else:

        return None

    selected = dict(connectors)
    member_records = []

    for member in ordered:

        tokens = antecedent_phrase(
            member,
            sent,
            boundary
        )

        if not tokens:
            return None

        for token in tokens:

            selected[token.i] = token

        member_records.append(
            _ra_c2_phrase_record(
                tokens,
                member,
                sent
            )
        )

    tokens = sorted(
        selected.values(),
        key=lambda t: t.i
    )

    if not _ra_c1_contiguous(tokens):
        return None

    result = _ra_c2_phrase_record(
        tokens,
        root,
        sent
    )

    result.update({
        "type": coordination_type,
        "members": member_records,
        "certainty": "candidate",
        "evidence": "nominal_coordination"
    })

    return result


def _ra_c2_appositions(sent, head, boundary):

    root = head

    if (
        head.dep_ == "appos"
        and head.head.pos_ in NOMINAL_POS
    ):

        root = head.head

    candidates = [root]

    for child in root.children:

        if (
            child.dep_ == "appos"
            and child.pos_ in NOMINAL_POS
        ):

            candidates.append(child)

    aliases = []

    for candidate in candidates:

        if candidate.i == head.i:
            continue

        if not sent.start <= candidate.i < boundary:
            continue

        if candidate.i == root.i:

            tokens = antecedent_phrase(
                candidate,
                sent,
                boundary
            )

        else:

            tokens = _ra_c1_bounded_subtree(
                candidate,
                sent,
                boundary
            )

        if not tokens:
            continue

        if not _ra_c1_contiguous(tokens):
            continue

        alias = _ra_c2_phrase_record(
            tokens,
            candidate,
            sent
        )

        alias.update({
            "type": "apposition",
            "certainty": "candidate",
            "evidence": "nominal_apposition"
        })

        aliases.append(alias)

    return aliases


def _ra_c2_extend_relative_clauses(sent, record):

    ext = record["antecedentExtended"]

    head = sent[ext["headTokenIndex"]]

    boundary = (
        sent.start
        + record["relativeTokenIndex"]
    )

    selected = {
        sent[i].i: sent[i]
        for i in ext["tokenIndices"]
    }

    modifiers = list(ext["modifiers"])

    for child in sorted(
        head.children,
        key=lambda t: t.i
    ):

        if child.dep_ != "relcl":
            continue

        if child.i >= boundary:
            continue

        subtree = list(child.subtree)

        if any(
            t.i >= boundary
            for t in subtree
            if not t.is_punct
        ):

            continue

        tokens = _ra_c1_bounded_subtree(
            child,
            sent,
            boundary
        )

        if not tokens:
            continue

        if not _ra_c1_contiguous(tokens):
            continue

        proposed = dict(selected)

        for token in tokens:

            proposed[token.i] = token

        combined = sorted(
            proposed.values(),
            key=lambda t: t.i
        )

        if not _ra_c1_contiguous(combined):
            continue

        selected = proposed

        modifier = _ra_c2_phrase_record(
            tokens,
            child,
            sent
        )

        modifier["type"] = "relative_clause"

        modifiers.append(modifier)

    tokens = sorted(
        selected.values(),
        key=lambda t: t.i
    )

    ext["text"] = _ra_c1_span_text(tokens)

    ext["tokenIndices"] = [
        t.i - sent.start
        for t in tokens
    ]

    ext["modifiers"] = sorted(
        modifiers,
        key=lambda m: m["tokenIndices"][0]
    )


def analyze_relative_adverbs(sent):

    results = _RA_C2_BASE_ANALYZER(sent)

    for record in results:

        head = sent[
            record["antecedent"]["headTokenIndex"]
        ]

        boundary = (
            sent.start
            + record["relativeTokenIndex"]
        )

        _ra_c2_extend_relative_clauses(
            sent,
            record
        )

        record["antecedentCoordination"] = (
            _ra_c2_coordination(
                sent,
                head,
                boundary
            )
        )

        record["antecedentAliases"] = (
            _ra_c2_appositions(
                sent,
                head,
                boundary
            )
        )

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3c2"



# Antecedent candidates: 4.3.3c3

_RA_C3_BASE_ANALYZER = analyze_relative_adverbs

_RA_C3_LOCATION_NOUNS = set(PLACE_NOUNS) | {
    "river", "hill", "mountain", "valley",
    "forest", "lake", "sea", "ocean",
    "beach", "island", "coast", "shore",
    "desert", "field", "garden", "street",
    "road", "bridge", "corridor", "hall",
    "library", "factory", "office",
    "hospital", "hotel", "restaurant",
    "kitchen", "capital", "center",
    "centre", "end", "campus", "laboratory",
    "airport", "port", "harbor", "farm",
    "shop", "market", "church", "temple"
}

_RA_C3_TIME_NOUNS = set(TIME_NOUNS) | {
    "monday", "tuesday", "wednesday",
    "thursday", "friday", "saturday",
    "sunday", "weekend", "holiday",
    "spring", "summer", "autumn", "winter"
}

_RA_C3_EVENT_NOUNS = {
    "festival", "war", "graduation",
    "meeting", "conference", "ceremony",
    "event", "party", "celebration",
    "competition", "concert", "trial",
    "election", "incident", "accident"
}

_RA_C3_HUMAN_NOUNS = {
    "man", "woman", "person", "people",
    "boy", "girl", "child", "parent",
    "father", "mother", "grandfather",
    "grandmother", "uncle", "aunt",
    "brother", "sister", "friend",
    "teacher", "student", "doctor",
    "worker", "fisherman", "fishermen",
    "engineer", "scientist", "author",
    "writer", "employee", "manager"
}

_RA_C3_OBJECT_NOUNS = {
    "book", "pen", "pencil", "phone",
    "computer", "chair", "table",
    "bottle", "key", "tool", "picture",
    "painting", "document", "letter"
}

_RA_C3_REASON_NOUNS = {
    "reason", "cause", "explanation",
    "motive", "ground", "justification"
}


def _ra_c3_semantic(head, word):

    lemma = head.lemma_.lower()
    entity = head.ent_type_

    human = (
        lemma in _RA_C3_HUMAN_NOUNS
        or entity == "PERSON"
    )

    location = (
        lemma in _RA_C3_LOCATION_NOUNS
        or entity in {"GPE", "LOC", "FAC"}
    )

    time = (
        lemma in _RA_C3_TIME_NOUNS
        or entity in {"DATE", "TIME"}
    )

    event = (
        lemma in _RA_C3_EVENT_NOUNS
        or entity == "EVENT"
    )

    reason = lemma in _RA_C3_REASON_NOUNS

    if word == "where":

        if location:
            return "match"

        if event or entity == "ORG":
            return "possible"

        if human or time or reason:
            return "unlikely"

        if lemma in _RA_C3_OBJECT_NOUNS:
            return "unlikely"

    elif word == "when":

        if time:
            return "match"

        if event:
            return "possible"

        if human or location or reason:
            return "unlikely"

    elif word == "why":

        if lemma == "reason":
            return "match"

        if reason:
            return "possible"

        if human or location or time:
            return "unlikely"

    return "unknown"


def _ra_c3_outer_heads(head, sent, boundary):

    results = []
    current = head
    visited = {head.i}

    while True:

        parent = None
        evidence = None

        if current.dep_ == "pobj":

            prep = current.head

            if prep.dep_ in {"prep", "agent"}:

                owner = prep.head

                if owner.pos_ in NOMINAL_POS:

                    parent = owner
                    evidence = "outer_prepositional_phrase"

                elif (
                    owner.dep_ == "acl"
                    and owner.tag_ in {"VBN", "VBG"}
                    and owner.head.pos_ in NOMINAL_POS
                ):

                    parent = owner.head
                    evidence = "outer_participial_phrase"

        elif current.dep_ in {"dobj", "obj"}:

            owner = current.head

            if (
                owner.dep_ == "acl"
                and owner.tag_ in {"VBN", "VBG"}
                and owner.head.pos_ in NOMINAL_POS
            ):

                parent = owner.head
                evidence = "outer_participial_phrase"

        if parent is None:
            break

        if parent.i in visited:
            break

        if not sent.start <= parent.i < boundary:
            break

        if parent.i >= current.i:
            break

        visited.add(parent.i)

        results.append((parent, evidence))

        current = parent

    return results


def _ra_c3_inner_heads(head, sent, boundary):

    results = {}
    queue = [head]
    visited = set()

    while queue:

        current = queue.pop()

        if current.i in visited:
            continue

        visited.add(current.i)

        for child in current.children:

            if not sent.start <= child.i < boundary:
                continue

            if child.dep_ in {"prep", "agent"}:

                for obj in child.children:

                    if (
                        obj.dep_ == "pobj"
                        and obj.pos_ in NOMINAL_POS
                        and obj.i < boundary
                    ):

                        results[obj.i] = (
                            obj,
                            "inner_prepositional_phrase"
                        )

                        queue.append(obj)

            elif (
                child.dep_ == "acl"
                and child.tag_ in {"VBN", "VBG"}
            ):

                for obj in child.children:

                    if obj.i >= boundary:
                        continue

                    if (
                        obj.dep_ in {"dobj", "obj"}
                        and obj.pos_ in NOMINAL_POS
                    ):

                        results[obj.i] = (
                            obj,
                            "inner_participial_phrase"
                        )

                        queue.append(obj)

                    elif obj.dep_ in {"prep", "agent"}:

                        for pobj in obj.children:

                            if (
                                pobj.dep_ == "pobj"
                                and pobj.pos_ in NOMINAL_POS
                                and pobj.i < boundary
                            ):

                                results[pobj.i] = (
                                    pobj,
                                    "inner_participial_phrase"
                                )

                                queue.append(pobj)

    return list(results.values())


def _ra_c3_candidate_phrase(
    head, sent, boundary, relative_index
):

    basic = antecedent_phrase(
        head,
        sent,
        boundary
    )

    if not basic:
        return None

    temporary = {
        "antecedent": _ra_c2_phrase_record(
            basic, head, sent
        ),
        "relativeTokenIndex": relative_index
    }

    temporary["antecedentExtended"] = (
        _ra_c1_extended_antecedent(
            sent, temporary
        )
    )

    _ra_c2_extend_relative_clauses(
        sent, temporary
    )

    return temporary["antecedentExtended"]


def _ra_c3_score(semantic, direct):

    scores = {
        "match": 6,
        "possible": 3,
        "unknown": 0,
        "unlikely": -6
    }

    return scores[semantic] + (
        2 if direct else 0
    )


def _ra_c3_make_candidate(
    phrase, head, word, evidence, direct=False
):

    semantic = _ra_c3_semantic(head, word)

    return {
        "text": phrase["text"],
        "head": head.text,
        "headTokenIndex": phrase["headTokenIndex"],
        "tokenIndices": phrase["tokenIndices"],
        "type": "nominal",
        "semanticCompatibility": semantic,
        "score": _ra_c3_score(semantic, direct),
        "directAttachment": direct,
        "certainty": "candidate",
        "evidence": evidence
    }


def _ra_c3_analyze_candidates(sent, record):

    base = record["antecedent"]

    head = sent[base["headTokenIndex"]]

    word = record["relativeWord"].lower()

    relative_index = record["relativeTokenIndex"]

    boundary = sent.start + relative_index

    candidates = {}

    def add_nominal(candidate_head, evidence, direct=False):

        if candidate_head.i in candidates:
            return

        if not sent.start <= candidate_head.i < boundary:
            return

        phrase = _ra_c3_candidate_phrase(
            candidate_head,
            sent,
            boundary,
            relative_index
        )

        if phrase is None:
            return

        candidates[candidate_head.i] = (
            _ra_c3_make_candidate(
                phrase,
                candidate_head,
                word,
                evidence,
                direct
            )
        )

    add_nominal(
        head,
        "direct_attachment",
        True
    )

    for candidate_head, evidence in (
        _ra_c3_outer_heads(head, sent, boundary)
    ):

        add_nominal(candidate_head, evidence)

    for candidate_head, evidence in (
        _ra_c3_inner_heads(head, sent, boundary)
    ):

        add_nominal(candidate_head, evidence)

    coord = record.get("antecedentCoordination")

    if coord:

        for member in coord["members"]:

            member_head = sent[
                member["headTokenIndex"]
            ]

            add_nominal(
                member_head,
                "coordination_member"
            )

    ranked = list(candidates.values())

    if coord:

        semantics = [
            _ra_c3_semantic(
                sent[m["headTokenIndex"]],
                word
            )
            for m in coord["members"]
        ]

        if "unlikely" in semantics:
            semantic = "unlikely"

        elif all(s == "match" for s in semantics):
            semantic = "match"

        elif all(
            s in {"match", "possible"}
            for s in semantics
        ):
            semantic = "possible"

        else:
            semantic = "unknown"

        ranked.append({
            "text": coord["text"],
            "head": coord["head"],
            "headTokenIndex": coord["headTokenIndex"],
            "tokenIndices": coord["tokenIndices"],
            "type": "coordination",
            "coordinationType": coord["type"],
            "semanticCompatibility": semantic,
            "score": _ra_c3_score(semantic, False),
            "directAttachment": False,
            "certainty": "candidate",
            "evidence": "nominal_coordination"
        })

    ranked.sort(
        key=lambda c: (
            -c["score"],
            -int(c["directAttachment"]),
            c["headTokenIndex"]
        )
    )

    viable = [
        c for c in ranked
        if c["semanticCompatibility"] != "unlikely"
    ]

    semantic_conflict = not viable

    if not viable:
        viable = ranked[:]

    record["antecedentCandidates"] = ranked

    record["antecedentViableCandidates"] = viable

    record["antecedentPreferred"] = (
        viable[0] if viable else None
    )

    record["antecedentAmbiguity"] = (
        "possible" if len(viable) > 1
        else "single_candidate"
    )

    record["antecedentSemanticConflict"] = (
        semantic_conflict
    )


def analyze_relative_adverbs(sent):

    results = _RA_C3_BASE_ANALYZER(sent)

    for record in results:

        _ra_c3_analyze_candidates(
            sent,
            record
        )

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3c3"

# ============================================================
# 4.3.3d1 - Antecedent semantic classification
# ============================================================

_RA_D1_TYPES = {
    "physical_place": {
        "house", "city", "town", "village", "country",
        "room", "building", "school", "museum", "station",
        "park", "factory", "library", "kitchen",
        "river", "ocean", "sea", "mountain", "hill",
        "road", "street", "island", "beach", "forest",
        "hospital", "airport", "hotel", "restaurant",
        "garden", "venue", "campus", "laboratory"
    },
    "situation": {
        "situation", "condition", "state"
    },
    "circumstance": {
        "case", "circumstance", "scenario"
    },
    "stage": {
        "phase"
    },
    "system": {
        "system", "framework", "model", "structure",
        "mechanism", "organization"
    },
    "context": {
        "context"
    },
    "domain": {
        "society", "domain", "discipline", "sector",
        "industry"
    },
    "process": {
        "process", "procedure", "operation"
    },
    "environment": {
        "environment", "atmosphere"
    },
    "event": {
        "meeting", "festival", "conference", "event",
        "ceremony", "concert", "party", "competition",
        "exhibition", "workshop"
    }
}

_RA_D1_POLYSEMY = {
    "stage": ("physical_place", "stage"),
    "field": ("physical_place", "domain"),
    "point": ("physical_place", "transition"),
    "area": ("physical_place", "domain"),
    "world": ("physical_place", "domain"),
    "setting": ("physical_place", "context"),
    "place": ("physical_place", "situation"),
    "position": ("physical_place", "situation"),
    "location": ("physical_place",),
    "space": ("physical_place", "domain"),
    "platform": ("physical_place", "system")
}

_RA_D1_ABSTRACT = {
    "situation", "circumstance", "stage",
    "transition", "system", "context",
    "domain", "process"
}


def _ra_d1_semantic_candidates(token, word):

    lemma = token.lemma_.lower()

    if word == "when":

        if lemma in TIME_NOUNS:
            return ["time"], "temporal_lexicon"

        if token.ent_type_ in {"DATE", "TIME"}:
            return ["time"], "temporal_entity"

        if lemma in _RA_D1_TYPES["event"]:
            return ["event"], "event_lexicon"

        return ["unknown"], "insufficient_evidence"

    if word == "why":

        if lemma in REASON_NOUNS:
            return ["reason"], "reason_lexicon"

        return ["unknown"], "insufficient_evidence"

    if word != "where":
        return ["unknown"], "unsupported_relative_word"

    if token.ent_type_ in {"GPE", "LOC", "FAC"}:
        return ["physical_place"], "location_entity"

    if lemma in _RA_D1_POLYSEMY:
        return list(_RA_D1_POLYSEMY[lemma]), "polysemous_lexicon"

    matches = [
        category
        for category, words in _RA_D1_TYPES.items()
        if lemma in words
    ]

    if matches:
        return matches, "semantic_lexicon"

    return ["unknown"], "insufficient_evidence"


def _ra_d1_classify(token, word):

    candidates, evidence = _ra_d1_semantic_candidates(
        token, word
    )

    if len(candidates) > 1:

        semantic_type = "ambiguous"
        certainty = "ambiguous"

    elif candidates[0] == "unknown":

        semantic_type = "unknown"
        certainty = "unknown"

    else:

        semantic_type = candidates[0]
        certainty = "candidate"

    if semantic_type in _RA_D1_ABSTRACT:
        abstract = True

    elif semantic_type == "physical_place":
        abstract = False

    else:
        abstract = None

    return {
        "semanticType": semantic_type,
        "semanticTypeCandidates": candidates,
        "semanticCertainty": certainty,
        "abstractAntecedent": abstract,
        "semanticEvidence": evidence
    }


_ra_d1_previous_analyze = analyze_relative_adverbs


def analyze_relative_adverbs(sent):

    results = _ra_d1_previous_analyze(sent)

    for record in results:

        preferred = record.get("antecedentPreferred")

        if not preferred:
            preferred = record["antecedent"]

        index = preferred["headTokenIndex"]

        if not 0 <= index < len(sent):
            raise ValueError("Invalid semantic antecedent index")

        token = sent[index]

        word = record["relativeWord"].lower()

        semantic = _ra_d1_classify(token, word)

        record.update(semantic)

        record["semanticAntecedentTokenIndex"] = index

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3d1"

# ============================================================
# 4.3.3d2 - Contextual semantic resolution
# ============================================================

_RA_D2_BASE_ANALYZER = analyze_relative_adverbs

_RA_D2_MIN_SCORE = 4
_RA_D2_MIN_MARGIN = 3


_RA_D2_RULES = {
    "stage": {
        "physical_place": {
            "nouns": {
                "actor", "actress", "audience",
                "dancer", "singer", "performer",
                "curtain", "spotlight", "theater",
                "theatre"
            },
            "verbs": {
                "perform", "dance", "sing"
            },
            "modifiers": {
                "wooden", "outdoor", "indoor",
                "raised", "large", "enormous"
            }
        },
        "stage": {
            "nouns": {
                "change", "development", "progress",
                "discussion", "decision", "planning",
                "growth", "transition", "research"
            },
            "verbs": {
                "develop", "progress", "evolve"
            },
            "modifiers": {
                "early", "late", "initial", "final",
                "critical", "developmental",
                "advanced", "intermediate"
            }
        }
    },

    "field": {
        "physical_place": {
            "nouns": {
                "grass", "soil", "crop", "wheat",
                "corn", "farmer", "cattle", "sheep",
                "flower", "tractor", "meadow"
            },
            "verbs": {
                "harvest", "graze", "plow", "plough",
                "cultivate"
            },
            "modifiers": {
                "grassy", "green", "muddy",
                "open", "agricultural"
            }
        },
        "domain": {
            "nouns": {
                "physics", "mathematics", "science",
                "research", "engineering", "medicine",
                "education", "technology", "economics",
                "knowledge", "expertise", "accuracy",
                "innovation", "discipline", "biology",
                "chemistry", "psychology"
            },
            "verbs": {
                "specialize", "investigate",
                "research", "analyze", "analyse"
            },
            "modifiers": {
                "academic", "scientific",
                "professional", "technical",
                "medical", "specialized"
            }
        }
    },

    "point": {
        "physical_place": {
            "nouns": {
                "road", "river", "path", "bridge",
                "intersection", "coordinate",
                "boundary", "location", "map"
            },
            "verbs": {
                "intersect", "cross", "converge"
            },
            "modifiers": {
                "geographical", "geographic",
                "spatial", "central"
            }
        },
        "transition": {
            "nouns": {
                "decision", "change", "cooperation",
                "reality", "development", "progress",
                "agreement", "crisis", "transition",
                "discussion"
            },
            "verbs": {
                "decide", "accept", "realize",
                "realise", "recognize", "recognise"
            },
            "modifiers": {
                "critical", "decisive", "turning",
                "crucial"
            }
        }
    },

    "area": {
        "physical_place": {
            "nouns": {
                "house", "building", "road",
                "river", "forest", "land",
                "resident", "village", "flood",
                "soil", "coast"
            },
            "verbs": {
                "flood", "evacuate", "inhabit"
            },
            "modifiers": {
                "urban", "rural", "coastal",
                "residential", "geographical",
                "geographic"
            }
        },
        "domain": {
            "nouns": {
                "research", "education", "science",
                "technology", "innovation",
                "knowledge", "expertise", "policy",
                "study", "engineering"
            },
            "verbs": {
                "research", "investigate",
                "specialize"
            },
            "modifiers": {
                "academic", "scientific",
                "technical", "theoretical"
            }
        }
    },

    "world": {
        "physical_place": {
            "nouns": {
                "planet", "continent", "ocean",
                "gravity", "surface", "orbit"
            },
            "verbs": {
                "orbit", "rotate"
            },
            "modifiers": {
                "physical", "terrestrial"
            }
        },
        "domain": {
            "nouns": {
                "technology", "society", "culture",
                "economy", "information", "business",
                "communication", "innovation",
                "politics", "fashion"
            },
            "verbs": {
                "innovate", "communicate"
            },
            "modifiers": {
                "digital", "modern", "virtual",
                "professional", "financial"
            }
        }
    },

    "setting": {
        "physical_place": {
            "nouns": {
                "garden", "mountain", "river",
                "forest", "landscape", "building"
            },
            "verbs": {
                "surround", "overlook"
            },
            "modifiers": {
                "outdoor", "indoor", "rural",
                "natural", "geographical"
            }
        },
        "context": {
            "nouns": {
                "communication", "conversation",
                "education", "discussion",
                "behavior", "behaviour",
                "interaction", "language"
            },
            "verbs": {
                "communicate", "interact"
            },
            "modifiers": {
                "social", "academic", "formal",
                "informal", "educational",
                "professional", "clinical"
            }
        }
    },

    "place": {
        "physical_place": {
            "nouns": {
                "house", "building", "road",
                "garden", "room", "landscape"
            },
            "verbs": {
                "park", "camp", "reside"
            },
            "modifiers": {
                "quiet", "remote", "nearby",
                "physical"
            }
        },
        "situation": {
            "nouns": {
                "emotion", "relationship",
                "confidence", "acceptance",
                "responsibility"
            },
            "verbs": {
                "accept", "cope", "recover"
            },
            "modifiers": {
                "emotional", "mental",
                "psychological"
            }
        }
    },

    "position": {
        "physical_place": {
            "nouns": {
                "coordinate", "distance",
                "camera", "sensor", "axis"
            },
            "verbs": {
                "rotate", "align", "measure"
            },
            "modifiers": {
                "vertical", "horizontal",
                "central", "spatial"
            }
        },
        "situation": {
            "nouns": {
                "responsibility", "authority",
                "decision", "power", "leadership"
            },
            "verbs": {
                "decide", "negotiate", "authorize"
            },
            "modifiers": {
                "financial", "political",
                "professional", "difficult"
            }
        }
    },

    "space": {
        "physical_place": {
            "nouns": {
                "room", "wall", "floor",
                "ceiling", "furniture"
            },
            "verbs": {
                "park", "store", "measure"
            },
            "modifiers": {
                "physical", "empty", "enclosed",
                "outdoor", "indoor"
            }
        },
        "domain": {
            "nouns": {
                "information", "idea", "creativity",
                "communication", "innovation"
            },
            "verbs": {
                "collaborate", "innovate"
            },
            "modifiers": {
                "digital", "virtual", "creative",
                "conceptual"
            }
        }
    },

    "platform": {
        "physical_place": {
            "nouns": {
                "train", "railway", "station",
                "passenger", "track"
            },
            "verbs": {
                "board", "stand", "wait"
            },
            "modifiers": {
                "raised", "wooden", "railway"
            }
        },
        "system": {
            "nouns": {
                "software", "data", "information",
                "user", "application", "content",
                "network"
            },
            "verbs": {
                "upload", "download", "publish",
                "collaborate"
            },
            "modifiers": {
                "digital", "online", "virtual",
                "software"
            }
        }
    }
}


def _ra_d2_resolve(sent, record):

    candidates = record["semanticTypeCandidates"]

    scores = {
        category: 0
        for category in candidates
    }

    evidence = []
    seen = set()

    record["semanticTypeScores"] = scores
    record["semanticContextEvidence"] = evidence
    record["semanticResolvedByContext"] = False
    record["semanticScoreMargin"] = None

    if record["semanticType"] != "ambiguous":
        return

    index = record["semanticAntecedentTokenIndex"]

    head = sent[index]
    lemma = head.lemma_.lower()

    rules = _RA_D2_RULES.get(lemma)

    if not rules:
        return

    clause_indices = set(
        record["clauseTokenIndices"]
    )

    clause_tokens = [
        sent[i]
        for i in sorted(clause_indices)
    ]

    def add(category, points, token, reason):

        if category not in scores:
            return

        key = (
            category,
            token.i,
            reason
        )

        if key in seen:
            return

        seen.add(key)

        scores[category] += points

        evidence.append({
            "semanticType": category,
            "text": token.text,
            "tokenIndex": token.i - sent.start,
            "points": points,
            "reason": reason
        })

    for category, rule in rules.items():

        if category not in scores:
            continue

        # Direct nominal modifiers

        for child in head.children:

            if child.dep_ not in {
                "amod", "compound", "nmod"
            }:
                continue

            if child.lemma_.lower() in rule["modifiers"]:

                add(
                    category, 4, child,
                    "antecedent_modifier"
                )

        # Evidence inside the relative clause

        for token in clause_tokens:

            word = token.lemma_.lower()

            if (
                token.pos_ in {"NOUN", "PROPN"}
                and word in rule["nouns"]
            ):

                add(
                    category, 3, token,
                    "relative_clause_noun"
                )

            elif (
                token.pos_ in {"VERB", "AUX"}
                and word in rule["verbs"]
            ):

                add(
                    category, 2, token,
                    "relative_clause_verb"
                )

        # Main-clause predicate and subject complement

        if head.dep_ in {
            "nsubj", "nsubjpass", "attr"
        }:

            parent = head.head

            if parent.i != head.i:

                if (
                    parent.lemma_.lower()
                    in rule["verbs"]
                ):

                    add(
                        category, 4, parent,
                        "main_predicate"
                    )

                for child in parent.children:

                    if child.i == head.i:
                        continue

                    if (
                        child.i - sent.start
                        in clause_indices
                    ):
                        continue

                    word = child.lemma_.lower()

                    if (
                        child.dep_ in {
                            "nsubj", "nsubjpass",
                            "attr"
                        }
                        and word in rule["nouns"]
                    ):

                        add(
                            category, 4, child,
                            "copular_subject_or_complement"
                        )

                    elif (
                        child.dep_ in {"acomp", "oprd"}
                        and word in rule["modifiers"]
                    ):

                        add(
                            category, 4, child,
                            "main_predicate_complement"
                        )

                    elif (
                        child.dep_ in {"prep", "agent"}
                    ):

                        for obj in child.children:

                            if (
                                obj.dep_ == "pobj"
                                and obj.lemma_.lower()
                                in rule["nouns"]
                            ):

                                add(
                                    category, 4, obj,
                                    "main_predicate_prepositional_object"
                                )

    # Construction-specific evidence

    parent = head.head
    parent_lemma = parent.lemma_.lower()

    if lemma in {"stage", "point"}:

        category = (
            "stage" if lemma == "stage"
            else "transition"
        )

        if (
            head.dep_ in {"dobj", "obj", "attr"}
            and parent_lemma in {
                "reach", "enter", "approach"
            }
        ):

            # Reach can also describe physical movement.
            # Therefore this is weak evidence by itself.

            add(
                category, 2, parent,
                "progression_construction"
            )

        elif (
            lemma == "point"
            and parent_lemma == "come"
            and head.dep_ in {
                "nsubj", "attr", "dobj"
            }
        ):

            add(
                category, 4, parent,
                "there_comes_a_point"
            )

    # Distinguish literal play from play a role.

    if lemma in {"field", "area"}:

        for token in clause_tokens:

            if token.lemma_.lower() != "play":
                continue

            objects = [
                child
                for child in token.children
                if child.dep_ in {"dobj", "obj"}
            ]

            if any(
                obj.lemma_.lower() == "role"
                for obj in objects
            ):

                add(
                    "domain", 4, token,
                    "play_a_role"
                )

    # Physical intersection

    if lemma == "point":

        for token in clause_tokens:

            if token.lemma_.lower() != "meet":
                continue

            subjects = [
                child
                for child in token.children
                if child.dep_ in {"nsubj", "nsubjpass"}
            ]

            if any(
                child.lemma_.lower() in {
                    "road", "river", "path",
                    "line", "boundary"
                }
                for child in subjects
            ):

                add(
                    "physical_place", 4, token,
                    "physical_intersection"
                )

    # Research-oriented context

    if lemma in {"field", "area"}:

        for token in clause_tokens:

            if token.lemma_.lower() != "research":
                continue

            if token.pos_ != "NOUN":
                continue

            if any(
                child.lemma_.lower() in {
                    "further", "more", "additional"
                }
                for child in token.children
            ):

                add(
                    "domain", 4, token,
                    "further_research"
                )

    # Rank the available semantic interpretations.

    ranked = sorted(
        scores.items(),
        key=lambda item: -item[1]
    )

    if len(ranked) < 2:
        return

    best_type, best_score = ranked[0]
    second_score = ranked[1][1]

    margin = best_score - second_score

    record["semanticScoreMargin"] = margin

    if (
        best_score < _RA_D2_MIN_SCORE
        or margin < _RA_D2_MIN_MARGIN
    ):
        return

    record["semanticType"] = best_type
    record["semanticCertainty"] = "candidate"
    record["semanticEvidence"] = "contextual_rules"
    record["semanticResolvedByContext"] = True

    if best_type in _RA_D1_ABSTRACT:

        record["abstractAntecedent"] = True

    elif best_type == "physical_place":

        record["abstractAntecedent"] = False

    else:

        record["abstractAntecedent"] = None


def analyze_relative_adverbs(sent):

    results = _RA_D2_BASE_ANALYZER(sent)

    for record in results:

        _ra_d2_resolve(sent, record)

    return results


RELATIVE_ADVERB_RULE_VERSION = "4.3.3d2"

# ============================================================
# 4.3.3d3: Predicate-antecedent semantic compatibility
# ============================================================

_RA_D3_BASE_ANALYZER = analyze_relative_adverbs

_RA_D3_RESIDENTIAL = {
    "house", "home", "apartment", "flat",
    "village", "town", "city", "country",
    "neighborhood", "neighbourhood", "district"
}

_RA_D3_WATER = {
    "river", "lake", "sea", "ocean",
    "pond", "pool", "bay", "beach",
    "coast", "shore", "stream", "canal"
}

_RA_D3_TERRAIN = {
    "mountain", "hill", "forest",
    "valley", "desert", "field"
}

_RA_D3_EDUCATION = {
    "school", "university", "college",
    "library", "academy", "classroom",
    "campus", "laboratory", "institute"
}

_RA_D3_WORKPLACE = {
    "office", "factory", "company",
    "hospital", "building", "shop",
    "store", "laboratory", "restaurant",
    "hotel", "farm", "school", "university",
    "workshop", "clinic"
}

_RA_D3_PERFORMANCE = {
    "stage", "theater", "theatre",
    "hall", "auditorium", "arena",
    "stadium", "venue"
}

_RA_D3_BIRTHPLACE = {
    "hospital", "clinic", "house", "home",
    "town", "city", "village", "country"
}

_RA_D3_EXTRA_PLACES = {
    "university", "college", "academy",
    "theater", "theatre", "auditorium",
    "arena", "stadium", "venue",
    "lake", "pond", "pool", "bay",
    "stream", "canal", "clinic",
    "workshop", "apartment", "classroom"
}


def _ra_d3_predicate_key(token, allowed):

    lemma = token.lemma_.lower()

    particles = sorted(
        [
            c for c in token.children
            if c.dep_ == "prt" and c.i in allowed
        ],
        key=lambda t: t.i
    )

    passive = any(
        c.dep_ == "auxpass" and c.i in allowed
        for c in token.children
    )

    if token.lower_ == "born" and passive:
        return "be born", True

    if particles:
        lemma += " " + " ".join(
            c.lower_ for c in particles
        )

    return lemma, passive


def _ra_d3_predicates(sent, record):

    indices = set(record["clauseTokenIndices"])
    allowed = {sent.start + i for i in indices}

    selected = {}

    items = list(record.get("governorCandidates", []))
    items += record.get("sharedPredicates", [])

    items.append({
        "tokenIndex": record["governorTokenIndex"]
    })

    for item in items:

        idx = item["tokenIndex"]

        if idx not in indices:
            continue

        token = sent[idx]

        key, passive = _ra_d3_predicate_key(
            token, allowed
        )

        selected[idx] = {
            "text": token.text,
            "tokenIndex": idx,
            "lemma": token.lemma_.lower(),
            "predicate": key,
            "passive": passive
        }

    return [
        selected[i] for i in sorted(selected)
    ]


def _ra_d3_single_score(head, predicate):

    lemma = head.lemma_.lower()
    key = predicate["predicate"]

    if key in {"live", "grow up", "reside", "stay"}:

        if lemma in _RA_D3_RESIDENTIAL:
            return 4, "residential_location"

        if lemma in {"sea", "ocean", "river", "lake"}:
            return -3, "less_typical_residential_location"

        if lemma in _RA_D3_TERRAIN:
            return 0, "possible_residential_region"

    elif key in {"swim", "sail", "fish", "surf", "dive"}:

        if lemma in _RA_D3_WATER:
            return 4, "water_activity_location"

    elif key in {"study", "teach", "educate", "graduate"}:

        if lemma in _RA_D3_EDUCATION:
            return 4, "educational_location"

    elif key in {"work", "manufacture"}:

        if lemma in _RA_D3_WORKPLACE:
            return 4, "workplace"

    elif key == "be born":

        if lemma in {"hospital", "clinic"}:
            return 4, "birth_facility"

        if lemma in _RA_D3_BIRTHPLACE:
            return 2, "birth_location"

    elif key in {"perform", "act", "dance"}:

        if lemma in _RA_D3_PERFORMANCE:
            return 4, "performance_location"

    elif key in {"climb", "hike"}:

        if lemma in _RA_D3_TERRAIN:
            return 4, "terrain_activity_location"

    return 0, "no_specific_evidence"


def _ra_d3_candidate_heads(sent, record, candidate):

    if candidate["type"] != "coordination":
        return [sent[candidate["headTokenIndex"]]]

    coordination = record.get("antecedentCoordination")

    if not coordination:
        return []

    return [
        sent[m["headTokenIndex"]]
        for m in coordination.get("members", [])
    ]


def _ra_d3_score_head(head, predicates):

    evidence = []

    for predicate in predicates:

        score, reason = _ra_d3_single_score(
            head, predicate
        )

        if score == 0:
            continue

        evidence.append({
            "antecedent": head.text,
            "predicate": predicate["predicate"],
            "predicateTokenIndex": predicate["tokenIndex"],
            "score": score,
            "reason": reason
        })

    positive = [
        e["score"] for e in evidence
        if e["score"] > 0
    ]

    negative = [
        e["score"] for e in evidence
        if e["score"] < 0
    ]

    # Do not accumulate repeated or correlated evidence.
    if positive and negative:
        score = 0
    elif positive:
        score = max(positive)
    elif negative:
        score = min(negative)
    else:
        score = 0

    return score, evidence


def _ra_d3_evaluate_candidate(
    sent, record, candidate, predicates
):

    result = dict(candidate)

    heads = _ra_d3_candidate_heads(
        sent, record, candidate
    )

    evidence = []
    scores = []

    if record["relativeWord"].lower() == "where":

        for head in heads:

            score, items = _ra_d3_score_head(
                head, predicates
            )

            scores.append(score)
            evidence.extend(items)

    if not scores:
        score = 0

    elif candidate["type"] == "coordination":
        score = min(scores)

    else:
        score = scores[0]

    base_score = candidate["score"]
    semantic_adjustment = 0

    if (
        record["relativeWord"].lower() == "where"
        and heads
        and candidate["semanticCompatibility"] == "unknown"
        and all(
            h.lemma_.lower() in _RA_D3_EXTRA_PLACES
            for h in heads
        )
    ):

        semantic_adjustment = 6

        result["contextSemanticCompatibility"] = "match"

        evidence.append({
            "reason": "expanded_location_lexicon",
            "score": semantic_adjustment
        })

    else:

        result["contextSemanticCompatibility"] = (
            candidate["semanticCompatibility"]
        )

    if score > 0:
        compatibility = "supported"

    elif score < 0:
        compatibility = "less_typical"

    else:
        compatibility = "neutral"

    result.update({
        "predicateSemanticCompatibility": compatibility,
        "predicateSemanticScore": score,
        "predicateSemanticEvidence": evidence,
        "contextBaseScore": base_score + semantic_adjustment,
        "contextScore": base_score + semantic_adjustment + score
    })

    return result


def _ra_d3_enrich(sent, record):

    predicates = _ra_d3_predicates(sent, record)

    candidates = [
        _ra_d3_evaluate_candidate(
            sent, record, c, predicates
        )
        for c in record.get("antecedentCandidates", [])
    ]

    candidates.sort(
        key=lambda c: (
            -c["contextScore"],
            -int(c["directAttachment"]),
            c["headTokenIndex"]
        )
    )

    viable = [
        c for c in candidates
        if c["contextSemanticCompatibility"] != "unlikely"
    ]

    conflict = bool(candidates and not viable)

    if not viable:
        viable = candidates[:]

    preferred = viable[0] if viable else None

    margin = None
    resolved = False

    if len(viable) >= 2:

        margin = (
            viable[0]["contextScore"]
            - viable[1]["contextScore"]
        )

        resolved = (
            margin >= 4
            and not conflict
            and (
                viable[0]["predicateSemanticScore"]
                != viable[1]["predicateSemanticScore"]
            )
        )

    if conflict:
        ambiguity = "semantic_conflict"

    elif len(viable) <= 1:
        ambiguity = "single_candidate"

    elif resolved:
        ambiguity = "context_preferred"

    else:
        ambiguity = "possible"

    record.update({
        "semanticPredicateCandidates": predicates,
        "antecedentContextCandidates": candidates,
        "antecedentContextViableCandidates": viable,
        "antecedentContextPreferred": preferred,
        "antecedentContextMargin": margin,
        "antecedentContextResolved": resolved,
        "antecedentContextAmbiguity": ambiguity,
        "antecedentContextSemanticConflict": conflict
    })

    return record


def analyze_relative_adverbs(sent):

    records = _RA_D3_BASE_ANALYZER(sent)

    return [
        _ra_d3_enrich(sent, record)
        for record in records
    ]


RELATIVE_ADVERB_RULE_VERSION = "4.3.3d3"
