package com.schemesaathi.backend.bot;

import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.AskResponse.Source;

/**
 * Turns an /ask reply into Telegram messages (HTML parse mode). Example for an answered Hindi question:
 *
 * <pre>
 * पीएम-किसान में साल में Rs. 6000/- मिलते हैं [1]।
 *
 * 📚 स्रोत:
 * [1] PM-KISAN: https://pmkisan.gov.in/ (जाँचा गया: 05-12-2026)
 *
 * ⚠️ यह कोई आधिकारिक निर्णय नहीं है। ...
 * </pre>
 *
 * The verify line and enrolment notices are fixed text added here, by code, so the model can never leave them
 * out. Everything that came from outside (answer, names, URLs) is HTML-escaped: an answer containing "&lt;b&gt;"
 * must show those characters, not break the message.
 */
public final class AnswerFormatter {

	/** Telegram's limit for one message. */
	static final int TELEGRAM_MAX_CHARS = 4096;

	static final String VERIFY_HI = "⚠️ यह कोई आधिकारिक निर्णय नहीं है। आवेदन करने से पहले आधिकारिक वेबसाइट पर ज़रूर जाँच लें।";
	static final String VERIFY_EN = "⚠️ This is not an official decision. Please verify on the official website before applying.";

	static final String ENROLMENT_HI = "आधिकारिक वेबसाइट के अनुसार नए आवेदन शायद अभी नहीं लिए जा रहे हैं। "
			+ "आवेदन से पहले वेबसाइट पर स्थिति देख लें।";
	static final String ENROLMENT_EN = "according to the official website, new applications may not be accepted "
			+ "right now. Check the status on the website before applying.";

	static final String NO_MATCH_HI = "माफ़ कीजिए, इस सवाल के बारे में मेरे पास अभी जाँची हुई जानकारी नहीं है। "
			+ "योजना का नाम लिखकर पूछें।";
	static final String NO_MATCH_EN = "Sorry, I don't have verified information about this yet. "
			+ "Try asking with the scheme's name.";

	static final String DEGRADED_HI = "माफ़ कीजिए, मैं अभी जवाब नहीं लिख पाया। ये आधिकारिक लिंक देखें:";
	static final String DEGRADED_EN = "Sorry, I couldn't write an answer right now. Please see these official links:";

	static final String UNAVAILABLE_HI = "माफ़ कीजिए, सेवा अभी उपलब्ध नहीं है। कृपया थोड़ी देर बाद फिर कोशिश करें।";
	static final String UNAVAILABLE_EN = "Sorry, the service is temporarily unavailable. Please try again in a little while.";

	static final String TOO_LONG_HI = "आपका सवाल बहुत लंबा है। कृपया 500 अक्षरों से छोटा सवाल लिखें।";
	static final String TOO_LONG_EN = "Your question is too long. Please keep it under 500 characters.";

	private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd-MM-yyyy");
	/** "* item" or "- item" at the start of a line (Markdown lists from the model) become "• item". */
	private static final Pattern LIST_ITEM = Pattern.compile("(?m)^[ \\t]*[*-][ \\t]+");
	/** "**bold**" from the model becomes real bold. Runs on escaped text, within one line only. */
	private static final Pattern BOLD = Pattern.compile("\\*\\*([^*\\n]+?)\\*\\*");

	private AnswerFormatter() {
	}

	/** The reply for an /ask response, split into Telegram-sized messages. */
	public static List<String> format(AskResponse response, String lang) {
		boolean hi = "hi".equals(lang);
		if (AskResponse.NO_MATCH.equals(response.status())) {
			// Nothing found: no link either, because we have nothing verified to link to.
			return List.of(escape(hi ? NO_MATCH_HI : NO_MATCH_EN));
		}
		StringBuilder out = new StringBuilder();
		if (AskResponse.ANSWERED.equals(response.status()) && response.answer() != null) {
			out.append(answerHtml(response.answer()));
		}
		else {
			out.append(escape(hi ? DEGRADED_HI : DEGRADED_EN)); // degraded: the model failed, links still help
		}
		if (!response.sources().isEmpty()) {
			out.append("\n\n📚 ").append(hi ? "स्रोत:" : "Sources:");
			for (Source s : response.sources()) {
				out.append('\n').append(sourceLine(s, hi));
			}
		}
		for (Source s : response.sources()) {
			if (s.enrolment() != null) {
				out.append("\n\nℹ️ ").append(escape(s.schemeName())).append(": ")
						.append(escape(hi ? ENROLMENT_HI : ENROLMENT_EN));
			}
		}
		out.append("\n\n").append(escape(hi ? VERIFY_HI : VERIFY_EN));
		return split(out.toString(), TELEGRAM_MAX_CHARS);
	}

	public static String unavailable(String lang) {
		return escape("hi".equals(lang) ? UNAVAILABLE_HI : UNAVAILABLE_EN);
	}

	public static String tooLong(String lang) {
		return escape("hi".equals(lang) ? TOO_LONG_HI : TOO_LONG_EN);
	}

	/** Telegram's HTML mode needs exactly these three escaped. */
	static String escape(String text) {
		return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
	}

	private static String answerHtml(String answer) {
		String html = escape(answer.strip());
		html = LIST_ITEM.matcher(html).replaceAll("• ");
		return BOLD.matcher(html).replaceAll("<b>$1</b>");
	}

	private static String sourceLine(Source s, boolean hi) {
		String date = s.lastVerified() == null ? "" : " (" + (hi ? "जाँचा गया: " : "verified: ")
				+ DATE.format(s.lastVerified()) + ")";
		// Telegram turns the plain URL into a link by itself; escaping keeps "&" in query strings valid.
		return "[" + s.ref() + "] " + escape(s.schemeName()) + ": " + escape(s.url()) + date;
	}

	/**
	 * Splits text into parts of at most {@code limit} characters, preferring paragraph breaks, then line
	 * breaks. Tags we add never span lines, so a split at a line break never cuts a tag in half.
	 */
	static List<String> split(String text, int limit) {
		List<String> parts = new ArrayList<>();
		String rest = text;
		while (rest.length() > limit) {
			int cut = rest.lastIndexOf("\n\n", limit);
			if (cut <= 0) {
				cut = rest.lastIndexOf('\n', limit);
			}
			if (cut <= 0) {
				cut = safeHardCut(rest, limit); // one very long line: rare, the model is asked for ~120 words
			}
			parts.add(rest.substring(0, cut).strip());
			rest = rest.substring(cut).strip();
		}
		if (!rest.isEmpty()) {
			parts.add(rest);
		}
		return parts;
	}

	/** Cut at the limit, but not inside an escape like "&amp;". */
	private static int safeHardCut(String text, int limit) {
		int amp = text.lastIndexOf('&', limit - 1);
		if (amp >= 0 && text.indexOf(';', amp) >= limit) {
			return amp;
		}
		return limit;
	}
}
