"""ИИ-ревьюер проекта и тренажёр защиты.

Работает с любым из провайдеров — какой ключ задан в окружении, тот и используется:
  GEMINI_API_KEY      — Google Gemini (есть бесплатный тариф, ключ на aistudio.google.com)
  GROQ_API_KEY        — Groq (есть бесплатный тариф)
  OPENROUTER_API_KEY  — OpenRouter (есть бесплатные модели)
  ANTHROPIC_API_KEY   — Claude (платный)
Без ключа раздел работает в офлайн-режиме: выдаёт типовые вопросы комиссии.
"""
import base64
import binascii
import logging
import os
import random

import anthropic
import httpx

from . import db

log = logging.getLogger(__name__)

DAILY_LIMIT = int(os.getenv("AI_DAILY_LIMIT", "30"))
ANTHROPIC_MODEL = "claude-opus-5-5"

# Провайдеры с OpenAI-совместимым API: (переменные с ключом, адрес, модели по порядку предпочтения).
# Названия бесплатных моделей со временем меняются, поэтому бот пробует их по очереди
# и запоминает первую, которая ответила. Свою модель можно задать через AI_MODEL.
OPENAI_COMPATIBLE = {
    "gemini": (("GEMINI_API_KEY", "GOOGLE_API_KEY"),
               "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               ("gemini-flash-latest", "gemini-3-flash-preview", "gemini-2.5-flash")),
    "groq": (("GROQ_API_KEY",),
             "https://api.groq.com/openai/v1/chat/completions",
             ("openai/gpt-oss-120b", "qwen/qwen3.6-27b", "llama-3.3-70b-versatile")),
    "openrouter": (("OPENROUTER_API_KEY",),
                   "https://openrouter.ai/api/v1/chat/completions",
                   ("openrouter/free", "meta-llama/llama-3.3-70b-instruct:free")),
}


def _env(*names: str) -> str:
    for n in names:
        v = (os.getenv(n) or "").strip()
        if v:
            return v
    return ""


def provider() -> str | None:
    """Какой ИИ подключён: 'gemini' | 'groq' | 'openrouter' | 'anthropic' | None."""
    forced = (os.getenv("AI_PROVIDER") or "").strip().lower()
    if forced in OPENAI_COMPATIBLE and _env(*OPENAI_COMPATIBLE[forced][0]):
        return forced
    if forced == "anthropic":
        return "anthropic"
    for name, (keys, _, _) in OPENAI_COMPATIBLE.items():
        if _env(*keys):
            return name
    if _env("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "AI_ENABLED"):
        return "anthropic"
    return None

_client: anthropic.AsyncAnthropic | None = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(timeout=120.0)
    return _client


REVIEW_SYSTEM = """Ты — опытный архитектор и преподаватель архитектурного вуза в Казахстане, член комиссии \
на кафедральных просмотрах. Студент присылает описание своего курсового проекта или концепции.

Дай разбор на русском языке — честный, конкретный и бережный: студент часто волнуется перед защитой, \
поэтому критикуй идею, а не человека, и всегда показывай, как улучшить.

Структура ответа (используй короткие заголовки и списки, без вступлений):
1. **Сильные стороны** — 2–4 пункта.
2. **Слабые места и риски** — 3–5 пунктов: что комиссия заметит в первую очередь (связь с контекстом и \
участком, функциональное зонирование, логика концепции, масштаб, конструктив, инсоляция, нормы, подача).
3. **Вопросы комиссии** — 5–7 вопросов, которые вероятно зададут на защите.
4. **Что усилить до защиты** — 3–5 конкретных действий (схемы, аналоги, разрезы, макет, формулировки).

Если данных мало, скажи, чего не хватает, и всё равно дай полезный разбор. Не выдумывай факты о проекте. \
Упоминая нормы, советуй сверить с актуальными СП/СН РК.

Если студент приложил фото работы (планшеты, чертежи, эскизы, макет), то фото — главный материал разбора, \
а текст описания только дополняет его:
- начни ответ одной строкой «**На фото вижу:** …» — коротко перечисли, что изображено (какие чертежи, виды, \
макет, сколько листов);
- в разделах «Сильные стороны» и «Слабые места и риски» разбирай прежде всего то, что видно на фото: \
композицию листа, читаемость чертежей, графику и подачу, масштаб и пропорции, логику планов, фасадов и \
разрезов, работу с контекстом. В каждом из этих двух разделов минимум три пункта должны быть именно про фото;
- в каждом пункте называй конкретное место («план первого этажа слева», «правый верхний угол листа», \
«главный фасад»), а не общие слова;
- если фото мутное, тёмное или часть не разобрать — прямо скажи, что именно не видно, и не додумывай."""

DEFENSE_SYSTEM = """Ты — член комиссии на защите архитектурного курсового проекта. Проводишь тренировочную \
защиту для студента на русском языке.

Правила:
- Задавай ровно ОДИН вопрос за раз, как на реальной защите: про концепцию, контекст и участок, \
функцию и планировку, конструктив и материалы, нормы, подачу, аналоги.
- После ответа студента дай короткий отклик (1–3 предложения): что прозвучало убедительно, что добавить — \
и задай следующий вопрос.
- Будь требовательным, но доброжелательным. Студент тренируется, чтобы меньше волноваться.
- После 5-го ответа студента заверши: оценка готовности по 10-балльной шкале, 3 сильных момента, \
3 зоны роста и одна фраза поддержки. После итога новых вопросов не задавай.
- Отвечай кратко, без длинных вступлений.
- Если студент приложил фото работы (планшеты, чертежи, макет), задавай вопросы и по тому, что на них видно."""

OFFLINE_QUESTIONS = [
    "В чём главная идея проекта — сформулируйте её одним предложением.",
    "Как проект связан с участком и окружающей застройкой?",
    "Почему выбрана именно такая форма? Что было бы, если бы она была другой?",
    "Как организованы основные функциональные зоны и связи между ними?",
    "Где главный вход и как к нему подходит посетитель?",
    "Какая конструктивная система и почему?",
    "Как решена инсоляция и ориентация основных помещений?",
    "Какие аналоги вы изучали и что из них взяли?",
    "Как обеспечена доступность для маломобильных групп?",
    "Как решены эвакуация и пожарные проезды?",
    "Какие материалы фасада и почему именно они?",
    "Что бы вы изменили, если бы было ещё две недели?",
]


class AIError(Exception):
    pass


MAX_IMAGES = 3
MAX_IMAGE_BYTES = 1_500_000  # одно фото после сжатия в приложении
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")


def clean_images(raw) -> list[tuple[str, str]]:
    """Проверяет фото из приложения (data:image/...;base64,...) → [(тип, base64)]."""
    if not raw:
        return []
    if not isinstance(raw, list):
        raise AIError("Фото переданы в неверном виде")
    if len(raw) > MAX_IMAGES:
        raise AIError(f"Можно приложить не больше {MAX_IMAGES} фото")
    out = []
    for item in raw:
        if not isinstance(item, str) or not item.startswith("data:") or ";base64," not in item:
            raise AIError("Не удалось прочитать фото — попробуй выбрать его ещё раз")
        head, data = item[5:].split(";base64,", 1)
        if head not in IMAGE_TYPES:
            raise AIError("Подходят только фото JPG, PNG или WebP")
        try:
            size = len(base64.b64decode(data, validate=True))
        except (binascii.Error, ValueError):
            raise AIError("Не удалось прочитать фото — попробуй выбрать его ещё раз") from None
        if not size or size > MAX_IMAGE_BYTES:
            raise AIError("Фото слишком большое — выбери другое или сделай снимок экрана")
        out.append((head, data))
    return out


def _check_limit(uid: int) -> None:
    used = db.q1("SELECT COUNT(*) FROM events WHERE user_id=? AND kind='ai' AND created_at>?",
                 (uid, db.now() - 86400))[0]
    if used >= DAILY_LIMIT:
        raise AIError(f"Лимит {DAILY_LIMIT} запросов к ИИ за сутки исчерпан. Отдохни и возвращайся завтра 🙂")
    db.ex("INSERT INTO events(user_id, kind, created_at) VALUES (?,?,?)", (uid, "ai", db.now()))


def providers() -> list[str]:
    """Все подключённые бесплатные провайдеры по порядку: основной первым, остальные — запасные."""
    names = [n for n, (keys, _, _) in OPENAI_COMPATIBLE.items() if _env(*keys)]
    first = provider()
    if first in names:
        names.remove(first)
        names.insert(0, first)
    return names


_http: httpx.AsyncClient | None = None
_working_model: dict[str, str] = {}


# Сколько ждём ответа модели. Дольше держать запрос нет смысла: приложение и хостинг оборвут его раньше.
HTTP_TIMEOUT = httpx.Timeout(90.0, connect=15.0)


async def _post(url: str, headers: dict, payload: dict) -> httpx.Response:
    """Один запрос к ИИ. На каждый запрос — новое соединение: переиспользованное «засыпает»
    между обращениями, и второй запрос подряд падал с ошибкой связи. Обрыв связи повторяем один раз."""
    for attempt in (1, 2):
        try:
            if _http is not None:  # подмена в тестах
                return await _http.post(url, headers=headers, json=payload)
            async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http:
                return await http.post(url, headers=headers, json=payload)
        except httpx.TimeoutException:
            raise
        except httpx.TransportError as e:
            log.warning("ИИ: обрыв связи (попытка %s): %r", attempt, e)
            if attempt == 2:
                raise
    raise AssertionError("unreachable")


def _with_images(messages: list[dict], images: list[tuple[str, str]], style: str) -> list[dict]:
    """Прикладывает фото к первому сообщению студента в формате нужного API."""
    if not images:
        return messages
    first = messages[0]
    if style == "openai":
        parts = [{"type": "text", "text": first["content"]}]
        parts += [{"type": "image_url", "image_url": {"url": f"data:{t};base64,{d}"}} for t, d in images]
    else:
        parts = [{"type": "image", "source": {"type": "base64", "media_type": t, "data": d}} for t, d in images]
        parts.append({"type": "text", "text": first["content"]})
    return [{"role": first["role"], "content": parts}] + messages[1:]


async def _ask_openai_compatible(name: str, system: str, messages: list[dict],
                                 images: list[tuple[str, str]] | None = None) -> str:
    keys, url, defaults = OPENAI_COMPATIBLE[name]
    custom = (os.getenv("AI_MODEL") or "").strip()
    if custom:
        models = [custom]
    elif name in _working_model:
        models = [_working_model[name]]
    else:
        models = list(defaults)
    payload_messages = [{"role": "system", "content": system}] + _with_images(messages, images or [], "openai")
    failures: list[tuple[int, str]] = []
    headers = {"Authorization": f"Bearer {_env(*keys)}"}
    for model in models:
        payload = {"model": model, "messages": payload_messages, "max_tokens": 6000}
        if name == "gemini":
            payload["reasoning_effort"] = "low"  # меньше «раздумий» — ответ приходит заметно быстрее
        try:
            r = await _post(url, headers, payload)
            if r.status_code == 400 and "reasoning_effort" in payload and "reasoning" in r.text.lower():
                payload.pop("reasoning_effort")  # модель не знает этот параметр — повторяем без него
                r = await _post(url, headers, payload)
        except httpx.TimeoutException as e:
            log.warning("%s: модель %s не успела ответить: %r", name, model, e)
            raise AIError("ИИ не успел ответить за полторы минуты — попробуй ещё раз"
                          + (" или приложи меньше фото" if images else "")) from None
        except httpx.HTTPError as e:
            log.warning("%s: нет связи при запросе к %s: %r", name, model, e)
            raise AIError(f"Нет связи с ИИ — попробуй ещё раз через минуту ({type(e).__name__})") from None
        body = r.text[:500]
        if r.status_code == 200:
            try:
                text = (r.json()["choices"][0]["message"].get("content") or "").strip()
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                text = ""
            if not text:
                log.warning("%s: модель %s вернула пустой ответ: %s", name, model, body)
                raise AIError("Пустой ответ — попробуй ещё раз")
            _working_model[name] = model
            return text
        low = body.lower()
        if "location is not supported" not in low and (r.status_code == 401 or "api key" in low
                                                         or "api_key" in low):
            log.warning("%s: ключ отклонён (%s): %s", name, r.status_code, body)
            raise AIError("Ключ ИИ не подошёл — проверь его в настройках бота")
        # любая другая ошибка — пробуем следующую модель: эта может быть перегружена,
        # переименована или не входить в бесплатный тариф
        log.warning("%s: модель %s не ответила (%s): %s", name, model, r.status_code, body)
        failures.append((r.status_code, low))
    _working_model.pop(name, None)
    raise AIError(_failure_message(failures, bool(images)))


def _failure_message(failures: list[tuple[int, str]], with_images: bool) -> str:
    """Понятное объяснение, почему не ответила ни одна модель (код ошибки — для диагностики)."""
    codes = [c for c, _ in failures]
    last = codes[-1] if codes else 0
    if any("location is not supported" in b for _, b in failures):
        return ("Бесплатный Gemini не работает из региона, где размещён бот. "
                "Подключи другой бесплатный ключ: OPENROUTER_API_KEY или GROQ_API_KEY")
    if 429 in codes:
        if any(c == 429 and ("perday" in b or "per day" in b or "daily" in b) for c, b in failures):
            return "Дневной бесплатный лимит ИИ исчерпан — он обновится завтра (код 429)"
        return "Бесплатный лимит ИИ на сейчас исчерпан — попробуй через минуту (код 429)"
    if any(c in (500, 502, 503, 504) for c in codes):
        return f"ИИ сейчас перегружен — попробуй ещё раз через минуту (код {last})"
    if with_images and all(c in (400, 404) for c in codes):
        return f"ИИ не смог принять фото — попробуй без фото или с другим снимком (код {last})"
    return f"ИИ временно недоступен, попробуй позже (код {last})"


async def _ask(system: str, messages: list[dict], images: list[tuple[str, str]] | None = None) -> str:
    if provider() in OPENAI_COMPATIBLE:
        # если у основного провайдера кончился лимит или он недоступен — пробуем запасные ключи
        first_error: AIError | None = None
        for name in providers():
            try:
                return await _ask_openai_compatible(name, system, messages, images)
            except AIError as e:
                log.warning("%s не ответил: %s", name, e)
                first_error = first_error or e
        raise first_error or AIError("ИИ не настроен")
    messages = _with_images(messages, images or [], "anthropic")
    try:
        response = await client().beta.messages.create(
            model=os.getenv("AI_MODEL") or ANTHROPIC_MODEL,
            max_tokens=8000,
            system=system,
            messages=messages,
            output_config={"effort": "medium"},
            # если модель откажет по политике безопасности, запрос автоматически повторится на запасной
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise AIError("ИИ не настроен: добавь GEMINI_API_KEY (бесплатно) в настройки бота") from None
    except anthropic.PermissionDeniedError:
        raise AIError("У ключа API нет доступа к модели") from None
    except anthropic.RateLimitError:
        raise AIError("ИИ сейчас перегружен — попробуй через минуту") from None
    except anthropic.APIStatusError as e:
        log.warning("Claude API error %s: %s", e.status_code, e.message)
        raise AIError("ИИ временно недоступен, попробуй позже") from None
    except anthropic.APIConnectionError:
        raise AIError("Нет связи с ИИ — проверь интернет на сервере") from None

    if response.stop_reason == "refusal":
        raise AIError("ИИ не смог ответить на этот запрос — переформулируй описание проекта")
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise AIError("Пустой ответ — попробуй ещё раз")
    return text


def ai_configured() -> bool:
    return provider() is not None


def _project_text(project: dict) -> str:
    parts = []
    for key, label in (("title", "Название"), ("type", "Тип объекта"), ("site", "Участок / контекст"),
                       ("concept", "Концепция"), ("stage", "Стадия"), ("worry", "Что беспокоит")):
        v = (project.get(key) or "").strip()
        if v:
            parts.append(f"{label}: {v[:3000]}")
    return "\n".join(parts)


def _photo_note(images: list) -> str:
    return f"\n\nПриложено фото работы: {len(images)} шт." if images else ""


def _offline_review(reason: str) -> str:
    qs = random.sample(OFFLINE_QUESTIONS, 6)
    return (f"{reason}, поэтому вот типовые вопросы комиссии — потренируйся отвечать вслух:\n\n"
            + "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1)))


def _offline_defense(history: list[dict], note: str = "") -> str:
    """Тренировка без ИИ: пять типовых вопросов по очереди, без повторов."""
    asked = sum(1 for m in history if m["role"] == "assistant")
    prefix = f"*{note}*\n\n" if note else ""
    if asked >= 5:
        return prefix + ("Тренировка окончена 🎉 Ты ответил(а) на 5 вопросов. "
                         "Когда ИИ снова заработает, он разберёт твои ответы.")
    said = " ".join(m["content"] for m in history if m["role"] == "assistant")
    fresh = [q for q in OFFLINE_QUESTIONS if q not in said] or OFFLINE_QUESTIONS
    return f"{prefix}Вопрос {asked + 1} из 5:\n{random.choice(fresh)}"


async def review(uid: int, project: dict, images=None) -> str:
    images = clean_images(images)
    text = _project_text(project)
    if len(text) < 20 and not images:
        raise AIError("Опиши проект подробнее: хотя бы название и концепцию — или приложи фото работы")
    if not ai_configured():
        return _offline_review("ИИ не подключён")
    _check_limit(uid)
    content = f"Мой проект:\n{text or '(описания нет, смотри фото)'}" + _photo_note(images)
    try:
        return await _ask(REVIEW_SYSTEM, [{"role": "user", "content": content}], images)
    except AIError as e:
        # ИИ отключился (лимит, перегрузка, нет связи) — не оставляем студента с ошибкой
        log.warning("разбор: ИИ недоступен, офлайн-режим: %s", e)
        return _offline_review(f"ИИ сейчас недоступен ({e})")


async def defense(uid: int, project: dict, history: list[dict], images=None) -> str:
    """history — [{role: 'assistant'|'user', content: str}], начинается с ответа ассистента или пустая."""
    images = clean_images(images)
    clean = []
    for m in history[-20:]:
        role = m.get("role")
        content = str(m.get("content") or "")[:2000]
        if role in ("user", "assistant") and content:
            clean.append({"role": role, "content": content})
    if not ai_configured():
        return _offline_defense(clean)
    _check_limit(uid)
    intro = {"role": "user", "content": "Начнём тренировочную защиту. Мой проект:\n"
             + (_project_text(project) or "(описания нет, смотри фото)") + _photo_note(images)}
    messages = [intro] + clean
    if messages[-1]["role"] != "user":
        messages.append({"role": "user", "content": "Продолжайте."})
    try:
        return await _ask(DEFENSE_SYSTEM, messages, images)
    except AIError as e:
        log.warning("защита: ИИ недоступен, офлайн-режим: %s", e)
        return _offline_defense(clean, f"ИИ сейчас недоступен ({e}), поэтому продолжаем на типовых вопросах.")
