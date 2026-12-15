package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.transaction.CannotCreateTransactionException;

import com.schemesaathi.backend.limits.RateLimiter;
import com.schemesaathi.backend.log.QueryLogEntry;
import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.rag.AskRequest;
import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.AskResponse.Source;
import com.schemesaathi.backend.rag.RagClient;
import com.schemesaathi.backend.rag.RagUnavailableException;
import com.schemesaathi.backend.rag.Turn;
import com.schemesaathi.backend.telegram.TelegramApiException;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.CallbackQuery;
import com.schemesaathi.backend.telegram.dto.Chat;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;
import com.schemesaathi.backend.telegram.dto.User;
import com.schemesaathi.backend.user.Profile;
import com.schemesaathi.backend.user.ProfileRepository;
import com.schemesaathi.backend.user.UserRepository;

/** Mockito fakes for Telegram, rag-service and the DB: checks the routing decisions only. */
class UpdateRouterTest {

	private static final AskResponse ANSWER = new AskResponse(null, "answered", "hi", "साल में Rs. 6000/- [1]।",
			List.of(new Source(1, "pm-kisan", "PM-KISAN", "https://pmkisan.gov.in/", LocalDate.of(2026, 12, 5), null)),
			null, List.of(), Map.of("prompt_version", "v1"), Map.of(), Map.of("embed", 100, "total", 3000));

	private final TelegramClient telegram = mock(TelegramClient.class);
	private final RagClient rag = mock(RagClient.class);
	private final QueryLogRepository queryLog = mock(QueryLogRepository.class);
	private final UserRef userRef = new UserRef("test-secret-that-is-long-enough-123456");
	private final UserRepository users = mock(UserRepository.class);
	private final ProfileRepository profiles = mock(ProfileRepository.class);
	private final CommandHandler commands = mock(CommandHandler.class);
	private final ConversationMemory memory = new ConversationMemory(java.time.Duration.ofMinutes(30));
	private final RateLimiter limiter = mock(RateLimiter.class);
	private final UpdateRouter router = new UpdateRouter(telegram, rag, queryLog, userRef, users, profiles, commands,
			memory, limiter);

	/** Most tests are about a user who agreed and chose Hindi. */
	@BeforeEach
	void userHasAgreed() {
		when(users.touchConsentedUser(555)).thenReturn(Optional.of("hi"));
		when(profiles.find(555)).thenReturn(Profile.EMPTY);
		when(limiter.check(userRef.of(555))).thenReturn(RateLimiter.Decision.ALLOWED);
	}

	@Test
	void refusedQuestionGetsAFriendlyReasonAndIsNeitherAskedNorSaved() {
		when(limiter.userDailyLimit()).thenReturn(20);
		Map<RateLimiter.Decision, String> replies = Map.of(
				RateLimiter.Decision.GLOBAL_LIMIT, Messages.globalLimit("hi"),
				RateLimiter.Decision.USER_LIMIT, Messages.userLimit("hi", 20),
				RateLimiter.Decision.TOO_FAST, Messages.tooFast("hi"));

		replies.forEach((decision, reply) -> {
			when(limiter.check(userRef.of(555))).thenReturn(decision);
			router.handle(update("private", false, "PM Kisan kya hai?"));
			verify(telegram).sendMessage(555, reply);
		});

		verifyNoInteractions(rag, queryLog);
		assertThat(Messages.userLimit("hi", 20)).contains("20");
	}

	@Test
	void commandsAndButtonsWorkEvenWhenTheLimitIsReached() {
		when(limiter.check(anyString())).thenReturn(RateLimiter.Decision.USER_LIMIT);

		router.handle(update("private", false, "/help"));
		router.handle(tap("private", "lang:en"));

		verify(commands).handleCommand(555, 555, "hi", "/help");
		verify(commands).handleButton(555, 555, "lang:en");
		verifyNoInteractions(limiter);
	}

