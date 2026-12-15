package com.schemesaathi.backend.bot;

/**
 * The bot's fixed texts in Hindi and English (everything except the answers, which {@link AnswerFormatter} builds).
 * All of them are plain text, so they are sent without HTML mode. {@code lang} is "hi" or "en".
 */
final class Messages {

	/**
	 * Shown before anything is stored. In both languages, because we don't know the user's language yet.
	 * Keep it true: if the bot starts storing or sharing something new, this text must change and users must be
	 * asked again. The optional profile has its own notice ({@link #profileNotice}), shown before it is saved. The part
	 * about Google comes from the Gemini API terms for the free tier (read 2026-12-11). The number of days comes from
	 * QUERY_LOG_RETENTION_DAYS, so text and behaviour cannot drift apart.
	 */
	private static final String CONSENT = """
			👋 नमस्ते! मैं सरकारी योजनाओं के बारे में सवालों के जवाब देता हूँ। यह सरकारी बॉट नहीं है।

			• मैं आपकी Telegram ID, भाषा और सहमति का समय सेव करता हूँ।
			• आपके सवाल और मेरे जवाब भी सेव होते हैं, पर Telegram ID की जगह एक कोड के साथ।
			• आपके सवाल Google के AI को भेजे जाते हैं। Google इन्हें अपनी सेवाएँ सुधारने में इस्तेमाल कर सकता है, और उसके लोग इन्हें पढ़ सकते हैं।
			• सवाल और जवाब %1$d दिन बाद हटा दिए जाते हैं। सब कुछ कभी भी हटाने के लिए /delete भेजें।
			• अपना नाम, आधार, फ़ोन नंबर या बैंक की जानकारी न भेजें।

			——————————

			👋 Hi! I answer questions about Indian government schemes. This is not a government bot.

			• I save your Telegram ID, your language and the time you agreed.
			• I also save your questions and my answers, but with a code instead of your Telegram ID.
			• Your questions are sent to Google's AI. Google may use them to improve its services, and its people may read them.
			• Questions and answers are deleted after %1$d days. Send /delete to delete everything at any time.
			• Please don't send your name, Aadhaar, phone number or bank details.""";

	static final String AGREE_HI = "✅ मैं 18+ हूँ और सहमत हूँ (हिंदी)";
	static final String AGREE_EN = "✅ I'm 18+ and I agree (English)";

	static final String CHOOSE_LANG = "भाषा चुनें / Choose your language:";
	static final String LANG_HI = "हिंदी";
	static final String LANG_EN = "English";

	/** When the database is down we can't read the user's language, so this one is in both. */
	static final String UNAVAILABLE = AnswerFormatter.UNAVAILABLE_HI + "\n\n" + AnswerFormatter.UNAVAILABLE_EN;

	private Messages() {
	}

	static String consent(int retentionDays) {
		return CONSENT.formatted(retentionDays);
	}

	static String welcome(String lang) {
		return isHindi(lang)
				? """
				नमस्ते! अपना सवाल लिखें, जैसे:
				"पीएम किसान में कितना पैसा मिलता है?"

				अपनी उम्र और काम के हिसाब से जवाब चाहिए? /profile लिखें।
				भाषा बदलने के लिए /lang और मदद के लिए /help लिखें।"""
				: """
				Hi! Type your question, for example:
				"How much does PM-KISAN pay?"

				Want answers that fit your age and work? Send /profile.
				Send /lang to change the language, or /help for help.""";
	}

	static String help(String lang) {
		return isHindi(lang)
				? """
				मैं सरकारी योजनाओं के बारे में सवालों के जवाब देता हूँ। योजना का नाम लिखकर पूछें, जैसे:
				• पीएम किसान में कितना पैसा मिलता है?
				• उज्ज्वला योजना के लिए कौन से कागज़ चाहिए?

				/profile – अपनी उम्र और काम बताएँ, बदलें या हटाएँ
				/lang – भाषा बदलें
				/delete – अपना सारा सेव किया हुआ डेटा हटाएँ
				/help – यह मदद दिखाएँ

				अपना नाम, आधार, फ़ोन नंबर या बैंक की जानकारी न भेजें।"""
				: """
				I answer questions about Indian government schemes. Ask with the scheme's name, for example:
				• How much does PM-KISAN pay?
				• Which documents are needed for Ujjwala Yojana?

				/profile – add, change or delete your age group and work
				/lang – change the language
				/delete – delete everything saved about you
				/help – show this help

				Please don't send your name, Aadhaar, phone number or bank details.""";
	}

	static String langChanged(String lang) {
		return isHindi(lang) ? "ठीक है, अब मैं हिंदी में जवाब दूँगा।" : "OK, I will answer in English from now on.";
	}

	static String textOnly(String lang) {
		return isHindi(lang) ? "मुझे अभी सिर्फ़ टेक्स्ट संदेश समझ आते हैं।" : "For now I can only read text messages.";
	}

	// --- /delete

	static String deleteConfirm(String lang) {
		return isHindi(lang)
				? "मैंने आपके बारे में जो कुछ सेव किया है, वह सब हट जाएगा: Telegram ID, भाषा, प्रोफ़ाइल, आपके सवाल और "
						+ "मेरे जवाब। इसे वापस नहीं लाया जा सकता। जो सवाल Google को भेजे जा चुके हैं, उन्हें मैं वापस नहीं ले सकता।"
				: "This deletes everything I have saved about you: your Telegram ID, language, profile, questions and my "
						+ "answers. It can't be undone. I can't take back questions already sent to Google.";
	}

