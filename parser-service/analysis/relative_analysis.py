RELATIVE_RULE_VERSION = "4.3.2a"

RELATIVE_PRONOUNS = {
    "who", "whom", "which", "that", "whose"
}

SUBJECT_DEPS = {
    "nsubj", "nsubjpass", "csubj", "csubjpass"
}

OBJECT_DEPS = {
    "dobj", "obj", "iobj", "dative"
}

CLAUSE_BOUNDARIES = {
    "advcl", "acl", "csubj", "csubjpass", "parataxis"
}


def find_relative_clause(token, sent):
    current = token
    visited = set()
    crossed_complement = False

    while current.i not in visited:
        visited.add(current.i)

        if not sent.start <= current.i < sent.end:
            return None

        if current.dep_ == "relcl":
            if crossed_complement and token.i > current.i:
                return None

            return current

        if current.dep_ in CLAUSE_BOUNDARIES:
            return None

        if current.dep_ in {"ccomp", "xcomp"}:
            crossed_complement = True

        if current.head.i == current.i:
            return None

        current = current.head

    return None


def classify_relative(token):
    dep = token.dep_
    word = token.lower_

    if word == "whose":
        if dep == "poss":
            return "possessive", "possessive"
        return None

    if dep in SUBJECT_DEPS:
        return "subject", "S"

    if dep in OBJECT_DEPS:
        return "object", "O"

    if dep == "pobj":
        return "object", "preposition_object"

    return None


def possessed_role(token):
    if token.dep_ in SUBJECT_DEPS:
        return "S"

    if token.dep_ in OBJECT_DEPS:
        return "O"

    if token.dep_ == "pobj":
        return "preposition_object"

    if token.dep_ in {"attr", "acomp", "oprd"}:
        return "C"

    return "unknown"


QUESTION_COMPLEMENT_VERBS = {
    "ask", "wonder", "know", "explain",
    "discover", "determine", "learn",
    "remember", "forget", "understand",
    "decide", "investigate", "check"
}


def suspected_misattached_question(token, clause, sent):
    if token.lower_ not in {"who", "whom", "which", "whose"}:
        return False

    if token.i <= sent.start:
        return False

    previous = token.doc[token.i - 1]

    if previous.lemma_.lower() not in QUESTION_COMPLEMENT_VERBS:
        return False

    if previous.dep_ != "relcl":
        return False

    if previous.head.i != clause.head.i:
        return False

    if previous.i >= clause.i:
        return False

    if any(
        t.dep_ in {"ccomp", "xcomp", "dobj", "obj"}
        for t in previous.children
    ):
        return False

    return True



BRIDGE_VERBS = {
    "say", "think", "believe", "suppose",
    "claim", "assume", "report", "consider"
}

RECOVERABLE_OBJECT_VERBS = {
    "read", "write", "buy", "sell",
    "invite", "meet", "visit", "discover",
    "design", "build", "repair", "choose",
    "use", "find", "see"
}


def finite_clause(head):
    finite_tags = {"VBD", "VBP", "VBZ", "MD"}

    return (
        head.tag_ in finite_tags
        or any(
            t.dep_ in {"aux", "auxpass"}
            and t.tag_ in finite_tags
            for t in head.children
        )
    )


def recover_relative_gap(token, clause, classification):

    fallback = (classification, token.head, None)

    if token.lower_ not in {"who", "which", "whom", "that"}:
        return fallback

    if token.dep_ not in {
        "nsubj", "nsubjpass", "dobj", "obj", "dep"
    }:
        return fallback

    if token.i >= clause.i:
        return fallback

    current = token.head
    visited = set()
    moved = False

    while current.i not in visited:
        visited.add(current.i)

        if current.lemma_.lower() not in BRIDGE_VERBS:
            break

        subjects = [
            t for t in current.children
            if t.dep_ in SUBJECT_DEPS
            and t.i != token.i
        ]

        if len(subjects) != 1:
            break

        if subjects[0].i <= token.i:
            break

        if subjects[0].lower_ in RELATIVE_PRONOUNS:
            break

        if any(
            t.dep_ in OBJECT_DEPS
            and t.i != token.i
            for t in current.children
        ):
            break

        children = [
            t for t in current.children
            if t.dep_ == "ccomp"
            and t.i > current.i
            and finite_clause(t)
        ]

        if len(children) != 1:
            break

        target = children[0]

        if any(
            t.dep_ in {"mark", "expl"}
            or t.tag_ in {"WP", "WP$", "WDT", "WRB"}
            for t in target.children
        ):
            break

        moved = True

        target_subjects = [
            t for t in target.children
            if t.dep_ in SUBJECT_DEPS
        ]

        if not target_subjects:
            if token.lower_ == "whom":
                return fallback

            return (
                ("subject", "S"),
                target,
                "recovered_embedded_subject"
            )

        current = target

    if (
        moved
        and token.dep_ == "dep"
        and current.lemma_.lower()
            in RECOVERABLE_OBJECT_VERBS
        and not any(
            t.dep_ in OBJECT_DEPS
            or t.dep_ in {
                "ccomp", "xcomp", "auxpass",
                "nsubjpass"
            }
            for t in current.children
        )
    ):
        return (
            ("object", "O"),
            current,
            "recovered_embedded_object"
        )

    return fallback



