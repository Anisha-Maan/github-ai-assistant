import unittest

from app.services.code_graph import build_code_graph


class CodeGraphTests(unittest.TestCase):
    def test_extracts_imports_calls_routes_and_models(self):
        graph = build_code_graph({
            "backend/app/service.py": "def load():\n    return 1\n",
            "backend/app/api.py": "from app.service import load\nclass Item(BaseModel):\n    id: int\n@router.get('/items')\ndef items():\n    return load()\n",
        })
        self.assertTrue(any(edge["kind"] == "imports" and edge["target"] == "backend/app/service.py" for edge in graph["edges"]))
        self.assertTrue(any(edge["kind"] == "calls" and edge["detail"] == "load" for edge in graph["edges"]))
        self.assertEqual(graph["routes"][0]["route"], "/items")
        self.assertEqual(graph["models"][0]["symbol"], "Item")

    def test_resolves_typescript_relative_imports(self):
        graph = build_code_graph({"src/page.tsx": "import { load } from './api';", "src/api.ts": "export function load() {}"})
        self.assertEqual(graph["edges"][0]["target"], "src/api.ts")

    def test_links_frontend_fetch_to_prefixed_route(self):
        graph = build_code_graph({
            "api.py": "router = APIRouter(prefix='/items')\n@router.post('/create')\ndef create():\n    return 1\n",
            "client.ts": "fetch(`${BASE}/items/create`, { method: 'POST' });",
        })
        self.assertTrue(any(edge["kind"] == "http" and edge["target"] == "api.py" for edge in graph["edges"]))
        self.assertEqual(graph["complexity"][0]["symbol"], "create")


if __name__ == "__main__":
    unittest.main()
