"""Any server with the OpenAI chat-completions format: OpenAI, OpenRouter, Ollama, LM Studio..."""
import json
import urllib.error
import urllib.parse
import urllib.request

from .. import tools
from .base import MAX_STEPS, AssistantError, Reply, system_prompt, tool_output


class OpenAICompatible:
    def __init__(self, url, model, key, voice):
        self.url, self.model, self.key = url.rstrip("/"), model.strip(), key
        self.messages = [{"role": "system", "content": system_prompt(voice)}]

    def _post(self, body):
        parts = urllib.parse.urlsplit(self.url)
        local = parts.hostname in ("localhost", "127.0.0.1", "::1")
        if not (parts.scheme == "https" or parts.scheme == "http" and local):
            raise AssistantError("provider_err", "the server address must start with https:// (http:// only on this computer)")
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        elif not local:
            raise AssistantError("no_key")
        request = urllib.request.Request(self.url + "/chat/completions", json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(request, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise AssistantError("bad_key") from e
            if e.code == 429:
                raise AssistantError("limit_err") from e
            raise AssistantError("provider_err", f"{e.code} {e.read(300).decode('utf-8', 'replace')}") from e
        except (OSError, ValueError) as e:
            raise AssistantError("offline_err") from e

    def ask(self, text, lang, run_tool):
        if not self.model:
            raise AssistantError("model_err")
        start = len(self.messages)
        self.messages.append({"role": "user", "content": text})
        try:
            return self._loop(run_tool)
        except BaseException:
            del self.messages[start:]
            raise

    def _loop(self, run_tool):
        functions = [{"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["input_schema"]}} for s in tools.schemas()]
        files = []
        for _ in range(MAX_STEPS):
            answer = self._post({"model": self.model, "messages": self.messages, "tools": functions})
            try:
                message = answer["choices"][0]["message"]
                calls = message.get("tool_calls") or []
            except (KeyError, IndexError, TypeError, AttributeError):
                raise AssistantError("provider_err", "unexpected answer") from None
            self.messages.append({"role": "assistant", "content": message.get("content") or "", **({"tool_calls": calls} if calls else {})})
            if not calls:
                return Reply((message.get("content") or "").strip(), files)
            for call in calls:
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except ValueError:
                    out = tools.Result("", {"error": "The arguments were not valid JSON"}, ok=False)
                else:
                    out = run_tool(call["function"]["name"], args)
                files = out.files or files
                self.messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": tool_output(out)})
        raise AssistantError("provider_err", "too many steps")
