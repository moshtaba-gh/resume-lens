"""is_english: stopword ratio over Latin text, with a short-text and script guard."""

from __future__ import annotations

from resume_lens.read.language import is_english

ENGLISH = (
    "I have worked as a nurse on a busy ward for six years, caring for patients and training "
    "new staff. My role includes managing shifts and working with doctors to plan the care of "
    "each person in the unit."
)

FRENCH = (
    "Je travaille comme infirmière dans un grand hôpital depuis six ans. Mon équipe s'occupe "
    "des patients et je forme les nouveaux collègues. Nous préparons les traitements avec les "
    "médecins chaque matin, puis nous suivons leur évolution pendant la journée."
)

SPANISH = (
    "Trabajo como enfermera en un hospital grande desde hace seis años. Mi equipo cuida a los "
    "pacientes y yo formo a los compañeros nuevos. Preparamos los tratamientos con los médicos "
    "cada mañana y después seguimos la evolución de cada persona durante el día."
)

GERMAN = (
    "Ich arbeite seit sechs Jahren als Krankenschwester in einem großen Krankenhaus. Mein Team "
    "kümmert sich um die Patienten, und ich bilde neue Kollegen aus. Wir bereiten jeden Morgen "
    "die Behandlungen mit den Ärzten vor und beobachten danach den Verlauf während des Tages."
)


def test_english_paragraph_is_english() -> None:
    assert is_english(ENGLISH) is True


def test_french_spanish_german_are_not_english() -> None:
    assert is_english(FRENCH) is False
    assert is_english(SPANISH) is False
    assert is_english(GERMAN) is False


def test_cyrillic_and_chinese_are_not_english() -> None:
    russian = "Я работаю медсестрой в большой больнице уже шесть лет и учу новых сотрудников."
    chinese = "我在一家大医院当护士已经六年了，我还负责培训新来的同事和管理日常的护理工作。"
    assert is_english(russian) is False
    assert is_english(chinese) is False


def test_nineteen_latin_tokens_are_english() -> None:
    # Fewer than min_tokens (20) tokens: too few to judge, so treated as English.
    assert is_english(" ".join(["zebra"] * 19)) is True
    assert is_english("bonjour le monde ceci est un petit test sans fin") is True


def test_empty_string_is_english() -> None:
    assert is_english("") is True
