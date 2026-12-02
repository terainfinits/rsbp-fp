import tempfile
import unittest
from pathlib import Path

from rdflib import Literal, RDF

from codekg.extract import extract
from codekg.model import KG


class DataSymbols(unittest.TestCase):
    def test_owners_and_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sample.py").write_text(
                "class Board:\n"
                "    size = 2\n"
                "    def setup(this, values, /, *extra, flag=True, **options):\n"
                "        this.matrix = values\n"
                "        values = extra\n"
                "        for i, (j, k) in values:\n"
                "            result = i + j + k\n"
                "    def update(self, obj):\n"
                "        self.matrix += obj.matrix\n"
                "        result = self.matrix\n"
                "    @staticmethod\n"
                "    def foreign(self):\n"
                "        self.unknown = 1\n"
            )
            graph, _ = extract(root)

        def symbol(name):
            key, = graph.subjects(KG.qualified, Literal("sample.Board." + name))
            return key

        for name in ["this", "values", "extra", "flag", "options"]:
            key = symbol("setup." + name)
            self.assertIn((key, RDF.type, KG.Parameter), graph)
            self.assertIn((symbol("setup"), KG.declares, key), graph)
            self.assertEqual(int(graph.value(key, KG.line)), 3)
        for name in ["i", "j", "k", "result"]:
            self.assertIn((symbol("setup." + name), RDF.type, KG.Variable), graph)
        self.assertNotEqual(symbol("setup.result"), symbol("update.result"))
        board, = graph.subjects(RDF.type, KG.Class)
        for name in ["matrix", "size"]:
            self.assertIn((board, KG.declares, symbol(name)), graph)
            self.assertIn((symbol(name), RDF.type, KG.Attribute), graph)
        self.assertEqual(int(graph.value(symbol("matrix"), KG.line)), 4)
        reads = [(int(graph.value(s, KG.line)), int(graph.value(s, KG.column)))
                 for s in graph.subjects(KG.target, symbol("matrix"))]
        self.assertEqual(sorted(reads), [(9, 8), (10, 17)])
        self.assertFalse(list(graph.subjects(KG.name, Literal("unknown"))))
