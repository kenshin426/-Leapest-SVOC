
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
