package com.schemesaathi.backend.bot;

/**
 * The bot's fixed texts in Hindi and English (everything except the answers, which {@link AnswerFormatter} builds).
 * All of them are plain text, so they are sent without HTML mode. {@code lang} is "hi" or "en".
 */
final class Messages {

	/**
	 * Shown before anything is stored. In both languages, because we don't know the user's language yet.
	 * Keep it true: if the bot starts storing or sharing something new, this text must change and users must be
	 * asked again. The part about Google comes from the Gemini API terms for the free tier (read 2026-12-11).
	 */
	static final String CONSENT = """
			👋 नमस्ते! मैं सरकारी योजनाओं के बारे में सवालों के जवाब देता हूँ। यह सरकारी बॉट नहीं है।

			• मैं आपकी Telegram ID, भाषा और सहमति का समय सेव करता हूँ।
			• आपके सवाल और मेरे जवाब भी सेव होते हैं, पर Telegram ID की जगह एक कोड के साथ।
			• आपके सवाल Google के AI को भेजे जाते हैं। Google इन्हें अपनी सेवाएँ सुधारने में इस्तेमाल कर सकता है, और उसके लोग इन्हें पढ़ सकते हैं।
			• अपना नाम, आधार, फ़ोन नंबर या बैंक की जानकारी न भेजें।

			——————————

			👋 Hi! I answer questions about Indian government schemes. This is not a government bot.

			• I save your Telegram ID, your language and the time you agreed.
			• I also save your questions and my answers, but with a code instead of your Telegram ID.
			• Your questions are sent to Google's AI. Google may use them to improve its services, and its people may read them.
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

	static String welcome(String lang) {
		return isHindi(lang)
				? """
				नमस्ते! अपना सवाल लिखें, जैसे:
				"पीएम किसान में कितना पैसा मिलता है?"

				भाषा बदलने के लिए /lang और मदद के लिए /help लिखें।"""
				: """
				Hi! Type your question, for example:
				"How much does PM-KISAN pay?"

				Send /lang to change the language, or /help for help.""";
	}

	static String help(String lang) {
		return isHindi(lang)
				? """
				मैं सरकारी योजनाओं के बारे में सवालों के जवाब देता हूँ। योजना का नाम लिखकर पूछें, जैसे:
				• पीएम किसान में कितना पैसा मिलता है?
				• उज्ज्वला योजना के लिए कौन से कागज़ चाहिए?

				/lang – भाषा बदलें
				/help – यह मदद दिखाएँ

				अपना नाम, आधार, फ़ोन नंबर या बैंक की जानकारी न भेजें।"""
				: """
				I answer questions about Indian government schemes. Ask with the scheme's name, for example:
				• How much does PM-KISAN pay?
				• Which documents are needed for Ujjwala Yojana?

				/lang – change the language
				/help – show this help

				Please don't send your name, Aadhaar, phone number or bank details.""";
	}

	static String langChanged(String lang) {
		return isHindi(lang) ? "ठीक है, अब मैं हिंदी में जवाब दूँगा।" : "OK, I will answer in English from now on.";
	}

	static String textOnly(String lang) {
		return isHindi(lang) ? "मुझे अभी सिर्फ़ टेक्स्ट संदेश समझ आते हैं।" : "For now I can only read text messages.";
	}

	private static boolean isHindi(String lang) {
		return "hi".equals(lang);
	}
}
