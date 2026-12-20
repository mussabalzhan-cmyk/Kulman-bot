"""Тесты ИИ-модуля: выбор провайдера и запросы к бесплатному OpenAI-совместимому API (без сети)."""
import asyncio
import json
import os
import sys
import unittest

os.environ["DB_PATH"] = ":memory:"
os.environ.setdefault("BOT_TOKEN", "123456:TEST")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402

from bot import ai  # noqa: E402

AI_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "AI_ENABLED", "AI_PROVIDER", "AI_MODEL",
           "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")


class AITest(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in AI_VARS}
        ai._working_model.clear()
        self.requests = []

    def tearDown(self):
        for k in AI_VARS:
            os.environ.pop(k, None)
        for k, v in self.saved.items():
            if v is not None:
                os.environ[k] = v
        ai._http = None
        ai._working_model.clear()

    def serve(self, handler):
        def wrapped(request):
            self.requests.append(request)
            return handler(request)
        ai._http = httpx.AsyncClient(transport=httpx.MockTransport(wrapped))

    def ask(self):
        return asyncio.run(ai._ask("система", [{"role": "user", "content": "привет"}]))

    def test_provider_selection(self):
        self.assertIsNone(ai.provider())
        self.assertFalse(ai.ai_configured())
        os.environ["ANTHROPIC_API_KEY"] = "sk-test"
        self.assertEqual(ai.provider(), "anthropic")
        os.environ["GEMINI_API_KEY"] = "g-test"
        self.assertEqual(ai.provider(), "gemini")  # бесплатный ключ важнее платного
        self.assertTrue(ai.ai_configured())
        os.environ["AI_PROVIDER"] = "anthropic"
        self.assertEqual(ai.provider(), "anthropic")
        os.environ["GEMINI_API_KEY"] = "   "
        os.environ.pop("AI_PROVIDER")
        os.environ.pop("ANTHROPIC_API_KEY")
        self.assertIsNone(ai.provider())  # пустой ключ не считается

    def test_gemini_request_and_answer(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        self.serve(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": " Разбор готов "}}]}))
        self.assertEqual(self.ask(), "Разбор готов")
        req = self.requests[0]
        self.assertIn("generativelanguage.googleapis.com", str(req.url))
        self.assertEqual(req.headers["authorization"], "Bearer g-test")
        body = json.loads(req.content)
        self.assertEqual(body["messages"][0], {"role": "system", "content": "система"})
        self.assertEqual(body["messages"][1]["role"], "user")

    def test_falls_back_to_next_model_and_remembers(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        first = ai.OPENAI_COMPATIBLE["gemini"][2][0]

        def handler(req):
            if json.loads(req.content)["model"] == first:
                return httpx.Response(404, json={"error": {"message": "model not found"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "ок"}}]})
        self.serve(handler)
        self.assertEqual(self.ask(), "ок")
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.ask(), "ок")
        self.assertEqual(len(self.requests), 3)  # второй раз сразу рабочая модель

    def test_errors_are_readable(self):
        os.environ["GEMINI_API_KEY"] = "bad"
        self.serve(lambda req: httpx.Response(400, json={"error": {"message": "API key not valid"}}))
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("Ключ", str(e.exception))
        self.assertEqual(len(self.requests), 1)  # с плохим ключом другие модели не перебираем

        self.serve(lambda req: httpx.Response(429, json={"error": {"message": "quota"}}))
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("лимит", str(e.exception))

        self.serve(lambda req: httpx.Response(200, json={"choices": []}))
        with self.assertRaises(ai.AIError):
            self.ask()

        def boom(req):
            raise httpx.ConnectError("нет сети")
        self.serve(boom)
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("связи", str(e.exception))

    def test_custom_model(self):
        os.environ["GROQ_API_KEY"] = "q"
        os.environ["AI_MODEL"] = "my-model"
        self.serve(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "да"}}]}))
        self.assertEqual(self.ask(), "да")
        self.assertIn("api.groq.com", str(self.requests[0].url))
        self.assertEqual(json.loads(self.requests[0].content)["model"], "my-model")


if __name__ == "__main__":
    unittest.main()
