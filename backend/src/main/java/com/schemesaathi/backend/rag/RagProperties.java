package com.schemesaathi.backend.rag;

import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where rag-service runs and how long to wait for it, from {@code saathi.rag.*} (env RAG_BASE_URL, RAG_TIMEOUT_MS).
 *
 * @param timeout how long one /ask may take. Keep it a few seconds above rag-service's ASK_DEADLINE_S (30 s), so
 *                rag-service always finishes first and can still send official links when the model is slow.
 */
@ConfigurationProperties("saathi.rag")
public record RagProperties(
		@DefaultValue("http://localhost:8000") String baseUrl,
		@DefaultValue("35s") Duration timeout) {
}