def is_coordinated_branch(head, root):

    current = head
    visited = set()

    while current.i not in visited:
        visited.add(current.i)

        if current.i == root.i:
            return True

        if current.dep_ != "conj":
            return False

        current = current.head

    return False


def relative_branch_head(token, root):

    current = token
    visited = set()

    while current.i not in visited:
        visited.add(current.i)

        if current.i == root.i:
            return root

        if (
            current.dep_ == "conj"
            and is_coordinated_branch(current, root)
        ):
            return current

        if current.head.i == current.i:
            break

        current = current.head

    return root


def split_coordinated_relative_clauses(sent, results):

    groups = {}

    for item in results:
        groups.setdefault(
            item["clauseHeadTokenIndex"], []
        ).append(item)

    for root_index, items in groups.items():

        if len(items) < 2:
            continue

        root = sent.doc[sent.start + root_index]

        branches = {}

        for item in items:

            token = sent.doc[
                sent.start + item["relativeTokenIndex"]
            ]

            branch = relative_branch_head(token, root)

            branches.setdefault(
                branch.i, []
            ).append(item)

        if len(branches) < 2:
            continue

        updates = []

        for branch_index, branch_items in branches.items():

            branch = sent.doc[branch_index]

            selected = {
                t.i for t in branch.subtree
                if sent.start <= t.i < sent.end
                and not t.is_punct
            }

            for other_index in branches:

                if other_index == branch_index:
                    continue

                other = sent.doc[other_index]

                if branch.is_ancestor(other):

                    selected.difference_update(
                        t.i for t in other.subtree
                    )

            indices = sorted(selected)

            while (
                indices
                and sent.doc[indices[0]].dep_ == "cc"
            ):
                indices.pop(0)

            while (
                indices
                and sent.doc[indices[-1]].dep_ == "cc"
            ):
                indices.pop()

            if not indices:
                break

            if any(
                i not in indices
                and not sent.doc[i].is_punct
                for i in range(
                    indices[0], indices[-1] + 1
                )
            ):
                break

            if any(
                sent.start + item["relativeTokenIndex"]
                not in indices
                for item in branch_items
            ):
                break

            for item in branch_items:

                updates.append((
                    item,
                    {
                        "clauseHead": branch.text,
                        "clauseHeadTokenIndex":
                            branch.i - sent.start,

                        "clauseText": sent.doc[
                            indices[0]:indices[-1] + 1
                        ].text,

                        "clauseTokenIndices": [
                            i - sent.start
                            for i in indices
                        ],

                        "coordinationGroupHeadTokenIndex":
                            root_index
                    }
                ))

        if len(updates) == len(items):

            for item, update in updates:
                item.update(update)

    return results



def restore_question_clause_spans(sent, results):
    # Restore the span of an embedded question
    # incorrectly attached as a separate relative clause.

    recovered = {}

    for token in sent:

        if token.lower_ not in {
            "who", "whom", "whose", "which"
        }:
            continue

        if token.tag_ not in {"WP", "WP$", "WDT"}:
            continue

        clause = find_relative_clause(token, sent)

        if clause is None:
            continue

        if not suspected_misattached_question(
            token, clause, sent
        ):
            continue

        if token.i <= sent.start:
            continue

        previous = token.doc[token.i - 1]

        question_indices = sorted(
            t.i - sent.start
            for t in clause.subtree
            if sent.start <= t.i < sent.end
            and not t.is_punct
        )

        if not question_indices:
            continue

        if question_indices[0] != token.i - sent.start:
            continue

        if clause.i <= previous.i:
            continue

        recovered.setdefault(
            previous.i - sent.start, []
        ).append(question_indices)

    for item in results:

        head_index = item["clauseHeadTokenIndex"]

        questions = recovered.get(head_index, [])

        if len(questions) != 1:
            continue

        question_indices = questions[0]

        original = set(item["clauseTokenIndices"])
        question = set(question_indices)

        if not original:
            continue

        if original.intersection(question):
            continue

        combined = sorted(original | question)

        if any(
            i not in combined
            and not sent.doc[sent.start + i].is_punct
            for i in range(
                combined[0], combined[-1] + 1
            )
        ):
            continue

        item["clauseTokenIndices"] = combined

        item["clauseText"] = sent.doc[
            sent.start + combined[0]:
            sent.start + combined[-1] + 1
        ].text

        item["clauseSpanCertainty"] = "candidate"

        item["clauseSpanEvidence"] = (
            "recovered_embedded_question"
        )

        item["recoveredQuestionTokenIndices"] = (
            question_indices
        )

    return results



