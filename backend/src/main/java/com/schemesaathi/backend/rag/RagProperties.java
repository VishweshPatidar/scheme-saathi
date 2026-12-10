package com.schemesaathi.backend.rag;

import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where rag-service runs and how long to wait for it, from {@code saathi.rag.*} (env RAG_BASE_URL, RAG_TIMEOUT_MS).
 *
 * @param timeout how long one /ask may take. Real answers take 3-11 s; one model retry inside rag-service can
 *                push that past 25 s, so the default is 40 s. S5.4 tunes all timeouts together.
 */
@ConfigurationProperties("saathi.rag")
public record RagProperties(
		@DefaultValue("http://localhost:8000") String baseUrl,
		@DefaultValue("40s") Duration timeout) {
}
