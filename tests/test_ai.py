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

from bot import ai, db  # noqa: E402

AI_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "AI_ENABLED", "AI_PROVIDER", "AI_MODEL",
           "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")


class AITest(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in AI_VARS}
        ai._working_model.clear()
        self.requests = []
        for uid in (71, 72, 73):
            db.ensure_user(uid, uid, "Тест")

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
        self.assertEqual(len(self.requests), 1 + 3)  # лимит на одной модели — пробуем остальные

        self.serve(lambda req: httpx.Response(503, json={"error": {"message": "The model is overloaded"}}))
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("перегружен", str(e.exception))
        self.assertIn("503", str(e.exception))

        self.serve(lambda req: httpx.Response(400, json={"error": {
            "message": "User location is not supported for the API use.", "status": "FAILED_PRECONDITION"}}))
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("региона", str(e.exception))

        self.serve(lambda req: httpx.Response(400, json={"error": {"message": "bad request"}}))
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("код 400", str(e.exception))

        self.serve(lambda req: httpx.Response(200, json={"choices": []}))
        with self.assertRaises(ai.AIError):
            self.ask()

        def boom(req):
            raise httpx.ConnectError("нет сети")
        self.serve(boom)
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("связи", str(e.exception))

    def test_overloaded_model_falls_back(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        first = ai.OPENAI_COMPATIBLE["gemini"][2][0]

        def handler(req):
            if json.loads(req.content)["model"] == first:
                return httpx.Response(503, json={"error": {"message": "overloaded"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "ок"}}]})
        self.serve(handler)
        self.assertEqual(self.ask(), "ок")

    def test_connection_drop_is_retried(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        calls = []

        def handler(req):
            calls.append(1)
            if len(calls) == 1:
                raise httpx.RemoteProtocolError("Server disconnected")
            return httpx.Response(200, json={"choices": [{"message": {"content": "ок"}}]})
        self.serve(handler)
        self.assertEqual(self.ask(), "ок")
        self.assertEqual(len(calls), 2)

    def test_timeout_message(self):
        os.environ["GEMINI_API_KEY"] = "g-test"

        def slow(req):
            raise httpx.ReadTimeout("slow")
        self.serve(slow)
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("не успел", str(e.exception))
        self.assertEqual(len(self.requests), 1)  # после таймаута не ждём ещё три раза

    def test_gemini_fast_mode_with_fallback(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        bodies = []

        def handler(req):
            body = json.loads(req.content)
            bodies.append(body)
            if "reasoning_effort" in body:
                return httpx.Response(400, json={"error": {"message": "Unknown parameter: reasoning_effort"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "ок"}}]})
        self.serve(handler)
        self.assertEqual(self.ask(), "ок")
        self.assertEqual(bodies[0]["reasoning_effort"], "low")
        self.assertNotIn("reasoning_effort", bodies[1])
        self.assertEqual(bodies[0]["model"], bodies[1]["model"])

    def test_backup_provider_when_limit_is_reached(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        os.environ["GROQ_API_KEY"] = "q-test"
        self.assertEqual(ai.providers(), ["gemini", "groq"])

        def handler(req):
            if "googleapis" in str(req.url):
                return httpx.Response(429, json={"error": {"message": "Quota exceeded: PerDay FreeTier"}})
            self.assertEqual(req.headers["authorization"], "Bearer q-test")
            return httpx.Response(200, json={"choices": [{"message": {"content": "ответ запасного"}}]})
        self.serve(handler)
        self.assertEqual(self.ask(), "ответ запасного")

        # запасного ключа нет — понятное сообщение про дневной лимит
        os.environ.pop("GROQ_API_KEY")
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("Дневной", str(e.exception))

    def test_offline_fallback_when_ai_is_down(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        self.serve(lambda req: httpx.Response(429, json={"error": {"message": "quota"}}))
        text = asyncio.run(ai.review(71, {"title": "Библиотека у парка", "concept": "Дом-книга"}))
        self.assertIn("ИИ сейчас недоступен", text)
        self.assertIn("лимит", text)
        self.assertIn("6. ", text)  # шесть типовых вопросов

        first = asyncio.run(ai.defense(72, {"title": "Библиотека"}, []))
        self.assertIn("Вопрос 1 из 5", first)
        self.assertIn("продолжаем на типовых вопросах", first)
        history = []
        for n in range(1, 6):  # вопросы не повторяются
            q = asyncio.run(ai.defense(72, {"title": "Библиотека"}, history))
            self.assertIn(f"Вопрос {n} из 5", q)
            self.assertFalse(any(q.splitlines()[-1] in h["content"] for h in history))
            history += [{"role": "assistant", "content": q}, {"role": "user", "content": "ответ"}]
        self.assertIn("Тренировка окончена", asyncio.run(ai.defense(72, {"title": "Библиотека"}, history)))

        # ошибки самого запроса по-прежнему видны студенту
        with self.assertRaises(ai.AIError):
            asyncio.run(ai.review(71, {}))

    def test_custom_model(self):
        os.environ["GROQ_API_KEY"] = "q"
        os.environ["AI_MODEL"] = "my-model"
        self.serve(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "да"}}]}))
        self.assertEqual(self.ask(), "да")
        self.assertIn("api.groq.com", str(self.requests[0].url))
        self.assertEqual(json.loads(self.requests[0].content)["model"], "my-model")

    # ---------- фото работы ----------
    PHOTO = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="

    def test_images_validation(self):
        self.assertEqual(ai.clean_images(None), [])
        self.assertEqual(ai.clean_images([self.PHOTO]), [("image/jpeg", "/9j/4AAQSkZJRg==")])
        for bad in ("фото", [self.PHOTO] * 4, ["http://example.com/a.jpg"], ["data:image/gif;base64,AAAA"],
                    ["data:image/jpeg;base64,не-base64!"], ["data:image/jpeg;base64,"], [42]):
            with self.assertRaises(ai.AIError, msg=repr(bad)[:60]):
                ai.clean_images(bad)
        big = "data:image/jpeg;base64," + "A" * (4 * (ai.MAX_IMAGE_BYTES // 3 + 10))
        with self.assertRaises(ai.AIError):
            ai.clean_images([big])

    def test_review_sends_photo_to_gemini(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        self.serve(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "вижу планшет"}}]}))
        # с фото описание необязательно
        text = asyncio.run(ai.review(71, {}, [self.PHOTO]))
        self.assertEqual(text, "вижу планшет")
        user_msg = json.loads(self.requests[0].content)["messages"][1]
        self.assertEqual(user_msg["content"][0]["type"], "text")
        self.assertIn("фото", user_msg["content"][0]["text"])
        self.assertEqual(user_msg["content"][1], {"type": "image_url", "image_url": {"url": self.PHOTO}})
        # без фото и без описания — понятная ошибка, запрос не уходит
        with self.assertRaises(ai.AIError):
            asyncio.run(ai.review(71, {}))
        self.assertEqual(len(self.requests), 1)

    def test_defense_keeps_photo_in_first_message(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        self.serve(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "вопрос"}}]}))
        history = [{"role": "assistant", "content": "Вопрос 1"}, {"role": "user", "content": "Ответ"}]
        asyncio.run(ai.defense(72, {"title": "Библиотека"}, history, [self.PHOTO]))
        msgs = json.loads(self.requests[0].content)["messages"]
        self.assertEqual(msgs[1]["content"][1]["type"], "image_url")
        self.assertEqual(msgs[2], {"role": "assistant", "content": "Вопрос 1"})
        self.assertEqual(msgs[3], {"role": "user", "content": "Ответ"})

    def test_photo_rejected_by_model(self):
        os.environ["GROQ_API_KEY"] = "q"
        self.serve(lambda req: httpx.Response(400, json={"error": {"message": "image input not supported"}}))
        # ИИ не принял фото — вместо ошибки студент получает офлайн-вопросы с объяснением
        text = asyncio.run(ai.review(73, {"title": "Библиотека у парка", "concept": "Дом-книга"}, [self.PHOTO]))
        self.assertIn("не смог принять фото", text)
        self.assertIn("типовые вопросы", text)

    def test_anthropic_image_format(self):
        out = ai._with_images([{"role": "user", "content": "проект"}], [("image/png", "QUJD")], "anthropic")
        self.assertEqual(out[0]["content"][0],
                         {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}})
        self.assertEqual(out[0]["content"][1], {"type": "text", "text": "проект"})


if __name__ == "__main__":
    unittest.main()