REL_ECM_VERBS = {
    "believe", "expect", "consider",
    "suppose", "assume", "want",
    "report", "judge"
}

REL_OBJECT_CONTROL_VERBS = {
    "ask", "tell", "encourage",
    "persuade", "allow", "force",
    "advise", "order", "invite",
    "remind", "teach", "enable",
    "require", "urge", "instruct"
}

REL_SUBJECT_CONTROL_VERBS = {
    "hope", "decide", "plan", "want",
    "expect", "intend", "try", "agree",
    "refuse", "promise", "manage",
    "choose", "attempt", "offer"
}

REL_RAISING_VERBS = {
    "seem", "appear", "tend",
    "happen", "prove"
}

PERSON_SUBJECT_PREDICATES = {
    "win", "succeed", "arrive",
    "leave", "sleep", "smile",
    "laugh", "cry", "hesitate"
}


def relative_to_infinitive(head):

    return (
        head.pos_ in {"VERB", "AUX"}
        and any(
            t.lower_ == "to"
            and t.tag_ == "TO"
            and t.dep_ in {"aux", "mark"}
            for t in head.children
        )
    )


def relative_subject_reference(token, kind, certainty):

    return {
        "text": token.text,
        "type": kind,
        "certainty": certainty,
        "tokenIndices": [
            token.i - token.sent.start
        ]
    }