	static String deleteYes(String lang) {
		return isHindi(lang) ? "हाँ, सब हटाएँ" : "Yes, delete everything";
	}

	static String deleteNo(String lang) {
		return isHindi(lang) ? "नहीं, रहने दें" : "No, keep it";
	}

	static String deleted(String lang) {
		return isHindi(lang)
				? "हो गया, आपका सेव किया हुआ डेटा हट गया है। यह चैट आपके Telegram में अब भी है, आप इसे वहाँ से हटा सकते हैं। "
						+ "बॉट फिर से इस्तेमाल करने के लिए /start भेजें।"
				: "Done, your saved data is deleted. This chat is still in your Telegram; you can delete it there. "
						+ "To use the bot again, send /start.";
	}

	static String deleteCancelled(String lang) {
		return isHindi(lang) ? "ठीक है, कुछ नहीं हटाया गया।" : "OK, nothing was deleted.";
	}

	// --- limits

	static String globalLimit(String lang) {
		return isHindi(lang)
				? "आज के लिए बॉट की सीमा पूरी हो गई है। कृपया कल फिर पूछें।"
				: "The bot has reached its limit for today. Please ask again tomorrow.";
	}

	static String userLimit(String lang, int limit) {
		return isHindi(lang)
				? "पिछले 24 घंटों में सवाल पूछने की आपकी सीमा (%d) पूरी हो गई है। कृपया कुछ घंटों बाद फिर पूछें।".formatted(limit)
				: "You have reached your limit of %d questions in 24 hours. Please ask again in a few hours.".formatted(limit);
	}

	static String tooFast(String lang) {
		return isHindi(lang)
				? "कृपया कुछ सेकंड रुककर अपना सवाल फिर भेजें।"
				: "Please wait a few seconds, then send your question again.";
	}

	// --- /profile

	/** Shown before anything is saved. Must stay true, like {@link #CONSENT}. */
	static String profileNotice(String lang) {
		return isHindi(lang)
				? """
				आप चाहें तो अपनी उम्र का समूह और काम बता सकते हैं, ताकि जवाब आपके लिए ज़्यादा सही हों। यह ज़रूरी नहीं है।

				• मैं इन्हें सेव करता हूँ और आपके हर सवाल के साथ Google के AI को भेजता हूँ।
				• आपकी Telegram ID Google को नहीं भेजी जाती।
				• आप /profile लिखकर इन्हें कभी भी बदल या हटा सकते हैं।"""
				: """
				You can tell me your age group and work, so that answers fit you better. This is optional.

				• I save them and send them to Google's AI with each of your questions.
				• Your Telegram ID is not sent to Google.
				• You can change or delete them any time with /profile.""";
	}

	static String profileContinue(String lang) {
		return isHindi(lang) ? "ठीक है, आगे बढ़ें" : "OK, continue";
	}

	static String profileNoThanks(String lang) {
		return isHindi(lang) ? "नहीं, रहने दें" : "No thanks";
	}

	static String profileAskAge(String lang) {
		return isHindi(lang) ? "आपकी उम्र कितनी है?" : "How old are you?";
	}

	static String profileAskOccupation(String lang) {
		return isHindi(lang) ? "आप क्या काम करते हैं?" : "What work do you do?";
	}

	static String profileSkip(String lang) {
		return isHindi(lang) ? "छोड़ें (सेव न करें)" : "Skip (don't save)";
	}

	/** Says nothing about what is saved: an old button can be tapped after a profile was saved. */
	static String profileDeclined(String lang) {
		return isHindi(lang) ? "ठीक है। अपना सवाल लिखें।" : "OK. Type your question.";
	}

	static String profileNothingSaved(String lang) {
		return isHindi(lang) ? "ठीक है, कुछ सेव नहीं किया। अपना सवाल लिखें।" : "OK, nothing is saved. Type your question.";
	}

	/** @param age label of the age group, null if not given; same for {@code occupation} */
	static String profileSummary(String lang, String age, String occupation) {
		return isHindi(lang)
				? "आपकी जानकारी:\n• उम्र: " + orElse(age, "नहीं बताई") + "\n• काम: " + orElse(occupation, "नहीं बताया")
				: "Your details:\n• Age: " + orElse(age, "not given") + "\n• Work: " + orElse(occupation, "not given");
	}

	/** The examples name a topic on purpose: "which scheme is for me?" is too general for the search. */
	static String profileSaved(String lang, String summary) {
		return isHindi(lang)
				? "✅ सेव हो गया। " + summary + """


				अब किसी विषय के बारे में पूछें, जैसे:
				• पेंशन की कौन सी योजना है?
				• घर बनाने के लिए क्या मदद मिलती है?"""
				: "✅ Saved. " + summary + """


				Now ask about a topic, for example:
				• Which pension scheme can I join?
				• What help is there to build a house?""";
	}

	static String profileChange(String lang) {
		return isHindi(lang) ? "बदलें" : "Change";
	}

	static String profileDelete(String lang) {
		return isHindi(lang) ? "हटाएँ" : "Delete";
	}

	static String profileDeleted(String lang) {
		return isHindi(lang)
				? "आपकी उम्र और काम की जानकारी हटा दी है। जो सवालों के साथ Google को पहले भेजी जा चुकी है, उसे मैं नहीं हटा सकता।"
				: "Your age group and work are deleted. I can't delete what was already sent to Google with your questions.";
	}

	private static String orElse(String value, String fallback) {
		return value == null ? fallback : value;
	}

	private static boolean isHindi(String lang) {
		return "hi".equals(lang);
	}
}
