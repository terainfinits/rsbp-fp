import json
import re
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from codekg.cli import local_select, rows
from codekg.extract import extract
from codekg.server import viewer_server


class ViewerQuery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        (cls.root / "board.py").write_text(
            "class Board:\n"
            "    def setup(self):\n"
            "        self.matrix = []\n"
            "    def get(self):\n"
            "        return self.matrix\n"
        )
        cls.graph, _ = extract(cls.root)
        cls.server = viewer_server(cls.graph, 0, local_select)
        thread = Thread(target=cls.server.serve_forever)
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"

    def query(self, text):
        request = Request(self.url + "api/query", data=text.encode(),
                          headers={"Content-Type": "application/sparql-query"})
        with urlopen(request) as response:
            return json.load(response)

    def test_matrix(self):
        with urlopen(self.url) as response:
            html = response.read().decode()
        text = re.search(r'<textarea id="query"[^>]*>(.*?)</textarea>', html, re.S)[1]
        result = self.query(text)
        self.assertEqual(result["head"]["vars"], ["kelas", "method", "atribut", "path", "baris"])
        bindings = result["results"]["bindings"]
        cli = rows(self.graph, local_select(text))
        self.assertEqual([{k: v["value"] for k, v in row.items()} for row in bindings],
                         [{k: str(v) for k, v in row.items()} for row in cli])
        self.assertEqual([row["baris"] for row in cli], [5])
        source = (self.root / "board.py").read_text().splitlines()
        for row in bindings:
            self.assertEqual(row["method"]["type"], "uri")
            self.assertEqual(row["baris"]["type"], "literal")
            self.assertIn("self.matrix", source[int(row["baris"]["value"]) - 1])

    def test_empty_and_errors(self):
        result = self.query('SELECT ?x WHERE { ?x kg:name "absent" }')
        self.assertEqual(result["head"]["vars"], ["x"])
        self.assertEqual(result["results"]["bindings"], [])
        for query in ["SELECT ?", "ASK {}", "SELECT * FROM <urn:x> WHERE {}",
                      "SELECT * WHERE { FILTER EXISTS { SERVICE <urn:x> { ?s ?p ?o } } }"]:
            with self.subTest(query=query), self.assertRaises(HTTPError) as error:
                self.query(query)
            self.assertEqual(error.exception.code, 400)
            self.assertTrue(json.load(error.exception)["error"])
