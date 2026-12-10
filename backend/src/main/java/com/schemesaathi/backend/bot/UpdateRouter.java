package com.schemesaathi.backend.bot;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.log.QueryLogEntry;
import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.rag.AskRequest;
import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.RagClient;
import com.schemesaathi.backend.rag.RagUnavailableException;
import com.schemesaathi.backend.telegram.TelegramApiException;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;

/**
 * Decides what to do with each incoming update. A text question goes:
 * mask Aadhaar/phone -> detect language -> rag-service /ask -> format reply -> save query_log -> send.
 * Commands (/start, /lang, /delete...) get real handlers in Phase 5.
 */
@Component
public class UpdateRouter {

	private static final Logger log = LoggerFactory.getLogger(UpdateRouter.class);

	/** Same limit as rag-service's AskRequest.question. */
	static final int MAX_QUESTION_CHARS = 500;

	static final String TEXT_ONLY_REPLY =
			"मुझे अभी सिर्फ़ टेक्स्ट संदेश समझ आते हैं।\nFor now I can only read text messages.";

	/** Reply to any /command until S5.1, so /start (sent when a user first opens the bot) doesn't spend quota. */
	static final String COMMAND_REPLY = """
			नमस्ते! मैं सरकारी योजनाओं के बारे में आपके सवालों के जवाब देता हूँ। अपना सवाल लिखें, जैसे: "पीएम किसान में कितना पैसा मिलता है?"
			Hi! Ask me about Indian government schemes, for example: "How much does PM-KISAN pay?\"""";

	private final TelegramClient telegram;
	private final RagClient rag;
	private final QueryLogRepository queryLog;
	private final UserRef userRef;

	public UpdateRouter(TelegramClient telegram, RagClient rag, QueryLogRepository queryLog, UserRef userRef) {
		this.telegram = telegram;
		this.rag = rag;
		this.queryLog = queryLog;
		this.userRef = userRef;
	}

	public void handle(Update update) {
		Message message = update.message();
		if (message == null || message.chat() == null) {
			return; // not a new message (e.g. an edit); nothing to do
		}
		if (!message.chat().isPrivate()) {
			// The bot is for one-to-one chats only; stay silent if someone adds it to a group.
			log.debug("Ignoring update {} from a non-private chat", update.updateId());
			return;
		}
		if (message.from() != null && message.from().isBot()) {
			return;
		}
		long chatId = message.chat().id();
		String text = message.text();
		if (text == null || text.isBlank()) {
			telegram.sendMessage(chatId, TEXT_ONLY_REPLY);
			return;
		}
		if (text.startsWith("/")) {
			telegram.sendMessage(chatId, COMMAND_REPLY);
			return;
		}
		// In a private chat the user id equals the chat id; prefer the sender id when Telegram sends it.
		long userId = message.from() != null ? message.from().id() : chatId;
		answer(chatId, userId, text.strip());
	}

	private void answer(long chatId, long userId, String text) {
		long start = System.nanoTime();
		String question = PiiMasker.mask(text); // before anything leaves this method: provider, DB, logs
		String lang = LanguageDetector.detect(question);
		if (question.length() > MAX_QUESTION_CHARS) {
			telegram.sendHtml(chatId, AnswerFormatter.tooLong(lang));
			return;
		}
		showTyping(chatId);

		UUID requestId = UUID.randomUUID();
		String ref = userRef.of(userId);
		List<String> replies;
		QueryLogEntry entry;
		try {
			AskResponse r = rag.ask(new AskRequest(requestId, question, lang));
			replies = AnswerFormatter.format(r, lang);
			entry = new QueryLogEntry(requestId, ref, lang, question, r.status(), r.answer(), r.retrieved(),
					r.sources(), r.groundingWarnings(), r.model(), r.usage(), timings(r.timingsMs(), start), null);
		}
		catch (RagUnavailableException e) {
			// Details go to the log only; the user gets a friendly sentence, never a stack trace.
			log.warn("rag unavailable request_id={} reason={} detail={}", requestId, e.reason(), e.getMessage());
			replies = List.of(AnswerFormatter.unavailable(lang));
			entry = new QueryLogEntry(requestId, ref, lang, question, "error", null, null, null, null, null, null,
					timings(Map.of(), start), e.reason());
		}
		saveQuietly(entry);
		// One line per question, without the question text (user data): ids, status and numbers only.
		log.info("qa.completed request_id={} user_ref={} lang={} status={} warnings={} timings_ms={}",
				requestId, ref, lang, entry.status(), entry.groundingWarnings(), entry.timingsMs());
		for (String reply : replies) {
			telegram.sendHtml(chatId, reply);
		}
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
