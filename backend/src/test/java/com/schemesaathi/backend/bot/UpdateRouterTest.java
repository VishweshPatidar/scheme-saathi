package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import com.schemesaathi.backend.log.QueryLogEntry;
import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.rag.AskRequest;
import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.AskResponse.Source;
import com.schemesaathi.backend.rag.RagClient;
import com.schemesaathi.backend.rag.RagUnavailableException;
import com.schemesaathi.backend.telegram.TelegramApiException;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.Chat;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;
import com.schemesaathi.backend.telegram.dto.User;

/** Mockito fakes for Telegram, rag-service and the DB: checks the routing decisions only. */
class UpdateRouterTest {

	private static final AskResponse ANSWER = new AskResponse(null, "answered", "hi", "साल में Rs. 6000/- [1]।",
			List.of(new Source(1, "pm-kisan", "PM-KISAN", "https://pmkisan.gov.in/", LocalDate.of(2026, 12, 5), null)),
			null, List.of(), Map.of("prompt_version", "v1"), Map.of(), Map.of("embed", 100, "total", 3000));

	private final TelegramClient telegram = mock(TelegramClient.class);
	private final RagClient rag = mock(RagClient.class);
	private final QueryLogRepository queryLog = mock(QueryLogRepository.class);
	private final UserRef userRef = new UserRef("test-secret-that-is-long-enough-123456");
	private final UpdateRouter router = new UpdateRouter(telegram, rag, queryLog, userRef);

	@Test
	void questionGoesToRagAndAnswerWithSourcesIsSent() {
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "PM Kisan kya hai?"));

		ArgumentCaptor<AskRequest> request = ArgumentCaptor.forClass(AskRequest.class);
		verify(rag).ask(request.capture());
		assertThat(request.getValue().question()).isEqualTo("PM Kisan kya hai?");
		assertThat(request.getValue().lang()).isEqualTo("hi"); // Hinglish
		verify(telegram).sendChatAction(555, "typing");
		verify(telegram).sendHtml(eq(555L), contains("https://pmkisan.gov.in/"));
	}

	@Test
	void queryLogGetsMaskedQuestionHmacRefAndTimings() {
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "PM Kisan kya hai? aadhaar 1234 5678 9012"));

		ArgumentCaptor<QueryLogEntry> entry = ArgumentCaptor.forClass(QueryLogEntry.class);
		verify(queryLog).save(entry.capture());
		QueryLogEntry e = entry.getValue();
		assertThat(e.question()).isEqualTo("PM Kisan kya hai? aadhaar [aadhaar]");
		assertThat(e.userRef()).isEqualTo(userRef.of(555)).doesNotContain("555");
		assertThat(e.status()).isEqualTo("answered");
		assertThat(e.timingsMs()).containsKeys("embed", "rag_total", "total");
		// the masked text is also what went to rag-service (and so to the AI provider)
		verify(rag).ask(org.mockito.ArgumentMatchers.argThat(r -> !r.question().contains("1234")));
	}

	@Test
	void ragDownGivesFriendlyMessageAndErrorRow() {
		when(rag.ask(any())).thenThrow(new RagUnavailableException("rag_unreachable", "connection refused"));

		router.handle(update("private", false, "What is PM Kisan?"));

		verify(telegram).sendHtml(555, AnswerFormatter.unavailable("en"));
		ArgumentCaptor<QueryLogEntry> entry = ArgumentCaptor.forClass(QueryLogEntry.class);
		verify(queryLog).save(entry.capture());
		assertThat(entry.getValue().status()).isEqualTo("error");
		assertThat(entry.getValue().error()).isEqualTo("rag_unreachable");
	}

	@Test
	void brokenQueryLogStillSendsTheAnswer() {
		when(rag.ask(any())).thenReturn(ANSWER);
		doThrow(new RuntimeException("db down")).when(queryLog).save(any());

		router.handle(update("private", false, "PM Kisan kya hai?"));

		verify(telegram).sendHtml(eq(555L), contains("PM-KISAN"));
	}

	@Test
	void failedTypingIndicatorDoesNotStopTheAnswer() {
		when(rag.ask(any())).thenReturn(ANSWER);
		doThrow(new TelegramApiException("sendChatAction", 0, "network error")).when(telegram)
				.sendChatAction(anyLong(), anyString());

		router.handle(update("private", false, "PM Kisan kya hai?"));

		verify(telegram).sendHtml(eq(555L), contains("PM-KISAN"));
	}

	@Test
	void tooLongQuestionGetsHintAndNoRagCall() {
		router.handle(update("private", false, "a".repeat(501)));

		verify(telegram).sendHtml(555, AnswerFormatter.tooLong("en"));
		verifyNoInteractions(rag, queryLog);
	}

	@Test
	void commandsGetWelcomeAndNoRagCall() {
		router.handle(update("private", false, "/start"));

		verify(telegram).sendMessage(555, UpdateRouter.COMMAND_REPLY);
		verifyNoInteractions(rag);
	}

	@Test
	void repliesWithHintForNonTextMessage() {
		router.handle(update("private", false, null));

		verify(telegram).sendMessage(555, UpdateRouter.TEXT_ONLY_REPLY);
		verify(rag, never()).ask(any());
	}

	@Test
	void ignoresGroupChats() {
		router.handle(update("group", false, "hello"));

		verifyNoInteractions(telegram, rag);
	}

	@Test
	void ignoresMessagesFromBots() {
		router.handle(update("private", true, "hello"));

		verifyNoInteractions(telegram, rag);
	}

	@Test
	void ignoresUpdatesWithoutMessage() {
		router.handle(new Update(1, null));

		verifyNoInteractions(telegram, rag);
	}

	private static Update update(String chatType, boolean fromBot, String text) {
		return new Update(1, new Message(7, new Chat(555, chatType), new User(555, fromBot, "hi"), text));
	}
}
