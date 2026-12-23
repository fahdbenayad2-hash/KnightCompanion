"""Everything the knight says, in English and Arabic. {lord} is how the user is addressed."""
import random

# key: {language: [noble lines]}; "key.playful" and "key.plain" replace them for those personalities
LINES = {
    "hello": {"en": ["Greetings, {lord}! Your knight is ready.", "At your service, {lord}!"], "ar": ["تحياتي يا {lord}! فارسك جاهز.", "في خدمتك يا {lord}!"]},
    "hello.playful": {"en": ["Hey hey, {lord}! Who needs rescuing today?"], "ar": ["أهلًا أهلًا يا {lord}! من ننقذ اليوم؟"]},
    "hello.plain": {"en": ["Hello. Ready."], "ar": ["مرحبًا، أنا جاهز."]},
    "poke": {"en": ["Yes, {lord}?", "How may I serve you?", "My sword is yours."], "ar": ["نعم يا {lord}؟", "كيف أخدمك؟", "سيفي لك."]},
    "poke.plain": {"en": ["Yes?"], "ar": ["نعم؟"]},
    "messy": {"en": ["{lord_c}, your desktop looks like a battlefield! {n} files lie loose."], "ar": ["يا {lord}، سطح مكتبك كساحة معركة! {n} ملفًا مبعثرًا."]},
    "messy.plain": {"en": ["There are {n} loose files on your desktop."], "ar": ["يوجد {n} ملفًا غير مرتب على سطح المكتب."]},
    "begin": {"en": ["Allow me to restore order to this kingdom."], "ar": ["دعني أعيد النظام إلى هذه المملكة."]},
    "begin.plain": {"en": ["Moving files..."], "ar": ["جارٍ نقل الملفات..."]},
    "done": {"en": ["Mission accomplished!", "The realm is in order, {lord}."], "ar": ["تمت المهمة!", "المملكة مرتبة يا {lord}."]},
    "done.plain": {"en": ["Done."], "ar": ["تم."]},
    "error": {"en": ["Forgive me, {lord}. Something went wrong."], "ar": ["عذرًا يا {lord}، حدث خطأ ما."]},
    "error.plain": {"en": ["Something went wrong."], "ar": ["حدث خطأ ما."]},
    "tidy": {"en": ["Nothing to tidy here, {lord}. All is in order."], "ar": ["لا شيء يحتاج ترتيبًا يا {lord}."]},
    "cancelled": {"en": ["As you wish. Nothing was changed."], "ar": ["كما تشاء. لم يتغير شيء."]},
    "rest": {"en": ["A short rest will do me good.", "I shall sit a while."], "ar": ["استراحة قصيرة تفيدني.", "سأجلس قليلًا."]},
    "wake": {"en": ["I was only resting my eyes, {lord}!"], "ar": ["كنت أريح عينيّ فقط يا {lord}!"]},
    "interrupted": {"en": ["My last errand was cut short, {lord}. Use Undo in the menu to put those files back."], "ar": ["انقطعت مهمتي الأخيرة يا {lord}. اختر «تراجع» من القائمة لإرجاع الملفات."]},
    "idle": {"en": ["All quiet in the kingdom.", "Drink some water, {lord}.", "I heard a dragon. Or was it the fan?"], "ar": ["المملكة هادئة.", "اشرب بعض الماء يا {lord}.", "سمعت تنينًا. أم هي المروحة؟"]},
    "unknown": {"en": ["I did not understand that, {lord}. Try \"organize my desktop\", \"find my latest PDF\" or \"open Chrome\"."],
                "ar": ["لم أفهم ذلك يا {lord}. جرّب «نظم سطح المكتب» أو «ابحث عن آخر ملف PDF» أو «افتح كروم»."]},
}