def enrich_relative_infinitives(sent, results):

    for item in results:

        item.update({
            "semanticRole": None,
            "semanticGovernor": None,
            "semanticGovernorTokenIndex": None,
            "controlType": None,
            "infinitiveSubject": None,
            "semanticCertainty": None
        })

        token = sent.doc[
            sent.start + item["relativeTokenIndex"]
        ]

        governor = sent.doc[
            sent.start + item["governorTokenIndex"]
        ]

        if item["relativeCase"] not in {
            "subject", "object"
        }:
            continue

        def assign_semantics(
            head, role, control,
            subject, subject_type,
            certainty
        ):

            item.update({
                "semanticRole": role,
                "semanticGovernor": head.text,
                "semanticGovernorTokenIndex":
                    head.i - sent.start,
                "controlType": control,
                "semanticCertainty": certainty,
                "infinitiveSubject":
                    relative_subject_reference(
                        subject,
                        subject_type,
                        certainty
                    ) if subject is not None else None
            })

        def recover_matrix_object(matrix, evidence):

            item.update({
                "rawRelativeCase": item["relativeCase"],
                "rawRelativeRole": item["relativeRole"],
                "rawGovernor": item["governor"],
                "rawGovernorTokenIndex":
                    item["governorTokenIndex"],
                "rawEvidence": item["evidence"],
                "relativeCase": "object",
                "relativeRole": "O",
                "governor": matrix.text,
                "governorTokenIndex":
                    matrix.i - sent.start,
                "certainty": "candidate",
                "evidence": evidence
            })

        # Relative pronoun attached directly
        # to a to-infinitive.
        if relative_to_infinitive(governor):

            head = governor
            matrix = head.head
            lemma = matrix.lemma_.lower()

            if head.dep_ not in {"ccomp", "xcomp"}:
                continue

            # ECM:
            # whom I believe to be honest
            if (
                lemma in REL_ECM_VERBS
                and token.dep_ in SUBJECT_DEPS
            ):

                recover_matrix_object(
                    matrix, "ecm_embedded_subject"
                )

                assign_semantics(
                    head, "S", "ecm",
                    token, "relative_subject",
                    "candidate"
                )

                continue

            # Recover an ambiguous personal
            # relative incorrectly attached as dobj.
            if (
                lemma in {"expect", "want"}
                and token.lower_ in {"who", "whom"}
                and token.dep_ in OBJECT_DEPS
                and head.lemma_.lower()
                    in PERSON_SUBJECT_PREDICATES
                and not any(
                    t.dep_ in SUBJECT_DEPS
                    for t in head.children
                )
                and not any(
                    t.dep_ in OBJECT_DEPS
                    for t in matrix.children
                )
            ):

                recover_matrix_object(
                    matrix, "possible_ecm_subject"
                )

                assign_semantics(
                    head, "S", "ecm",
                    token, "relative_subject",
                    "candidate"
                )

                continue

            # Relative pronoun as infinitive object.
            if token.dep_ in OBJECT_DEPS:

                objects = [
                    t for t in matrix.children
                    if t.dep_ in OBJECT_DEPS
                ]

                subjects = [
                    t for t in matrix.children
                    if t.dep_ in SUBJECT_DEPS
                ]

                if (
                    lemma in REL_OBJECT_CONTROL_VERBS
                    and len(objects) == 1
                ):

                    assign_semantics(
                        head, "O", "object_control",
                        objects[0],
                        "object_control",
                        "candidate"
                    )

                elif (
                    lemma in REL_SUBJECT_CONTROL_VERBS
                    and len(subjects) == 1
                    and not objects
                ):

                    assign_semantics(
                        head, "O", "subject_control",
                        subjects[0],
                        "subject_control",
                        "candidate"
                    )

                continue

        # Relative pronoun attached to the
        # higher verb.
        infinitives = [
            t for t in governor.children
            if t.dep_ in {"xcomp", "ccomp"}
            and relative_to_infinitive(t)
        ]

        if len(infinitives) != 1:
            continue

        head = infinitives[0]

        if any(
            t.dep_ in SUBJECT_DEPS
            for t in head.children
        ):
            continue

        lemma = governor.lemma_.lower()

        # Object control:
        # whom I encouraged to study
        if (
            item["relativeRole"] == "O"
            and lemma in REL_OBJECT_CONTROL_VERBS
        ):

            assign_semantics(
                head, "S", "object_control",
                token, "relative_subject", "high"
            )

        elif (
            item["relativeRole"] == "O"
            and lemma in REL_ECM_VERBS
        ):

            assign_semantics(
                head, "S", "ecm",
                token, "relative_subject", "candidate"
            )

        # Raising:
        # who seems to be honest
        elif (
            item["relativeRole"] == "S"
            and lemma in REL_RAISING_VERBS
            and not any(
                t.dep_ in OBJECT_DEPS
                for t in governor.children
            )
        ):

            assign_semantics(
                head, "S", "raising",
                token, "relative_subject", "candidate"
            )

        # Subject control:
        # who hopes to win
        elif (
            item["relativeRole"] == "S"
            and lemma in REL_SUBJECT_CONTROL_VERBS
            and not any(
                t.dep_ in OBJECT_DEPS
                for t in governor.children
            )
        ):

            assign_semantics(
                head, "S", "subject_control",
                token, "relative_subject", "candidate"
            )

    return results



ANTECEDENT_POS = {
    "NOUN", "PROPN", "PRON"
}

ANTECEDENT_PHRASE_DEPS = {
    "det", "poss", "compound",
    "amod", "nummod", "quantmod",
    "predet", "case", "flat"
}


def antecedent_phrase_tokens(head, sent):

    selected = set()

    def collect(token):

        if token.i in selected:
            return

        if not sent.start <= token.i < sent.end:
            return

        selected.add(token.i)

        for child in token.children:

            if child.dep_ not in ANTECEDENT_PHRASE_DEPS:
                continue

            if child.is_punct:
                continue

            collect(child)

    collect(head)

    return [
        sent.doc[i]
        for i in sorted(selected)
    ]


def find_antecedent_head(sent, item):

    root_index = item.get(
        "coordinationGroupHeadTokenIndex"
    )

    if root_index is None:
        root_index = item["clauseHeadTokenIndex"]

    current = sent.doc[sent.start + root_index]
    visited = set()

    while current.i not in visited:

        visited.add(current.i)

        if current.dep_ == "relcl":

            noun = current.head

            if noun.pos_ in ANTECEDENT_POS:
                return noun

            return None

        if current.dep_ != "conj":
            return None

        if current.head.i == current.i:
            return None

        current = current.head

    return None


