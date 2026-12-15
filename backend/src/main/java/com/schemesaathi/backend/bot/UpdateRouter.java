package com.schemesaathi.backend.bot;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Component;
import org.springframework.transaction.TransactionException;

import com.schemesaathi.backend.limits.RateLimiter;
import com.schemesaathi.backend.log.QueryLogEntry;
import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.rag.AskRequest;
import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.RagClient;
import com.schemesaathi.backend.rag.RagUnavailableException;
import com.schemesaathi.backend.telegram.TelegramApiException;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.CallbackQuery;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;
import com.schemesaathi.backend.user.Profile;
import com.schemesaathi.backend.user.ProfileRepository;
import com.schemesaathi.backend.user.UserRepository;

/**
 * Decides what to do with each incoming update. Nobody gets past the consent check: until a user has agreed,
 * every message except /delete gets the consent question, and nothing is stored or sent to the AI provider.
 *
 * <p>A text question from a user who agreed goes:
 * mask Aadhaar/phone -> check the limits -> rag-service /ask with the saved language, profile and recent turns -> format reply -> save query_log -> send.
 */
@Component
public class UpdateRouter {

	private static final Logger log = LoggerFactory.getLogger(UpdateRouter.class);

	/** Same limit as rag-service's AskRequest.question. */
	static final int MAX_QUESTION_CHARS = 500;

	private final TelegramClient telegram;
	private final RagClient rag;
	private final QueryLogRepository queryLog;
	private final UserRef userRef;
	private final UserRepository users;
	private final ProfileRepository profiles;
	private final CommandHandler commands;
	private final ConversationMemory memory;
	private final RateLimiter limiter;

	public UpdateRouter(TelegramClient telegram, RagClient rag, QueryLogRepository queryLog, UserRef userRef,
			UserRepository users, ProfileRepository profiles, CommandHandler commands,
			ConversationMemory memory, RateLimiter limiter) {
		this.telegram = telegram;
		this.rag = rag;
		this.queryLog = queryLog;
		this.userRef = userRef;
		this.users = users;
		this.profiles = profiles;
		this.commands = commands;
		this.memory = memory;
		this.limiter = limiter;
	}

	public void handle(Update update) {
		if (update.callbackQuery() != null) {
			handleButton(update.callbackQuery());
		}
		else if (update.message() != null) {
			handleMessage(update.message());
		}
		// anything else (e.g. an edit): nothing to do
	}

	private void handleMessage(Message message) {
		if (message.chat() == null || !message.chat().isPrivate()) {
			return; // one-to-one chats only; stay silent if someone adds the bot to a group
		}
		if (message.from() != null && message.from().isBot()) {
			return;
		}
		long chatId = message.chat().id();
		// In a private chat the user id equals the chat id; prefer the sender id when Telegram sends it.
		long userId = message.from() != null ? message.from().id() : chatId;
		String text = message.text() == null ? "" : message.text().strip();
		withDatabase(chatId, () -> {
			Optional<String> lang = users.touchConsentedUser(userId);
			if (lang.isEmpty() && CommandHandler.isDelete(text)) {
				commands.askDelete(chatId, lang); // nobody has to agree first just to get their data deleted
			}
			else if (lang.isEmpty()) {
				commands.askConsent(chatId);
			}
			else if (text.isEmpty()) {
				telegram.sendMessage(chatId, Messages.textOnly(lang.get()));
			}
			else if (text.startsWith("/")) {
				commands.handleCommand(chatId, userId, lang.get(), text);
			}
			else {
				answer(chatId, userId, lang.get(), text);
			}
		});
	}

	private void handleButton(CallbackQuery tap) {
		if (tap.from() == null || (tap.message() != null && tap.message().chat() != null
				&& !tap.message().chat().isPrivate())) {
			return;
		}
		stopSpinner(tap.id());
		long userId = tap.from().id(); // also the chat id: the bot only sends buttons in private chats
		withDatabase(userId, () -> commands.handleButton(userId, userId, tap.data()));
	}

	/**
	 * If the database is down we cannot know whether the user agreed, so the safe choice is to not answer at all:
	 * the question must not reach the AI provider without consent.
	 */
	private void withDatabase(long chatId, Runnable action) {
		try {
			action.run();
		}
		catch (DataAccessException | TransactionException e) { // the second: no connection to start a transaction
			log.error("database unavailable while handling an update: {}", e.getClass().getSimpleName());
			telegram.sendMessage(chatId, Messages.UNAVAILABLE);
		}
	}