# Interface text and factual replies: key: (English, Arabic)
TEXT = {
    "app": ("Knight Companion", "الفارس المرافق"),
    "talk": ("Talk to Knight", "تحدث مع الفارس"), "ask": ("Ask me something", "اسألني شيئًا"), "organize": ("Organize Desktop", "تنظيم سطح المكتب"),
    "cleanup": ("Clean Up Files", "مراجعة الملفات الزائدة"), "find": ("Find a File", "البحث عن ملف"), "open_app": ("Open an Application", "فتح تطبيق"),
    "quick": ("Quick Tasks", "مهام سريعة"), "settings": ("Settings", "الإعدادات"), "break": ("Take a break", "خذ استراحة"), "wake_up": ("Wake up", "استيقظ"),
    "animation": ("Change animation", "تغيير الحركة"), "exit": ("Exit", "خروج"), "undo": ("Undo last change", "التراجع عن آخر تغيير"),
    "send": ("Send", "إرسال"), "placeholder": ("Ask or command, in English or Arabic", "اسأل أو اطلب، بالعربية أو الإنجليزية"),
    "yes": ("Yes", "نعم"), "cancel": ("Cancel", "إلغاء"), "close": ("Close", "إغلاق"), "save": ("Save", "حفظ"), "open": ("Open", "فتح"), "show": ("Show in folder", "إظهار في المجلد"),
    "move_n": ("Move {n} files", "نقل {n} من الملفات"), "preview": ("Planned changes", "التغييرات المقترحة"),
    "preview_note": ("Nothing has moved yet. Untick anything that should stay.", "لم يُنقل شيء بعد. ألغِ تحديد ما تريد إبقاءه."),
    "found": ("I found {what}. Would you like me to organize them?", "وجدت {what}. هل تريد أن أرتبها؟"),
    "contains": ("{where}: {what}.", "{where}: ‏{what}."), "empty_folder": ("Nothing visible in {where}.", "لا يوجد شيء ظاهر في {where}."),
    "moved": ("Moved {n} files.", "تم نقل {n} من الملفات."), "problems": ("{n} could not be moved: {list}", "تعذر نقل {n}: ‏{list}"),
    "undone": ("Put {n} files back.", "أعدت {n} من الملفات إلى مكانها."), "no_undo": ("There is nothing to undo.", "لا يوجد ما يمكن التراجع عنه."),
    "undo_q": ("Undo \"{title}\" from {time}? {n} files go back where they were.", "التراجع عن «{title}» بتاريخ \u2066{time}\u2069؟ ستعود {n} من الملفات إلى مكانها."),
    "none_found": ("I found no matching file.", "لم أجد ملفًا مطابقًا."), "files_found": ("I found {n}:", "وجدت {n}:"), "biggest": ("Largest in {where}:", "الأكبر حجمًا في {where}:"),
    "created": ("Created the folder {name}.", "أنشأت المجلد {name}."), "exists": ("The folder {name} already exists.", "المجلد {name} موجود من قبل."),
    "opened": ("Opening {name}.", "أفتح {name}."), "no_app": ("I found no application called {name}.", "لم أجد تطبيقًا باسم {name}."),
    "access_q": ("Allow the knight to look in and work on this folder?\n{folder}", "هل تسمح للفارس بالاطلاع على هذا المجلد والعمل فيه؟\n{folder}"),
    "run_q": ("This is a program or script. Run it?\n{name}", "هذا برنامج أو سكربت. هل تريد تشغيله؟\n{name}"),
    "bin_q": ("Permanently delete everything in the Recycle Bin ({n} items, {size})? This cannot be undone.", "حذف كل ما في سلة المحذوفات نهائيًا ({n} عنصر، {size})؟ لا يمكن التراجع عن ذلك."),
    "bin_empty": ("The Recycle Bin is already empty.", "سلة المحذوفات فارغة."), "bin_done": ("The Recycle Bin is empty now.", "أُفرغت سلة المحذوفات."),
    "trash_q": ("Move {n} items ({size}) to the Recycle Bin? You can restore them from there.", "نقل {n} عنصر ({size}) إلى سلة المحذوفات؟ يمكنك استعادتها من هناك."),
    "trashed": ("Moved {n} items to the Recycle Bin.", "نُقل {n} عنصر إلى سلة المحذوفات."), "trash_btn": ("Move ticked to Recycle Bin", "نقل المحدد إلى سلة المحذوفات"),
    "cleanup_note": ("Files you may no longer need. Nothing is ticked and nothing happens on its own.", "ملفات قد لا تحتاجها. لا شيء محدد ولن يحدث شيء تلقائيًا."),
    "cleanup_none": ("I found nothing worth clearing out.", "لم أجد ما يستحق الإزالة."),
    "why_duplicate": ("same content as {x}", "نسخة مطابقة لـ {x}"), "why_empty": ("empty folder", "مجلد فارغ"), "why_large": ("large file", "ملف كبير"), "why_old": ("unchanged for {x} days", "لم يتغير منذ {x} يومًا"),
    "saved_shot": ("Screenshot saved as {name}.", "حُفظت لقطة الشاشة باسم {name}."), "stopped": ("Stopped after {n} files. Undo can put them back.", "توقفت بعد {n} من الملفات. يمكن إرجاعها بالتراجع."),
    "busy": ("I am still working on the last task.", "ما زلت أعمل على المهمة السابقة."), "cancelled": ("Cancelled. Nothing was changed.", "أُلغي الأمر. لم يتغير شيء."),
    # settings
    "size": ("Knight size", "حجم الفارس"), "speed": ("Animation speed", "سرعة الحركة"), "frequency": ("How often it walks", "كثرة التجول"), "auto": ("Walk around on its own", "يتجول وحده"),
    "sounds": ("Sounds", "الأصوات"), "opacity": ("Opacity", "درجة الظهور"), "top": ("Always on top", "دائمًا فوق النوافذ"), "startup": ("Start with Windows", "التشغيل مع ويندوز"),
    "language": ("Language", "اللغة"), "personality": ("Personality", "الشخصية"), "address": ("Calls you", "يناديك"), "provider": ("Assistant", "المساعد"), "model": ("Model", "النموذج"),
    "url": ("Server address", "عنوان الخادم"), "key": ("API key", "مفتاح API"), "reset": ("Reset position", "إعادة الموضع"), "forget": ("Forget key", "نسيان المفتاح"),
    "noble": ("Noble", "نبيل"), "playful": ("Playful", "مرح"), "plain": ("Plain", "بسيط"),
    "offline": ("Built-in commands (offline)", "أوامر مدمجة (دون إنترنت)"), "anthropic": ("Claude (Anthropic)", "Claude (Anthropic)"), "openai": ("OpenAI-compatible", "متوافق مع OpenAI"),
    "key_saved": ("A key is saved, encrypted for your Windows account", "يوجد مفتاح محفوظ ومشفّر لحسابك في ويندوز"), "key_env": ("Using the key from {name}", "يُستخدم المفتاح من {name}"), "key_none": ("No key saved", "لا يوجد مفتاح"),
    "privacy": ("With an online assistant, your messages and the file names it looks up are sent to that provider. File contents are never sent.",
                "مع مساعد عبر الإنترنت تُرسل رسائلك وأسماء الملفات التي يبحث عنها إلى المزود. لا يُرسل محتوى الملفات أبدًا."),
    "no_key": ("Add an API key in Settings, or switch the assistant to built-in commands.", "أضف مفتاح API في الإعدادات أو اختر الأوامر المدمجة."),
    "bad_key": ("The provider rejected the API key.", "رفض المزود مفتاح API."), "offline_err": ("I could not reach the assistant. Check the internet connection.", "تعذر الاتصال بالمساعد. تحقق من الإنترنت."),
    "limit_err": ("The provider is limiting requests. Try again in a minute.", "المزود يحد من الطلبات. حاول بعد دقيقة."), "refused_err": ("The assistant declined that request.", "رفض المساعد هذا الطلب."),
    "provider_err": ("The assistant returned an error: {x}", "أعاد المساعد خطأ: ‏{x}"), "model_err": ("Set a model name in Settings.", "حدد اسم النموذج في الإعدادات."),
    "spell": ("The knight's spell", "تعويذة الفارس"), "spell_hint": ("Write the spell", "اكتب التعويذة"), "spell_wrong": ("The gate does not answer.", "البوابة لا تستجيب."),
    "spell_help": ("Call him: {a}\nSend him away: {b}", "لاستدعائه: {a}\nلصرفه: {b}"),
    "summon_spell": ("Summoning spell", "تعويذة الاستدعاء"), "dismiss_spell": ("Dismissing spell", "تعويذة الصرف"),
    # quick tasks
    "notepad": ("Notepad", "المفكرة"), "calculator": ("Calculator", "الحاسبة"), "explorer": ("File Explorer", "مستكشف الملفات"), "browser": ("Browser", "المتصفح"), "new_folder": ("New folder", "مجلد جديد"),
    "screenshot": ("Screenshot", "لقطة شاشة"), "downloads": ("Downloads", "التنزيلات"), "recent": ("Recent files", "الملفات الأخيرة"), "empty_bin": ("Empty Recycle Bin", "إفراغ سلة المحذوفات"),
    "add_action": ("Add your own", "إضافة مهمة"), "remove_action": ("Remove", "إزالة"), "action_name": ("Name", "الاسم"), "action_target": ("File, folder or https address", "ملف أو مجلد أو عنوان https"), "browse": ("Browse", "استعراض"),
    "folder_name": ("Name of the new folder", "اسم المجلد الجديد"), "search": ("Search", "بحث"), "all_kinds": ("All types", "كل الأنواع"), "search_hint": ("Part of the file name", "جزء من اسم الملف"), "app_hint": ("Application name", "اسم التطبيق"),
    # places and kinds
    "desktop": ("Desktop", "سطح المكتب"), "documents": ("Documents", "المستندات"), "pictures": ("Pictures", "الصور"), "music": ("Music", "الموسيقى"), "videos": ("Videos", "الفيديو"),
    "Images": ("images", "صورة"), "Videos": ("videos", "فيديو"), "Audio": ("audio files", "ملف صوتي"), "PDFs": ("PDF files", "ملف PDF"), "Word": ("Word documents", "مستند Word"), "Excel": ("Excel files", "ملف Excel"),
    "Documents": ("documents", "مستند"), "Archives": ("archives", "أرشيف"), "Shortcuts": ("shortcuts", "اختصار"), "Folders": ("folders", "مجلد"), "Unknown": ("other files", "ملف آخر"),
    # animations
    "idle": ("Idle", "وقوف"), "walk": ("Walk", "مشي"), "run": ("Run", "ركض"), "jump": ("Jump", "قفز"), "sit": ("Sit", "جلوس"), "sleep": ("Sleep", "نوم"), "celebrate": ("Celebrate", "احتفال"),
    "think": ("Think", "تفكير"), "confused": ("Confused", "حيرة"), "carry": ("Carry a file", "حمل ملف"), "push": ("Push a folder", "دفع مجلد"),
}


