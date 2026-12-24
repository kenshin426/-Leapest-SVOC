"""Conservative school-grammar gerund annotations."""
SUBJECT_DEPS = {'nsubj','nsubjpass','csubj','csubjpass'}
GERUND_OBJECT_VERBS = {'enjoy','finish','avoid','mind','consider','regret','admit','deny','remember','recall','risk','resent','suggest','recommend','postpone','dislike','miss','imagine','stop','practice','quit','like','love','hate','prefer','need','continue','require'}
GERUND_COMPLEMENT_NOUNS = {'hobby','pastime','activity','job','goal','dream','task'}
# Nominal readings are deliberately limited to known activity words.
ACTIVITY_NOUNS = {'swimming','reading','writing','singing','dancing','running','walking','cooking','cycling','fishing','shopping','leaving','coming','learning','teaching','painting','drawing','traveling','travelling','smoking','working','studying','playing','training','speaking','listening','sleeping','opening','closing','meeting','helping','skiing','skating','gardening','camping'}

GERUND_RULE_VERSION = "4.2.0"

PASSIVE_MEANING_VERBS = {'need', 'require'}

def is_with_participle(head):
    if head.dep_ not in {'pcomp', 'pobj'}:
        return False
    prep = head.head
    if prep.lower_ != 'with' or prep.pos_ != 'ADP':
        return False
    return any(
        t.dep_ in SUBJECT_DEPS and t.tag_ != 'PRP$'
        for t in head.children
    )

def semantic_voice(head):
    if head.dep_ in {'xcomp', 'ccomp', 'dobj', 'obj'}:
        governor = head.head
    else:
        governor = recovered_matrix(head)
    if governor is not None and (
        governor.lemma_.lower() in PASSIVE_MEANING_VERBS
        or governor.lower_ in {
            'need', 'needs', 'needed',
            'require', 'requires', 'required'
        }
    ):
        return 'passive'
    if any(
        t.dep_ == 'auxpass'
        for t in head.children
    ):
        return 'passive'
    return 'active' if head.pos_ in {'VERB', 'AUX'} else 'unknown'

def semantic_patient(head):
    if semantic_voice(head) != 'passive':
        return None
    governor = recovered_matrix(head) or head.head
    if governor.lemma_.lower() not in PASSIVE_MEANING_VERBS and governor.lower_ not in {
        'need', 'needs', 'needed',
        'require', 'requires', 'required'
    }:
        return None
    subjects = [
        t for t in governor.children
        if t.dep_ in SUBJECT_DEPS
    ]
    if recovered_matrix(head):
        subjects = [
            t for t in head.children
            if t.dep_ in SUBJECT_DEPS
        ]
    if len(subjects) != 1:
        return None
    tokens = [
        t for t in subjects[0].subtree
        if t.pos_ != 'PUNCT'
    ]
    return {
        'text': head.doc[tokens[0].i:tokens[-1].i+1].text,
        'type': 'semantic_patient',
        'certainty': 'candidate',
        'tokenIndices': [
            t.i - head.sent.start for t in tokens
        ]
    }

def possessive_subject(head):
    candidates = [t for t in head.children if t.dep_ == 'poss' or (t.dep_ in SUBJECT_DEPS and t.tag_ == 'PRP$')]
    return candidates[0] if len(candidates) == 1 else None

def gerund_auxiliaries(head):
    return [t for t in head.children if t.dep_ in {'aux','auxpass','neg'}]


def _build_recovery_forms():
    forms = set(GERUND_OBJECT_VERBS)
    for verb in GERUND_OBJECT_VERBS:
        if verb.endswith("y") and verb[-2] not in "aeiou":
            forms.add(verb[:-1] + "ies")
            forms.add(verb[:-1] + "ied")
        else:
            forms.add(verb + ("es" if verb.endswith(("s", "sh", "ch", "x", "z", "o")) else "s"))
            forms.add(verb + ("d" if verb.endswith("e") else "ed"))
    forms.update({"stopped", "admitted", "preferred", "regretted", "quitted"})
    return forms

_RECOVERY_FORMS = _build_recovery_forms()

def is_gerund_object_verb(token):
    return (
        token.lemma_.lower() in GERUND_OBJECT_VERBS
        or token.lower_ in _RECOVERY_FORMS
    )

def recovered_matrix(head):
    if head.dep_ != 'ROOT' or head.tag_ != 'VBG':
        return None
    candidates = [t for t in head.children if t.dep_ == 'aux' and is_gerund_object_verb(t) and t.tag_ in {'VBD','VBP','VBZ'} and t.i < head.i]
    return candidates[0] if len(candidates) == 1 and any(t.dep_ in SUBJECT_DEPS for t in head.children) else None

def root_complement(head):
    return head.dep_ == 'ROOT' and head.tag_ == 'VBG' and any(t.lemma_.lower() == 'be' and t.dep_ == 'aux' for t in head.children) and any(t.dep_ in SUBJECT_DEPS and t.lemma_.lower() in GERUND_COMPLEMENT_NOUNS for t in head.children)