	private void answer(long chatId, long userId, String lang, String text) {
		long start = System.nanoTime();
		String question = PiiMasker.mask(text); // before anything leaves this method: provider, DB, logs
		if (question.length() > MAX_QUESTION_CHARS) {
			telegram.sendHtml(chatId, AnswerFormatter.tooLong(lang));
			return;
		}
		String ref = userRef.of(userId);
		RateLimiter.Decision decision = limiter.check(ref);
		if (decision != RateLimiter.Decision.ALLOWED) {
			// Not saved in query_log: it used no AI quota, and a saved row would count against the user.
			log.info("qa.refused reason={}", decision);
			telegram.sendMessage(chatId, refusal(decision, lang));
			return;
		}
		showTyping(chatId);

		Profile saved = profiles.find(userId);
		Profile profile = saved.hasAnswers() ? saved : null;
		UUID requestId = UUID.randomUUID();
		List<String> replies;
		QueryLogEntry entry;
		try {
			AskResponse r = rag.ask(new AskRequest(requestId, question, lang, profile, memory.history(userId)));
			replies = AnswerFormatter.format(r, lang);
			if (AskResponse.ANSWERED.equals(r.status()) && r.answer() != null) {
				memory.remember(userId, question, r.answer());
			}
			entry = new QueryLogEntry(requestId, ref, lang, question, profile, r.status(), r.answer(),
					r.retrieved(), r.sources(), r.groundingWarnings(), r.model(), r.usage(), timings(r.timingsMs(), start), null);
		}
		catch (RagUnavailableException e) {
			// Details go to the log only; the user gets a friendly sentence, never a stack trace.
			log.warn("rag unavailable request_id={} reason={} detail={}", requestId, e.reason(), e.getMessage());
			replies = List.of(AnswerFormatter.unavailable(lang));
			entry = new QueryLogEntry(requestId, ref, lang, question, profile, "error", null, null, null, null, null, null,
					timings(Map.of(), start), e.reason());
		}
		saveQuietly(entry);
		// One line per question, without the question text or user_ref: /delete cannot reach these log lines. The
		// request_id leads to the query_log row for as long as that row exists.
		log.info("qa.completed request_id={} lang={} status={} warnings={} timings_ms={}",
				requestId, lang, entry.status(), entry.groundingWarnings(), entry.timingsMs());
		for (String reply : replies) {
			telegram.sendHtml(chatId, reply);
		}
	}

	private String refusal(RateLimiter.Decision decision, String lang) {
		return switch (decision) {
			case GLOBAL_LIMIT -> Messages.globalLimit(lang);
			case USER_LIMIT -> Messages.userLimit(lang, limiter.userDailyLimit());
			case TOO_FAST -> Messages.tooFast(lang);
			case ALLOWED -> throw new IllegalArgumentException("not a refusal");
		};
	}

	/** rag-service's own timings, its total renamed to rag_total, plus the backend's total. */
	private static Map<String, Integer> timings(Map<String, Integer> rag, long start) {
		Map<String, Integer> all = new LinkedHashMap<>(rag);
		Integer ragTotal = all.remove("total");
		if (ragTotal != null) {
			all.put("rag_total", ragTotal);
		}
		all.put("total", (int) ((System.nanoTime() - start) / 1_000_000));
		return all;
	}

	private void stopSpinner(String callbackQueryId) {
		try {
			telegram.answerCallbackQuery(callbackQueryId);
		}
		catch (TelegramApiException e) {
			log.debug("answerCallbackQuery failed: {}", e.getMessage()); // e.g. the tap is too old; still handle it
		}
	}

	private void showTyping(long chatId) {
		try {
			telegram.sendChatAction(chatId, "typing");
		}
		catch (TelegramApiException e) {
			log.debug("typing indicator failed: {}", e.getMessage()); // cosmetic only; carry on
		}
	}

	/** A broken log write must not cost the user their answer. */
	private void saveQuietly(QueryLogEntry entry) {
		try {
			queryLog.save(entry);
		}
		catch (RuntimeException e) {
			log.error("query_log write failed request_id={}: {}", entry.requestId(), e.toString());
		}
	}
}
