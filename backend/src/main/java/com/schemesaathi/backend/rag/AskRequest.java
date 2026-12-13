package com.schemesaathi.backend.rag;

import java.util.List;
import java.util.UUID;

import com.fasterxml.jackson.annotation.JsonProperty;

import com.schemesaathi.backend.user.Profile;

/**
 * Body of {@code POST /ask} (see rag-service/app/models.py). The history lets rag-service understand follow-up questions.
 *
 * @param requestId generated here, so the backend log, rag-service log and query_log row share one id
 * @param question  already masked by {@code PiiMasker}
 * @param lang      "hi" or "en", the language the user saved
 * @param history   the last turns from {@code ConversationMemory}, oldest first; empty for a new conversation
 * @param profile   age group and occupation from /profile, or null. rag-service puts it into the AI prompt
 */
public record AskRequest(@JsonProperty("request_id") UUID requestId, String question, String lang, Profile profile,
		List<Turn> history) {
}
