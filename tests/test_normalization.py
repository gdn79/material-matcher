import unittest

from material_matcher.normalization import STOP_WORDS, normalize_text, tokenize


class NormalizationTests(unittest.TestCase):
    def test_normalize_text_lowercase(self) -> None:
        self.assertEqual(normalize_text("Кабель ВВГ"), "кабель ввг")

    def test_normalize_text_strip(self) -> None:
        self.assertEqual(normalize_text("  Кабель  "), "кабель")

    def test_normalize_text_yo(self) -> None:
        self.assertEqual(normalize_text("шпаклёвка"), "шпаклевка")

    def test_normalize_text_comma_to_dot(self) -> None:
        self.assertEqual(normalize_text("2,5"), "2.5")

    def test_normalize_text_dimension_x(self) -> None:
        self.assertEqual(normalize_text("3x2,5"), "3x2.5")

    def test_normalize_text_dimension_russian_x(self) -> None:
        self.assertEqual(normalize_text("3х2,5"), "3x2.5")

    def test_normalize_text_remove_quotes(self) -> None:
        self.assertEqual(normalize_text('Кабель "ВВГ"'), "кабель ввг")

    def test_normalize_text_parentheses_to_spaces(self) -> None:
        result = normalize_text("Кабель(ВВГ)")
        self.assertNotIn("(", result)
        self.assertNotIn(")", result)

    def test_normalize_text_mm_attached(self) -> None:
        self.assertEqual(normalize_text("12 мм"), "12мм")
        self.assertEqual(normalize_text("12.5 мм"), "12.5мм")

    def test_normalize_text_multi_spaces(self) -> None:
        self.assertEqual(normalize_text("кабель   ввг   нг"), "кабель ввг нг")

    def test_tokenize_basic(self) -> None:
        tokens = tokenize("кабель ввг нг 3х2.5")
        self.assertIn("кабель", tokens)
        self.assertIn("ввг", tokens)

    def test_tokenize_removes_short_tokens(self) -> None:
        tokens = tokenize("а б ввг")
        self.assertNotIn("а", tokens)
        self.assertNotIn("б", tokens)
        self.assertIn("ввг", tokens)

    def test_tokenize_removes_stop_words(self) -> None:
        for word in list(STOP_WORDS)[:3]:
            tokens = tokenize(f"кабель {word} ввг")
            self.assertNotIn(word, tokens)

    def test_tokenize_synonyms_cable(self) -> None:
        tokens = tokenize("провода силовой")
        self.assertIn("кабель", tokens)

    def test_tokenize_synonyms_drywall(self) -> None:
        tokens = tokenize("гипсокартон влагостойкий")
        self.assertIn("гкл", tokens)

    def test_tokenize_synonyms_cement(self) -> None:
        tokens = tokenize("цементный раствор")
        self.assertIn("цемент", tokens)

    def test_tokenize_split_by_pipe(self) -> None:
        tokens = tokenize("кабель|ввг")
        self.assertIn("кабель", tokens)
        self.assertIn("ввг", tokens)

    def test_tokenize_deduplicates_not_guaranteed(self) -> None:
        tokens = tokenize("кабель кабель ввг")
        self.assertEqual(tokens, ("кабель", "кабель", "ввг"))

    def test_normalize_text_preserves_numbers(self) -> None:
        result = normalize_text("Провод ПВС 2х1.5")
        self.assertIn("2x1.5", result)

    def test_normalize_text_cm(self) -> None:
        result = normalize_text("100 см")
        self.assertIn("100см", result)


if __name__ == "__main__":
    unittest.main()
