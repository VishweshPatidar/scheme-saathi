package com.schemesaathi.backend.log;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import com.schemesaathi.backend.user.Profile;

/**
 * One row of {@code query_log}: what was asked (masked), what came back, and how long it took.
 * The JSON-ish fields (sources, retrieved...) are stored as jsonb.
 *
 * @param profile what the user told us with /profile when they asked, null if nothing
 * @param userRef from {@link UserRef}, never the raw Telegram id
 * @param status  "answered", "no_match", "degraded", or "error" when rag-service failed
 * @param error   short reason such as "rag_timeout", null on success
 */
public record QueryLogEntry(
		UUID requestId,
		String userRef,
		String lang,
		String question,
		Profile profile,
		String status,
		String answer,
		List<?> retrieved,
		List<?> sources,
		List<String> groundingWarnings,
		Map<String, ?> model,
		Map<String, ?> usage,
		Map<String, ?> timingsMs,
		String error) {
}
