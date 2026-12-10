package com.schemesaathi.backend.rag;

import java.util.UUID;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Body of {@code POST /ask} (see rag-service/app/models.py). Profile and history come in Phase 5.
 *
 * @param requestId generated here, so the backend log, rag-service log and query_log row share one id
 * @param question  already masked by {@code PiiMasker}
 * @param lang      "hi" or "en", from {@code LanguageDetector}
 */
public record AskRequest(@JsonProperty("request_id") UUID requestId, String question, String lang) {
}
