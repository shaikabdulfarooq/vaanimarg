"""Localized response phrases for the multilingual voice assistant.

Templates cover the navigation lifecycle for the languages beyond the
original Telugu/Hindi/English set. Existing Telugu/Hindi/English strings in
actions.py are preserved; ``phrase()`` is used for the additional languages
(Marathi, Tamil, Kannada, Malayalam, Bengali, Gujarati, Punjabi, Odia).

Place names are inserted as-is (native script preserved, never translated).
"""

from __future__ import annotations

_PHRASES: dict[str, dict[str, str]] = {
    "hi": {
        # Only used when the backend cannot provide Devanagari Hindi narration.
        "route_ready": "{dest} के लिए मार्ग तैयार है।",
        "located": "{dest} मिल गया।",
    },
    "mr": {
        "route_ready": "{dest} साठी मार्ग तयार आहे.",
        "located": "{dest} सापडले.",
        "dest_missing": "कृपया गंतव्य सांगा.",
        "route_not_found": "{dest} साठी मार्ग मिळाला नाही.",
        "needs_origin": "{dest} कडे जाण्यासाठी तुम्ही कुठून सुरुवात करत आहात ते सांगा.",
        "timeout": "नॅव्हिगेशन सेवेला वेळ लागला. कृपया पुन्हा प्रयत्न करा.",
        "unavailable": "नॅव्हिगेशन सेवा सध्या उपलब्ध नाही. थोड्या वेळाने प्रयत्न करा.",
        "generic_fail": "{dest} साठी मार्ग मिळू शकला नाही. कृपया पुन्हा प्रयत्न करा.",
        "not_identified": "{dest} ओळखले गेले नाही. कृपया पुन्हा सांगा.",
        "no_previous_route": "आधी गंतव्य सांगा, मग मार्ग निवडा.",
        "no_active_route": "सध्याचा कोणताही मार्ग नाही. कृपया आधी गंतव्य सांगा.",
        "navigation_stopped": "नॅव्हिगेशन थांबवले आहे.",
        "language_changed": "उत्तराची भाषा बदलली आहे.",
        "no_previous_instruction": "आधीची कोणतीही सूचना नाही.",
        "cannot_do": "हे करता येत नाही.",
        "nearby_found": "जवळचे {place_type}: {names}.",
        "nearby_none": "जवळ {place_type} सापडले नाही.",
        "clarification": "कृपया पुन्हा सांगा. मला समजले नाही.",
    },
    "ta": {
        "route_ready": "{dest} செல்லும் வழி தயார்.",
        "located": "{dest} கண்டறியப்பட்டது.",
        "dest_missing": "தயவுசெய்து இலக்கைச் சொல்லுங்கள்.",
        "route_not_found": "{dest} செல்லும் வழி கிடைக்கவில்லை.",
        "needs_origin": "{dest} செல்ல எங்கிருந்து புறப்படுகிறீர்கள் என்று சொல்லுங்கள்.",
        "timeout": "வழிகாட்டி சேவை தாமதமானது. மீண்டும் முயற்சிக்கவும்.",
        "unavailable": "வழிகாட்டி சேவை இப்போது கிடைக்கவில்லை. சிறிது நேரம் கழித்து முயற்சிக்கவும்.",
        "generic_fail": "{dest} செல்லும் வழியைப் பெற முடியவில்லை. மீண்டும் முயற்சிக்கவும்.",
        "not_identified": "{dest} அடையாளம் காண முடியவில்லை. மீண்டும் சொல்லுங்கள்.",
        "no_previous_route": "முதலில் இலக்கைச் சொல்லுங்கள், பிறகு வழியைத் தேர்ந்தெடுக்கவும்.",
        "no_active_route": "தற்போது வழி எதுவும் இல்லை. முதலில் இலக்கைச் சொல்லுங்கள்.",
        "navigation_stopped": "வழிகாட்டி நிறுத்தப்பட்டது.",
        "language_changed": "பதிலின் மொழி மாற்றப்பட்டது.",
        "no_previous_instruction": "முந்தைய வழிகாட்டல் எதுவும் இல்லை.",
        "cannot_do": "இதைச் செய்ய முடியாது.",
        "nearby_found": "அருகில் உள்ள {place_type}: {names}.",
        "nearby_none": "அருகில் {place_type} கிடைக்கவில்லை.",
        "clarification": "தயவுசெய்து மீண்டும் சொல்லுங்கள். எனக்கு புரியவில்லை.",
    },
    "kn": {
        "route_ready": "{dest} ಗೆ ಮಾರ್ಗ ಸಿದ್ಧವಾಗಿದೆ.",
        "located": "{dest} ಪತ್ತೆಯಾಗಿದೆ.",
        "dest_missing": "ದಯವಿಟ್ಟು ಗಮ್ಯಸ್ಥಾನವನ್ನು ಹೇಳಿ.",
        "route_not_found": "{dest} ಗೆ ಮಾರ್ಗ ಸಿಗಲಿಲ್ಲ.",
        "needs_origin": "{dest} ಗೆ ಹೋಗಲು ನೀವು ಎಲ್ಲಿಂದ ಪ್ರಾರಂಭಿಸುತ್ತೀರಿ ಎಂದು ಹೇಳಿ.",
        "timeout": "ನ್ಯಾವಿಗೇಶನ್ ಸೇವೆ ವಿಳಂಬವಾಯಿತು. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "unavailable": "ನ್ಯಾವಿಗೇಶನ್ ಸೇವೆ ಈಗ ಲಭ್ಯವಿಲ್ಲ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಪ್ರಯತ್ನಿಸಿ.",
        "generic_fail": "{dest} ಗೆ ಮಾರ್ಗ ಪಡೆಯಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "not_identified": "{dest} ಗುರುತಿಸಲಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಹೇಳಿ.",
        "no_previous_route": "ಮೊದಲು ಗಮ್ಯಸ್ಥಾನ ಹೇಳಿ, ನಂತರ ಮಾರ್ಗ ಆಯ್ಕೆಮಾಡಿ.",
        "no_active_route": "ಪ್ರಸ್ತುತ ಯಾವುದೇ ಮಾರ್ಗವಿಲ್ಲ. ದಯವಿಟ್ಟು ಮೊದಲು ಗಮ್ಯಸ್ಥಾನ ಹೇಳಿ.",
        "navigation_stopped": "ನ್ಯಾವಿಗೇಶನ್ ನಿಲ್ಲಿಸಲಾಗಿದೆ.",
        "language_changed": "ಪ್ರತಿಕ್ರಿಯೆಯ ಭಾಷೆ ಬದಲಾಗಿದೆ.",
        "no_previous_instruction": "ಹಿಂದಿನ ಯಾವುದೇ ಸೂಚನೆ ಇಲ್ಲ.",
        "cannot_do": "ಅದನ್ನು ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ.",
        "nearby_found": "ಹತ್ತಿರದ {place_type}: {names}.",
        "nearby_none": "ಹತ್ತಿರದಲ್ಲಿ {place_type} ಸಿಗಲಿಲ್ಲ.",
        "clarification": "ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ. ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ.",
    },
    "ml": {
        "route_ready": "{dest} ലേക്കുള്ള വഴി തയ്യാറാണ്.",
        "located": "{dest} കണ്ടെത്തി.",
        "dest_missing": "ദയവായി ലക്ഷ്യസ്ഥാനം പറയൂ.",
        "route_not_found": "{dest} ലേക്കുള്ള വഴി കണ്ടെത്താനായില്ല.",
        "needs_origin": "{dest} ലേക്ക് പോകാൻ നിങ്ങൾ എവിടെ നിന്ന് തുടങ്ങുന്നു എന്ന് പറയൂ.",
        "timeout": "നാവിഗേഷൻ സേവനം വൈകി. ദയവായി വീണ്ടും ശ്രമിക്കുക.",
        "unavailable": "നാവിഗേഷൻ സേവനം ഇപ്പോൾ ലഭ്യമല്ല. കുറച്ച് കഴിഞ്ഞ് ശ്രമിക്കുക.",
        "generic_fail": "{dest} ലേക്കുള്ള വഴി ലഭിക്കാനായില്ല. ദയവായി വീണ്ടും ശ്രമിക്കുക.",
        "not_identified": "{dest} തിരിച്ചറിയാനായില്ല. ദയവായി വീണ്ടും പറയൂ.",
        "no_previous_route": "ആദ്യം ലക്ഷ്യസ്ഥാനം പറയൂ, പിന്നെ വഴി തിരഞ്ഞെടുക്കാം.",
        "no_active_route": "നിലവിൽ വഴിയൊന്നുമില്ല. ദയവായി ആദ്യം ലക്ഷ്യസ്ഥാനം പറയൂ.",
        "navigation_stopped": "നാവിഗേഷൻ നിർത്തി.",
        "language_changed": "മറുപടിയുടെ ഭാഷ മാറ്റി.",
        "no_previous_instruction": "മുൻ നിർദേശങ്ങളൊന്നുമില്ല.",
        "cannot_do": "അത് ചെയ്യാനാവില്ല.",
        "nearby_found": "അടുത്തുള്ള {place_type}: {names}.",
        "nearby_none": "അടുത്ത് {place_type} കണ്ടെത്താനായില്ല.",
        "clarification": "ദയവായി വീണ്ടും പറയൂ. എനിക്ക് മനസ്സിലായില്ല.",
    },
    "bn": {
        "route_ready": "{dest} যাওয়ার রাস্তা প্রস্তুত।",
        "located": "{dest} পাওয়া গেছে।",
        "dest_missing": "দয়া করে গন্তব্য বলুন।",
        "route_not_found": "{dest} যাওয়ার রাস্তা পাওয়া যায়নি।",
        "needs_origin": "{dest} যেতে আপনি কোথা থেকে শুরু করছেন বলুন।",
        "timeout": "নেভিগেশন পরিষেবা সময়মতো সাড়া দেয়নি। দয়া করে আবার চেষ্টা করুন।",
        "unavailable": "নেভিগেশন পরিষেবা এখন উপলব্ধ নয়। কিছুক্ষণ পরে চেষ্টা করুন।",
        "generic_fail": "{dest} যাওয়ার রাস্তা পাওয়া যায়নি। দয়া করে আবার চেষ্টা করুন।",
        "not_identified": "{dest} চেনা যায়নি। দয়া করে আবার বলুন।",
        "no_previous_route": "আগে গন্তব্য বলুন, তারপর রাস্তা বেছে নিন।",
        "no_active_route": "এখন কোনো রাস্তা নেই। দয়া করে আগে গন্তব্য বলুন।",
        "navigation_stopped": "নেভিগেশন বন্ধ করা হয়েছে।",
        "language_changed": "উত্তরের ভাষা পরিবর্তন করা হয়েছে।",
        "no_previous_instruction": "আগের কোনো নির্দেশ নেই।",
        "cannot_do": "এটা করা যাবে না।",
        "nearby_found": "কাছাকাছি {place_type}: {names}.",
        "nearby_none": "কাছাকাছি {place_type} পাওয়া যায়নি।",
        "clarification": "দয়া করে আবার বলুন। আমি বুঝতে পারিনি।",
    },
    "gu": {
        "route_ready": "{dest} માટે રસ્તો તૈયાર છે.",
        "located": "{dest} મળી ગયું.",
        "dest_missing": "કૃપા કરીને ગંતવ્ય જણાવો.",
        "route_not_found": "{dest} માટે રસ્તો મળ્યો નથી.",
        "needs_origin": "{dest} તરફ જવા માટે તમે ક્યાંથી શરૂ કરો છો તે જણાવો.",
        "timeout": "નૅવિગેશન સેવાએ સમય લીધો. કૃપા કરીને ફરી પ્રયાસ કરો.",
        "unavailable": "નૅવિગેશન સેવા હાલ ઉપલબ્ધ નથી. થોડી વાર પછી પ્રયાસ કરો.",
        "generic_fail": "{dest} માટે રસ્તો મેળવી શકાયો નથી. કૃપા કરીને ફરી પ્રયાસ કરો.",
        "not_identified": "{dest} ઓળખી શકાયું નથી. કૃપા કરીને ફરી કહો.",
        "no_previous_route": "પહેલા ગંતવ્ય જણાવો, પછી રસ્તો પસંદ કરો.",
        "no_active_route": "હાલ કોઈ રસ્તો નથી. કૃપા કરીને પહેલા ગંતવ્ય જણાવો.",
        "navigation_stopped": "નૅવિગેશન બંધ કરવામાં આવ્યું છે.",
        "language_changed": "જવાબની ભાષા બદલાઈ ગઈ છે.",
        "no_previous_instruction": "પહેલાની કોઈ સૂચના નથી.",
        "cannot_do": "આ કરી શકાતું નથી.",
        "nearby_found": "નજીકનું {place_type}: {names}.",
        "nearby_none": "નજીકમાં {place_type} મળ્યું નથી.",
        "clarification": "કૃપા કરીને ફરી કહો. મને સમજાયું નહીં.",
    },
    "pa": {
        "route_ready": "{dest} ਲਈ ਰਸਤਾ ਤਿਆਰ ਹੈ।",
        "located": "{dest} ਮਿਲ ਗਿਆ।",
        "dest_missing": "ਕਿਰਪਾ ਕਰਕੇ ਮੰਜ਼ਿਲ ਦੱਸੋ।",
        "route_not_found": "{dest} ਲਈ ਰਸਤਾ ਨਹੀਂ ਮਿਲਿਆ।",
        "needs_origin": "{dest} ਵੱਲ ਜਾਣ ਲਈ ਤੁਸੀਂ ਕਿੱਥੋਂ ਸ਼ੁਰੂ ਕਰ ਰਹੇ ਹੋ ਦੱਸੋ।",
        "timeout": "ਨੈਵੀਗੇਸ਼ਨ ਸੇਵਾ ਨੇ ਸਮਾਂ ਲਿਆ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
        "unavailable": "ਨੈਵੀਗੇਸ਼ਨ ਸੇਵਾ ਇਸ ਵੇਲੇ ਉਪਲਬਧ ਨਹੀਂ ਹੈ। ਕੁਝ ਸਮੇਂ ਬਾਅਦ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
        "generic_fail": "{dest} ਲਈ ਰਸਤਾ ਪ੍ਰਾਪਤ ਨਹੀਂ ਹੋ ਸਕਿਆ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
        "not_identified": "{dest} ਦੀ ਪਛਾਣ ਨਹੀਂ ਹੋ ਸਕੀ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕਹੋ।",
        "no_previous_route": "ਪਹਿਲਾਂ ਮੰਜ਼ਿਲ ਦੱਸੋ, ਫਿਰ ਰਸਤਾ ਚੁਣੋ।",
        "no_active_route": "ਹੁਣ ਕੋਈ ਰਸਤਾ ਨਹੀਂ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਪਹਿਲਾਂ ਮੰਜ਼ਿਲ ਦੱਸੋ।",
        "navigation_stopped": "ਨੈਵੀਗੇਸ਼ਨ ਰੋਕ ਦਿੱਤਾ ਗਿਆ ਹੈ।",
        "language_changed": "ਜਵਾਬ ਦੀ ਭਾਸ਼ਾ ਬਦਲ ਦਿੱਤੀ ਗਈ ਹੈ।",
        "no_previous_instruction": "ਪਹਿਲਾਂ ਦੀ ਕੋਈ ਹਦਾਇਤ ਨਹੀਂ ਹੈ।",
        "cannot_do": "ਇਹ ਨਹੀਂ ਕੀਤਾ ਜਾ ਸਕਦਾ।",
        "nearby_found": "ਨੇੜਲਾ {place_type}: {names}.",
        "nearby_none": "ਨੇੜੇ {place_type} ਨਹੀਂ ਮਿਲਿਆ।",
        "clarification": "ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕਹੋ। ਮੈਨੂੰ ਸਮਝ ਨਹੀਂ ਆਈ।",
    },
    "or": {
        "route_ready": "{dest} ପାଇଁ ରାସ୍ତା ପ୍ରସ୍ତୁତ।",
        "located": "{dest} ମିଳିଲା।",
        "dest_missing": "ଦୟାକରି ଗନ୍ତବ୍ୟସ୍ଥଳ କୁହନ୍ତୁ।",
        "route_not_found": "{dest} ପାଇଁ ରାସ୍ତା ମିଳିଲା ନାହିଁ।",
        "needs_origin": "{dest} କୁ ଯିବା ପାଇଁ ଆପଣ କେଉଁଠାରୁ ଆରମ୍ଭ କରୁଛନ୍ତି କୁହନ୍ତୁ।",
        "timeout": "ନାଭିଗେସନ ସେବା ବିଳମ୍ବ ହେଲା। ଦୟାକରି ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।",
        "unavailable": "ନାଭିଗେସନ ସେବା ବର୍ତ୍ତମାନ ଉପଲବ୍ଧ ନାହିଁ। କିଛି ସମୟ ପରେ ଚେଷ୍ଟା କରନ୍ତୁ।",
        "generic_fail": "{dest} ପାଇଁ ରାସ୍ତା ମିଳିପାରିଲା ନାହିଁ। ଦୟାକରି ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।",
        "not_identified": "{dest} ଚିହ୍ନଟ ହୋଇପାରିଲା ନାହିଁ। ଦୟାକରି ପୁଣି କୁହନ୍ତୁ।",
        "no_previous_route": "ପ୍ରଥମେ ଗନ୍ତବ୍ୟସ୍ଥଳ କୁହନ୍ତୁ, ତାପରେ ରାସ୍ତା ବାଛନ୍ତୁ।",
        "no_active_route": "ବର୍ତ୍ତମାନ କୌଣସି ରାସ୍ତା ନାହିଁ। ଦୟାକରି ପ୍ରଥମେ ଗନ୍ତବ୍ୟସ୍ଥଳ କୁହନ୍ତୁ।",
        "navigation_stopped": "ନାଭିଗେସନ ବନ୍ଦ କରାଗଲା।",
        "language_changed": "ଉତ୍ତରର ଭାଷା ବଦଳାଗଲା।",
        "no_previous_instruction": "ପୂର୍ବ ନିର୍ଦ୍ଦେଶ କିଛି ନାହିଁ।",
        "cannot_do": "ଏହା କରାଯାଇପାରିବ ନାହିଁ।",
        "nearby_found": "ନିକଟରେ {place_type}: {names}.",
        "nearby_none": "ନିକଟରେ {place_type} ମିଳିଲା ନାହିଁ।",
        "clarification": "ଦୟାକରି ପୁଣି କୁହନ୍ତୁ। ମୁଁ ବୁଝିପାରିଲି ନାହିଁ।",
    },
}

SUPPORTED_PHRASE_LANGUAGES = tuple(_PHRASES.keys())


def phrase(language: str, key: str, **kwargs: object) -> str:
    """Return a localized phrase, falling back to English if unavailable."""
    table = _PHRASES.get(language, {})
    template = table.get(key)
    if not template:
        return kwargs.get("default", key) if isinstance(kwargs.get("default"), str) else key
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError):
        return template
