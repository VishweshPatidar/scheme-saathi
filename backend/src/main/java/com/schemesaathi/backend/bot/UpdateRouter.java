package com.schemesaathi.backend.bot;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;

/**
 * Decides what to do with each incoming update. S1.2: echo text back.
 * Later slices route commands (/start, /delete...) and questions (to rag-service) from here.
 */
@Component
public class UpdateRouter {

	private static final Logger log = LoggerFactory.getLogger(UpdateRouter.class);

	static final String TEXT_ONLY_REPLY =
			"मुझे अभी सिर्फ़ टेक्स्ट संदेश समझ आते हैं।\nFor now I can only read text messages.";

	private final TelegramClient telegram;

	public UpdateRouter(TelegramClient telegram) {
		this.telegram = telegram;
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
		telegram.sendMessage(chatId, text);
	}
}
