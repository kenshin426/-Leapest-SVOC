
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
