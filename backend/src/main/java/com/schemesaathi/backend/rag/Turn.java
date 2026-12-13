package com.schemesaathi.backend.rag;

/**
 * One earlier message in the conversation, sent to rag-service as history.
 *
 * @param role "user" or "assistant"
 * @param text the masked question, or the answer text without sources (rag-service accepts at most 2000 characters)
 */
public record Turn(String role, String text) {

	static final int MAX_CHARS = 2000;

	public static Turn user(String text) {
		return new Turn("user", cut(text));
	}

	public static Turn assistant(String text) {
		return new Turn("assistant", cut(text));
	}

	private static String cut(String text) {
		return text.length() <= MAX_CHARS ? text : text.substring(0, MAX_CHARS);
	}
}
