package com.schemesaathi.backend.bot;

import java.util.Locale;
import java.util.Set;

/**
 * Picks the reply language, "hi" or "en", from the question text.
 * <ul>
 * <li>More than 30% Devanagari letters: "hi". Example: "पीएम किसान क्या है?"</li>
 * <li>Roman letters with a common Hinglish word: "hi". Example: "PM Kisan kya hai?" (kya, hai)</li>
 * <li>Otherwise "en". Example: "What is PM Kisan?"</li>
 * </ul>
 * A wrong guess only changes the answer's language, never its facts. The user's saved /lang choice comes in S5.1.
 */
public final class LanguageDetector {

	/**
	 * Words that are common in Hinglish and almost never appear in English sentences. "Yojana" is left out because many scheme names contain it ("Atal Pension Yojana"). Short ambiguous words
	 * such as "me", "to" or "se" are left out on purpose ("tell me" is English).
	 */
	static final Set<String> HINGLISH_WORDS = Set.of(
			"kya", "hai", "hain", "kaise", "kaisa", "kitna", "kitni", "kitne", "chahiye",
			"milta", "milti", "milte", "milega", "milegi", "kaun", "kaunsi", "kab", "kahan", "mein", "mujhe",
			"mera", "meri", "mere", "liye", "karna", "karein", "kare", "kar", "paisa", "paise", "sakta", "sakti",
			"sakte", "nahi", "nahin", "aur", "iske", "uske", "iska", "batao", "bataiye", "hoga", "hogi", "wale",
			"wali", "kisko", "kisne", "dastavez", "awedan", "aavedan");

	private LanguageDetector() {
	}

	public static String detect(String text) {
		int letters = 0;
		int devanagari = 0;
		for (int i = 0; i < text.length(); i++) {
			char c = text.charAt(i);
			if (Character.isLetter(c)) {
				letters++;
				if (c >= 'ऀ' && c <= 'ॿ') {
					devanagari++;
				}
			}
		}
		if (letters > 0 && devanagari > 0.3 * letters) {
			return "hi";
		}
		for (String word : text.toLowerCase(Locale.ROOT).split("[^a-z]+")) {
			if (HINGLISH_WORDS.contains(word)) {
				return "hi";
			}
		}
		return "en";
	}
}
