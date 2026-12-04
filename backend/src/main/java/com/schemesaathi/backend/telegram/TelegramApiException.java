package com.schemesaathi.backend.telegram;

/**
 * A failed Bot API call. The message names only the method, status and Telegram's own
 * description. It never includes the request URL, because that URL contains the bot token.
 * For the same reason the original exception is not attached as the cause.
 */
public class TelegramApiException extends RuntimeException {

	private final String method;
	private final int status;

	/** @param status HTTP status, or 0 when no response arrived (network error, timeout) */
	public TelegramApiException(String method, int status, String description) {
		super("Telegram " + method + " failed: status=" + status
				+ (description == null ? "" : ", " + description));
		this.method = method;
		this.status = status;
	}

	public String method() {
		return method;
	}

	public int status() {
		return status;
	}
}
