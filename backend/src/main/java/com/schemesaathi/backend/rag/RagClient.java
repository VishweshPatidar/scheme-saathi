package com.schemesaathi.backend.rag;

import java.net.http.HttpTimeoutException;

import org.springframework.http.MediaType;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

/**
 * Calls rag-service's {@code POST /ask}. Every failure becomes {@link RagUnavailableException}, so the caller
 * handles one exception type. No retry here yet (S5.4 adds one retry on connect errors only): retrying after a
 * timeout would spend the model quota twice for one question.
 */
public class RagClient {

	private final RestClient rest;

	/** @param rest a RestClient whose base URL is rag-service, e.g. http://rag-service:8000 */
	public RagClient(RestClient rest) {
		this.rest = rest;
	}

	public AskResponse ask(AskRequest request) {
		AskResponse response;
		try {
			response = rest.post()
					.uri("/ask")
					.contentType(MediaType.APPLICATION_JSON)
					.body(request)
					.retrieve()
					.body(AskResponse.class);
		}
		catch (RestClientResponseException e) {
			// e.g. 503 {"error":"embedding_unavailable"} when the embedding quota is used up
			throw new RagUnavailableException("rag_http_" + e.getStatusCode().value(),
					"rag-service replied HTTP " + e.getStatusCode().value() + ": " + e.getResponseBodyAsString());
		}
		catch (ResourceAccessException e) {
			boolean timeout = e.getCause() instanceof HttpTimeoutException;
			throw new RagUnavailableException(timeout ? "rag_timeout" : "rag_unreachable",
					"rag-service " + (timeout ? "timed out" : "unreachable") + " (" + e.getMostSpecificCause() + ")");
		}
		catch (RestClientException e) {
			throw new RagUnavailableException("rag_bad_reply", "rag-service reply could not be read: " + e.getMessage());
		}
		if (response == null || response.status() == null) {
			throw new RagUnavailableException("rag_bad_reply", "rag-service sent an empty reply");
		}
		return response;
	}
}
