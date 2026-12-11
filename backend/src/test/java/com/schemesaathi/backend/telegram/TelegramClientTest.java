package com.schemesaathi.backend.telegram;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withException;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import java.io.IOException;
import java.util.List;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import com.schemesaathi.backend.telegram.dto.Update;

class TelegramClientTest {

	private static final String TOKEN = "123:TEST-TOKEN";
	private static final String API = "https://api.telegram.org/bot" + TOKEN;

	private final RestClient.Builder builder = RestClient.builder().baseUrl("https://api.telegram.org");
	private final MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
	private final TelegramClient client = new TelegramClient(builder.build(), TOKEN);

	@AfterEach
	void verifyAllRequestsMade() {
		server.verify();
	}

	@Test
	void getUpdatesSendsOffsetAndParsesMessages() {
		server.expect(requestTo(API + "/getUpdates"))
				.andExpect(method(HttpMethod.POST))
				.andExpect(jsonPath("$.offset").value(42))
				.andExpect(jsonPath("$.timeout").value(30))
				.andExpect(jsonPath("$.allowed_updates[0]").value("message"))
				.andExpect(jsonPath("$.allowed_updates[1]").value("callback_query"))
				.andRespond(withSuccess("""
						{"ok":true,"result":[{"update_id":42,"message":{
						  "message_id":7,"date":1700000000,
						  "chat":{"id":555,"type":"private","first_name":"Asha"},
						  "from":{"id":555,"is_bot":false,"first_name":"Asha","language_code":"hi"},
						  "text":"नमस्ते"}}]}
						""", MediaType.APPLICATION_JSON));

		List<Update> updates = client.getUpdates(42, 30);

		assertThat(updates).hasSize(1);
		Update update = updates.getFirst();
		assertThat(update.updateId()).isEqualTo(42);
		assertThat(update.message().text()).isEqualTo("नमस्ते");
		assertThat(update.message().chat().id()).isEqualTo(555);
		assertThat(update.message().chat().isPrivate()).isTrue();
		assertThat(update.message().from().languageCode()).isEqualTo("hi");
	}

	@Test
	void emptyResultGivesEmptyList() {
		server.expect(requestTo(API + "/getUpdates"))
				.andRespond(withSuccess("{\"ok\":true,\"result\":[]}", MediaType.APPLICATION_JSON));

		assertThat(client.getUpdates(0, 30)).isEmpty();
	}

	@Test
	void sendMessagePostsChatIdAndText() {
		server.expect(requestTo(API + "/sendMessage"))
				.andExpect(method(HttpMethod.POST))
				.andExpect(jsonPath("$.chat_id").value(555))
				.andExpect(jsonPath("$.text").value("hi"))
				.andRespond(withSuccess("{\"ok\":true,\"result\":{\"message_id\":8}}", MediaType.APPLICATION_JSON));

		client.sendMessage(555, "hi");
	}

	@Test
	void getUpdatesParsesButtonTaps() {
		server.expect(requestTo(API + "/getUpdates"))
				.andRespond(withSuccess("""
						{"ok":true,"result":[{"update_id":43,"callback_query":{
						  "id":"987654321","chat_instance":"-1","data":"consent:hi",
						  "from":{"id":555,"is_bot":false,"first_name":"Asha","language_code":"hi"},
						  "message":{"message_id":8,"date":1700000000,"chat":{"id":555,"type":"private"},
						    "from":{"id":999,"is_bot":true,"first_name":"Saathi"},"text":"..."}}}]}
						""", MediaType.APPLICATION_JSON));

		Update update = client.getUpdates(0, 30).getFirst();

		assertThat(update.message()).isNull();
		assertThat(update.callbackQuery().id()).isEqualTo("987654321");
		assertThat(update.callbackQuery().from().id()).isEqualTo(555);
		assertThat(update.callbackQuery().data()).isEqualTo("consent:hi");
	}

	@Test
	void sendButtonsPutsEachButtonOnItsOwnRow() {
		server.expect(requestTo(API + "/sendMessage"))
				.andExpect(jsonPath("$.chat_id").value(555))
				.andExpect(jsonPath("$.text").value("Choose"))
				.andExpect(jsonPath("$.reply_markup.inline_keyboard.length()").value(2))
				.andExpect(jsonPath("$.reply_markup.inline_keyboard[0][0].text").value("हिंदी"))
				.andExpect(jsonPath("$.reply_markup.inline_keyboard[0][0].callback_data").value("lang:hi"))
				.andExpect(jsonPath("$.reply_markup.inline_keyboard[1][0].callback_data").value("lang:en"))
				.andRespond(withSuccess("{\"ok\":true,\"result\":{\"message_id\":8}}", MediaType.APPLICATION_JSON));

		client.sendButtons(555, "Choose",
				List.of(new InlineButton("हिंदी", "lang:hi"), new InlineButton("English", "lang:en")));
	}

	@Test
	void answerCallbackQuerySendsTheTapId() {
		server.expect(requestTo(API + "/answerCallbackQuery"))
				.andExpect(jsonPath("$.callback_query_id").value("987654321"))
				.andRespond(withSuccess("{\"ok\":true,\"result\":true}", MediaType.APPLICATION_JSON));

		client.answerCallbackQuery("987654321");
	}

	@Test
	void httpErrorBecomesSafeExceptionWithTelegramDescription() {
		server.expect(requestTo(API + "/getUpdates"))
				.andRespond(withStatus(HttpStatus.CONFLICT)
						.contentType(MediaType.APPLICATION_JSON)
						.body("""
								{"ok":false,"error_code":409,"description":"Conflict: terminated by other getUpdates request"}
								"""));

		assertThatThrownBy(() -> client.getUpdates(0, 30))
				.isInstanceOfSatisfying(TelegramApiException.class, e -> {
					assertThat(e.status()).isEqualTo(409);
					assertThat(e.method()).isEqualTo("getUpdates");
					assertThat(e.getMessage()).contains("Conflict").doesNotContain("TEST-TOKEN");
					assertThat(e.getCause()).isNull();
				});
	}

	@Test
	void networkErrorDoesNotLeakTokenFromUrl() {
		server.expect(requestTo(API + "/getUpdates"))
				.andRespond(withException(new IOException("connection reset")));

		assertThatThrownBy(() -> client.getUpdates(0, 30))
				.isInstanceOfSatisfying(TelegramApiException.class, e -> {
					assertThat(e.status()).isZero();
					assertThat(e.getMessage()).contains("network error").doesNotContain("TEST-TOKEN");
					assertThat(e.getCause()).isNull();
				});
	}
}
