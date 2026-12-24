import os
import spacy
from analysis.participle_analysis import analyze_participles, recovered_subject_complement
from analysis.gerund_analysis import detect_gerunds, GERUND_OBJECT_VERBS, recovered_matrix, is_gerund_object_verb
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from analysis.clause_analysis import collect_clauses, find_subordinate_heads, collect_hierarchy
from analysis.modifier_graph import modifier_graph
from analysis.clause_analysis import infinitive_kind
from analysis.infinitive_semantics import analyze_infinitive_semantics
from document.text_extraction import extract_document
from document.document_api_adapter import analyze_api_document
from document.document_response import build_document_response
from document.document_response import DOCUMENT_RESPONSE_RULE_VERSION
from document.document_api_adapter import DOCUMENT_API_ADAPTER_VERSION

app = FastAPI(title="Leapest SVOC Parser", version="0.7.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["POST", "GET"], allow_headers=["*"])
MODEL_NAME = os.getenv("SPACY_MODEL", "en_core_web_sm")
nlp = spacy.load(MODEL_NAME)
if os.getenv("ENABLE_BENEPAR") == "1":
    import benepar
    if not nlp.has_pipe("benepar"):
        nlp.add_pipe("benepar", config={"model": "benepar_en3"})

SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}
OBJECT_DEPS = {"dobj", "obj"}
INDIRECT_OBJECT_DEPS = {"iobj", "dative"}
COMPLEMENT_DEPS = {"attr", "acomp", "oprd", "xcomp"}
MODIFIER_DEPS = {"advmod", "obl", "npadvmod", "advcl", "prep", "agent", "mark", "relcl", "acl", "amod", "nmod"}

