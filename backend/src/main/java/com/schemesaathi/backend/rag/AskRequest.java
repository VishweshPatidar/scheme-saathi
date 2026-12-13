package com.schemesaathi.backend.rag;

import java.util.UUID;

import com.fasterxml.jackson.annotation.JsonProperty;

import com.schemesaathi.backend.user.Profile;

/**
 * Body of {@code POST /ask} (see rag-service/app/models.py). History comes in S5.3.
 *
 * @param requestId generated here, so the backend log, rag-service log and query_log row share one id
 * @param question  already masked by {@code PiiMasker}
 * @param lang      "hi" or "en", the language the user saved
 * @param profile   age group and occupation from /profile, or null. rag-service puts it into the AI prompt
 */
public record AskRequest(@JsonProperty("request_id") UUID requestId, String question, String lang, Profile profile) {
}
