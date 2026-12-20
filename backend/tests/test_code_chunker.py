import unittest

from app.services.code_chunker import chunk_source, is_indexable


class CodeChunkerTests(unittest.TestCase):
    def test_python_symbols_keep_imports_and_lines(self):
        source = "import os\n\nclass Store:\n    def load(self):\n        return os.getcwd()\n"
        chunks = chunk_source("app/store.py", source)
        self.assertEqual([chunk["symbol"] for chunk in chunks], ["Store", "Store.load"])
        self.assertIn("import os", chunks[0]["text"])
        self.assertEqual(chunks[0]["start_line"], 3)

    def test_python_function_chunks_are_separate(self):
        chunks = chunk_source("logic.py", "def one():\n    return 1\n\ndef two():\n    return 2\n")
        self.assertEqual([chunk["symbol"] for chunk in chunks], ["one", "two"])

    def test_index_filter_skips_generated_and_lock_files(self):
        self.assertTrue(is_indexable("src/main.ts"))
        self.assertFalse(is_indexable("node_modules/pkg/index.js"))
        self.assertFalse(is_indexable("package-lock.json"))

    def test_non_python_chunks_include_line_references(self):
        chunks = chunk_source("src/app.ts", "export function start() {\n  return true;\n}\n")
        self.assertEqual(chunks[0]["symbol"], "start")
        self.assertEqual(chunks[0]["start_line"], 1)


if __name__ == "__main__":
    unittest.main()