def analyze_sentence(sent):
    """Map dependency relations to a cautious school-grammar S/V/O/C/M approximation."""
    tokens = list(sent)
    root = sent.root
    roles = {token.i: "OTHER" for token in tokens}
    reasons = {}
    children = list(root.children)
    subjects = [t for t in children if t.dep_.lower() in SUBJECT_DEPS]
    direct_objects = [t for t in children if t.dep_.lower() in OBJECT_DEPS]
    gerund_objects = [t for t in children if t.dep_.lower() in {"xcomp", "ccomp", "advcl"} and (t.dep_ != "advcl" or (t.i > root.i and not any(x.text == "," and root.i < x.i < t.i for x in tokens) and any(a.lower_ in {"having", "being"} and a.tag_ == "VBG" for a in t.children))) and (t.tag_ == "VBG" or (t.tag_ in {"VBN", "VB"} and any(a.tag_ == "VBG" and a.lower_ in {"having", "being"} and a.dep_ in {"aux", "auxpass"} for a in t.children))) and is_gerund_object_verb(root)]
    if not direct_objects and gerund_objects:
        direct_objects = gerund_objects
    infinitive_objects = [
        t for t in children
        if infinitive_kind(t) == "nominal_object"
    ]
    if not direct_objects and infinitive_objects:
        direct_objects = infinitive_objects
    indirect_objects = [t for t in children if t.dep_.lower() in INDIRECT_OBJECT_DEPS]
    complements = [t for t in children if t.dep_.lower() in COMPLEMENT_DEPS]
    clausal_objects = [t for t in children if t.dep_.lower() == "ccomp" and root.lemma_.lower() != "be" and (any(a.dep_ in SUBJECT_DEPS for a in t.children) or any(a.dep_ == "mark" and a.lower_ in {"that", "whether", "if"} for a in t.children)) and not (t.i < root.i and any(a.text == "," and t.i < a.i < root.i for a in tokens))]
    if clausal_objects and root.lemma_.lower() in {"ask", "tell", "show", "inform"} and len(direct_objects) == 1:
        indirect_objects.extend(direct_objects)
        direct_objects = clausal_objects
    elif not direct_objects and clausal_objects:
        direct_objects = clausal_objects

    complements = [t for t in complements if t not in direct_objects]

    # spaCy may attach the object as the subject of a predicative clause.
    # Recover school-grammar O+C only for licensed verbs and non-finite predicates.
    object_predicate_verbs = {"make", "find", "consider", "keep", "leave", "call", "name", "elect", "appoint", "paint", "render", "let", "have", "see", "hear", "watch", "feel", "notice", "believe", "expect", "want", "ask", "encourage", "persuade", "allow", "force", "tell", "order", "invite", "remind"}
    lemma = root.lemma_.lower()
    recovered_pairs = []
    if lemma in object_predicate_verbs:
        for pred in children:
            if pred.dep_.lower() not in {"ccomp", "xcomp", "oprd", "acomp"}:
                continue
            if any(t.dep_ == "mark" and t.lower_ in {"that", "whether", "if"} for t in pred.children):
                continue
            nonfinite = pred.pos_ in {"ADJ", "NOUN", "PROPN"} or (pred.pos_ == "VERB" and pred.tag_ in {"VB", "VBG", "VBN"})
            if not nonfinite or any(t.dep_ in {"aux", "auxpass"} and t.tag_ in {"VBD", "VBP", "VBZ", "MD"} for t in pred.children):
                continue
            embedded_subjects = [t for t in pred.children if t.dep_.lower() in SUBJECT_DEPS and root.i < t.i < pred.i]
            candidates = embedded_subjects or [t for t in direct_objects if root.i < t.i < pred.i and t != pred]
            if not candidates and lemma in {"appoint", "elect", "name", "call"} and pred.dep_ == "oprd" and pred.pos_ in {"NOUN", "PROPN", "ADJ"}:
                candidates = [t for t in indirect_objects if root.i < t.i < pred.i and t.pos_ in {"PRON", "NOUN", "PROPN"}]
                if len(candidates) == 1:
                    indirect_objects.remove(candidates[0])
                else:
                    candidates = []
            if not candidates:
                continue
            obj = candidates[0]
            direct_objects = [t for t in direct_objects if t != pred]
            if obj not in direct_objects:
                direct_objects.append(obj)
            if pred not in complements:
                complements.append(pred)
            recovered_pairs.append((obj, pred))

    # Ambiguous "her + office" after appointment verbs: prefer the
    # school-grammar object-complement reading, but flag the alternative.
    ambiguous_appointment = False
    if lemma in {"elect", "appoint", "name"} and len(direct_objects) == 1:
        pred = direct_objects[0]
        candidates = [t for t in pred.children if t.dep_ == "poss" and t.lower_ == "her"
                      and t.i == pred.i - 1 and pred.lemma_.lower() in
                      {"president", "chairperson", "chairman", "chairwoman", "captain", "leader", "director", "secretary", "treasurer"}]
        if candidates:
            obj = candidates[0]
            direct_objects = [obj]
            complements.append(pred)
            recovered_pairs.append((obj, pred))
            ambiguous_appointment = True

    copulas = [t for t in children if t.dep_.lower() == "cop"]
    linking_lemmas = {"be", "become", "seem", "appear", "feel", "look", "sound", "taste", "smell", "remain", "stay", "get", "grow", "turn", "prove", "fall"}
    subject_complements = [t for t in children if t.dep_.lower() in {"attr", "acomp"} or (t.dep_.lower() in {"xcomp", "oprd"} and t.pos_ == "ADJ") or (lemma == "be" and (t.dep_ == "ccomp" or (t.dep_ == "xcomp" and any(a.tag_ == "TO" for a in t.children)) or (t.dep_ == "advmod" and t.lower_ == "abroad")))]
    has_predicative_complement = bool(subject_complements)
    copula_is_child = bool(copulas)
    linking_verb_root = root.lemma_.lower() in linking_lemmas and has_predicative_complement and not direct_objects
    is_copular = copula_is_child or linking_verb_root or (root.pos_ in {"ADJ", "NOUN", "PROPN"} and not direct_objects and any(t.dep_.lower() in SUBJECT_DEPS for t in children))

    for token in subjects:
        roles[token.i] = "S"
        reasons[token.i] = "主語に対応する依存関係"
    if is_copular:
        if copula_is_child:
            roles[root.i] = "C"
            reasons[root.i] = "連結動詞の後に置かれる主格補語"
            for token in copulas:
                roles[token.i] = "V"
                reasons[token.i] = "連結動詞（be動詞など）"
        else:
            roles[root.i] = "V"
            reasons[root.i] = "主語と補語を結ぶ連結動詞"
            for token in children:
                if token in subject_complements:
                    roles[token.i] = "C"
                    reasons[token.i] = "主語の状態・性質を表す補語"
        pattern = "第2文型 (SVC)"
    else:
        roles[root.i] = "V"
        reasons[root.i] = "文の中心となる述語"
        for token in tokens:
            if token.head == root and token.dep_.lower() in {"aux", "auxpass", "neg"}:
                roles[token.i] = "V"
                reasons[token.i] = "助動詞・否定など述語の一部"
        for token in direct_objects:
            roles[token.i] = "O"
            reasons[token.i] = "動詞の直接目的語"
        for token in indirect_objects:
            roles[token.i] = "O"
            reasons[token.i] = "動詞の間接目的語"
        for token in complements:
            # An xcomp after a direct object often functions as object complement.
            if token.dep_.lower() == "xcomp" and direct_objects:
                roles[token.i] = "C"
                reasons[token.i] = "目的語の状態・動作を説明する補語候補"
            elif token.dep_.lower() in {"attr", "acomp", "oprd"}:
                roles[token.i] = "C"
                reasons[token.i] = "主語または目的語を説明する補語候補"

        for obj, pred in recovered_pairs:
            roles[obj.i] = "O"
            reasons[obj.i] = "目的格補語の意味上の主語（主節の目的語）"
            roles[pred.i] = "C"
            reasons[pred.i] = "目的語の状態・動作を表す目的格補語"

        if indirect_objects and direct_objects:
            pattern = "第4文型候補 (SVOO)"
        elif direct_objects and any(roles[t.i] == "C" for t in complements):
            pattern = "第5文型候補 (SVOC)"
        elif direct_objects:
            pattern = "第3文型候補 (SVO)"
        elif any(roles[t.i] == "C" for t in complements):
            pattern = "要確認（補語を含む構文候補）"
        else:
            pattern = "第1文型候補 (SV)"

    # Merge simple noun-phrase dependents into their head's S/O/C label.
    # Do NOT absorb relative clauses, prepositional phrases, or subordinate clauses.
    phrase_deps = {"det", "poss", "compound", "amod", "nummod", "quantmod", "predet", "neg"}
    for token in tokens:
        head_role = roles.get(token.head.i, "OTHER")
        if roles[token.i] == "OTHER" and token.dep_.lower() in phrase_deps and head_role in {"S", "O", "C"}:
            roles[token.i] = head_role
            reasons[token.i] = "名詞句・補語句の一部"

    for token in tokens:
        dep = token.dep_.lower()
        if roles[token.i] == "OTHER" and (dep in MODIFIER_DEPS or token.pos_ == "ADV"):
            roles[token.i] = "M"
            reasons[token.i] = "動詞・名詞などを修飾する語句候補"

    # Treat each embedded clause as one unit in the matrix sentence.
    # Analyze its internal S/V/O/C/M separately in collect_clauses().
    subordinate_heads = find_subordinate_heads(sent)
    subordinate_ids = {t.i for t in subordinate_heads}
    for head in subordinate_heads:
        if any(a.i in subordinate_ids for a in head.ancestors):
            continue
        if any(head == pred for _, pred in recovered_pairs):
            continue
        dependent_role = roles.get(head.i, "OTHER")
        if dependent_role not in {"S", "O", "C"}:
            dependent_role = "M" if head.dep_.lower() in {"relcl", "acl", "advcl"} else "OTHER"
        for token in head.subtree:
            if sent.start <= token.i < sent.end:
                roles[token.i] = dependent_role
                reasons[token.i] = "従属節全体（内部構造は下に表示）"

    # Preserve the complement's internal arguments without absorbing its recovered object.
    for obj, pred in recovered_pairs:
        object_ids = {t.i for t in obj.subtree}
        for token in pred.subtree:
            if token.i not in object_ids and token.pos_ != "PUNCT":
                roles[token.i] = "C"
                reasons[token.i] = "目的格補語句の一部"

    # Matrix-level roles cover entire nonfinite argument phrases.
    for head in direct_objects:
        if head.dep_ in {"xcomp", "ccomp", "advcl"}:
            for token in head.subtree:
                if token.pos_ != "PUNCT":
                    roles[token.i] = "O"
                    reasons[token.i] = "目的語となる節・不定詞句・動名詞句"
    # Purpose infinitives after stop are not nominal objects.
    if lemma == "stop":
        for head in children:
            if head.dep_ == "xcomp" and any(t.tag_ == "TO" for t in head.children):
                for token in head.subtree:
                    if token.pos_ != "PUNCT":
                        roles[token.i] = "M"
                        reasons[token.i] = "目的を表す不定詞句"
    # Adverbial noun phrases and matrix prepositional adjuncts.
    for head in children:
        if head.dep_ in {"npadvmod", "prep"} and roles[head.i] == "M":
            for token in head.subtree:
                if token.pos_ != "PUNCT" and roles[token.i] in {"OTHER", "M"}:
                    roles[token.i] = "M"
                    reasons[token.i] = "修飾句の一部"

    # Recover a lexical gerund-taking verb incorrectly tagged as an auxiliary.
    matrix = recovered_matrix(root)
    if matrix is not None:
        roles[matrix.i] = "V"
        reasons[matrix.i] = "動名詞を目的語に取る主節の動詞"
        pattern = "第3文型候補 (SVO)"

    # Clause-initial inverted conditional: Were I ..., Had I ..., Should I ...
    for head in children:
        if head.dep_ not in {"ccomp", "advcl"} or head.i != sent.start:
            continue
        if head.lower_ not in {"were", "had", "should"}:
            continue
        if not any(t.dep_ in SUBJECT_DEPS and t.i > head.i for t in head.children):
            continue
        if not any(t.text == "," and head.i < t.i < root.i for t in tokens):
            continue
        for token in head.subtree:
            if token.i < root.i and token.pos_ != "PUNCT":
                roles[token.i] = "M"
                reasons[token.i] = "ifを省略した倒置条件節"

    for token in children:
        if token.dep_ in {"aux", "auxpass", "neg", "prt"}:
            roles[token.i] = "V"
            reasons[token.i] = "述語の一部"

    def assign_phrase(head, role):
        for token in head.subtree:
            if token.pos_ != "PUNCT":
                roles[token.i] = role
                reasons[token.i] = "文要素を構成する句・節"

    if is_copular:
        for head in subject_complements:
            if head.dep_ in {"ccomp", "xcomp"} or head.pos_ in {"ADJ", "VERB"}:
                assign_phrase(head, "C")
            elif head.pos_ in {"NOUN", "PROPN"}:
                for child in head.children:
                    if child.dep_ == "acl" and any(a.tag_ == "TO" for a in child.children):
                        assign_phrase(child, "C")
    for head in direct_objects:
        for child in head.children:
            if (child.dep_ == "prep" and child.lower_ == "than") or (head.tag_ in {"JJR", "JJS"} and child.dep_ == "prep" and child.lower_ == "of"):
                assign_phrase(child, "O")
    if any(t.dep_ == "nsubjpass" for t in subjects):
        for head in children:
            if head.dep_ == "xcomp" and any(a.tag_ == "TO" for a in head.children) and roles[head.i] == "OTHER":
                assign_phrase(head, "M")

    # Negative adverbs are modifiers, unlike verbal negation not/n't.
    for token in tokens:
        if token.lower_ == "never" and token.dep_ == "neg" and token.head == root:
            roles[token.i] = "M"
            reasons[token.i] = "頻度・否定を表す副詞"

    # Extraposition: keep matrix roles separate from the postponed argument.
    # Require an explicit it and a predicative adjective, not merely a following clause.
    special = []
    dummy_subjects = [t for t in subjects if t.lower_ == "it"]
    pred_heads = [t for t in children if t.pos_ == "ADJ" and t.dep_ in {"acomp", "attr", "oprd", "xcomp", "ccomp"}]
    if copula_is_child and root.pos_ == "ADJ":
        pred_heads.append(root)
    for pred in pred_heads:
        candidates = [t for t in list(pred.children) + children
                      if t != pred and t.i > pred.i and t.dep_ in {"ccomp", "xcomp", "advcl", "csubj"}
                      and (any(a.tag_ == "TO" and a.lower_ == "to" for a in t.children)
                           or any(a.lower_ in {"that", "whether", "if", "why", "how", "what", "when", "where", "who"} for a in t.children))]
        candidates = sorted(set(candidates), key=lambda t: t.i)
        if not candidates:
            continue
        tail = candidates[0]
        # Degree infinitives are not postponed nominal arguments.
        if any(a.tag_ == "TO" for a in tail.children) and any(
            a.lower_ in {"too", "enough"} and a.dep_ in {"advmod", "quantmod"}
            for a in pred.children
        ):
            continue
        dummy_objects = [t for t in tokens if t.lower_ == "it" and root.i < t.i < pred.i
                         and (t.head == root or t.head == pred) and t.dep_ in OBJECT_DEPS | SUBJECT_DEPS]
        if dummy_subjects and (lemma in linking_lemmas or copula_is_child):
            dummy = dummy_subjects[0]
            kind = "formalSubject"
            label = "形式主語"
            actual = "真主語"
            pattern = "第2文型 (SVC)"
        elif dummy_objects and lemma in {"think", "find", "consider", "make", "believe", "deem", "feel"}:
            dummy = dummy_objects[0]
            kind = "formalObject"
            label = "形式目的語"
            actual = "真目的語"
            pattern = "第5文型候補 (SVOC)"
        else:
            continue
        assign_phrase(pred, "C")
        roles[dummy.i] = "S" if kind == "formalSubject" else "O"
        reasons[dummy.i] = label
        roles[root.i] = "C" if copula_is_child else "V"
        for t in copulas:
            roles[t.i] = "V"
        assign_phrase(tail, "M")
        for t in tail.subtree:
            if t.pos_ != "PUNCT":
                reasons[t.i] = actual + "（主節の色分けでは別枠扱い）"
        special.append({"kind": kind, "dummy": dummy.text, "actual": " ".join(t.text for t in tail.subtree if t.pos_ != "PUNCT"), "dummyToken": dummy.i - sent.start, "actualTokens": [t.i - sent.start for t in tail.subtree if t.pos_ != "PUNCT"]})
        break

    # Time-taking extraposition: It takes (someone) a duration to do ...
    if not special and dummy_subjects and lemma == "take":
        duration_units = {"second", "minute", "hour", "day", "week", "month", "year", "while", "moment", "time"}
        durations = [t for t in direct_objects + indirect_objects if t.lemma_.lower() in duration_units]
        tails = [t for t in children if t.dep_ in {"xcomp", "advcl", "ccomp", "csubj"}
                 and any(a.lower_ == "to" and a.tag_ == "TO" for a in t.children)]
        if len(durations) == 1 and len(tails) == 1 and durations[0].i < tails[0].i:
            dummy, tail = dummy_subjects[0], tails[0]
            roles[dummy.i] = "S"
            reasons[dummy.i] = "形式主語"
            assign_phrase(tail, "M")
            for t in tail.subtree:
                if t.pos_ != "PUNCT":
                    reasons[t.i] = "真主語（主節の色分けでは別枠扱い）"
            pattern = "第4文型候補 (SVOO)" if any(t != durations[0] for t in direct_objects + indirect_objects) else "第3文型候補 (SVO)"
            special.append({"kind": "formalSubject", "dummy": dummy.text,
                            "actual": " ".join(t.text for t in tail.subtree if t.pos_ != "PUNCT"),
                            "dummyToken": dummy.i - sent.start,
                            "actualTokens": [t.i - sent.start for t in tail.subtree if t.pos_ != "PUNCT"]})

    # Separate structural annotations from the legacy matrix role labels.
    constructions = []
    for pred in tokens:
        if pred.pos_ not in {"ADJ", "ADV"}:
            continue
        for degree in pred.children:
            if degree.lower_ not in {"too", "enough", "so"} or degree.dep_ != "advmod":
                continue
            for tail in list(pred.children) + (children if pred in subject_complements else []):
                if tail.i <= pred.i or tail.dep_ not in {"advcl", "xcomp", "ccomp"}:
                    continue
                marker = "that" if degree.lower_ == "so" else "to"
                if not any(t.lower_ == marker for t in tail.children):
                    continue
                constructions.append({"kind": {"too": "tooTo", "enough": "enoughTo", "so": "soThat"}[degree.lower_],
                                      "focus": pred.text, "text": tail.doc[tail.left_edge.i:tail.right_edge.i + 1].text})
                if pred in subject_complements:
                    assign_phrase(tail, "M")
                break

    # Cleft candidates: it + be + focused constituent + relative/that clause.
    if dummy_subjects and lemma == "be" and not special:
        for focus in children:
            if focus.dep_ not in {"attr", "prep", "acomp"}:
                continue
            for tail in list(focus.children) + children:
                if tail.i <= focus.i or tail.dep_ not in {"relcl", "ccomp", "advcl"}:
                    continue
                if any(t.lower_ in {"that", "who", "whom", "which"} for t in tail.children):
                    constructions.append({"kind": "cleftCandidate", "focus": focus.text,
                                          "text": tail.doc[tail.left_edge.i:tail.right_edge.i + 1].text})
                    break

    # Explicit-subject coordinated predicates: retain original token offsets.
    coordinated = []
    queue = [root]
    while queue:
        head = queue.pop(0)
        for child in head.children:
            if child.dep_ == "conj" and child.pos_ in {"VERB", "AUX"}:
                queue.append(child)
                if any(t.dep_ in SUBJECT_DEPS for t in child.children):
                    coordinated.append(child)
    main_clauses = []
    if coordinated:
        heads = sorted([root] + coordinated, key=lambda t: t.i)
        for head in heads:
            excluded = {t.i for other in heads if other != head and other in head.subtree for t in other.subtree}
            ids = [t.i for t in head.subtree if t.i not in excluded and t.dep_ != "cc" and t.pos_ != "PUNCT"]
            main_clauses.append({"head": head.text, "tokenIndices": [i - sent.start for i in ids],
                                 "text": " ".join(sent.doc[i].text for i in ids)})

    # Preserve original order and merge adjacent tokens with the same role.
    for head in root.children:
        if infinitive_kind(head, roles, special) == "result":
            for token in head.subtree:
                if roles.get(token.i) == "OTHER" and token.pos_ != "PUNCT":
                    roles[token.i] = "M"
                    reasons[token.i] = "Result infinitive"

    gerunds = detect_gerunds(sent)
    for item in gerunds:
        head = sent.doc[sent.start + item["headToken"]]
        role = item["grammaticalRole"]
        if item["roleScope"] == "clause" and role in {"S", "O", "C"} and (head.head == root or head == root) and (roles[head.i] == role or (head == root and matrix is not None)):
            for index in item["tokenIndices"]:
                roles[sent.start + index] = role
                reasons[sent.start + index] = "動名詞句の一部"

    # Synchronize recovered participial complements with matrix roles.
    participles = analyze_participles(sent, gerunds)
    recovered_linking = recovered_subject_complement(root)

    if recovered_linking is not None and matrix is None:
        candidates = [
            item for item in participles
            if item["kind"] == "subject_complement"
            and item["headToken"] == root.i - sent.start
        ]

        recovered_subjects = [
            t for t in tokens
            if t.dep_ in SUBJECT_DEPS
            and t.head in {root, recovered_linking}
        ]

        if len(candidates) == 1 and len(recovered_subjects) == 1:
            subject = recovered_subjects[0]

            for token in subject.subtree:
                if token.pos_ != "PUNCT":
                    roles[token.i] = "S"
                    reasons[token.i] = "Recovered matrix subject"

            roles[recovered_linking.i] = "V"
            reasons[recovered_linking.i] = "Recovered linking verb"

            for index in candidates[0]["tokenIndices"]:
                token = sent.doc[sent.start + index]

                if token.pos_ != "PUNCT":
                    roles[token.i] = "C"
                    reasons[token.i] = "Participial subject complement"

            subjects = recovered_subjects
            pattern = "\u7b2c2\u6587\u578b (SVC)"

    parts = []
    prev_end = tokens[0].idx if tokens else 0
    for token in tokens:
        role = roles[token.i]
        value = token.text
        if parts and parts[-1]["role"] == role and token.pos_ != "PUNCT":
            parts[-1]["text"] += sent.doc.text[prev_end:token.idx] + value
            if reasons.get(token.i) and reasons.get(token.i) != parts[-1]["explanation"]:
                parts[-1]["explanation"] += "；" + reasons[token.i]
        else:
            parts.append({
                "text": value,
                "role": role,
                "explanation": reasons.get(token.i, f"依存関係: {token.dep_} / 品詞: {token.pos_}")
            })
        prev_end = token.idx + len(token.text)

    # A lightweight structural audit: patterns are candidates, not guaranteed labels.
    warning = "her が目的格か所有格かは文脈により異なります。ここでは目的格補語の読みを優先しました。" if ambiguous_appointment else None
    if root.lemma_.lower() == "be" and any(t.dep_.lower() == "expl" for t in children):
        pattern = "要確認（There is / There are の存在構文）"
        warning = "存在構文は学校文法上の文型分類に異なる扱いがあります。"
    elif not subjects:
        warning = "主語を通常の依存関係から特定できません。命令文・倒置・省略などの可能性があります。"
    elif is_copular and direct_objects:
        warning = "連結動詞構文と目的語候補が同時に検出されました。解析結果を確認してください。"
    elif root.pos_ not in {"VERB", "AUX"} and not is_copular:
        warning = "文の中心語が一般的な動詞ではありません。文型の判定は要確認です。"

    try:
        tree = sent._.parse_string
    except Exception:
        tree = ""
    dependencies = [
        f"{t.text} ← {t.head.text} ({t.dep_}, {t.pos_})"
        for t in tokens if t.dep_ != "ROOT"
    ]
    notes = [
        "これはspaCyの依存構造を学校文法のSVOCに対応付けた候補判定です。確定的な正解ではありません。",
        "依存関係: " + "; ".join(dependencies[:24]),
    ]
    for item in special:
        notes.append(("形式主語・真主語: " if item["kind"] == "formalSubject" else "形式目的語・真目的語: ") + item["dummy"] + " → " + item["actual"])
    if tree:
        notes.append("句構造木: " + tree)
    if warning:
        notes.append(warning)
    return {
        "original": sent.text,
        "pattern": pattern,
        "translation": "この無料解析エンジンは日本語訳を生成しません。",
        "parts": parts,
        "specialConstructions": special,
        "constructionCandidates": constructions,
        "mainClauseCandidates": main_clauses,
        "clauses": collect_clauses(sent, roles, special),
        "infinitiveSemantics": analyze_infinitive_semantics(sent, roles, special),
        "gerundAnalysis": gerunds,
        "participleAnalysis": participles,
        "hierarchy": collect_hierarchy(sent, parts, pattern, roles, special),
        "modifierGraph": modifier_graph(sent, roles, special),
        "explanation": "S=主語、V=述語、O=目的語、C=補語、M=修飾語。色分けは依存関係ラベルに基づく候補です。従属節の内部構造も下に表示します。",
        "notes": notes,
        "warning": warning,
    }

