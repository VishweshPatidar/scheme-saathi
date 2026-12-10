package com.schemesaathi.backend.bot;

import java.util.regex.Pattern;

/**
 * Hides Aadhaar-like and phone numbers before a question is sent to the AI provider or saved in query_log.
 * Example: "my aadhaar 1234 5678 9012, call 98765 43210" -> "my aadhaar [aadhaar], call [phone]".
 * Amounts like 6000 or 2,00,000 and dates are left alone: they are not 10 or 12 digits in a row.
 */
public final class PiiMasker {

	/** 12 digits, optionally in groups of 4 separated by a space or hyphen, not part of a longer number. */
	private static final Pattern AADHAAR = Pattern.compile("(?<!\\d)\\d{4}[ -]?\\d{4}[ -]?\\d{4}(?!\\d)");
	/** Indian mobile: optional +91/91/0, then 10 digits starting with 6-9 (also written "98765 43210"). */
	private static final Pattern PHONE = Pattern.compile("(?<![\\d+])(?:\\+?91[ -]?|0)?[6-9]\\d{4}[ -]?\\d{5}(?!\\d)");

	private PiiMasker() {
	}

	public static String mask(String text) {
		String masked = AADHAAR.matcher(text).replaceAll("[aadhaar]");
		return PHONE.matcher(masked).replaceAll("[phone]");
	}
}
