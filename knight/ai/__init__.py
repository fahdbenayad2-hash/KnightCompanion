"""Assistants. To add one: write a class with ask(text, lang, run_tool) and list it in make()."""
from .base import AssistantError, Reply


def make(settings, voice):
    name = settings["provider"]
    if name == "anthropic":
        from .claude import Claude
        return Claude(settings["anthropic_model"], settings.api_key("anthropic"), voice)
    if name == "openai":
        from .openai_compat import OpenAICompatible
        return OpenAICompatible(settings["openai_url"], settings["openai_model"], settings.api_key("openai"), voice)
    from .offline import Offline
    return Offline(voice)


__all__ = ["AssistantError", "Reply", "make"]
