"""Unit tests for modifier graph without requiring installed language models."""
import unittest
from analysis.modifier_graph import modifier_graph

class Token:
    def __init__(self, i, text, idx, dep, head=None):
        self.i = i
        self.text = text
        self.idx = idx
        self.dep_ = dep
        self.pos_ = {"ROOT": "VERB", "amod": "ADJ", "advmod": "ADV", "det": "DET", "punct": "PUNCT"}.get(dep, "NOUN")
        self.children = []
        self.head = head or self

class Sentence(list):
    def __init__(self, tokens):
        super().__init__(tokens)
        self.start = 0
        self.start_char = 0

class ModifierGraphTests(unittest.TestCase):
    def test_adjective_and_adverb_targets(self):
        # The beautiful girl speaks English fluently.
        spec = [
            ("The", "det", 2), ("beautiful", "amod", 2), ("girl", "nsubj", 3),
            ("speaks", "ROOT", 3), ("English", "dobj", 3),
            ("fluently", "advmod", 3), (".", "punct", 3),
        ]
        tokens = []
        offset = 0
        for i, (word, dep, _head) in enumerate(spec):
            tokens.append(Token(i, word, offset, dep))
            offset += len(word) + 1
        for i, (_, _, head_i) in enumerate(spec):
            tokens[i].head = tokens[head_i]
        result = modifier_graph(Sentence(tokens))
        relations = {(e["from"], e["to"], e["dependency"]) for e in result["edges"]}
        self.assertIn((1, 2, "amod"), relations)
        self.assertIn((5, 3, "advmod"), relations)
        self.assertNotIn((4, 3, "dobj"), relations)

    def test_out_of_sentence_target_is_ignored(self):
        target = Token(99, "outside", 0, "ROOT")
        modifier = Token(0, "quickly", 0, "advmod", target)
        self.assertEqual(modifier_graph(Sentence([modifier]))["edges"], [])

if __name__ == "__main__":
    unittest.main()