class Voice:
    """Speaks with the language, personality and form of address from the settings."""

    def __init__(self, settings):
        self.settings = settings

    @property
    def lang(self):
        return self.settings["language"]

    def say(self, key, lang=None, **values):
        lang = lang or self.lang
        lines = LINES.get(f"{key}.{self.settings['personality']}") or LINES[key]
        lord = self.settings["address"].strip() or ("my lord" if lang == "en" else "مولاي")
        return random.choice(lines[lang]).format(lord=lord, lord_c=lord[:1].upper() + lord[1:], **values)

    def text(self, key, lang=None, **values):
        text = TEXT[key][(lang or self.lang) == "ar"]
        return text.format(**values) if values else text

    def counts(self, summary, lang=None):
        """{'Images': 3, 'PDFs': 1} -> '3 images, 1 PDF file'"""
        parts = sorted(summary.items(), key=lambda x: -x[1])
        if (lang or self.lang) == "ar":                       # the mark keeps numbers beside their own word after Latin names
            return "، ".join(f"\u200f{n} {self.text(kind, 'ar')}\u200f" for kind, n in parts)
        return ", ".join(f"{n} {self.text(kind, 'en').removesuffix('s' if n == 1 else '')}" for kind, n in parts)


def is_arabic(text):
    return sum("\u0600" <= c <= "\u06ff" for c in text) * 2 > sum(c.isalpha() for c in text)
