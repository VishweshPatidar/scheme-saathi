package com.schemesaathi.backend.rag;

import java.net.ConnectException;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpTimeoutException;
import java.time.Duration;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

/**
 * Calls rag-service's {@code POST /ask}. Every failure becomes {@link RagUnavailableException}, so the caller
 * handles one exception type.
 *
 * <p>One retry, and only if no connection could be made (e.g. rag-service is restarting): then the question never
 * arrived. After a timeout it did arrive, and asking again would spend the model quota twice for one question.
 */
public class RagClient {

	private static final String UNREACHABLE = "rag_unreachable";

	private static final Logger log = LoggerFactory.getLogger(RagClient.class);

	private final RestClient rest;
	private final Duration retryPause;

	/**
	 * @param rest       a RestClient whose base URL is rag-service, e.g. http://rag-service:8000
	 * @param retryPause how long to wait before the one retry
	 */
	public RagClient(RestClient rest, Duration retryPause) {
		this.rest = rest;
		this.retryPause = retryPause;
	}

	public AskResponse ask(AskRequest request) {
		try {
			return askOnce(request);
		}
		catch (RagUnavailableException e) {
			if (!UNREACHABLE.equals(e.reason())) {
				throw e;
			}
			log.warn("rag-service unreachable request_id={}, trying once more", request.requestId());
			try {
				Thread.sleep(retryPause);
			}
			catch (InterruptedException stop) { // the app is shutting down
				Thread.currentThread().interrupt();
				throw e;
			}
			return askOnce(request);
		}
	}

	private AskResponse askOnce(AskRequest request) {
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
			Throwable cause = e.getCause();
			// HttpConnectTimeoutException is a kind of HttpTimeoutException, so it must be checked first.
			String reason = cause instanceof ConnectException || cause instanceof HttpConnectTimeoutException ? UNREACHABLE
					: cause instanceof HttpTimeoutException ? "rag_timeout"
					: "rag_connection_lost"; // broke off half-way: the question may have arrived, so no retry
			throw new RagUnavailableException(reason, "rag-service call failed (" + e.getMostSpecificCause() + ")");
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
