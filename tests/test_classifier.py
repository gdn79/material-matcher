import unittest

from material_matcher.classifier import classify_ksr_item


class ClassifierTests(unittest.TestCase):
    def test_construction_book_returns_obshchestroy(self) -> None:
        item = {"book": "Продукция кабельная", "group": "Кабели"}
        self.assertEqual(classify_ksr_item(item), "общестрой")

    def test_specialized_book_returns_specifika(self) -> None:
        item = {"book": "Лифты", "group": "Лифты"}
        self.assertEqual(classify_ksr_item(item), "специфика")

    def test_specialized_group_in_prochie_book_returns_specifika(self) -> None:
        item = {"book": "Прочие материалы, изделия, конструкции", "group": "Материалы для буровых и проходческих работ"}
        self.assertEqual(classify_ksr_item(item), "специфика")

    def test_construction_group_in_prochie_book_returns_obshchestroy(self) -> None:
        item = {"book": "Прочие материалы, изделия, конструкции", "group": "Кабели"}
        self.assertEqual(classify_ksr_item(item), "общестрой")

    def test_unknown_book_defaults_to_obshchestroy(self) -> None:
        item = {"book": "Неизвестная книга", "group": "Неизвестная группа"}
        self.assertEqual(classify_ksr_item(item), "общестрой")
