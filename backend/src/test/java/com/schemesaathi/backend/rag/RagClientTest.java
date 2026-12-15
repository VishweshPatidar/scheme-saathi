package com.schemesaathi.backend.rag;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withException;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import java.net.ConnectException;
import java.net.ServerSocket;
import java.net.http.HttpTimeoutException;
import java.time.Duration;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.json.JsonCompareMode;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import com.schemesaathi.backend.user.Profile;

/** MockRestServiceServer plays rag-service: no network, no Python needed. Like WireMock, but built into Spring. */
class RagClientTest {

	private static final UUID ID = UUID.fromString("11111111-2222-3333-4444-555555555555");

	private final RestClient.Builder builder = RestClient.builder().baseUrl("http://rag:8000");
	private final MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
	private final RagClient client = new RagClient(builder.build(), Duration.ZERO);

	@AfterEach
	void verifyAllRequestsMade() {
		server.verify();
	}

	@Test
	void sendsQuestionAndReadsAnswerWithSources() {
		server.expect(requestTo("http://rag:8000/ask"))
				.andExpect(method(HttpMethod.POST))
				.andExpect(jsonPath("$.request_id").value(ID.toString()))
				.andExpect(jsonPath("$.question").value("PM Kisan kya hai?"))
				.andExpect(jsonPath("$.lang").value("hi"))
				.andRespond(withSuccess("""
						{"request_id":"11111111-2222-3333-4444-555555555555","status":"answered","lang":"hi",
						 "answer":"पीएम-किसान ... [1]",
						 "sources":[{"ref":1,"scheme_id":"pm-kisan","scheme_name":"PM-KISAN",
						   "url":"https://pmkisan.gov.in/","last_verified":"2026-12-05",
						   "enrolment":{"status":"uncertain","evidence":"Target achieved"}}],
						 "retrieved":[{"chunk_id":12,"scheme_id":"pm-kisan","section":"benefits","score":0.81,
						   "content_hash":"sha256:x"}],
						 "grounding_warnings":["no_citation"],
						 "model":{"llm":"m","embedding":"e","prompt_version":"v1"},
						 "usage":{"prompt_tokens":500,"completion_tokens":40},
						 "timings_ms":{"embed":100,"total":3000},
						 "some_future_field":true}
						""", MediaType.APPLICATION_JSON));

		AskResponse r = client.ask(new AskRequest(ID, "PM Kisan kya hai?", "hi", null, List.of()));

		assertThat(r.status()).isEqualTo(AskResponse.ANSWERED);
		assertThat(r.sources()).singleElement().satisfies(s -> {
			assertThat(s.url()).isEqualTo("https://pmkisan.gov.in/");
			assertThat(s.lastVerified()).isEqualTo(LocalDate.of(2026, 12, 5));
			assertThat(s.enrolment().evidence()).isEqualTo("Target achieved");
		});
		assertThat(r.retrieved()).singleElement().extracting(AskResponse.RetrievedChunk::chunkId).isEqualTo(12L);
		assertThat(r.groundingWarnings()).containsExactly("no_citation");
		assertThat(r.timingsMs()).containsEntry("total", 3000);
	}

	@Test
	void profileAndHistoryAreSentWithExactlyTheFieldsRagServiceKnows() {
		// rag-service refuses unknown fields with HTTP 422, so an extra one would break every question.
		server.expect(requestTo("http://rag:8000/ask"))
				.andExpect(content().json("""
						{"request_id":"%s","question":"q","lang":"en","profile":{"age_band":"41-50"},
						 "history":[{"role":"user","text":"PM Kisan kya hai?"},{"role":"assistant","text":"..."}]}
						""".formatted(ID), JsonCompareMode.STRICT))
				.andRespond(withSuccess("{\"status\":\"no_match\"}", MediaType.APPLICATION_JSON));

		client.ask(new AskRequest(ID, "q", "en", new Profile("41-50", null),
				List.of(Turn.user("PM Kisan kya hai?"), Turn.assistant("..."))));

		server.verify();
	}

