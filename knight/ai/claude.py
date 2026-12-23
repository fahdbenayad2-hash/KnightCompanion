"""Claude through the official Anthropic SDK, with a manual tool loop."""
import re

from .. import tools
from .base import MAX_STEPS, AssistantError, Reply, system_prompt, tool_output


class Claude:
    def __init__(self, model, key, voice, client=None):
        self.model, self.key, self.voice, self.client = model, key, voice, client
        self.system = system_prompt(voice)
        self.messages = []          # only ever appended to: earlier turns must be sent back unchanged

    def _options(self):
        options = {}
        if re.match(r"claude-(opus|sonnet|fable)-5", self.model):
            options["output_config"] = {"effort": "low"}
            # a request that a safety check declines is answered by another Claude model instead
            options.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        return options

    def ask(self, text, lang, run_tool):
        import anthropic            # loaded on first use, it is the heaviest import
        if self.client is None:
            try:
                self.client = anthropic.Anthropic(api_key=self.key, timeout=90) if self.key else anthropic.Anthropic(timeout=90)
            except anthropic.AnthropicError:
                raise AssistantError("no_key") from None
        start = len(self.messages)
        self.messages.append({"role": "user", "content": text})
        try:
            return self._loop(run_tool)
        except BaseException as e:
            del self.messages[start:]       # forget the unfinished turn, keep the ones before it
            if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
                raise AssistantError("bad_key") from e
            if isinstance(e, anthropic.RateLimitError):
                raise AssistantError("limit_err") from e
            if isinstance(e, anthropic.APIConnectionError):
                raise AssistantError("offline_err") from e
            if isinstance(e, anthropic.APIStatusError):
                raise AssistantError("provider_err", e.message[:200]) from e
            if isinstance(e, TypeError) and "authentication" in str(e):     # the SDK found no credentials at all
                raise AssistantError("no_key") from e
            raise

    def _loop(self, run_tool):
        files = []
        for _ in range(MAX_STEPS):
            r = self.client.beta.messages.create(model=self.model, max_tokens=8000, system=self.system, tools=tools.schemas(),
                                                 cache_control={"type": "ephemeral"}, messages=self.messages, **self._options())
            if r.stop_reason == "refusal":
                raise AssistantError("refused_err")
            if r.stop_reason not in ("tool_use", "end_turn", "pause_turn"):
                raise AssistantError("provider_err", str(r.stop_reason))
            self.messages.append({"role": "assistant", "content": r.content})
            if r.stop_reason == "end_turn":
                return Reply("".join(b.text for b in r.content if b.type == "text").strip(), files)
            results = []
            for block in r.content:
                if block.type == "tool_use":
                    out = run_tool(block.name, block.input)
                    files = out.files or files
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": tool_output(out), "is_error": "error" in out.data})
            if results:
                self.messages.append({"role": "user", "content": results})
        raise AssistantError("provider_err", "too many steps")