def antecedent_type(head):

    if head.pos_ == "PROPN":
        return "proper_noun"

    if head.pos_ == "PRON":
        return "pronoun"

    return "nominal_phrase"


def enrich_relative_antecedents(sent, results):

    for item in results:

        item["antecedent"] = None

        head = find_antecedent_head(sent, item)

        if head is None:
            continue

        relative_index = (
            sent.start + item["relativeTokenIndex"]
        )

        if head.i >= relative_index:
            continue

        tokens = antecedent_phrase_tokens(
            head, sent
        )

        tokens = [
            t for t in tokens
            if t.i < relative_index
        ]

        if not tokens:
            continue

        indices = [t.i for t in tokens]

        contiguous = (
            indices == list(
                range(indices[0], indices[-1] + 1)
            )
        )

        if contiguous:
            phrase = sent.doc[
                indices[0]:indices[-1] + 1
            ].text
        else:
            phrase = " ".join(
                t.text for t in tokens
            )

        coordinated = (
            head.dep_ == "conj"
            or any(
                t.dep_ == "conj"
                for t in head.children
            )
        )

        certainty = (
            "candidate"
            if coordinated or not contiguous
            else "high"
        )

        item["antecedent"] = {
            "text": phrase,
            "head": head.text,
            "headTokenIndex": head.i - sent.start,
            "tokenIndices": [
                t.i - sent.start for t in tokens
            ],
            "type": antecedent_type(head),
            "certainty": certainty,
            "evidence": "relative_clause_attachment"
        }

    return results


def analyze_relatives(sent):
    results = []

    for token in sent:

        if token.lower_ not in RELATIVE_PRONOUNS:
            continue

        if token.tag_ not in {"WP", "WDT", "WP$"}:
            continue

        classification = classify_relative(token)


        clause = find_relative_clause(token, sent)

        if clause is None:
            continue

        if suspected_misattached_question(token, clause, sent):
            continue

        classification, governor, recovery = recover_relative_gap(
            token, clause, classification
        )

        if classification is None:
            continue

        relative_case, relative_role = classification

        clause_tokens = sorted(
            [
                t for t in clause.subtree
                if sent.start <= t.i < sent.end
                and not t.is_punct
            ],
            key=lambda t: t.i
        )

        if not clause_tokens:
            continue

        noun = None
        noun_role = None
        noun_index = None

        if relative_case == "possessive":
            noun = token.head.text
            noun_role = possessed_role(token.head)
            noun_index = token.head.i - sent.start

        results.append({
            "relativeWord": token.text,
            "relativeCase": relative_case,
            "relativeRole": relative_role,

            "relativeTokenIndex": token.i - sent.start,

            "clauseHead": clause.text,
            "clauseHeadTokenIndex": clause.i - sent.start,

            "clauseText": token.doc[
                clause_tokens[0].i:
                clause_tokens[-1].i + 1
            ].text,

            "clauseTokenIndices": [
                t.i - sent.start
                for t in clause_tokens
            ],

            "governor": governor.text,
            "governorTokenIndex": governor.i - sent.start,

            "possessedNoun": noun,
            "possessedRole": noun_role,
            "possessedNounTokenIndex": noun_index,

            "certainty": "candidate" if recovery else "high",
            "evidence": recovery or token.dep_
        })

    results = split_coordinated_relative_clauses(
        sent, results
    )

    results = restore_question_clause_spans(
        sent, results
    )

    results = enrich_relative_infinitives(
        sent, results
    )

    return enrich_relative_antecedents(
        sent, results
    )



# Extended antecedent analysis: 4.3.2b

_ANT_NOMINAL = {"NOUN", "PROPN", "PRON", "NUM"}
_ANT_BASIC = {
    "det", "poss", "compound", "amod",
    "nummod", "quantmod", "predet", "case"
}

_ANT_SINGULAR = {
    "one", "each", "either", "neither",
    "someone", "anyone", "everyone",
    "somebody", "anybody", "everybody"
}

_ANT_PLURAL = {"both", "many", "several", "those"}


def _ant_number(token):
    if token.lower_ in _ANT_SINGULAR:
        return "Sing"

    if token.lower_ in _ANT_PLURAL:
        return "Plur"

    values = token.morph.get("Number")

    if len(values) == 1:
        return values[0]

    if token.tag_ in {"NNS", "NNPS"}:
        return "Plur"

    if token.tag_ in {"NN", "NNP"}:
        return "Sing"

    return None