	@Test
	void http503BecomesRagUnavailable() {
		server.expect(requestTo("http://rag:8000/ask"))
				.andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE).contentType(MediaType.APPLICATION_JSON)
						.body("{\"error\":\"embedding_unavailable\"}"));

		assertThatThrownBy(() -> client.ask(new AskRequest(ID, "q", "en", null, List.of())))
				.isInstanceOfSatisfying(RagUnavailableException.class, e -> {
					assertThat(e.reason()).isEqualTo("rag_http_503");
					assertThat(e.getMessage()).contains("embedding_unavailable");
				});
	}

	@Test
	void timeoutBecomesRagTimeout() {
		server.expect(requestTo("http://rag:8000/ask"))
				.andRespond(withException(new HttpTimeoutException("request timed out")));

		assertThatThrownBy(() -> client.ask(new AskRequest(ID, "q", "en", null, List.of())))
				.isInstanceOfSatisfying(RagUnavailableException.class,
						e -> assertThat(e.reason()).isEqualTo("rag_timeout"));
	}

	@Test
	void refusedConnectionIsTriedOnceMore() {
		server.expect(requestTo("http://rag:8000/ask")).andRespond(withException(new ConnectException("refused")));
		server.expect(requestTo("http://rag:8000/ask"))
				.andRespond(withSuccess("{\"status\":\"no_match\"}", MediaType.APPLICATION_JSON));

		assertThat(client.ask(new AskRequest(ID, "q", "en", null, List.of())).status()).isEqualTo("no_match");
	}

	/** The mock above throws what we tell it to. These two use real sockets, to see what Java really throws. */
	@Test
	void nothingListeningIsReportedAsUnreachable() throws Exception {
		int closedPort;
		try (ServerSocket s = new ServerSocket(0)) {
			closedPort = s.getLocalPort();
		}
		RagClient real = new RagConfig().ragClient(new RagProperties("http://localhost:" + closedPort, Duration.ofSeconds(5)));

		assertThatThrownBy(() -> real.ask(new AskRequest(ID, "q", "en", null, List.of())))
				.isInstanceOfSatisfying(RagUnavailableException.class,
						e -> assertThat(e.reason()).isEqualTo("rag_unreachable"));
	}

	/** In Docker, the name "rag-service" no longer exists while that container is stopped. */
	@Test
	void unknownHostNameIsReportedAsUnreachable() {
		RagClient real = new RagConfig().ragClient(new RagProperties("http://rag-service.invalid:8000", Duration.ofSeconds(5)));

		assertThatThrownBy(() -> real.ask(new AskRequest(ID, "q", "en", null, List.of())))
				.isInstanceOfSatisfying(RagUnavailableException.class,
						e -> assertThat(e.reason()).isEqualTo("rag_unreachable"));
	}

	@Test
	void slowReplyIsATimeoutAndIsNotAskedAgain() throws Exception {
		try (ServerSocket silent = new ServerSocket(0)) { // accepts the connection but never replies
			RagClient real = new RagConfig()
					.ragClient(new RagProperties("http://localhost:" + silent.getLocalPort(), Duration.ofMillis(500)));

			assertThatThrownBy(() -> real.ask(new AskRequest(ID, "q", "en", null, List.of())))
					.isInstanceOfSatisfying(RagUnavailableException.class,
							e -> assertThat(e.reason()).isEqualTo("rag_timeout"));

			silent.setSoTimeout(1500); // longer than the 1 s pause before a retry
			silent.accept().close(); // the one question
			assertThatThrownBy(silent::accept).isInstanceOf(java.net.SocketTimeoutException.class); // and no second
		}
	}

	@Test
	void connectionRefusedTwiceBecomesRagUnreachable() {
		server.expect(requestTo("http://rag:8000/ask")).andRespond(withException(new ConnectException("refused")));
		server.expect(requestTo("http://rag:8000/ask")).andRespond(withException(new ConnectException("refused")));

		assertThatThrownBy(() -> client.ask(new AskRequest(ID, "q", "en", null, List.of())))
				.isInstanceOfSatisfying(RagUnavailableException.class,
						e -> assertThat(e.reason()).isEqualTo("rag_unreachable"));
	}
}