def is_gerund_candidate(head):
    if is_with_participle(head):
        return False
    dep = head.dep_.lower()
    if head.pos_ == 'NOUN':
        return head.lower_ in ACTIVITY_NOUNS and dep in SUBJECT_DEPS | {'dobj','obj','attr','pobj'}
    if head.pos_ not in {'VERB','AUX'}:
        return False
    form = head.tag_ == 'VBG' or (head.tag_ == 'VBN' and any(t.lower_ in {'having','being'} for t in gerund_auxiliaries(head)))
    if not form:
        return False
    if dep in SUBJECT_DEPS | {'dobj','obj','attr','pcomp'}:
        return True
    if dep in {'xcomp','ccomp'}:
        return is_gerund_object_verb(head.head) and not any(t.tag_ in {'VBD','VBP','VBZ','MD'} and t.dep_ in {'aux','auxpass'} for t in head.children)
    return bool(recovered_matrix(head) or root_complement(head))

def gerund_span_tokens(head):
    matrix = recovered_matrix(head)
    exclude = set()
    if matrix or root_complement(head):
        for child in head.children:
            if child.dep_ in SUBJECT_DEPS | {'aux','auxpass','neg','conj','cc'} and child != possessive_subject(head):
                exclude.update(t.i for t in child.subtree)
    return [t for t in head.subtree if t.i not in exclude and t.pos_ != 'PUNCT']

def reference(token, kind, certainty):
    return {'text':token.text,'type':kind,'certainty':certainty,'tokenIndices':[token.i-token.sent.start]}

def unspecified():
    return {'text':None,'type':'generic_or_contextual','certainty':'unknown','tokenIndices':[]}

def semantic_subject(head):
    if semantic_patient(head) is not None:
        return unspecified()
    poss = possessive_subject(head)
    if poss is not None:
        return reference(poss,'possessive_subject','high')
    matrix = recovered_matrix(head)
    if head.dep_ in SUBJECT_DEPS | {'attr'} or root_complement(head):
        return unspecified()
    explicit = [t for t in head.children if t.dep_ in SUBJECT_DEPS]
    if len(explicit) == 1:
        return reference(explicit[0],'context_subject' if matrix else 'explicit_subject','candidate')
    if head.dep_ in {'pcomp','pobj'} and head.head.pos_ == 'ADP':
        governor = head.head.head
        if head.head.lower_ == 'for' and governor.lemma_.lower() == 'thank':
            objects = [t for t in governor.children if t.dep_ in {'dobj','obj'}]
            if len(objects) == 1:
                return reference(objects[0],'object_control','high')
    current = head.head
    seen = set()
    while current.i not in seen:
        seen.add(current.i)
        subjects = [t for t in current.children if t.dep_ in SUBJECT_DEPS and t.lower_ != 'it' and t != head]
        if len(subjects) == 1:
            return reference(subjects[0],'context_subject','candidate')
        current = current.head
    return unspecified()

def gerund_grammatical_role(head):
    if head.dep_ in SUBJECT_DEPS: return 'S'
    if head.dep_ in {'attr','acomp','oprd'} or root_complement(head): return 'C'
    if head.dep_ in {'dobj','obj','pcomp','pobj'} or recovered_matrix(head) or (head.dep_ in {'xcomp','ccomp'} and is_gerund_object_verb(head.head)): return 'O'
    return 'M'

def gerund_construction(head):
    aux = gerund_auxiliaries(head)
    if any(t.lower_ == 'having' for t in aux): return 'perfect'
    if any(t.lower_ == 'being' for t in aux): return 'passive'
    if possessive_subject(head) is not None: return 'possessive'
    if root_complement(head): return 'nominal_complement'
    return 'nominal' if head.pos_ == 'NOUN' else 'verbal'

def detect_gerunds(sent):
    results = []
    for head in sent:
        if not is_gerund_candidate(head): continue
        tokens = gerund_span_tokens(head)
        if not tokens: continue
        prep = head.head if head.dep_ in {'pcomp','pobj'} and head.head.pos_ == 'ADP' else None
        results.append({'grammaticalRole':gerund_grammatical_role(head),'roleScope':'preposition' if prep is not None else 'clause','governingPreposition':prep.text if prep is not None else None,'head':head.text,'headToken':head.i-sent.start,'text':head.doc[tokens[0].i:tokens[-1].i+1].text,'tokenIndices':[t.i-sent.start for t in tokens],'pos':head.pos_,'tag':head.tag_,'dependency':head.dep_,'construction':gerund_construction(head),'semanticSubject':semantic_subject(head),'semanticVoice':semantic_voice(head),'semanticPatient':semantic_patient(head),'certainty':'candidate' if head.pos_ == 'NOUN' or recovered_matrix(head) else 'high'})
    return results