	@Test
	void limitCheckFailingMeansNoAiCall() {
		when(limiter.check(anyString())).thenThrow(new DataAccessResourceFailureException("db down"));

		router.handle(update("private", false, "PM Kisan kya hai?"));

		verify(telegram).sendMessage(555, Messages.UNAVAILABLE);
		verifyNoInteractions(rag);
	}

	@Test
	void secondQuestionCarriesTheFirstQuestionAndAnswer() {
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "PM Kisan kya hai?"));
		router.handle(update("private", false, "इसके लिए कौन से डाक्यूमेंट्स चाहिए?"));

		ArgumentCaptor<AskRequest> requests = ArgumentCaptor.forClass(AskRequest.class);
		verify(rag, times(2)).ask(requests.capture());
		assertThat(requests.getAllValues().get(0).history()).isEmpty();
		assertThat(requests.getAllValues().get(1).history())
				.containsExactly(Turn.user("PM Kisan kya hai?"), Turn.assistant(ANSWER.answer()));
	}

	@Test
	void failedAndNoMatchRepliesAreNotRemembered() {
		when(rag.ask(any())).thenThrow(new RagUnavailableException("rag_timeout", "slow"));
		router.handle(update("private", false, "PM Kisan kya hai?"));
		assertThat(memory.history(555)).isEmpty();

		org.mockito.Mockito.reset(rag);
		when(rag.ask(any())).thenReturn(new AskResponse(null, "no_match", "hi", null, List.of(), null, List.of(),
				Map.of(), Map.of(), Map.of()));
		router.handle(update("private", false, "butter chicken recipe"));
		assertThat(memory.history(555)).isEmpty();
	}

	@Test
	void savedProfileGoesToRagAndIntoTheQueryLog() {
		Profile farmer = new Profile("41-50", "farmer");
		when(profiles.find(555)).thenReturn(farmer);
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "पेंशन की कौन सी योजना है?"));

		verify(rag).ask(argThat(r -> farmer.equals(r.profile())));
		verify(queryLog).save(argThat(e -> farmer.equals(e.profile())));
	}

	@Test
	void withoutAProfileNothingIsSentAboutTheUser() {
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "पेंशन की कौन सी योजना है?"));

		verify(rag).ask(argThat(r -> r.profile() == null));
		verify(queryLog).save(argThat(e -> e.profile() == null));
	}

	@Test
	void withoutConsentEveryMessageGetsTheConsentQuestionAndNothingElseHappens() {
		when(users.touchConsentedUser(555)).thenReturn(Optional.empty());

		router.handle(update("private", false, "PM Kisan kya hai?"));
		router.handle(update("private", false, "/start"));
		router.handle(update("private", false, "/lang en"));
		router.handle(update("private", false, null)); // a photo

		verify(commands, times(4)).askConsent(555);
		verify(commands, never()).handleCommand(anyLong(), anyLong(), anyString(), anyString());
		verifyNoInteractions(rag, queryLog, profiles, telegram);
	}

	@Test
	void databaseDownMeansNoAnswerBecauseConsentIsUnknown() {
		when(users.touchConsentedUser(555)).thenThrow(new DataAccessResourceFailureException("db down"));

		router.handle(update("private", false, "PM Kisan kya hai?"));

		verify(telegram).sendMessage(555, Messages.UNAVAILABLE);
		verifyNoInteractions(rag, queryLog);
	}

	@Test
	void buttonTapStopsTheSpinnerAndGoesToTheCommandHandler() {
		router.handle(tap("private", "consent:hi"));

		verify(telegram).answerCallbackQuery("tap-1");
		verify(commands).handleButton(555, 555, "consent:hi");
	}

	@Test
	void buttonTapStillCountsWhenTheSpinnerCallFails() {
		doThrow(new TelegramApiException("answerCallbackQuery", 400, "query is too old")).when(telegram)
				.answerCallbackQuery(anyString());

		router.handle(tap("private", "consent:hi"));

		verify(commands).handleButton(555, 555, "consent:hi");
	}

	@Test
	void buttonTapWithDatabaseDownSaysUnavailable() {
		doThrow(new DataAccessResourceFailureException("db down")).when(commands)
				.handleButton(anyLong(), anyLong(), anyString());

		router.handle(tap("private", "consent:hi"));

		verify(telegram).sendMessage(555, Messages.UNAVAILABLE);
	}

	@Test
	void deleteFailingToStartATransactionSaysUnavailable() {
		doThrow(new CannotCreateTransactionException("db down")).when(commands)
				.handleButton(anyLong(), anyLong(), anyString());

		router.handle(tap("private", "delete:yes"));

		verify(telegram).sendMessage(555, Messages.UNAVAILABLE);
	}

	@Test
	void deleteWorksWithoutConsent() {
		when(users.touchConsentedUser(555)).thenReturn(Optional.empty());

		router.handle(update("private", false, "/delete"));

		verify(commands).askDelete(555, Optional.empty());
		verify(commands, never()).askConsent(anyLong());
	}

	@Test
	void ignoresButtonTapsInGroups() {
		router.handle(tap("group", "consent:hi"));

		verifyNoInteractions(telegram, commands);
	}

	@Test
	void savedLanguageWinsOverTheLanguageOfTheQuestion() {
		when(users.touchConsentedUser(555)).thenReturn(Optional.of("en"));
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "पीएम किसान क्या है?"));

		verify(rag).ask(argThat(r -> r.lang().equals("en")));
	}

	@Test
	void questionGoesToRagAndAnswerWithSourcesIsSent() {
		when(rag.ask(any())).thenReturn(ANSWER);

		router.handle(update("private", false, "PM Kisan kya hai?"));

		ArgumentCaptor<AskRequest> request = ArgumentCaptor.forClass(AskRequest.class);
		verify(rag).ask(request.capture());
		assertThat(request.getValue().question()).isEqualTo("PM Kisan kya hai?");
		assertThat(request.getValue().lang()).isEqualTo("hi"); // the saved language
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
		verify(rag).ask(argThat(r -> !r.question().contains("1234")));
	}

	@Test
	void ragDownGivesFriendlyMessageAndErrorRow() {
		when(rag.ask(any())).thenThrow(new RagUnavailableException("rag_unreachable", "connection refused"));

		router.handle(update("private", false, "What is PM Kisan?"));

		verify(telegram).sendHtml(555, AnswerFormatter.unavailable("hi"));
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

		verify(telegram).sendHtml(555, AnswerFormatter.tooLong("hi"));
		verifyNoInteractions(rag, queryLog);
	}

	@Test
	void commandsGoToTheCommandHandlerAndNotToRag() {
		router.handle(update("private", false, " /lang en"));

		verify(commands).handleCommand(555, 555, "hi", "/lang en");
		verifyNoInteractions(rag);
	}

	@Test
	void repliesWithHintForNonTextMessage() {
		router.handle(update("private", false, null));

		verify(telegram).sendMessage(555, Messages.textOnly("hi"));
		verify(rag, never()).ask(any());
	}

	@Test
	void ignoresGroupChats() {
		router.handle(update("group", false, "hello"));

		verifyNoInteractions(telegram, rag, users, commands);
	}

	@Test
	void ignoresMessagesFromBots() {
		router.handle(update("private", true, "hello"));

		verifyNoInteractions(telegram, rag, users, commands);
	}

	@Test
	void ignoresUpdatesWithoutMessage() {
		router.handle(Update.ofMessage(1, null));

		verifyNoInteractions(telegram, rag, users, commands);
	}

	private static Update update(String chatType, boolean fromBot, String text) {
		return Update.ofMessage(1, new Message(7, new Chat(555, chatType), new User(555, fromBot, "hi"), text));
	}

	private static Update tap(String chatType, String data) {
		Message botMessage = new Message(8, new Chat(555, chatType), new User(999, true, null), "consent text");
		return new Update(2, null, new CallbackQuery("tap-1", new User(555, false, "hi"), botMessage, data));
	}
}
