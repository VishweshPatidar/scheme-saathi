package com.schemesaathi.backend.rag;

/** rag-service could not give an answer: down, timed out, or replied with an error. The user gets a friendly text. */
public class RagUnavailableException extends RuntimeException {

	private final String reason;

	public RagUnavailableException(String reason, String message) {
		super(message);
		this.reason = reason;
	}

	/** Short code for query_log.error, e.g. "rag_timeout", "rag_http_503". */
	public String reason() {
		return reason;
	}
}