def _ant_required_number(sent, result):
    if result.get("relativeRole") != "S":
        return None

    index = result.get("governorTokenIndex")

    if not isinstance(index, int):
        return None

    if not 0 <= index < len(sent):
        return None

    governor = sent[index]

    verbs = [governor] + [
        t for t in governor.children
        if t.dep_ in {"aux", "auxpass"}
    ]

    for verb in verbs:
        word = verb.lower_

        if word in {"is", "was", "has", "does"}:
            return "Sing"

        if word in {"are", "were"}:
            return "Plur"

        if verb.tag_ == "VBZ":
            return "Sing"

        if verb.tag_ == "VBP":
            return "Plur"

    return None


def _ant_tokens(head, boundary, extended=False):
    selected = {head.i: head}
    queue = [head]

    while queue:
        current = queue.pop()

        for child in current.children:
            if child.i >= boundary:
                continue

            if child.dep_ in _ANT_BASIC:
                if child.i not in selected:
                    selected[child.i] = child
                    queue.append(child)

            elif extended and child.dep_ in {
                "prep", "acl", "appos", "relcl"
            }:
                for t in child.subtree:
                    if t.i < boundary and not t.is_punct:
                        selected[t.i] = t

    return sorted(selected.values(), key=lambda t: t.i)


def _ant_text(tokens):
    if not tokens:
        return ""

    result = tokens[0].text

    for previous, current in zip(tokens, tokens[1:]):
        if current.i == previous.i + 1:
            result += previous.whitespace_ + current.text
        else:
            result += " " + current.text

    return result


def _ant_candidate(
    head, sent, boundary, evidence,
    tokens=None, number=None
):
    if tokens is None:
        tokens = _ant_tokens(head, boundary, True)

    return {
        "text": _ant_text(tokens),
        "head": head.text,
        "headTokenIndex": head.i - sent.start,
        "tokenIndices": [
            t.i - sent.start for t in tokens
        ],
        "number": number or _ant_number(head),
        "certainty": "candidate",
        "evidence": evidence
    }


def _ant_coordination(head, boundary):
    root = head

    while (
        root.dep_ == "conj"
        and root.head.pos_ in _ANT_NOMINAL
    ):
        root = root.head

    members = [root]
    queue = [root]

    while queue:
        current = queue.pop()

        for child in current.children:
            if (
                child.dep_ == "conj"
                and child.pos_ in _ANT_NOMINAL
                and child.i < boundary
            ):
                members.append(child)
                queue.append(child)

    if len(members) < 2:
        return None

    conjunctions = [
        t for member in members
        for t in member.children
        if t.dep_ == "cc" and t.i < boundary
    ]

    if not any(t.lower_ == "and" for t in conjunctions):
        return None

    if any(t.lower_ in {"or", "nor"} for t in conjunctions):
        return None

    selected = {}

    for member in members:
        for t in _ant_tokens(member, boundary, True):
            selected[t.i] = t

    for t in conjunctions:
        selected[t.i] = t

    return (
        root,
        members,
        sorted(selected.values(), key=lambda t: t.i)
    )


