package com.schemesaathi.backend.rag;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Reply of {@code POST /ask}. Unknown fields are ignored, so rag-service can add fields without breaking us.
 *
 * @param status "answered", "no_match" or "degraded" (the model failed: no answer, but sources)
 * @param answer null unless answered
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record AskResponse(
		@JsonProperty("request_id") UUID requestId,
		String status,
		String lang,
		String answer,
		List<Source> sources,
		List<RetrievedChunk> retrieved,
		@JsonProperty("grounding_warnings") List<String> groundingWarnings,
		Map<String, String> model,
		Map<String, Integer> usage,
		@JsonProperty("timings_ms") Map<String, Integer> timingsMs) {

	public static final String ANSWERED = "answered";
	public static final String NO_MATCH = "no_match";
	public static final String DEGRADED = "degraded";

	/** Null-safe lists, so callers never need null checks. */
	public AskResponse {
		sources = sources == null ? List.of() : sources;
		retrieved = retrieved == null ? List.of() : retrieved;
		groundingWarnings = groundingWarnings == null ? List.of() : groundingWarnings;
		model = model == null ? Map.of() : model;
		usage = usage == null ? Map.of() : usage;
		timingsMs = timingsMs == null ? Map.of() : timingsMs;
	}

	/** A scheme the answer cites. Name, URL and date come from the verified data file, never from the model. */
	@JsonIgnoreProperties(ignoreUnknown = true)
	public record Source(
			int ref,
			@JsonProperty("scheme_id") String schemeId,
			@JsonProperty("scheme_name") String schemeName,
			String url,
			@JsonProperty("last_verified") LocalDate lastVerified,
			Enrolment enrolment) {
	}

	/** Present when the official site suggests new applications may not be accepted. */
	@JsonIgnoreProperties(ignoreUnknown = true)
	public record Enrolment(String status, String evidence) {
	}

	@JsonIgnoreProperties(ignoreUnknown = true)
	public record RetrievedChunk(
			@JsonProperty("chunk_id") long chunkId,
			@JsonProperty("scheme_id") String schemeId,
			String section,
			double score,
			@JsonProperty("content_hash") String contentHash) {
	}
}
