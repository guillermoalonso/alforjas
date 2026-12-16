from alforjas.domain.chunking import split_text


def test_short_text_stays_whole_and_empty_gives_nothing() -> None:
    assert split_text("Salimos pronto.\n\nHacía frío.") == ["Salimos pronto. Hacía frío."]
    assert split_text("  \n\n ") == []


def test_long_text_is_cut_between_sentences() -> None:
    text = " ".join(f"Frase número {i} del diario." for i in range(40))
    chunks = split_text(text, max_chars=100)
    assert all(len(c) <= 100 and c.endswith(".") for c in chunks)
    assert " ".join(chunks) == text  # no se pierde nada


def test_endless_sentence_is_cut_between_words() -> None:
    chunks = split_text("pedaleando " * 50, max_chars=60)
    assert all(len(c) <= 60 for c in chunks)
    assert " ".join(chunks).split() == ["pedaleando"] * 50