def _ant_extended_analysis(sent, result):
    original = result.get("antecedent")

    if not original:
        return

    index = original.get("headTokenIndex")
    relative_index = result.get("relativeTokenIndex")

    if not isinstance(index, int):
        return

    if not isinstance(relative_index, int):
        return

    if not 0 <= index < len(sent):
        return

    if not 0 <= relative_index < len(sent):
        return

    head = sent[index]
    boundary = sent[relative_index].i
    required = _ant_required_number(sent, result)

    candidates = []
    aliases = []

    def add(token, evidence, tokens=None, number=None):
        candidate = _ant_candidate(
            token, sent, boundary,
            evidence, tokens, number
        )

        key = tuple(candidate["tokenIndices"])

        if not any(
            tuple(c["tokenIndices"]) == key
            for c in candidates
        ):
            candidates.append(candidate)

    add(head, "relative_clause_attachment")

    # Alternative attachment to a nominal inside a PP.
    for child in head.children:
        if child.dep_ != "prep" or child.i >= boundary:
            continue

        for obj in child.children:
            if (
                obj.dep_ == "pobj"
                and obj.pos_ in _ANT_NOMINAL
                and obj.i < boundary
            ):
                add(obj, "alternative_pp_attachment")

    # Alternative attachment to an outer nominal.
    current = head

    while current.dep_ == "pobj":
        prep = current.head
        outer = prep.head

        if outer.pos_ not in _ANT_NOMINAL:
            break

        if outer.i >= boundary:
            break

        add(outer, "alternative_outer_attachment")
        current = outer

    # Coordinated antecedents.
    coordination = _ant_coordination(head, boundary)

    if coordination:
        root, members, tokens = coordination

        add(
            root,
            "coordinated_antecedent",
            tokens,
            "Plur"
        )

        for member in members:
            add(member, "coordination_member")

    # Apposition is treated as an alias, not ambiguity.
    for child in head.children:
        if (
            child.dep_ == "appos"
            and child.i < boundary
        ):
            aliases.append(
                _ant_candidate(
                    child, sent, boundary,
                    "apposition"
                )
            )

    if head.dep_ == "appos":
        aliases.append(
            _ant_candidate(
                head.head, sent, boundary,
                "apposition"
            )
        )

    # Number agreement is applied only when available.
    for candidate in candidates:
        number = candidate["number"]

        if required is None or number is None:
            agreement = "unknown"
        elif number == required:
            agreement = "match"
        else:
            agreement = "mismatch"

        candidate["numberAgreement"] = agreement

    viable = [
        c for c in candidates
        if c["numberAgreement"] != "mismatch"
    ]

    if not viable:
        viable = candidates

    def rank(candidate):
        score = 0

        if candidate["numberAgreement"] == "match":
            score += 10

        if candidate["evidence"] == "relative_clause_attachment":
            score += 4

        if candidate["evidence"] == "coordinated_antecedent":
            score += 3

        return score

    viable.sort(key=rank, reverse=True)

    preferred = dict(viable[0])

    if len(viable) == 1:
        preferred["certainty"] = "candidate"
        ambiguity = "single_candidate"
    else:
        ambiguity = "possible"

    result["antecedentExtended"] = preferred
    result["antecedentCandidates"] = candidates
    result["antecedentAmbiguity"] = ambiguity
    result["antecedentAliases"] = aliases
    result["antecedentRequiredNumber"] = required


_analyze_relatives_432a = analyze_relatives


def analyze_relatives(sent):
    results = _analyze_relatives_432a(sent)

    for result in results:
        _ant_extended_analysis(sent, result)

    return results


RELATIVE_RULE_VERSION = "4.3.2b"




# Semantic antecedent analysis: 4.3.2c

_ANT_SEMANTIC_LEXICON = {
    "human": {
        "man", "woman", "boy", "girl",
        "person", "people", "human",
        "student", "teacher", "doctor",
        "scientist", "researcher", "professor",
        "engineer", "worker", "employee",
        "child", "parent", "father", "mother",
        "son", "daughter", "brother", "sister",
        "friend", "neighbor", "neighbour",
        "author", "writer", "artist",
        "owner", "driver", "player",
        "candidate", "leader", "member",
        "visitor", "customer", "patient",
        "someone", "anyone", "everyone",
        "somebody", "anybody", "everybody",
        "he", "she", "him", "her", "we",
        "us", "i", "me"
    },

    "animal": {
        "dog", "cat", "bird", "horse",
        "animal", "pet", "lion", "tiger",
        "elephant", "monkey", "fish",
        "rabbit", "mouse", "wolf"
    },

    "organization": {
        "company", "government", "committee",
        "organization", "organisation",
        "university", "school", "team",
        "group", "family", "club",
        "institution", "association",
        "corporation", "agency"
    },

    "location": {
        "room", "city", "country",
        "village", "town", "building",
        "house", "place", "area",
        "region", "street", "park",
        "river", "mountain", "island"
    },

    "object": {
        "book", "desk", "table", "chair",
        "machine", "device", "computer",
        "car", "door", "window", "roof",
        "bridge", "picture", "photograph",
        "bag", "box", "phone", "hair",
        "letter", "document", "tool",
        "product", "prize", "instrument"
    },

    "abstract": {
        "idea", "problem", "theory",
        "concept", "method", "reason",
        "information", "knowledge",
        "evidence", "possibility",
        "decision", "fact", "plan",
        "belief", "question", "answer",
        "result", "experience", "event"
    }
}


_ANT_ENTITY_CLASSES = {
    "PERSON": "human",
    "ORG": "organization",
    "GPE": "location",
    "LOC": "location",
    "FAC": "location",
    "PRODUCT": "object",
    "WORK_OF_ART": "object",
    "EVENT": "abstract",
    "LAW": "abstract"
}