@app.get("/health")
def health():

    return {
        "ok": True,
        "engine": "spaCy (benepar optional)",
        "version": "0.7.0",
        "model": MODEL_NAME,
        "analysisVersion": DOCUMENT_RESPONSE_RULE_VERSION,
        "adapterVersion": DOCUMENT_API_ADAPTER_VERSION,
        "features": {
            "paragraphAnalysis": True,
            "textNormalization": True,
            "sentenceBoundaryRecovery": True,
            "dependencyRecovery": True,
            "interrogativeAnalysis": True,
            "sourceLocations": True,
            "imageExtraction": True,
            "pdfExtraction": True,
        },
        "limits": {
            "maxInputCharacters": 6000,
            "maxReturnedSentences": 10,
        },
    }

@app.post("/extract")
async def extract(file: UploadFile = File(...)):
    data = await file.read()
    try:
        return extract_document(file.filename or "upload", file.content_type or "", data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/analyze")
async def analyze(text: str = Form(""), file: UploadFile | None = File(None)):
    # The normal UI uses /extract first so the learner can correct OCR errors.
    # Legacy direct upload is supported for compatibility and carries warnings.
    extracted = text
    ocr_warnings = []
    if file:
        data = await file.read()
        try:
            result = extract_document(file.filename or "upload", file.content_type or "", data)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if extracted:
            extracted += "\n" + result["extractedText"]
        else:
            extracted = result["extractedText"]
        ocr_warnings = result["warnings"]
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="英文を読み取れませんでした。")
    if len(extracted) > 6000:
        raise HTTPException(status_code=400, detail="英文は6000文字以内にしてください。")
    document_result = analyze_api_document(
        nlp,
        extracted,
        analyze_sentence,
        max_sentences=10,
    )
    sentences = document_result["sentences"]
    if not sentences:
        raise HTTPException(
            status_code=422,
            detail="\u82f1\u6587\u306e\u69cb\u6587\u3092\u5b89\u5168\u306b\u89e3\u6790\u3067\u304d\u307e\u305b\u3093\u3067\u3057\u305f\u3002",
        )
    warnings = ocr_warnings + ["無料の統語解析モデルによる候補判定です。学校文法のSVOCと依存文法は一対一に対応しません。"]
    warnings.extend(document_result["warnings"])
    if any(item["warning"] for item in sentences):
        warnings.append("一部の文に構造上の注意があります。各文の学習ポイントを確認してください。")
    return build_document_response(
        extracted,
        warnings,
        document_result,
    )