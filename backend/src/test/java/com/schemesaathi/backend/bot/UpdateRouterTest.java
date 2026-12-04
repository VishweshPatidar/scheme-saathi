package com.schemesaathi.backend.bot;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

import org.junit.jupiter.api.Test;

import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.telegram.dto.Chat;
import com.schemesaathi.backend.telegram.dto.Message;
import com.schemesaathi.backend.telegram.dto.Update;
import com.schemesaathi.backend.telegram.dto.User;

class UpdateRouterTest {

	private final TelegramClient telegram = mock(TelegramClient.class);
	private final UpdateRouter router = new UpdateRouter(telegram);

	@Test
	void echoesTextInPrivateChat() {
		router.handle(update("private", false, "नमस्ते"));

		verify(telegram).sendMessage(555, "नमस्ते");
	}

	@Test
	void repliesWithHintForNonTextMessage() {
		router.handle(update("private", false, null));

		verify(telegram).sendMessage(555, UpdateRouter.TEXT_ONLY_REPLY);
	}

	@Test
	void ignoresGroupChats() {
		router.handle(update("group", false, "hello"));

		verifyNoInteractions(telegram);
	}

	@Test
	void ignoresMessagesFromBots() {
		router.handle(update("private", true, "hello"));

		verifyNoInteractions(telegram);
	}

	@Test
	void ignoresUpdatesWithoutMessage() {
		router.handle(new Update(1, null));

		verifyNoInteractions(telegram);
	}

	private static Update update(String chatType, boolean fromBot, String text) {
		return new Update(1, new Message(7, new Chat(555, chatType), new User(555, fromBot, "hi"), text));
	}
}
