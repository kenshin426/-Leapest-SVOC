from main import nlp, analyze_sentence
from analysis.infinitive_semantics import SEMANTICS_VERSION

cases = [
    # 形容詞的用法
    "I have no one to depend on.",
    "She found something to eat.",
    "He has several problems to solve.",
    "There is nothing to worry about.",
    "I need a partner to work with.",

    # 副詞的用法
    "She studied hard to pass the examination.",
    "He worked overtime to finish the project.",
    "I was surprised to hear the news.",
    "She grew up to become a famous scientist.",
    "He returned home only to find the door locked.",

    # 名詞的用法
    "My goal is to become an engineer.",
    "She promised to help her brother.",
    "They agreed to postpone the meeting.",
    "To forgive others is not always easy.",
    "He failed to recognize his mistake.",

    # 意味上の主語
    "I expect him to arrive soon.",
    "She encouraged me to apply for the position.",
    "He was advised to take a rest.",
    "It is necessary for everyone to understand this.",
    "It was generous of her to donate the money.",

    # 空所判定・複雑な構造
    "I have a report to write.",
    "She needs a comfortable chair to sit on.",
    "We are looking for someone to translate this document.",
    "He gave me a book to read.",
    "I bought a new computer to use at school."
]

print("=" * 65)
print("SEMANTICS BENCHMARK 1.3")
print("Version:", SEMANTICS_VERSION)
print("Model:", nlp.meta.get("name"))
print("Cases:", len(cases))
print("=" * 65)

for i, text in enumerate(cases, 1):
    sent = next(nlp(text).sents)
    result = analyze_sentence(sent)

    print(f"\n[{i:02d}] {text}")

    print("Pattern:", result["pattern"])

    items = result.get("infinitiveSemantics", [])

    if not items:
        print("Infinitive: NOT DETECTED")
        continue

    for item in items:
        subject = item.get("semanticSubject", {})

        print("Kind:", item.get("kind"))
        print(
            "Semantic subject:",
            subject.get("text"),
            "(" + str(subject.get("type")) + ")"
        )

        print(
            "Gaps:",
            [
                (g.get("text"), g.get("role"))
                for g in item.get("gaps", [])
            ]
        )

        alternatives = item.get("alternativeReadings", [])

        if alternatives:
            print("Alternative readings:")

            for alt in alternatives:
                print(
                    " ",
                    alt["kind"],
                    alt["semanticSubject"]["text"],
                    [
                        (g["text"], g["role"])
                        for g in alt["gaps"]
                    ]
                )

print("\n" + "=" * 65)
print("BENCHMARK FINISHED")
print("=" * 65)