def _ant_semantic_class(token):

    lemma = token.lemma_.lower()
    word = token.lower_

    for category, words in _ANT_SEMANTIC_LEXICON.items():

        if lemma in words or word in words:
            return category, "semantic_lexicon"

    if token.ent_type_ in _ANT_ENTITY_CLASSES:

        return (
            _ANT_ENTITY_CLASSES[token.ent_type_],
            "named_entity"
        )

    return "unknown", "insufficient_evidence"


def _ant_candidate_semantics(sent, candidate):

    head = sent[candidate["headTokenIndex"]]

    if candidate.get("evidence") == "coordinated_antecedent":

        boundary = max(candidate["tokenIndices"]) + sent.start + 1

        coordination = _ant_coordination(head, boundary)

        if coordination:

            _, members, _ = coordination

            classes = [
                _ant_semantic_class(t)[0]
                for t in members
            ]

            if len(set(classes)) == 1:

                return classes[0], "coordination_members"

            return "unknown", "mixed_coordination"

    return _ant_semantic_class(head)


def _ant_semantic_compatibility(word, category):

    word = word.lower()

    if word in {"that", "whose"}:
        return "neutral"

    if category == "unknown":
        return "unknown"

    if word in {"who", "whom"}:

        if category == "human":
            return "match"

        if category in {"animal", "organization"}:
            return "possible"

        return "unlikely"

    if word == "which":

        if category == "human":
            return "unlikely"

        return "match"

    return "neutral"


def _ant_fix_apposition(sent, candidate, aliases):

    indices = candidate["tokenIndices"]

    if not indices:
        return

    start = min(indices)
    end = max(indices)

    candidate["sourceText"] = sent[
        start:end + 1
    ].text

    head_index = candidate["headTokenIndex"]

    excluded = set()

    for alias in aliases:

        alias_indices = alias["tokenIndices"]

        if not alias_indices:
            continue

        if head_index in alias_indices:
            continue

        if not set(alias_indices).issubset(indices):
            continue

        first = min(alias_indices)

        if first > 0 and sent[first - 1].text == ",":
            excluded.update(alias_indices)

    remaining = [
        i for i in indices
        if i not in excluded
    ]

    if head_index not in remaining:
        return

    candidate["tokenIndices"] = remaining

    candidate["text"] = _ant_text([
        sent[i] for i in remaining
    ])


def _ant_semantic_analysis(sent, result):

    candidates = result.get("antecedentCandidates")

    if not candidates:
        return

    word = result["relativeWord"]

    aliases = result.get("antecedentAliases", [])

    for candidate in candidates:

        category, evidence = _ant_candidate_semantics(
            sent, candidate
        )

        candidate["semanticClass"] = category

        candidate["semanticEvidence"] = evidence

        candidate["semanticCompatibility"] = (
            _ant_semantic_compatibility(
                word, category
            )
        )

        _ant_fix_apposition(
            sent, candidate, aliases
        )

    # Preserve all candidates for inspection.
    # Prefer candidates satisfying number agreement.

    viable = [
        c for c in candidates
        if c["numberAgreement"] != "mismatch"
    ]

    number_conflict = not viable

    if number_conflict:
        viable = list(candidates)

    compatible = [
        c for c in viable
        if c["semanticCompatibility"] != "unlikely"
    ]

    semantic_conflict = not compatible

    if compatible:
        viable = compatible

    def rank(candidate):

        score = 0

        if candidate["numberAgreement"] == "match":
            score += 10

        compatibility = candidate["semanticCompatibility"]

        if compatibility == "match":
            score += 6

        elif compatibility == "possible":
            score += 2

        elif compatibility == "unlikely":
            score -= 6

        if candidate["evidence"] == "relative_clause_attachment":
            score += 4

        if candidate["evidence"] == "coordinated_antecedent":
            score += 3

        return score

    viable.sort(key=rank, reverse=True)

    preferred = dict(viable[0])

    preferred["certainty"] = "candidate"

    result["antecedentExtended"] = preferred

    result["antecedentViableCandidates"] = viable

    result["antecedentNumberConflict"] = number_conflict

    result["antecedentSemanticConflict"] = semantic_conflict

    if number_conflict or semantic_conflict:
        result["antecedentAmbiguity"] = "uncertain"

    elif len(viable) == 1:
        result["antecedentAmbiguity"] = "single_candidate"

    else:
        result["antecedentAmbiguity"] = "possible"


_analyze_relatives_432b = analyze_relatives


def analyze_relatives(sent):

    results = _analyze_relatives_432b(sent)

    for result in results:
        _ant_semantic_analysis(sent, result)

    return results


RELATIVE_RULE_VERSION = "4.3.2c"

